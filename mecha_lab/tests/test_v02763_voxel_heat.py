"""0.24.366 Rig > Weights: Voxel Heat (Surface Heat Diffuse Skinning, MIT, built into bin/): a mesh of separate pieces
(a body and two arms modelled apart, as kitbashed parts are) weighted through a voxel grid - every point weighted,
each arm on its own arm bones, the body on the spine; Automatic stays the default."""
import bmesh
import numpy as np
from _harness import bpy, check, fresh, summary

import mecha_lab
from mecha_lab import rigging as rg, voxel_heat as vh

mecha_lab.register(); fresh()
C = bpy.context
S = C.scene
st = S.mch_rig
check('Weights: Automatic by default, Voxel Heat built for this system', st.weights == 'AUTO' and vh.available())

me = bpy.data.meshes.new('Kit')
bm = bmesh.new()
for c, s in (((0, 0, 1.0), (0.5, 0.3, 1.0)), ((0.6, 0, 1.3), (0.6, 0.15, 0.15)), ((-0.6, 0, 1.3), (0.6, 0.15, 0.15))):
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    bmesh.ops.subdivide_edges(tmp, edges=tmp.edges[:], cuts=4, use_grid_fill=True)
    bmesh.ops.scale(tmp, vec=s, verts=tmp.verts[:])
    bmesh.ops.translate(tmp, vec=c, verts=tmp.verts[:])
    m2 = bpy.data.meshes.new('t')
    tmp.to_mesh(m2)
    tmp.free()
    bm.from_mesh(m2)
    bpy.data.meshes.remove(m2)
bm.to_mesh(me)
bm.free()
kit = bpy.data.objects.new('Kit', me)
S.collection.objects.link(kit)

arm = bpy.data.objects.new('KitRig', bpy.data.armatures.new('KitRig'))
S.collection.objects.link(arm)
C.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
eb = arm.data.edit_bones
sp = eb.new('spine'); sp.head, sp.tail = (0, 0, 0.6), (0, 0, 1.5)
for side, sx in (('L', 1), ('R', -1)):
    a = eb.new(f'arm.{side}'); a.head, a.tail = (sx * 0.35, 0, 1.3), (sx * 0.85, 0, 1.3); a.parent = sp
bpy.ops.object.mode_set(mode='OBJECT')

st.weights = 'VOXEL'
how = rg.bind(C, kit, arm)
miss = rg.unweighted_mask(kit, ['spine', 'arm.L', 'arm.R'])
check(f'Voxel Heat binds the pieces ({how}): every point weighted ({int(miss.sum())} missed)', how == 'voxel' and not miss.any())


def w(v, gi):
    return next((g.weight for g in v.groups if g.group == gi), 0.0)


gL, gR, gS = (kit.vertex_groups[n].index for n in ('arm.L', 'arm.R', 'spine'))
hand = [v for v in me.vertices if v.co.x > 0.8]
torso = [v for v in me.vertices if abs(v.co.x) < 0.1 and v.co.z < 1.0]
hL = np.mean([w(v, gL) for v in hand]); hR = np.mean([w(v, gR) for v in hand])
tS = np.mean([w(v, gS) for v in torso])
check(f'the left hand on arm.L ({hL:.2f}, arm.R {hR:.2f}), the belly on the spine ({tS:.2f})',
      hL > 0.8 and hR < 0.05 and tS > 0.8)
pb = arm.pose.bones['arm.L']
pb.rotation_mode = 'XYZ'
pb.rotation_euler = (0, 0, 0.6)
C.view_layer.update()
dg = C.evaluated_depsgraph_get()
ev = kit.evaluated_get(dg).data
moved = max((ev.vertices[v.index].co - v.co).length for v in hand)
still = max((ev.vertices[v.index].co - v.co).length for v in me.vertices if v.co.x < -0.8)
check(f'turning the left arm bone moves the left hand ({moved:.2f} m), not the right one ({still:.4f} m)',
      moved > 0.1 and still < 1e-3)
st.weights = 'AUTO'
summary()
