"""H1-H3 and HR1-HR7 contracts from SPEC.md's Hang round, using synthetic reader evidence."""
import ast
import hashlib
import json
import sys
from pathlib import Path
from types import ModuleType

import ezdxf
import pytest

from test_reader_requirements6 import reader_case
from test_run_libredwg import put_json, read_json

ROOT = Path(__file__).resolve().parents[1]
HANG = 'AutoCAD hung or did not reach the file: AutoCAD did not run the batch script'
DIALOG = 'AutoCAD LT Message: Drawing file is not valid.'


def auto_reader(monkeypatch, mod, adapters, answer):
    class Auto:
        build = 'synthetic LT'

        def save_many(self, jobs):
            results = {}
            for source, output, fmt, version, encoding in jobs:
                assert (fmt, version, encoding) == ('DXF', '2018', 'ASCII')
                if answer is None:
                    doc = ezdxf.new('R2018')
                    doc.modelspace().add_text('EXPECTED', dxfattribs={'layer': 'PROBE'})
                    doc.saveas(output)
                results[output] = answer
            return results
    monkeypatch.setattr(mod, 'AutoCad', Auto)
    monkeypatch.setattr(adapters, 'AutoCad', Auto)


def score(case):
    mod, adapters, source, dest, scratch, intent, calls = case
    rows, _ = mod.score_file(source, dest, intent, 'b' * 64, mod.Oda(), True,
                             False, scratch, with_autocad=True)
    for row in rows:
        row['file'] = dest.relative_to(mod.R).as_posix()
    return rows, read_json(dest.with_suffix('.dwg.provenance.json'))


def test_H1_autocad_hang_is_untried_not_refused(reader_case, monkeypatch):
    """H1 excludes a hung AutoCAD attempt from refusal evidence and all-refused counts."""
    mod, adapters, _, _, _, _, _ = reader_case
    auto_reader(monkeypatch, mod, adapters, HANG)
    rows, meta = score(reader_case)
    assert [r['reader'].split()[0] for r in meta['independent_readers_refused']] == ['oda', 'bricscad'], 'H1: a hang is not a refusal'
    assert meta['independent_readers_not_tried'] == ['autocad synthetic LT']
    assert len(rows) == 2 and all(r['status'] == 'refused' for r in rows)
    assert not any(r.get('converter', '').startswith('autocad ') for r in rows)
    assert mod.summary(mod.R, rows, 1)['cells refused by every independent reader'] == 0


def test_H1_bricscad_hang_is_untried_not_refused(reader_case, monkeypatch):
    """H1 applies the same untried rule to a BricsCAD hang even if AutoCAD refuses."""
    mod, adapters, _, _, _, _, _ = reader_case
    class Brics:
        build = 'synthetic BricsCAD'

        def read_dwg_many(self, paths):
            return {p: 'BricsCAD hung or did not reach the file' for p in paths}
    monkeypatch.setattr(mod, 'BricsCad', Brics)
    monkeypatch.setattr(adapters, 'BricsCad', Brics)
    auto_reader(monkeypatch, mod, adapters, DIALOG)
    rows, meta = score(reader_case)
    assert meta['independent_readers_not_tried'] == ['bricscad synthetic BricsCAD'], 'H1: BricsCAD never answers when it hangs'
    assert [r['reader'].split()[0] for r in meta['independent_readers_refused']] == ['oda', 'autocad']
    assert len(rows) == 2 and all(r['status'] == 'refused' for r in rows)
    assert not any(r.get('converter', '').startswith('bricscad ') for r in rows)
    assert mod.summary(mod.R, rows, 1)['cells refused by every independent reader'] == 0


def test_H1_autocad_dialog_refusal_keeps_result(reader_case, monkeypatch):
    """H1 preserves an actual AutoCAD refusal with dialog text and its refused row."""
    mod, adapters, _, _, _, _, _ = reader_case
    auto_reader(monkeypatch, mod, adapters, DIALOG)
    rows, meta = score(reader_case)
    assert meta['independent_readers_not_tried'] == []
    assert len(meta['independent_readers_refused']) == len(rows) == 3
    assert meta['independent_readers_refused'][-1] == {'reader': 'autocad synthetic LT', 'message': DIALOG}
    assert rows[-1]['detail'] == DIALOG and rows[-1]['status'] == 'refused'
    assert mod.summary(mod.R, rows, 1)['cells refused by every independent reader'] == 1


def test_H1_retry_scores_only_hung_cell_and_preserves_current_sibling(reader_case, monkeypatch):
    """H1 and HR7 drive main with real currency checks and preserve the current sibling."""
    mod, dest, sibling, intent = retry_case(reader_case, monkeypatch, 'autocad synthetic LT')
    before = (sibling.read_bytes(), sibling.with_suffix('.dwg.provenance.json').read_bytes())
    rel = dest.relative_to(mod.R).as_posix()
    sibling_rel = sibling.relative_to(mod.R).as_posix()
    work = mod.plan(root=mod.R, with_autocad=True)
    assert work['resave'] == [] and work['rescore'] == [rel], 'H1: hang schedules only this cell for a reader retry'
    assert work['carried'] == [sibling_rel]
    mod.main(root=mod.R, launcher=object(), with_autocad=True)
    updated = read_json(dest.with_suffix('.dwg.provenance.json'))
    assert updated['scored_through'] == 'autocad synthetic LT'
    assert updated['independent_readers_not_tried'] == []
    checks = [row for row in read_json(mod.R / 'results/native_libredwg_checks.json') if row['file'] == rel]
    assert len(checks) == 1 and checks[0]['status'] == 'same'
    assert checks[0]['actual'] == 'EXPECTED' and checks[0]['converter'] == 'autocad synthetic LT'
    assert (sibling.read_bytes(), sibling.with_suffix('.dwg.provenance.json').read_bytes()) == before, 'HR7: main preserves the current sibling drawing and sidecar'


def migration_case(root, hang=True):
    name = 'native/libredwg/probe_2000_binary.dwg'
    drawing = root / name
    drawing.parent.mkdir(parents=True, exist_ok=True)
    drawing.write_bytes(b'AC1015synthetic drawing')
    refusals = [{'reader': reader, 'message': message} for reader, message in (
        ('oda synthetic', 'synthetic ODA refusal'), ('bricscad synthetic', 'synthetic BricsCAD refusal'))]
    if hang:
        refusals.append({'reader': 'autocad synthetic LT', 'message': HANG})
    meta = dict(intent_id='synthetic_probe', representation_id='synthetic_probe_2000_binary_dwg',
                program='libredwg', build='synthetic-build', format='DWG', version='2000', encoding='binary',
                made_by=dict(script='generators/run_libredwg.py', input_digest=hashlib.sha256(b'synthetic-input').hexdigest()),
                ezdxf_based=False,
                content_digest=hashlib.sha256(drawing.read_bytes()).hexdigest(),
                digest_reader='sha256 file bytes', independent_readers_refused=refusals,
                independent_readers_not_tried=[])
    side = root / (name + '.provenance.json')
    put_json(side, meta)
    rows = [dict(file=name, intent_id='synthetic_probe', field='open', reader='ezdxf synthetic',
                 converter=r['reader'], status='refused', detail=r['message']) for r in refusals]
    # A hang belonging to another file remains outside this sidecar migration.
    rows.append(dict(file='native/libredwg/other_2007_binary.dwg', field='open', status='refused', detail=HANG))
    result = root / 'results/native_libredwg_checks.json'
    put_json(result, rows)
    return drawing, side, result, meta, rows


def migrate(root):
    from generators import run_libredwg as mod
    function = getattr(mod, 'reclassify_hangs', None)
    assert callable(function), 'H2: reclassify_hangs(root) is required'
    return function(root)


def forbid_tools(monkeypatch):
    from generators import run_libredwg as mod
    from programs import adapters
    def forbidden(*args, **kwargs):
        pytest.fail('H2: migration constructs or calls a program boundary')
    for owner in (mod, adapters):
        for name in ('LibreDwg', 'Oda', 'BricsCad', 'AutoCad'):
            monkeypatch.setattr(owner, name, forbidden)
    monkeypatch.setattr(mod, 'installation', forbidden)
    monkeypatch.setattr(mod, 'Launcher', forbidden)
    monkeypatch.setattr('programs.libredwg_launch.Launcher', forbidden)
    monkeypatch.setattr('generators.authoring_libredwg.installation', forbidden)


def test_H2_migration_moves_only_hangs_and_uses_shared_writer(tmp_path, monkeypatch):
    """H2 migrates matching hang evidence without changing drawing bytes or content digest."""
    drawing, side, result, meta, rows = migration_case(tmp_path)
    before = drawing.read_bytes()
    from checker import json_io
    from generators import run_libredwg as mod
    real = json_io.write_json
    writes = []
    def spy(path, value, **kwargs):
        writes.append(Path(path))
        return real(path, value, **kwargs)
    monkeypatch.setattr(json_io, 'write_json', spy)
    # Patch pre-bound aliases of the shared writer as well as its defining module.
    for key, value in list(vars(mod).items()):
        if value is real:
            monkeypatch.setattr(mod, key, spy)
    forbid_tools(monkeypatch)
    changed = migrate(tmp_path)
    assert isinstance(changed, list) and all(isinstance(path, str) for path in changed)
    assert set(changed) == {side.relative_to(tmp_path).as_posix(), result.relative_to(tmp_path).as_posix()}
    expected = dict(meta, independent_readers_refused=meta['independent_readers_refused'][:2],
                    independent_readers_not_tried=['autocad synthetic LT'])
    assert read_json(side) == expected
    assert read_json(result) == rows[:2] + rows[3:]
    assert drawing.read_bytes() == before
    assert set(writes) == {side, result}


def test_H2_second_call_is_byte_identical_and_returns_empty(tmp_path, monkeypatch):
    """H2 is idempotent, so a second migration rewrites no bytes."""
    drawing, side, result, _, _ = migration_case(tmp_path)
    forbid_tools(monkeypatch)
    migrate(tmp_path)
    before = [p.read_bytes() for p in (drawing, side, result)]
    assert migrate(tmp_path) == []
    assert [p.read_bytes() for p in (drawing, side, result)] == before


def test_H2_no_hang_sidecar_is_byte_identical(tmp_path, monkeypatch):
    """H2 leaves a sidecar without hang evidence byte-identical."""
    drawing, side, result, _, _ = migration_case(tmp_path, hang=False)
    before = [p.read_bytes() for p in (drawing, side, result)]
    forbid_tools(monkeypatch)
    from generators import run_libredwg as mod
    # A missing migration is a no-op only for this preservation contract.
    getattr(mod, 'reclassify_hangs', lambda root: [])(tmp_path)
    assert [p.read_bytes() for p in (drawing, side, result)] == before


def test_H2_flag_exits_after_migration_without_adapters(tmp_path, monkeypatch):
    """H2 exposes a standalone migration path that never reaches an adapter."""
    source = ROOT / 'generators/run_libredwg.py'
    tree = ast.parse(source.read_text())
    options = [a.value for n in ast.walk(tree) if isinstance(n, ast.Call)
               and isinstance(n.func, ast.Attribute) and n.func.attr == 'add_argument'
               for a in n.args if isinstance(a, ast.Constant)]
    assert '--reclassify-hangs' in options, 'H2: standalone migration flag is required'
    assert any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
               and n.func.id == 'reclassify_hangs' for n in ast.walk(tree)), 'H2: flag must call migration'
    migration_case(tmp_path)
    forbid_tools(monkeypatch)
    monkeypatch.setattr(sys, 'argv', [str(source), '--reclassify-hangs'])
    # The temporary __file__ roots the CLI at the isolated synthetic repository.
    namespace = {'__name__': '__main__', '__file__': str(tmp_path / 'generators/run_libredwg.py')}
    try:
        exec(compile(tree, str(source), 'exec'), namespace)
    except SystemExit as exc:
        assert exc.code in (None, 0)
    assert read_json(tmp_path / 'native/libredwg/probe_2000_binary.dwg.provenance.json')['independent_readers_not_tried'] == ['autocad synthetic LT']


def test_H2_normal_run_migrates_before_installation(tmp_path, monkeypatch):
    """H2 migrates at startup even when program installation prevents further work."""
    _, side, _, _, _ = migration_case(tmp_path)
    from generators import run_libredwg as mod
    monkeypatch.setattr(mod, 'topics', lambda *args: {})
    class Stop(Exception):
        pass
    def installation():
        raise Stop()
    monkeypatch.setattr(mod, 'installation', installation)
    with pytest.raises(Stop):
        mod.main(root=tmp_path, launcher=object())
    assert read_json(side)['independent_readers_not_tried'] == ['autocad synthetic LT'], 'H2: startup migration precedes installation'


def artifact_check(root, monkeypatch, no_cad):
    """Run the checker source in a temp root with unrelated checks and runners stubbed."""
    import checker.derived as derived
    import checker.scoring as scoring
    import checker.native_audit as audit
    import checker.native_gaps as gaps
    monkeypatch.setattr(derived, 'DERIVED', [])
    monkeypatch.setattr(derived, 'rebuild', lambda root: None)
    monkeypatch.setattr(scoring, 'current', lambda *args, **kwargs: True)
    monkeypatch.setattr(scoring, 'stamp', lambda *args: 'synthetic stamp')
    monkeypatch.setattr(audit, 'check_native_audits', lambda root: [])
    monkeypatch.setattr(gaps, 'check_native_gaps', lambda root: [])
    # Empty native folders need no runner internals. Stubs prevent excluded imports.
    for name in ('run_autocad', 'run_bricscad', 'run_cadcraft', 'run_libredwg'):
        module = ModuleType('generators.' + name)
        for cls in ('AutoCad', 'BricsCad', 'CadCraft', 'LibreDwg'):
            setattr(module, cls, object)
        monkeypatch.setitem(sys.modules, module.__name__, module)
        monkeypatch.setattr('generators.' + name, module, raising=False)
    put_json(root / 'results/audits.json', [dict(errors=0, fixes=0)] * 77)
    put_json(root / 'results/checks.json', [])
    put_json(root / 'results/digest_evidence.json', [dict(equal=True, one_field_changes_digest=True)] * 13)
    (root / 'README.md').write_text('Synthetic readme\n')
    path = ROOT / 'checker/check_artifacts.py'
    monkeypatch.setattr(sys, 'argv', [str(path)] + (['--no-cad'] if no_cad else []))
    namespace = {'__name__': '__main__', '__file__': str(root / 'checker/check_artifacts.py')}
    try:
        exec(compile(path.read_text(), str(path), 'exec'), namespace)
    except SystemExit as exc:
        return exc.code
    return 0


@pytest.mark.parametrize('no_cad', [False, True])
@pytest.mark.parametrize('stream', ['native_libredwg_checks.json', 'cross_synthetic_checks.json'])
def test_H3_any_published_hang_fails_with_diagnostic(tmp_path, monkeypatch, capsys, no_cad, stream):
    """H3 rejects a hang in any checks stream, including --no-cad, with retry guidance."""
    name = 'native/libredwg/probe_2000_binary.dwg'
    # H3 covers any row status, so this deliberately uses a field-score status.
    put_json(tmp_path / 'results' / stream, [dict(file=name, intent_id='synthetic_probe',
             field='open', status='same', detail=HANG)])
    status = artifact_check(tmp_path, monkeypatch, no_cad)
    output = capsys.readouterr().out
    assert status != 0, 'H3: published hang must fail artifact checking'
    assert 'results/' + stream in output and name in output
    assert 'hang' in output.lower() or 'hung' in output.lower()
    assert 'python ' in output and ('regenerate.py' in output or 'run_' in output)


def test_H3_without_hang_passes(tmp_path, monkeypatch):
    """H3 accepts the same synthetic results stream when it has no hang row."""
    put_json(tmp_path / 'results/native_libredwg_checks.json', [])
    assert artifact_check(tmp_path, monkeypatch, True) == 0


def test_H3_migrated_untried_sidecar_is_valid_refusal_evidence(tmp_path):
    """H3 accepts two matched refusals with AutoCAD untried after H2 migration."""
    _, side, result, _, _ = migration_case(tmp_path)
    migrate(tmp_path)
    from checker.refused_outputs import refused_outputs
    rows = read_json(result)
    assert read_json(side)['independent_readers_not_tried'] == ['autocad synthetic LT']
    assert refused_outputs(tmp_path, rows) == []
    put_json(result, rows[1:])
    assert refused_outputs(tmp_path, rows[1:]) == ['native/libredwg/probe_2000_binary.dwg'], 'H3: each listed refusal still requires a matching row'


def retry_case(case, monkeypatch, untried):
    """Supply real input digests and score stamps with fake program boundaries."""
    from checker.scoring import annotate, stamp_refusal
    from generators import autolisp
    mod, adapters, source, dest, scratch, intent, _ = case
    root = mod.R
    put_json(root / 'intent' / (intent['intent_id'] + '.json'), intent)
    put_json(root / 'generators/libredwg/probe.json', {'synthetic': True})
    for name in ('generators/authoring_libredwg.py', 'generators/authoring_common.py', 'generators/run_libredwg.py', 'native/ezdxf/J_img.png'):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'synthetic input')
    monkeypatch.setitem(autolisp.TOPICS, 'probe', intent['intent_id'])
    monkeypatch.setattr(mod, 'topics', lambda *args: {'probe': intent['intent_id']})
    inp = mod.inputs(root, intent['intent_id'], 'probe')
    auto_reader(monkeypatch, mod, adapters, HANG)
    rows, _ = mod.score_file(source, dest, intent, inp, mod.Oda(), True, False, scratch, with_autocad=True)
    side = dest.with_suffix('.dwg.provenance.json')
    meta = read_json(side)
    meta['independent_readers_not_tried'] = [untried]
    meta['independent_readers_refused'] = [r for r in meta['independent_readers_refused'] if r['reader'] != untried]
    put_json(side, meta)
    rows = [r for r in rows if r.get('converter') != untried]
    for row in rows:
        row['file'] = dest.relative_to(root).as_posix()
    stamp_refusal(rows, inp, mod.LibreDwg.build)
    sibling = dest.with_name('probe_2007_binary.dwg')
    sibling.write_bytes(b'AC1021synthetic current drawing')
    sibling_meta = dict(meta, independent_readers_not_tried=[], scored_through='autocad synthetic LT')
    put_json(sibling.with_suffix('.dwg.provenance.json'), sibling_meta)
    sibling_rows = [dict(file=sibling.relative_to(root).as_posix(), intent_id=intent['intent_id'],
                         status='same', field='probe.text', reader='ezdxf ' + ezdxf.__version__,
                         converter='autocad synthetic LT', actual='EXPECTED')]
    annotate(sibling_rows, root, intent['intent_id'], 'libredwg', 'autocad')
    put_json(root / 'results/native_libredwg_checks.json', rows + sibling_rows)
    monkeypatch.setattr(mod, '_outputs', lambda *args: [dest, sibling])
    monkeypatch.setattr(mod.builder, 'build_topic', lambda topic, intent, version, root: {'FILEHEADER': {'version': mod.VERSIONS[version]}})
    monkeypatch.setattr(mod.builder, 'check_document', lambda doc: None)
    monkeypatch.setattr(mod, 'installation', lambda: (root, mod.LibreDwg.build))
    monkeypatch.setattr(mod, 'self_read', lambda *args: None)
    original_oda = mod.Oda
    monkeypatch.setattr(mod, 'Oda', lambda **kwargs: original_oda())
    def fake_step(launcher, prefix, staging, tool, args, *rest):
        output = Path(args[args.index('-o') + 1])
        output.write_bytes(b'AC1015synthetic rebuilt drawing')
        return output
    monkeypatch.setattr(mod, 'run_step', fake_step)
    auto_reader(monkeypatch, mod, adapters, None)
    return mod, dest, sibling, intent


@pytest.mark.parametrize('changed_file', ['sidecar', 'results'])
def test_HR1_migration_uses_two_space_json_format(tmp_path, monkeypatch, changed_file):
    """HR1 keeps migrated JSON byte-compatible with the runner's shared writer."""
    _, side, result, _, _ = migration_case(tmp_path)
    forbid_tools(monkeypatch)
    migrate(tmp_path)
    path = side if changed_file == 'sidecar' else result
    assert path.read_bytes() == (json.dumps(read_json(path), indent=2) + '\n').encode(), 'HR1: changed JSON uses indent=2 and a final newline'


def test_HR2_flag_holds_native_folder_lock_during_migration(tmp_path, monkeypatch):
    """HR2 serializes standalone migration with normal LibreDWG native runs."""
    from contextlib import contextmanager
    from programs import folder_lock
    from checker import json_io
    _, side, _, _, _ = migration_case(tmp_path)
    events, held = [], []
    @contextmanager
    def lock(folder, shared=False):
        assert Path(folder) == tmp_path / 'native/libredwg'
        assert not shared, 'HR2: migration requires the exclusive native lock'
        events.append('enter')
        held.append(True)
        try:
            yield
        finally:
            held.pop()
            events.append('exit')
    real_write = json_io.write_json
    def write(path, value, **kwargs):
        assert held, 'HR2: migration writes occur under the native folder lock'
        return real_write(path, value, **kwargs)
    monkeypatch.setattr(folder_lock, 'folder_lock', lock)
    monkeypatch.setattr(json_io, 'write_json', write)
    forbid_tools(monkeypatch)
    source = ROOT / 'generators/run_libredwg.py'
    monkeypatch.setattr(sys, 'argv', [str(source), '--reclassify-hangs'])
    try:
        exec(compile(source.read_text(), str(source), 'exec'),
             {'__name__': '__main__', '__file__': str(tmp_path / 'generators/run_libredwg.py')})
    except SystemExit as exc:
        assert exc.code in (None, 0)
    assert events == ['enter', 'exit'], 'HR2: the flag acquires and releases the native lock'
    assert read_json(side)['independent_readers_not_tried'] == ['autocad synthetic LT']


@pytest.mark.parametrize('identity', ['reader', 'converter'])
def test_HR3_migration_heals_leftover_rows_without_sidecar_change(tmp_path, monkeypatch, identity):
    """HR3 heals a crash after sidecar publication and matches either reader identity."""
    _, side, result, meta, rows = migration_case(tmp_path)
    meta.update(independent_readers_refused=meta['independent_readers_refused'][:2],
                independent_readers_not_tried=['autocad synthetic LT'])
    put_json(side, meta)
    leftover = dict(rows[2])
    leftover.pop('converter')
    leftover[identity] = 'autocad synthetic LT'
    # An unmatched hung reader is outside this migration's evidence.
    unmatched = dict(leftover, reader='bricscad synthetic', converter='bricscad synthetic')
    put_json(result, rows[:2] + [leftover, unmatched] + rows[3:])
    before = side.read_bytes()
    forbid_tools(monkeypatch)
    assert migrate(tmp_path) == ['results/native_libredwg_checks.json'], 'HR3: an already migrated sidecar still removes matching hang rows'
    assert read_json(result) == rows[:2] + [unmatched] + rows[3:]
    assert side.read_bytes() == before
    after = result.read_bytes()
    assert migrate(tmp_path) == []
    assert result.read_bytes() == after


@pytest.mark.parametrize('untried,enabled,expected', [
    ('bricscad synthetic BricsCAD', False, 'rescore'),
    ('autocad synthetic LT', False, 'carried'),
    ('autocad synthetic LT', True, 'rescore'),
])
def test_HR4_plan_retries_only_enabled_untried_readers(reader_case, monkeypatch, untried, enabled, expected):
    """HR4 retries enabled readers by rescoring while carrying the current sibling."""
    mod, dest, sibling, _ = retry_case(reader_case, monkeypatch, untried)
    work = mod.plan(root=mod.R, with_autocad=enabled)
    rel, other = [p.relative_to(mod.R).as_posix() for p in (dest, sibling)]
    assert work['resave'] == [], 'HR4: reader retries never rebuild the topic'
    assert work['rescore'] == ([rel] if expected == 'rescore' else [])
    assert set(work['carried']) == ({other} if expected == 'rescore' else {rel, other})


@pytest.mark.parametrize('reader,converter,command', [
    ('libredwg synthetic writer', None, 'python generators/run_libredwg.py'),
    ('ezdxf synthetic', 'autocad synthetic LT', 'python generators/run_libredwg.py --with-autocad'),
    ('ezdxf synthetic', 'bricscad synthetic', 'python generators/run_libredwg.py'),
])
def test_HR5_hang_diagnostic_names_exact_retry_command(tmp_path, monkeypatch, capsys, reader, converter, command):
    """HR5 enables AutoCAD only when the hung attempt uses the AutoCAD converter."""
    name = 'native/libredwg/probe_2000_binary.dwg'
    put_json(tmp_path / 'results/native_libredwg_checks.json', [dict(
        file=name, field='open', status='refused', reader=reader, converter=converter, detail=HANG)])
    assert artifact_check(tmp_path, monkeypatch, True) != 0
    lines = capsys.readouterr().out.splitlines()
    diagnostic = [line for line in lines if name in line and ('hung' in line.lower() or 'hang' in line.lower())]
    assert diagnostic, 'HR5: the failure identifies the hung drawing'
    assert any(line.rstrip().endswith(command) for line in diagnostic), 'HR5: the exact retry command matches the attempt'


def test_HR6_migration_removes_empty_refusal_key(tmp_path, monkeypatch):
    """HR6 removes an empty refusal list when the only reader never answers."""
    _, side, result, meta, rows = migration_case(tmp_path)
    meta['independent_readers_refused'] = meta['independent_readers_refused'][2:]
    put_json(side, meta)
    put_json(result, rows[2:3])
    forbid_tools(monkeypatch)
    migrate(tmp_path)
    updated = read_json(side)
    assert 'independent_readers_refused' not in updated, 'HR6: no empty refusal key remains'
    assert updated['independent_readers_not_tried'] == ['autocad synthetic LT']
    assert read_json(result) == []
