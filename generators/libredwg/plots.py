"""Synthetic plots recipe."""
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    layout(b, 'ZEV_EMPTY')
    o = b.new('PLOTSETTINGS', printer_cfg_file='ZEV_SETUP', paper_size='', canonical_media_name='ISO_A4_(210.00_x_297.00_MM)', paper_width=210.0, paper_height=297.0, stylesheet='ZEV_STYLE.ctb', plot_flags=0, paper_units=1.0, drawing_units=1.0)
    o['type'] = 514
    b.classes['PLOTSETTINGS'] = dict(number=514, dxfname='PLOTSETTINGS', cppname='AcDbPlotSettings', appname='ObjectDBX Classes', proxyflag=0, num_instances=1, is_zombie=0, item_class_id=499)
    b.file(next((o for o in b.objects if h(o) == 25)), 'ZEV_SETUP', o)
