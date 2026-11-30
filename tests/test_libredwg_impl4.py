"""Reader policy changes retain completion and provenance identity."""
import json
import runpy
import sys


def test_writer_refusal_without_sidecar_resolves_retained_build(tmp_path, monkeypatch):
    from test_libredwg_review import artifact_fixture
    assert artifact_fixture(tmp_path, monkeypatch, ['--no-cad']) == 0
    runner = sys.modules['generators.run_libredwg']
    refused = tmp_path / 'native/libredwg/blocks_2004_ASCII.dxf'
    runner._outputs = lambda root, topic: [refused]
    row = dict(file=refused.relative_to(tmp_path).as_posix(), intent_id='background_blocks',
               field='open', status='refused', reader='libredwg synthetic', converter=None,
               detail='Synthetic writer refusal', attempt_input_digest='synthetic-input',
               attempt_build='0.15 synthetic provenance')
    (tmp_path / 'results/native_libredwg_checks.json').write_text(json.dumps([row]))
    def current(rows, root, iid, inp=None, build=None, **kwargs):
        return inp == rows[0]['attempt_input_digest'] and build == rows[0]['attempt_build']
    monkeypatch.setattr(sys.modules['checker.scoring'], 'current', current)
    runpy.run_path(str(tmp_path / 'checker/check_artifacts.py'), run_name='__main__')


def test_autocad_enable_rescores_untried_dwg(tmp_path, monkeypatch):
    from generators import run_libredwg as mod
    monkeypatch.setattr(mod, 'LibreDwg', type('Writer', (), {'build': 'synthetic'}))
    monkeypatch.setattr(mod, 'topics', lambda *args: {'probe': 'synthetic_probe'})
    monkeypatch.setattr(mod, 'inputs', lambda *args: 'input')
    dest = tmp_path / 'native/libredwg/probe_2000_binary.dwg'
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b'AC1015synthetic')
    dest.with_suffix('.dwg.provenance.json').write_text(json.dumps(dict(
        build='synthetic', made_by={'input_digest': 'input'},
        independent_readers_refused=[{'reader': 'oda synthetic', 'message': 'refused'}],
        independent_readers_not_tried=['autocad synthetic'])))
    monkeypatch.setattr(mod, '_outputs', lambda *args: [dest])
    monkeypatch.setattr(mod, 'load_rows', lambda *args: [dict(
        status='refused', file=dest.relative_to(tmp_path).as_posix(), converter='oda synthetic')])
    monkeypatch.setattr(mod, 'current', lambda *args: True)
    assert mod.plan(root=tmp_path)['carried'] == [dest.relative_to(tmp_path).as_posix()]
    assert mod.plan(root=tmp_path, with_autocad=True)['rescore'] == [dest.relative_to(tmp_path).as_posix()]


def test_readme_tables_insert_at_current_or_older_anchor():
    from generators.readme_tables import GROUPS, update
    generated = {GROUPS[-1][0]: 'Synthetic table'}
    for word in ('each', 'either'):
        text = f'Introduction.\n\nA field in {word} native-source table counts.\n'
        result = update(text, generated)
        assert result.index('Synthetic table') < result.index('A field')
        assert update(result, generated) == result


def test_build_metadata_honors_version_override_without_launch(tmp_path, monkeypatch):
    from programs import adapters
    monkeypatch.setitem(adapters.SETTINGS, 'libredwg_prefix', str(tmp_path))
    monkeypatch.setenv('LIBREDWG_EXPECTED_VERSION', '9.87')
    (tmp_path / 'lib').mkdir()
    (tmp_path / 'lib/libredwg.so').write_bytes(b'synthetic library identity')
    assert adapters.LibreDwg.build.startswith('9.87 (GNU release, local build, ')
