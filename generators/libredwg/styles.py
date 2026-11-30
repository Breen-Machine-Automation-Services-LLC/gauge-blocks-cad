"""Synthetic styles recipe."""
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    sty = b.table('STYLE', 'ZEV_TEXT', font_file='txt', text_size=2.5, width_factor=0.8)
    b.table('LTYPE', 'ZEV_DASH', description='ZEV pattern', pattern_len=1.0, alignment=65, numdashes=2, dashes=[dict(length=l, shape_flag=0, style=ref(0), scale=1.0) for l in [0.5, -0.5]])
    b.table('DIMSTYLE', 'ZEV_DIM', DIMSCALE=2.0, DIMASZ=3.0)
    b.table('LTYPE', 'ZEV_TEXT_PATTERN', description='', pattern_len=0.9, alignment=65, numdashes=3, has_strings_area=1, strings_area='Z\x00E\x00V\x00\x00\x00', dashes=[dict(length=0.5, shape_flag=0), dict(length=-0.2, shape_flag=2, style=ref(sty, 5), text='ZEV', complex_shapecode=0, scale=0.1, rotation=0.0, x_offset=0.0, y_offset=0.0), dict(length=-0.2, shape_flag=0)])
