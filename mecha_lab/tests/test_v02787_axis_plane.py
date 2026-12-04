"""0.24.397 (user: "베이스 메쉬도 박스 하이드도, 알트 눌러서 옆면 보고 그리는데 그 기준 월드 축 쪽에다가 붙게, 빈 공간에 그릴
때"): a shape drawn on EMPTY space in a straight Front / Side / Top view sits on the world plane through the origin
across that view (Side: X = 0 ...) whatever the 3D cursor's depth; the solid grows from it toward the viewer.
Over a mesh, in a turned view, or with World Axis Plane off: as before (the 3D cursor's depth)."""
import math
import types

from _harness import bpy, check, fresh, summary
from mathutils import Euler, Quaternion

import mecha_lab
from mecha_lab import base_mesh as bm_mod, core_geometry as cg, cut_engine as ce

C = bpy.context
mecha_lab.register()
RIGHT = cg.OrthoProjector(Euler((math.pi / 2, 0.0, math.pi / 2)).to_quaternion())   # Side (Right): looks along -X
FRONT = cg.OrthoProjector(Euler((math.pi / 2, 0.0, 0.0)).to_quaternion())            # Front: looks along +Y
TURNED = cg.OrthoProjector(Euler((1.1, 0.0, 0.7)).to_quaternion())


def sq(pr, pts):
    return [tuple(pr.to_screen(p)) for p in pts]


def world_x(ob):
    xs = [(ob.matrix_world @ v.co) for v in ob.data.vertices]
    return xs


def base(pr, loop):
    before = set(bpy.data.objects)
    msg = bm_mod.perform_base(C, [loop], pr)
    new = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    return (new[0] if len(new) == 1 else None), msg


fresh()
S = C.scene
p = S.mch_base
p.profile = 'FLAT'
p.height = 0.4
check('World Axis Plane is on at first', p.axis_plane is True)
check('the test views look straight along the axes', bm_mod.axis_of_view(RIGHT.view_dir) == 0
      and bm_mod.axis_of_view(FRONT.view_dir) == 1 and bm_mod.axis_of_view(TURNED.view_dir) is None,
      (tuple(RIGHT.view_dir), tuple(FRONT.view_dir)))
S.cursor.location = (3.0, 2.0, 1.0)
# Side view, empty space: on X = 0
ob, msg = base(RIGHT, sq(RIGHT, [(0, -1, 0), (0, 1, 0), (0, 1, 2), (0, -1, 2)]))
xs = [v.x for v in world_x(ob)] if ob else [9]
check('Side view, empty space: the part sits on X = 0 (not the cursor\'s X = 3), grows toward the viewer (+X)',
      ob is not None and abs(min(xs)) < 0.02 and abs(max(xs) - 0.4) < 0.03, (min(xs), max(xs), msg))
ys = [v.y for v in world_x(ob)]
check('... in the drawn place (Y -1 .. 1)', abs(min(ys) + 1) < 0.02 and abs(max(ys) - 1) < 0.02, (min(ys), max(ys)))
# Front view: on Y = 0 (grows toward -Y, the viewer)
ob, msg = base(FRONT, sq(FRONT, [(4, 0, 0), (5, 0, 0), (5, 0, 1), (4, 0, 1)]))
ys = [v.y for v in world_x(ob)] if ob else [9]
check('Front view, empty space: on Y = 0 (not the cursor\'s Y = 2)',
      ob is not None and abs(max(ys)) < 0.02 and abs(min(ys) + 0.4) < 0.03, (min(ys), max(ys)))
# turned view: the cursor's depth as before
ob, msg = base(TURNED, sq(TURNED, [(3, 2, 1), (3.5, 2, 1), (3.5, 2.5, 1), (3, 2.5, 1)]))
d = [(v - S.cursor.location).dot(TURNED.view_dir) for v in world_x(ob)] if ob else [9]
check('a turned view: at the cursor\'s depth, as before', ob is not None and abs(max(d)) < 0.02, (min(d), max(d)))
# option off: the cursor's depth in a side view too
p.axis_plane = False
ob, msg = base(RIGHT, sq(RIGHT, [(0, -4, 0), (0, -3, 0), (0, -3, 1), (0, -4, 1)]))
xs = [v.x for v in world_x(ob)] if ob else [9]
check('World Axis Plane off: Side view at the cursor\'s X = 3 (as before)', ob is not None and abs(min(xs) - 3) < 0.02,
      (min(xs), max(xs)))
p.axis_plane = True
# over a mesh: still on the mesh
bpy.ops.mesh.primitive_cube_add(size=2, location=(-5, 0, 5))
cube = C.active_object
ob, msg = base(RIGHT, sq(RIGHT, [(0, -0.5, 4.5), (0, 0.5, 4.5), (0, 0.5, 5.5), (0, -0.5, 5.5)]))
xs = [v.x for v in world_x(ob)] if ob else [9]
check('over a mesh (a cube at X -5 .. -4): sits on the cube as before, not on X = 0',
      ob is not None and abs(min(xs) + 4) < 0.05, (min(xs), max(xs)))


# Box Hide: Alt on empty space in a Side view: on X = 0 too
def hide_stroke(pr, loops):
    fake = types.SimpleNamespace(mode='HIDE', ctrl_held=False, shift_held=False, projector=pr, shape='RECT',
                                 auto_target=True, target_names=[], _auto_cache=None, pts=[], stage='',
                                 alt_latch=True, alt_held=True)
    fake.inverted = lambda: True
    fake._current_loops = lambda c, s: loops
    fake._line_mode = lambda: False
    fake._targets = lambda: ce.MCH_OT_cut_stroke._auto_targets(fake)
    fake._auto_targets = lambda: ce.auto_targets(C.view_layer, pr, loops)
    return ce.MCH_OT_cut_stroke._execute_closed(fake, C)


S.mch_settings.mch_active_tool = 'HIDE'
before = set(bpy.data.objects)
msg = hide_stroke(RIGHT, [sq(RIGHT, [(0, 3, 0), (0, 4, 0), (0, 4, 1), (0, 3, 1)])])
new = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
xs = [v.x for v in world_x(new[0])] if len(new) == 1 else [9]
check('Box Hide Alt on empty space, Side view: a Chamfer part on X = 0', len(new) == 1
      and new[0].mch_base.profile == 'CHAMFER' and abs(min(xs)) < 0.02, (msg, min(xs)))
summary()
