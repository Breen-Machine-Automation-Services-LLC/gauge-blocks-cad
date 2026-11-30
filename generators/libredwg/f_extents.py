"""Synthetic f_extents recipe."""
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    b.add('LINE', 'line (0 0 0) (17 11 0)', layer='F80_extents_line', start=[0.0, 0.0, 0.0], end=[17.0, 11.0, 0.0])
    blk = b.block('F81_MTBLK')
    b.add('MTEXT', 'mtext (0 0 0) 0.2186 "ZEV text"', owner=blk, layer='F81_extents_mtext_block', text='{\\pxqc;\\H0.36588x;ZEV text\\H1.2147x;\\P\\H0.68751x;ZEV label}', text_height=0.2186, rect_width=0, attachment=1)
    b.add('INSERT', 'block "TEMP"\nendblk\ninsert (10 2 0) "TEMP" 1 1 1 0', layer='F81_extents_mtext_block', block_header=ref(blk, 5), ins_pt=[10.0, 2.0, 0.0])
