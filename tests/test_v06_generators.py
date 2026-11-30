"""Wave 1a O2/O4, M3, W3/W4, G1-G6, V4, DA1 and budget checks."""
import copy
import hashlib
import importlib
import io
import json
import shutil
import socket
import subprocess
import time
from pathlib import Path

import ezdxf
import pytest
from ezdxf.lldxf.tagger import ascii_tags_loader, binary_tags_loader

from v06_spec_cases import (ROOT, NEW, ALL, MOD, LATE, CASES, VERSIONS, CONTAINERS,
                            MTEXT, HEADERS, KINDS, dump, load_intent)
from checker import core, scoring


@pytest.fixture(autouse=True)
def no_external_program_or_remote_contact(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError('Hermetic test attempts an external program or network connection')
    monkeypatch.setattr(subprocess, 'Popen', blocked)
    monkeypatch.setattr(socket.socket, 'connect', blocked)
    monkeypatch.setattr(socket, 'create_connection', blocked)


def runner():
    from generators import run_features
    return run_features


def require_topics():
    run = runner()
    for iid in NEW:
        assert iid.removeprefix('feature_') in run.TOPICS, f'G1: {iid} is missing from TOPICS'
    return run


@pytest.fixture(scope='module')
def generated(tmp_path_factory):
    from functools import lru_cache
    @lru_cache(maxsize=1)
    def create():
        run = require_topics()
        root = tmp_path_factory.mktemp('v06_drawings')
        from programs.adapters import Ezdxf
        ez = Ezdxf()
        output = {}
        started = time.perf_counter()
        for iid in NEW:
            intent = load_intent(iid)
            topic = iid.removeprefix('feature_')
            for version, encoding in CASES:
                doc = run.build(topic, version)
                path = root / f'{topic}_{version}_{encoding}.dxf'
                ez.save(doc, path, 'DXF', version, encoding)
                assert callable(getattr(run, 'finish', None)), 'G4: finish hook is missing'
                run.finish(topic, path, version, encoding)
                loaded = ez.open(path)
                digest = core.digest(loaded)
                rows = core.compare(loaded, intent, 'synthetic ezdxf reader')
                audit = loaded.audit()
                output[(iid,version,encoding)] = dict(doc=loaded, path=path, rows=rows,
                    digest=digest, errors=list(audit.errors), fixes=list(audit.fixes))
        return output, time.perf_counter()-started
    return create


def test_G1_builders_live_only_in_new_subpackage_and_dispatch_at_call_time():
    run = require_topics()
    package = importlib.import_module('generators.ezdxf_topics')
    assert set(package.TOPICS) == {iid.removeprefix('feature_') for iid in NEW}
    for topic, builder in package.TOPICS.items():
        module = importlib.import_module('generators.ezdxf_topics.'+topic)
        assert callable(builder) and builder.__module__ == module.__name__
    for name in ['TOPICS','build','Ezdxf','VERSIONS']:
        assert hasattr(run, name)


def test_G1_existing_input_digests_match_all_ezdxf_sidecars():
    by_intent = {}
    for path in (ROOT/'native/ezdxf').glob('*.provenance.json'):
        meta = json.loads(path.read_text())
        iid = meta['intent_id']
        if iid in NEW:
            continue
        if iid not in by_intent:
            by_intent[iid] = scoring.native_input(ROOT, iid)[0]
        assert by_intent[iid] == meta['made_by']['input_digest'], path.name
    assert by_intent


def test_G2_new_generator_edit_changes_only_new_input_digests(tmp_path):
    from test_v06_contracts import scratch
    require_topics()
    root = scratch(tmp_path)
    ids = [p.stem for p in (root/'intent').glob('*.json') if not p.name.endswith('.schema.json')]
    before = {iid: scoring.native_input(root,iid)[0] for iid in ids}
    paths = list((root/'generators/ezdxf_topics').rglob('*.py'))
    assert paths
    for path in paths:
        original = path.read_bytes()
        path.write_bytes(original+b'\n')
        after = {iid: scoring.native_input(root,iid)[0] for iid in ids}
        assert {iid for iid in ids if before[iid]!=after[iid]} == set(NEW), path
        path.write_bytes(original)
    for iid in NEW:
        assert set(scoring.native_input(root,iid)[1]) == set(CASES)
    common = root/'generators/masters_abcd.py'
    common.write_bytes(common.read_bytes()+b'\n')
    assert all(scoring.native_input(root,iid)[0]!=before[iid] for iid in ids)


def test_G1_negative_top_level_generator_changes_existing_inputs(tmp_path):
    from test_v06_contracts import scratch
    root = scratch(tmp_path)
    iid = 'feature_a_text'
    before = scoring.native_input(root,iid)[0]
    (root/'generators/x.py').write_text('# Synthetic eligible input.\n')
    assert scoring.native_input(root,iid)[0] != before


@pytest.mark.parametrize('iid', NEW)
def test_G3_direct_versions_deterministic_identity_and_r12_limits(iid):
    run = require_topics()
    intent = load_intent(iid)
    topic = iid.removeprefix('feature_')
    for version, ac in VERSIONS.items():
        doc = run.build(topic,version)
        again = run.build(topic,version)
        assert doc.dxfversion == ac
        assert core.digest(doc) == core.digest(again), (iid,version)
        identity = doc.modelspace().block_record.block.get_xdata('ZEV_IDENTITY')
        assert [t.value for t in identity] == [iid,'reference_1']
        if iid != NEW[2]:
            assert set(intent['features']) <= {layer.dxf.name for layer in doc.layers}
        if version == 'R12':
            forbidden = {'MTEXT','LEADER','REGION','HATCH','SPLINE','ELLIPSE','LWPOLYLINE'}
            assert not {e.dxftype() for e in doc.entitydb.values() if e.is_alive} & forbidden
            assert 'ZEV_SHEET' not in doc.layouts.names()


def header_map_snapshot(mapping):
    # Copy values so names, codes, defaults, and factory identities expose state changes.
    return {name: (definition.name, definition.code, id(definition.factory),
                   definition.mindxf, definition.maxdxf, definition.priority,
                   copy.deepcopy(definition.default))
            for name, definition in mapping.copy().items()}


def test_G4_header_injection_preserves_library_state_and_old_topics(tmp_path):
    from ezdxf.sections.headervars import HEADER_VAR_MAP
    run = require_topics()
    originals = header_map_snapshot(HEADER_VAR_MAP)
    old_topics = sorted(set(run.TOPICS)-{iid.removeprefix('feature_') for iid in NEW})
    # Repeated construction is compared before and after injection in the same process.
    before = {topic: core.digest(run.build(topic,'2018')) for topic in old_topics}
    from programs.adapters import Ezdxf
    for version,encoding in CASES:
        doc = run.build('w_header_settings',version)
        path = tmp_path/f'header_{version}_{encoding}.dxf'
        Ezdxf().save(doc,path,'DXF',version,encoding)
        run.finish('w_header_settings',path,version,encoding)
        assert header_map_snapshot(HEADER_VAR_MAP) == originals
        loaded = ezdxf.readfile(path)
        for f in load_intent(NEW[2])['expected']:
            if VERSIONS[version] in f['versions']:
                assert f['selector']['name'] in loaded.header, (version,encoding,f['id'])
        data = path.read_bytes()
        if encoding == 'binary':
            assert data.startswith(b'AutoCAD Binary DXF\r\n\x1a\x00')
            tags = list(binary_tags_loader(data))
        else:
            tags = list(ascii_tags_loader(io.StringIO(data.decode(loaded.encoding))))
        inside = False
        names = []
        for i,tag in enumerate(tags):
            if tag.code==2 and tag.value=='HEADER':
                inside = True
            if inside and tag.code==9:
                names.append(tag.value)
            if inside and tag.code==0 and tag.value=='ENDSEC':
                break
        for f in load_intent(NEW[2])['expected']:
            if VERSIONS[version] in f['versions']:
                assert names.count(f['selector']['name']) == 1
    assert {topic:core.digest(run.build(topic,'2018')) for topic in old_topics} == before
    control = tmp_path/'control.dxf'
    Ezdxf().save(ezdxf.new('R2018'),control,'DXF','2018','ASCII')
    before_bytes = control.read_bytes()
    run.finish('a_text', control, '2018', 'ASCII')
    assert control.read_bytes() == before_bytes


def test_O2_containers_support_entities_and_feature_layers(generated):
    drawings,_ = generated()
    for (iid,version,encoding), data in drawings.items():
        if iid != NEW[0]:
            continue
        doc = data['doc']
        inserts = [e for e in doc.modelspace().query('INSERT') if e.dxf.name=='ZEV_CONTAINER']
        assert len(inserts)==1 and inserts[0].dxf.layer=='0'
        assert 'ZEV_CONTAINER' in doc.blocks
        if version!='R12':
            assert 'ZEV_SHEET' in doc.layouts.names()
        assert all(e.dxf.layer not in load_intent(iid)['features'] for e in doc.blocks['ZEV_TAG'])
        for row in CONTAINERS:
            if row['parent']:
                parents = [e for e in doc.entitydb.values() if e.is_alive and
                           e.dxftype()==row['parent'] and e.dxf.layer==row['layer']]
                if version!='R12' or row['versions']=='all':
                    assert len(parents)==1, (version,row)
                    children = parents[0].attribs if row['table']=='ATTRIB' else parents[0].vertices if row['table']=='VERTEX' else [parents[0].seqend]
                    assert children and all(e.dxf.layer==row['layer'] for e in children)


@pytest.mark.parametrize('iid', NEW)
def test_O4_M3_W3_all_applicable_fields_same_after_roundtrip(generated,iid):
    drawings,_ = generated()
    for (found,version,encoding),data in drawings.items():
        if found!=iid:
            continue
        assert data['rows'] and all(row['status']=='same' for row in data['rows']), (iid,version,encoding,data['rows'])
        assert not data['errors'] and not data['fixes'], (iid,version,encoding)


def test_O4_geometry_expectations_match_literal_table():
    intent = load_intent(NEW[0])
    # These values come from O4, independently of the selected geometry implementation.
    expected = {
        'F190_block_hatch': ('pattern_angle',15.0),
        'F191_block_spline': ('fit_points',[[1,1,0],[4,6,0],[8,2,0],[11,5,0]]),
        'F192_block_attrib': ('text','ZEV block value'), 'F193_block_ellipse': ('ratio',0.6),
        'F194_block_dimension': ('dimtype',32), 'F195_block_region': ('acis_bbox_size',[4,3,0]),
        'F196_block_leader': ('vertices',[[0,0,0],[5,5,0],[9,5,0]]),
        'F197_paper_insert': ('rotation',20.0), 'F199_paper_attrib': ('text','ZEV paper value'),
        'F200_paper_mtext': ('char_height',3.25),
        'F201_paper_lwpolyline': ('points',[[0,0,0,0,0],[6,0,0,0,0.5],[6,4,0,0,0]]),
        'F202_paper_line': ('end',[12,5,0]), 'F203_paper_attdef': ('tag','ZEV_PAPER_TAG'),
        'F204_paper_arc': ('radius',6.5), 'F205_paper_point': ('location',[3,4,0]),
        'F206_paper_hatch': ('pattern_angle',75.0), 'F207_paper_circle': ('radius',7.0),
        'F208_paper_ellipse': ('ratio',0.4),
        'F209_paper_spline': ('fit_points',[[20,1,0],[23,7,0],[27,2,0],[30,6,0]]),
        'F210_paper_dimension': ('dimtype',32),
        'F211_paper_polyline': ('vertices',[[0,10,0,0,0],[5,10,0,0,0],[5,14,0,0,0]]),
        'F213_paper_solid': ('vtx2',[40,4,0]), 'F214_paper_region': ('acis_bbox_size',[5,2,0]),
        'F215_paper_leader': ('vertices',[[50,0,0],[54,4,0],[58,4,0]])}
    assert len(intent['expected']) == 26*2+len(expected)
    for name,(attr,value) in expected.items():
        matching = [f for f in intent['expected'] if f['selector']['name']==name and f['selector'].get('attr')==attr]
        assert len(matching)==1
        f = matching[0]
        assert f['value']==value
        assert f['selector']['kind']==('container_entity' if name in ['F196_block_leader','F215_paper_leader'] else 'feature_attr')
        assert set(f['versions'])==set(ALL if name=='F192_block_attrib' else MOD)


def test_M3_builder_mtext_support_properties_and_version_exclusions(generated):
    drawings,_ = generated()
    for (iid,version,encoding),data in drawings.items():
        if iid!=NEW[1]:
            continue
        doc = data['doc']
        mtexts = [e for e in doc.entitydb.values()
                  if e.is_alive and e.dxftype() == 'MTEXT']
        # Every MTEXT has a distinct layer so a missing column stays attributable.
        assert len({e.dxf.layer.casefold() for e in mtexts}) == len(mtexts)
        entities = {e.dxf.layer:e for e in mtexts}
        for row in MTEXT:
            applies = version!='R12' and (row['layer']!='F231_mtext_multibyte' or version in ['2000','2004'])
            assert (row['layer'] in entities)==applies
            if applies:
                entity = entities[row['layer']]
                assert entity.text==row['text']
                assert entity.dxf.char_height==3.5 and entity.dxf.width==40 and entity.dxf.style=='Standard'
        assert ('F240_mtext_static_columns' in entities)==(VERSIONS[version] in LATE)
        if VERSIONS[version] in LATE:
            assert entities['F240_mtext_static_columns'].columns.defined_height==18


def test_W1_header_symbol_linetypes_exist_at_every_version(generated):
    drawings,_ = generated()
    for (iid,version,encoding),data in drawings.items():
        if iid==NEW[2]:
            assert {'ZEV_DIMLINE','ZEV_EXTONE','ZEV_EXTTWO'} <= {e.dxf.name for e in data['doc'].linetypes}


def test_W4_privacy_scan_of_temporary_drawings(generated):
    from programs import privacy
    drawings,_ = generated()
    for data in drawings.values():
        assert not privacy.scan(data['path'])
        assert not privacy.scan_local_paths(data['path'].read_bytes())


def test_V4_all_86_keys_close_only_via_passing_defining_field(generated):
    drawings,_ = generated()
    mappings = [(NEW[0], row['key'], row['layer']+'.placement') for row in CONTAINERS]
    for row in MTEXT:
        for key in row['census_keys']:
            mappings.append((NEW[1],key,row['layer']+('.attachment_point' if key.startswith('attachment_point/') else '.commands')))
    mappings.append((NEW[1],'columns/1','F240_mtext_static_columns.column_type'))
    mappings += [(NEW[2],'header/'+row['name'],row['name']+'.value') for row in HEADERS]
    assert len(mappings)==86 and len({key for _,key,_ in mappings})==86
    published = json.loads((ROOT/'results/features_checks.json').read_text())
    for iid,key,fid in mappings:
        passed = [row for (found,_,_),data in drawings.items() if found==iid
                  for row in data['rows'] if row['field']==fid and row['status']=='same']
        assert passed, key
        assert any(row['intent_id']==iid and row['field']==fid and row['status']=='same' and
                   row['file'].startswith('native/ezdxf/') for row in published), key


@pytest.mark.parametrize('fault', ['comparison','audit_error','audit_fix'])
def test_G5_failed_readback_never_publishes_drawing_or_sidecar(tmp_path,monkeypatch,fault):
    run = runner()
    (tmp_path/'results').mkdir()
    (tmp_path/'generators').mkdir()
    # The independent expectation requires exactly one named synthetic layer.
    intent = dict(intent_id='feature_synthetic',representation_id='reference_1',title='Synthetic',
        expected=[dict(id='count',selector=dict(kind='layer_count'),value=1,tolerance=0,versions=['AC1015'])])
    dump(tmp_path/'intent/feature_synthetic.json',intent)
    def build(topic,version):
        doc = ezdxf.new('R2000')
        if fault!='comparison':
            doc.layers.new('ZEV_ONE')
        return doc
    monkeypatch.setattr(run,'TOPICS',['synthetic'])
    monkeypatch.setattr(run,'VERSIONS',{'2000':'AC1015'})
    monkeypatch.setattr(run,'build',build)
    if fault!='comparison':
        from types import SimpleNamespace
        monkeypatch.setattr(ezdxf.document.Drawing,'audit',lambda self: SimpleNamespace(
            errors=['synthetic audit error'] if fault=='audit_error' else [],
            fixes=['synthetic audit fix'] if fault=='audit_fix' else []))
    with pytest.raises((AssertionError,RuntimeError,SystemExit)) as failure:
        run.main(root=tmp_path)
    assert not list((tmp_path/'native/ezdxf').glob('*.dxf')), 'G5: failed drawing is published'
    assert not list((tmp_path/'native/ezdxf').glob('*.provenance.json')), 'G5: failed sidecar is published'
    message = str(failure.value)
    assert 'synthetic' in message and '2000' in message and 'ASCII' in message
    if fault=='comparison':
        assert 'count' in message


def test_G5_published_audit_count_is_195_and_clean():
    audits = json.loads((ROOT/'results/features_audits.json').read_text())
    assert len(audits)==195
    assert all(r['errors']==r['fixes']==0 for r in audits)


def test_G6_cross_dry_plan_discovers_new_native_sources():
    from generators import run_cross
    require_topics()
    work = run_cross.plan('ezdxf__oda')
    all_files = [name for names in work.values() for name in names]
    for iid in NEW:
        assert any(iid.removeprefix('feature_')+'_' in name for name in all_files), iid


def test_DA1_X5_map_coverage_readme_and_size_include_new_topics():
    from map.check_links import page_data
    data = page_data((ROOT/'map/index.html').read_text())
    intents = {p.stem for p in (ROOT/'intent').glob('*.json') if not p.name.endswith('.schema.json')}
    assert set(NEW)<=intents
    assert {topic['id'] for topic in data['topics']}==intents
    for name in ['COVERAGE.md','README.md','SIZE.md']:
        text = (ROOT/name).read_text()
        for iid in NEW:
            assert iid in text or iid.removeprefix('feature_') in text, (name,iid)
    coverage = (ROOT/'COVERAGE.md').read_text()
    pairs = ['ezdxf__autocad', 'ezdxf__bricscad', 'ezdxf__cadcraft',
             'ezdxf__oda', 'oda__bricscad']
    measured = {}
    for pair in pairs:
        path = ROOT / 'results' / ('cross_' + pair + '_checks.json')
        measured[pair] = json.loads(path.read_text()) if path.exists() else []
    for iid in NEW:
        missing = [pair for pair in pairs
                   if not any(row.get('intent_id') == iid for row in measured[pair])]
        matching = [line for line in coverage.splitlines() if iid in line]
        assert len(matching) == 1, (iid, matching)
        columns = [column.strip() for column in matching[0].split('|')]
        assert columns[3] == ('partly measured' if missing else 'measured'), (iid, missing)
        if any(pair.startswith('ezdxf__') for pair in missing):
            assert 'not yet run: ezdxf to' in matching[0], iid
    assert (ROOT/'map/index.html').stat().st_size<=12_000_000


def test_section11_new_native_size_and_runtime_budgets(generated):
    drawings,elapsed = generated()
    assert len(drawings)==39 and elapsed<=120
    assert all(data['path'].stat().st_size<=200_000 for data in drawings.values())
    assert sum(data['path'].stat().st_size for data in drawings.values())<=3_000_000
    assert (ROOT/'map/index.html').stat().st_size<=6_500_000
    for (iid,version,encoding),data in drawings.items():
        for f in load_intent(iid)['expected']:
            if f['selector']['kind'] in KINDS and VERSIONS[version] in f['versions']:
                start = time.perf_counter()
                core.extract(data['doc'],f['selector'])
                assert time.perf_counter()-start<=0.05, f['id']


def test_G4_finish_hook_runs_between_save_and_open(tmp_path,monkeypatch):
    run = runner()
    assert callable(getattr(run,'finish',None)), 'G4: finish hook is missing'
    (tmp_path/'results').mkdir()
    (tmp_path/'generators').mkdir()
    dump(tmp_path/'intent/feature_synthetic.json',dict(intent_id='feature_synthetic',
        representation_id='reference_1',title='Synthetic',expected=[dict(id='count',
        selector=dict(kind='layer_count'),value=1,tolerance=0,versions=['AC1015'])]))
    from programs.adapters import Ezdxf
    events=[]
    class ObservedEzdxf(Ezdxf):
        def save(self,doc,path,*args):
            events.append(('save',Path(path)))
            return super().save(doc,path,*args)
        def open(self,path):
            events.append(('open',Path(path)))
            return super().open(path)
    def finish(topic,path,version,encoding):
        assert topic=='synthetic' and version=='2000' and encoding in ['ASCII','binary']
        assert Path(path).is_file()
        events.append(('finish',Path(path)))
    def build(*args):
        doc=ezdxf.new('R2000')
        doc.layers.new('ZEV_ONE')
        return doc
    monkeypatch.setattr(run,'TOPICS',['synthetic'])
    monkeypatch.setattr(run,'VERSIONS',{'2000':'AC1015'})
    monkeypatch.setattr(run,'build',build)
    monkeypatch.setattr(run,'finish',finish)
    monkeypatch.setattr(run,'Ezdxf',ObservedEzdxf)
    run.main(root=tmp_path)
    assert [name for name,_ in events]==['save','finish','open']*2
    assert all(events[i][1]==events[i+1][1]==events[i+2][1] for i in [0,3])


def test_G5_new_native_provenance_records_pre_audit_digest(tmp_path):
    run = require_topics()
    from test_v06_contracts import scratch
    root=scratch(tmp_path)
    (root/'results').mkdir()
    for iid in NEW:
        run.main(iid,root=root)
    for iid in NEW:
        topic=iid.removeprefix('feature_')
        for version,encoding in CASES:
            path=root/'native/ezdxf'/f'{topic}_{version}_{encoding}.dxf'
            assert path.is_file()
            meta=json.loads(path.with_suffix('.dxf.provenance.json').read_text())
            assert meta['intent_id']==iid and meta['representation_id']=='reference_1'
            assert meta['version']==version and meta['encoding']==encoding
            assert meta['ezdxf_based'] is True and meta['made_by']['script']=='generators/run_features.py'
            # Read the serialized drawing afresh and digest it without auditing it.
            loaded=ezdxf.readfile(path)
            assert meta['content_digest']==core.digest(loaded)
            assert len(meta['made_by']['input_digest'])==64
    before={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in (root/'native/ezdxf').glob('*')}
    for iid in NEW:
        run.main(iid,root=root)
    assert all((p.read_bytes(),p.stat().st_mtime_ns)==state for p,state in before.items())
    audits=json.loads((root/'results/features_audits.json').read_text())
    assert len(audits)==39 and all(r['errors']==r['fixes']==0 for r in audits)
    total=sum(p.stat().st_size for p in before)
    assert total<=3_000_000


def test_T2_T3_stale_score_is_recompared_without_resaving(tmp_path,monkeypatch):
    run = runner()
    (tmp_path/'results').mkdir()
    (tmp_path/'generators').mkdir()
    dump(tmp_path/'intent/feature_synthetic.json',dict(intent_id='feature_synthetic',
        representation_id='reference_1',title='Synthetic',expected=[dict(id='count',
        selector=dict(kind='layer_count'),value=1,tolerance=0,versions=['AC1015'])]))
    def build(*args):
        doc=ezdxf.new('R2000')
        doc.layers.new('ZEV_ONE')
        return doc
    monkeypatch.setattr(run,'TOPICS',['synthetic'])
    monkeypatch.setattr(run,'VERSIONS',{'2000':'AC1015'})
    monkeypatch.setattr(run,'build',build)
    run.main(root=tmp_path)
    result=tmp_path/'results/features_checks.json'
    previous=json.loads(result.read_text())
    for row in previous:
        row['scored_with']['checker']='0'*64
        row['actual']=99
    dump(result,previous)
    snapshots={p:p.read_bytes() for p in (tmp_path/'native/ezdxf').glob('*')}
    def forbidden(*args,**kwargs):
        raise AssertionError('T3: stale score reauthors or resaves a drawing')
    from programs.adapters import Ezdxf
    original_open=Ezdxf.open
    opened=[]
    def observed_open(self,path):
        opened.append(Path(path))
        return original_open(self,path)
    monkeypatch.setattr(run,'build',forbidden)
    monkeypatch.setattr(Ezdxf,'save',forbidden)
    monkeypatch.setattr(Ezdxf,'open',observed_open)
    run.main(root=tmp_path)
    assert len(opened)==2
    rows=json.loads(result.read_text())
    assert rows and all(row['actual']==1 and row['status']=='same' for row in rows)
    assert all(row['scored_with']['checker']!='0'*64 for row in rows)
    assert all(p.read_bytes()==value for p,value in snapshots.items())


def test_DA1_offline_map_links_and_reference_edition():
    from map.check_links import page_data, local_links, reference_links
    page=(ROOT/'map/index.html').read_text()
    assert set(NEW)<={topic['id'] for topic in page_data(page)['topics']}, 'DA1: new topics are absent'
    assert local_links(page_data(page))
    assert reference_links(page)


def test_DA1_derived_publications_match_regeneration_in_temporary_directory(tmp_path):
    require_topics()
    from checker.derived import rebuild, DERIVED
    rebuild(tmp_path)
    for names,_,_ in DERIVED:
        for name in names:
            assert (tmp_path/name).read_bytes()==(ROOT/name).read_bytes(),name


def test_G4_state_guard_rejects_header_map_mutation(tmp_path, monkeypatch):
    from ezdxf.sections.headervars import HEADER_VAR_MAP
    run = require_topics()
    original = run.finish

    def mutate(*args, **kwargs):
        original(*args, **kwargs)
        definition = HEADER_VAR_MAP['$ACADVER']
        monkeypatch.setitem(HEADER_VAR_MAP, '$ACADVER', definition._replace(default='AC1009'))

    # The full generation contract detects a library default changed by the hook.
    monkeypatch.setattr(run, 'finish', mutate)
    with pytest.raises(AssertionError):
        test_G4_header_injection_preserves_library_state_and_old_topics(tmp_path)
