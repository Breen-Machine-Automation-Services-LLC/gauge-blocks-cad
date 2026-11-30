"""Shared synthetic entities and dictionary wiring."""
from .graph import *
COMMANDS = {'LINE': 'line (0 0 0) (10 5 0)', 'POINT': 'point (1 2 0)', 'CIRCLE': 'circle (0 0 0) 7', 'ARC': 'arc (80 45 0) 8 20 250', 'ELLIPSE': 'ellipse (135 45 0) 12 0.5', 'LWPOLYLINE': 'lwpolyline 4 ((0 40) (20 40) (40 55) (60 40))', 'TEXT': 'text "ZEV text" (0 0 0) 2.5', 'MTEXT': 'mtext (0 0 0) 2.5 "ZEV text"', 'ATTDEF': 'attdef 2.5 0 "PROMPT" (0 0 0) "TAG" "DEFAULT"', 'INSERT': 'block "TEMP"\nendblk\ninsert (0 0 0) "TEMP" 1 1 1 0', 'MINSERT': 'block "TEMP"\nendblk\nminsert (0 40 0) "TEMP" 1 1 1 0 2 3 12 10', 'SOLID': 'solid (0 70 0) (10 70) (0 80) (10 82)', 'VIEWPORT': 'pspace\nviewport "VP"', 'DIMENSION_LINEAR': 'dimension_linear (0 0 0) (40 0 0) (0 10 0) 0', 'DIMENSION_ANG2LN': 'dimension_ang2ln (60 0 0) (100 0 0) (90 30 0) (110 20 0)', 'DIMENSION_RADIUS': 'dimension_radius (140 20 0) (150 20 0) 0', 'POLYLINE_2D': 'polyline_2d 4 ((0 0) (10 0) (20 5) (30 0))', 'POLYLINE_3D': 'polyline_3d 4 ((0 40 0) (10 42 3) (20 40 6) (30 44 2))', 'BLOCK': 'block "TEMP"', 'ENDBLK': 'block "TEMP"\nendblk', 'solid_seed': 'box (86 4 3) (0 0 1) 12 8 6', 'skeleton': 'line (0 0 0) (17 11 0)'}

def prepare(b):
    t = b.template('ATTDEF', COMMANDS['ATTDEF'])
    t.update(entity='ATTRIB', type=2, text_value='VALUE')
    t.pop('default_value', None)
    t.pop('prompt', None)
    b.templates['ATTRIB'] = t
    b.templates['SEQEND'] = {'entity': 'SEQEND', 'type': 6, 'layer': ref(16, 5), 'color': 256, 'ltype_scale': 1.0, 'linewt': 29}

def entity(b, t, layer, owner=None, **kw):
    if t in b.templates or t in COMMANDS or t in ['ATTRIB', 'SEQEND']:
        return b.add(t, COMMANDS.get(t, ''), owner=owner, layer=layer, **kw)
    o = b.new(t, True, ownerhandle=ref(owner or b.ms), layer=ref(b.layer(layer), 5), **kw)
    b.spaces.setdefault(h(owner or b.ms), []).append(o)
    return o

def eed(b, o, app, tags):
    a = b.table('APPID', app)
    o['eed'] = []
    for i, (code, val) in enumerate(tags):
        o['eed'].append({'size': sum((len(str(v)) + 4 if c in (1000, 1002) else 9 for c, v in tags)) if i == 0 else 0, **({'handle': ref(a, 5)} if i == 0 else {}), 'code': code - 1000, 'value': val})

def identity(b, iid):
    eed(b, next((o for o in b.objects if o.get('entity') == 'BLOCK' and o.get('name') == '*MODEL_SPACE')), 'ZEV_IDENTITY', [(1000, iid), (1000, 'reference_1')])

def xdict(b, o):
    d = b.new('DICTIONARY', ownerhandle=ref(o), cloning=1, is_hardowner=1, items={})
    o['xdicobjhandle'] = ref(d, 3)
    o['is_xdic_missing'] = 0
    return d

def xr(b, d, key, tags):
    x = b.new('XRECORD', cloning=1, xdata=tags, num_xdata=len(tags))
    b.file(d, key, x)
    return x

def scale(b, d, key, p, u):
    s = b.new('SCALE', name=key, paper_units=p, drawing_units=u, is_unit_scale=0)
    b.file(d, key, s)

def layout(b, name):
    blk = b.block('*PAPER_SPACE' + str(b.n))
    b.spaces[h(blk)] = []
    o = copy.deepcopy(b.find('LAYOUT'))
    o['handle'] = [0, 2, b.n, b.n]
    b.n += 1
    o.update(layout_name=name, tab_order=2, block_header=ref(blk), viewports=[], num_viewports=0)
    b.objects.append(o)
    blk['layout'] = ref(o, 5)
    d = next((o for o in b.objects if o.get('object') == 'DICTIONARY' and 'Model' in o.get('items', {})))
    b.file(d, name, o)
    entity(b, 'VIEWPORT', '0', owner=blk, id=1)
    return blk
