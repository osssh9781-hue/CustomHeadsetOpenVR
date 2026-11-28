"""0.24.366 Auto UV for the bake (user: "uv도 블렌더 아니어도 되고 오픈소스들 가져와도 되니까 최대한 빠르고 퀄 좋게"):
xatlas (Jonathan Young, MIT; github.com/jpcy/xatlas - the atlas maker Godot and others use) built into
``bin/mxatlas_*`` (source: tools_dev/native/xatlas, build_xatlas.sh).

Smart UV Project cuts by one angle and packs islands by their boxes; xatlas grows charts by cost (normal deviation,
roundness, straight borders, normal seams - hard edges become seams), flattens each with LSCM / planar / ortho,
and packs the charts by their real shape with rotation - more of the texture used, fewer and better-shaped islands,
seams on the hard edges (where a normal map needs them).  Without the library: Smart UV Project, as before.
"""
import ctypes
import os
import platform
import sys
import time

import numpy as np

_L = [None]
_FP = ctypes.POINTER(ctypes.c_float)
_IP = ctypes.POINTER(ctypes.c_int)
_UP = ctypes.POINTER(ctypes.c_ubyte)


def _name():
    if platform.machine().lower() not in {'amd64', 'x86_64', 'x64'}:
        return ''
    if sys.platform == 'win32':
        return 'mxatlas_win_x64.dll'
    if sys.platform.startswith('linux'):
        return 'mxatlas_linux_x64.so'
    return ''


def lib():
    if _L[0] is None:
        _L[0] = False
        n = _name()
        src = os.path.join(os.path.dirname(__file__), 'bin', n) if n else ''
        if src and os.path.isfile(src):
            try:
                from . import fast_decimate as fd
                L = ctypes.CDLL(_load(src, fd))
                L.mxatlas_version.restype = ctypes.c_int
                L.mxatlas_run.restype = ctypes.c_int
                L.mxatlas_run.argtypes = [ctypes.c_int, _FP, ctypes.c_int, _UP, _IP, _IP, ctypes.c_int, ctypes.c_int,
                                          ctypes.c_int, ctypes.c_float, ctypes.c_int, _FP, _IP, _IP, _IP]
                if L.mxatlas_version() >= 1:
                    _L[0] = L
            except (OSError, AttributeError) as ex:
                print('[Mecha Lab] xatlas not loaded:', ex)
    return _L[0] or None


def _load(src, fd):
    """Windows: a copy in the user folder (a loaded DLL is locked - the add-on can still be updated)."""
    if sys.platform != 'win32':
        return src
    import shutil
    import bpy
    try:
        d = bpy.utils.extension_path_user(__package__, path='bin', create=True)
    except (AttributeError, ValueError, TypeError, OSError):
        return src
    st = os.stat(src)
    dst = os.path.join(d, f'mxatlas_{st.st_size}_{int(st.st_mtime)}.dll')
    if not os.path.isfile(dst):
        tmp = dst + '.tmp'
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
    return dst


def available():
    return lib() is not None


def unwrap(me, res=2048, padding=None, quality=1, layer=None):
    """New UVs for mesh ``me`` by xatlas into UV layer ``layer`` (made / made active).  ``quality`` 1 (fast) or 2
    (more chart-growing passes).  The charts are made from the mesh's triangles (xatlas's own polygon input breaks:
    overlapping charts, measured); each corner of a polygon takes its triangle's uv - a polygon whose triangles
    landed in different charts is split into its triangles first (``split`` in the result).  Returns
    (charts, seconds, split polygons) or None when the library is missing / failed (the caller unwraps another
    way)."""
    L = lib()
    if L is None or not len(me.polygons):
        return None
    t0 = time.perf_counter()
    for _round in range(2):
        out = _run(L, me, res, padding, quality)
        if out is None:
            return None
        uvt, lt, tp, nc = out
        # each loop's uv from every triangle corner on it: they must agree
        flat = lt.ravel()
        order = np.argsort(flat, kind='stable')
        fl = flat[order]
        u = uvt.reshape(-1, 2)[order]
        first = np.r_[True, fl[1:] != fl[:-1]]
        grp = np.cumsum(first) - 1
        ref = u[first][grp]
        bad_loops = np.unique(fl[np.abs(u - ref).max(axis=1) > 1e-6])
        if not len(bad_loops) or _round == 1:
            break
        # polygons whose triangles fell in different charts: split into their triangles, then again
        li = np.empty(len(me.loops), np.int64)
        pol = np.repeat(np.arange(len(me.polygons)), [p.loop_total for p in me.polygons])
        bad_polys = np.unique(pol[bad_loops])
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        bmesh.ops.triangulate(bm, faces=[bm.faces[i] for i in bad_polys.tolist()], quad_method='BEAUTY',
                              ngon_method='BEAUTY')
        bm.to_mesh(me)
        bm.free()
        split = len(bad_polys)
    else:
        split = 0
    split = locals().get('split', 0)
    uv = np.zeros((len(me.loops), 2), np.float32)
    uv[lt.ravel()] = uvt.reshape(-1, 2)
    name = layer or 'UVMap'
    lay = me.uv_layers.get(name) or me.uv_layers.new(name=name)
    lay.data.foreach_set('uv', uv.ravel())
    me.uv_layers.active = lay
    try:
        lay.active_render = True
    except AttributeError:
        pass
    return nc, time.perf_counter() - t0, split


def _run(L, me, res, padding, quality):
    me.calc_loop_triangles()
    nv, nt = len(me.vertices), len(me.loop_triangles)
    V = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get('co', V)
    V3 = V.reshape(-1, 3)                            # (xatlas drops faces under a fixed area: the part scaled to
    lo_, hi_ = V3.min(0), V3.max(0)                  #  about 100 units first - the uvs do not depend on the scale)
    V = np.ascontiguousarray(((V3 - lo_) * (100.0 / max(float((hi_ - lo_).max()), 1e-12))).ravel(), np.float32)
    tv = np.empty(nt * 3, np.int32)
    me.loop_triangles.foreach_get('vertices', tv)
    lt = np.empty(nt * 3, np.int32)
    me.loop_triangles.foreach_get('loops', lt)
    tp = np.empty(nt, np.int32)
    me.loop_triangles.foreach_get('polygon_index', tp)
    mat = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get('material_index', mat)
    mat = np.ascontiguousarray(mat[tp], np.int32)
    fvc = np.full(nt, 3, np.uint8)
    uvt = np.zeros(nt * 3 * 2, np.float32)
    w, h, nc = ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
    pad = int(padding if padding is not None else max(2, round(int(res) / 256)))
    rc = L.mxatlas_run(nv, V.ctypes.data_as(_FP), nt, fvc.ctypes.data_as(_UP), tv.ctypes.data_as(_IP),
                       mat.ctypes.data_as(_IP), int(res), pad, 2 if int(quality) >= 2 else 1, 0.0, 0,
                       uvt.ctypes.data_as(_FP), ctypes.byref(w), ctypes.byref(h), ctypes.byref(nc))
    if rc != 0:
        print(f'[Mecha Lab] xatlas failed ({rc})')
        return None
    return uvt.reshape(nt, 3, 2), lt.reshape(nt, 3), tp, nc.value


def score(me, layer=None):
    """How well the UVs use the texture: covered share x exp(-area distortion) (0 = none)."""
    st = stats(me, layer, islands=False)
    if st is None:
        return 0.0
    return st[0] * float(np.exp(-st[1]))


def stats(me, layer=None, islands=True):
    """(share of the 0..1 square the UV faces cover, mean area distortion |log(uv area share / 3D area share)|,
    number of islands) - to compare unwraps."""
    import bmesh
    lay = me.uv_layers.get(layer) if layer else me.uv_layers.active
    if lay is None:
        return None
    uv = np.empty(len(me.loops) * 2, np.float32)
    lay.data.foreach_get('uv', uv)
    uv = uv.reshape(-1, 2)
    me.calc_loop_triangles()
    lt = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get('loops', lt)
    lt = lt.reshape(-1, 3)
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    lv = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get('vertex_index', lv)
    a, b, c = uv[lt[:, 0]], uv[lt[:, 1]], uv[lt[:, 2]]
    auv = 0.5 * np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1]))
    p, q, r = co[lv[lt[:, 0]]], co[lv[lt[:, 1]]], co[lv[lt[:, 2]]]
    a3 = 0.5 * np.linalg.norm(np.cross(q - p, r - p), axis=1)
    ok = (a3 > 0) & (auv > 0)
    cover = float(auv.sum())
    dist = float(np.mean(np.abs(np.log((auv[ok] / auv[ok].sum()) / (a3[ok] / a3[ok].sum()))))) if ok.any() else 0.0
    if not islands:
        return cover, dist, 0
    # islands: corners joined across edges where the uvs agree
    bm = bmesh.new()
    bm.from_mesh(me)
    ul = bm.loops.layers.uv.get(lay.name)
    seen = set()
    isl = 0
    for f in bm.faces:
        if f.index in seen:
            continue
        isl += 1
        st = [f]
        seen.add(f.index)
        while st:
            g = st.pop()
            for l_ in g.loops:
                e = l_.edge
                for o in e.link_faces:
                    if o.index in seen or o is g:
                        continue
                    # shared edge: same uvs on both sides?
                    ol = next((x for x in o.loops if x.vert == l_.vert), None)
                    if ol is not None and (ol[ul].uv - l_[ul].uv).length < 1e-6:
                        seen.add(o.index)
                        st.append(o)
    bm.free()
    return cover, dist, isl
