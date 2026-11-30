"""Spec contracts for registration and preservation, without CAD or network calls."""
import hashlib
import json
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'tests/fixtures/libredwg_existing_manifest.json'


def load(relative):
    return json.loads((ROOT / relative).read_text())


def require_runner():
    assert (ROOT / 'generators/run_libredwg.py').is_file(), 'LibreDWG native runner is missing'


def test_R42_authoring_only_adapter_refuses_every_job(tmp_path):
    from programs import adapters
    assert 'libredwg' in adapters.ADAPTERS, 'R42: LibreDWG adapter is not registered'
    adapter = adapters.ADAPTERS['libredwg']()
    assert adapter.name == adapter.engine == 'libredwg'
    source = tmp_path / 'synthetic.dwg'
    assert adapter.open(source) == source
    message = 'LibreDWG is authoring-only in this release: it does not re-save other programs files'
    jobs = [(source, tmp_path / ('out.' + fmt.lower()), fmt, '2018', enc)
            for fmt, enc in [('DWG', 'binary'), ('DXF', 'ASCII'), ('DXF', 'binary')]]
    for job in jobs:
        with pytest.raises(Exception, match=re.escape(message)):
            adapter.save(*job)
    assert adapter.save_many(jobs) == {job[1]: message for job in jobs}
    assert not list(tmp_path.iterdir())


def test_R43_exact_one_writer_pair_and_no_resaver_pair():
    pairs = load('programs/pairs.json')
    selected = [p for p in pairs if p['writer'] == 'libredwg' or p['resaver'] == 'libredwg']
    assert selected == [dict(writer='libredwg', resaver='oda', sources='native/libredwg')]
    text = (ROOT / 'regenerate.py').read_text()
    assert '--with-libredwg' in text


def test_R44_capabilities_exact_nineteen_writable_tuples():
    """Binary R12 is unwritable; the other nineteen format tuples remain supported."""
    caps = load('programs/capabilities.json')
    assert 'libredwg' in caps, 'R44: LibreDWG capabilities are missing'
    c = caps['libredwg']
    assert c['name'] == 'LibreDWG' and c['engine'] == 'libredwg'
    versions = {'R12', '2000', '2004', '2007', '2010', '2013', '2018'}
    expected = {('DXF', v, e) for v in versions for e in ('ASCII', 'binary')}
    expected.remove(('DXF', 'R12', 'binary'))
    expected |= {('DWG', v, 'binary') for v in versions - {'R12'}}
    assert set(map(tuple, c['outputs'])) == expected and len(c['outputs']) == 19
    assert set(c['versions']) == versions
    assert c['formats'] == {'DXF': ['ASCII', 'binary'], 'DWG': ['binary']}


def test_R45_portable_example_settings():
    settings = load('settings.example.json')
    assert settings.get('libredwg_prefix') == '/opt/libredwg'
    assert settings.get('libredwg_timeout_seconds') == 120
    assert settings.get('libredwg_topic_timeout_seconds') == 600
    assert settings.get('libredwg_expected_version') == '0.15'
    assert '/home/' not in json.dumps(settings)


@pytest.mark.parametrize('relative', [
    'checker/scoring.py', 'checker/check_artifacts.py', 'generators/readme_tables.py',
    'checker/attribution.py', 'regenerate.py', 'programs/capabilities.json',
    'programs/CAPABILITIES.md', 'DESIGN.md', 'README.md', 'CONTRIBUTING.md',
    'OPEN-ITEMS.md', 'tests/test_compact_map.py', 'intent/schema_build.py',
])
def test_R46_all_named_registration_and_documentation_sites(relative):
    text = (ROOT / relative).read_text()
    if relative == 'DESIGN.md':
        assert '| LibreDWG |' in text, ('R46', relative)
    else:
        assert 'libredwg' in text.lower(), ('R46', relative)


def test_R47_size_projection_follows_folder_and_pair_counts(tmp_path, monkeypatch):
    import measure_size
    for folder, size in [('native/ezdxf', 6), ('native/libredwg', 9), ('cross/ezdxf__oda', 12)]:
        path = tmp_path / folder
        path.mkdir(parents=True)
        (path / 'synthetic.dxf').write_bytes(b'x' * size)
    (tmp_path / 'programs').mkdir()
    pairs = [dict(writer='ezdxf', resaver='oda', sources='native/ezdxf')]
    (tmp_path / 'programs/pairs.json').write_text(json.dumps(pairs))
    monkeypatch.setattr(measure_size, 'R', tmp_path)
    measure_size.main(destination=tmp_path)
    data = json.loads((tmp_path / 'results/size.json').read_text())
    assert data['assumptions']['native_streams'] == 2
    assert data['assumptions']['cross_streams'] == 1
    pairs.append(dict(writer='libredwg', resaver='oda', sources='native/libredwg'))
    (tmp_path / 'programs/pairs.json').write_text(json.dumps(pairs))
    measure_size.main(destination=tmp_path)
    data = json.loads((tmp_path / 'results/size.json').read_text())
    assert data['assumptions']['cross_streams'] == 2


def test_R48_built_map_has_libredwg_column_and_size_budget(tmp_path, monkeypatch):
    from map import build
    from map.check_links import page_data
    for folder in ('intent', 'native', 'cross', 'results', 'programs', 'map', 'standard'):
        (tmp_path / folder).mkdir()
    caps = {p: c for p, c in load('programs/capabilities.json').items() if 'cadcraft' not in p.lower()}
    (tmp_path / 'programs/capabilities.json').write_text(json.dumps(caps))
    (tmp_path / 'programs/pairs.json').write_text('[]')
    (tmp_path / 'map/template.html').write_bytes((ROOT / 'map/template.html').read_bytes())
    monkeypatch.setattr(build, 'ROOT', tmp_path)
    output = tmp_path / 'map/index.html'
    build.main(output=output)
    data = page_data(output.read_text())
    columns = {p['id']: p for p in data['main_view']['programs']}
    assert 'libredwg' in columns
    assert columns['libredwg']['name'] == 'LibreDWG'
    assert output.stat().st_size <= 12_000_000


def test_R49_coverage_renders_fixture_drawings_and_refusals(tmp_path, monkeypatch):
    from generators import write_coverage
    for folder in ('intent', 'native/libredwg', 'results'):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / 'native/libredwg/synthetic_2000_ASCII.dxf.provenance.json').write_text(
        json.dumps(dict(format='DXF', encoding='ASCII')))
    file = 'native/libredwg/synthetic_2000_ASCII.dxf'
    row = dict(file=file, field='open', status='refused', detail='synthetic reader refusal')
    (tmp_path / 'results/native_libredwg_checks.json').write_text(json.dumps([row]))
    page = tmp_path / 'page.html'
    page.write_text('synthetic fixture page')
    data = {'topics': [dict(id='synthetic', features=[dict(cells=[dict(
        applicable=True, coverage='partial', missing=[], runs=[dict(
            pair='native/libredwg', status='refused', output=file, diffs=[row])])])])]}
    (tmp_path / 'intent/synthetic.json').write_text(json.dumps(dict(
        intent_id='synthetic', title='Synthetic feature', features=['Synthetic'])))
    monkeypatch.setattr(write_coverage, 'R', tmp_path)
    monkeypatch.setattr(write_coverage, 'page_data', lambda text: data)
    output = tmp_path / 'coverage.md'
    write_coverage.main(output=output, page_path=page)
    text = output.read_text()
    assert '| native/libredwg | 1 | DXF ASCII | 0 | 0 | 0 | 0 | 1 | 0 |' in text
    assert '| LibreDWG | ' + file + ' | open | refused | synthetic reader refusal |' in text


def test_R50_native_author_counts_and_group_use_measured_rows(tmp_path):
    from generators.readme_tables import tables
    for folder in ('intent', 'results', 'native/libredwg'):
        (tmp_path / folder).mkdir(parents=True)
    rows = [dict(file='native/libredwg/blocks_2000_ASCII.dxf', intent_id='background_blocks', field='X', status='same'),
            dict(file='native/libredwg/blocks_2000_binary.dxf', intent_id='background_blocks', field='X', status='differs', gap='measured loss')]
    (tmp_path / 'results/native_libredwg_checks.json').write_text(json.dumps(rows))
    (tmp_path / 'native/libredwg/gaps.json').write_text(json.dumps({'blocks': [dict(feature='X', reason='measured loss')]}))
    generated = tables(tmp_path)
    assert '| LibreDWG | 1 | 1 | 1 |' in generated['Native authors']
    assert 'Sources written natively by LibreDWG' in generated
    rows[1]['field'] = 'X.y'
    (tmp_path / 'results/native_libredwg_checks.json').write_text(json.dumps(rows))
    with pytest.raises(AssertionError):
        tables(tmp_path)


def test_R51_protected_sources_and_generator_digest_traps():
    baseline = json.loads(BASELINE.read_text())
    for relative in baseline['protected']:
        assert 'cadcraft' not in relative.lower()
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == baseline['files'][relative], relative
    before = set(baseline['generator_python'])
    added = {p.name for p in (ROOT / 'generators').glob('*.py')} - before
    assert added <= {'run_libredwg.py', 'authoring_libredwg.py'}


def test_R52_existing_allowed_drawings_sidecars_and_results_byte_identical():
    """R52: the frozen manifest detects any byte change in permitted paths."""
    baseline = json.loads(BASELINE.read_text())
    for relative in baseline['artifacts']:
        assert 'cadcraft' not in relative.lower()
        path = ROOT / relative
        assert path.is_file(), relative
        assert hashlib.sha256(path.read_bytes()).hexdigest() == baseline['files'][relative], relative


def test_R53_shared_check_entrypoints_remain_available():
    """R53: integration registers before the conductor runs the full CAD checks."""
    require_runner()
    for relative in ('checker/check_artifacts.py', 'intent/validate.py', 'map/check_links.py'):
        assert (ROOT / relative).is_file()
    # Full artifact checks visit excluded paths and belong to the conductor.
    assert 'libredwg' in (ROOT / 'checker/check_artifacts.py').read_text()


def native_registry():
    path = ROOT / 'programs/native_registry.py'
    assert path.is_file(), 'R54: callable native registry is missing'
    import importlib
    return importlib.import_module('programs.native_registry')


def test_R54_every_native_program_has_all_registration_sites(tmp_path):
    registry = native_registry()
    sites = registry.native_sites()
    assert set(sites) == {'engines', 'native_input', 'check_artifacts', 'readme_names',
                          'display_program', 'regenerate_flag', 'schema_enum', 'adapters'}
    assert all(callable(check) and check('libredwg') for check in sites.values())
    # The isolated root avoids visiting any excluded program folder.
    (tmp_path / 'programs').mkdir()
    caps = {p: c for p, c in load('programs/capabilities.json').items() if 'cadcraft' not in p.lower()}
    assert 'libredwg' in caps
    (tmp_path / 'programs/capabilities.json').write_text(json.dumps(caps))
    for program in caps:
        # Only permitted paths are tested for existence in the source tree.
        if (ROOT / 'native' / program).is_dir():
            (tmp_path / 'native' / program).mkdir(parents=True)
        if (ROOT / 'generators' / ('run_' + program + '.py')).is_file():
            target = tmp_path / 'generators' / ('run_' + program + '.py')
            target.parent.mkdir(exist_ok=True)
            target.write_text('')
    assert registry.missing_sites(tmp_path) == {}


def test_R54_guard_detects_folder_and_runner_programs(tmp_path):
    registry = native_registry()
    (tmp_path / 'programs').mkdir()
    (tmp_path / 'programs/capabilities.json').write_text(json.dumps({
        'synthetic_folder': {}, 'synthetic_runner': {}, 'synthetic_neither': {}}))
    (tmp_path / 'native/synthetic_folder').mkdir(parents=True)
    (tmp_path / 'generators').mkdir()
    (tmp_path / 'generators/run_synthetic_runner.py').write_text('')
    assert set(registry.native_programs(tmp_path)) == {'synthetic_folder', 'synthetic_runner'}
    expected = sorted(registry.native_sites())
    missing = registry.missing_sites(tmp_path)
    assert {p: sorted(sites) for p, sites in missing.items()} == {
        'synthetic_folder': expected, 'synthetic_runner': expected}


def test_R32_artifact_refusal_guard_is_scoped_and_keeps_reader_evidence(tmp_path):
    from checker.refused_outputs import refused_outputs
    names = ['native/libredwg/blocks_2000_binary.dwg', 'native/bricscad/blocks_2000_binary.dwg']
    for name in names:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'synthetic')
    writer = dict(file=names[0], field='open', status='refused', reader='libredwg synthetic', detail='LibreDWG produced no output')
    other = dict(writer, file=names[1])
    assert refused_outputs(tmp_path, [writer, other]) == [names[0]]
    (tmp_path / names[0]).unlink()
    sidecar = tmp_path / (names[0] + '.provenance.json')
    sidecar.write_text('{}')
    assert refused_outputs(tmp_path, [writer]) == [names[0]]
    sidecar.unlink()
    assert refused_outputs(tmp_path, [writer]) == []
    (tmp_path / names[0]).write_bytes(b'synthetic')
    reader = dict(writer, reader='ezdxf synthetic', converter='oda synthetic', detail='synthetic ODA refusal')
    assert refused_outputs(tmp_path, [reader]) == []


def test_postproduction_binary_r12_is_not_a_field_gap():
    """Unwritable formats belong in capabilities, never in field-loss declarations."""
    gaps = load('native/libredwg/gaps.json')
    for topic, entries in gaps.items():
        for entry in entries:
            versions = entry.get('versions', ['R12', '2000', '2004', '2007', '2010', '2013', '2018'])
            formats = entry.get('formats', ['DWG', 'DXF ASCII', 'DXF binary'])
            assert not ('R12' in versions and 'DXF binary' in formats), (topic, entry)
            evidence = entry.get('evidence', {})
            assert not any('_R12_binary.dxf' in ref.get('file', ref.get('output', ''))
                           for ref in evidence.get('rows', []) + evidence.get('attempts', []))
