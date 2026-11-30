"""Synthetic g_blocks recipe."""
import math
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    D = {intent['intent_id']: intent}
    base = b.block('G_BASEOFF', base_pt=[5.0, 5.0, 0.0])
    entity(b, 'CIRCLE', 'F100_block_basepoint', owner=base, radius=3.0)
    entity(b, 'LINE', 'F100_block_basepoint', owner=base)
    inner = b.block('G_INNER')
    entity(b, 'LINE', 'F101_nested_inner', owner=inner)
    entity(b, 'CIRCLE', 'F101_nested_inner', owner=inner, radius=1.0)
    outer = b.block('G_OUTER')
    entity(b, 'LINE', 'F101_nested_outer', owner=outer)
    entity(b, 'INSERT', 'F101_nested_outer', owner=outer, block_header=ref(inner, 5), ins_pt=[3.0, 1.0, 0.0], scale=[1.5] * 3, rotation=math.radians(45))
    asym = b.block('G_ASYM')
    entity(b, 'LWPOLYLINE', 'F102_insert_rotated', owner=asym, points=[[0.0, 0.0], [6.0, 0.0], [6.0, 2.0], [2.0, 2.0], [2.0, 8.0], [0.0, 8.0]], num_points=6, flag=512)
    for f, blk, pos, sc, rot in [('F100_block_basepoint', base, [0.0, 0.0, 0.0], [1.0] * 3, 0), ('F101_nested_outer', outer, [30.0, 0.0, 0.0], [1.0] * 3, 0), ('F102_insert_rotated', asym, [60.0, 0.0, 0.0], [1.0] * 3, 30), ('F103_insert_mirrored', asym, [80.0, 0.0, 0.0], [-1.0, 1.0, 1.0], 0), ('F104_insert_nonuniform', asym, [100.0, 0.0, 0.0], [2.0, 0.5, 1.5], 10)]:
        entity(b, 'INSERT', f, block_header=ref(blk, 5), ins_pt=pos, scale=sc, scale_flag=0, rotation=math.radians(rot))
    entity(b, 'MINSERT', 'F105_insert_minsert', block_header=ref(asym, 5), num_rows=2, num_cols=3)
    unused = b.block('G_UNUSED')
    entity(b, 'CIRCLE', 'F106_unused_block', owner=unused, radius=2.0)
    wipe = b.block('G_WIPE')
    entity(b, 'TEXT', 'F108_wipeout_block_text', owner=wipe, text_value='OVER WIPE')
    entity(b, 'LINE', 'F108_wipeout_block_text', owner=wipe)
    for f, own, pts in [('F107_wipeout_in_block', wipe, [[-0.5, 0.5], [0.5, 0.5], [0.5, -0.5], [-0.5, -0.5], [-0.5, 0.5]]), ('F109_wipeout_model', b.ms, [[30.0, 70.0], [40.0, 70.0], [42.0, 76.0], [30.0, 76.0], [30.0, 70.0]])]:
        entity(b, 'WIPEOUT', f, owner=own, pt0=[0.0, 0.0, 0.0], uvec=[1.0, 0.0, 0.0], vvec=[0.0, 1.0, 0.0], image_size=[1.0, 1.0], display_props=7, clipping=1, brightness=50, contrast=50, fade=0, clip_boundary_type=2, clip_verts=pts, num_clip_verts=len(pts))
    entity(b, 'INSERT', 'F107_wipeout_in_block', block_header=ref(wipe, 5), ins_pt=[0.0, 70.0, 0.0])
    entity(b, 'LINE', 'F112_blockdefs_marker')
    anon = b.block('*U77', anonymous=1)
    entity(b, 'CIRCLE', 'F111_anonymous_block', owner=anon, radius=3.0)
    entity(b, 'INSERT', 'F111_anonymous_block', block_header=ref(anon, 5), ins_pt=[110.0, 70.0, 0.0])
    none = b.block('_NONE')
    sty = b.table('DIMSTYLE', 'G_NONE', DIMSAH=1, DIMBLK1=ref(none, 5), DIMBLK2=ref(none, 5))
    entity(b, 'DIMENSION_LINEAR', 'F110_none_arrowhead', dimstyle=ref(sty, 5))
