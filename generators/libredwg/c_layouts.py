"""Synthetic model and paper layouts."""
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    entity(b, 'CIRCLE', 'F40_model_marker', radius=20.0)
    for feature, name in [('F41_LayoutA', 'Layout A'), ('F42_LayoutB', 'Layout B')]:
        owner = layout(b, name)
        entity(b, 'VIEWPORT', feature, owner=owner, id=2, VIEWSIZE=60.0, VIEWCTR=[50.0, 50.0], center=[100.0, 100.0, 0.0], width=150.0, height=100.0)
        entity(b, 'TEXT', feature, owner=owner, text_value='label ' + name, height=5.0)
