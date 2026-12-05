"""0.24.396 Box Hide (user: "박스 하이드 할 때 도형 말고 그냥 바깥에다가 알트 누르고 그으면 베이스 메쉬처럼, 기본은 챔퍼"):
Alt + draw on empty space makes a Base Mesh part (Chamfer at first); Alt over a mesh, or over a part it hid, still
shows it again as before."""
import types

from _harness import bpy, check, fresh, non_manifold, summary
from mathutils import Quaternion

import mecha_lab
from mecha_lab import base_mesh as bm_mod, box_hide, core_geometry as cg, cut_engine as ce

TOP = cg.OrthoProjector(Quaternion())
C = bpy.context
mecha_lab.register()


def scr(x, y):
    return tuple(TOP.to_screen((x, y, 0.0)))


def sq(x0, y0, x1, y1):
    return [scr(x0, y0), scr(x1, y0), scr(x1, y1), scr(x0, y1)]


def stroke(loops, alt=True):
    """The cut engine's own closing step for a Box Hide drawing (the modal's state faked)."""
    fake = types.SimpleNamespace(mode='HIDE', ctrl_held=False, shift_held=False, projector=TOP, shape='RECT',
                                 auto_target=True, target_names=[], _auto_cache=None, pts=[], stage='',
                                 alt_latch=alt, alt_held=alt)
    fake.inverted = lambda: alt
    fake._current_loops = lambda c, s: loops
    fake._line_mode = lambda: False
    fake._targets = lambda: ce.MCH_OT_cut_stroke._auto_targets(fake)
    fake._auto_targets = lambda: ce.auto_targets(C.view_layer, TOP, loops)
    return ce.MCH_OT_cut_stroke._execute_closed(fake, C)


fresh()
S = C.scene
S.mch_settings.mch_active_tool = 'HIDE'
check('Box Hide\'s Alt-on-empty-space profile: Chamfer at first', S.mch_hide.base_profile == 'CHAMFER')
bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, -1))
cube = C.active_object
S.mch_base.profile = 'FLAT'
before = set(bpy.data.objects)
far = sq(3.0, -0.5, 4.0, 0.5)
check('a drawing beside the cube is "empty space"', box_hide.outside(C, TOP, [far]))
check('... one over the cube is not', not box_hide.outside(C, TOP, [sq(-0.5, -0.5, 0.5, 0.5)]))
msg = stroke([far])
new = [o for o in bpy.data.objects if o not in before]
ob = new[0] if len(new) == 1 else None
check('Alt + draw on empty space: a new Base Mesh part', ob is not None and ob.mch_base.live and 'Box Hide' in msg, msg)
check('... a Chamfer part (closed), the Base Mesh tool\'s own profile setting untouched (Flat)',
      ob is not None and ob.mch_base.profile == 'CHAMFER' and non_manifold(ob) == 0 and S.mch_base.profile == 'FLAT',
      (ob and ob.mch_base.profile, S.mch_base.profile))
xs = [(ob.matrix_world @ v.co).x for v in ob.data.vertices] if ob else [0]
check('... in the drawn place (x 3 .. 4)', abs(min(xs) - 3.0) < 0.02 and abs(max(xs) - 4.0) < 0.02, (min(xs), max(xs)))
check('... the cube is not touched (no hide on it)', not box_hide.is_hidden(cube) and len(cube.data.vertices) == 8)
# the profile can be changed
S.mch_hide.base_profile = 'BEVEL'
before = set(bpy.data.objects)
stroke([sq(3.0, 2.0, 4.0, 3.0)])
new = [o for o in bpy.data.objects if o not in before]
check('Profile set to Bevel: the next one is a Bevel part', len(new) == 1 and new[0].mch_base.profile == 'BEVEL',
      [o.mch_base.profile for o in new])
S.mch_hide.base_profile = 'CHAMFER'
# hide and show again: as before
for o in list(bpy.data.objects):
    if o is not cube:
        bpy.data.objects.remove(o)
for o in C.selected_objects:
    o.select_set(False)
cube.select_set(True)
C.view_layer.objects.active = cube
msg = stroke([sq(-0.4, -0.4, 0.4, 0.4)], alt=False)
check('Box Hide without Alt over the cube: hides as before', box_hide.is_hidden(cube) and 'Hidden' in msg, msg)
n_obs = len(bpy.data.objects)
hidden_only = [sq(-0.3, -0.3, 0.3, 0.3)]               # (only over the hidden hole: nothing visible there)
check('Alt over a part that Box Hide hid is not "empty space" (it must come back)',
      not box_hide.outside(C, TOP, hidden_only))
msg = stroke(hidden_only)
check('... and Alt there shows it again, no new part made', 'Restored' in msg and len(bpy.data.objects) == n_obs, msg)
# a hole hidden right through the cube, off its centre: Alt over it (only the hole) still brings it back
msg = stroke([sq(-0.9, -0.2, -0.5, 0.2)], alt=False)
check('a second hide off the centre (right through the cube)', 'Hidden' in msg, msg)
hole = [sq(-0.85, -0.15, -0.55, 0.15)]
check('... nothing of the cube shows inside that hole (rays pass through)',
      not ce.auto_targets(C.view_layer, TOP, hole))
check('... still not "empty space": the part hidden there is found', box_hide.hidden_under(C, TOP, hole) == [cube])
n_obs = len(bpy.data.objects)
msg = stroke(hole)
check('... Alt there (Auto Target) shows it again, no new part', 'Restored' in msg and len(bpy.data.objects) == n_obs,
      msg)
# 0.24.399 (user: "박스 하이드에서 알트 누르고 베이스 메쉬가 안 돼") Sketch on: Alt on empty space still makes the part
from mecha_lab import lasso_sketch
S.mch_brush.sketch_first = True
lasso_sketch.clear(S)
n_obs = len(bpy.data.objects)
msg = stroke([sq(5.0, -0.5, 6.0, 0.5)])
check('Sketch on, no Box Hide sketch yet: Alt on empty space makes the part at once',
      'Alt on empty space' in msg and len(bpy.data.objects) == n_obs + 1 and lasso_sketch.data(S) is None, msg)
lasso_sketch.add(C, 'HIDE', [sq(-0.8, -0.8, 0.8, 0.8)], TOP)
n_items = len(lasso_sketch.data(S)['items'])
n_obs = len(bpy.data.objects)
msg = stroke([sq(5.0, 2.0, 6.0, 3.0)])
sk = lasso_sketch.data(S)
check('... with a Box Hide sketch going: Alt still takes away from the sketch (no new part)',
      len(bpy.data.objects) == n_obs and sk is not None and len(sk['items']) == n_items + 1, (msg, sk and len(sk['items'])))
lasso_sketch.clear(S)
S.mch_brush.sketch_first = False
summary()
