"""0.24.366 Rig > Make Rigify Rig (user: "리깅 확실하게 개선"; research: Rigify - bundled with Blender, GPL - gives
IK/FK switching, foot roll, stretch, tweak controls): a Human rig made by the Rig tool (its joints found on the body)
handed to Rigify - its Basic Human metarig placed on our joints, Rigify's own generate, the mesh bound to the new rig.
Our rig stays (Auto Animation and the Unreal export work on ours, not on the Rigify rig); the Rigify one is beside it.
"""
import bpy
import numpy as np
from mathutils import Vector


def ensure_rigify():
    """Rigify registered (turned on if it was off).  Returns (module or None, whether we turned it on)."""
    import addon_utils
    import importlib
    turned_on = False
    if not hasattr(bpy.types.Armature, 'rigify_colors'):
        try:
            addon_utils.enable('rigify', default_set=True)
            turned_on = True
        except Exception:                            # noqa: BLE001
            return None, False
    if not hasattr(bpy.types.Armature, 'rigify_colors'):
        return None, turned_on
    try:
        return importlib.import_module('rigify'), turned_on
    except ImportError:
        return None, turned_on


def restore_rigify(turned_on):
    """Rigify back off when we turned it on (the user's add-ons as they were; the made rig keeps working - its
    controls panel is the rig's own script)."""
    if not turned_on:
        return
    import addon_utils
    try:
        addon_utils.disable('rigify', default_set=True)
    except Exception:                                # noqa: BLE001
        pass


def _p(arm, name, end='head'):
    b = arm.data.bones.get(name)
    if b is None:
        return None
    return arm.matrix_world @ (b.head_local if end == 'head' else b.tail_local)


def placement(arm):
    """{metarig bone: (head, tail)} from our Human rig ``arm`` (world points)."""
    P = {}
    hip, sp, ch, nk, hd = (_p(arm, n) for n in ('hips', 'spine', 'chest', 'neck', 'head'))
    top = _p(arm, 'head', 'tail')
    if None in (hip, sp, ch, nk, hd, top):
        raise RuntimeError('Make Rigify Rig needs a Human rig made by the Rig tool (hips, spine, chest, neck, head)')
    mid_sp = sp.lerp(ch, 0.5)
    mid_nk = nk.lerp(hd, 0.5)
    chain = [('spine', hip, sp), ('spine.001', sp, mid_sp), ('spine.002', mid_sp, ch), ('spine.003', ch, nk),
             ('spine.004', nk, mid_nk), ('spine.005', mid_nk, hd), ('spine.006', hd, top)]
    for n, a, b in chain:
        P[n] = (a, b)
    for s in ('L', 'R'):
        sx = 1.0 if s == 'L' else -1.0
        need = [f'{k}.{s}' for k in ('shoulder', 'upper_arm', 'forearm', 'hand', 'thigh', 'shin', 'foot')]
        if any(arm.data.bones.get(n) is None for n in need):
            raise RuntimeError(f'Make Rigify Rig: the {s} arm / leg bones are missing')
        for k in ('shoulder', 'upper_arm', 'forearm', 'hand', 'thigh', 'shin'):
            P[f'{k}.{s}'] = (_p(arm, f'{k}.{s}'), _p(arm, f'{k}.{s}', 'tail'))
        fh, ft = _p(arm, f'foot.{s}'), _p(arm, f'foot.{s}', 'tail')
        ball = fh.lerp(ft, 0.65)
        P[f'foot.{s}'] = (fh, ball)
        P[f'toe.{s}'] = (ball, ft)
        heel = Vector((fh.x, fh.y + 0.25 * (fh - ft).length, ft.z))
        w = 0.35 * (ft - fh).length
        P[f'heel.02.{s}'] = (heel + Vector((-sx * 0.5 * w, 0, 0)), heel + Vector((sx * 0.5 * w, 0, 0)))
        th = P[f'thigh.{s}'][0]
        P[f'pelvis.{s}'] = (hip, Vector((th.x, hip.y - 0.1 * (top - hip).length, hip.z + 0.5 * (ch.z - hip.z))))
        sh = P[f'upper_arm.{s}'][0]
        front = Vector((0.6 * sh.x, ch.y - 0.12 * (top - hip).length, ch.z + 0.35 * (nk.z - ch.z)))
        P[f'breast.{s}'] = (Vector((front.x, ch.y, front.z)), front)
    return P


def make(context, arm, mesh=None, bind=True):
    """The Rigify rig for our Human rig ``arm`` (and ``mesh`` bound to it).  Returns the new rig object."""
    P = placement(arm)
    rigify, turned_on = ensure_rigify()
    if rigify is None:
        restore_rigify(turned_on)
        raise RuntimeError('Rigify (bundled with Blender) could not be turned on')
    try:
        return _make(context, arm, mesh, bind, P)
    finally:
        restore_rigify(turned_on)


def _make(context, arm, mesh, bind, P):
    from rigify.metarigs.Basic import basic_human
    from rigify import generate
    scene = context.scene
    keep_active = context.view_layer.objects.active
    keep_sel = list(context.selected_objects)
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    meta = bpy.data.objects.new(arm.name + '_metarig', bpy.data.armatures.new(arm.name + '_metarig'))
    scene.collection.objects.link(meta)
    for o in list(context.selected_objects):
        o.select_set(False)
    meta.select_set(True)
    context.view_layer.objects.active = meta
    with context.temp_override(active_object=meta, object=meta, selected_objects=[meta],
                               selected_editable_objects=[meta]):
        basic_human.create(meta)
        bpy.ops.object.mode_set(mode='EDIT')
        eb = meta.data.edit_bones
        Mi = meta.matrix_world.inverted()
        for n, (h, t) in P.items():                  # (the parents first: a child's head moves its parent's tail)
            b = eb.get(n)
            if b is None:
                continue
            b.head = Mi @ h
            b.tail = Mi @ t
        for n, (h, t) in P.items():                  # (again: what a connected child moved, put back)
            b = eb.get(n)
            if b is not None:
                b.head = Mi @ h
                b.tail = Mi @ t
        bpy.ops.object.mode_set(mode='OBJECT')
    meta.data.rigify_rig_basename = arm.name + '_Rigify'
    context.view_layer.objects.active = meta          # (Rigify makes its rig the active object itself)
    generate.generate_rig(context, meta)
    rig = meta.data.rigify_target_rig if hasattr(meta.data, 'rigify_target_rig') else None
    if rig is None:
        rig = bpy.data.objects.get(arm.name + '_Rigify')
    meta.hide_set(True)
    meta.hide_render = True
    if rig is not None and mesh is not None and bind:
        from . import rigging as rg
        rg.bind_auto(context, mesh, rig)
    for o in list(context.selected_objects):
        o.select_set(False)
    for o in keep_sel:
        try:
            o.select_set(True)
        except (ReferenceError, RuntimeError):
            pass
    if rig is not None:
        rig.select_set(True)
        context.view_layer.objects.active = rig
    else:
        context.view_layer.objects.active = keep_active
    return rig
