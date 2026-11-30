"""Synthetic j_raster recipe."""
import math
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    D = {intent['intent_id']: intent}
    d = b.dictionary('ACAD_IMAGE_DICT')
    im = b.new('IMAGEDEF', class_version=0, image_size=[64.0, 48.0], file_path='J_img.png', is_loaded=1, resunits=0, pixel_size=[1.0, 1.0])
    b.file(d, 'J_img', im)
    for f in D['feature_j_raster']['features']:
        pts = [[10.0, 10.0], [50.0, 40.0]] if 'rect' in f else [[10.0, 5.0], [54.0, 12.0], [60.0, 40.0], [30.0, 46.0], [4.0, 30.0], [10.0, 5.0]] if 'poly' in f else [[-0.5, -0.5], [63.5, 47.5]]
        e = entity(b, 'IMAGE', f, class_version=0, pt0=[0.0, 0.0, 0.0], uvec=[0.625, 0.0, 0.0], vvec=[0.0, 0.625, 0.0], image_size=[64.0, 48.0], display_props=3, clipping=int('clip' in f), brightness=70 if 'adjust' in f else 50, contrast=30 if 'adjust' in f else 50, fade=20 if 'adjust' in f else 0, clip_boundary_type=2 if 'poly' in f else 1, clip_verts=pts, num_clip_verts=len(pts), imagedef=ref(im, 5))
        r = b.new('IMAGEDEF_REACTOR', class_version=2, imagedef=ref(e, 5))
        e['imagedefreactor'] = ref(r, 3)
