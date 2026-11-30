"""0.24.372 Hair from Shape: Root Fill / Root Depth (user's render of a hair cap: "빵꾸났어 - 뿌리 지정하는 부분 이거
좀 더 채워 주는 게 좋을 거 같아, 안쪽으로 좀 더 뿌리도 박히고"): the roots spread evenly over the root area (no bald
spots), sunk into the head; a hair made before (no flag) stays as it was until Root Fill / Depth is moved."""
import math

import bmesh
import numpy as np
from _harness import bpy, check, fresh, summary
from mathutils import Vector
from mathutils.kdtree import KDTree

import mecha_lab
from mecha_lab import hair_shape as hs

fresh()
mecha_lab.register()
C = bpy.context
S = C.scene
bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, segments=64, ring_count=32)
head = C.active_object
head.name = 'Head'

# a hair cap: a shell from just inside the scalp (0.98) to 1.25, over the top of the head (z > 0.25)
bm = bmesh.new()
for r in (0.98, 1.25):
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=r)
bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, 0.25), plane_no=(0, 0, 1),
                       clear_inner=True)
inner = [f for f in bm.faces if f.calc_center_median().length < 1.1]
bmesh.ops.reverse_faces(bm, faces=inner)
rim = [e for e in bm.edges if e.is_boundary]
bmesh.ops.bridge_loops(bm, edges=rim)
me = bpy.data.meshes.new('Cap')
bm.to_mesh(me)
bm.free()
cap = bpy.data.objects.new('Cap', me)
S.collection.objects.link(cap)
S.mch_hshape.count = 3000


def roots(ob):
    d = ob.data
    off = np.zeros(len(d.curves) + 1, np.int64)
    d.curve_offset_data.foreach_get('value', off)
    P = np.zeros(len(d.points) * 3)
    d.points.foreach_get('position', P)
    P = P.reshape(-1, 3) @ np.array(ob.matrix_world)[:3, :3].T + np.array(ob.matrix_world)[:3, 3]
    return P[off[:-1]]


rng = np.random.default_rng(3)
q = rng.normal(size=(20000, 3))
q /= np.linalg.norm(q, axis=1, keepdims=True)
probe = q[q[:, 2] > 0.45]                            # (the scalp well inside the root area)


def bald(R):
    """Share of the scalp farther than 2.5 x the even spacing from any root."""
    kd = KDTree(len(R))
    for i, r in enumerate(R):
        kd.insert(Vector(r), i)
    kd.balance()
    area = 2 * math.pi * (1 - 0.25)                   # (the cap's scalp: a sphere zone above z = 0.25)
    gap = 2.5 * math.sqrt(area / len(R))
    d = np.array([kd.find(Vector(p))[2] for p in probe])
    return float((d > gap).mean()), float(np.percentile(d, 99) / math.sqrt(area / len(R)))


ob, msg = hs.make(C, cap, head)
check(f'a new hair: Root Fill / Root Depth on ({ob.mch_hshape.root_fill:.2f}, {ob.mch_hshape.root_depth:.2f}) - {msg[:60]}',
      ob.get(hs.ROOTS_ON) and ob.mch_hshape.root_fill > 0 and ob.mch_hshape.root_depth > 0)
R1 = roots(ob)
b1, p1 = bald(R1)
# the same hair as before 0.24.372 (no flag)
del ob[hs.ROOTS_ON]
hs.rebuild(ob)
R0 = roots(ob)
b0, p0 = bald(R0)
check(f'Root Fill: bald scalp {100 * b0:.1f} % -> {100 * b1:.1f} %, the widest gap (99 %) {p0:.1f} -> {p1:.1f} x the '
      f'spacing ({len(R1)} roots)', b1 < 0.5 * b0 + 1e-9 and b1 < 0.03 and p1 < p0)
r1 = np.linalg.norm(R1, axis=1)
r0 = np.linalg.norm(R0, axis=1)
check(f'Root Depth: the roots taken to the scalp and into it - under it {100 * (r1 < 0.99).mean():.0f} % (before '
      f'{100 * (r0 < 0.99).mean():.0f} %), from {r1.min():.3f} to {r1.max():.3f} (the scalp 1.0, a cell 0.035)',
      (r1 < 0.99).mean() > 0.97 and r1.min() > 0.9)
check('a hair made before: unchanged until moved (the flag off: the roots as traced)', not ob.get(hs.ROOTS_ON))
ob.mch_hshape.root_fill = 1.0                        # (moved: on from now)
hs.rebuild(ob)
check('moving Root Fill on an older hair turns it on', bool(ob.get(hs.ROOTS_ON))
      and bald(roots(ob))[0] < 0.03)
ob.mch_hshape.root_fill, ob.mch_hshape.root_depth = 0.0, 0.0
hs.rebuild(ob)
R2 = roots(ob)
check('Root Fill 0 + Depth 0: the roots as traced (same as before)', np.allclose(R2, R0, atol=1e-6))
# the strands: no more turning back than before (a tip nearer its root than a third along it)


def turned(o):
    d = o.data
    off = np.zeros(len(d.curves) + 1, np.int64)
    d.curve_offset_data.foreach_get('value', off)
    P = np.zeros(len(d.points) * 3)
    d.points.foreach_get('position', P)
    seg = off[1] - off[0]
    W = P.reshape(-1, seg, 3)
    return float(np.mean(np.linalg.norm(W[:, -1] - W[:, 0], axis=1) < np.linalg.norm(W[:, seg // 3] - W[:, 0], axis=1)))


back0 = turned(ob)                                   # (Root Fill 0 + Depth 0 here: as before)
ob.mch_hshape.root_fill, ob.mch_hshape.root_depth = 1.0, 0.5
hs.rebuild(ob)
back1 = turned(ob)
check(f'no more strands turn back on themselves than before ({100 * back0:.1f} % -> {100 * back1:.1f} %)',
      back1 <= back0 + 0.01)
summary()
