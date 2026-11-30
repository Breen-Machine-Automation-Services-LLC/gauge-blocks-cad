"""Synthetic i_dictionaries recipe."""
import math
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    D = {intent['intent_id']: intent}
    prepare(b)
    for prefix, letters, own in [('F130_sortents_', 'dcba', b.ms), ('F131_sortents_block_', 'cba', b.block('I_SORTBLK'))]:
        es = [entity(b, 'SOLID', prefix + c, owner=own) for c in letters]
        xd = xdict(b, own)
        o = b.new('SORTENTSTABLE', num_ents=len(es), block_owner=ref(own), ents=[ref(e) for e in es], sort_ents=[ref(e, 0) for e in es])
        b.file(xd, 'ACAD_SORTENTS', o)
        if own is not b.ms:
            entity(b, 'INSERT', 'F131_insert_sorted_block', block_header=ref(own, 5))
    for t, f in [('LINE', 'F132_xdict_line'), ('CIRCLE', 'F132_xdict_circle')]:
        o = entity(b, t, f, **{'radius': 4.0} if t == 'CIRCLE' else {})
        d = xdict(b, o)
        if t == 'LINE':
            xr(b, d, 'G_XR', [[1, 'entity xrecord string'], [40, 3.25], [70, 7]])
            sd = b.dictionary('G_SUB', d)
            xr(b, sd, 'G_XR2', [[1, 'nested xrecord'], [90, 123456]])
        else:
            xr(b, d, 'G_ONLY', [[1, 'circle xrecord'], [10, [1.0, 2.0, 3.0]]])
    for f in ['F133_dictionary_marker', 'F134_xdict_owners']:
        entity(b, 'LINE', f)
    d = b.dictionary('G_NAMED_DICT')
    sd = b.dictionary('G_SUBDICT', d)
    b.file(d, 'G_V1', b.new('DICTIONARYVAR', schema=0, strvalue='dictvar value 77'))
    xr(b, d, 'G_X1', [[1, 'named xrecord'], [40, 9.5], [70, 3]])
    xr(b, sd, 'G_X2', [[1, 'in sub dictionary']])
    xr(b, xdict(b, b.layer('F134_xdict_owners')), 'G_LAYER_XR', [[1, 'layer xrecord'], [70, 5]])
    blk = b.block('I_XDBLK')
    entity(b, 'CIRCLE', 'F134_xdict_owners', owner=blk, radius=1.0)
    xr(b, xdict(b, blk), 'G_BLOCK_XR', [[1, 'block record xrecord'], [40, 1.5]])
