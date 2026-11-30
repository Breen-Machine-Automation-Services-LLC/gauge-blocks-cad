"""Exercise reader provenance and tool decoding at synthetic boundaries."""
from pathlib import Path

import ezdxf
import pytest

from test_run_libredwg import corpus, run_case, read_json


def test_bricscad_only_read_names_actual_digest_reader(corpus, monkeypatch):
    root, prefix, mod = corpus
    monkeypatch.setattr(mod.Oda, 'read_dwg_many', lambda self, paths: {p: 'synthetic ODA refusal' for p in paths})
    monkeypatch.setattr(mod.BricsCad, 'read_dwg_many', lambda self, paths: {
        p: ezdxf.readfile(prefix / 'fixtures/2018_ASCII.dxf') for p in paths})
    rows = run_case(corpus)
    for drawing in (root / 'native/libredwg').glob('*.dwg'):
        meta = read_json(Path(str(drawing) + '.provenance.json'))
        assert meta['digest_reader'].startswith('bricscad ')
        assert not meta.get('independent_readers_refused')
        assert all(row['converter'].startswith('bricscad ') for row in rows if Path(row['file']).name == drawing.name)


def test_version_text_outside_header_cannot_validate_container(corpus):
    from generators.authoring_libredwg import validate_container
    _, prefix, _ = corpus
    drawing = prefix / 'fixtures/2000_ASCII.dxf'
    drawing.write_bytes(drawing.read_bytes().replace(b'AC1015', b'AC1018') + b'\nAC1015\n')
    with pytest.raises(ValueError, match='instead of AC1015'):
        validate_container(drawing, '2000', 'ASCII')


def test_launcher_replaces_non_utf8_diagnostics(corpus):
    from programs.libredwg_launch import Launcher
    from generators.authoring_libredwg import environment
    import sys
    _, prefix, _ = corpus
    executable = prefix / 'bin/diagnostic'
    executable.write_text('#!' + sys.executable + '\nimport os\nos.write(1, bytes([255]))\n')
    executable.chmod(0o755)
    result = Launcher().run([str(executable)], prefix, environment(prefix, prefix), 2)
    assert result.returncode == 0 and result.stdout == '\ufffd'


def test_successful_rescore_clears_prior_reader_refusals(corpus, monkeypatch):
    import json
    root, prefix, mod = corpus
    monkeypatch.setattr(mod.Oda, 'read_dwg_many', lambda self, paths: {p: 'synthetic ODA refusal' for p in paths})
    monkeypatch.setattr(mod.BricsCad, 'read_dwg_many', lambda self, paths: {p: 'synthetic BricsCAD refusal' for p in paths})
    run_case(corpus)
    drawing = root / 'native/libredwg/blocks_2000_binary.dwg'
    sidecar = Path(str(drawing) + '.provenance.json')
    before = read_json(sidecar)
    assert before['independent_readers_refused']
    monkeypatch.setattr(mod.Oda, 'read_dwg_many', lambda self, paths: {
        p: ezdxf.readfile(prefix / 'fixtures/2018_ASCII.dxf') for p in paths})
    intent = json.loads((root / 'intent/background_blocks.json').read_text())
    scratch = root / 'results/rescore/read'
    scratch.mkdir(parents=True)
    rows, _ = mod.score_file(drawing, drawing, intent, before['made_by']['input_digest'],
                             mod.Oda(), False, False, scratch)
    after = read_json(sidecar)
    assert any(row['status'] != 'refused' for row in rows)
    assert not after.get('independent_readers_refused')
    assert after['digest_reader'].startswith('oda ')


def test_selfread_launch_failure_still_uses_independent_reader(corpus):
    from programs.libredwg_launch import Launcher
    root, _, mod = corpus
    class FailedSelfReader(Launcher):
        def run(self, argv, cwd, env, timeout):
            if Path(argv[0]).name == 'dwgread':
                raise PermissionError('synthetic self-reader launch failure')
            return super().run(argv, cwd, env, timeout)
    mod.main(intent_id='background_blocks', root=root, launcher=FailedSelfReader())
    rows = read_json(root / 'results/native_libredwg_checks.json')
    dwg_rows = [row for row in rows if row['file'].endswith('.dwg')]
    assert dwg_rows and all(row['status'] != 'refused' for row in dwg_rows)
