"""Synthetic h_attributes recipe."""
import math
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    iid = intent['intent_id']
    D = {iid: intent}
    intent = D[iid]
    prepare(b)
    blk = b.block('F02_ATTBLK' if iid == 'feature_a_text' else 'H_ATTRS')
    ins = entity(b, 'INSERT', 'F02_insert' if iid == 'feature_a_text' else 'F123_insert_styles', block_header=ref(blk, 5), has_attribs=1)
    atts = []
    for idx, f in enumerate(intent['features']):
        if 'attdef' in f:
            t = 'ATTDEF'
            own = blk
        elif 'attrib' in f:
            t = 'ATTRIB'
            own = ins
        elif 'insert' in f:
            if f in ['F02_insert', 'F123_insert_styles']:
                continue
            entity(b, 'INSERT', f, block_header=ref(blk, 5), rotation=math.radians(40) if 'rotinsert' in f else 0.0, scale=[-1.0, 1.0, 1.0] if 'mirinsert' in f else [1.0, 1.0, 1.0])
            continue
        elif 'mtext' in f:
            t = 'MTEXT'
            own = b.ms
        else:
            t = 'TEXT'
            own = b.ms
        e = entity(b, t, f, owner=own)
        if t == 'ATTRIB':
            atts.append(e)
        if t in ['TEXT', 'ATTRIB', 'ATTDEF']:
            e.update(ins_pt=[10.0, -12.0 * idx], alignment_pt=[40.0, -12.0 * idx], rotation=0.0, height=2.5, width_factor=1.0, tag=f.upper(), dataflags=0)
        for field in intent['expected']:
            s = field['selector']
            v = field['value']
            a = s.get('attr')
            if s.get('kind') != 'feature_attr' or s.get('name') != f:
                continue
            mp = {'halign': 'horiz_alignment', 'valign': 'vert_alignment', 'text': 'default_value' if t == 'ATTDEF' else 'text_value', 'char_height': 'text_height', 'attachment_point': 'attachment', 'width': 'rect_width' if t == 'MTEXT' else 'width_factor', 'lock_position': 'is_locked_in_block', 'text_generation_flag': 'generation'}
            if a == 'rotation':
                e['rotation'] = math.radians(v)
            elif a == 'style':
                e['style'] = ref(b.table('STYLE', v), 5)
            elif a == 'has_embedded_mtext':
                e.update(mtext_type=2 if t == 'ATTDEF' else 4, mtext={'ins_pt': [0.0, 0.0, 0.0], 'extrusion': [0.0, 0.0, 1.0], 'x_axis_dir': [1.0, 0.0, 0.0], 'text_height': 2.5, 'rect_width': 20.0, 'attachment': 1, 'flow_dir': 1, 'text': 'alpha\\Pbeta', 'style': ref(17, 5), 'layer': ref(b.layer(f), 5), 'is_xdic_missing': 1, 'color': 256, 'ltype_scale': 1.0, 'linewt': 29, 'linespace_factor': 1.0})
            elif a not in ['alignment_rotation_error']:
                e[mp.get(a, a)] = v
            if a == 'lock_position':
                e['lock_position_flag'] = v
                e['is_locked_in_block'] = v
        if f == 'F07_style_widthobl':
            e['style'] = ref(b.table('STYLE', 'F07STYLE', width_factor=0.8, oblique_angle=math.radians(15)), 5)
    for j, a in enumerate(atts):
        a.update(prev_entity=ref(atts[j - 1]) if j else ref(0), next_entity=ref(atts[j + 1]) if j + 1 < len(atts) else ref(0), nolinks=0)
    s = entity(b, 'SEQEND', '0', owner=ins)
    ins.update(attribs=[ref(a) for a in atts], num_owned=len(atts), first_attrib=ref(atts[0]), last_attrib=ref(atts[-1]), seqend=ref(s, 3))
    blk['hasattrs'] = 1
