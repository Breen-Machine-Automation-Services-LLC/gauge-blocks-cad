"""Synthetic n_misc recipe."""
import math
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    D = {intent['intent_id']: intent}
    for f, t in [('F160_polyline2d_width_bulge', 'POLYLINE_2D'), ('F161_polyline2d_closed', 'POLYLINE_2D'), ('F162_polyline3d', 'POLYLINE_3D')]:
        o = entity(b, t, f)
        own = []
        vt = 'VERTEX_3D' if t == 'POLYLINE_3D' else 'VERTEX_2D'
        template = b.template(t, COMMANDS[t])
        seed = json.loads((b.root / 'generators/libredwg/templates' / (t.lower() + '.json')).read_text())
        vs = [e for e in seed['OBJECTS'] if e.get('entity') == vt]
        values = [[0, 0, 0.5, 1.5, 0], [10, 0, 1, 0.2, 0.5], [20, 5, 0, 0, -0.4], [30, 0, 0.8, 0.8, 0]] if f.startswith('F160') else [[0, 20, 0.3, 0.3, 0.2], [10, 20, 0.3, 0.3, 0], [10, 30, 0.3, 0.3, 0], [0, 30, 0.3, 0.3, 0]]
        for i, v in enumerate(vs):
            b.templates[vt] = v
            v = b.add(vt, '', owner=o, layer=f)
            if t == 'POLYLINE_2D':
                v.update(point=[float(values[i][0]), float(values[i][1]), 0.0], start_width=values[i][2], end_width=values[i][3], bulge=values[i][4])
            own.append(v)
        b.templates['SEQEND'] = {'entity': 'SEQEND', 'type': 6}
        s = b.add('SEQEND', '', owner=o, layer=f)
        o.update(vertex=[ref(v) for v in own], num_owned=len(own), first_vertex=ref(own[0]), last_vertex=ref(own[-1]), seqend=ref(s, 3), flag=8 if t == 'POLYLINE_3D' else int(f.startswith('F161')))
    for x in [0.0, 5.0, 10.0]:
        entity(b, 'POINT', 'F163_point', x=x, y=60.0, z=0.0)
    b.d['HEADER'].update(PDMODE=35, PDSIZE=2.5)
    entity(b, 'SOLID', 'F164_solid', thickness=2.0)
    for f in ['F165_scale_marker', 'F169_scale_list_marker']:
        entity(b, 'LINE', f)
    d = b.dictionary('ACAD_SCALELIST')
    scale(b, d, 'N_1_TO_37', 1.0, 37.0)
    scale(b, d, 'N_5_TO_2', 5.0, 2.0)
    ps = layout(b, 'N Layout')
    for f, vh, tw in [('F166_viewport_scaled', 40.0, 0.0), ('F167_viewport_twisted', 100.0, 30.0), ('F168_viewport_frozen', 30.0, 0.0)]:
        e = entity(b, 'VIEWPORT', f, owner=ps, id=2, VIEWSIZE=vh, VIEWCTR=[15.0, 30.0], VIEWTWIST=math.radians(tw), width=100.0, height=80.0)
        if 'frozen' in f:
            e.update(num_frozen_layers=1, frozen_layers=[ref(b.layer('F163_point'), 5)])
