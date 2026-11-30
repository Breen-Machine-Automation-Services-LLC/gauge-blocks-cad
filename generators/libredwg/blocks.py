"""Synthetic blocks recipe."""
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    for name in ['ZEV_UNUSED', 'ZEV_USED']:
        blk = b.block(name)
        b.add('ATTDEF', 'attdef 2 0 "ZEV_TAG" (0 0 0) "ZEV_TAG" "ZEV_VALUE"', owner=blk, layer=name + '_LAYER', tag='ZEV_TAG', default_value='ZEV_VALUE', height=2.0)
        blk['hasattrs'] = 1
        if name == 'ZEV_USED':
            ins = b.add('INSERT', 'block "TEMP"\nendblk\ninsert (0 0 0) "TEMP" 1 1 1 0', layer=name + '_LAYER', block_header=ref(blk, 5), has_attribs=1)
            b.templates['ATTRIB'] = copy.deepcopy(b.templates['ATTDEF'])
            b.templates['ATTRIB'].update(entity='ATTRIB', type=2, tag='ZEV_TAG', text_value='ZEV_VALUE')
            b.templates['ATTRIB'].pop('default_value', None)
            b.templates['SEQEND'] = {'entity': 'SEQEND', 'type': 6, 'layer': ref(16, 5), 'color': 256, 'ltype_scale': 1.0, 'linewt': 29}
            a = b.add('ATTRIB', 'block "TEMP"\nendblk\ninsert (0 0 0) "TEMP" 1 1 1 0\nattrib 2 0 "ZEV_TAG" (0 0 0) "ZEV_TAG" "ZEV_VALUE"', owner=ins, layer=name + '_LAYER')
            s = b.add('SEQEND', 'block "TEMP"\nendblk\ninsert (0 0 0) "TEMP" 1 1 1 0\nattrib 2 0 "ZEV_TAG" (0 0 0) "ZEV_TAG" "ZEV_VALUE"', owner=ins)
            ins.update(attribs=[ref(a)], num_owned=1, first_attrib=ref(a), last_attrib=ref(a), seqend=ref(s, 3))
            blk['inserts'] = [ref(ins)]
            blk['num_inserts'] = 1
