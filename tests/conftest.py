"""Test setup: every provenance sidecar a test writes through checker/json_io must match its schema.

Production code is not changed. The check wraps json_io.write_json and every module attribute that
already holds a reference to it (callers import it under several names), records violations, and
fails the test that caused the write. A test that writes an invalid sidecar on purpose carries the
`invalid_sidecar` marker.
"""
import json
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / 'intent' / 'provenance.schema.json'
SUFFIX = '.provenance.json'
_VIOLATIONS = []


def pytest_configure(config):
    config.addinivalue_line(
        'markers',
        'invalid_sidecar: the test writes an invalid provenance sidecar on purpose and is exempt '
        'from the sidecar schema check')


_CACHE = []


def _validator():
    if not _CACHE:
        schema = json.loads(SCHEMA_PATH.read_text())
        _CACHE.append(Draft202012Validator(schema, format_checker=FormatChecker()))
    return _CACHE[0]


def _check_written(path):
    """Validate the sidecar as it was written. Records instead of raising: production callers
    swallow exceptions from writes, which would hide the violation from the test."""
    path = Path(path)
    if not path.name.endswith(SUFFIX):
        return
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as error:
        _VIOLATIONS.append(f'{path}: sidecar is not readable JSON after the write: {error}')
        return
    for error in sorted(_validator().iter_errors(data), key=lambda e: list(e.absolute_path)):
        where = '/'.join(str(part) for part in error.absolute_path) or '(root)'
        _VIOLATIONS.append(f'{path}: schema violation at {where}: {error.message}')


@pytest.fixture(autouse=True)
def sidecar_schema_check(request, monkeypatch):
    _VIOLATIONS.clear()
    if request.node.get_closest_marker('invalid_sidecar'):
        yield
        return
    from checker import json_io
    original = json_io.write_json

    def checked_write_json(path, value, **kwargs):
        result = original(path, value, **kwargs)
        _check_written(path)
        return result

    checked_write_json.__wrapped__ = original
    for module in list(sys.modules.values()):
        if module is None:
            continue
        try:
            names = [name for name, attr in vars(module).items() if attr is original]
        except TypeError:
            continue
        for name in names:
            monkeypatch.setattr(module, name, checked_write_json)
    yield


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    result = yield
    if _VIOLATIONS and not item.get_closest_marker('invalid_sidecar'):
        found = list(_VIOLATIONS)
        _VIOLATIONS.clear()
        pytest.fail('sidecar does not match intent/provenance.schema.json:\n' + '\n'.join(found), pytrace=False)
    return result
