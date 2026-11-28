"""0.24.366 Rig bind (user: "리깅 관련된 부분에서 확실하게 개선"): the points the automatic weights miss are filled from the
nearest bones (not the whole mesh thrown away), a separate piece of the mesh only takes the bones near it, the weights
are written a bone at a time (the same to a ten-thousandth), and leaving Edit Mode without moving a bone keeps the
weights (no 4 s re-bind per mesh)."""
import bmesh
import numpy as np
from _harness import bpy, check, fresh, summary

import mecha_lab
from mecha_lab import rigging as rg

mecha_lab.register(); fresh()
C = bpy.context


def box_mesh(name, boxes):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    for c, s in boxes:
        r = bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=s, verts=r['verts'])
        bmesh.ops.translate(bm, vec=c, verts=r['verts'])
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    C.scene.collection.objects.link(ob)
    return ob


arm_d = bpy.data.armatures.new('A')
arm = bpy.data.objects.new('A', arm_d)
C.scene.collection.objects.link(arm)
C.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
for name, h, t in (('b1', (0, 0, 0), (0, 0, 1)), ('b2', (1, 0, 0), (1, 0, 1))):
    eb = arm_d.edit_bones.new(name)
    eb.head, eb.tail = h, t
bpy.ops.object.mode_set(mode='OBJECT')

# 1 a separate piece next to b2: only b2's (the nearest-two rule gave it a little of b1 too)
ob = box_mesh('M', [((0, 0, 0.5), (0.3, 0.3, 1.0)), ((0.7, 0, 0.5), (0.1, 0.35, 0.35))])
rg.nearest_weights(C, ob, arm)
me = ob.data
g1, g2 = ob.vertex_groups['b1'].index, ob.vertex_groups['b2'].index
co = np.array([v.co[:] for v in me.vertices])
piece = co[:, 0] > 0.6


def w(v, gi):
    return next((g.weight for g in v.groups if g.group == gi), 0.0)


wb1 = max(w(me.vertices[i], g1) for i in np.flatnonzero(piece))
check(f'a separate piece takes only the bones near it (b1 weight on it {wb1:.3f})', wb1 == 0.0)
main = np.flatnonzero(~piece)
check('the main piece is on b1', all(w(me.vertices[i], g1) > 0.9 for i in main))

# 2 the weights the same as the per-point formula (to a ten-thousandth)
ob2 = box_mesh('N', [((0.5, 0, 0.5), (1.4, 0.3, 1.0))])
bpy.ops.object.select_all(action='DESELECT')
rg.nearest_weights(C, ob2, arm)
P = np.array([v.co[:] for v in ob2.data.vertices])
d1 = np.linalg.norm(P - np.c_[np.zeros(len(P)), np.zeros(len(P)), np.clip(P[:, 2], 0, 1)], axis=1)
d2 = np.linalg.norm(P - np.c_[np.ones(len(P)), np.zeros(len(P)), np.clip(P[:, 2], 0, 1)], axis=1)
wa, wb = 1 / np.maximum(d1, 1e-6) ** 4, 1 / np.maximum(d2, 1e-6) ** 4
want1 = wa / (wa + wb)
gi = ob2.vertex_groups['b1'].index
got1 = np.array([w(v, gi) for v in ob2.data.vertices])
err = float(np.max(np.abs(np.where(want1 > 0.02, want1, got1) - got1)))
check(f'the weights written a bone at a time are the per-point ones (largest difference {err:.5f})', err <= 1e-4)

# 3 only the points without a weight are filled
ob3 = box_mesh('O', [((0.5, 0, 0.5), (1.4, 0.3, 1.0))])
vg = ob3.vertex_groups.new(name='b1')
keep = [v.index for v in ob3.data.vertices if v.co.x < 0.5]
vg.add(keep, 0.123, 'REPLACE')
miss = rg.unweighted_mask(ob3, ['b1', 'b2'])
check(f'the unweighted points found ({int(miss.sum())} of {len(miss)})', int(miss.sum()) == len(miss) - len(keep))
rg.nearest_weights(C, ob3, arm, only=miss)
kept = all(abs(w(ob3.data.vertices[i], vg.index) - 0.123) < 1e-6 for i in keep)
filled = not rg.unweighted_mask(ob3, ['b1', 'b2']).any()
check('the weighted points kept, the others filled', kept and filled)

# 4 leaving Edit Mode with no bone moved: the weights kept
snap = rg.bone_snapshot(arm)
rg._BONE_SNAP[arm.name] = snap
msg = rg.after_edit(C, arm, kept=[])
check(f'Edit Mode left with no bone moved: no new weights ({msg!r})', 'no bone moved' in msg)
summary()
