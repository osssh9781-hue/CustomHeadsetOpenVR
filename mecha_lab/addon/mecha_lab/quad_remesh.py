"""0.24.48 Quad Remesh that keeps the hard edges left by cuts and booleans.

Two methods: Flow (QuadriFlow) and Patch (the hard edges cut the part into flat patches, each gets an even
grid; see ``build_patch``).  After Flow a check measures how far the old hard edges are from the new ones and
warns when thin slivers got lost.

Make Quad: a copy of the selected part (modifiers baked) is cleaned (close points merged, normals made
consistent), every edge sharper than ``Edge Angle`` (and, if wanted, edges already marked sharp or with a
crease) is marked sharp, then Blender's QuadriFlow rebuilds it as all quads with ``Preserve Sharp`` on, so
the new quad lines run along those edges.  The original is kept, hidden.  Re-make with other settings or
Apply (the copy becomes an ordinary mesh).  0.24.76 Re-make on a copy that was changed since (a Cut, sculpting)
works from the copy as it is now - the original would throw the change away; the changed mesh is kept (hidden)
as the new original.
"""
from __future__ import annotations

import math
import time
import zlib

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty
from .light_copies import full as _lc_full  # 0.24.136 a part's own geometry, never its light copy

SRC_KEY = 'mch_quad_source'
MISS_KEY = 'mch_quad_miss'
SIG_KEY = 'mch_quad_sig'  # 0.24.76 fingerprint of the quad mesh as made (Re-make: was it changed since?)
BEVEL = 'MCH_Quad_Bevel'
MISS_LIMIT = 1.0          # warn when more than one quad length of the cut edges got lost (> half a quad away)


class MCH_PG_QuadRemesh(bpy.types.PropertyGroup):
    method: EnumProperty(name='Method', default='FLOW', items=(
        ('FLOW', 'Flow', 'QuadriFlow: flowing quads over the whole part; the hard edges pull the quad lines '
                         'onto them (thin slivers left by a cut can get lost)'),
        ('PATCH', 'Patch', 'The hard edges cut the part into flat patches, each filled with an even grid: '
                           'the hard edges stay exactly; best for flat hard-surface parts')))
    faces: IntProperty(name='Faces', default=4000, min=1, max=200000,          # 0.24.76 any count (was 100 up)
                       description='About this many quads. More = thin chamfers and small cuts keep their shape')
    edge_angle: FloatProperty(name='Edge Angle', default=math.radians(30.0), min=math.radians(1.0),
                              max=math.radians(150.0), subtype='ANGLE',
                              description='Edges sharper than this are kept as hard quad lines')
    keep_marked: BoolProperty(name='Keep Marked Edges', default=True,
                              description='Also keep edges you marked Sharp or gave a Crease')
    smooth_shade: BoolProperty(name='Smooth + Sharp Edges', default=True,
                               description='Shade the result smooth with the kept edges sharp')
    bevel: BoolProperty(name='Bevel Edges', default=False, update=_bevel_update,
                        description='0.24.53 a live Bevel on the kept hard edges of the quad result')
    bevel_edges: EnumProperty(name='Bevel', default='OUTER', update=_bevel_update, items=(
        ('OUTER', 'Outer', 'Only the outside (convex) hard edges; inside corners of pockets stay sharp'),
        ('ALL', 'All', 'Every kept hard edge')))


def _bevel_update(self, context):
    ob = context.active_object
    if is_quad(ob):
        set_bevel(ob, self)


def is_quad(ob):
    return ob is not None and ob.type == 'MESH' and SRC_KEY in ob


def _sig(me):
    import numpy as np
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', co)
    return f'{len(me.vertices)}:{len(me.polygons)}:{zlib.crc32(co.tobytes())}'


def edited(ob):
    """0.24.76 The quad copy was changed after Make Quad (a Cut, sculpting ...) - or made before 0.24.76 (no
    fingerprint: taken as changed, so nothing done on it is lost)."""
    return is_quad(ob) and ob.get(SIG_KEY) != _sig(ob.data)


def _size(me):
    if not me.vertices:
        return 1.0
    import numpy as np
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    return max(float((co.max(0) - co.min(0)).max()), 1e-9)


def _baked(context, src):
    dg = context.evaluated_depsgraph_get()
    return bpy.data.meshes.new_from_object(_lc_full(src, dg), preserve_all_data_layers=False, depsgraph=dg)


def _marked(me):
    """Edge indices marked sharp or creased on ``me``."""
    out = set()
    att = me.attributes.get('sharp_edge')
    if att is not None and att.domain == 'EDGE':
        out.update(i for i, d in enumerate(att.data) if d.value)
    att = me.attributes.get('crease_edge')
    if att is not None and att.domain == 'EDGE':
        out.update(i for i, d in enumerate(att.data) if d.value > 0.0)
    return out


FIXED = {}                # 0.24.76 what the last ``prepare`` repaired (Fix Mesh stats; empty: nothing to repair)
OPEN_OK = 4               # 0.24.76 Make Quad still runs with this many broken edges left after the repair


def prepare(me, angle, keep_marked=True):
    """Clean ``me`` for QuadriFlow and mark the edges to keep sharp; 0.24.76 open sides / 3+-face edges left after
    the cleanup are repaired as Fix Mesh does (``FIXED``).  Returns (kept edges, open edges)."""
    from . import mesh_fix
    FIXED.clear()
    marked = _marked(me) if keep_marked else set()
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        bm.edges.ensure_lookup_table()
        for i in marked:
            if i < len(bm.edges):
                bm.edges[i].tag = True
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=_size(me) * 1e-5)
        loose = [v for v in bm.verts if not v.link_faces]
        if loose:
            bmesh.ops.delete(bm, geom=loose, context='VERTS')
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=_size(me) * 1e-6)
        if any(not e.is_manifold for e in bm.edges):
            FIXED.update(mesh_fix.fix_bm(bm))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        kept = 0
        open_edges = 0
        for e in bm.edges:
            if not e.is_manifold:
                open_edges += 1
            hard = e.tag or (e.is_manifold and e.calc_face_angle(0.0) > angle)
            e.smooth = not hard
            kept += hard
            e.tag = False
        bm.to_mesh(me)
    finally:
        bm.free()
    me.update()
    return kept, open_edges


def _shade(me, angle):
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        for f in bm.faces:
            f.smooth = True
        for e in bm.edges:
            e.smooth = not (not e.is_manifold or e.calc_face_angle(0.0) > angle)
        bm.to_mesh(me)
    finally:
        bm.free()
    me.update()


PT_CHUNK = 256                  # 0.24.73 points x segments are compared in blocks: all at once a (N, M, 2) array
SEG_CHUNK = 128                 # (50,000 points x 2,000 segments = 1.6 GB per temporary) took the memory


def _inside(pts, segs):
    """Even-odd test of 2D points (N, 2) against segments (M, 2, 2) (in blocks: the crossings are counted per block)."""
    import numpy as np
    out = np.zeros(len(pts), bool)
    for i in range(0, len(pts), PT_CHUNK):
        p = pts[i:i + PT_CHUNK]
        px, py = p[:, 0:1], p[:, 1:2]
        odd = np.zeros(len(p), bool)
        for j in range(0, len(segs), SEG_CHUNK):
            s = segs[j:j + SEG_CHUNK]
            a, b = s[:, 0], s[:, 1]
            ay, by_ = a[None, :, 1], b[None, :, 1]
            cross = (ay > py) != (by_ > py)
            with np.errstate(divide='ignore', invalid='ignore'):
                x = a[None, :, 0] + (py - ay) * (b[None, :, 0] - a[None, :, 0]) / (by_ - ay)
            odd ^= ((cross & (px < x)).sum(1) % 2) == 1
        out[i:i + len(p)] = odd
    return out


def _seg_dist_block(pts, segs):
    import numpy as np
    a, b = segs[None, :, 0], segs[None, :, 1]
    d = b - a
    t = ((pts[:, None] - a) * d).sum(2) / np.maximum((d * d).sum(2), 1e-30)
    q = a + d * np.clip(t, 0.0, 1.0)[..., None]
    return np.sqrt(((pts[:, None] - q) ** 2).sum(2)).min(1)


def _seg_dist(pts, segs):
    """Distance of each 2D point (N, 2) to the nearest segment (M, 2, 2), in blocks (same result, a fraction of the
    memory)."""
    import numpy as np
    if not len(segs):
        raise ValueError('Quad Remesh: no outline segments')
    out = np.empty(len(pts), np.float64)
    for i in range(0, len(pts), PT_CHUNK):
        p = pts[i:i + PT_CHUNK]
        best = np.full(len(p), np.inf)
        for j in range(0, len(segs), SEG_CHUNK):
            best = np.minimum(best, _seg_dist_block(p, segs[j:j + SEG_CHUNK]))
        out[i:i + len(p)] = best
    return out


def _regions(bm, tol):
    """Faces grouped into flat regions: neighbours across soft edges that lie in the seed face's plane."""
    cos_t = math.cos(math.radians(2.0))
    seen = set()
    out = []
    for seed in sorted(bm.faces, key=lambda f: -f.calc_area()):
        if seed in seen:
            continue
        n0, p0 = seed.normal.copy(), seed.verts[0].co.copy()
        group, stack = [seed], [seed]
        seen.add(seed)
        while stack:
            f = stack.pop()
            for e in f.edges:
                if not e.smooth or not e.is_manifold:
                    continue
                for g in e.link_faces:
                    if g in seen or g.normal.dot(n0) < cos_t:
                        continue
                    if any(abs((v.co - p0).dot(n0)) > tol for v in g.verts):
                        continue
                    seen.add(g)
                    group.append(g)
                    stack.append(g)
        out.append(group)
    return out


def _direction(edges, n):
    """Main direction of a region's outline (length weighted, folded to 90 degrees)."""
    ref = None
    sx = sy = 0.0
    for e in edges:
        d = e.verts[1].co - e.verts[0].co
        d -= n * d.dot(n)
        if d.length < 1e-12:
            continue
        if ref is None:
            ref = d.normalized()
        a = math.atan2(n.cross(ref).dot(d), ref.dot(d)) * 4.0
        sx += d.length * math.cos(a)
        sy += d.length * math.sin(a)
    if ref is None:
        ref = n.orthogonal().normalized()
    a = math.atan2(sy, sx) / 4.0
    u = ref * math.cos(a) + n.cross(ref) * math.sin(a)
    return u.normalized()


def _fill_region(bm, faces, g, mode=0):
    """Replace a flat region by a grid (spacing ``g``) laid on its main direction, filled up to the outline
    with triangles that are then joined into quads.  Returns the new faces (or None: left as it was)."""
    import numpy as np
    from mathutils import Vector
    from mathutils.geometry import delaunay_2d_cdt
    fs = set(faces)
    border = [e for f in faces for e in f.edges if not all(lf in fs for lf in e.link_faces)]
    border = list(dict.fromkeys(border))
    if len(border) < 3:
        return None
    n = Vector()
    for f in faces:
        n += f.normal * f.calc_area()
    if n.length < 1e-12:
        return None
    n.normalize()
    u = _direction(border, n)
    v = n.cross(u)
    bverts = list(dict.fromkeys(vv for e in border for vv in e.verts))
    index = {vv: i for i, vv in enumerate(bverts)}
    longest = max(border, key=lambda e: e.calc_length())
    o = longest.verts[0].co.copy()
    co2 = np.array([((vv.co - o).dot(u), (vv.co - o).dot(v)) for vv in bverts])
    cons = [(index[e.verts[0]], index[e.verts[1]]) for e in border]
    segs = co2[np.array(cons)]
    lo, hi = co2.min(0), co2.max(0)
    xs = np.arange(math.floor(lo[0] / g), math.ceil(hi[0] / g) + 1) * g
    ys = np.arange(math.floor(lo[1] / g), math.ceil(hi[1] / g) + 1) * g
    grid = np.stack(np.meshgrid(xs, ys), -1).reshape(-1, 2)
    if len(grid):
        grid = grid[_inside(grid, segs)]
    if len(grid):
        grid = grid[_seg_dist(grid, segs) > 0.45 * g]
    pts = [Vector(p) for p in co2] + [Vector(p) for p in grid]
    try:
        out_co, _oe, out_f, orig_v, _o2, _o3 = delaunay_2d_cdt(pts, cons, [], mode, g * 1e-4, True)
    except Exception:
        return None
    if not out_f:
        return None
    def area2(t):
        (ax, ay), (bx, by_), (cx, cy) = (out_co[i][:] for i in t)
        return abs((bx - ax) * (cy - ay) - (by_ - ay) * (cx - ax))

    # collinear outline points (a long edge split in parts) can give flat slivers: they are no faces
    tris = [t for t in out_f if len(t) == 3 and area2(t) > g * g * 1e-6]
    if not tris:
        return None
    if mode == 2:                                      # (0.24.351 the second try: the triangulation's own inside)
        keep = [True] * len(tris)
    else:
        cen = np.array([[sum(out_co[i][k] for i in t) / 3.0 for k in (0, 1)] for t in tris])
        keep = _inside(cen, segs)
    nb = len(bverts)
    made = {}

    def vert(i):
        if i not in made:
            ids = [j for j in orig_v[i] if j < nb]
            if ids:
                made[i] = bverts[ids[0]]
            else:
                p = out_co[i]
                made[i] = bm.verts.new(o + u * p[0] + v * p[1])
        return made[i]

    keep_tris = [t for t, k in zip(tris, keep) if k]
    if not keep_tris:
        return None
    # 0.24.351 the same area as the region, or the inside test was fooled (a notch's opening filled over: test v02751,
    # 33 mm off the part) - the triangulation's own inside then, else the region is left as it was
    a_old = sum(f.calc_area() for f in faces)
    a_new = 0.5 * sum(area2(t) for t in keep_tris)
    if a_old > 0.0 and abs(a_new - a_old) > 0.01 * a_old:
        return _fill_region(bm, faces, g, mode=2) if mode == 0 else None
    # 0.24.351 every outline edge must be a side of the new triangles - else (a sliver along collinear outline points
    # dropped, two outline points merged) the region would come back with a slit along its border, open through the
    # part (test tret01: 3 open edges a region, 98 in all): such a region keeps its own faces
    pos = {}
    for i in range(len(out_co)):
        for j in orig_v[i]:
            if j < nb:
                pos[j] = i
    sides = set()
    for t in keep_tris:
        for a_, b_ in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            sides.add((min(a_, b_), max(a_, b_)))
    for a_, b_ in cons:
        ia, ib = pos.get(a_), pos.get(b_)
        if ia is None or ib is None:
            return None
        if (min(ia, ib), max(ia, ib)) not in sides:
            # (a border edge split by a grid point on it is fine only if both halves are there - simpler: refuse)
            return None
    before = [[v_ for v_ in f.verts] for f in faces]   # 0.24.351 (put back if the fill would open the part)
    near_e = {e for f in faces for v_ in f.verts for e in v_.link_edges}
    bad0 = {e for e in near_e if len(e.link_faces) not in (0, 2)}
    bmesh.ops.delete(bm, geom=list(faces), context='FACES_ONLY')
    new = []
    for t in keep_tris:
        vs = [vert(i) for i in t]
        if len(set(vs)) < 3:
            continue
        a, b, c = (x.co for x in vs)
        if (b - a).cross(c - a).dot(n) < 0:
            vs.reverse()
        try:
            new.append(bm.faces.new(vs))
        except ValueError:
            pass
    def broken(e):                                         # (a side of 1 or 3+ faces - the old inner edges, now
        return len(e.link_faces) not in (0, 2)             #  wire until tidied below, do not count)
    opened = {e for f in new for e in f.edges if broken(e)} | {e for e in near_e if e.is_valid and broken(e)}
    if opened - bad0:                                      # 0.24.351 the fill opens the part here: as it was
        made_new = [v_ for v_ in made.values() if v_ not in set(bverts)]
        bmesh.ops.delete(bm, geom=new, context='FACES_ONLY')
        back = []
        for vs in before:
            try:
                back.append(bm.faces.new(vs))
            except ValueError:
                pass
        loose_v = [v_ for v_ in made_new if v_.is_valid and not v_.link_faces]
        loose_e = [e for e in bm.edges if not e.link_faces]
        if loose_e:
            bmesh.ops.delete(bm, geom=loose_e, context='EDGES')
        loose_v = [v_ for v_ in loose_v if v_.is_valid]
        if loose_v:
            bmesh.ops.delete(bm, geom=loose_v, context='VERTS')
        bm.normal_update()
        if mode == 0 and back:                         # one more try with the triangulation's own inside test
            return _fill_region(bm, back, g, mode=2)
        return None
    loose_e = [e for e in bm.edges if not e.link_faces]
    if loose_e:
        bmesh.ops.delete(bm, geom=loose_e, context='EDGES')
    for f in new:
        f.normal_update()                                  # join_triangles compares face normals
    res = bmesh.ops.join_triangles(bm, faces=new, angle_face_threshold=math.radians(5.0),
                                   angle_shape_threshold=math.radians(50.0))
    return res.get('faces', new)


CAP_DEG = 175.0       # 0.24.352 Patch: a triangle with a corner wider than this is flat (its points on one line)


def _drop_caps(bm):
    """0.24.352 before the split: a triangle flat as a line (a corner over CAP_DEG - a micro bevel's end; split, it
    gave three quads of no area - tret01: 23, each a "spike" in a wireframe) is taken out, its middle point put into
    the face across its long side.  Returns how many."""
    lim = math.radians(CAP_DEG)
    caps = 0
    skip = set()
    bm.faces.index_update()
    for _r in range(200):                                    # (one at a time: each weld changes the faces round it)
        hit = None
        for f in bm.faces:
            if len(f.loops) != 3 or f.index in skip:
                continue
            wide = max(f.loops, key=lambda lp: lp.calc_angle())
            if wide.calc_angle() > lim:
                hit = (f, wide.vert, wide.link_loop_next.edge)
                break
        if hit is None:
            break
        f, m, e = hit
        if m in e.verts or len(e.link_faces) != 2:
            bm.faces.index_update()
            skip.add(f.index)
            continue
        _ne, nv = bmesh.utils.edge_split(e, e.verts[0], 0.5)
        nv.co = m.co.copy()
        bmesh.ops.weld_verts(bm, targetmap={nv: m})
        bm.faces.index_update()
        caps += 1
    return caps


BAD_DEG = 8.0         # 0.24.352 Patch: a quad with a corner under this (or folded over) gets its points eased


def _bad_faces(bm):
    lim = math.radians(BAD_DEG)
    bad = set()
    for f in bm.faces:
        if f.normal.length < 0.5 or min(lp.calc_angle() for lp in f.loops) < lim:
            bad.add(f)
    for e in bm.edges:
        if len(e.link_faces) == 2:
            a, b = e.link_faces
            if a.normal.dot(b.normal) < -0.5:                # (folded over its neighbour)
                bad.update((a, b))
    return bad


def _ease_bad(bm, bvh, rounds=12):
    """0.24.352 thin or folded quads after the split (tret01: 41 folds, 11 faces of no area - "spikes", a wireframe
    thrown metres out): their points - not those on a hard edge or the open border - are moved to the middle of
    their neighbours and back onto the old surface, a few times; only there, the rest stays as it was.
    Returns (bad faces before, after)."""
    bm.normal_update()
    bad = _bad_faces(bm)
    n0 = len(bad)
    for _r in range(rounds):
        if not bad:
            break
        move = set()
        line = {}
        for f in bad:
            for v in f.verts:
                if v.is_boundary:
                    continue
                he = [e for e in v.link_edges if not e.smooth]
                if len(he) == 2:                            # (on a hard line, not at its corner: along the line only)
                    a_, b_ = (e.other_vert(v) for e in he)
                    d = b_.co - a_.co
                    if d.length > 1e-12 and (v.co - a_.co).cross(d).length / d.length < 1e-3 * d.length:
                        line[v] = (a_, b_)
                    continue
                if he:
                    continue
                move.add(v)
                for e in v.link_edges:                      # (the ring round it too: room to ease into)
                    w = e.other_vert(v)
                    if not w.is_boundary and all(x.smooth for x in w.link_edges):
                        move.add(w)
        if not move and not line:
            break
        new = {}
        for v, (a_, b_) in line.items():                    # (the middle of its two neighbours on the line)
            new[v] = (a_.co + b_.co) * 0.5
        for v in move:
            nb = [e.other_vert(v).co for e in v.link_edges]
            p = sum(nb, v.co * 0.0) / len(nb)
            hit = bvh.find_nearest(p)
            new[v] = hit[0] if hit[0] is not None else p
        for v, p in new.items():
            v.co = p
        bm.normal_update()
        bad = _bad_faces(bm)
    return n0, len(bad)


def _split_quads(bm, bvh):
    """Every n-sided face becomes n quads (corner, edge middles, face middle): all quads, the hard edges
    keep their place (their middles stay on them).  New points go onto the old surface."""
    out = bmesh.new()
    vmap = {v: out.verts.new(v.co) for v in bm.verts}
    emid = {}
    for e in bm.edges:
        p = (e.verts[0].co + e.verts[1].co) * 0.5
        if e.smooth:
            hit = bvh.find_nearest(p)
            if hit[0] is not None:
                p = hit[0]
        emid[e] = (out.verts.new(p), e.smooth)
    hard = set()
    for f in bm.faces:
        c = f.calc_center_median()
        hit = bvh.find_nearest(c)
        cv = out.verts.new(hit[0] if hit[0] is not None else c)
        loops = list(f.loops)
        for i, lp in enumerate(loops):
            prev = loops[i - 1]
            m_next, soft_n = emid[lp.edge]
            m_prev, soft_p = emid[prev.edge]
            corner = vmap[lp.vert]
            try:
                out.faces.new((corner, m_next, cv, m_prev))
            except ValueError:
                continue
            if not soft_n:
                hard.add(frozenset((corner, m_next)))
            if not soft_p:
                hard.add(frozenset((corner, m_prev)))
    for e in out.edges:
        e.smooth = frozenset(e.verts) not in hard
    loose = [v for v in out.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(out, geom=loose, context='VERTS')
    return out


def _close_patch_holes(bm, max_sides=16):
    """0.24.351 the few small holes left open (each a loop of at most ``max_sides`` edges): filled, an even one as
    quads (the Patch result stays all quads), an odd one with one face more."""
    bnd = [e for e in bm.edges if e.is_boundary]
    if not bnd:
        return 0
    new = list(bmesh.ops.holes_fill(bm, edges=bnd, sides=max_sides)['faces'])
    for f in new:
        while f.is_valid and len(f.verts) > 4 and len(f.verts) % 2 == 0:
            vs = [lp.vert for lp in f.loops]
            res = bmesh.ops.connect_verts(bm, verts=[vs[0], vs[3]])
            if not res.get('edges'):
                break
            rest = [g for g in res['edges'][0].link_faces if len(g.verts) > 4]
            if not rest:
                break
            f = rest[0]
    return len(new)


MICRO = 0.08          # 0.24.351 Patch: points closer than this share of the quad size are one point


def _collapse_micro(bm, dist):
    """0.24.352 the edges shorter than ``dist`` merged into one point each, shortest first - but only where no face
    round it turns over (dissolve_degenerate merged them all, and on tret01 two big faces of a curve came out folded
    over: the start of the "spikes").  The point kept is the one on more hard edges (a corner stays a corner).
    Returns how many were merged."""
    from mathutils.geometry import normal as _normal

    def hardness(v):
        return sum(1 for x in v.link_edges if not x.smooth or not x.is_manifold)

    def ok(gone, keep):
        p = keep.co
        for f in gone.link_faces:
            if keep in f.verts:
                continue                                     # (it loses the merged side: it shrinks or goes)
            n0 = f.normal
            if n0.length < 0.5 or f.calc_area() < small:     # (a sliver itself: its way round means nothing)
                continue
            n1 = _normal([p if v == gone else v.co for v in f.verts])
            if n1.length < 0.5 or n1.dot(n0) < 0.5:
                return False
        return True

    n = 0
    small = 0.05 * dist * dist
    bm.normal_update()
    for _r in range(4):
        es = sorted((e for e in bm.edges if e.calc_length() < dist), key=lambda e: e.calc_length())
        done = 0
        for e in es:
            if not e.is_valid or e.calc_length() >= dist:
                continue
            a, b = e.verts
            pairs = ((a, b), (b, a)) if hardness(a) >= hardness(b) else ((b, a), (a, b))
            for keep, gone in pairs:
                if ok(gone, keep):
                    bmesh.ops.pointmerge(bm, verts=[gone, keep], merge_co=keep.co.copy())
                    done += 1
                    break
        n += done
        if not done:
            break
        bm.normal_update()
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=0.0)     # (faces of no area left by the merges)
    bm.normal_update()
    return n


def _folds(bm):
    """How many sides join two faces (of some area) that face opposite ways (one folded over the other)."""
    bm.normal_update()
    n = 0
    for e in bm.edges:
        if len(e.link_faces) == 2:
            a, b = e.link_faces
            if a.normal.dot(b.normal) < -0.95 and a.calc_area() > 0.0 and b.calc_area() > 0.0:
                n += 1
    return n


def _cut_long(bm, groups):
    """The long edges cut in ``k`` parts (``groups``: k -> edges).  0.24.352 subdivide_edges also joins the new points
    across each face; in a very wide triangle (a corner of 150 deg - tret01) that line ran outside it and the face
    came out folded over.  When that happens, the points are only put on the edges instead (the faces stay whole,
    the split makes them quads)."""
    if not groups:
        return False
    before = _folds(bm)
    bm.edges.index_update()
    trial = bm.copy()
    try:
        trial.edges.ensure_lookup_table()
        tg = {k: [trial.edges[e.index] for e in es] for k, es in groups.items()}
        for k, es in tg.items():
            bmesh.ops.subdivide_edges(trial, edges=es, cuts=k, use_grid_fill=False)
        bad = _folds(trial) > before
    finally:
        trial.free()
    if not bad:
        for k, es in groups.items():
            bmesh.ops.subdivide_edges(bm, edges=es, cuts=k, use_grid_fill=False)
        return False
    for k, es in groups.items():
        for e in es:
            start, end = e.verts
            cur = e
            for i in range(k):                               # (k points, evenly: each takes its share of the rest)
                _ne, nv = bmesh.utils.edge_split(cur, start, 1.0 / (k + 1 - i))
                cur = next(x for x in nv.link_edges if end in x.verts)
                start = nv
    return True


def _surface_dev(me, ref):
    """The farthest any point of ``me`` lies from the surface of ``ref``."""
    from mathutils.bvhtree import BVHTree
    if not len(ref.polygons) or not len(me.vertices):
        return 0.0
    bvh = BVHTree.FromPolygons([v.co for v in ref.vertices], [p.vertices for p in ref.polygons])
    return max((bvh.find_nearest(v.co)[0] - v.co).length for v in me.vertices)


def build_patch(me, faces):
    """0.24.48 Patch method: the hard edges cut the part into flat regions; each is filled with an even grid
    lined up with its outline, then split so it is all quads.  The hard edges stay exactly where they were.
    Curved areas (no flat region) keep their own faces, split into quads.
    0.24.351 the micro edges are merged first (MICRO); when that made the result leave the surface somewhere
    (a short edge folded a notch's wall into a face over the notch - test v02751), it is made again without, and the
    closer of the two kept."""
    if MICRO <= 0.0:
        _build_patch(me, faces, 0.0)
        return
    src = me.copy()
    try:
        _build_patch(me, faces, MICRO)
        h = math.sqrt(sum(p.area for p in src.polygons) / max(faces, 1))
        dev = _surface_dev(me, src)
        PATCH_LOG.clear()
        PATCH_LOG.update(micro_dev=dev, h=h)
        if dev > PATCH_DEV * h:
            alt = src.copy()
            try:
                _build_patch(alt, faces, 0.0)
                dev0 = _surface_dev(alt, src)
                PATCH_LOG.update(plain_dev=dev0)
                if dev > max(PATCH_DEV * h, 1.5 * dev0):     # (clearly worse than without: the plain one)
                    PATCH_LOG.update(used='plain')
                    bm = bmesh.new()
                    try:
                        bm.from_mesh(alt)
                        bm.to_mesh(me)
                    finally:
                        bm.free()
                    me.update()
            finally:
                bpy.data.meshes.remove(alt)
    finally:
        bpy.data.meshes.remove(src)


PATCH_LOG = {}
PATCH_DEV = 0.25      # 0.24.351 farther than this share of the quad size from the surface: made again without MICRO


def _build_patch(me, faces, micro):
    from mathutils.bvhtree import BVHTree
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        area = sum(f.calc_area() for f in bm.faces)
        h = math.sqrt(area / max(faces, 1))
        g = 2.0 * h
        # 0.24.351 micro edges (a bevel's rows 0.1 mm apart, faces 0.03 mm wide - test tret01: 232 of 554 faces)
        # merged first: kept exactly they came back as near-zero quads (sparks in a wireframe); the shape moves
        # by at most MICRO x the quad size
        if micro > 0.0:
            PATCH_LOG['merged'] = _collapse_micro(bm, micro * h)
        bvh = BVHTree.FromBMesh(bm)
        groups = {}
        for e in bm.edges:
            k = int(round(e.calc_length() / g)) - 1
            if k >= 1:
                groups.setdefault(min(k, 400), []).append(e)
        _cut_long(bm, groups)
        bm.normal_update()
        for group in _regions(bm, _size(me) * 1e-4):
            if len(group) == 1 and len(group[0].verts) == 3:
                continue
            _fill_region(bm, group, g)
        # 0.24.351 a filled region's points can land on its neighbour's (two points in one place - an open seam
        # through the part, test tret01: 14 small holes): welded before the split
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=g * 1e-3)
        PATCH_LOG['caps'] = _drop_caps(bm)
        out = _split_quads(bm, bvh)
        PATCH_LOG['eased'] = _ease_bad(out, bvh)
        _close_patch_holes(out)
    finally:
        bm.free()
    try:
        bmesh.ops.recalc_face_normals(out, faces=out.faces)
        out.to_mesh(me)
    finally:
        out.free()
    me.update()


def _edge_miss(src_edges, me, h, angle):
    """How much of the source's hard edges got lost, in quad sizes ``h``: the length along them that is further
    than half a quad from every edge of ``me`` sharper than ``angle``."""
    step = h * 0.25
    from mathutils.kdtree import KDTree
    pts = []
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        for e in bm.edges:
            if not e.is_manifold or e.calc_face_angle(0.0) > angle:
                a, b = e.verts[0].co, e.verts[1].co
                k = max(1, int((a - b).length * 8.0 / step))
                pts += [a.lerp(b, i / k) for i in range(k + 1)]
    finally:
        bm.free()
    if not src_edges:
        return 0.0
    if not pts:                                  # 0.24.73 every hard edge gone is all lost, not "nothing lost"
        return sum((a - b).length for a, b in src_edges) / h
    kd = KDTree(len(pts))
    for i, p in enumerate(pts):
        kd.insert(p, i)
    kd.balance()
    lost = 0.0
    for a, b in src_edges:
        k = max(1, int((a - b).length / step))
        part = (a - b).length / (k + 1)
        lost += part * sum(kd.find(a.lerp(b, i / k))[2] > 0.5 * h for i in range(k + 1))
    return lost / h


def _hard_list(me):
    return [(me.vertices[e.vertices[0]].co.copy(), me.vertices[e.vertices[1]].co.copy())
            for e in me.edges if e.use_edge_sharp]


def build_mesh(context, src, st):
    """The quad mesh (object space of ``src``).  Returns (mesh, kept hard edges, edge miss / quad size, note)."""
    me = _baked(context, src)
    notes = []
    kept, open_edges = prepare(me, st.edge_angle, st.keep_marked)     # (repairs cracks, slivers, inside walls)
    if FIXED:
        notes.append(f'Fix Mesh first: {FIXED["open_before"] + FIXED["multi_before"]:,} broken edges -> '
                     f'{FIXED["open_after"] + FIXED["multi_after"]:,}')
    if open_edges > OPEN_OK:                         # (one or two left after the repair: Patch copes, Flow falls back)
        bpy.data.meshes.remove(me)
        raise RuntimeError(f'The part still has {open_edges} open / non-manifold edges after Fix Mesh (a big hole?): '
                           'Fix Mesh with Close All Holes, or use Mesh Tools > Quad Remesh (works on open parts)')
    method = st.method
    if method == 'FLOW':
        try:
            out = _flow(context, src, st, me, kept)
            return out + ('; '.join(notes),)
        except RuntimeError as ex:                   # 0.24.76 QuadriFlow gave up: the Patch method instead
            notes.append(f'{str(ex).splitlines()[0]} - used Patch instead')
            me = _baked(context, src)
            kept, _o = prepare(me, st.edge_angle, st.keep_marked)
            method = 'PATCH'
    if method == 'PATCH':
        build_patch(me, st.faces)
        for name in [a.name for a in me.attributes if a.name.startswith('mch_')]:
            me.attributes.remove(me.attributes[name])
        if st.smooth_shade:
            _shade(me, st.edge_angle)
        return me, kept, 0.0, '; '.join(notes)


def _open_count(me):
    """Edges of ``me`` with one face (holes)."""
    import numpy as np
    n = len(me.edges)
    if not n:
        return 0
    lp = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get('edge_index', lp)
    cnt = np.bincount(lp, minlength=n)              # (0.24.370 bincount: np.add.at took 0.25 s on 214k faces)
    return int((cnt == 1).sum())


def _close_cracks(me, max_sides=16):
    """0.24.350 the few open edges Fix Mesh lets through (a crack of a closed part) closed before QuadriFlow: it
    keeps a boundary as a hole in the quads, and an odd one cannot be filled with quads afterwards."""
    if not _open_count(me):                        # 0.24.370 a closed part (most): no whole-mesh BMesh at all
        return 0
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        bnd = [e for e in bm.edges if e.is_boundary]
        if not bnd:
            return 0
        new = bmesh.ops.holes_fill(bm, edges=bnd, sides=max_sides)['faces']
        if new:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            bm.to_mesh(me)
            me.update()
        return len(new)
    finally:
        bm.free()


def close_small_holes(me, max_sides=12):
    """0.24.350 QuadriFlow keeps a boundary as it finds it: a crack of a closed part that Fix Mesh left (one or two
    edges are allowed through) came back as a small hole in the quads (test: 6 open edges).  Each hole of at most
    ``max_sides`` edges is filled, an even one as quads (a hexagon = two quads), so the part stays all quads and
    closed.  Returns how many holes were filled."""
    if not _open_count(me):                        # 0.24.370 (as _close_cracks: closed - nothing to read)
        return 0
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        bnd = [e for e in bm.edges if e.is_boundary]
        if not bnd:
            return 0
        new = list(bmesh.ops.holes_fill(bm, edges=bnd, sides=max_sides)['faces'])
        if not new:
            return 0
        done = []
        for f in new:
            while f.is_valid and len(f.verts) > 4 and len(f.verts) % 2 == 0:
                vs = [lp.vert for lp in f.loops]
                res = bmesh.ops.connect_verts(bm, verts=[vs[0], vs[3]])
                if not res.get('edges'):
                    break
                e = res['edges'][0]
                rest = [g for g in e.link_faces if len(g.verts) > 4]
                done += [g for g in e.link_faces if len(g.verts) == 4]
                if not rest:
                    break
                f = rest[0]
            if f.is_valid:
                done.append(f)
        faces = [g for g in done if g.is_valid]
        if faces:
            bmesh.ops.recalc_face_normals(bm, faces=list(set(faces) | {g for f_ in faces for e_ in f_.edges
                                                                         for g in e_.link_faces}))
        bm.to_mesh(me)
        me.update()
        return len(new)
    finally:
        bm.free()


FLOW_TIMEOUT = 20.0               # 0.24.140 seconds QuadriFlow may take (plus a second per 400 faces asked) on 5.3+


def _flow(context, src, st, me, kept):
    """QuadriFlow on the prepared mesh ``me`` (freed on an error).  Returns (mesh, kept, miss)."""
    _close_cracks(me)                              # 0.24.350 closed in -> closed (and all quads) out
    src_hard = _hard_list(me)
    import numpy as np
    _ar = np.empty(len(me.polygons), np.float64)
    me.polygons.foreach_get('area', _ar)
    area = float(_ar.sum())
    before = len(me.polygons)
    params = dict(use_mesh_symmetry=False, use_preserve_sharp=kept > 0, use_preserve_boundary=True,
                  preserve_attributes=False, smooth_normals=False, mode='FACES', target_faces=st.faces, seed=0)
    from . import bg_jobs

    def run(src_me, seed):
        """QuadriFlow on a copy of ``src_me`` with ``seed``: the new mesh (``src_me`` kept)."""
        prm = dict(params, seed=seed)
        work = src_me.copy()
        if bg_jobs.guard_quadriflow():
            # 0.24.140 Blender 5.3's QuadriFlow ran forever on a cut part 5.2.3 remeshes in 1 s: in a second Blender
            # with a time limit, so the window never stays frozen
            try:
                out = bg_jobs.run_guarded(work, 'QUADRIFLOW', prm, timeout=FLOW_TIMEOUT + st.faces / 400.0)
            except RuntimeError as ex:
                raise RuntimeError('QuadriFlow: ' + str(ex))
            finally:
                bpy.data.meshes.remove(work)
            return out
        tmp = bpy.data.objects.new('MCH_Quad_tmp', work)
        tmp.matrix_world = src.matrix_world.copy()
        context.scene.collection.objects.link(tmp)
        try:
            with context.temp_override(object=tmp, active_object=tmp, selected_objects=[tmp],
                                       selected_editable_objects=[tmp]):
                bpy.ops.object.quadriflow_remesh(**prm)
        except RuntimeError as ex:
            bpy.data.objects.remove(tmp, do_unlink=True)
            bpy.data.meshes.remove(work)
            raise RuntimeError('QuadriFlow failed: ' + str(ex).strip())
        bpy.data.objects.remove(tmp, do_unlink=True)
        return work

    def holes(m):
        return _open_count(m)

    closed_in = holes(me) == 0
    try:
        best = run(me, 0)
        # 0.24.350 QuadriFlow now and then leaves a small hole in a closed part (where depends on its seed): two more
        # seeds, the result with no hole (else the fewest) kept
        seed = 1
        while closed_in and holes(best) and seed <= 2:
            try:
                other = run(me, seed)
            except RuntimeError:
                break
            if holes(other) < holes(best):
                bpy.data.meshes.remove(best)
                best = other
            else:
                bpy.data.meshes.remove(other)
            seed += 1
    except RuntimeError:
        bpy.data.meshes.remove(me)
        raise
    bpy.data.meshes.remove(me)
    me = best
    polys = me.polygons
    if not polys or (len(polys) == before and any(len(p.vertices) != 4 for p in polys)):
        bpy.data.meshes.remove(me)
        raise RuntimeError('QuadriFlow could not remesh this part (try more Faces or a smaller Edge Angle).')
    for name in [a.name for a in me.attributes if a.name.startswith('mch_')]:
        me.attributes.remove(me.attributes[name])
    close_small_holes(me)                          # 0.24.350 a closed part comes back closed
    if st.smooth_shade:
        _shade(me, st.edge_angle)
    h = math.sqrt(area / max(st.faces, 1))
    miss = _edge_miss(src_hard, me, h, st.edge_angle * 0.6)
    return me, kept, miss


def edge_weights(me, outer=True):
    """Bevel weight 1 on the hard (sharp marked) edges - only the convex ones with ``outer``.  Returns how many."""
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        lay = bm.edges.layers.float.get('bevel_weight_edge') or bm.edges.layers.float.new('bevel_weight_edge')
        n = 0
        for e in bm.edges:
            w = 0.0
            if not e.smooth and e.is_manifold:
                f1, f2 = e.link_faces
                if not outer or (f2.calc_center_median() - f1.calc_center_median()).dot(f1.normal) < 0.0:
                    w = 1.0
            e[lay] = w
            n += w > 0.0
        bm.to_mesh(me)
    finally:
        bm.free()
    me.update()
    return n


def set_bevel(ob, st):
    """Add / update / remove the live Bevel of a quad result (width, segments, profile stay as the user set them)."""
    bev = ob.modifiers.get(BEVEL)
    if not st.bevel:
        if bev is not None:
            ob.modifiers.remove(bev)
        return None
    edge_weights(ob.data, st.bevel_edges == 'OUTER')
    if bev is None:
        bev = ob.modifiers.new(BEVEL, 'BEVEL')
        bev.width = _size(ob.data) * 0.01
        bev.segments = 2                                   # an even count keeps the corners all quads
        bev.profile = 0.5
    bev.limit_method = 'WEIGHT'
    bev.use_clamp_overlap = True
    bev.harden_normals = True
    bev.miter_outer = 'MITER_ARC'
    return bev


def make(context, src, st):
    if src is None or src.type != 'MESH':
        raise RuntimeError('Select a mesh part first.')
    me, kept, miss, note = build_mesh(context, src, st)
    me.name = src.name + '_Quad'
    ob = bpy.data.objects.new(src.name + '_Quad', me)
    for coll in src.users_collection:
        coll.objects.link(ob)
    ob.matrix_world = src.matrix_world.copy()
    for mat in src.data.materials:
        me.materials.append(mat)
    ob[SRC_KEY] = src.name
    ob[SIG_KEY] = _sig(me)
    ob.show_wire = ob.show_all_edges = True           # 0.24.76 the new quads are shown
    set_bevel(ob, st)
    src.hide_set(True)
    for o in context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    context.view_layer.objects.active = ob
    return ob, kept, miss, note


def remake(context, ob, st):
    keep = None
    if edited(ob):
        # 0.24.76 changed since Make Quad (a Cut ...): made again from the copy as it is now, its own Bevel left
        # out (re-made from the original, the cut was gone - "Re-make does nothing"); that changed mesh is kept,
        # hidden, as the new original (a later Re-make with other settings starts from it, the cut still there)
        keep = ob.data
        bev = ob.modifiers.get(BEVEL)
        was = bev.show_viewport if bev is not None else None
        if bev is not None:
            bev.show_viewport = False
        try:
            me, kept, miss, note = build_mesh(context, ob, st)
        finally:
            if bev is not None:
                bev.show_viewport = was
        note = 'made from this mesh as changed (Cut ...), not the original' + (' | ' + note if note else '')
    else:
        src = bpy.data.objects.get(ob.get(SRC_KEY, ''))
        if src is None:
            raise RuntimeError('The original part is gone; cannot re-make.')
        me, kept, miss, note = build_mesh(context, src, st)
    old = ob.data
    name = old.name
    if keep is not None:
        keep.name = ob.name + '_Changed'
    me.name = name
    for mat in old.materials:
        me.materials.append(mat)
    ob.data = me
    if keep is not None:
        src = bpy.data.objects.new(ob.name + '_Changed', keep)
        for coll in ob.users_collection:
            coll.objects.link(src)
        src.matrix_world = ob.matrix_world.copy()
        src.hide_set(True)
        ob[SRC_KEY] = src.name
    elif old.users == 0:
        bpy.data.meshes.remove(old)
    ob[SIG_KEY] = _sig(me)
    ob.show_wire = ob.show_all_edges = True
    set_bevel(ob, st)
    return ob, kept, miss, note


class MCH_OT_quad_make(bpy.types.Operator):
    """All-quad copy of the selected part; the hard edges from cuts / booleans stay as quad lines
    (the original is kept, hidden)"""
    bl_idname = 'mch.quad_remesh'
    bl_label = 'Quad Remesh (keep edges)'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.type == 'MESH'

    def execute(self, context):
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        st = context.scene.mch_quadremesh
        ob = context.active_object
        t = time.time()
        try:
            if is_quad(ob):
                ob, kept, miss, extra = remake(context, ob, st)
            else:
                ob, kept, miss, extra = make(context, ob, st)
        except RuntimeError as ex:
            self.report({'WARNING'}, str(ex))
            return {'CANCELLED'}
        ob[MISS_KEY] = miss
        note = f'{ob.name}: {len(ob.data.polygons)} quads, {kept} hard edges kept ({time.time() - t:.1f} s)'
        if extra:
            note += ' | ' + extra
        if miss > MISS_LIMIT:
            self.report({'WARNING'}, note + '. Some cut edges were not kept (thin slivers): raise Faces '
                                            'or use the Patch method')
        else:
            self.report({'INFO'}, note)
        return {'FINISHED'}


class MCH_OT_quad_apply(bpy.types.Operator):
    """Keep the quad mesh as an ordinary mesh, the Bevel made permanent (the hidden original stays in the file)"""
    bl_idname = 'mch.quad_apply'
    bl_label = 'Apply Quad'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return is_quad(context.active_object)

    def execute(self, context):
        ob = context.active_object
        if ob.modifiers.get(BEVEL) is not None:
            with context.temp_override(object=ob, active_object=ob, selected_objects=[ob],
                                       selected_editable_objects=[ob]):
                bpy.ops.object.modifier_apply(modifier=BEVEL)
        del ob[SRC_KEY]
        for key in (MISS_KEY, SIG_KEY):
            if key in ob:
                del ob[key]
        return {'FINISHED'}


class MCH_OT_quad_show_source(bpy.types.Operator):
    """Show / hide the original part"""
    bl_idname = 'mch.quad_show_source'
    bl_label = 'Show Original'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return is_quad(context.active_object)

    def execute(self, context):
        src = bpy.data.objects.get(context.active_object.get(SRC_KEY, ''))
        if src is not None:
            src.hide_set(not src.hide_get())
        return {'FINISHED'}


def draw(layout, context):
    st = context.scene.mch_quadremesh
    ob = context.active_object
    zb = getattr(context.scene, 'mch_zb', None)
    if zb is not None:                               # 0.24.76 the new engine first (open / broken parts too, faster)
        box = layout.box()
        box.label(text='QUAD REMESH (new engine)', icon='MOD_REMESH')
        r = box.row(align=True)
        r.scale_y = 1.3
        r.operator('mch.mesh_tool', text='Quad Remesh').action = 'QUAD_REMESH'
        r.prop(zb, 'qr_target', text='Target (k)')
        box.row(align=True).prop(zb, 'qr_mode', expand=True)
        from . import mesh_tools
        mesh_tools.qf_options(box, zb, ob)                       # 0.24.281 Hard Edges / Flow / Subdivision
        box.operator('mch.fix_mesh', icon='TOOL_SETTINGS')
    box = layout.box()
    box.label(text='MAKE QUAD (old: QuadriFlow / Patch)', icon='MOD_REMESH')
    box.row(align=True).prop(st, 'method', expand=True)
    col = box.column(align=True)
    col.prop(st, 'faces')
    col.prop(st, 'edge_angle')
    col.prop(st, 'keep_marked')
    col.prop(st, 'smooth_shade')
    row = box.row(align=True)
    row.scale_y = 1.3
    row.operator('mch.quad_remesh', text='Re-make Quad' if is_quad(ob) else 'Make Quad',
                 icon='FILE_REFRESH' if is_quad(ob) else 'MOD_REMESH')
    col = box.column(align=True)
    row = col.row(align=True)
    row.prop(st, 'bevel')
    if st.bevel:
        row.prop(st, 'bevel_edges', expand=True)
        bev = ob.modifiers.get(BEVEL) if is_quad(ob) else None
        if bev is not None:
            col.prop(bev, 'width')
            col.prop(bev, 'segments', text='Segments (even = all quads)')
            col.prop(bev, 'profile', slider=True)
    if is_quad(ob):
        box.label(text=f'{len(ob.data.polygons)} quads')
        if edited(ob):
            box.label(text='Changed since Make Quad: Re-make works from this mesh', icon='INFO')
        if ob.get(MISS_KEY, 0.0) > MISS_LIMIT:
            box.label(text='Some cut edges got lost: raise Faces or use Patch', icon='ERROR')
        row = box.row(align=True)
        row.operator('mch.quad_show_source', icon='HIDE_OFF')
        row.operator('mch.quad_apply', icon='CHECKMARK')
    else:
        box.label(text='Broken parts are repaired first (Fix Mesh). Big meshes take a while', icon='INFO')
    if st.method == 'FLOW':
        box.label(text='Thin slivers from cuts: raise Faces or use Patch', icon='INFO')


CLASSES = (MCH_PG_QuadRemesh, MCH_OT_quad_make, MCH_OT_quad_apply, MCH_OT_quad_show_source)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.mch_quadremesh = bpy.props.PointerProperty(type=MCH_PG_QuadRemesh)


def unregister():
    if hasattr(bpy.types.Scene, 'mch_quadremesh'):
        del bpy.types.Scene.mch_quadremesh
    for c in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(c)
        except RuntimeError:
            pass
