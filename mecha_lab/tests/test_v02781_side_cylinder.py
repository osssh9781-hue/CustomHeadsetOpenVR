"""0.24.389 Base Mesh profile Side Cylinder (user: "베이스 메쉬에 이렇게 박스 그리면 옆으로 된 원기둥 나오는 모드"): a
drawn box becomes a cylinder lying on its side - the long side its length, the short side its diameter."""
import math

from _harness import bpy, check, fresh, non_manifold, summary
from mathutils import Matrix, Quaternion, Vector

import mecha_lab
from mecha_lab import base_mesh as bm_mod, core_geometry as cg

TOP = cg.OrthoProjector(Quaternion())
C = bpy.context
mecha_lab.register()


def make(outline, **kw):
    fresh()
    C.scene.cursor.location = (0, 0, 0)
    C.scene.mch_settings.mch_active_tool = 'BASE'
    s = C.scene.mch_base
    s.profile, s.sketch = 'CYLINDER', False
    for k, v in kw.items():
        setattr(s, k, v)
    before = set(bpy.data.objects)
    msg = bm_mod.perform_base(C, [outline], TOP)
    new = [o for o in bpy.data.objects if o not in before]
    return (new[0] if len(new) == 1 else None), msg


def world(ob):
    return [ob.matrix_world @ v.co for v in ob.data.vertices]


check('Side Cylinder is a Base Mesh profile (not a Creature one), listed last',
      bm_mod.PROFILES[-1][0] == 'CYLINDER' and 'CYLINDER' not in bm_mod.CREATURE_PROFILES)
# a wide box (like the user's): 400 x 140 px
ob, msg = make([(300, 430), (700, 430), (700, 570), (300, 570)])
check('made from a wide box, closed', ob is not None and non_manifold(ob) == 0, msg)
p = world(ob)
xs, ys, zs = [q.x for q in p], [q.y for q in p], [q.z for q in p]
L, D, H = max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)
check(f'lies along the long side: length {L:.3f} > diameter {D:.3f}, round (height {H:.3f} = diameter)',
      L > 2.5 * D and abs(H - D) < 0.02 * D + 1e-4, (L, D, H))
check('it lies on the drawn plane (bottom at the surface, toward the viewer)', abs(min(zs)) < 0.02 * D + 1e-4, min(zs))
cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
rad = [math.hypot(q.y - cy, q.z - H / 2) for q in p]
check('the section is a circle (every side point at the radius)', rad and max(rad) - min(rad) < 0.01 * D, (min(rad), max(rad)))
# live: a slider rebuilds it, still closed
ob.mch_base.offset = 0.1
check('live rebuild (Offset) keeps it closed', non_manifold(ob) == 0 and ob.mch_base.last_error == '', ob.mch_base.last_error)
# a tall box: the axis turns with it
ob2, msg = make([(450, 200), (550, 200), (550, 800), (450, 800)])
p = world(ob2)
xs, ys = [q.x for q in p], [q.y for q in p]
check('a tall box: the cylinder runs up the screen', (max(ys) - min(ys)) > 3 * (max(xs) - min(xs)), msg)
# a turned box (45 degrees): its own long side, not the screen's
c, sgn = 500.0, math.sqrt(0.5)
pts = [(c + (u * sgn - w * sgn), c + (u * sgn + w * sgn)) for u, w in ((-250, -50), (250, -50), (250, 50), (-250, 50))]
ob3, msg = make(pts)
p = world(ob3)
axis = Vector((1, 1, 0)).normalized()
us = [q.dot(axis) for q in p]
check('a turned box: along its own long side', ob3 is not None and (max(us) - min(us)) > 0.95 * (max([q.x for q in p]) - min([q.x for q in p])) * math.sqrt(2) * 0.8, msg)
# the old profiles are untouched
fresh()
C.scene.mch_base.profile = 'FLAT'
before = set(bpy.data.objects)
bm_mod.perform_base(C, [[(300, 300), (700, 300), (700, 700), (300, 700)]], TOP)
fl = [o for o in bpy.data.objects if o not in before]
check('Flat still makes a flat block', len(fl) == 1 and len(fl[0].data.vertices) == 8, len(fl[0].data.vertices) if fl else 0)
# Alt: a round channel cut into a block (half the cylinder deep), the block stays closed
fresh()
bpy.ops.mesh.primitive_cube_add(size=4, location=(0, 0, -2))
cube = C.active_object
C.scene.mch_base.profile = 'CYLINDER'
pr = bm_mod.scene_defaults(C)
z0 = max(v.co.z for v in cube.data.vertices) + cube.location.z
msg = bm_mod._perform_cutter(C, [([(-1.5, -0.3), (1.5, -0.3), (1.5, 0.3), (-1.5, 0.3)], [])], Matrix.Identity(4), pr, None, None, [cube])
zs = [(cube.matrix_world @ v.co).z for v in cube.data.vertices]
low = min(z for z in zs if z > -3.9)
check(f'Alt: a round channel in the block ({len(cube.data.vertices)} points, deepest {low:.2f} = radius 0.3 down)',
      'channel' in msg and non_manifold(cube) == 0 and abs(low + 0.3) < 0.02, (msg, low))
# 0.24.390 (user: "원기둥 모드는 파이는 것도 원기둥 옆면으로"): the real Alt + draw path, every Alt setting -> a round channel
for mode in ('HEIGHT', 'THROUGH', 'RAMP', 'INSIDE', 'CUT'):
    fresh()
    bpy.ops.mesh.primitive_cube_add(size=4, location=(0, 0, -2))
    cube = C.active_object
    C.view_layer.objects.active = cube
    cube.select_set(True)
    C.scene.mch_settings.mch_active_tool = 'BASE'
    s_ = C.scene.mch_base
    s_.profile, s_.sketch, s_.alt_mode = 'CYLINDER', False, mode
    try:
        msg = bm_mod.perform_base(C, [[(300, 470), (700, 470), (700, 530), (300, 530)]], TOP, cutter=True,
                                  targets=[cube])
    except cg.CutError as ex:
        msg = 'ERROR ' + str(ex)
    pts = [cube.matrix_world @ v.co for v in cube.data.vertices]
    groove = [q for q in pts if q.z < -1e-4 and q.z > -1.0]
    deep = min((q.z for q in groove), default=0.0)
    off = [abs(math.hypot(q.y, q.z) - 0.3) for q in groove]
    check(f'Alt ({mode}): a round channel along the box - deepest {deep:.3f} (radius 0.3), its section a circle '
          f'(off by {max(off or [9]):.4f}), the block closed',
          'channel' in msg and abs(deep + 0.3) < 0.02 and off and max(off) < 0.01 and non_manifold(cube) == 0,
          msg)
summary()
