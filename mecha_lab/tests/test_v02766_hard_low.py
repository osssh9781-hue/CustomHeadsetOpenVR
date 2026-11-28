"""0.24.366 Retopo + Bake: Hard Low (user: "엣지는 살리면서 최대한 면수는 줄이고 싶은 거지 ... 하드섭은 굽힐 필요가
없으니까"; "조인으로 다섯 개의 메쉬를 합쳐서 리토포를 누르면 ... 하나의 메쉬로 리토포하면 깔끔할 거 같은데"):
the fewest faces within Tolerance, the hard edges kept, doubled points welded, the faces buried inside other pieces
dropped (a gun barrel's own inside kept).  Quad / Wrap / Decimate unchanged (Quad still the default)."""
import math

import bmesh
import numpy as np
from mathutils import Vector
from _harness import bpy, check, fresh, summary

import mecha_lab
from mecha_lab import hard_low as hl, retopo_bake as rb, retopo_project as rp

mecha_lab.register(); fresh()
C = bpy.context
S = C.scene
items = [i.identifier for i in S.bl_rna.properties['mch_rb_method'].enum_items]
check(f'the Method has Hard Low beside the others ({items}), Quad still the default, Fewest Faces on, 0.1 %',
      items == ['QUAD', 'WRAP', 'DECIMATE', 'HARD'] and S.mch_rb_method == 'QUAD' and S.mch_rb_auto
      and abs(S.mch_rb_tol - 0.1) < 1e-6)


def dense_box(name, size, loc, cuts=12, bevel=True):
    bm_ = bmesh.new()
    bmesh.ops.create_cube(bm_, size=1.0)
    if bevel:
        bmesh.ops.bevel(bm_, geom=bm_.edges[:], offset=0.06, segments=2, affect='EDGES', profile=0.5)
    bmesh.ops.subdivide_edges(bm_, edges=bm_.edges[:], cuts=3, use_grid_fill=True)
    bmesh.ops.triangulate(bm_, faces=bm_.faces[:])
    bmesh.ops.scale(bm_, vec=size, verts=bm_.verts[:])
    bmesh.ops.translate(bm_, vec=loc, verts=bm_.verts[:])
    me = bpy.data.meshes.new(name)
    bm_.to_mesh(me)
    bm_.free()
    ob = bpy.data.objects.new(name, me)
    S.collection.objects.link(ob)
    return ob


def tube(name, r, depth, loc):
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=r, depth=depth, location=loc, rotation=(0, math.pi / 2, 0))
    ob = C.active_object
    bm_ = bmesh.new()
    bm_.from_mesh(ob.data)
    caps = [f for f in bm_.faces if len(f.verts) > 4]
    bmesh.ops.delete(bm_, geom=caps, context='FACES_ONLY')
    ret = bmesh.ops.solidify(bm_, geom=bm_.faces[:], thickness=0.04)         # a barrel: a wall with an inside
    bmesh.ops.subdivide_edges(bm_, edges=bm_.edges[:], cuts=2)
    bmesh.ops.triangulate(bm_, faces=bm_.faces[:])
    bm_.to_mesh(ob.data)
    bm_.free()
    ob.name = name
    return ob


# five kitbash pieces pushed into each other, joined with Ctrl+J
parts = [dense_box('Body', (1.6, 0.6, 0.5), (0, 0, 0)), dense_box('Grip', (0.3, 0.3, 0.7), (-0.4, 0, -0.45)),
         dense_box('Sight', (0.4, 0.15, 0.2), (0.1, 0, 0.3)), dense_box('Mag', (0.25, 0.2, 0.6), (0.3, 0, -0.4)),
         tube('Barrel', 0.12, 0.9, (1.0, 0, 0.05))]
for o in list(C.selected_objects):
    o.select_set(False)
for o in parts:
    o.select_set(True)
C.view_layer.objects.active = parts[0]
bpy.ops.object.join()
gun = C.active_object
gun.name = 'Gun'
nh = len(gun.data.polygons)
hid = hl.hidden_polygons(gun.data)
# faces inside the Body box (from the Grip / Sight / Mag / Barrel pushed in): every one of their middles is
cen = np.array([p.center[:] for p in gun.data.polygons])
lab = hl.islands(len(gun.data.vertices), hl.tri_arrays(gun.data)[1])
pv = np.array([p.vertices[0] for p in gun.data.polygons])
isl = lab[pv]
BOXES = [((0, 0, 0), (1.6, 0.6, 0.5)), ((-0.4, 0, -0.45), (0.3, 0.3, 0.7)), ((0.1, 0, 0.3), (0.4, 0.15, 0.2)),
         ((0.3, 0, -0.4), (0.25, 0.2, 0.6))]


def in_piece(c, k, m=1e-3):
    if k < 4:
        (x, y, z), (sx, sy, sz) = BOXES[k]
        return abs(c[0] - x) < sx / 2 - m and abs(c[1] - y) < sy / 2 - m and abs(c[2] - z) < sz / 2 - m
    r = math.hypot(c[1], c[2] - 0.05)
    return 0.55 + m < c[0] < 1.45 - m and 0.08 + m < r < 0.12 - m          # (inside the barrel's wall)


def owner(c):
    """The piece a face's middle lies on (nearest surface)."""
    return None


piece_isl = {}
for k in range(5):
    lo_ = [i for i in range(len(cen)) if (k < 4 and all(abs(cen[i][j] - BOXES[k][0][j]) <= BOXES[k][1][j] / 2 + 1e-4
                                                        for j in range(3)))]
    if lo_:
        piece_isl[k] = np.bincount(isl[lo_]).argmax()
buried = np.array([any(in_piece(c, k) for k in range(5) if piece_isl.get(k, -1) != isl[i])
                   for i, c in enumerate(cen.tolist())])
barrel_in = (cen[:, 0] > 0.85) & (np.hypot(cen[:, 1], cen[:, 2] - 0.05) < 0.1)          # the barrel's own inside
check(f'hidden faces: the buried ones found ({int((hid & buried).sum())} of {int(buried.sum())}), none that show '
      f'({int((hid & ~buried).sum())}), the barrel\'s inside kept ({int((hid & barrel_in).sum())} of '
      f'{int(barrel_in.sum())} dropped)',
      hid is not None and (hid & buried).sum() >= 0.9 * buried.sum() and (hid & ~buried).sum() <= 0.02 * buried.sum()
      and not (hid & barrel_in).any())
seen = gun.data.copy()
hl.drop_polygons(seen, hid)

S.mch_rb_method, S.mch_rb_auto, S.mch_rb_tol, S.mch_rb_quads = 'HARD', True, 0.1, True
for o in list(C.selected_objects):
    o.select_set(False)
gun.select_set(True); C.view_layer.objects.active = gun
r = bpy.ops.mch.retopo_make()
low = C.active_object
nf = len(low.data.polygons)
smp = hl.Sampler(seen)                   # (the surface that shows)
p99, mx = smp.miss(low.data)
check(f'1 Retopo (Hard Low, fewest within 0.1 %): {nf:,} faces from {nh:,}, missing the high by {100 * p99:.3f} % '
      f'(99 %)', r == {'FINISHED'} and low.name == 'Gun_Low' and nf < 0.1 * nh and p99 <= 0.0015)
lcen = np.array([p.center[:] for p in low.data.polygons])
in_bore = np.hypot(lcen[:, 1], lcen[:, 2] - 0.05) < 0.125                    # (the barrel: seen down its bore)
buried = int(((np.abs(lcen[:, 0]) < 0.75) & (np.abs(lcen[:, 1]) < 0.25) & (np.abs(lcen[:, 2]) < 0.2) & ~in_bore).sum())
check(f'one clean low: no faces left inside the body ({buried})', buried == 0)
# the hard edges kept: the low's faces still meet at about 90 degrees along the body's long top edge
bvh_n = []
for p in low.data.polygons:
    if abs(p.center.x) < 0.6 and abs(p.center.z - 0.25) < 0.005 and abs(p.center.y) < 0.2:
        bvh_n.append(p.normal.z)
check(f'the flat top stays flat (its faces\' normals up: min {min(bvh_n):.3f})', bvh_n and min(bvh_n) > 0.99)
check('the high hidden, not changed', gun.hide_get() and len(gun.data.polygons) == nh)

# Fewest Faces off: aim at Faces
for o in S.objects:
    o.select_set(False)
low.select_set(True); C.view_layer.objects.active = low
S.mch_rb_auto, S.mch_rb_faces = False, 3000
r = bpy.ops.mch.retopo_make()
low = C.active_object
nf2 = len(low.data.polygons)
check(f'Fewest Faces off: about Faces (3000 -> {nf2:,}), made again on the same low', r == {'FINISHED'}
      and 1800 <= nf2 <= 4200 and low.name == 'Gun_Low')

# As One with Hard Low: separate objects joined as they are (no voxel rounding)
fresh(); S = C.scene
a = dense_box('A', (1.0, 1.0, 1.0), (0, 0, 0), bevel=False)
b = dense_box('B', (0.5, 0.5, 1.6), (0.3, 0.3, 0.3), bevel=False)
for o in list(C.selected_objects):
    o.select_set(False)
a.select_set(True); b.select_set(True); C.view_layer.objects.active = a
S.mch_rb_method, S.mch_rb_join, S.mch_rb_auto = 'HARD', 'ONE', True
r = bpy.ops.mch.retopo_make()
low = C.active_object
co = np.array([v.co[:] for v in low.data.vertices]) if low else np.zeros((0, 3))
corner = Vector((0.5, -0.5, 0.5))
near = min(((low.matrix_world @ Vector(c)) - corner).length for c in co) if len(co) else 9
check(f'As One + Hard Low: one low of both ({len(low.data.polygons)} faces), its box corner kept sharp '
      f'({near * 1000:.2f} mm off)', r == {'FINISHED'} and len(low.data.polygons) < 200 and near < 1e-3)
summary()
