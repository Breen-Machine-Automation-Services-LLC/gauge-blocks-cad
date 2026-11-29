"""Native AutoCAD authoring orchestration, with no external programs."""
import json
from pathlib import Path
import pytest
import ezdxf
from generators import run_autocad as runner
from programs import autocad_batch as batch
from checker import scoring


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    root = tmp_path / 'repo'
    for folder in ('intent', 'generators/autolisp', 'native/ezdxf', 'results'):
        (root / folder).mkdir(parents=True)
    (root / 'generators' / 'authoring_autocad.py').write_bytes((runner.R / 'generators' / 'authoring_autocad.py').read_bytes())
    (root / 'generators/authoring_common.py').write_bytes((runner.R / 'generators/authoring_common.py').read_bytes())
    monkeypatch.setattr(runner, 'TOPICS', {'first': 'feature_first', 'second': 'feature_second'})
    for topic in ('first', 'second'):
        (root / 'intent' / f'feature_{topic}.json').write_text(json.dumps(dict(intent_id='feature_' + topic, representation_id='reference_1', expected=[])))
        (root / 'generators/autolisp' / (topic + '.lsp')).write_text('; synthetic')
    (root / 'generators/autolisp/common.lsp').write_text('; helpers')
    (root / 'generators/autolisp/autocad.lsp').write_text('; AutoCAD saves')
    (root / 'native/ezdxf/J_img.png').write_bytes(b'synthetic image')
    transfer = tmp_path / 'transfer'
    monkeypatch.setattr(batch, 'TRANSFER', transfer)
    monkeypatch.setattr(runner, 'VERSIONS', {'2000': 'AC1015', 'R12': 'AC1009'})
    monkeypatch.setattr(runner.privacy, 'assert_clean', lambda p: None)
    monkeypatch.setattr(runner, 'compare', lambda *a: [dict(intent_id=a[1]['intent_id'], field='F1.value', status='absent', expected=1, actual=None, tolerance=0, reader='ezdxf ' + ezdxf.__version__)])
    monkeypatch.setattr(runner.Oda, 'read_dwg_many', lambda self, paths: {p: ezdxf.new('R2000') for p in paths})
    def convert(self, jobs):
        for _, dest, *_ in jobs:
            ezdxf.new('R2000').saveas(dest)
        return {j[1]: None for j in jobs}
    monkeypatch.setattr(runner.Oda, 'save_many', convert)
    return root


def author(topics, work):
    for topic, _ in topics:
        log = ['start\t' + topic, 'gap\tF1\tSynthetic LT limitation']
        for p in runner._outputs(Path('/'), topic):
            dest = work / 'out' / p.name
            if dest.suffix == '.dxf':
                ezdxf.new('R12' if '_R12_' in p.name else 'R2000').saveas(dest, fmt='bin' if '_binary.' in p.name else 'asc')
            else:
                dest.write_bytes(b'synthetic dwg')
            log.append('save\t' + batch.win(dest) + '\tok')
        (work / 'out' / (topic + '.build.log')).write_text('\n'.join(log + ['end']))
    return {}


def test_script_one_topic_quoting(tmp_path, monkeypatch):
    monkeypatch.setattr(batch, 'TRANSFER', tmp_path)
    work = tmp_path / 'a "quoted" folder'
    text = batch.native_script(('first', 'feature_first'), work)
    folder = batch.quote(batch.win(work))
    assert '(if (not (vl-string-search ' + folder + ' (getvar "TRUSTEDPATHS")))' in text
    assert '*asset-dir* ' + batch.quote(batch.win(work) + '/') in text
    assert '(load ' + batch.quote(batch.win(work / 'common.lsp')) + ')' in text
    assert 'first.lsp' in text and 'second.lsp' not in text
    assert '_.NEW' not in text and 'QUIT' not in text
    assert text.endswith('(mk-main)\r\n')


def test_outputs_staleness_gap_and_carry(corpus, monkeypatch):
    root = corpus
    monkeypatch.setattr(batch, 'run_native', author)
    assert len(runner._outputs(root, 'first')) == 5
    assert len(runner.plan(root=root)['resave']) == 10
    runner.main(root=root)
    rows = scoring.load_rows(root / 'results/native_autocad_checks.json')
    assert rows and all(r['gap'] == 'Synthetic LT limitation' for r in rows)
    assert all(r['writer_engine'] == 'autocad' and not r['shared_engine'] for r in rows)
    assert len(runner.plan(root=root)['carried']) == 10
    observations = json.loads((root / 'results/native_autocad_observations.json').read_text())
    assert observations['template'] == 'acadlt.dwt'
    assert all('<out>' in s for s in observations['generator_steps']['first'] if s.startswith('save'))
    (root / 'generators/autolisp/first.lsp').write_text('; changed')
    assert len(runner.plan(root=root)['resave']) == 5
    assert len(runner.plan(root=root)['carried']) == 5


def test_privacy_refuses_without_publishing(corpus, monkeypatch):
    monkeypatch.setattr(batch, 'run_native', author)
    def reject(path):
        raise runner.privacy.PrivacyError('synthetic privacy failure')
    monkeypatch.setattr(runner.privacy, 'assert_clean', reject)
    runner.main(root=corpus)
    rows = scoring.load_rows(corpus / 'results/native_autocad_checks.json')
    assert len(rows) == 10 and all(r['status'] == 'refused' for r in rows)
    assert all(r['detail'] == 'Privacy scan rejected this output' for r in rows)
    assert 'synthetic privacy failure' not in json.dumps(rows)
    assert not list((corpus / 'native/autocad').glob('*'))
    assert len(runner.plan(root=corpus)['carried']) == 10


def test_stall_recovery_and_missing_save(corpus, monkeypatch):
    launches = []
    def session(topic, work):
        launches.append(topic)
        if len(launches) == 1:
            (work / 'out/first.build.log').write_text('start\tfirst\n')
            return True
        author([topic], work)
        missing = work / 'out/second_2000_ASCII.dxf'
        missing.unlink()
        with (work / 'out/second.build.log').open('a') as stream:
            stream.write('\nsave\t' + batch.win(missing) + '\tERROR synthetic failure\n')
        return False
    monkeypatch.setattr(batch, 'run_native_session', session)
    runner.main(root=corpus)
    rows = scoring.load_rows(corpus / 'results/native_autocad_checks.json')
    stalled = [r for r in rows if r['intent_id'] == 'feature_first']
    assert len(stalled) == 5 and all(r['field'] == 'open' and r['detail'] == 'AutoCAD stalled while building this drawing' for r in stalled)
    assert launches[1] == ('second', 'feature_second')
    missing = next(r for r in rows if r['file'].endswith('second_2000_ASCII.dxf'))
    assert missing['detail'] == 'save\t<out>/second_2000_ASCII.dxf\tERROR synthetic failure'


def test_gap_matching_is_exact():
    rows = [dict(field=f, status=s) for f, s in [('F1.value', 'absent'), ('F10.value', 'absent'), ('F1.other', 'same')]]
    runner.mark_gaps(rows, [dict(feature='F1', reason='limitation')])
    assert rows[0]['gap'] == 'limitation' and 'gap' not in rows[1] and 'gap' not in rows[2]


def test_input_digest_tracks_helpers_and_ignores_runner(corpus, monkeypatch, tmp_path):
    first = runner.inputs(corpus, 'feature_first', 'first')
    (corpus / 'generators/autolisp/common.lsp').write_text('; new helpers')
    assert runner.inputs(corpus, 'feature_first', 'first') != first
    script = tmp_path / 'runner.py'
    script.write_text('# synthetic runner')
    monkeypatch.setattr(runner, '__file__', str(script))
    second = runner.inputs(corpus, 'feature_first', 'first')
    script.write_text('# changed runner')
    assert runner.inputs(corpus, 'feature_first', 'first') == second


def test_full_matrix_and_unavailable_topics(tmp_path):
    assert len(runner._outputs(tmp_path, 'k_tables')) == 20
    assert len({p.name for p in runner._outputs(tmp_path, 'k_tables')}) == 20
    assert not any('R12' in p.name and p.suffix == '.dwg' for p in runner._outputs(tmp_path, 'k_tables'))
    assert runner.plan(root=tmp_path) == scoring.empty_plan()


def test_stale_scores_rescore_without_authoring(corpus, monkeypatch):
    monkeypatch.setattr(batch, 'run_native', author)
    runner.main(root=corpus)
    result = corpus / 'results/native_autocad_checks.json'
    rows = scoring.load_rows(result)
    rel = rows[0]['file']
    for row in rows:
        if row['file'] == rel:
            row['scored_with']['checker'] = 'synthetic obsolete checker'
    result.write_text(json.dumps(rows))
    assert runner.plan(root=corpus)['rescore'] == [rel]
    def forbidden(*args):
        pytest.fail('Rescoring must not launch AutoCAD')
    monkeypatch.setattr(batch, 'run_native', forbidden)
    runner.main(root=corpus)
    assert len(runner.plan(root=corpus)['carried']) == 10


def test_session_stall_watch(tmp_path, monkeypatch):
    monkeypatch.setattr(batch, 'TRANSFER', tmp_path)
    monkeypatch.setattr(batch, 'SETTINGS', {'autocad_stall_seconds': 2})
    (tmp_path / 'out').mkdir()
    calls = []
    ticks = iter(range(50))
    monkeypatch.setattr(batch.time, 'monotonic', lambda: next(ticks))
    monkeypatch.setattr(batch.time, 'sleep', lambda _: None)
    def powershell(command):
        calls.append(command)
        return len(calls)
    monkeypatch.setattr(batch, 'powershell', powershell)
    monkeypatch.setattr(batch, 'status', lambda pid: {'exited': len(calls) == 2})
    assert batch.run_native_session(('first', 'feature_first'), tmp_path)
    assert calls[1].startswith('Stop-Process')
    assert (tmp_path / 'native.scr').read_bytes().endswith(b'(mk-main)\r\n')


def test_regenerate_autocad_opt_in(corpus, monkeypatch):
    import regenerate
    import sys
    from unittest.mock import Mock
    from generators import run_cross, run_features, run_bricscad
    monkeypatch.setattr(regenerate, 'ROOT', corpus)
    monkeypatch.setattr(run_cross, 'PAIRS', {})
    monkeypatch.setattr(run_features, 'main', Mock())
    monkeypatch.setattr(run_bricscad, 'main', Mock())
    native = Mock()
    monkeypatch.setattr(runner, 'main', native)
    for enabled in (False, True):
        monkeypatch.setattr(sys, 'argv', ['regenerate.py', '--intent', 'feature_first'] + (['--with-autocad'] if enabled else []))
        regenerate.main()
        assert native.call_count == int(enabled)
    native.assert_called_once_with('feature_first', force=False, root=corpus)


def test_native_sidecar_checker(corpus):
    """Load only the check function, so the CLI's global checks do not run."""
    import ast
    from checker.core import digest
    source = Path(runner.R / 'checker/check_artifacts.py').read_text()
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == 'check_native_sidecars')
    errors = []
    namespace = dict(R=corpus, json=json, fail=lambda *args: errors.append(args))
    exec(compile(ast.Module(body=[node], type_ignores=[]), '<sidecar check>', 'exec'), namespace)
    drawing = corpus / 'native/autocad/first_2000_ASCII.dxf'
    drawing.parent.mkdir()
    doc = ezdxf.new('R2000')
    doc.saveas(drawing)
    doc = ezdxf.readfile(drawing)
    intent = json.loads((corpus / 'intent/feature_first.json').read_text())
    meta = runner.sidecar(drawing, doc, intent, runner.AutoCad(), '2000', 'ASCII', runner.inputs(corpus, 'feature_first', 'first'))
    meta['ezdxf_based'] = False
    meta['made_by']['script'] = 'generators/run_autocad.py'
    side = drawing.with_suffix('.dxf.provenance.json')
    side.write_text(json.dumps(meta))
    namespace['check_native_sidecars']('autocad')
    assert errors == []
    meta['content_digest'] = 'synthetic stale digest'
    side.write_text(json.dumps(meta))
    namespace['check_native_sidecars']('autocad')
    assert 'native content digest mismatch' in errors[0][1]


def test_converter_failures_keep_reading_metadata(corpus, monkeypatch):
    monkeypatch.setattr(batch, 'run_native', author)
    monkeypatch.setattr(runner.Oda, 'read_dwg_many', lambda self, paths: dict.fromkeys(paths, 'synthetic DWG read failure'))
    monkeypatch.setattr(runner.Oda, 'save_many', lambda self, jobs: {job[1]: 'synthetic binary DXF conversion failure' for job in jobs})
    runner.main(root=corpus)
    refused = [r for r in scoring.load_rows(corpus / 'results/native_autocad_checks.json') if r['status'] == 'refused']
    assert refused
    assert all(r['converter'].startswith('oda ') and r['reader'].startswith('ezdxf ') and r['reader_engine'] == 'oda-teigha' for r in refused)
    assert any(r['file'].endswith('.dwg') for r in refused)
    assert any(r['file'].endswith('_binary.dxf') for r in refused)


def test_publish_stages_on_destination_filesystem(corpus, monkeypatch):
    monkeypatch.setattr(batch, 'run_native', author)
    original = runner.publish
    staged = []
    def publish(source, dest, *args, **kwargs):
        assert source.parent.parent == dest.parent
        assert source.exists()
        staged.append(source)
        return original(source, dest, *args, **kwargs)
    monkeypatch.setattr(runner, 'publish', publish)
    runner.main(root=corpus)
    assert len(staged) == 10
    assert all(not p.parent.exists() for p in staged)


def test_folder_growth_after_a_shrink_resets_stall_watch(tmp_path, monkeypatch):
    monkeypatch.setattr(batch, 'TRANSFER', tmp_path)
    monkeypatch.setattr(batch, 'SETTINGS', {'autocad_stall_seconds': 3})
    (tmp_path / 'out').mkdir()
    log = tmp_path / 'out/history.log'
    ticks = iter(range(100))
    monkeypatch.setattr(batch.time, 'monotonic', lambda: next(ticks))
    monkeypatch.setattr(batch.time, 'sleep', lambda _: None)
    commands = []
    def launch(command):
        commands.append(command)
        return len(commands)
    monkeypatch.setattr(batch, 'powershell', launch)
    polls = []
    def status(pid):
        polls.append(pid)
        if len(commands) > 1 or len(polls) == 5:
            return {'exited': True}
        log.write_bytes(b'x' * [10, 2, 3, 4][len(polls) - 1])
        return {'exited': False}
    monkeypatch.setattr(batch, 'status', status)
    assert batch.run_native_session(('first', 'feature_first'), tmp_path) is False
    assert len(commands) == 1


def test_history_errors_and_non_outputs_not_published(corpus, monkeypatch):
    def make(topics, work):
        author(topics, work)
        out = work / 'out'
        missing = out / 'first_2000_ASCII.dxf'
        missing.unlink()
        (out / 'history.log').write_text('Save drawing as <...>: ' + batch.win(missing) + ' Unable to save to drawing Z:\\other.\n')
        for name in ('first.final.dwg', 'first.dwl', 'first.dwl2', '.autocad.lock'):
            (out / name).write_text('not an output')
        return {}
    monkeypatch.setattr(batch, 'run_native', make)
    runner.main(root=corpus)
    rows = scoring.load_rows(corpus / 'results/native_autocad_checks.json')
    row = next(r for r in rows if r['file'].endswith('first_2000_ASCII.dxf'))
    assert row['detail'] == 'AutoCAD LT: Unable to save to drawing'
    published = {p.name for p in (corpus / 'native/autocad').iterdir()}
    assert not published.intersection({'first.final.dwg', 'first.dwl', 'first.dwl2', '.autocad.lock', 'history.log', 'first.build.log'})
    assert all(Path(r['file']).name in {p.name for topic in ('first', 'second') for p in runner._outputs(corpus, topic)} for r in rows)


def test_early_exit_missing_outputs_use_failure_reason(corpus, monkeypatch):
    def session(topic, work):
        if topic[0] == 'first':
            (work / 'out/first.build.log').write_text('start\tfirst\n')
        else:
            author([topic], work)
        return False
    monkeypatch.setattr(batch, 'run_native_session', session)
    runner.main(root=corpus)
    rows = scoring.load_rows(corpus / 'results/native_autocad_checks.json')
    first = [r for r in rows if r['intent_id'] == 'feature_first']
    assert len(first) == 5
    assert all(r['detail'] == 'AutoCAD stopped before finishing this drawing' for r in first)
    assert any(r['intent_id'] == 'feature_second' and r['status'] != 'refused' for r in rows)


@pytest.mark.parametrize('detail', [
    'AutoCAD stalled while building this drawing',
    'AutoCAD stopped before finishing this drawing',
    'AutoCAD did not start this drawing',
])
def test_plan_rebuilds_run_failures_but_carries_save_refusals(corpus, monkeypatch, detail):
    def refuse(topics, work):
        return {topic: detail if topic == 'first' else 'AutoCAD LT: Unable to save to drawing'
                for topic, _ in topics}
    monkeypatch.setattr(batch, 'run_native', refuse)
    runner.main(root=corpus)
    plan = runner.plan(root=corpus)
    assert set(plan['resave']) == {p.relative_to(corpus).as_posix() for p in runner._outputs(corpus, 'first')}
    assert set(plan['carried']) == {p.relative_to(corpus).as_posix() for p in runner._outputs(corpus, 'second')}
    assert runner.plan('feature_first', root=corpus)['resave'] == plan['resave']
