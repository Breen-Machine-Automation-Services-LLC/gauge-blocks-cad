"""Native CADCraft orchestration uses mocked processes and independent synthetic fixtures."""
import json
from pathlib import Path

import ezdxf
import pytest
from checker import scoring
from checker.core import digest
from generators import run_cadcraft as runner
from programs import privacy


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    for folder in ('intent', 'generators/cadcraft', 'native/ezdxf', 'programs'):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / 'generators' / 'authoring_cadcraft.py').write_bytes((runner.R / 'generators' / 'authoring_cadcraft.py').read_bytes())
    (tmp_path / 'generators/authoring_common.py').write_bytes((runner.R / 'generators/authoring_common.py').read_bytes())
    monkeypatch.setattr(runner, 'TOPICS', {'first': 'feature_first', 'second': 'feature_second'})
    monkeypatch.setattr(runner.CadCraft, 'SAVEAS_VERSIONS', {'2000': 2000, '2018': 2018})
    for name in ('cadcraft_mcp.py', 'adapters.py'):
        (tmp_path / 'programs' / name).write_text('# synthetic')
    (tmp_path / 'native/ezdxf/J_img.png').write_bytes(b'synthetic image')
    for topic, iid in runner.TOPICS.items():
        (tmp_path / 'generators/cadcraft' / (topic + '.json')).write_text('[]')
        (tmp_path / 'intent' / (iid + '.json')).write_text(json.dumps(dict(
            intent_id=iid, representation_id='reference_1', expected=[])))
    monkeypatch.setattr(runner, 'compare', lambda doc, intent, *args: [dict(
        intent_id=intent['intent_id'], field=f, status='absent', reader='ezdxf synthetic',
        expected=1, actual=None, tolerance=0) for f in ('missing.value', 'writer.value')])
    monkeypatch.setattr(runner, '_real_author', runner.author, raising=False)
    monkeypatch.setattr(runner, 'author', fake_author)
    monkeypatch.setattr(runner, 'read_self', lambda *args: ezdxf.new('R2000'))
    class FakeOda:
        build = 'synthetic converter'
        def read_dwg_many(self, paths):
            return {p: ezdxf.new('R2000') for p in paths}
    monkeypatch.setattr(runner, 'Oda', FakeOda)
    return tmp_path


def fake_author(topic, iid, root, work):
    for dest in runner._outputs(root, topic):
        if dest.suffix == '.dxf':
            ezdxf.new('R2000').saveas(work / dest.name)
        else:
            (work / dest.name).write_bytes(b'synthetic DWG')
    return [dict(feature='missing.value', reason='unknown command box')], []


def test_output_set():
    paths = runner._outputs(Path('/'), 'synthetic')
    assert len(paths) == 18
    assert {p.stem.rsplit('_', 2)[1] for p in paths} == set(runner.CadCraft.SAVEAS_VERSIONS)
    assert all(p.name.endswith(('_ASCII.dxf', '_binary.dxf', '_binary.dwg')) for p in paths)
    assert not any('R12' in p.name for p in paths)


def test_plan_provenance_gap_and_staleness(corpus):
    assert len(runner.plan(root=corpus)['resave']) == 12
    runner.main(root=corpus)
    rows = scoring.load_rows(corpus / 'results/native_cadcraft_checks.json')
    assert all('gap' in r for r in rows if r['field'] == 'missing.value')
    assert all('gap' not in r for r in rows if r['field'] == 'writer.value')
    assert all(r['writer_engine'] == 'cadcraft' and not r['shared_engine'] for r in rows)
    assert len(runner.plan(root=corpus)['carried']) == 12
    dest = corpus / 'native/cadcraft/first_2000_ASCII.dxf'
    meta = json.loads(dest.with_suffix('.dxf.provenance.json').read_text())
    assert meta['program'] == 'cadcraft' and meta['ezdxf_based'] is False
    assert meta['build'] == runner.CadCraft.build
    assert meta['made_by'] == dict(script='generators/run_cadcraft.py', input_digest=runner.inputs(corpus, 'feature_first', 'first'))
    assert meta['content_digest'] == digest(ezdxf.readfile(dest))
    (corpus / 'generators/cadcraft/first.json').write_text('[ ]')
    assert len(runner.plan(root=corpus)['resave']) == 6
    (corpus / 'programs/cadcraft_mcp.py').write_text('# changed transport')
    assert len(runner.plan(root=corpus)['resave']) == 6


def test_rescore_without_authoring(corpus, monkeypatch):
    runner.main(root=corpus)
    result = corpus / 'results/native_cadcraft_checks.json'
    rows = scoring.load_rows(result)
    rel = rows[0]['file']
    for row in rows:
        if row['file'] == rel:
            row['scored_with']['checker'] = 'obsolete'
    result.write_text(json.dumps(rows))
    assert runner.plan(root=corpus)['rescore'] == [rel]
    monkeypatch.setattr(runner, 'author', lambda *a: pytest.fail('rescore authors a drawing'))
    runner.main(root=corpus)
    assert len(runner.plan(root=corpus)['carried']) == 12


def test_author_only_never_converts_or_scores(corpus, monkeypatch):
    monkeypatch.setattr(runner, 'Oda', lambda: pytest.fail('author-only instantiates ODA'))
    monkeypatch.setattr(runner, 'compare', lambda *a: pytest.fail('author-only scores'))
    runner.main(root=corpus, author_only=True)
    assert not (corpus / 'results').exists()
    assert (corpus / 'native/cadcraft/gaps.json').exists()
    assert len(list((corpus / 'native/cadcraft').glob('*.provenance.json'))) == 12
    meta = json.loads((corpus / 'native/cadcraft/first_2000_binary.dwg.provenance.json').read_text())
    assert 'self-read' in meta['digest_reader']
    assert len(runner.plan(root=corpus)['rescore']) == 12


def test_temp_path_rejected_before_publication(corpus, monkeypatch):
    def author(*args):
        gaps, steps = fake_author(*args)
        work = args[-1]
        for path in work.glob('*.dxf'):
            with path.open('ab') as stream:
                stream.write(b'/tmp/private-image.png')
        return gaps, steps
    monkeypatch.setattr(runner, 'author', author)
    with pytest.raises(privacy.PrivacyError):
        runner.main(root=corpus, author_only=True)
    assert not list((corpus / 'native/cadcraft').glob('*.dxf'))


@pytest.mark.parametrize('response,code,expected', [
    ({'error': 'unknown command `box`'}, '', True),
    ({'error': 'no function definition: DICTADD'}, '', True),
    ({'value': 'nil'}, '(entmake \'((0 . "POLYLINE")))', True),
    ({'ignored': ['has_embedded_mtext']}, '', False),
    ({'scales': ['accepted']}, '', False),
    ({'error': 'invalid parameters'}, '', False),
])
def test_only_authoring_refusals_mark_gaps(response, code, expected):
    assert bool(runner.missing_authoring('lisp', dict(code=code), response)) is expected


def test_recipes_cover_every_feature():
    for topic, iid in runner.TOPICS.items():
        recipe = json.loads((runner.R / 'generators/cadcraft' / (topic + '.json')).read_text())
        intent = json.loads((runner.R / 'intent' / (iid + '.json')).read_text())
        assert {r['feature'] for r in recipe} == set(intent['features'])
        assert {f for r in recipe for f in r['fields']} == {f for v in intent['feature_fields'].values() for f in v}
        assert not any(c.get('command') in ('open', 'saveas') for r in recipe for c in r['commands'])


def test_author_records_refusal_but_keeps_writer_loss_scored(corpus, monkeypatch, tmp_path):
    recipe = [dict(feature='missing', fields=['missing.value'], commands=[
        dict(command='box', params={})]),
        dict(feature='writer', fields=['writer.value'], commands=[
            dict(command='scalelistedit', params={'add': {'name': 'SYNTH_SCALE'}})]),
        dict(feature='image', fields=[], commands=[dict(command='imageattach', params={'path': '$asset'})])]
    (corpus / 'generators/cadcraft/first.json').write_text(json.dumps(recipe))
    class FakeMCP:
        def __init__(self, *args):
            pass
        def call(self, command, **params):
            assert command == 'new_drawing'
        def ex(self, command, **params):
            if command == 'box':
                raise RuntimeError('unknown command `box`')
            if command == 'scalelistedit':
                return {'scales': ['SYNTH_SCALE']}
            if command == 'imageattach':
                assert params['path'] == 'J_img.png' and params['data']
            if command == 'saveas':
                Path(params['path']).write_bytes(b'synthetic drawing')
            return {}
        def close(self):
            pass
    monkeypatch.setattr(runner, 'MCP', FakeMCP)
    gaps, steps = runner._real_author('first', 'feature_first', corpus, tmp_path)
    assert gaps == [dict(feature='missing.value', reason='unknown command `box`')]
    assert any(s['command'] == 'scalelistedit' for s in steps)


def advertisement(versions='2000|2004|2007|2010|2013|2018', binary=True):
    return [dict(id='saveas', params='{path, version?: ' + versions +
                 (', binary?: bool' if binary else '') + '}')]


def test_live_declaration_guard():
    from programs.cadcraft_capabilities import validate_saveas
    validate_saveas(advertisement())


@pytest.mark.parametrize('commands', [advertisement('2000|2024'), advertisement(binary=False)])
def test_server_and_declaration_mismatch(commands):
    from programs.cadcraft_capabilities import validate_saveas
    from programs.cadcraft_mcp import HarnessError
    with pytest.raises(HarnessError, match='saveas capability mismatch'):
        validate_saveas(commands)


def test_declaration_omits_advertised_binary():
    from programs.cadcraft_capabilities import validate_saveas
    from programs.cadcraft_mcp import HarnessError
    caps = json.loads((runner.R / 'programs/capabilities.json').read_text())['cadcraft']
    caps['outputs'] = [o for o in caps['outputs'] if o[0] != 'DXF' or o[2] != 'binary']
    with pytest.raises(HarnessError, match='outputs missing=.*binary'):
        validate_saveas(advertisement(), capabilities=caps)


def test_save_many_binary(tmp_path, monkeypatch):
    from programs import cadcraft_mcp
    calls = []
    class MockMCP:
        def __init__(self, *args): pass
        def call(self, *args, **kwargs): pass
        def close(self): pass
        def ex(self, command, **params):
            calls.append(params)
            Path(params['path']).write_bytes(b'synthetic binary DXF')
    monkeypatch.setattr(cadcraft_mcp, 'MCP', MockMCP)
    source = tmp_path / 'source.dxf'
    source.write_bytes(b'synthetic')
    jobs = [(source, tmp_path / (v + '.dxf'), 'DXF', v, 'binary') for v in runner.CadCraft.SAVEAS_VERSIONS]
    assert all(v is None for v in runner.CadCraft(scratch_root=tmp_path).save_many(jobs).values())
    assert all(c['binary'] is True for c in calls)
    assert {c['version'] for c in calls} == set(runner.CadCraft.SAVEAS_VERSIONS.values())


def test_existing_binary_gaps_resave(tmp_path, monkeypatch):
    from generators import run_cross
    (tmp_path / 'results').mkdir()
    (tmp_path / 'programs').mkdir()
    (tmp_path / 'programs/capabilities.json').write_bytes(
        (runner.R / 'programs/capabilities.json').read_bytes())
    for pair in ('ezdxf__cadcraft', 'bricscad__cadcraft', 'autocad__cadcraft'):
        dest = tmp_path / 'cross' / pair / 'synthetic_2000_binary.dxf'
        rel = dest.relative_to(tmp_path).as_posix()
        key = pair + '|' + rel
        (tmp_path / 'results/cross_not_run.json').write_text(json.dumps({key: 'unsupported binary DXF'}))
        (tmp_path / 'results/cross_gap_builds.json').write_text(json.dumps({key: runner.CadCraft.build}))
        side = dict(intent_id='synthetic', content_digest='independent-input')
        monkeypatch.setattr(run_cross, 'jobs_for', lambda *a, **kw: [
            (tmp_path / 'source.dxf', dest, 'DXF', '2000', 'binary', side)])
        assert run_cross.plan(pair, root=tmp_path)['resave'] == [rel]


def test_legacy_unstamped_refusal_resaves(tmp_path, monkeypatch):
    from generators import run_cross
    pair = 'ezdxf__cadcraft'
    dest = tmp_path / 'cross' / pair / 'synthetic_2000_binary.dxf'
    side = dict(intent_id='synthetic', content_digest='independent-input', format='DXF')
    monkeypatch.setattr(run_cross, 'jobs_for', lambda *a, **kw: [
        (tmp_path / 'source.dxf', dest, 'DXF', '2000', 'binary', side)])
    row = dict(file=dest.relative_to(tmp_path).as_posix(), intent_id='synthetic',
               field='open', status='refused', detail='unsupported binary DXF')
    assert not scoring.current([row], tmp_path, 'synthetic', side['content_digest'], runner.CadCraft.build)
    (tmp_path / 'results').mkdir()
    (tmp_path / 'results' / ('cross_' + pair + '_checks.json')).write_text(json.dumps([row]))
    assert run_cross.plan(pair, root=tmp_path)['resave'] == [row['file']]



def test_coverage_omits_writable_saved_gaps():
    from generators.write_coverage import current_gaps
    gaps = {'ezdxf__cadcraft|cross/ezdxf__cadcraft/synthetic_2000_binary.dxf': 'old gap',
            'ezdxf__cadcraft|cross/ezdxf__cadcraft/synthetic_2000_ASCII.dwg': 'old DWG gap',
            'ezdxf__cadcraft|cross/ezdxf__cadcraft/synthetic_R12_binary.dxf': 'R12 gap'}
    assert list(current_gaps(runner.R, gaps).values()) == ['R12 gap']
