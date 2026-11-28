"""0.24.366 Hard Low (user: "엣지는 살리면서 최대한 면수는 줄이고 싶은 거지 ... 하드섭은 굽힐 필요가 없으니까 좀 더 면이 적어도
되잖아"; "조인으로 다섯 개의 메쉬를 합쳐서 리토포를 누르면 ... 하나의 메쉬로 리토포하면 깔끔할 거 같은데").

Why "retopo once, then decimate" looked better (measured on the user's gungun / dam / body at ~3,000 faces): the
quad retopo lays quads of ONE size everywhere - flat sides get as many as corners; a decimate (quadric error) takes
faces away where the shape is flat and keeps them on edges and curves.  At the same count the decimate missed the
shape 4 - 70 x less (gungun: retopo 0.147 % of the size on average, retopo -> decimate 0.039 %, decimate alone
0.002 %).  A part that never bends needs no even quads, so the hard-surface low is a decimate - made carefully:

1. welded: points closer than a hair are one (an FBX's split corners would stop the decimate there);
2. hidden faces gone: where pieces are pushed into each other (a kitbash joined with Ctrl+J) the faces inside
   another piece are never seen - each face looks out in many directions (rays from a few points on it, both sides);
   when no ray gets out and the one along its own normal runs into ANOTHER piece, it is buried: dropped.  A gun
   barrel's inside (it looks into its own piece) stays.  Works on open, non-manifold pieces (a Boolean union does
   not: on gungun's 17 pieces Manifold gave nothing and Exact broke it);
3. the hard edges kept: sides where the faces meet at more than ``Hard Angle`` hold the decimate like borders;
4. the fewest faces within the tolerance: the decimate is run at a few counts (it takes a fraction of a second) and
   the smallest whose farthest miss (99th percentile, of the part's size) stays under ``Tolerance`` is kept;
5. coplanar triangles joined (a flat side: one n-gon's worth of quads), then the usual quads join.
"""
import math
import time

import bmesh
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

HIDE_RAYS = 48             # directions a face looks out in (both sides of it)
HIDE_POINTS = 3            # points on a face that look (its middle + toward two corners)
SEARCH_MAX = 60000         # the count search runs on a copy at most this many triangles
SEARCH_MARGIN = 0.75       # ... aiming a little under the tolerance (the quads join adds a little)


def _fib_dirs(n):
    i = np.arange(n) + 0.5
    phi = np.arccos(1.0 - 2.0 * i / n)
    th = math.pi * (1.0 + 5.0 ** 0.5) * i
    return np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], 1).astype(np.float32)


def tri_arrays(me):
    me.calc_loop_triangles()
    V = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', V)
    T = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get('vertices', T)
    tp = np.empty(len(me.loop_triangles), np.int32)
    me.loop_triangles.foreach_get('polygon_index', tp)
    return V.reshape(-1, 3), T.reshape(-1, 3), tp


def islands(nv, T):
    """Each point's connected piece (labels), from the triangles: union-find in numpy - each round every edge hooks
    the larger root under the smaller, then the paths are squashed fully (a few rounds, not one per hop)."""
    lab = np.arange(nv)
    if not len(T):
        return lab
    a = np.concatenate([T[:, 0], T[:, 1], T[:, 2]]).astype(np.int64)
    b = np.concatenate([T[:, 1], T[:, 2], T[:, 0]]).astype(np.int64)
    for _ in range(64):
        la, lb = lab[a], lab[b]
        diff = la != lb
        if not diff.any():
            break
        lo, hi = np.minimum(la[diff], lb[diff]), np.maximum(la[diff], lb[diff])
        order = np.lexsort((lo, hi))
        hi, lo = hi[order], lo[order]
        first = np.r_[True, hi[1:] != hi[:-1]]
        lab[hi[first]] = np.minimum(lab[hi[first]], lo[first])
        while True:
            nxt = lab[lab]
            if np.array_equal(nxt, lab):
                break
            lab = nxt
    return lab


def hidden_polygons(me, rays=HIDE_RAYS):
    """bool per polygon: buried inside another piece (see the module notes).  None when the ray engine is missing or
    the mesh is one piece (nothing to bury it)."""
    from . import fast_shade as fs
    L = fs.lib()
    if L is None:
        return None
    V, T, tp = tri_arrays(me)
    if len(T) < 4:
        return None
    lab = islands(len(V), T)
    tisl = lab[T[:, 0]]
    if len(np.unique(tisl)) < 2:
        return None
    e1, e2 = V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]
    fn = np.cross(e1, e2)
    ln = np.linalg.norm(fn, axis=1)
    fn = fn / np.maximum(ln, 1e-30)[:, None]
    size = float(np.linalg.norm(V.max(0) - V.min(0)))
    eps = 1e-5 * size
    Nc = np.repeat(fn, 3, axis=0)                            # (corner normals: the flat ones will do for rays)
    sc = fs._scene_new(V, T, Nc.reshape(-1, 9))
    if not sc:
        return None
    try:
        cen = V[T].mean(axis=1)
        pts = [cen, 0.5 * (cen + V[T[:, 0]]), 0.5 * (cen + V[T[:, 1]])][:HIDE_POINTS]
        D = _fib_dirs(rays)
        nt = len(T)
        out = np.zeros(nt, bool)                             # a ray got out
        # 1. the ray along its own normal (both ways): which piece does it run into first
        own_hit_other = np.zeros(nt, bool)
        for sgn in (1.0, -1.0):
            O = np.ascontiguousarray(cen + sgn * fn * eps, np.float32)
            Dn = np.ascontiguousarray(sgn * fn, np.float32)
            tri, _t = _cast(L, sc, O, Dn, 4.0 * size)
            hit = tri >= 0
            out |= ~hit
            other = hit & (tisl[np.clip(tri, 0, nt - 1)] != tisl)
            if sgn > 0:
                own_hit_other |= other
            else:
                own_hit_other |= other                      # (a back-facing piece: its inside faces the other way)
        cand = np.flatnonzero(~out & own_hit_other)
        # 2. the candidates look out in every direction, from a few points
        for P in pts:
            if not len(cand):
                break
            k = len(cand)
            O = (P[cand][:, None, :] + D[None, :, :] * eps).reshape(-1, 3)
            Dd = np.broadcast_to(D[None, :, :], (k, len(D), 3)).reshape(-1, 3)
            tri, _t = _cast(L, sc, np.ascontiguousarray(O, np.float32), np.ascontiguousarray(Dd, np.float32),
                            4.0 * size)
            esc = (tri < 0).reshape(k, len(D)).any(axis=1)
            cand = cand[~esc]
        hidden_tri = np.zeros(nt, bool)
        hidden_tri[cand] = True
    finally:
        fs.lib().mbake_scene_free(sc)
    # a polygon is hidden when every one of its triangles is
    npoly = len(me.polygons)
    allh = np.ones(npoly, bool)
    np.logical_and.at(allh, tp, hidden_tri)
    return allh


def _cast(L, sc, O, D, tmax):
    from . import fast_shade as fs
    n = len(O)
    tri = np.empty(n, np.int32)
    t = np.empty(n, np.float32)
    u = np.empty(n, np.float32)
    v = np.empty(n, np.float32)
    L.mbake_cast(sc, int(n), fs._ptr(O), fs._ptr(np.ascontiguousarray(D, np.float32)), float(tmax),
                 fs._ptr(tri, fs._IP), fs._ptr(t), fs._ptr(u), fs._ptr(v), fs._threads())
    return tri, t


def weld(me, dist):
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        n0 = len(bm.verts)
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=dist)
        n = n0 - len(bm.verts)
        bm.to_mesh(me)
    finally:
        bm.free()
    return n


def drop_polygons(me, mask):
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        kill = [bm.faces[i] for i in np.flatnonzero(mask).tolist()]
        if kill:
            bmesh.ops.delete(bm, geom=kill, context='FACES')
        loose = [v for v in bm.verts if not v.link_faces]
        if loose:
            bmesh.ops.delete(bm, geom=loose, context='VERTS')
        bm.to_mesh(me)
    finally:
        bm.free()


class Sampler:
    """Points spread over a mesh by area (its surface the low has to stay on) and how far a low misses them."""

    def __init__(self, me, n=12000, seed=0):
        V, T, _tp = tri_arrays(me)
        V = V.astype(np.float64)
        a = np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1)
        rng = np.random.default_rng(seed)
        pick = rng.choice(len(T), n, p=a / a.sum())
        r1, r2 = rng.random(n), rng.random(n)
        s = np.sqrt(r1)
        self.P = (V[T[pick, 0]] * (1 - s)[:, None] + V[T[pick, 1]] * (s * (1 - r2))[:, None]
                  + V[T[pick, 2]] * (s * r2)[:, None])
        self.size = float(np.linalg.norm(V.max(0) - V.min(0)))

    def miss(self, me, pct=99.0):
        """The low's miss of the high's surface: (pct-th percentile, max) as shares of the size."""
        V, T, _tp = tri_arrays(me)
        if not len(T):
            return 1.0, 1.0
        bvh = BVHTree.FromPolygons(V.tolist(), T.tolist())
        d = np.array([(h[3] if h[0] is not None else self.size) for h in map(bvh.find_nearest, self.P.tolist())])
        return float(np.percentile(d, pct)) / self.size, float(d.max()) / self.size


def hard_feat(me, angle_deg):
    """(point, point, triangle) for every side where the faces meet at more than ``angle_deg`` (the decimate keeps
    them like borders)."""
    V, T, _tp = tri_arrays(me)
    V = V.astype(np.float64)
    fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    fn /= np.maximum(np.linalg.norm(fn, axis=1), 1e-30)[:, None]
    nv = len(V)
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]).astype(np.int64)
    tri = np.tile(np.arange(len(T)), 3)
    key = e.min(1) * nv + e.max(1)
    order = np.argsort(key, kind='stable')
    k = key[order]
    same = np.nonzero(k[1:] == k[:-1])[0]
    a, b = order[same], order[same + 1]
    cosang = np.einsum('ij,ij->i', fn[tri[a]], fn[tri[b]])
    sharp = cosang < math.cos(math.radians(angle_deg))
    s = np.concatenate([a[sharp], b[sharp]])
    if not len(s):
        return None
    return np.stack([e[s, 0], e[s, 1], tri[s]], 1).astype(np.int32)


def fewest(V, T, smp, tol, lo=12, hi=None, steps=9):
    """The smallest triangle count whose decimate misses the surface (99th pct) by at most ``tol`` (share of the
    size).  Returns (count, miss)."""
    from . import fast_decimate as fd
    hi = int(hi or len(T))
    best = (len(T), 0.0)

    def miss_at(n):
        oV, oF, _vs, _fs = fd.run(V, T, int(n), keep_borders=True)
        m = bpy.data.meshes.new('_mch_hl_try')
        try:
            m.from_pydata(oV.tolist(), [], oF.tolist())
            return smp.miss(m)[0], len(oF)
        finally:
            bpy.data.meshes.remove(m)
    a, b = max(12, int(lo)), hi
    for _ in range(steps):
        if b <= a * 1.04:
            break
        mid = int(math.sqrt(a * b))
        e, got = miss_at(mid)
        if e <= tol:
            best = (min(best[0], got), e)
            b = mid
        else:
            a = mid
    return best


def make(context, high, low, faces, auto=True, tol=0.001, quads=True):
    """The low (``low``'s mesh, a copy of the high made by the caller) as a Hard Low.  Returns a note."""
    from . import fast_decimate as fd
    t0 = time.perf_counter()
    me = low.data
    V0, T0, _tp = tri_arrays(me)
    if len(T0) < 8:
        return 'Hard Low: nothing to reduce'
    size = float(np.linalg.norm(V0.max(0) - V0.min(0)))
    welded = weld(me, 1e-5 * size)
    hid = hidden_polygons(me)
    nh = int(hid.sum()) if hid is not None else 0
    if nh:
        drop_polygons(me, hid)
    V, T, _tp = tri_arrays(me)
    note = []
    if auto:
        smp = Sampler(me)
        # the search on a lighter copy (a decimate of a decimate is nearly the same; a 214k-triangle body: 13 s ->
        # a few) - never under 4x the count it may end at
        sV, sT = V, T
        if len(T) > SEARCH_MAX:
            sV, sT, _a, _b = fd.run(V, T, SEARCH_MAX, keep_borders=True)
        want, e = fewest(sV, sT, smp, tol * SEARCH_MARGIN)
        want = int(want * len(T) / len(sT)) if len(sT) != len(T) and want >= len(sT) else want
    else:
        want = max(12, int(int(faces) / (0.61 if quads else 1.0)))
    keep = me.copy()
    for _try in range(4):
        if want < len(T):
            fd.decimate_object(low, 100.0 * want / len(T), keep_borders=True)
        if quads:
            fd.join_quads(low.data)
        if not auto:
            break
        e = smp.miss(low.data)[0]
        if e <= tol or want >= len(T):
            break
        want = int(want * 1.3)                        # (over: a little more, from the clean copy again)
        old = low.data
        low.data = keep.copy()
        if old.users == 0:
            bpy.data.meshes.remove(old)
    bpy.data.meshes.remove(keep)
    me = low.data
    if auto:
        note.append(f'the fewest within {100 * tol:.3g} %: miss {100 * e:.3f} %')
    me.update()
    if welded:
        note.append(f'{welded:,} doubled points welded')
    if nh:
        note.append(f'{nh:,} hidden faces (inside other pieces) dropped')
    return (f'Hard Low: {len(me.polygons):,} faces in {time.perf_counter() - t0:.1f} s' +
            (' - ' + ', '.join(note) if note else ''))
