"""0.24.401 (user: "컬렉션에 그리고 안 떠"): a Paint Zone drawn ON a collection instance (its source collection hidden
from the view layer) - before: "draw over a part..." (no mesh object under the lasso, the instance is an Empty).
Now: the zone goes on the source part where the lasso was on the copy; every copy shows it; the instance stays
selected and the Mech page shows its parts' zones (Color opens the picker with the wheel); Delete works from there.
A part of its own under the lasso is picked as before."""
import math

import numpy as np
from _harness import bpy, check, fresh, summary
from mathutils import Quaternion

import mecha_lab
from mecha_lab import color_pick as cp, core_geometry as cg, side_panel as sp, zones as zn

mecha_lab.register()
fresh()
C = bpy.context
S = C.scene
VIEW = cg.OrthoProjector(Quaternion())          # (from above: px (500, 500) = world (0, 0), 100 px per unit)


def render(cam, px=60):
    import os
    import tempfile
    S.camera = cam
    S.render.engine = 'CYCLES'
    S.cycles.samples = 4
    S.cycles.use_denoising = False
    S.render.resolution_x = S.render.resolution_y = px
    S.render.resolution_percentage = 100
    d = tempfile.mkdtemp(prefix='mch_zi_')
    path = os.path.join(d, 'z.png')
    S.render.filepath = path
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path)
    a = np.array(img.pixels[:]).reshape(px, px, 4)[..., :3]
    bpy.data.images.remove(img)
    os.remove(path)
    os.rmdir(d)
    return a


def camera(loc):
    cam = bpy.data.objects.new('Cam', bpy.data.cameras.new('Cam'))
    S.collection.objects.link(cam)
    cam.location = loc
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = 3.0
    C.view_layer.update()
    return cam


def orange(p):                                  # (painted: the zone's colour, not the part's grey)
    return p[0] - p[2] > 0.2


def grey(p):
    return abs(p[0] - p[2]) < 0.08


w = bpy.data.worlds.new('W')
w.use_nodes = True
w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.8, 0.8, 0.8, 1.0)
S.world = w
src = bpy.data.collections.new('Src')
S.collection.children.link(src)
C.view_layer.active_layer_collection = C.view_layer.layer_collection.children['Src']
bpy.ops.mesh.primitive_cube_add(size=2.0)
part = C.active_object
part.name = 'Part'
bpy.ops.mch.mech_shader_apply(preset='PAINTED')
mat = part.active_material
st = mat.mch_mech
st.edge_wear = st.scratches = st.dirt = st.rust = 0.0
st.paint_color = (0.6, 0.6, 0.6)
inst = bpy.data.objects.new('Inst', None)
inst.instance_type = 'COLLECTION'
inst.instance_collection = src
S.collection.objects.link(inst)
inst.location = (6.0, 0.0, 0.0)
C.view_layer.layer_collection.children['Src'].exclude = True        # (the source hidden: only the copy is seen)
C.view_layer.update()
for o in C.view_layer.objects:
    o.select_set(o == inst)
C.view_layer.objects.active = inst
S.mch_zone_kind = 'PAINT'
loop = [(1050.0, 450.0), (1150.0, 450.0), (1150.0, 550.0), (1050.0, 550.0)]   # (world x 5.5 .. 6.5, y -0.5 .. 0.5)
try:
    msg = zn.perform(C, [loop], VIEW)
except cg.CutError as ex:
    msg = 'ERROR ' + str(ex)
check(f'Drawn on the collection instance: a zone made on its source part ({msg})',
      not msg.startswith('ERROR') and len(mat.mch_zones) == 1)
check('... the instance still the active, selected object', C.view_layer.objects.active == inst and inst.select_get())
img = render(camera((6.0, 0.0, 10.0)))
check('Rendered from above: the copy painted in the middle (where the lasso was), grey at its edge',
      orange(img[30, 30]) and grey(img[30, 6]), (np.round(img[30, 30], 3).tolist(), np.round(img[30, 6], 3).tolist()))
inst2 = bpy.data.objects.new('Inst2', None)
inst2.instance_type = 'COLLECTION'
inst2.instance_collection = src
S.collection.objects.link(inst2)
inst2.location = (-6.0, 3.0, 0.0)
inst2.rotation_euler.z = math.radians(45)
C.view_layer.update()
cam2 = camera((-6.0, 3.0, 10.0))
cam2.rotation_euler.z = math.radians(45)
C.view_layer.update()
img = render(cam2)
check('A second copy (elsewhere, turned 45 degrees): painted the same', orange(img[30, 30]),
      np.round(img[30, 30], 3).tolist())

# ---- the Mech page with the instance selected
C.window_manager.mch_side_page = 'MATERIAL'
for k in list(sp.FOLDED):
    sp.FOLDED.discard(k)


def items():
    return sp.content(C, 'CUT', 0, 300, 1.0)[0]


sws = [i for i in items() if i.kind == 'swatch' and i.prop == 'color']
check('Mech page, the instance selected: its part\'s zone shown (its Color)', len(sws) == 1)
if sws:
    cp.inline_open(sws[0].ref, sws[0].prop)
    its = items()
    check('... its Color opens the picker in the panel: the wheel and the bars',
          any(i.kind == 'cwheel' for i in its) and any(i.label == 'Hue' for i in its))
    cp.inline_close()
dl = [i for i in items() if i.kind == 'tbtn' and i.label == 'Delete']
if dl:
    bpy.ops.mch.zone_remove(**dl[0].action[2])
check('... its Delete removes the zone (from the part\'s material, the instance selected)',
      len(dl) == 1 and len(mat.mch_zones) == 0)

# ---- a part of its own under the lasso: as before
C.view_layer.layer_collection.children['Src'].exclude = False
C.view_layer.update()
loop0 = [(450.0, 450.0), (550.0, 450.0), (550.0, 550.0), (450.0, 550.0)]
msg = zn.perform(C, [loop0], VIEW)
check(f'Drawn over the part itself: on it, it made active (as before) ({msg})',
      len(mat.mch_zones) == 1 and C.view_layer.objects.active == part and zn.INSTANCE_VIEW[0] is None)
bpy.data.objects.remove(inst2)
C.view_layer.update()
img = render(camera((0.0, 0.0, 10.0)))
check('... rendered: the part painted in the middle', orange(img[30, 30]), np.round(img[30, 30], 3).tolist())
img = render(camera((6.0, 0.0, 10.0)))
check('... and its copy too', orange(img[30, 30]), np.round(img[30, 30], 3).tolist())
summary()
