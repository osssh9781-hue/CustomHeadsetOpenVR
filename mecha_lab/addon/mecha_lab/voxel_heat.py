"""0.24.366 Voxel Heat weights (user: "리깅 관련된 부분에서 확실하게 개선"; research: Blender's automatic weights fail on
meshes made of separate pieces, open / non-manifold meshes and kitbashed parts).

Surface Heat Diffuse Skinning (Mingfen Wang, MIT licence - tools_dev/native/shd/LICENSE;
github.com/meshonline/Surface-Heat-Diffuse-Skinning): the mesh is voxelised, the bones' heat diffused through the
voxels from the surface, each point weighted by the heat that reaches it - it does not need a closed or connected
mesh.  Built from its own C++ (tools_dev/native/build_shd.sh) into ``bin/shd_linux_x64`` / ``bin/shd_win_x64.exe`` and
run as a separate program with its text files (as the original add-on does).
"""
import os
import platform
import stat
import subprocess
import tempfile

import bpy
import numpy as np

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bin')
SHARPNESS = {'SOFT': '1', 'NORMAL': '2', 'SHARP': '3', 'SHARPEST': '4'}


def tool_path():
    sysname = platform.system()
    if sysname == 'Windows':
        p = os.path.join(BIN, 'shd_win_x64.exe')
    elif sysname == 'Linux':
        p = os.path.join(BIN, 'shd_linux_x64')
    else:
        return None
    if not os.path.isfile(p):
        return None
    if sysname != 'Windows':
        try:                                         # (a zip unpacked can lose the run bit)
            mode = os.stat(p).st_mode
            if not mode & stat.S_IXUSR:
                os.chmod(p, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        except OSError:
            pass
    return p


def available():
    return tool_path() is not None


def _write_mesh(path, mesh):
    me = mesh.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get('co', co)
    W = np.array(mesh.matrix_world)
    P = co.reshape(-1, 3) @ W[:3, :3].T + W[:3, 3]
    tot = np.empty(len(me.polygons), np.int64)
    me.polygons.foreach_get('loop_total', tot)
    cv = np.empty(len(me.loops), np.int64)
    me.loops.foreach_get('vertex_index', cv)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('# surface heat diffuse mesh export.\n')
        f.writelines(f'v,{x!r},{y!r},{z!r}\n' for x, y, z in P.tolist())
        i = 0
        for t in tot.tolist():
            f.write('f,' + ','.join(str(v) for v in cv[i:i + t].tolist()) + '\n')
            i += t


def _write_bones(path, arm):
    M = arm.matrix_world
    names = []
    with open(path, 'w', encoding='utf-8') as f:
        f.write('# surface heat diffuse bone export.\n')
        for b in arm.data.bones:
            if not b.use_deform:
                continue
            h, t = M @ b.head_local, M @ b.tail_local
            names.append(b.name)
            f.write(f'b,{b.name.replace(",", chr(92) + ";")},{h[0]!r},{h[1]!r},{h[2]!r},{t[0]!r},{t[1]!r},{t[2]!r}\n')
    return names


def weights(mesh, arm, resolution=128, loops=5, samples=64, influence=8, falloff=0.2, sharpness='SHARP',
            solidify=False, timeout=600):
    """{bone name: (point indices, weights)} for ``mesh`` from ``arm``'s deform bones.  Raises RuntimeError."""
    exe = tool_path()
    if exe is None:
        raise RuntimeError('Voxel Heat is not built for this system')
    with tempfile.TemporaryDirectory(prefix='mch_shd_') as d:
        _write_mesh(os.path.join(d, 'm.txt'), mesh)
        names = _write_bones(os.path.join(d, 'b.txt'), arm)
        if not names:
            raise RuntimeError('The rig has no deform bones')
        args = [exe, 'm.txt', 'b.txt', 'w.txt', str(int(resolution)), str(int(loops)), str(int(samples)),
                str(int(influence)), str(float(falloff)), SHARPNESS.get(sharpness, '3'), 'y' if solidify else 'n']
        kw = {}
        if platform.system() == 'Windows':
            kw['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        try:
            subprocess.run(args, cwd=d, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout,
                           check=False, **kw)
        except (OSError, subprocess.SubprocessError) as ex:
            raise RuntimeError(f'Voxel Heat could not run: {ex}')
        wp = os.path.join(d, 'w.txt')
        if not os.path.isfile(wp):
            raise RuntimeError('Voxel Heat gave no weights')
        bones, out = [], {}
        with open(wp, encoding='utf-8') as f:
            for line in f:
                tok = line.rstrip('\r\n').split(',')
                if tok[0] == 'b':
                    bones.append(','.join(tok[1:]).replace('\\;', ','))
                elif tok[0] == 'w' and len(tok) >= 4:
                    rec = out.setdefault(bones[int(tok[2])], ([], []))
                    rec[0].append(int(tok[1]))
                    rec[1].append(float(tok[3]))
    return {k: (np.array(v[0], np.int64), np.array(v[1], float)) for k, v in out.items()}


def bind(context, mesh, arm, **kw):
    """``mesh`` weighted to ``arm`` with Voxel Heat and an Armature modifier on it (parented to the rig, kept where
    it is).  Returns the number of points weighted."""
    from . import rigging as rg
    W = weights(mesh, arm, **kw)
    deform = [b.name for b in arm.data.bones if b.use_deform]
    for m in [m for m in mesh.modifiers if m.type == 'ARMATURE']:
        mesh.modifiers.remove(m)
    for vg in [vg for vg in mesh.vertex_groups if vg.name in deform]:
        mesh.vertex_groups.remove(vg)
    for name in deform:
        idx, w = W.get(name, (np.zeros(0, np.int64), np.zeros(0)))
        vg = mesh.vertex_groups.new(name=name)
        rg._add_grouped(vg, idx, w)
    mw = mesh.matrix_world.copy()
    mesh.parent = arm
    mesh.matrix_parent_inverse = arm.matrix_world.inverted()
    mesh.matrix_world = mw
    m = mesh.modifiers.new('Armature', 'ARMATURE')
    m.object = arm
    done = np.zeros(len(mesh.data.vertices), bool)
    for idx, _w in W.values():
        done[idx[idx < len(done)]] = True
    miss = ~done
    if miss.any():                                   # (anything the heat did not reach: the nearest bones)
        rg.nearest_weights(context, mesh, arm, only=miss)
    return int(done.sum())
