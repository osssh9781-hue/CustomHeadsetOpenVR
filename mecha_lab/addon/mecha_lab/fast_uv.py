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
    """New UVs for mesh ``me`` by xatlas into UV layer ``layer`` (made / made active).  ``quality`` 1 (fast) .. 3
    (more chart-growing passes, brute-force packing).  Returns (charts, seconds) or None when the library is
    missing / failed (the caller unwraps another way)."""
    L = lib()
    if L is None or not len(me.polygons):
        return None
    t0 = time.perf_counter()
    nv, nf = len(me.vertices), len(me.polygons)
    V = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get('co', V)
    fvc = np.empty(nf, np.int32)
    me.polygons.foreach_get('loop_total', fvc)
    if fvc.max() > 255:
        return None
    idx = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get('vertex_index', idx)
    mat = np.empty(nf, np.int32)
    me.polygons.foreach_get('material_index', mat)
    fvc8 = np.ascontiguousarray(fvc, np.uint8)
    uv = np.zeros(len(me.loops) * 2, np.float32)
    w, h, nc = ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
    pad = int(padding if padding is not None else max(2, round(int(res) / 256)))
    rc = L.mxatlas_run(nv, V.ctypes.data_as(_FP), nf, fvc8.ctypes.data_as(_UP), idx.ctypes.data_as(_IP),
                       mat.ctypes.data_as(_IP), int(res), pad, {1: 1, 2: 2, 3: 4}.get(int(quality), 1), 0.0,
                       1 if int(quality) >= 3 else 0, uv.ctypes.data_as(_FP), ctypes.byref(w), ctypes.byref(h),
                       ctypes.byref(nc))
    if rc != 0:
        print(f'[Mecha Lab] xatlas failed ({rc})')
        return None
    name = layer or 'UVMap'
    lay = me.uv_layers.get(name) or me.uv_layers.new(name=name)
    lay.data.foreach_set('uv', uv)
    me.uv_layers.active = lay
    try:
        lay.active_render = True
    except AttributeError:
        pass
    return nc.value, time.perf_counter() - t0


def stats(me, layer=None):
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
