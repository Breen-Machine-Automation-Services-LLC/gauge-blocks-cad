"""P1 and P4: the sidecar schema allows autocad_attempts, and the real writer path is checked.

P2 (the schema check on every written sidecar) lives in tests/conftest.py. Expected values are literals.
"""
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from test_autocad_retry import FIRST, OPEN, SECOND, refuse, score
from test_reader_requirements6 import reader_case  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / 'intent' / 'provenance.schema.json'


def valid_sidecar():
    return {
        'intent_id': 'background_blocks',
        'representation_id': 'synthetic',
        'program': 'libredwg',
        'build': 'synthetic build',
        'format': 'DWG',
        'version': '2018',
        'encoding': 'binary',
        'made_by': {'script': 'synthetic.py', 'input_digest': 'a' * 64},
        'content_digest': 'b' * 64,
        'ezdxf_based': False,
    }


def errors_for(attempts):
    meta = valid_sidecar()
    meta['autocad_attempts'] = attempts
    validator = Draft202012Validator(json.loads(SCHEMA.read_text()), format_checker=FormatChecker())
    return list(validator.iter_errors(meta))


@pytest.mark.parametrize('attempts', [
    ['opened'], ['refused'], ['no answer'],
    ['refused', 'opened'], ['no answer', 'refused', 'refused'],
])
def test_P1_allowed_attempt_lists_validate(attempts):
    """P1 accepts a non-empty list of opened, no answer and refused."""
    assert errors_for(attempts) == []


@pytest.mark.parametrize('attempts', [[], ['opened', 'bogus'], ['Opened'], ['open'], [None], [1], 'opened'],
                         ids=['empty', 'unknown_class', 'wrong_case', 'open', 'none', 'int', 'bare_string'])
def test_P1_empty_and_unknown_lists_are_rejected(attempts):
    """P1 rejects an empty list, an unknown class string, and a non-list."""
    assert errors_for(attempts) != []


def test_P1_sidecar_without_the_field_still_validates():
    """P1 leaves the field optional."""
    validator = Draft202012Validator(json.loads(SCHEMA.read_text()), format_checker=FormatChecker())
    assert list(validator.iter_errors(valid_sidecar())) == []


def test_P1_other_unknown_fields_are_still_rejected():
    """P1 changes nothing else: additionalProperties stays false."""
    meta = valid_sidecar()
    meta['not_a_field'] = 1
    validator = Draft202012Validator(json.loads(SCHEMA.read_text()), format_checker=FormatChecker())
    assert list(validator.iter_errors(meta)) != []


@pytest.mark.parametrize('script,classes', [
    ([OPEN], ['opened']),
    ([refuse(FIRST), OPEN], ['refused', 'opened']),
    ([refuse(FIRST), refuse(SECOND)], ['refused', 'refused']),
], ids=['open', 'refuse_then_open', 'refuse_twice'])
def test_P4_libredwg_sidecar_with_autocad_attempts_is_checked_against_the_schema(
        reader_case, monkeypatch, script, classes):
    """P4 writes the sidecar through score_file with fake readers; the P2 check validates what was written."""
    _, meta, _ = score(reader_case, script, 2, monkeypatch)
    assert meta['autocad_attempts'] == classes
    # the schema check itself is the conftest fixture: it fails this test if the written sidecar is invalid


def field_errors(field, value):
    meta = valid_sidecar()
    meta[field] = value
    validator = Draft202012Validator(json.loads(SCHEMA.read_text()), format_checker=FormatChecker())
    return list(validator.iter_errors(meta))


@pytest.mark.parametrize('field,value', [
    ('digest_algorithm', 'raw-sha256 (unreadable output)'),
    ('read_error', 'synthetic reader message for <out>'),
])
def test_P5_non_empty_string_fields_validate(field, value):
    """P5 allows digest_algorithm and read_error as non-empty strings."""
    assert field_errors(field, value) == []


@pytest.mark.parametrize('value', ['', 7, None, ['text']], ids=['empty', 'number', 'null', 'list'])
@pytest.mark.parametrize('field', ['digest_algorithm', 'read_error'])
def test_P5_empty_or_non_string_values_are_rejected(field, value):
    """P5 rejects an empty string, a number, null and a list for either field."""
    assert field_errors(field, value) != []
