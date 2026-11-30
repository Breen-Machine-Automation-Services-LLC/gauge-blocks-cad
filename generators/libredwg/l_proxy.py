"""Writable markers for independently scored proxy expectations."""
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    for feature in intent['features']:
        b.layer(feature)
    entity(b, 'LINE', 'F182_proxy_object_marker')
