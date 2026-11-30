"""Synthetic layers recipe."""
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    lt = b.table('LTYPE', 'ZEV_DASH', pattern_len=1.0, alignment=65, numdashes=2, dashes=[dict(length=l, shape_flag=0) for l in [0.5, -0.5]])
    for i in range(100):
        name = f'ZEV_{i:03d}'
        b.layer(name, color={'index': i % 7 + 1, 'rgb': format(3271557120 | i % 7 + 1, '08x')}, off=int(i % 4 == 0), frozen=int(i % 5 == 0), locked=int(i % 7 == 0), flag=(1 if i % 5 == 0 else 0) + (4 if i % 7 == 0 else 0), plotflag=int(i % 3 != 0), linewt=10 if i % 2 == 0 else 7, flag0=int(i % 5 == 0) + 2 * int(i % 4 == 0) + 8 * int(i % 7 == 0) + 16 * int(i % 3 != 0) + 32 * (11 if i % 2 == 0 else 7), ltype=ref(lt if i % 2 else 22, 5))
        if i < 3:
            entity(b, 'POINT', name, x=float(i), y=0.0, z=0.0)
    ps = layout(b, 'ZEV_PAPER')
    entity(b, 'VIEWPORT', '0', owner=ps, id=2, VIEWSIZE=10.0, width=10.0, height=10.0, num_frozen_layers=1, frozen_layers=[ref(b.layer('ZEV_001'), 5)])
