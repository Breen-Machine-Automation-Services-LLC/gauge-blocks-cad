"""Synthetic named recipe."""
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    b.table('VIEW', 'ZEV_VIEW', VIEWSIZE=20.0, view_width=30.0, aspect_ratio=1.5, VIEWCTR=[1.0, 2.0], VIEWDIR=[0.0, 0.0, 1.0], view_target=[0.0, 0.0, 0.0], LENSLENGTH=50.0)
    b.table('UCS', 'ZEV_UCS', ucsorg=[3.0, 4.0, 0.0], ucsxdir=[1.0, 0.0, 0.0], ucsydir=[0.0, 1.0, 0.0])
    p = entity(b, 'POINT', '0')
    d = b.find('DICTIONARY')
    g = b.new('GROUP', name='ZEV collection', unnamed=0, selectable=1, groups=[ref(p)], num_groups=1)
    b.file(next((o for o in b.objects if h(o) == 13)), 'ZEV_GROUP', g)
    scale(b, b.dictionary('ACAD_SCALELIST'), 'ZEV_SCALE', 1.0, 5.0)
