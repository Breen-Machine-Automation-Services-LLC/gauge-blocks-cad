"""Restamping requires independent byte and ordering proofs."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from checker.core import digest
from generators import restamp_converter_digests as tool
from programs.converter_output import normalize
from test_converter_output import document


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


@pytest.mark.parametrize('gate', ['ordering', 'bytes', 'other', 'missing', 'dry'])
def test_gates(tmp_path, gate, capsys):
    doc = document()
    old = digest(doc)
    new = digest(normalize(copy.deepcopy(doc)))
    assert old != new
    source = tmp_path / 'native/synthetic/a.dwg'
    source.parent.mkdir(parents=True)
    source.write_bytes(b'synthetic drawing')
    side = Path(str(source) + '.provenance.json')
    write(side, dict(program='synthetic', content_digest=old, keep='same'))
    dependent = tmp_path / 'cross/synthetic__oda/a.dwg.provenance.json'
    write(dependent, dict(content_digest=new, made_by=dict(input_digest=old), keep='same'))
    # The dependent is a sidecar reference, so its own drawing is deliberately absent.
    result = tmp_path / 'results/refusals.json'
    write(result, [dict(status='refused', attempt_input_digest=old, keep='same'),
                   dict(status='ok', attempt_input_digest=old)])
    write(tmp_path / 'programs/pairs.json', [dict(writer='synthetic', resaver='oda', sources='native/synthetic')])
    if gate == 'other':
        doc.rootdict['OTHER'].tags[0] = doc.rootdict['OTHER'].tags[1]
    def baseline(root, ref, path):
        assert ref == 'v0.4.0'
        if gate == 'missing':
            raise tool.subprocess.CalledProcessError(128, ['git', 'show'])
        return b'changed' if gate == 'bytes' else b'synthetic drawing'
    reader = SimpleNamespace(read_dwg_many=lambda paths: {p: copy.deepcopy(doc) for p in paths})
    before = {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    tool.restamp(tmp_path, 'v0.4.0', gate == 'dry', {'oda': reader}, baseline)
    if gate == 'ordering':
        assert json.loads(side.read_text())['content_digest'] == new
        assert json.loads(dependent.read_text())['made_by']['input_digest'] == new
        rows = json.loads(result.read_text())
        assert rows[0]['attempt_input_digest'] == new
        assert rows[1]['attempt_input_digest'] == old
        for path in (side, dependent, result):
            assert tool.stripped(json.loads(before[path])) == tool.stripped(json.loads(path.read_text()))
    else:
        assert all(p.read_bytes() == data for p, data in before.items())
        assert ('Would restamp' if gate == 'dry' else 'Refused') in capsys.readouterr().out


def test_cli_dry_run(monkeypatch):
    from unittest.mock import Mock
    run = Mock(return_value=[])
    monkeypatch.setattr(tool, 'restamp', run)
    assert not tool.main(['--ref', 'v0.4.0', '--dry-run'])
    run.assert_called_once_with(tool.ROOT, 'v0.4.0', True)
