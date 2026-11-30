"""Synthetic d_dimensions recipe."""
import math
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    D = {intent['intent_id']: intent}
    for f in D['feature_d_dimensions']['features']:
        t = 'DIMENSION_ANG2LN' if 'angular' in f else 'DIMENSION_RADIUS' if 'radial' in f else 'DIMENSION_LINEAR'
        e = entity(b, t, f)
        e['flag1'] = 3
        e['flag'] = {'DIMENSION_LINEAR': 32, 'DIMENSION_ANG2LN': 34, 'DIMENSION_RADIUS': 36}[t]
        if 'override' in f:
            e['user_text'] = 'OVR <> mm'
        if 'xdata' in f:
            eed(b, e, 'ACAD', [(1000, 'DSTYLE'), (1002, '{'), (1070, 140), (1040, 1.5), (1070, 178), (1070, 1), (1070, 271), (1070, 3), (1002, '}')])
