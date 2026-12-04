"""Independent review decisions, using synthetic files and fake reader boundaries."""
import ast
import json
from pathlib import Path
import runpy
import sys
import types

import ezdxf
import pytest

from test_run_libredwg import corpus, run_case, put_json, read_json, ROOT
from test_libredwg_gaps import gap_root, gap_checker


def test_B1_guard_ignores_other_results(tmp_path):
    """Unrelated result streams cannot invalidate LibreDWG refusal evidence."""
    from checker.refused_outputs import refused_outputs
    name = 'native/libredwg/blocks_2000_binary.dwg'
    drawing = tmp_path / name
    drawing.parent.mkdir(parents=True)
    drawing.write_bytes(b'AC1015synthetic')
    put_json(Path(str(drawing) + '.provenance.json'), dict(
        content_digest='a' * 64, digest_reader='libredwg synthetic (self-read)',
        independent_readers_refused=[dict(reader='oda synthetic', message='refuses')]))
    own = [dict(file=name, field='open', status='refused', reader='oda synthetic', detail='refuses')]
    put_json(tmp_path / 'results/native_libredwg_checks.json', own)
    assert refused_outputs(tmp_path, own) == []
    assert refused_outputs(tmp_path, [dict(file='native/ezdxf/synthetic.dxf', status='same')]) == []


@pytest.mark.parametrize('structure', ['CLASSES', 'MTEXT'])
def test_B3_r12_newer_structure_is_writer_failure_and_removed(corpus, structure):
    """R13 structures in an R12 envelope are writer defects, even without BLOCK_RECORD."""
    root, prefix, _ = corpus
    path = prefix / 'fixtures/R12_ASCII.dxf'
    data = path.read_bytes()
    if structure == 'CLASSES':
        data = data.replace(b'  0\nEOF', b'  0\nSECTION\n  2\nCLASSES\n  0\nENDSEC\n  0\nEOF')
    else:
        data = data.replace(b'  0\nLINE\n', b'  0\nMTEXT\n')
    assert structure.encode() in data and b'BLOCK_RECORD' not in data
    path.write_bytes(data)
    rows = run_case(corpus)
    selected = [r for r in rows if '_R12_' in r['file']]
    assert selected and all(r['status'] == 'refused' and r['reader'].startswith('libredwg ') for r in selected)
    assert not (root / 'native/libredwg/blocks_R12_ASCII.dxf').exists()


@pytest.mark.parametrize('selfread', [False, True])
def test_B3_every_retained_unreadable_file_has_sidecar(corpus, monkeypatch, selfread):
    """Both independent refusals retain a digest sidecar, with byte hashing as fallback."""
    from programs.adapters import BricsCad
    from checker.core import digest
    import hashlib
    root, prefix, mod = corpus
    monkeypatch.setattr(mod.Oda, 'read_dwg_many', lambda self, paths: {p: 'synthetic ODA refusal' for p in paths})
    monkeypatch.setattr(BricsCad, 'read_dwg_many', lambda self, paths: {p: 'synthetic BricsCAD refusal' for p in paths})
    rows = run_case(corpus, 'selfread_ok' if selfread else 'ok')
    for version in ('2000', '2004', '2007', '2010', '2013', '2018'):
        drawing = root / f'native/libredwg/blocks_{version}_binary.dwg'
        assert drawing.is_file()
        sidecar = Path(str(drawing) + '.provenance.json')
        assert sidecar.is_file(), 'Every retained drawing needs provenance'
        meta = read_json(sidecar)
        expected = digest(ezdxf.readfile(prefix / 'fixtures/2018_ASCII.dxf')) if selfread else hashlib.sha256(drawing.read_bytes()).hexdigest()
        assert meta['content_digest'] == expected
        assert ('self' in meta['digest_reader'].lower()) if selfread else ('sha256' in meta['digest_reader'].lower())
        assert all(r['status'] == 'refused' for r in rows if Path(r['file']).name == drawing.name)


def test_B4_results_details_scrub_reader_paths(corpus, monkeypatch):
    """A reader's local filename must not survive publication in result details."""
    original = ezdxf.readfile
    def read(path, *args, **kwargs):
        if Path(path).parent.name == 'read':
            raise OSError("File '/home/synthetic/private/stage/output.dxf' is not a DXF file")
        return original(path, *args, **kwargs)
    monkeypatch.setattr(ezdxf, 'readfile', read)
    rows = run_case(corpus)
    details = [r['detail'] for r in rows if 'is not a DXF' in r.get('detail', '')]
    assert details
    assert all('/home/' not in detail and '/private/' not in detail and '<out>' in detail for detail in details)


def test_B4_capabilities_evidence_has_no_local_paths():
    """Published evidence references must be portable and must not reveal local paths."""
    from programs.privacy import scan_local_paths
    assert scan_local_paths((ROOT / 'programs/CAPABILITIES.md').read_bytes()) == []


def test_S1_binary_conversion_refusal_keeps_direct_rows(corpus, monkeypatch):
    """A failed secondary route cannot erase measurements from the direct reader."""
    _, _, mod = corpus
    monkeypatch.setattr(mod.Oda, 'save_many', lambda self, jobs: {j[1]: 'synthetic conversion refusal' for j in jobs})
    rows = run_case(corpus)
    selected = [r for r in rows if r['file'].endswith('blocks_2000_binary.dxf')]
    assert any(r['status'] != 'refused' and not r.get('converter') for r in selected)
    assert any(r['status'] == 'refused' and r.get('converter') for r in selected)


@pytest.mark.parametrize('oda_opens', [False, True])
def test_S2_failed_selfread_consults_independent_readers(corpus, monkeypatch, oda_opens):
    """A self-read parse failure cannot bypass either available independent reader."""
    from programs.adapters import BricsCad
    _, prefix, mod = corpus
    seen = {'oda': [], 'bricscad': []}
    def reader(label, opens):
        def read(self, paths):
            seen[label].extend(Path(p).name for p in paths)
            return {p: ezdxf.readfile(prefix / 'fixtures/2018_ASCII.dxf') if opens else 'synthetic refusal' for p in paths}
        return read
    monkeypatch.setattr(mod.Oda, 'read_dwg_many', reader('oda', oda_opens))
    monkeypatch.setattr(BricsCad, 'read_dwg_many', reader('bricscad', True))
    monkeypatch.setattr(ezdxf, 'read', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('synthetic self-read parse failure')))
    rows = run_case(corpus, 'selfread_ok')
    assert len(seen['oda']) == 6
    if not oda_opens:
        assert len(seen['bricscad']) == 6
    assert any(r['file'].endswith('.dwg') and r['status'] != 'refused' for r in rows)


def test_S3_handle_renumbering_is_not_second_construction(gap_root):
    """Moving handles changes identity only, so it cannot establish a second construction."""
    from generators.libredwg.variants import shifted_handles
    root, entry, _ = gap_root
    graph = {'HEADER': {}, 'OBJECTS': [{'object': 'LINE', 'handle': [0, 1, 1, 1], 'start': [0, 0, 0], 'end': [1, 0, 0]}]}
    put_json(root / entry['evidence']['attempts'][0]['recipe'], graph)
    put_json(root / entry['evidence']['attempts'][1]['recipe'], shifted_handles(graph))
    assert gap_checker()(root), 'Handle-only variants must be rejected as duplicate constructions'


def test_S4_gap_gate_checks_uncited_marked_rows(gap_root):
    """An uncited DWG loss with a passing ASCII witness cannot inherit a writer gap."""
    root, entry, rows = gap_root
    entry.pop('formats')
    rows[0]['file'] = 'native/libredwg/blocks_2004_ASCII.dxf'
    entry['versions'].append('2004')
    entry['evidence']['rows'] = [{k: rows[0][k] for k in ('file', 'field', 'status')}]
    rows.append(dict(file='native/libredwg/blocks_2000_binary.dwg', field='X', status='differs'))
    from generators.run_libredwg import mark_gaps
    mark_gaps(rows, [entry])
    assert rows[-1].get('gap')
    put_json(root / 'native/libredwg/gaps.json', {'blocks': [entry]})
    put_json(root / 'results/native_libredwg_checks.json', rows)
    assert gap_checker()(root)


@pytest.mark.parametrize('site', ['tuple', 'runner_map'])
def test_S5_registry_detects_removed_registration(monkeypatch, site):
    """A remaining unrelated option-map key cannot hide a removed registration site."""
    from programs import native_registry as registry
    original = registry._tree
    tree = original('checker/check_artifacts.py')
    removed = []
    for node in ast.walk(tree):
        if site == 'tuple' and isinstance(node, ast.For) and isinstance(node.target, ast.Name) and node.target.id == 'native_program':
            for element in list(node.iter.elts):
                if isinstance(element, ast.Constant) and element.value == 'libredwg':
                    node.iter.elts.remove(element)
                    removed.append(True)
        if site == 'runner_map' and isinstance(node, ast.FunctionDef) and node.name == 'check_native_sidecars':
            for child in ast.walk(node):
                if isinstance(child, ast.Dict):
                    for i in reversed(range(len(child.keys))):
                        if isinstance(child.keys[i], ast.Constant) and child.keys[i].value == 'libredwg':
                            child.keys.pop(i)
                            child.values.pop(i)
                            removed.append(True)
    assert removed
    monkeypatch.setattr(registry, '_tree', lambda name: tree if name == 'checker/check_artifacts.py' else original(name))
    assert not registry.native_sites()['check_artifacts']('libredwg')


def test_S6_fake_tool_timeout_has_startup_margin(corpus):
    """Normal fake subprocesses need at least two seconds to avoid load-dependent failures."""
    from programs.settings import SETTINGS
    assert SETTINGS['libredwg_timeout_seconds'] >= 2


def test_S7_unexpected_authoring_error_is_unclassified(corpus):
    """An unexpected launch failure stops the run; it is not written as a drawing refusal."""
    from programs.libredwg_launch import Launcher
    root, _, mod = corpus
    class BrokenLauncher(Launcher):
        def run(self, argv, cwd, env, timeout):
            if Path(argv[0]).name == 'dwgwrite' and 'r2000' in argv:
                raise PermissionError('synthetic executable refusal')
            return super().run(argv, cwd, env, timeout)
    with pytest.raises(RuntimeError, match='synthetic executable refusal'):
        mod.main(intent_id='background_blocks', root=root, launcher=BrokenLauncher())
    results = root / 'results/native_libredwg_checks.json'
    rows = read_json(results) if results.exists() else []
    assert not any('unclassified' in str(r.get('detail')) for r in rows), 'no unclassified refusal is written'
    assert not any(r['status'] == 'refused' for r in rows)


def artifact_fixture(tmp_path, monkeypatch, argv=(), extra_rows=None):
    """Execute the release gate on a fixture root; stub unrelated programs before imports."""
    import generators
    from programs.adapters import LibreDwg
    from checker.core import digest
    from programs.settings import SETTINGS
    monkeypatch.setitem(SETTINGS, 'libredwg_prefix', str(tmp_path / 'absent-installation'))
    def module(name, **values):
        obj = types.ModuleType(name)
        obj.__dict__.update(values)
        monkeypatch.setitem(sys.modules, name, obj)
        parent, _, child = name.rpartition('.')
        if parent == 'generators':
            monkeypatch.setattr(generators, child, obj, raising=False)
        return obj
    # None of these stubs loads a CAD adapter runner from disk.
    for program, writer_name in [('autocad', 'AutoCad'), ('bricscad', 'BricsCad'), ('cad' + 'craft', 'CadCraft')]:
        module('generators.run_' + program, TOPICS={}, topics=lambda root: {},
               **{writer_name: types.SimpleNamespace(build='synthetic')})
    module('generators.run_cross', PAIRS=[])
    module('generators.run_libredwg', TOPICS={'blocks': 'background_blocks'},
           topics=lambda root: {'blocks': 'background_blocks'}, inputs=lambda *a: 'synthetic-input',
           _outputs=lambda root, topic: [root / 'native/libredwg/blocks_2000_ASCII.dxf'], LibreDwg=LibreDwg)
    module('checker.derived', DERIVED=[], rebuild=lambda destination: None)
    module('checker.scoring', current=lambda *a, **k: True, stamp=lambda *a: {},
           native_input=lambda *a, **k: None)
    for folder in ('checker', 'results', 'native/libredwg', 'programs'):
        (tmp_path / folder).mkdir(parents=True, exist_ok=True)
    script = tmp_path / 'checker/check_artifacts.py'
    script.write_bytes((ROOT / 'checker/check_artifacts.py').read_bytes())
    (tmp_path / 'README.md').write_text('Synthetic fixture\n')
    put_json(tmp_path / 'results/audits.json', [dict(errors=0, fixes=0)] * 77)
    put_json(tmp_path / 'results/checks.json', extra_rows or [])
    put_json(tmp_path / 'results/digest_evidence.json', [dict(equal=True, one_field_changes_digest=True)] * 13)
    drawing = tmp_path / 'native/libredwg/blocks_2000_ASCII.dxf'
    doc = ezdxf.new('R2000')
    doc.saveas(drawing)
    # The committed recipe digest is exercised while unrelated regeneration stays disabled.
    recipe = tmp_path / 'generators/libredwg/blocks.py'
    recipe.parent.mkdir(parents=True)
    recipe.write_text('# Synthetic recipe\n')
    from generators.libredwg import builder
    monkeypatch.setattr(builder, 'recipe_digest', lambda *a: 'synthetic-recipe')
    put_json(Path(str(drawing) + '.provenance.json'), dict(
        program='libredwg', ezdxf_based=False, build='0.15 synthetic provenance',
        intent_id='background_blocks', content_digest=digest(ezdxf.readfile(drawing)),
        made_by=dict(script='generators/run_libredwg.py', input_digest='synthetic-input',
                     recipe='generators/libredwg/blocks.py', recipe_digest='synthetic-recipe')))
    # An empty comparison is published with its scores record (S1), so the sidecar agrees with its results.
    put_json(tmp_path / 'results/native_libredwg_checks.scores.json', {
        'native/libredwg/blocks_2000_ASCII.dxf': dict(scored_with='synthetic', reader=None, converter=None,
                                                     read_input_digest=None)})
    monkeypatch.setattr(sys, 'argv', [str(script), *argv])
    try:
        runpy.run_path(str(script), run_name='__main__')
    except SystemExit as exc:
        return exc.code
    return 0


@pytest.mark.parametrize('no_cad', [False, True])
def test_B5_artifact_gate_without_libredwg(tmp_path, monkeypatch, capsys, no_cad):
    """Provenance verification must work without launching an installed writer for its build."""
    code = artifact_fixture(tmp_path, monkeypatch, ['--no-cad'] if no_cad else [])
    output = capsys.readouterr().out
    assert code == 0, output


def test_B4_release_gate_scans_result_details(tmp_path, monkeypatch, capsys):
    """The release privacy gate must reject a path leak that exists only in result text."""
    from programs.adapters import LibreDwg
    monkeypatch.setattr(LibreDwg, 'build', '0.15 synthetic provenance')
    row = dict(file='native/ezdxf/synthetic.dxf', intent_id='synthetic', field='open',
               status='same', detail='/home/synthetic/private/output.dxf')
    code = artifact_fixture(tmp_path, monkeypatch, extra_rows=[row])
    output = capsys.readouterr().out
    assert code == 1 and ('local path' in output.lower() or 'privacy' in output.lower()), output


def test_decision_docs_report_measured_limits():
    """Documentation must name the measured writer and avoid promising binary R12."""
    text = (ROOT / 'README.md').read_text()
    measured = next(line for line in text.splitlines() if line.startswith('Measured with'))
    assert 'LibreDWG' in measured
    assert 'ASCII and binary DXF R12 through 2018' not in text
    assert 'independent DWG release measurements are pending' not in text


def test_minor_cli_version_is_forwarded():
    """The parsed version option must reach the runner instead of being silently ignored."""
    tree = ast.parse((ROOT / 'generators/run_libredwg.py').read_text())
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Name) and node.func.id == 'main']
    assert calls and any(isinstance(node, ast.Attribute) and node.attr == 'version'
                         for call in calls for node in ast.walk(call))


def test_B1_artifact_gate_uses_only_own_results(tmp_path, monkeypatch, capsys):
    """Two results files must not make valid self-read evidence fail once per stream."""
    from programs.adapters import LibreDwg
    monkeypatch.setattr(LibreDwg, 'build', '0.15 synthetic provenance')
    drawing = tmp_path / 'native/libredwg/blocks_2000_binary.dwg'
    drawing.parent.mkdir(parents=True)
    drawing.write_bytes(b'AC1015synthetic')
    put_json(Path(str(drawing) + '.provenance.json'), dict(
        program='libredwg', ezdxf_based=False, build='0.15 synthetic provenance',
        intent_id='background_blocks', content_digest='a' * 64,
        digest_reader='libredwg synthetic (self-read)',
        made_by=dict(script='generators/run_libredwg.py', input_digest='synthetic-input',
                     recipe='generators/libredwg/blocks.py', recipe_digest='synthetic-recipe'),
        independent_readers_refused=[dict(reader='oda synthetic', message='synthetic refusal')]))
    put_json(tmp_path / 'results/native_libredwg_checks.json', [dict(
        file=drawing.relative_to(tmp_path).as_posix(), intent_id='background_blocks', field='open',
        status='refused', reader='ezdxf synthetic', converter='oda synthetic', detail='synthetic refusal')])
    code = artifact_fixture(tmp_path, monkeypatch, ['--no-cad'], extra_rows=[dict(
        file='native/ezdxf/synthetic.dxf', intent_id='synthetic', field='X', status='same')])
    output = capsys.readouterr().out
    assert code == 0, output


def test_B3_artifact_gate_rejects_orphan(tmp_path, monkeypatch, capsys):
    """A drawing without provenance must fail the artifact gate even when CAD is disabled."""
    from programs.adapters import LibreDwg
    monkeypatch.setattr(LibreDwg, 'build', '0.15 synthetic provenance')
    orphan = tmp_path / 'native/libredwg/blocks_2004_ASCII.dxf'
    orphan.parent.mkdir(parents=True)
    ezdxf.new('R2004').saveas(orphan)
    code = artifact_fixture(tmp_path, monkeypatch, ['--no-cad'])
    output = capsys.readouterr().out
    assert code == 1 and 'blocks_2004_ASCII.dxf.provenance.json' in output, output


def test_B3_dxf_reader_failure_never_leaves_orphan(corpus, monkeypatch):
    """A valid DXF envelope with a reader failure still needs provenance when retained."""
    original = ezdxf.readfile
    def read(path, *args, **kwargs):
        if Path(path).name == 'blocks_2000_ASCII.dxf' and Path(path).parent.name == '2000-1':
            raise AttributeError('synthetic independent reader limitation')
        return original(path, *args, **kwargs)
    monkeypatch.setattr(ezdxf, 'readfile', read)
    run_case(corpus)
    drawing = corpus[0] / 'native/libredwg/blocks_2000_ASCII.dxf'
    assert drawing.is_file(), 'A valid container remains evidence under the conductor decision'
    assert Path(str(drawing) + '.provenance.json').is_file()


def test_B3_audit_reports_unreadable_dxf_without_crashing(tmp_path, monkeypatch):
    """An unreadable retained drawing must produce an audit finding instead of an exception."""
    from checker.native_audit import check_native_audits
    drawing = tmp_path / 'native/libredwg/blocks_R12_ASCII.dxf'
    drawing.parent.mkdir(parents=True)
    drawing.write_bytes(b'synthetic unreadable DXF')
    def read(path):
        raise AttributeError('synthetic parser structure error')
    monkeypatch.setattr(ezdxf, 'readfile', read)
    failures = check_native_audits(tmp_path)
    assert failures and failures[0][0] == drawing


def test_S9_shared_oda_error_text_is_preserved(tmp_path, monkeypatch):
    """LibreDWG integration cannot change error strings used by existing ODA callers."""
    from programs.adapters import Oda
    source = tmp_path / 'synthetic.dwg'
    source.write_bytes(b'AC1015synthetic')
    monkeypatch.setattr(Oda, 'save_many', lambda self, jobs: {job[1]: None for job in jobs})
    def read(path):
        raise ValueError('synthetic decode failure')
    monkeypatch.setattr(ezdxf, 'readfile', read)
    assert Oda(scratch_root=tmp_path).read_dwg_many([source])[source] == 'read failed: synthetic decode failure'
