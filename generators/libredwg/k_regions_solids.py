"""Synthetic box with LibreDWG's authored ACIS template."""
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    data = json.loads((b.root / 'generators/libredwg/templates/solid_seed.json').read_text())
    b.templates['3DSOLID'] = next((o for o in data['OBJECTS'] if o.get('entity') == '3DSOLID'))
    entity(b, '3DSOLID', 'F154_solid3d')
    SAT = ['700 0 1 0', '8 LibreDWG 19 ASM 223.0.1.1930 NT 24 Sun Nov 29 00:00:00 2026', '1 1e-6 1e-10', 'body $-1 -1 $-1 $1 $-1 $-1 #', 'lump $-1 -1 $-1 $-1 $2 $0 #', 'shell $-1 -1 $-1 $-1 $-1 $3 $-1 $1 #', 'face $-1 -1 $-1 $-1 $4 $2 $-1 $5 forward single #', 'loop $-1 -1 $-1 $-1 $6 $3 #', 'plane-surface $-1 -1 $-1 0 0 0 0 0 1 1 0 0 forward_v I I I I #', 'coedge $-1 -1 $-1 $6 $6 $-1 $7 forward $4 $-1 #', 'edge $-1 -1 $-1 $8 0 $8 6.283185307179586 $6 $9 forward @7 unknown #', 'vertex $-1 -1 $-1 $7 $10 #', 'ellipse-curve $-1 -1 $-1 0 0 0 0 0 1 10 0 0 1 I I #', 'point $-1 -1 $-1 10 0 0 #', 'End-of-ACIS-data']
    entity(b, 'REGION', 'F152_region', acis_empty=0, unknown=1, version=1, acis_data=SAT, wireframe_data_present=0, acis_empty_bit=1)
    for obj in b.objects:
        if obj.get('entity') in ('3DSOLID', 'REGION'):
            if obj.get('entity') == '3DSOLID':
                obj['acis_data'][7] = 'face $5 -1 $-1 $6 $7 $3 $-1 $8 forward single #'
            data = ''.join((line + '\n' for line in obj['acis_data']))
            encoded = bytes(({10: 10, 32: 32, 95: 64, 64: 95}.get(ord(c), 159 - ord(c) if 65 <= ord(c) <= 94 else ord(c) ^ 95) for c in data))
            obj['encr_sat_data'] = [encoded[i:i + 4096].hex().upper() for i in range(0, len(encoded), 4096)]
