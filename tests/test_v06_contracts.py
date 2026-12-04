"""Wave 1a stamp, validation, citations, inventory, and source preservation."""
import ast
import copy
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import ezdxf
import pytest
from jsonschema import Draft202012Validator

from v06_spec_cases import (ROOT, NEW, KINDS, OLD_KINDS, ALL, MOD, LATE,
                            CONTAINERS, MTEXT, HEADERS, dump, field, load_intent, placement)
from checker import scoring


def baseline(path):
    return subprocess.run(['git', 'show', '1fd0cfe5:' + path], cwd=ROOT,
                          capture_output=True, check=True).stdout


def old_intents():
    result = subprocess.run(['git', 'ls-tree', '-r', '--name-only', '1fd0cfe5', 'intent'],
                            cwd=ROOT, capture_output=True, check=True, text=True)
    return [Path(name).stem for name in result.stdout.splitlines()
            if name.endswith('.json') and not name.endswith('.schema.json')]


def scratch(root):
    for folder in ['intent', 'generators', 'checker', 'programs']:
        shutil.copytree(ROOT / folder, root / folder, ignore=shutil.ignore_patterns('__pycache__'))
    return root


def test_T1_extensions_digest_changes_only_new_intents_on_each_file_edit(tmp_path):
    root = scratch(tmp_path)
    for iid in NEW:
        load_intent(iid)
    files = sorted((root / 'checker/selector_kinds').rglob('*.py'))
    assert files, 'T1: selector sources are missing'
    ids = old_intents() + list(NEW)
    before = {iid: scoring.stamp(root, iid) for iid in ids}
    assert all(set(before[iid]) == {'checker', 'ezdxf', 'versions', 'intent'} for iid in old_intents())
    assert all(set(before[iid]) == {'checker', 'ezdxf', 'versions', 'intent', 'extensions'} for iid in NEW)
    for path in files:
        source = path.read_bytes()
        path.write_bytes(source + b'\n')
        after = {iid: scoring.stamp(root, iid) for iid in ids}
        assert all(after[iid] != before[iid] for iid in NEW), path
        assert all(after[iid] == before[iid] for iid in old_intents()), path
        path.write_bytes(source)
    (root / 'checker/selector_kinds/synthetic_digest_probe.py').write_text('# Synthetic digest input.\n')
    assert all(scoring.stamp(root, iid) != before[iid] for iid in NEW)
    assert all(scoring.stamp(root, iid) == before[iid] for iid in old_intents())


def test_T1_removing_extension_stamp_makes_new_rows_stale(tmp_path):
    root = scratch(tmp_path)
    for iid in NEW:
        load_intent(iid)
        stamp = scoring.stamp(root, iid)
        assert 'extensions' in stamp, 'T1: new intent lacks its extension digest'
        row = dict(status='same', scored_with=stamp, writer_engine='ezdxf', reader_engine='ezdxf', shared_engine=True)
        assert scoring.current([row], root, iid)
        row['scored_with'] = {k: v for k, v in stamp.items() if k != 'extensions'}
        assert not scoring.current([row], root, iid)


def test_T2_old_core_hash_cannot_be_current_and_no_equivalence_table_exists():
    prior = hashlib.sha256(baseline('checker/core.py')).hexdigest()
    now = hashlib.sha256((ROOT / 'checker/core.py').read_bytes()).hexdigest()
    assert now != prior, 'T2: dispatch has not changed core yet'
    for folder in ['checker', 'generators']:
        for path in (ROOT / folder).rglob('*.py'):
            assert prior not in path.read_text() and prior[:8] not in path.read_text(), path
    assert prior[:8] not in (ROOT / 'regenerate.py').read_text()
    for iid in old_intents():
        stamp = scoring.stamp(ROOT, iid)
        assert stamp['checker'] == now
        row = dict(status='same', scored_with=dict(stamp, checker=prior),
                   writer_engine='ezdxf', reader_engine='ezdxf', shared_engine=True)
        assert not scoring.current([row], ROOT, iid), iid


def test_T3_X4_conductor_rescore_keeps_existing_rows_except_stamps():
    """T3 release gate reads measurements; this test never performs the conductor's rescore."""
    prior = hashlib.sha256(baseline('checker/core.py')).hexdigest()
    assert hashlib.sha256((ROOT/'checker/core.py').read_bytes()).hexdigest() != prior, 'T3: core dispatch is missing'
    paths = subprocess.run(['git', 'ls-tree', '-r', '--name-only', '1fd0cfe5', 'results'],
                           cwd=ROOT, check=True, capture_output=True, text=True).stdout.splitlines()
    for name in paths:
        if not name.endswith('checks.json'):
            continue
        before = json.loads(baseline(name))
        if not isinstance(before, list):
            continue
        after = json.loads((ROOT/name).read_text())
        assert isinstance(after, list), name
        def key(row):
            return tuple(row.get(k) for k in ('file', 'intent_id', 'field', 'reader', 'converter'))
        stored = {key(row): row for row in after}
        scored = {}
        for old in before:
            row = stored[key(old)]
            assert {k:v for k,v in row.items() if k != 'scored_with'} == {
                k:v for k,v in old.items() if k != 'scored_with'}, (name, key(old))
            if row.get('status') != 'refused':
                scored.setdefault(row['intent_id'], []).append(row)
        for iid, rows in scored.items():
            assert scoring.current(rows, ROOT, iid), (name, iid)


def validator():
    return Draft202012Validator(json.loads((ROOT/'intent/intent.schema.json').read_text()))


def test_V1_schema_adds_kinds_properties_and_validates_new_intents():
    schema = validator()
    enum = schema.schema['properties']['expected']['items']['properties']['selector']['properties']['kind']['enum']
    assert set(enum) == OLD_KINDS | KINDS
    for iid in NEW:
        schema.validate(load_intent(iid))


@pytest.mark.parametrize('mutation', ['unknown_attr', 'parent_line', 'missing_space', 'relative_old',
    'relative_missing', 'relative_negative', 'relative_above_one', 'parent_missing', 'bad_container', 'header_dollar'])
def test_V1_invalid_selector_mutations_are_rejected(mutation):
    schema = validator()
    intent = copy.deepcopy(load_intent(NEW[0]))
    target = next(f for f in intent['expected'] if f['selector']['kind'] == 'container_entity'
                  and f['selector']['table'] == 'LINE')
    if mutation == 'unknown_attr':
        target['selector']['attr'] = 'redraw_order'
    elif mutation == 'parent_line':
        target['selector']['parent'] = 'INSERT'
    elif mutation == 'missing_space':
        del target['selector']['space']
    elif mutation == 'bad_container':
        target['selector']['container'] = 'model'
    elif mutation == 'parent_missing':
        target = next(f for f in intent['expected'] if f['selector']['kind'] == 'container_entity'
                      and f['selector']['table'] == 'ATTRIB')
        del target['selector']['parent']
    elif mutation == 'relative_old':
        target = next(f for f in intent['expected'] if f['selector']['kind'] == 'feature_attr')
        target['relative_tolerance'] = 1e-9
    else:
        intent = copy.deepcopy(load_intent(NEW[2]))
        target = intent['expected'][0]
        if mutation == 'relative_missing':
            del target['relative_tolerance']
        elif mutation == 'header_dollar':
            target['selector']['name'] = 'DIMFXL'
        else:
            target['relative_tolerance'] = -1 if mutation == 'relative_negative' else 1.00001
    assert not schema.is_valid(intent), mutation


def test_V1_closed_attributes_exclude_compare_special_cases():
    v = validator()
    for iid in NEW[:2]:
        intent = load_intent(iid)
        target = next(f for f in intent['expected'] if f['selector']['kind'] in KINDS)
        for attr in ['redraw_order', 'acis_bbox_size', 'unexpected', 'opaque_values', 'frozen_layers']:
            changed = copy.deepcopy(intent)
            next(f for f in changed['expected'] if f['id'] == target['id'])['selector']['attr'] = attr
            assert not v.is_valid(changed), (iid, attr)


def test_V2_header_and_mtext_citations_have_honest_fallbacks():
    from intent.reference_pages import PAGES
    from intent.references import author_references
    base = 'https://help.autodesk.com/cloudhelp/2024/ENU/AutoCAD-DXF/files/GUID-'
    header = base + 'A85E8E67-27CD-4C59-BE61-4DC9FADBE74A.htm'
    legacy = base + 'ED26E626-BC45-4256-9914-87E5FFE934B8.htm'
    assert PAGES['HEADER'] == header and PAGES['LEGACY_HEADER'] == legacy
    fallback = "Not listed on the HEADER page of the Reference; the HEADER page is cited for the section's name, group code and value structure."
    for f in load_intent(NEW[2])['expected']:
        name = f['selector']['name']
        assert f['reference']['url'] == (legacy if name in ['$VIEWCTR', '$VIEWSIZE', '$GRIDMODE', '$SNAPSTYLE'] else header)
        if name in ['$VIEWCTR', '$VIEWSIZE', '$GRIDMODE', '$SNAPSTYLE']:
            assert fallback not in f['reference']['basis'], name
            authored = author_references(dict(expected=[copy.deepcopy(f)]))['expected'][0]
            assert authored['reference']['url'] == legacy
            assert fallback not in authored['reference']['basis'], name
        else:
            assert fallback in f['reference']['basis']
            assert f['reference']['basis_type'] == 'synthetic'
    for f in load_intent(NEW[1])['expected']:
        if f['selector']['kind'] == 'mtext_content' and f['selector']['attr'] in ['commands', 'text']:
            basis = f['reference']['basis'].lower()
            assert '2024' in basis and 'no inline' in basis and 'stored' in basis and 'command' in basis
        authored = author_references(dict(expected=[copy.deepcopy(f)]))['expected'][0]
        assert authored['reference']['url'] == f['reference']['url']
    for f in load_intent(NEW[0])['expected']:
        if f['selector']['kind'] == 'container_entity':
            assert author_references(dict(expected=[copy.deepcopy(f)]))['expected'][0]['reference']['url'] == PAGES[f['selector']['table']]


def inventory_module():
    sys.path.insert(0, str(ROOT/'standard'))
    from standard import build_inventory
    return build_inventory


@pytest.mark.parametrize('selector,items', [
    (placement(), [('entity', 'LINE')]),
    (placement('ATTRIB', parent='INSERT'), [('entity', 'ATTRIB'), ('entity', 'INSERT')]),
    (dict(kind='mtext_content', name='F220', attr='commands'), [('entity', 'MTEXT')]),
    (dict(kind='header_value', name='$TITLE'), [('header', '$TITLE')]),
])
def test_V3_selector_inventory_mapping(selector, items):
    assert inventory_module().selector_items(selector, {}, 'synthetic') == items


def test_V3_shared_header_citation_credits_only_named_selector(tmp_path):
    inventory = inventory_module()
    # Empty native folders isolate selector credit from incidental default headers.
    for folder in ['intent', 'generators', 'native']:
        (tmp_path/folder).mkdir()
    for name in ['DESIGN.md', 'COVERAGE.md', 'intent/SCHEMA.md', 'checker/core.py']:
        path = tmp_path/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('Synthetic inventory input.\n')
    before, _ = inventory.build(tmp_path)
    intent = load_intent(NEW[2])
    dump(tmp_path/'intent'/ (NEW[2]+'.json'), intent)
    after, evidence = inventory.build(tmp_path)
    old = {r['name']:r['dataset']['status'] for r in before if r['kind'] == 'header'}
    changed = {r['name'] for r in after if r['kind']=='header' and r['dataset']['status'] != old[r['name']]}
    assert changed == {'$VIEWCTR', '$VIEWSIZE', '$GRIDMODE', '$SNAPSTYLE'}
    noncatalog = {r['type'] for r in evidence['noncatalog_assertions']}
    assert noncatalog == {r['name'] for r in HEADERS} - changed


@pytest.mark.parametrize('file,terms', [
    ('intent/SCHEMA.md', ['container_entity', 'mtext_content', 'header_value', 'relative_tolerance',
                           'placement', 'HEADER', 'legacy', 'inline']),
    ('standard/README.md', ['HEADER', 'citation', 'selector']),
])
def test_V5_documentation_names_new_contracts(file, terms):
    text = (ROOT/file).read_text()
    assert all(term.lower() in text.lower() for term in terms), file
    if file == 'standard/README.md':
        paragraphs = text.split('\n\n')
        assert any('HEADER' in paragraph and 'citation' in paragraph.lower()
                   and ('no ' in paragraph.lower() or 'only' in paragraph.lower())
                   and 'selector' in paragraph.lower() for paragraph in paragraphs)


@pytest.mark.parametrize('iid', NEW)
def test_O1_M1_W1_identity_and_feature_grouping(iid):
    intent = load_intent(iid)
    assert intent['intent_id'] == iid and intent['representation_id'] == 'reference_1'
    assert 'status' not in intent
    assert all(f['selector']['kind'] != 'identity' for f in intent['expected'])
    assert set(intent['feature_fields']) == set(intent['features'])
    assigned = []
    for name, fields in intent['feature_fields'].items():
        assert fields
        assigned += fields
        assert all(next(f for f in intent['expected'] if f['id']==key)['selector']['name'] == name for key in fields)
    assert sorted(assigned) == sorted(f['id'] for f in intent['expected'])


def test_O4_container_table_fields_and_applicability():
    intent = load_intent(NEW[0])
    assert set(intent['features']) == {r['layer'] for r in CONTAINERS} and len(intent['features']) == 26
    fields = {f['id']:f for f in intent['expected']}
    for row in CONTAINERS:
        name = row['layer']
        layer = fields[name+'.layer']
        assert layer['selector'] == dict(kind='table', table='layers', name=name, attr='name')
        assert layer['value'] == name and set(layer['versions']) == set(ALL)
        container = 'block' if '_block_' in name else 'paper'
        space = 'ZEV_CONTAINER' if container=='block' else 'ZEV_SHEET'
        f = fields[name+'.placement']
        expected_selector = placement(row['table'], name, container, space)
        if row['parent']:
            expected_selector['parent'] = row['parent']
        assert f['selector'] == expected_selector
        assert f['value'] == [[container, space]] * (3 if row['table']=='VERTEX' else 1)
        assert set(f['versions']) == set(ALL if row['versions']=='all' else MOD)
    from checker.core import applicable_fields
    r12 = applicable_fields(intent, 'AC1009')
    assert len(r12) == 28
    assert sum(not f['id'].endswith('.layer') for f in r12) == 2


def test_O5_container_description_lists_each_key_once():
    description = load_intent(NEW[0])['description']
    for row in CONTAINERS:
        assert description.count(row['key']) == 1, row['key']


def test_M1_M3_mtext_literal_fields_and_versions():
    intent = load_intent(NEW[1])
    assert len(intent['features']) == 21
    assert set(intent['features']) == {r['layer'] for r in MTEXT} | {'F240_mtext_static_columns'}
    fields = {f['id']: f for f in intent['expected']}
    for row in MTEXT:
        name = row['layer']
        assert set(fields[name+'.layer']['versions']) == set(ALL)
        for key in row['census_keys']:
            assert key in intent['description']
        for attr in ['text', 'commands']:
            if attr == 'text' and int(name[1:4]) < 225 or attr == 'commands' and 'commands' not in row:
                assert name+'.'+attr not in fields
                continue
            f = fields[name+'.'+attr]
            assert f['value'] == row[attr]
            assert set(f['versions']) == set(['AC1015','AC1018'] if 'F231_' in name else MOD)
            assert f['selector'] == dict(kind='mtext_content', name=name, attr=attr)
        if int(name[1:4]) < 225:
            assert fields[name+'.attachment_point']['value'] == [3,6,7,8,9][int(name[1:4])-220]
    for attr,value in [('column_type',1),('column_count',2),('column_width',20.0),('column_gutter_width',2.0)]:
        f = fields['F240_mtext_static_columns.'+attr]
        assert f['value'] == value and set(f['versions']) == set(LATE)
    from checker.core import applicable_fields
    assert all(f['id'].endswith('.layer') for f in applicable_fields(intent,'AC1009'))
    assert len(applicable_fields(intent,'AC1009')) == 21
    assert 'columns/1' in intent['description']


def header_versions(row):
    return ALL if row['versions']=='all 7' else ['AC1009'] if row['versions']=='AC1009 only' else MOD if row['versions']=='AC1015 and later' else LATE


def test_W1_W3_header_literal_table_and_default_independence():
    from ezdxf.sections.headervars import HEADER_VAR_MAP
    intent = load_intent(NEW[2])
    assert set(intent['features']) == {r['name'] for r in HEADERS} and len(intent['features']) == 37
    assert len(intent['expected']) == 37 and '$HANDLING' not in intent['features']
    fields = {f['id']:f for f in intent['expected']}
    for row in HEADERS:
        f = fields[row['name']+'.value']
        assert f['selector'] == dict(kind='header_value', name=row['name'])
        assert f['value'] == row['value'] and f['tolerance'] == 0 and f['relative_tolerance'] == 1e-9
        assert set(f['versions']) == set(header_versions(row))
        if row['name'] in HEADER_VAR_MAP:
            assert f['value'] != HEADER_VAR_MAP[row['name']].default
        for version in f['versions']:
            doc = ezdxf.new(version)
            if row['name'] in doc.header:
                assert f['value'] != doc.header[row['name']]
    for name, documented in [('$LINMAX','$LIMMAX'),('$LINMIN','$LIMMIN')]:
        basis = fields[name+'.value']['reference']['basis']
        assert documented in basis and name in basis


def merge_changed_paths():
    return set(subprocess.run(['git', 'diff', '--name-only', '1fd0cfe5', '4bafb92f'],
        cwd=ROOT, check=True, capture_output=True, text=True).stdout.splitlines())


def test_section8_existing_sources_and_drawings_are_byte_identical():
    output = subprocess.run(['git','ls-tree','-r','1fd0cfe5',
        'intent','native','cross','generators','programs/adapters.py'], cwd=ROOT,
        check=True, capture_output=True, text=True).stdout
    protected_generators = {'features.py','masters_abcd.py','masters_ghijn.py','master_l.py','background.py'}
    excluded = merge_changed_paths()
    for line in output.splitlines():
        metadata, name = line.split('\t',1)
        path = Path(name)
        if name not in excluded and (path.parts[0] in {'native','cross'} or
            path.parts[0]=='intent' and path.suffix=='.json' and not name.endswith('.schema.json') or
            path.parts[0]=='generators' and (path.name in protected_generators or 'autolisp' in path.parts or 'cadcraft' in path.parts) or
            name=='programs/adapters.py'):
            data=(ROOT/name).read_bytes()
            actual=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
            assert actual == metadata.split()[2], name
    assert len(json.loads((ROOT/'results/audits.json').read_text())) == 77


def test_G1_no_new_top_level_generator_sources():
    names = subprocess.run(['git','ls-tree','-r','--name-only','1fd0cfe5','generators'],
        cwd=ROOT,check=True,capture_output=True,text=True).stdout.splitlines()
    before = {Path(name).name for name in names if len(Path(name).parts)==2 and name.endswith('.py')}
    excluded = merge_changed_paths()
    before = {name for name in before if 'generators/' + name not in excluded}
    assert {p.name for p in (ROOT/'generators').glob('*.py')
            if p.relative_to(ROOT).as_posix() not in excluded} == before


def test_section8_rejects_change_outside_merge(monkeypatch):
    name = 'generators/features.py'
    assert name not in merge_changed_paths()
    original_run = subprocess.run

    def run(args, **kwargs):
        if args[:3] == ['git', 'ls-tree', '-r']:
            return subprocess.CompletedProcess(args, 0, '100644 blob ' + '0' * 40 + '\t' + name)
        return original_run(args, **kwargs)

    monkeypatch.setattr(subprocess, 'run', run)
    monkeypatch.setattr(Path, 'read_bytes', lambda self: b'changed')
    with pytest.raises(AssertionError, match=name):
        test_section8_existing_sources_and_drawings_are_byte_identical()


def test_V1_V2_validator_checks_all_intents_in_temporary_root(tmp_path,monkeypatch):
    from intent import validate
    root=scratch(tmp_path)
    for iid in NEW:
        load_intent(iid)
    monkeypatch.setattr(validate,'R',root)
    validate.main()


REFUSED_FIELDS={'file','intent_id','field','reader','converter','self_read','status','expected','actual','tolerance','detail'}
REFUSED_CONSTANTS={'field':'open','self_read':False,'status':'refused','expected':None,'actual':None,'tolerance':0}


class RefusedRowNormalizer(ast.NodeTransformer):
    """Map the old refused-row dict literal and the new refused_row(...) call to one token.

    The token carries the five varying inputs (file, intent id, reader, converter, detail), so a call
    that passes a different value than the literal did still differs. A trailing [:300] on the detail
    is the old per-site truncation; the helper now applies it. The sidecar read_error that used the raw
    message now reads the helper row's detail; that is mapped back to the message expression.
    """
    def __init__(self):
        self.detail_of_row=None
        self.token_of_row=None

    @staticmethod
    def strip300(node):
        if (isinstance(node,ast.Subscript) and isinstance(node.slice,ast.Slice) and node.slice.lower is None
                and node.slice.step is None and isinstance(node.slice.upper,ast.Constant) and node.slice.upper.value==300):
            return node.value
        return node

    def token(self,file,intent,reader,converter,detail):
        detail=self.strip300(detail)
        self.last_detail=detail
        parts=[ast.dump(n,include_attributes=False) for n in (file,intent,reader,converter,detail)]
        return ast.Constant(value='REFUSED_ROW'+repr(parts)),detail

    def visit_Call(self,node):
        node=self.generic_visit(node)
        if isinstance(node.func,ast.Name) and node.func.id=='dict':
            keys={k.arg:k.value for k in node.keywords}
            if (not node.args and None not in keys and set(keys)==REFUSED_FIELDS and all(
                    isinstance(keys[k],ast.Constant) and keys[k].value==v and type(keys[k].value) is type(v)
                    for k,v in REFUSED_CONSTANTS.items())):
                return self.token(keys['file'],keys['intent_id'],keys['reader'],keys['converter'],keys['detail'])[0]
        if isinstance(node.func,ast.Name) and node.func.id=='refused_row' and len(node.args)==5 and not node.keywords:
            return self.token(*node.args)[0]
        return node

    def visit_Assign(self,node):
        node.value=self.visit(node.value)
        if (len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id=='row'
                and isinstance(node.value,ast.Constant) and str(node.value.value).startswith('REFUSED_ROW')):
            self.token_of_row=node.value
            self.detail_of_row=self.last_detail
            return None
        node.targets=[self.visit(t) for t in node.targets]
        return node

    def visit_List(self,node):
        node=self.generic_visit(node)
        if self.token_of_row is not None and len(node.elts)==1 and isinstance(node.elts[0],ast.Name) and node.elts[0].id=='row':
            node.elts=[self.token_of_row]
        return node

    def visit_Subscript(self,node):
        node=self.generic_visit(node)
        if (self.token_of_row is not None and isinstance(node.value,ast.Name) and node.value.id=='row'
                and isinstance(node.slice,ast.Constant) and node.slice.value=='detail'):
            # the old code stored the raw message expression itself
            return copy.deepcopy(self.detail_of_row)
        return node


X2_BLOCK=ast.dump(ast.parse("""
if fmt == 'DWG' and isinstance(doc, str) and is_hang(doc):
    emit(f'{rel}: {privacy.scrub_detail(doc)}; keeping previous results')
    continue
""").body[0],include_attributes=False)
X1_CALLS={'write_json','scrub_detail','type','RuntimeError','sorted','items','values'}


def is_x1_block(node):
    """The X1 stop: `if fmt == 'DWG':` whose body only writes the checks files and raises RuntimeError from ex."""
    if not (isinstance(node,ast.If) and not node.orelse and ast.dump(node.test)==ast.dump(ast.parse("fmt == 'DWG'",mode='eval').body)):
        return False
    if not all(isinstance(n,(ast.Expr,ast.If,ast.Assign,ast.Raise)) for n in node.body):
        return False
    last=node.body[-1]
    if not (isinstance(last,ast.Raise) and isinstance(last.exc,ast.Call) and getattr(last.exc.func,'id',None)=='RuntimeError'
            and isinstance(last.cause,ast.Name) and last.cause.id=='ex'):
        return False
    for n in ast.walk(node):
        if isinstance(n,ast.Call):
            name=n.func.id if isinstance(n.func,ast.Name) else getattr(n.func,'attr',None)
            if name not in X1_CALLS:
                return False
        if isinstance(n,(ast.Delete,ast.Try,ast.With,ast.For,ast.While)):
            return False
    return True


class RescoreStopNormalizer(ast.NodeTransformer):
    """Factors out exactly the X1/X2 allowance: the is_hang import, the X1 block as the first statement of the
    rescore `except Exception as ex:` handler, and the X2 block (pinned exactly) right after that try statement."""

    def visit_ImportFrom(self,node):
        if node.module=='programs.outcomes' and [(a.name,a.asname) for a in node.names]==[('is_hang',None)] and node.level==0:
            return None
        return node

    def visit_For(self,node):
        node=self.generic_visit(node)
        body=[]
        for i,stmt in enumerate(node.body):
            if (isinstance(stmt,ast.Try) and len(stmt.handlers)==1 and stmt.handlers[0].name=='ex'
                    and stmt.handlers[0].body and is_x1_block(stmt.handlers[0].body[0])):
                stmt.handlers[0].body=stmt.handlers[0].body[1:]
            if isinstance(stmt,ast.If) and ast.dump(stmt,include_attributes=False)==X2_BLOCK and body and isinstance(body[-1],ast.Try):
                continue
            body.append(stmt)
        node.body=body
        return node


def normalized_run_cross(source):
    """run_cross.py with the P2 and X1/X2 changes factored out; any other difference survives in the dump."""
    tree=ast.parse(source)
    tree=RescoreStopNormalizer().visit(tree)
    tree.body=[n for n in tree.body if not (isinstance(n,ast.FunctionDef) and n.name=='refused_row')]
    normalizer=RefusedRowNormalizer()
    tree=normalizer.visit(tree)
    ast.fix_missing_locations(tree)
    return ast.dump(tree,include_attributes=False)


def test_section8_other_runners_and_generic_comparison_are_unchanged():
    for name in ['generators/run_bricscad.py','generators/run_autocad.py','generators/run_cadcraft.py']:
        assert (ROOT/name).read_bytes()==baseline(name),name
    assert normalized_run_cross((ROOT/'generators/run_cross.py').read_text())==\
        normalized_run_cross(baseline('generators/run_cross.py').decode())
    old=ast.parse(baseline('checker/core.py'))
    new=ast.parse((ROOT/'checker/core.py').read_text())
    unchanged={'equal','compare','digest','applicable_fields','encoding_intent'}
    for name in unchanged:
        before=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name==name)
        after=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name==name)
        assert ast.dump(before,include_attributes=False)==ast.dump(after,include_attributes=False),name


def test_section8_run_cross_normalizer_rejects_unrelated_and_p2_misuse():
    """The P2 allowance is narrow: other edits, wrong helper arguments and a modified literal still differ."""
    current=(ROOT/'generators/run_cross.py').read_text()
    reference=normalized_run_cross(baseline('generators/run_cross.py').decode())
    assert normalized_run_cross(current)==reference
    mutations=[
        ("CHUNK = {'autocad': 40","CHUNK = {'autocad': 41"),                                   # unrelated one-line change
        ("    return f'{name} does not write","    return f'{name} never writes"),                  # unrelated, near the helper
        ("refused_row(rel, side['intent_id'], f'{resaver.name} {resaver.build}', None, err)",
         "refused_row(rel, side['intent_id'], f'{resaver.name}', None, err)"),                  # wrong reader passed
        ("refused_row(rel, side['intent_id'], f'{resaver.name} {resaver.build}', None, err)",
         "refused_row(rel, side['intent_id'], f'{resaver.name} {resaver.build}', None, 'fixed')"),  # wrong detail passed
        ("read_error=row['detail']","read_error='x'"),                                          # sidecar no longer carries the message
        ("keeping previous results')\n            continue","keeping previous result')\n            continue"),   # X2 emit text edited
        ("keeping previous results')\n            continue","keeping previous results')\n            pass"),       # X2 continue replaced
        ("if fmt == 'DWG' and isinstance(doc, str) and is_hang(doc):","if fmt == 'DWG' and isinstance(doc, str):"),  # X2 test widened
        ("                raise RuntimeError(f'{rel}: {detail}') from ex","                shutil.rmtree(dest)\n                raise RuntimeError(f'{rel}: {detail}') from ex"),  # X1 block does extra work
        ("from programs.outcomes import is_hang","from programs.outcomes import is_hang, reader_no_answer"),  # import widened
    ]
    for before,after in mutations:
        assert current.count(before)==1,before
        assert normalized_run_cross(current.replace(before,after))!=reference,after
    extra=current.replace("def gap_reason(","def extra_helper():\n    return 1\n\n\ndef gap_reason(",1)
    assert normalized_run_cross(extra)!=reference


def test_V1_generated_schema_matches_its_authoring_source(tmp_path):
    import runpy
    source=tmp_path/'schema_build.py'
    source.write_bytes((ROOT/'intent/schema_build.py').read_bytes())
    runpy.run_path(str(source),run_name='__main__')
    assert json.loads((tmp_path/'intent.schema.json').read_text()) == json.loads((ROOT/'intent/intent.schema.json').read_text())


def test_T1_digest_includes_relative_paths_and_nested_python_sources(tmp_path):
    root=scratch(tmp_path)
    for iid in NEW:
        load_intent(iid)
    directory=root/'checker/selector_kinds'
    assert directory.is_dir(),'T1: selector subpackage is missing'
    before={iid:scoring.stamp(root,iid) for iid in NEW}
    path=next(directory.glob('*.py'))
    renamed=directory/('synthetic_'+path.name)
    path.rename(renamed)
    assert all(scoring.stamp(root,iid)!=before[iid] for iid in NEW)
    renamed.rename(path)
    (directory/'nested').mkdir()
    (directory/'nested/synthetic.py').write_text('# Synthetic nested stamp input.\n')
    assert all(scoring.stamp(root,iid)!=before[iid] for iid in NEW)


def test_T1_nonpython_files_do_not_change_extension_digest(tmp_path):
    root=scratch(tmp_path)
    for iid in NEW:
        load_intent(iid)
    before={iid:scoring.stamp(root,iid) for iid in NEW}
    path=root/'checker/selector_kinds/synthetic.txt'
    path.write_text('Synthetic documentation.\n')
    assert all(scoring.stamp(root,iid)==before[iid] for iid in NEW)
