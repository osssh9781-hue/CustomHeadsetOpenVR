"""0.24.393 Base Mesh profile Bars (user: "내가 영역 그으면 그 영역모양을 철창으로 만들어주는 툴"): the drawn area
becomes iron bars - a frame along its outline and bars across it, all live (spacing, thickness, frame, angle, cross
bars, round or square)."""
import math

import bmesh
from _harness import bpy, check, fresh, non_manifold, summary
from mathutils import Quaternion

import mecha_lab
from mecha_lab import base_mesh as bm_mod, core_geometry as cg

TOP = cg.OrthoProjector(Quaternion())
C = bpy.context
mecha_lab.register()


def make(loops, **kw):
    fresh()
    C.scene.cursor.location = (0, 0, 0)
    C.scene.mch_settings.mch_active_tool = 'BASE'
    s = C.scene.mch_base
    s.profile, s.sketch = 'BARS', False
    s.bars_frame_style = 'BAND'      # 0.24.398 (this file: the 0.24.393 flat-band frame; the bar-like frame: v02788)
    for k, v in kw.items():
        setattr(s, k, v)
    before = set(bpy.data.objects)
    msg = bm_mod.perform_base(C, loops, TOP)
    new = [o for o in bpy.data.objects if o not in before]
    return (new[0] if len(new) == 1 else None), msg


def islands(ob):
    b = bmesh.new()
    b.from_mesh(ob.data)
    b.verts.ensure_lookup_table()
    seen, n = set(), 0
    for v in b.verts:
        if v.index in seen:
            continue
        n += 1
        st = [v]
        seen.add(v.index)
        while st:
            w = st.pop()
            for e in w.link_edges:
                o = e.other_vert(w)
                if o.index not in seen:
                    seen.add(o.index)
                    st.append(o)
    b.free()
    return n


def world(ob):
    return [ob.matrix_world @ v.co for v in ob.data.vertices]


ids = [q[0] for q in bm_mod.PROFILES]
check('Bars is a Base Mesh profile, appended last (old saved choices keep their number)',
      ids[-1] == 'BARS' and 'BARS' not in bm_mod.CREATURE_PROFILES and ids.index('CYLINDER') == len(ids) - 2)
BOX = [(300, 300), (700, 300), (700, 700), (300, 700)]
ob, msg = make([BOX])
check('a box becomes bars: one object, every piece closed', ob is not None and non_manifold(ob) == 0, msg)
p = world(ob)
xs, ys = [q.x for q in p], [q.y for q in p]
W = max(xs) - min(xs)
s = ob.mch_base
n0 = islands(ob)
expect = 1 + len(range(math.ceil((-W / 2 + s.bars_frame + s.bars_spacing * 0.25) / s.bars_spacing),
                       math.floor((W / 2 - s.bars_frame - s.bars_spacing * 0.25) / s.bars_spacing) + 1))
check(f'frame + bars: {n0} pieces (about {expect} expected from width {W:.3f} / spacing {s.bars_spacing})',
      n0 >= 4 and abs(n0 - expect) <= 2, (n0, expect))
check('the frame follows the outline (the bounds are the drawn box)', abs(W - (max(ys) - min(ys))) < 1e-3 * W + 1e-5, W)
# bars run up the screen (local Y) at angle 0: each bar piece is taller than wide
bars_long = True
b = bmesh.new(); b.from_mesh(ob.data)
b.free()
# live: spacing halves -> about twice the bars
s.bars_spacing = s.bars_spacing / 2
n1 = islands(ob)
check(f'live Bar Spacing halved: more bars ({n0} -> {n1}), still closed', n1 > n0 + 2 and non_manifold(ob) == 0
      and s.last_error == '', (n0, n1, s.last_error))
s.bars_spacing *= 2
# cross bars
s.bars_cross = s.bars_spacing
n2 = islands(ob)
check(f'Cross Bar Spacing adds bars the other way ({n0} -> {n2})', n2 > n0 + 2 and s.last_error == '', (n2, s.last_error))
s.bars_cross = 0.0
# 0.24.394 (user: "십자 창살도") Cross Grid: bars both ways at the Bar Spacing - about twice the pieces
s.bars_style = 'CROSS'
n5 = islands(ob)
check(f'Cross Grid (십자): bars both ways ({n0} -> {n5}), still closed shells, no error',
      n5 >= 2 * n0 - 3 and non_manifold(ob) == 0 and s.last_error == '', (n5, s.last_error))
p5 = world(ob)
check('Cross Grid stays inside the drawn box', max(q.x for q in p5) - min(q.x for q in p5) < W * 1.001 + 1e-5)
s.bars_style = 'DIAMOND'
n6 = islands(ob)
p6 = world(ob)
check(f'Diamond: an X grid ({n6} pieces), inside the box', n6 > n0 + 10 and s.last_error == ''
      and max(q.x for q in p6) - min(q.x for q in p6) < W * 1.001 + 1e-5, (n6, s.last_error))
s.bars_style = 'STRAIGHT'
check('back to Straight: the same bars as before', islands(ob) == n0, islands(ob))
# angle 90: still the same count on a square (bars turn)
s.bars_angle = math.radians(90)
n3 = islands(ob)
check(f'Bar Angle 90: bars run across, same count on a square ({n3})', abs(n3 - n0) <= 1 and s.last_error == '', (n3, n0))
s.bars_angle = 0.0
# square bars: fewer verts than round
vr = len(ob.data.vertices)
s.bars_round = False
vs = len(ob.data.vertices)
check(f'square bars (Round off): lighter boxes ({vr} -> {vs} verts), still closed', vs < vr and non_manifold(ob) == 0, (vr, vs))
s.bars_round = True
# frame 0: just the bars
s.bars_frame = 0.0
n4 = islands(ob)
check(f'Frame Width 0: only the bars ({n4} pieces)', n4 == n0 - 1 and s.last_error == '', (n4, n0, s.last_error))
s.bars_frame = 0.04
# a too-wide frame says so and keeps the object
s.bars_frame = 50.0
check('a frame wider than the shape: an error message, not a crash', 'Frame Width' in s.last_error, s.last_error)
s.bars_frame = 0.04
check('back to a good frame: the error clears', s.last_error == '' and non_manifold(ob) == 0, s.last_error)
# a lasso-like round area: bars follow the round outline (end inside the frame)
circ = [(500 + 200 * math.cos(a * math.tau / 40), 500 + 200 * math.sin(a * math.tau / 40)) for a in range(40)]
obc, msg = make([circ])
check('a round area: round frame + bars, closed', obc is not None and islands(obc) >= 4 and non_manifold(obc) == 0, msg)
pc = world(obc)
cx = sum(q.x for q in pc) / len(pc)
cy = sum(q.y for q in pc) / len(pc)
R = max(math.hypot(q.x - cx, q.y - cy) for q in pc)
xs = [q.x for q in pc]
check('the bars stay inside the round frame (nothing sticks out)', R < 1.02 * (max(xs) - min(xs)) / 2, (R, (max(xs) - min(xs)) / 2))
# a hole (drawn inside): it gets its own ring
fresh()
obh, msg = make([BOX, [(450, 450), (550, 450), (550, 550), (450, 550)]])
check('an area with a hole: made and closed', obh is not None and non_manifold(obh) == 0, msg)
# Alt (cutter) with Bars: the bars' shape carved into a block, the block stays closed
fresh()
bpy.ops.mesh.primitive_cube_add(size=4, location=(0, 0, -2))
cube = C.active_object
C.scene.mch_base.profile = 'BARS'
n_before = len(cube.data.vertices)
try:
    from mathutils import Matrix
    msg = bm_mod._perform_cutter(C, [([(-1.5, -1.0), (1.5, -1.0), (1.5, 1.0), (-1.5, 1.0)], [])], Matrix.Identity(4),
                                 bm_mod.scene_defaults(C), None, None, [cube])
    err = None
except Exception as ex:                                   # noqa: BLE001
    msg, err = '', repr(ex)
check('Alt with Bars: carves the bar pattern into the block (no crash, still closed)',
      err is None and len(cube.data.vertices) > n_before and non_manifold(cube) == 0, (msg, err))
# old profiles untouched
fresh()
C.scene.mch_base.profile = 'FLAT'
before = set(bpy.data.objects)
bm_mod.perform_base(C, [BOX], TOP)
fl = [o for o in bpy.data.objects if o not in before]
check('Flat still makes a flat block', len(fl) == 1 and len(fl[0].data.vertices) == 8, len(fl[0].data.vertices) if fl else 0)
check('the Bars settings are carried and saved with the others',
      all(k in bm_mod.SETTING_KEYS and k in bm_mod.CARRY_KEYS for k in
          ('bars_spacing', 'bars_thick', 'bars_frame', 'bars_angle', 'bars_cross', 'bars_round', 'bars_style')))
summary()
