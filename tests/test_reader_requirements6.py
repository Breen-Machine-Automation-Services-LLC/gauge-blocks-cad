"""Spec contracts A1-A4 and U1 use synthetic inputs and fake process boundaries."""
import base64
import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import ezdxf
import pytest

ROOT = Path(__file__).resolve().parents[1]
DIALOGS = [
    ('AutoCAD LT Message', 'Drawing file is not valid.', 'OK'),
    ('Open Drawing - Errors Found',
     '2 errors were found in the drawing file during open. Would you like to cancel this open?', 'Yes'),
]


@pytest.fixture
def batch_guest(tmp_path, monkeypatch):
    from programs import autocad_batch as mod
    work = tmp_path / 'transfer'
    work.mkdir()
    monkeypatch.setattr(mod, 'TRANSFER', work)
    monkeypatch.setattr(mod, 'SETTINGS', {'autocad_chunk': 40, 'autocad_stall_seconds': 2})
    elapsed = [0]
    monkeypatch.setattr(mod, 'time', SimpleNamespace(
        monotonic=lambda: elapsed[0], sleep=lambda seconds: elapsed.__setitem__(0, elapsed[0] + seconds)))
    tasks = [(str(work / f'{name}.dwg'), [(str(work / f'{name}.dxf'), ('DXF', '2018', 'ASCII'))])
             for name in ('first', 'second')]
    return mod, work, tasks


@pytest.mark.parametrize('title,message,cancel', DIALOGS)
def test_A1_modal_refusal_cancels_open_and_processes_next_file(batch_guest, monkeypatch, title, message, cancel):
    """A1 preserves dialog text and cancels damaged opens without losing the next file."""
    mod, work, tasks = batch_guest
    commands = []
    dismissed = []
    state = {'launcher': 0, 'stopped': False}

    def ps(command):
        commands.append(command)
        if 'Start-ScheduledTask' in command:
            state['launcher'] += 1
            state['stopped'] = False
            source = tasks[0 if state['launcher'] == 1 else 1][0]
            (work / 'acb.log').write_text('START\t' + Path(source).name + '\n')
            if state['launcher'] > 1:
                finish_second()
            return state['launcher']
        if 'Stop-Process' in command:
            state['stopped'] = True
            return 90
        # The fake UI exposes the title, text and button names, not an open result.
        if any(word in command.lower() for word in ('invoke', 'click', 'bm_click')):
            dismissed.append(command)
            finish_second()
        return 80

    def finish_second():
        source, outputs = tasks[1]
        Path(outputs[0][0]).write_text('synthetic saved output')
        with (work / 'acb.log').open('a') as stream:
            stream.write(f'START\t{Path(source).name}\nOPEN-OK\t{Path(source).name}\n'
                         f'SAVE-OK\t{Path(source).name}\t{mod.win(outputs[0][0])}\nEND\n')

    def status(pid):
        if pid == 80:
            payload = json.dumps({'title': title, 'message': message, 'buttons': ['Yes', 'No'] if cancel == 'Yes' else ['OK'],
                                  'owner': 'acadlt', 'modal': True})
            return {'exited': True, 'exitcode': 0, 'out-data': base64.b64encode(payload.encode()).decode()}
        return {'exited': pid == 90 or state['stopped'] or state['launcher'] > 1 or bool(dismissed)}

    monkeypatch.setattr(mod, 'powershell', ps)
    monkeypatch.setattr(mod, 'status', status)
    monkeypatch.setattr(mod, 'agent', lambda payload: status(payload.get('arguments', {}).get('pid', 80)))
    results = mod.run_batch(tasks, work)
    first = results[tasks[0][0]]
    assert (first['open'] or '').startswith('err:'), 'A1: a detectable modal dialog is a refusal, not a hang'
    assert title in first['open'] and message in first['open']
    assert first['hang'] is False
    assert results[tasks[1][0]]['open'] == 'ok'
    assert results[tasks[1][0]]['saves'][tasks[1][1][0][0]] == 'OK'
    assert dismissed and any(cancel.lower() in command.lower() for command in dismissed)
    assert not any('recover' in command.lower() for command in commands)


@pytest.mark.parametrize('stuck', ['launcher', 'stop'])
def test_A2_timeout_returns_completed_and_unfinished_results(batch_guest, monkeypatch, stuck):
    """A2 retains completed saves and gives unfinished files hang reasons on either timeout."""
    mod, work, tasks = batch_guest

    def ps(command):
        if 'Start-ScheduledTask' in command:
            source, outputs = tasks[0]
            (work / 'acb.log').write_text(
                f'START\t{Path(source).name}\nOPEN-OK\t{Path(source).name}\n'
                f'SAVE-OK\t{Path(source).name}\t{mod.win(outputs[0][0])}\n'
                f'START\t{Path(tasks[1][0]).name}\n')
            return 1
        return 2

    monkeypatch.setattr(mod, 'powershell', ps)
    fake_status = lambda pid: {'exited': pid == 2 and stuck != 'stop'}
    monkeypatch.setattr(mod, 'status', fake_status)
    monkeypatch.setattr(mod, 'agent', lambda payload: fake_status(payload['arguments']['pid']))
    try:
        results = mod.run_batch(tasks, work)
    except TimeoutError as exc:
        pytest.fail(f'A2: timeout discards batch results: {exc}')
    assert results[tasks[0][0]]['open'] == 'ok'
    assert results[tasks[0][0]]['saves'][tasks[0][1][0][0]] == 'OK'
    assert results[tasks[0][0]]['hang'] is False
    unfinished = results[tasks[1][0]]
    assert unfinished['hang'] is True
    assert any('tim' in str(value).lower() or 'exit' in str(value).lower()
               for key, value in unfinished.items() if key not in ('hang', 'saves')), 'A2: hang includes its timeout reason'


@pytest.fixture
def reader_case(tmp_path, monkeypatch):
    from generators import run_libredwg as mod
    from programs import adapters
    monkeypatch.setattr(mod, 'R', tmp_path)
    monkeypatch.setattr(mod, 'LibreDwg', type('Writer', (), {'name': 'libredwg', 'build': 'synthetic writer'}))
    monkeypatch.setattr(mod.builder, 'recipe_digest', lambda *args: 'a' * 64)
    calls = []
    class Oda:
        build = 'synthetic ODA'
        def read_dwg_many(self, paths):
            calls.append('oda')
            return {p: 'ODA refuses synthetic input' for p in paths}
    class Brics:
        build = 'synthetic BricsCAD'
        def read_dwg_many(self, paths):
            calls.append('bricscad')
            return {p: 'BricsCAD refuses synthetic input' for p in paths}
    monkeypatch.setattr(mod, 'Oda', Oda)
    monkeypatch.setattr(mod, 'BricsCad', Brics)
    monkeypatch.setattr(adapters, 'Oda', Oda)
    monkeypatch.setattr(adapters, 'BricsCad', Brics)
    source = tmp_path / 'input_2000_binary.dwg'
    source.write_bytes(b'AC1015synthetic DWG')
    dest = tmp_path / 'native/libredwg/probe_2000_binary.dwg'
    scratch = tmp_path / 'results/session/read'
    scratch.mkdir(parents=True)
    intent = {'intent_id': 'synthetic_probe', 'representation_id': 'default', 'expected': [
        {'id': 'probe.text', 'versions': ['AC1015', 'AC1032'], 'value': 'EXPECTED', 'tolerance': 0,
         'selector': {'kind': 'feature_attr', 'name': 'PROBE', 'table': 'TEXT', 'attr': 'text'}}]}
    return mod, adapters, source, dest, scratch, intent, calls


@pytest.mark.parametrize('outcome', ['opens', 'refuses', 'disabled'])
def test_A3_third_reader_scores_refuses_or_records_not_tried(reader_case, monkeypatch, outcome):
    """A3 tries AutoCAD after two refusals and records evidence for all three outcomes."""
    mod, adapters, source, dest, scratch, intent, calls = reader_case
    dialog = 'AutoCAD LT Message: Drawing file is not valid.'
    class Auto:
        build = 'synthetic LT 2027.1'
        def save_many(self, jobs):
            calls.append('autocad')
            results = {}
            for src, output, fmt, version, encoding in jobs:
                assert (fmt, version, encoding) == ('DXF', '2018', 'ASCII')
                if outcome == 'opens':
                    doc = ezdxf.new('R2018')
                    doc.modelspace().add_text('EXPECTED', dxfattribs={'layer': 'PROBE'})
                    doc.saveas(output)
                    results[output] = None
                else:
                    results[output] = dialog
            return results
    monkeypatch.setattr(adapters, 'AutoCad', Auto)
    monkeypatch.setattr(mod, 'AutoCad', Auto, raising=False)
    # This test checks reader order, not retries, so it pins one AutoCAD attempt.
    from programs.settings import SETTINGS
    monkeypatch.setitem(SETTINGS, 'autocad_read_attempts', 1)
    # The spec fixes the CLI spelling; this keyword is the proposed Python equivalent.
    kwargs = {'with_autocad': outcome != 'disabled'} if 'with_autocad' in inspect.signature(mod.score_file).parameters else {}
    checks, _ = mod.score_file(source, dest, intent, 'b' * 64, mod.Oda(), True, False, scratch, **kwargs)
    meta = json.loads(dest.with_suffix('.dwg.provenance.json').read_text())
    if outcome == 'disabled':
        assert calls == ['oda', 'bricscad']
        assert any('autocad' in str(reader).lower() for reader in meta.get('independent_readers_not_tried', [])), 'A3: disabled AutoCAD is explicitly untried'
    else:
        assert calls == ['oda', 'bricscad', 'autocad'], 'A3: AutoCAD is the third independent reader'
        refusals = meta['independent_readers_refused']
        assert {r['message'] for r in refusals} >= {'ODA refuses synthetic input', 'BricsCAD refuses synthetic input'}
        if outcome == 'opens':
            assert meta['scored_through'] == 'autocad synthetic LT 2027.1'
            assert len(checks) == 1 and checks[0]['field'] == 'probe.text'
            assert checks[0]['status'] == 'same' and checks[0]['actual'] == 'EXPECTED'
            assert checks[0]['converter'] == 'autocad synthetic LT 2027.1'
            assert len(refusals) == 2
        else:
            assert len(refusals) == 3 and any(r['message'] == dialog for r in refusals)
            assert len(checks) == 3 and all(r['status'] == 'refused' for r in checks)
            assert any(r['detail'] == dialog and r['converter'] == 'autocad synthetic LT 2027.1' for r in checks)


@pytest.mark.parametrize('filename', ['README.md', 'DESIGN.md'])
def test_A4_read_set_definition_states_both_exclusion_conditions(filename):
    """A4 places the all-refused and none-untried conditions beside the read-set definition."""
    import re
    paragraphs = (ROOT / filename).read_text().split('\n\n')
    definitions = [p.lower().replace('\n', ' ') for p in paragraphs if re.search(r'read[ -]set', p, re.I)]
    assert any('libredwg' in p and re.search(r'(every|all).*refus', p) and re.search(r'(none|no|empty).*untried|not.tried.*empty|no.*left.*untried', p)
               for p in definitions), f'A4: {filename} read-set definition lacks both sidecar membership conditions'


def test_A4_sidecar_membership_requires_all_refused_and_none_untried(tmp_path):
    """A4 keeps partial refusals in the read set when a reader opens or remains untried."""
    from generators.run_libredwg import summary
    rows = []
    for name, extra in [('excluded', {}), ('untried', {'independent_readers_not_tried': ['AutoCAD LT']}),
                        ('opened', {'scored_through': 'autocad synthetic LT'})]:
        rel = f'native/libredwg/{name}_2000_binary.dwg'
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'AC1015synthetic DWG')
        meta = {'independent_readers_refused': [{'reader': 'oda synthetic', 'message': 'refused'},
                                               {'reader': 'bricscad synthetic', 'message': 'refused'}], **extra}
        if name == 'excluded':
            meta['independent_readers_refused'].append({'reader': 'autocad synthetic', 'message': 'refused'})
            meta['independent_readers_not_tried'] = []
        path.with_suffix('.dwg.provenance.json').write_text(json.dumps(meta))
        rows.append({'file': rel, 'field': 'open', 'status': 'refused'})
    assert summary(tmp_path, rows, 1)['cells refused by every independent reader'] == 1, 'A4: only the fully tried, all-refused cell is outside the read set'


@pytest.mark.parametrize('surface', ['count', 'observations'])
def test_U1_unexplained_excludes_refusals_and_declared_gaps(tmp_path, monkeypatch, capsys, surface):
    """U1 counts and lists only ungapped differs and absent rows."""
    from generators import run_libredwg as mod
    rows = [{'file': 'native/libredwg/probe_2000_ASCII.dxf', 'intent_id': 'synthetic_probe',
             'field': field, 'status': status}
            for field, status in [('changed', 'differs'), ('missing', 'absent'), ('equal', 'same'),
                                  ('oda_open', 'refused'), ('writer_open', 'refused'), ('known', 'differs')]]
    results = tmp_path / 'results'
    results.mkdir()
    (results / 'native_libredwg_checks.json').write_text(json.dumps(rows))
    gap_path = tmp_path / 'native/libredwg/gaps.json'
    gap_path.parent.mkdir(parents=True)
    gap_path.write_text(json.dumps({'probe': [{'feature': 'known', 'reason': 'synthetic declared gap'}]}))
    monkeypatch.setattr(mod, 'topics', lambda *args: {})
    monkeypatch.setattr(mod, 'installation', lambda: (tmp_path, 'synthetic writer'))
    monkeypatch.setattr(mod, 'plan', lambda *args: {'resave': [], 'rescore': [], 'carried': []})
    monkeypatch.setattr(mod, 'Oda', lambda **kwargs: object())
    mod.main(root=tmp_path, launcher=object())
    if surface == 'count':
        assert 'LibreDWG: 2 unexplained rows' in capsys.readouterr().out, 'U1: refusal rows have a separate count'
    else:
        observed = json.loads((results / 'native_libredwg_observations.json').read_text())
        assert observed['unexplained'] == ['native/libredwg/probe_2000_ASCII.dxf|changed',
                                           'native/libredwg/probe_2000_ASCII.dxf|missing'], 'U1: refusal rows never enter unexplained observations'


def test_A3_runner_and_regeneration_expose_autocad_enable_option():
    """A3 exposes --with-autocad at both CLI entry points without launching them."""
    import ast
    def options(path):
        tree = ast.parse(path.read_text())
        return {arg.value for node in ast.walk(tree)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == 'add_argument'
                for arg in node.args if isinstance(arg, ast.Constant) and isinstance(arg.value, str)}
    assert '--with-autocad' in options(ROOT / 'generators/run_libredwg.py'), 'A3: LibreDWG runner lacks the AutoCAD enable option'
    assert '--with-autocad' in options(ROOT / 'regenerate.py'), 'A3: regeneration exposes the AutoCAD enable option'
