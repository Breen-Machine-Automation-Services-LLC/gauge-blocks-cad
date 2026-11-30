"""Wave 1a S1-S4, O3/O3a, M2, W2, and sections 5-7 contracts."""
import ast
import importlib
import io
import json
import subprocess
import sys
import types
from collections.abc import Mapping
from pathlib import Path

import ezdxf
import pytest
from ezdxf.lldxf.const import DXFError

from v06_spec_cases import ROOT, KINDS, OLD_KINDS, field, placement, score
from checker import core


def registry():
    """S1 specifies a mapping but leaves its public Python name open."""
    directory = ROOT / 'checker/selector_kinds'
    assert directory.is_dir(), 'S1: checker/selector_kinds subpackage is missing'
    modules = [importlib.import_module('checker.selector_kinds')]
    modules += [importlib.import_module('checker.selector_kinds.' + p.stem)
                for p in directory.glob('*.py') if p.stem != '__init__']
    matches = [value for module in modules for value in vars(module).values()
               if isinstance(value, Mapping) and KINDS <= set(value)]
    assert matches, 'S1: registry mapping is missing'
    assert all(set(value) == KINDS for value in matches)
    return matches[0]


def test_S1_registry_has_exactly_three_kinds():
    assert set(registry()) == KINDS


def test_S1_import_has_no_writes_or_ezdxf_module_mutations(tmp_path):
    # A fresh interpreter observes the import before any selector has been cached.
    script = '''
import sys, json, hashlib, importlib, types
from pathlib import Path
import ezdxf
from ezdxf.sections import headervars
sys.dont_write_bytecode = True

def state():
    return {name: {k: repr(v) for k,v in vars(module).items()
                   if not k.startswith('__') and not isinstance(v, types.ModuleType)}
            for name,module in list(sys.modules.items()) if name.startswith('ezdxf')}
before = state()
def audit(event,args):
    if event == 'open':
        mode = args[1]
        flags = args[2]
        if (isinstance(mode,str) and any(c in mode for c in 'wax+')) or (isinstance(flags,int) and flags & 3):
            raise AssertionError('S1: import writes a file')
    if event in ('os.mkdir','os.remove','os.rename','os.rmdir'):
        raise AssertionError('S1: import mutates files')
sys.addaudithook(audit)
import checker.selector_kinds
for path in Path('checker/selector_kinds').glob('*.py'):
    if path.stem != '__init__': importlib.import_module('checker.selector_kinds.'+path.stem)
after = state()
assert all(after[name] == value for name,value in before.items()), 'S1: ezdxf state changes'
'''
    result = subprocess.run([sys.executable, '-B', '-c', script], cwd=ROOT,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_S2_registry_is_disjoint_from_existing_kinds():
    assert not set(registry()) & OLD_KINDS


def test_S2_registry_rejects_existing_kind_at_import(tmp_path):
    directory = ROOT / 'checker/selector_kinds'
    assert directory.is_dir(), 'S2: registry is missing'
    # Substitute an actual declared key in a private source copy, preserving all validation.
    import shutil
    shutil.copytree(ROOT / 'checker', tmp_path / 'checker', ignore=shutil.ignore_patterns('__pycache__'))
    changed = False
    for path in (tmp_path / 'checker/selector_kinds').glob('*.py'):
        text = path.read_text()
        if "'header_value'" in text or '"header_value"' in text:
            path.write_text(text.replace("'header_value'", "'feature_attr'").replace('"header_value"', '"feature_attr"'))
            changed = True
    assert changed, 'S2: no registry declaration found'
    result = subprocess.run([sys.executable, '-B', '-c',
        "import sys; sys.path.append(" + repr(str(ROOT)) + "); import checker.core; import checker.selector_kinds"],
        cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode != 0, 'S2: overlapping registry imports successfully'
    assert 'feature_attr' in result.stderr, result.stderr
    assert 'ModuleNotFoundError' not in result.stderr, result.stderr


def assert_S3_core_edits(source):
    before = subprocess.run(['git', 'show', '1fd0cfe5:checker/core.py'], cwd=ROOT,
                            check=True, capture_output=True, text=True).stdout
    replacements = [
        ('import hashlib,json,math,re',
         'from checker.selector_kinds import lookup\nimport hashlib,json,math,re'),
        (' box=ezdxf.math.BoundingBox([v for m in acis.mesh_from_body(bodies[0]) for v in m.vertices])',
         " vertices=[v for m in acis.mesh_from_body(bodies[0]) for v in m.vertices]\n"
         " if not vertices:raise KeyError('Missing ACIS mesh vertices')\n"
         ' box=ezdxf.math.BoundingBox(vertices)'),
        ('def extract(d,s):\n',
         "def extract(d,s):\n if handler:=lookup(s['kind']):return handler.extract(d,s)\n"),
        ('def semantic_equal(d,f,actual):\n',
         "def semantic_equal(d,f,actual):\n if handler:=lookup(f['selector']['kind']):return handler.semantic_equal(d,f,actual)\n"),
    ]
    for original, permitted in replacements:
        assert before.count(original) == 1
        before = before.replace(original, permitted, 1)
    assert ast.dump(ast.parse(source), include_attributes=False) == ast.dump(
        ast.parse(before), include_attributes=False)


def test_S3_core_edit_only_adds_import_and_first_guarded_dispatches():
    assert_S3_core_edits((ROOT / 'checker/core.py').read_text())


@pytest.mark.parametrize('original,replacement', [
    ('Missing ACIS mesh vertices', 'Different ACIS mesh message'),
    ("Missing selected object", "Different selected object"),
])
def test_S3_rejects_unrelated_core_edits(original, replacement):
    source = (ROOT / 'checker/core.py').read_text()
    assert original in source
    with pytest.raises(AssertionError):
        assert_S3_core_edits(source.replace(original, replacement, 1))


@pytest.mark.parametrize('error', [KeyError, StopIteration, IndexError, DXFError, RuntimeError])
@pytest.mark.parametrize('stage', ['extraction', 'comparison'])
def test_S4_unexpected_errors_are_reader_error_with_original_detail(monkeypatch, error, stage):
    # Header access is a reader boundary, not a replacement for core.compare.
    doc = ezdxf.new('R2018')
    selector = dict(kind='header_value', name='$DIMFXL')
    doc.header['$DIMFXL'] = 2.75
    if stage == 'extraction':
        original = type(doc.header).__getitem__
        def broken(self, key):
            if self is doc.header and key == '$DIMFXL':
                raise error('synthetic reader fault')
            return original(self, key)
        monkeypatch.setattr(type(doc.header), '__getitem__', broken)
        value = 2.75
    if stage == 'comparison':
        # Use a selected value whose equality raises without patching the classifier.
        class BrokenString(str):
            def __eq__(self, other):
                raise error('synthetic reader fault')
        selector = dict(kind='header_value', name='$STYLESHEET')
        doc.header['$STYLESHEET'] = 'ZEV_STYLE.ctb'
        value = BrokenString('ZEV_STYLE.ctb')
    rows = score(doc, selector, value, relative=1e-9)
    assert len(rows) == 1, 'S4/section 6: a reader fault cannot remove an applicable row'
    row = rows[0]
    assert row['status'] == 'reader_error', row
    assert error.__name__ in row['detail'] and 'synthetic reader fault' in row['detail']


@pytest.mark.parametrize('kind', ['container_entity','mtext_content','header_value'])
def test_S4_unsupported_attribute_is_not_scored(kind):
    doc=ezdxf.new('R2018')
    doc.layouts.new('ZEV_SHEET').add_line((0,0),(12,5),dxfattribs={'layer':'F202_paper_line'})
    doc.modelspace().add_mtext('plain',dxfattribs={'layer':'F220'})
    doc.header['$DIMFXL']=2.75
    selector,value = {
        'container_entity': (placement(),[['paper','ZEV_SHEET']]),
        'mtext_content': (dict(kind='mtext_content',name='F220',attr='commands'),[]),
        'header_value': (dict(kind='header_value',name='$DIMFXL'),2.75),
    }[kind]
    assert score(doc,selector,value,relative=1e-9)[0]['status']=='same'
    selector['attr']='unsupported'
    assert score(doc,selector,value,relative=1e-9)[0]['status']=='not_scored'


@pytest.mark.parametrize('where,expected,status', [
    ('block', [['block', 'ZEV_CONTAINER']], 'same'),
    ('model', [['model', 'Model']], 'differs'),
    ('duplicate', [['block', 'ZEV_CONTAINER'], ['block', 'ZEV_CONTAINER']], 'differs'),
    ('missing', None, 'absent'),
    ('paper', [['paper', 'ZEV_SHEET']], 'differs'),
])
def test_O3_placement_detects_moved_duplicated_and_lost_entity(where, expected, status):
    doc = ezdxf.new('R2018')
    doc.layers.new('F202_paper_line')
    block = doc.blocks.new('ZEV_CONTAINER')
    paper = doc.layouts.new('ZEV_SHEET')
    target = doc.modelspace() if where == 'model' else paper if where == 'paper' else block
    if where != 'missing':
        target.add_line((0, 0), (12, 5), dxfattribs={'layer': 'F202_paper_line'})
    if where == 'duplicate':
        target.add_line((1, 0), (13, 5), dxfattribs={'layer': 'F202_paper_line'})
    selector = placement(container='block', space='ZEV_CONTAINER')
    row = score(doc, selector, [['block', 'ZEV_CONTAINER']])[0]
    assert row['status'] == status, row
    if expected is not None:
        assert row['actual'] == expected


def test_O3_attached_child_uses_parent_layer_and_container():
    doc = ezdxf.new('R2018')
    doc.layers.new('F192_block_attrib')
    doc.blocks.new('ZEV_TAG').add_attdef('ZEV_TAG', (0, 0))
    parent = doc.blocks.new('ZEV_CONTAINER').add_blockref('ZEV_TAG', (0, 0),
        dxfattribs={'layer': 'F192_block_attrib'})
    parent.add_attrib('ZEV_TAG', 'ZEV block value', (0, 0), dxfattribs={'layer': '0'})
    row = score(doc, placement('ATTRIB', 'F192_block_attrib', 'block', 'ZEV_CONTAINER', parent='INSERT'),
                [['block', 'ZEV_CONTAINER']])[0]
    assert row['status'] == 'same', row


def test_O3_layout_name_is_layout_object_name_and_matches_without_case():
    doc = ezdxf.new('R2018')
    doc.layers.new('F202_paper_line')
    paper = doc.layouts.new('zev_sheet')
    paper.add_line((0, 0), (12, 5), dxfattribs={'layer': 'f202_paper_line'})
    row = score(doc, placement(), [['paper', 'ZEV_SHEET']])[0]
    assert row['status'] == 'same', row
    assert row['actual'] == [['paper', 'zev_sheet']]


def test_O3_does_not_expand_inserts_and_sorts_container_pairs():
    doc = ezdxf.new('R2018')
    doc.layers.new('F202_paper_line')
    block = doc.blocks.new('ZEV_CONTAINER')
    block.add_line((0, 0), (12, 5), dxfattribs={'layer': 'F202_paper_line'})
    for position in [(0, 0), (20, 0)]:
        doc.modelspace().add_blockref('ZEV_CONTAINER', position)
    row = score(doc, placement(container='block', space='ZEV_CONTAINER'), [['block', 'ZEV_CONTAINER']])[0]
    assert row['status'] == 'same' and row['actual'] == [['block', 'ZEV_CONTAINER']]
    doc.modelspace().add_line((0, 0), (12, 5), dxfattribs={'layer': 'F202_paper_line'})
    doc.layouts.new('ZEV_SHEET').add_line((0, 0), (12, 5), dxfattribs={'layer': 'F202_paper_line'})
    assert core.extract(doc, placement()) == [
        ['block', 'ZEV_CONTAINER'], ['model', 'Model'], ['paper', 'ZEV_SHEET']]


@pytest.mark.parametrize('mutation,status', [('move', 'differs'), ('add', 'differs'),
    ('duplicate', 'not_scored'), ('missing', 'absent'), ('unchanged', 'same')])
def test_O3a_leader_vertices_are_ordered_absolute_coordinates(mutation, status):
    doc = ezdxf.new('R2018')
    doc.layers.new('F196_block_leader')
    block = doc.blocks.new('ZEV_CONTAINER')
    points = [[0, 0, 0], [5, 5, 0], [9, 5, 0]]
    actual = [p[:] for p in points]
    if mutation == 'move':
        actual[1][0] += 1e-6
    if mutation == 'add':
        actual.append([10, 5, 0])
    if mutation != 'missing':
        block.add_leader(actual, dxfattribs={'layer': 'F196_block_leader'})
    selector = placement('LEADER', 'F196_block_leader', 'block', 'ZEV_CONTAINER')
    selector['attr'] = 'vertices'
    if mutation=='duplicate':
        assert score(doc,selector,points,tolerance=1e-8)[0]['status']=='same'
        block.add_leader(points,dxfattribs={'layer':'F196_block_leader'})
    assert score(doc, selector, points, tolerance=1e-8)[0]['status'] == status


@pytest.mark.parametrize('stored,commands', [
    ('ZEV\\\\note', ['\\']), ('\\LZEV\\l', ['L', 'l']), ('plain', []), ('', []),
    ('ZEV \\M+18140 note', ['M']), ('\\l\\L\\L\\1\\~\\}', ['L', 'l', '}', '~'])])
def test_M2_commands_follow_literal_census_grammar(stored, commands):
    doc = ezdxf.new('R2018')
    doc.layers.new('F220')
    doc.modelspace().add_mtext(stored, dxfattribs={'layer': 'f220'})
    row = score(doc, dict(kind='mtext_content', name='F220', attr='commands'), commands)[0]
    assert row['status'] == 'same', row
    assert row['actual'] == commands
    assert score(doc, dict(kind='mtext_content', name='F220', attr='text'), stored)[0]['status'] == 'same'


def test_M2_font_rewrite_preserves_commands_but_changes_text():
    doc = ezdxf.new('R2018')
    doc.modelspace().add_mtext('\\fZEV Sans|b1|i0;ZEV note', dxfattribs={'layer': 'F225'})
    for attr, expected, status in [('commands', ['f'], 'same'),
        ('text', '\\fZEV Sans|b1|i0|c0|p34;ZEV note', 'differs')]:
        assert score(doc, dict(kind='mtext_content', name='F225', attr=attr), expected)[0]['status'] == status


@pytest.mark.parametrize('attr', ['commands', 'text'])
def test_M2_duplicate_mtext_is_not_scored(attr):
    doc = ezdxf.new('R2018')
    selector=dict(kind='mtext_content',name='F220',attr=attr)
    expected=[] if attr=='commands' else 'one'
    doc.modelspace().add_mtext('one',dxfattribs={'layer':'F220'})
    assert score(doc,selector,expected)[0]['status']=='same'
    doc.modelspace().add_mtext('two',dxfattribs={'layer':'F220'})
    assert score(doc,selector,expected)[0]['status']=='not_scored'


@pytest.mark.parametrize('attr,expected', [('column_type', 1), ('column_count', 2),
    ('column_width', 20.0), ('column_gutter_width', 2.0)])
def test_M2_column_definition_and_missing_definition(attr, expected):
    from ezdxf.entities.mtext import MTextColumns
    doc = ezdxf.new('R2018')
    mtext = doc.modelspace().add_mtext('ZEV first', dxfattribs={'layer': 'F240'})
    selector = dict(kind='mtext_content', name='F240', attr=attr)
    assert score(doc, selector, expected, tolerance=1e-8)[0]['status'] == 'absent'
    mtext.setup_columns(MTextColumns.new_static_columns(2, 20, 2, 18), linked=False)
    assert score(doc, selector, expected, tolerance=1e-8)[0]['status'] == 'same'
    doc.modelspace().add_mtext('ZEV ordinary', dxfattribs={'layer': 'F240_linked'})
    assert score(doc, selector, expected, tolerance=1e-8)[0]['status'] == 'same'
    # Removing the definition preserves the text and exposes the column loss.
    text = mtext.text
    doc.modelspace().delete_entity(mtext)
    doc.modelspace().add_mtext(text, dxfattribs={'layer': 'F240'})
    stream = io.StringIO()
    doc.write(stream)
    loaded = ezdxf.read(io.StringIO(stream.getvalue()))
    assert len(list(loaded.modelspace().query('MTEXT'))) == 2
    assert score(loaded, selector, expected, tolerance=1e-8)[0]['status'] in {'differs', 'absent'}


@pytest.mark.parametrize('name,actual,expected,status', [
    ('$DIMFXL', 2.75 * (1 + 5e-10), 2.75, 'same'),
    ('$DIMFXL', 2.7500001, 2.75, 'differs'),
    ('$DELOBJ', 0.0, 0, 'differs'),
    ('$DIMTFILLCLR', 3.000000001, 3, 'differs'),
    ('$DIMLTYPE', 'zev_dimline', 'ZEV_DIMLINE', 'same'),
    ('$STYLESHEET', 'zev_style.ctb', 'ZEV_STYLE.ctb', 'differs'),
    ('$DIMFRAC', 0, 1, 'differs'), ('$TIMEZONE', 0, 0, 'same'),
    ('$DIMFXL', '2.75', 2.75, 'differs'),
])
def test_W2_header_comparison_is_typed_and_variable_specific(name, actual, expected, status):
    doc = ezdxf.new('R2018')
    # Unknown raw header values exercise the reader without HEADER_VAR_MAP coercion.
    from ezdxf.sections.header import HeaderVar
    from ezdxf.lldxf.types import DXFTag
    code = 1 if isinstance(actual, str) else 70 if isinstance(actual, int) else 40
    doc.header.hdrvars[name] = HeaderVar(DXFTag(code, actual))
    row = score(doc, dict(kind='header_value', name=name), expected, relative=1e-9)[0]
    assert row['status'] == status, row


def test_W2_missing_serialized_variable_is_absent_and_default_differs():
    doc = ezdxf.new('R2018')
    stream = io.StringIO()
    doc.write(stream)
    loaded = ezdxf.read(io.StringIO(stream.getvalue()))
    selector = dict(kind='header_value', name='$DIMFXL')
    assert score(loaded, selector, 2.75, relative=1e-9)[0]['status'] == 'differs'
    del doc.header['$DIMFXL']
    stream = io.StringIO()
    doc.write(stream)
    loaded = ezdxf.read(io.StringIO(stream.getvalue()))
    assert score(loaded, selector, 2.75, relative=1e-9)[0]['status'] == 'absent'


def test_W2_two_coordinate_header_point_is_normalized_and_zero_is_exact():
    # These are literal DXF group codes specified by W3, with no group 30.
    text = '0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1032\n9\n$VIEWCTR\n10\n2\n20\n3\n0\nENDSEC\n0\nEOF\n'
    doc = ezdxf.read(io.StringIO(text))
    selector = dict(kind='header_value', name='$VIEWCTR')
    row = score(doc, selector, [2.0, 3.0, 0.0], relative=1e-9)[0]
    assert row['status'] == 'same' and row['actual'] == [2.0, 3.0, 0.0]
    # A serialized nonzero z differs from zero even within the relative tolerance.
    doc = ezdxf.read(io.StringIO(text.replace('20\n3\n', '20\n3\n30\n1e-17\n')))
    assert score(doc, selector, [2.0, 3.0, 0.0], relative=1e-9)[0]['status'] == 'differs'


def test_section6_only_applicability_can_omit_a_row():
    doc = ezdxf.new('R2018')
    selector = dict(kind='mtext_content', name='MISSING', attr='commands')
    assert score(doc, selector, [], versions=['AC1015']) == []
    rows = score(doc, selector, [])
    assert len(rows) == 1 and rows[0]['status'] == 'absent'


@pytest.mark.parametrize('table,parent,count', [('VERTEX','POLYLINE',3),('SEQEND','INSERT',1)])
def test_O3_attached_vertices_and_seqend_inherit_parent_placement(table,parent,count):
    doc = ezdxf.new('R2018')
    doc.layers.new('F212_paper_vertex')
    paper = doc.layouts.new('ZEV_SHEET')
    if parent=='POLYLINE':
        owner = paper.add_polyline2d([(0,10),(5,10),(5,14)],dxfattribs={'layer':'F212_paper_vertex'})
        for child in owner.vertices:
            child.dxf.layer='0'
    else:
        doc.blocks.new('ZEV_TAG').add_attdef('ZEV_TAG',(0,0))
        owner = paper.add_blockref('ZEV_TAG',(0,0),dxfattribs={'layer':'F212_paper_vertex'})
        owner.add_attrib('ZEV_TAG','ZEV value',(0,0))
        owner.seqend.dxf.layer='0'
    selector = placement(table,'F212_paper_vertex',parent=parent)
    row = score(doc,selector,[['paper','ZEV_SHEET']]*count)[0]
    assert row['status']=='same',row
    paper.delete_entity(owner)
    assert score(doc,selector,[['paper','ZEV_SHEET']]*count)[0]['status']=='absent'


def test_O3_unresolved_owner_is_reported_as_unowned():
    doc = ezdxf.new('R2018')
    doc.layers.new('F202_paper_line')
    line = doc.modelspace().add_line((0,0),(12,5),dxfattribs={'layer':'F202_paper_line'})
    doc.modelspace().unlink_entity(line)
    line.dxf.owner='FFFF'
    row = score(doc,placement(),[['paper','ZEV_SHEET']])[0]
    assert row['status']=='differs' and row['actual']==[['unowned','']],row


@pytest.mark.parametrize('count', [0,2])
def test_M2_multiple_mtexts_report_lost_or_ambiguous_column_definition(count):
    from ezdxf.entities.mtext import MTextColumns
    doc = ezdxf.new('R2018')
    for index in range(2):
        entity = doc.modelspace().add_mtext('ZEV note',dxfattribs={'layer':'F240'})
        if index<count:
            entity.setup_columns(MTextColumns.new_static_columns(2,20,2,18),linked=False)
        if index==0:
            control=score(doc,dict(kind='mtext_content',name='F240',attr='column_count'),2)[0]
            assert control['status']==('same' if count else 'absent'),control
    row = score(doc,dict(kind='mtext_content',name='F240',attr='column_count'),2)[0]
    if count == 0:
        assert row['status'] in {'differs', 'absent'}, row
    else:
        assert row['status'] == 'not_scored', row


def test_M2_command_order_case_and_long_continuation_text_are_literal():
    doc = ezdxf.new('R2018')
    text = 'ZEV '*100+'\\LZEV\\l'
    doc.modelspace().add_mtext(text,dxfattribs={'layer':'F220'})
    stream=io.StringIO()
    doc.write(stream)
    doc=ezdxf.read(io.StringIO(stream.getvalue()))
    selector=dict(kind='mtext_content',name='F220',attr='commands')
    assert score(doc,selector,['L','l'])[0]['status']=='same'
    assert score(doc,selector,['l','L'])[0]['status']=='differs'
    assert score(doc,selector,['L'])[0]['status']=='differs'
    assert score(doc,dict(selector,attr='text'),text)[0]['status']=='same'


def test_S3_every_existing_ezdxf_native_keeps_rows_with_broken_extension_handlers(tmp_path,monkeypatch):
    handlers=registry()
    # Break handler code itself so registry-held function references also see the fault.
    functions=set()
    import inspect
    for handler in handlers.values():
        values = list(handler.values()) if isinstance(handler,Mapping) else list(handler) if isinstance(handler,(tuple,list)) else [value for _,value in inspect.getmembers(handler)]
        for value in values:
            value = value.__func__ if inspect.ismethod(value) else value
            if isinstance(value,types.FunctionType) and value.__module__.startswith('checker.selector_kinds'):
                functions.add(value)
    assert functions, 'S3: handlers must provide extraction and comparison functions'
    for function in functions:
        count=len(function.__code__.co_freevars)
        lines=['def make():']
        lines += [f'    value{index}=None' for index in range(count)]
        lines += ['    def fail(*args,**kwargs):']
        if count:
            lines += ['        captured=('+','.join('value'+str(index) for index in range(count))+',)']
        lines += ["        raise AssertionError('S3: an existing selector enters an extension handler')",'    return fail']
        namespace={}
        exec('\n'.join(lines),namespace)
        monkeypatch.setattr(function,'__code__',namespace['make']().__code__)
    before=subprocess.run(['git','show','1fd0cfe5:checker/core.py'],cwd=ROOT,
                          check=True,capture_output=True,text=True).stdout
    frozen=types.ModuleType('v06_frozen_core')
    frozen.__file__=str(ROOT/'checker/core.py')
    exec(compile(before,frozen.__file__,'exec'),frozen.__dict__)
    paths=subprocess.run(['git','ls-tree','-r','--name-only','1fd0cfe5','native/ezdxf'],
                         cwd=ROOT,check=True,capture_output=True,text=True).stdout.splitlines()
    count=0
    for name in paths:
        if not name.endswith('.dxf'):
            continue
        meta=json.loads((ROOT/(name+'.provenance.json')).read_text())
        if meta['intent_id'].startswith('feature_') or meta['intent_id'].startswith('background_'):
            intent=json.loads((ROOT/'intent'/(meta['intent_id']+'.json')).read_text())
            path=tmp_path/Path(name).name
            path.write_bytes((ROOT/name).read_bytes())
            loaded=ezdxf.readfile(path)
            expected=frozen.compare(loaded,intent,'synthetic reader')
            actual=core.compare(loaded,intent,'synthetic reader')
            assert actual==expected,name
            count+=1
    assert count>0


def test_W2_integers_remain_exact_even_with_permissive_relative_tolerance():
    doc=ezdxf.new('R2018')
    doc.header['$DIMFRAC']=0
    row=score(doc,dict(kind='header_value',name='$DIMFRAC'),1,relative=1)[0]
    assert row['status']=='differs',row


@pytest.mark.parametrize('delta,status', [(5e-9,'same'),(1e-6,'differs')])
def test_M2_column_width_uses_absolute_tolerance(delta,status):
    from ezdxf.entities.mtext import MTextColumns
    doc=ezdxf.new('R2018')
    entity=doc.modelspace().add_mtext('ZEV words',dxfattribs={'layer':'F240'})
    entity.setup_columns(MTextColumns.new_static_columns(2,20+delta,2,18),linked=False)
    row=score(doc,dict(kind='mtext_content',name='F240',attr='column_width'),20.0,tolerance=1e-8)[0]
    assert row['status']==status,row


def test_W2_zero_exactness_guard_rejects_tolerant_comparison(monkeypatch):
    from checker.selector_kinds import header_value
    original = header_value.semantic_equal

    def tolerant(doc, field, actual):
        if field['value'] == [2.0, 3.0, 0.0]:
            import math
            return all(math.isclose(a, b, abs_tol=1e-9) for a, b in zip(actual, field['value']))
        return original(doc, field, actual)

    # The original contract rejects a comparator that treats tiny z values as zero.
    monkeypatch.setattr(header_value, 'semantic_equal', tolerant)
    with pytest.raises(AssertionError):
        test_W2_two_coordinate_header_point_is_normalized_and_zero_is_exact()


def test_S7_checker_modules_do_not_shadow_standard_library():
    # Direct checker scripts resolve local modules first, so names must stay distinct.
    collisions = sorted({path.stem if path.name != '__init__.py' else path.parent.name
                         for path in (ROOT / 'checker').rglob('*.py')}
                        & sys.stdlib_module_names)
    assert not collisions, collisions


def test_B1_seqend_placement_requires_surviving_attrib(tmp_path):
    # A surviving INSERT alone cannot prove that its serialized SEQEND survives.
    doc = ezdxf.new('R2018')
    doc.layers.new('F198_paper_seqend')
    doc.blocks.new('ZEV_TAG').add_attdef('ZEV_TAG', (0, 0))
    paper = doc.layouts.new('ZEV_SHEET')
    owner = paper.add_blockref('ZEV_TAG', (0, 0),
                              dxfattribs={'layer': 'F198_paper_seqend'})
    owner.add_attrib('ZEV_TAG', 'ZEV sequence', (0, 0))
    kept = tmp_path / 'kept.dxf'
    doc.saveas(kept)
    loaded = ezdxf.readfile(kept)
    selector = placement('SEQEND', 'F198_paper_seqend', parent='INSERT')
    assert score(loaded, selector, [['paper', 'ZEV_SHEET']])[0]['status'] == 'same'
    owner = next(iter(loaded.layouts.get('ZEV_SHEET').query('INSERT')))
    owner.delete_all_attribs()
    lost = tmp_path / 'lost.dxf'
    loaded.saveas(lost)
    second = ezdxf.readfile(lost)
    remaining = list(second.layouts.get('ZEV_SHEET').query('INSERT'))
    assert len(remaining) == 1 and not remaining[0].attribs
    row = score(second, selector, [['paper', 'ZEV_SHEET']])[0]
    assert row['status'] != 'same', row
    assert row['status'] in {'absent', 'differs'}, row
