"""0.24.400 (user: "왜 페인트존이 인스턴트 콜렉션 메쉬에는 반영이 안돼?"): a Paint Zone shows on the copies a collection
instance makes of its part - placed elsewhere, turned, scaled - not only on the part itself; and stays as it was on
the part (moved with it, the back unpainted, the other parts sharing the material unpainted, mirror copies)."""
import math

import numpy as np
from _harness import bpy, check, fresh, summary
from mathutils import Vector

import mecha_lab
from mecha_lab import zones as zn

mecha_lab.register()
fresh()
C = bpy.context
S = C.scene
RW = RH = 1000


def camera(loc, rot):
    cd = bpy.data.cameras.new('Cam')
    cam = bpy.data.objects.new('Cam', cd)
    S.collection.objects.link(cam)
    cam.location = loc
    cam.rotation_euler = rot
    S.camera = cam
    C.view_layer.update()
    return cam


def view_of(cam):
    dg = C.evaluated_depsgraph_get()
    return cam.matrix_world.inverted(), cam.calc_matrix_camera(dg, x=RW, y=RH)


def to_px(vm, wm, co):
    v = wm @ vm @ Vector((*co, 1.0))
    return ((v.x / v.w * 0.5 + 0.5) * RW, (v.y / v.w * 0.5 + 0.5) * RH)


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


def orange(p):
    return p[0] > p[2] * 2.2 and p[0] > 0.2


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
front = camera((0.0, -6.0, 0.0), (math.radians(90), 0.0, 0.0))
vm, wm = view_of(front)
square = [to_px(vm, wm, c) for c in ((-0.5, -1.0, -0.5), (0.5, -1.0, -0.5), (0.5, -1.0, 0.5), (-0.5, -1.0, 0.5))]
z = zn.add_paint_zone(C, part, square, vm, wm, True, RW, RH, color=(0.8, 0.35, 0.0))

inst = bpy.data.objects.new('Inst', None)
inst.instance_type = 'COLLECTION'
inst.instance_collection = src
S.collection.objects.link(inst)
inst.location = (6.0, 0.0, 0.0)
C.view_layer.update()

img = render(front)
check('The part itself: the zone\'s orange in the middle, grey beside it',
      orange(img[30, 30]) and grey(img[30, 11]), (np.round(img[30, 30], 3).tolist(), np.round(img[30, 11], 3).tolist()))
cam2 = camera((6.0, -6.0, 0.0), (math.radians(90), 0.0, 0.0))
img = render(cam2)
check('The collection instance (6 m away): the zone\'s orange in the middle, grey beside it',
      orange(img[30, 30]) and grey(img[30, 11]), (np.round(img[30, 30], 3).tolist(), np.round(img[30, 11], 3).tolist()))
back2 = camera((6.0, 6.0, 0.0), (math.radians(90), 0.0, math.radians(180)))
img = render(back2)
check('... from the back: grey (only the side drawn on is painted, on the copy too)', grey(img[30, 30]),
      np.round(img[30, 30], 3).tolist())
inst.rotation_euler.z = math.radians(90)
inst.scale = (1.5, 1.5, 1.5)
C.view_layer.update()
side = camera((6.0 + 6.0, 0.0, 0.0), (math.radians(90), 0.0, math.radians(90)))
img = render(side)
check('The instance turned 90 degrees and scaled 1.5: the zone turned with it (orange seen from +X now)',
      orange(img[30, 30]), np.round(img[30, 30], 3).tolist())
img = render(cam2)
check('... and gone from the -Y side (grey there now)', grey(img[30, 30]), np.round(img[30, 30], 3).tolist())
inst.rotation_euler.z = 0.0
inst.scale = (1.0, 1.0, 1.0)

# ---- the part itself as before
other = bpy.data.objects.new('Other', part.data.copy())
other.data.materials.clear()
other.data.materials.append(mat)
S.collection.objects.link(other)
other.location = (-6.0, 0.0, 0.0)
cam3 = camera((-6.0, -6.0, 0.0), (math.radians(90), 0.0, 0.0))
C.view_layer.update()
img = render(cam3)
check('Another part sharing the material (not an instance): unpainted as before', grey(img[30, 30]),
      np.round(img[30, 30], 3).tolist())
part.location.x = 3.0
front.location.x = 3.0
C.view_layer.update()
img = render(front)
check('The part moved (the camera with it): the zone moved with it', orange(img[30, 30]),
      np.round(img[30, 30], 3).tolist())
part.location.x = 0.0
front.location.x = 0.0
C.view_layer.update()
for o in C.view_layer.objects:
    o.select_set(o == part)
C.view_layer.objects.active = part
part.scale = (2.0, 2.0, 2.0)
part.location = (0.0, 0.0, 0.0)
C.view_layer.update()
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
C.view_layer.update()
far = camera((0.0, -12.0, 0.0), (math.radians(90), 0.0, 0.0))
img = render(far)
check('Scale applied on the part (Ctrl+A): the zone stays where it was drawn (middle orange, its old edge grey)',
      orange(img[30, 30]) and grey(img[30, 30 - 9]), (np.round(img[30, 30], 3).tolist(),
                                                       np.round(img[30, 21], 3).tolist()))
img = render(camera((6.0, -12.0, 0.0), (math.radians(90), 0.0, 0.0)))
check('... on the instance too', orange(img[30, 30]) and grey(img[30, 21]),
      (np.round(img[30, 30], 3).tolist(), np.round(img[30, 21], 3).tolist()))

# ---- a file from before (the zone read from the projector's world space): made anew on load
real = zn.part_map
zn.part_map = lambda z: None
zn.relink(mat)
zn.part_map = real
mat[zn.SYM_KEY] = zn.sym_key(mat).rsplit('#', 1)[0] + '#'
check('(an old-style tree: no part-space nodes)', mat.node_tree.nodes.get(zn.PREFIX + '0:q0d') is None)
zn._sharpen_on_load()
check('A file from before, opened: the zone\'s nodes made anew from the part\'s space',
      mat.node_tree.nodes.get(zn.PREFIX + '0:q0d') is not None)
img = render(camera((6.0, -12.0, 0.0), (math.radians(90), 0.0, 0.0)))
check('... the instance painted', orange(img[30, 30]), np.round(img[30, 30], 3).tolist())
summary()
