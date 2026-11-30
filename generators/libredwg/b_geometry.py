"""Synthetic b_geometry recipe."""
import math
from .recipe_common import *
RECIPE = {'constructor': 'construct'}

def construct(b, intent):
    D = {intent['intent_id']: intent}
    for f in D['feature_b_geometry']['features']:
        fields = {e['selector']['attr']: e['value'] for e in D['feature_b_geometry']['expected'] if e['selector'].get('kind') == 'feature_attr' and e['selector'].get('name') == f}
        if 'hatch' in f:
            paths = []
            for i, flag in enumerate(fields.get('loop_flags', [3])):
                lo = 4 * i
                hi = 20 - 4 * i
                paths.append(dict(flag=flag, closed=1, bulges_present=0, num_segs_or_paths=4, polyline_paths=[dict(point=p, bulge=0.0) for p in [[lo, lo], [hi, lo], [hi, hi], [lo, hi]]], num_boundary_handles=0, boundary_handles=[]))
            kw = dict(name=fields.get('pattern_name', 'SOLID'), is_solid_fill=int('pattern' not in f), is_associative=0, paths=paths, num_paths=len(paths), style=fields.get('hatch_style', 0), pattern_type=1, angle=math.radians(fields.get('pattern_angle', 0)), scale_spacing=fields.get('pattern_scale', 1.0), elevation=0.0, num_seeds=0, seeds=[])
            if 'pattern' in f:
                kw.update(num_deflines=1, deflines=[dict(angle=math.radians(60), pt0=[0.0, 0.0], offset=[-0.5, 0.5], num_dashes=0, dashes=[])])
            if 'gradient' in f:
                kw.update(is_gradient_fill=1, gradient_angle=math.radians(30), gradient_shift=0.0, gradient_name='LINEAR', num_colors=2, colors=[dict(shift_value=0.0, color=1), dict(shift_value=1.0, color=5)])
            entity(b, 'HATCH', f, **kw)
        elif 'lwpoly' in f:
            pts = fields['points']
            entity(b, 'LWPOLYLINE', f, points=[p[:2] for p in pts], num_points=len(pts), bulges=[p[4] for p in pts], num_bulges=len(pts), widths=[dict(start=p[2], end=p[3]) for p in pts], num_widths=len(pts), flag=48)
        elif 'arc' in f:
            entity(b, 'ARC', f)
        elif 'circle' in f:
            entity(b, 'CIRCLE', f)
        elif 'ellipse' in f:
            entity(b, 'ELLIPSE', f, axis_ratio=0.5, sm_axis=[12.0, 4.0, 0.0], end_angle=5.0)
        elif 'spline' in f:
            entity(b, 'SPLINE', f, scenario=2, degree=3, fit_tol=1e-07, num_fit_pts=4, fit_pts=[[160.0, 40.0, 0.0], [170.0, 55.0, 0.0], [180.0, 38.0, 0.0], [190.0, 52.0, 0.0]], beg_tan_vec=[1.0, 0.0, 0.0], end_tan_vec=[1.0, 0.0, 0.0])
        else:
            name = 'F35CUSTOM' if 'custom' in f else 'DASHED'
            lt = b.table('LTYPE', name, description='custom dash dot', pattern_len=8.0, alignment=65, dashes=[dict(length=l, shape_flag=0, style=ref(0), scale=1.0) for l in [4.0, -2.0, 0.0, -2.0]], numdashes=4)
            entity(b, 'LINE', f, ltype=ref(lt, 5), ltype_flags=3, ltype_scale=fields.get('ltscale', 1.0))
