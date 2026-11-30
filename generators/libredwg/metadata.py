"""Synthetic metadata recipe."""
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    p = entity(b, 'POINT', '0')
    eed(b, p, 'ZEV_APP', [(1000, 'ZEV_DATA'), (1040, 12.5)])
    xr(b, xdict(b, p), 'ZEV_RECORD', [[1, 'ZEV_RECORD_VALUE'], [90, 42]])
    d = b.dictionary('ZEV_DICT')
    b.file(d, 'ZEV_VAR', b.new('DICTIONARYVAR', schema=0, strvalue='ZEV_VAR_VALUE'))
