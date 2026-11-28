"""Native authoring evidence is distinct from cross saves and reader loss."""
import contextlib
import io
import json
from pathlib import Path

from test_map_views import builder, corpus, write_json
from map.check_links import page_data
from checker.attribution import outcome, counts
from generators import write_coverage


def test_native_refusal_gap_and_author(builder, corpus, monkeypatch):
    root = corpus
    caps = json.loads((root/'programs/capabilities.json').read_text())
    caps['autocad'] = dict(name='AutoCAD LT', outputs=[['DXF','2000','ASCII'],['DXF','2018','ASCII']])
    write_json(root, 'programs/capabilities.json', caps)
    pairs = json.loads((root/'programs/pairs.json').read_text())
    pairs.append(dict(writer='autocad',resaver='oda',sources='native/autocad'))
    write_json(root, 'programs/pairs.json', pairs)
    source = 'native/autocad/text_2018_ASCII.dxf'
    (root/source).parent.mkdir(parents=True)
    (root/source).write_text('Synthetic drawing placeholder')
    write_json(root, source+'.provenance.json', dict(intent_id='text',program='autocad',build='synthetic',format='DXF',version='2018',encoding='ASCII',content_digest='synthetic'))
    refused = 'native/autocad/text_2000_ASCII.dxf'
    reason = 'AutoCAD LT: Unable to save to drawing'
    gap = 'Synthetic author cannot create this feature'
    write_json(root,'results/native_autocad_checks.json',[
        dict(file=refused,intent_id='text',field='open',status='refused',detail=reason,reader='ezdxf'),
        dict(file=source,intent_id='text',field='align',status='absent',gap=gap,reader='ezdxf')])
    monkeypatch.setattr(builder,'ROOT',root)
    with contextlib.redirect_stdout(io.StringIO()): builder.main()
    data = page_data((root/'map/index.html').read_text())
    topic = next(t for t in data['topics'] if t['id']=='text')
    cell = topic['features'][0]['cells'][data['columns'].index(['DXF','2000','ASCII'])]
    run = next(r for r in cell['runs'] if r['output']==refused)
    assert run['status']=='refused' and run['unavailable']
    assert run['diffs'][0]['detail']==reason
    assert refused not in cell['files']
    gap_cell = topic['features'][0]['cells'][data['columns'].index(['DXF','2018','ASCII'])]
    run = next(r for r in gap_cell['runs'] if r['output']==source)
    assert run['status']=='capability gap' and run['diffs'][0]['gap']==gap
    assert run['field_counts'].get('lost',0)==0
    assert next(p for p in data['main_view']['programs'] if p['id']=='autocad')['name']=='AutoCAD LT'
    main = builder.main_view_rows(root)
    text = next(row for g in main['groups'] for row in g['rows'] if row['name']=='TEXT')
    assert text['programs']['autocad']['writes']['status']=='refused'
    assert 'autocad__oda' in data['comparisons']
    # A pure authoring gap remains visible even when its raw checker state is absent.
    measured = json.loads((root/'results/native_autocad_checks.json').read_text())
    write_json(root, 'results/native_autocad_checks.json', measured[1:])
    gap_view = builder.main_view_rows(root)
    gap_item = next(row for group in gap_view['groups'] for row in group['rows'] if row['name']=='TEXT')
    assert gap_item['programs']['autocad']['writes']['status']=='capability gap'
    assert gap_item['programs']['autocad']['writes']['evidence'][0]['gap']==gap
    write_json(root, 'results/native_autocad_checks.json', measured)
    monkeypatch.setattr(write_coverage,'R',root)
    write_coverage.main(root/'COVERAGE.md',root/'map/index.html')
    coverage = (root/'COVERAGE.md').read_text()
    assert f'| AutoCAD LT | {refused} | open | refused | {reason}' in coverage
    assert f'| AutoCAD LT | {source} | align | capability gap | {gap}' in coverage
    assert '| native/autocad | 1 | DXF ASCII | 0 | 0 | 0 | 0 | 1 | 1 |' in coverage
    # Placement also works when this author has no successful output for the topic.
    (root/source).unlink()
    (root/(source+'.provenance.json')).unlink()
    write_json(root, 'results/native_autocad_checks.json', measured[:1])
    with contextlib.redirect_stdout(io.StringIO()): builder.main()
    data = page_data((root/'map/index.html').read_text())
    topic = next(t for t in data['topics'] if t['id']=='text')
    cell = topic['features'][0]['cells'][data['columns'].index(['DXF','2000','ASCII'])]
    assert next(r for r in cell['runs'] if r['output']==refused)['status']=='refused'



def test_gap_is_not_loss():
    row = dict(status='absent',gap='Synthetic limitation')
    assert outcome([row])=='capability gap'
    assert counts([outcome([row])])['lost']==0
