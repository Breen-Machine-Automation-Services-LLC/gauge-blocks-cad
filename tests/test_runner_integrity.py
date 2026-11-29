"""Synthetic runner concurrency, refusal cleanup, and harness retry regressions."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('CAD_DATASET_SETTINGS', str(ROOT / 'settings.example.json'))

from programs.folder_lock import folder_lock
from checker.scoring import current
from generators.run_cross import remove_refused_output
from checker.refused_outputs import refused_outputs


def holder(folder, shared=False):
    code = ('from programs.folder_lock import folder_lock; import sys; '
            'ctx=folder_lock(sys.argv[1], shared=sys.argv[2]=="True"); '
            'ctx.__enter__(); print("ready", flush=True); sys.stdin.read()')
    process = subprocess.Popen([sys.executable, '-c', code, str(folder), str(shared)],
                               cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert process.stdout.readline().strip() == 'ready'
    return process


def test_cross_rejected_during_native_and_released_after_crash(tmp_path):
    folder = tmp_path / 'native' / 'synthetic'
    process = holder(folder)
    try:
        with pytest.raises(SystemExit, match=f'{folder}: locked by holder pid {process.pid}'):
            with folder_lock(folder, shared=True):
                pytest.fail('a cross reader acquired the native writer lock')
    finally:
        process.kill()
        process.wait()
    with folder_lock(folder, shared=True):
        pass


def test_two_cross_readers_can_share(tmp_path):
    folder = tmp_path / 'native' / 'synthetic'
    process = holder(folder, shared=True)
    try:
        with folder_lock(folder, shared=True):
            pass
        with pytest.raises(SystemExit, match=str(process.pid)):
            with folder_lock(folder):
                pytest.fail('a writer acquired a cross reader lock')
    finally:
        process.kill()
        process.wait()


def test_refusal_removes_stale_drawing_and_provenance(tmp_path):
    dest = tmp_path / 'synthetic.dxf'
    side = dest.with_suffix('.dxf.provenance.json')
    dest.write_text('synthetic old drawing')
    side.write_text('{}')
    remove_refused_output(dest, [{'status': 'refused'}])
    assert not dest.exists() and not side.exists()


def test_artifact_check_flags_retained_refusal(tmp_path):
    name = 'cross/synthetic__synthetic/blocks.dxf'
    dest = tmp_path / name
    dest.parent.mkdir(parents=True)
    rows = [{'file': name, 'status': 'refused'}]
    assert refused_outputs(tmp_path, rows) == []
    dest.write_text('synthetic stale drawing')
    assert refused_outputs(tmp_path, rows) == [name]
    dest.unlink()
    dest.with_suffix('.dxf.provenance.json').write_text('{}')
    assert refused_outputs(tmp_path, rows) == [name]


@pytest.mark.parametrize('program', ['bricscad', 'autocad'])
@pytest.mark.parametrize('second_hang', [False, True])
def test_adapter_retries_hang_once_in_fresh_session(tmp_path, monkeypatch, program, second_hang):
    from programs import adapters
    from programs import bricscad_batch, autocad_batch
    monkeypatch.setattr(adapters, 'SCRATCH_ROOT', tmp_path)
    monkeypatch.setattr(autocad_batch, 'TRANSFER', tmp_path)
    calls = []
    def run_batch(tasks, work, tag, **kwargs):
        calls.append((tasks, tag))
        assert len(tasks) == 1
        source, outputs = tasks[0]
        hung = len(calls) == 1 or second_hang
        for output, _ in outputs:
            Path(output).write_text('partial' if hung else 'synthetic success')
        return {source: {'hang': hung, 'open': 'ok',
                         'saves': {output: 'OK' for output, _ in outputs}}}
    monkeypatch.setattr(bricscad_batch if program == 'bricscad' else autocad_batch, 'run_batch', run_batch)
    monkeypatch.setattr(adapters.privacy, 'assert_clean', lambda path: None)
    source = tmp_path / 'source.dxf'
    source.write_text('synthetic input')
    dest = tmp_path / 'dest.dxf'
    adapter = adapters.BricsCad() if program == 'bricscad' else adapters.AutoCad()
    result = adapter.save_many([(source, dest, 'DXF', '2018', 'ASCII')])
    assert len(calls) == 2 and calls[0][1] != calls[1][1]
    if second_hang:
        assert result[dest] == ('BricsCAD' if program == 'bricscad' else 'AutoCAD') + ' hung or did not reach the file'
        assert not dest.exists()
    else:
        assert result[dest] is None and dest.read_text() == 'synthetic success'


@pytest.mark.parametrize('detail,expected', [('AutoCAD hung or did not reach the file', False),
    ('BricsCAD hung or did not reach the file', False), ('AutoCAD refused to open: invalid input', True)])
def test_hang_is_stale_but_program_refusal_is_current(detail, expected):
    rows = [dict(status='refused', detail=detail, attempt_input_digest='synthetic', attempt_build='test')]
    assert current(rows, ROOT, 'unused', 'synthetic', 'test') is expected


def test_cadcraft_block_wording_matches_measured_wipeout():
    rows = json.loads((ROOT / 'results/cross_cadcraft__autocad_checks.json').read_text())
    refused = [r for r in rows if r.get('status') == 'refused' and Path(r['file']).name.startswith('g_blocks_')]
    assert refused and all('WIPEOUT' in r['detail'] for r in refused)
    readme = (ROOT / 'README.md').read_text()
    items = (ROOT / 'OPEN-ITEMS.md').read_text()
    assert 'CADCraft-written geometry and blocks DXF' in readme
    assert '11 blocks files' in items and 'The blocks diagnostic names WIPEOUT' in items


def test_cross_runner_locks_before_planning(tmp_path, monkeypatch):
    from generators import run_cross
    process = holder(tmp_path / 'native' / 'cadcraft')
    monkeypatch.setattr(run_cross, 'plan', lambda *a, **kw: pytest.fail('planning reads locked provenance'))
    try:
        with pytest.raises(SystemExit, match=str(process.pid)):
            run_cross.run_pair('cadcraft__oda', root=tmp_path)
    finally:
        process.kill()
        process.wait()


def test_nested_native_work_retains_outer_lock(tmp_path):
    folder = tmp_path / 'native' / 'ezdxf'
    with folder_lock(folder):
        with folder_lock(folder):
            pass
        code = ('from programs.folder_lock import folder_lock; import sys; '
                'ctx=folder_lock(sys.argv[1],shared=True); ctx.__enter__()')
        result = subprocess.run([sys.executable, '-c', code, str(folder)], cwd=ROOT,
                                capture_output=True, text=True)
        assert result.returncode != 0 and str(os.getpid()) in result.stderr


def test_cross_refusal_persists_rows_and_removes_old_pair(tmp_path, monkeypatch):
    from generators import run_cross
    from types import SimpleNamespace
    pair = 'cadcraft__oda'
    rel = f'cross/{pair}/synthetic_2018_ASCII.dxf'
    source = tmp_path / 'native/cadcraft/synthetic_2018_ASCII.dxf'
    source.parent.mkdir(parents=True)
    source.write_text('synthetic source')
    side = dict(intent_id='synthetic', content_digest='synthetic-source', format='DXF',
                version='2018', encoding='ASCII')
    source.with_suffix('.dxf.provenance.json').write_text(json.dumps(side))
    dest = tmp_path / rel
    dest.parent.mkdir(parents=True)
    dest.write_text('synthetic old output')
    dest.with_suffix('.dxf.provenance.json').write_text('{}')
    (tmp_path / 'intent').mkdir()
    (tmp_path / 'intent/synthetic.json').write_text(json.dumps({'expected': []}))
    (tmp_path / 'results').mkdir()
    work = dict(resave=[rel], rescore=[], carried=[], gaps=[])
    monkeypatch.setattr(run_cross, 'plan', lambda *a, **kw: work)
    resaver = SimpleNamespace(name='oda', build='synthetic-build',
        save_many=lambda jobs: {job[1]: 'synthetic program refused to open' for job in jobs})
    reader = SimpleNamespace(name='bricscad', build='synthetic-reader')
    run_cross.run_pair(pair, root=tmp_path, resaver=resaver, reader=reader)
    rows = json.loads((tmp_path / f'results/cross_{pair}_checks.json').read_text())
    assert rows[0]['status'] == 'refused' and rows[0]['attempt_input_digest'] == 'synthetic-source'
    assert not dest.exists() and not dest.with_suffix('.dxf.provenance.json').exists()


@pytest.mark.parametrize('result_name', ['cross_synthetic__synthetic_checks.json', 'cross_synthetic__synthetic_refused.json'])
def test_no_cad_artifact_command_reports_retained_refusal(tmp_path, monkeypatch, capsys, result_name):
    import runpy
    from checker import derived
    script = tmp_path / 'checker/check_artifacts.py'
    script.parent.mkdir()
    script.write_text((ROOT / 'checker/check_artifacts.py').read_text())
    results = tmp_path / 'results'
    results.mkdir()
    (results / 'audits.json').write_text(json.dumps([dict(errors=0, fixes=0)] * 77))
    (results / 'digest_evidence.json').write_text(json.dumps([
        dict(equal=True, one_field_changes_digest=True)] * 13))
    (results / 'checks.json').write_text('[]')
    name = 'cross/synthetic__synthetic/blocks_2018_ASCII.dxf'
    dest = tmp_path / name
    dest.parent.mkdir(parents=True)
    dest.write_text('synthetic old output')
    (results / result_name).write_text(json.dumps([
        dict(file=name, status='refused', intent_id='synthetic', field='open')]))
    (tmp_path / 'README.md').write_text('Synthetic fixture')
    monkeypatch.setattr(derived, 'DERIVED', ())
    monkeypatch.setattr(derived, 'rebuild', lambda root: None)
    monkeypatch.setattr(sys, 'argv', [str(script), '--no-cad'])
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **kw: pytest.fail('CAD-free check launches a process'))
    with pytest.raises(SystemExit) as result:
        runpy.run_path(str(script), run_name='__main__')
    assert result.value.code == 1
    assert f'{name}: output exists for refused rows' in capsys.readouterr().out
