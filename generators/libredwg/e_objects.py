"""Synthetic e_objects recipe."""
import math
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    D = {intent['intent_id']: intent}
    d = b.dictionary('ACAD_VISUALSTYLE')
    for f in ['F70_plain', 'F71_marker']:
        entity(b, 'LINE', f)
        o = b.new('VISUALSTYLE', description=f, style_type=0)
        b.file(d, f, o)
        if f == 'F71_marker':
            eed(b, o, 'ACAD', [(1000, 'AcRTDxfName'), (1000, 'VISUALSTYLE')])
    xr(b, b.find('DICTIONARY'), 'F72_xrecord', [[1, 'ZEV_RECORD'], [40, 12.5], [70, 42]])
    b.file(b.find('DICTIONARY'), 'F73_dictionaryvar', b.new('DICTIONARYVAR', schema=0, strvalue='ZEV_VAR'))
    for f in ['F72_xrecord', 'F73_dictionaryvar']:
        entity(b, 'POINT', f)
