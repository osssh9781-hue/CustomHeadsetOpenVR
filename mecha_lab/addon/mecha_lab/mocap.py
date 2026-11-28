"""0.24.366 (user: "프로시절 애니메이션 관련해서도 기존 엔진 가져올 수 있거나 소스 가져올 수 있는 거 없나", research: motion
capture / motion matching data - LaFAN1, CMU, Mixamo BVH - and AI auto-riggers - UniRig, Puppeteer - run outside
Blender):

* Apply Motion (BVH): a motion capture file on a Human rig made by the Rig tool - its joints matched by name (Mixamo /
  LaFAN / CMU / Unreal names), each bone turned as the source bone turns from its own rest pose, the hips moved by the
  legs' length ratio, the IK targets keyed where the hands and feet end up - one action, as Auto Animation's.
* Import Rig + Weights: an armature with skin weights made elsewhere (an AI auto-rigger's FBX / GLB of this mesh): the
  weights moved onto this mesh (nearest face, interpolated) and the mesh bound to that armature.
"""
import os

import bpy
from mathutils import Matrix

SIDE = {'L': ('left', 'l'), 'R': ('right', 'r')}
# (our bone: names a source joint may have, lower case, no namespace; {s} = left / right, {c} = l / r)
NAMES = {
    'hips': ['hips', 'pelvis', 'hip'],
    'spine': ['spine', 'spine01', 'spine_01', 'lowerback', 'abdomen', 'spine1'],
    'chest': ['spine2', 'spine02', 'spine_02', 'spine03', 'spine_03', 'chest', 'upperback', 'thorax', 'spine1'],
    'neck': ['neck', 'neck1', 'neck_01', 'lowerneck'],
    'head': ['head'],
    'shoulder': ['{s}shoulder', '{s}collar', '{c}clavicle', 'clavicle_{c}', '{c}collar', '{c}shoulder'],
    'upper_arm': ['{s}arm', '{s}upperarm', 'upperarm_{c}', '{c}shldr', '{c}humerus', '{c}uparm'],
    'forearm': ['{s}forearm', '{s}lowerarm', 'lowerarm_{c}', '{c}forearm', '{c}radius', '{c}lowarm'],
    'hand': ['{s}hand', 'hand_{c}', '{c}hand', '{c}wrist'],
    'thigh': ['{s}upleg', '{s}upperleg', 'thigh_{c}', '{c}thigh', '{c}femur', '{c}upleg'],
    'shin': ['{s}leg', '{s}lowerleg', 'calf_{c}', '{c}shin', '{c}tibia', '{c}lowleg'],
    'foot': ['{s}foot', 'foot_{c}', '{c}foot'],
}
ORDER = ['hips', 'spine', 'chest', 'neck', 'head', 'shoulder.L', 'shoulder.R', 'upper_arm.L', 'upper_arm.R',
         'forearm.L', 'forearm.R', 'hand.L', 'hand.R', 'thigh.L', 'thigh.R', 'shin.L', 'shin.R', 'foot.L', 'foot.R']


def _plain(name):
    n = name.split(':')[-1].split('|')[-1].lower()
    for pre in ('mixamorig', 'bip01', 'bip001', 'def-', 'def_'):
        if n.startswith(pre):
            n = n[len(pre):].lstrip('_ ')
    return n.replace(' ', '').replace('.', '_')


def match(src_names):
    """{our bone: source bone} for the joints found."""
    plain = {}
    for n in src_names:
        plain.setdefault(_plain(n), n)
    out = {}
    used = set()
    for ours in ORDER:
        base, _, side = ours.partition('.')
        pats = NAMES[base]
        cands = []
        for p in pats:
            if side:
                s, c = SIDE[side]
                cands.append(p.format(s=s, c=c))
            else:
                cands.append(p)
        for c in cands:
            src = plain.get(c)
            if src is not None and src not in used:
                out[ours] = src
                used.add(src)
                break
    return out


def _world_rot(ob, pb):
    return (ob.matrix_world @ pb.matrix).to_3x3().normalized()


def _rest_rot(ob, bone):
    return (ob.matrix_world @ bone.matrix_local).to_3x3().normalized()


def apply_bvh(context, arm, path, scale_to_legs=True):
    """The BVH file's motion on our Human rig ``arm``.  Returns (action, info)."""
    from . import locomotion as lo
    if arm.get('mch_rig') != 'BODY':
        raise RuntimeError('Apply Motion works on a Human rig made by the Rig tool')
    scene = context.scene
    before = set(bpy.data.objects)
    keep_active = context.view_layer.objects.active
    bpy.ops.import_anim.bvh(filepath=path, rotate_mode='NATIVE', axis_forward='-Z', axis_up='Y',
                            update_scene_fps=False, update_scene_duration=False)
    new = [o for o in bpy.data.objects if o not in before]
    src = next((o for o in new if o.type == 'ARMATURE'), None)
    if src is None:
        raise RuntimeError('No skeleton in that file')
    try:
        return _retarget(context, arm, src, os.path.splitext(os.path.basename(path))[0], scale_to_legs)
    finally:
        for o in new:
            act = o.animation_data.action if o.animation_data else None
            bpy.data.objects.remove(o)
            if act is not None and act.users == 0:
                bpy.data.actions.remove(act)
        context.view_layer.objects.active = keep_active


def _frame3(left, up):
    x = left.normalized()
    z = (up - x * up.dot(x)).normalized()
    y = z.cross(x)
    return Matrix((x, y, z)).transposed()


def _facing(src, pairs, arm):
    """The turn taking the source skeleton's rest frame (its left-to-right and its up) onto our rig's."""
    def frame(ob, l, r, lo, hi):
        M = ob.matrix_world
        b = ob.data.bones
        left = (M @ b[l].head_local) - (M @ b[r].head_local)
        up = (M @ b[hi].head_local) - (M @ b[lo].head_local)
        return _frame3(left, up)
    top_s = pairs.get('neck') or pairs.get('chest') or pairs.get('spine')
    top_t = 'neck' if 'neck' in pairs else 'chest' if 'chest' in pairs else 'spine'
    if top_s is None:
        return Matrix.Identity(3)
    Fs = frame(src, pairs['thigh.L'], pairs['thigh.R'], pairs['hips'], top_s)
    Ft = frame(arm, 'thigh.L', 'thigh.R', 'hips', top_t)
    return Ft @ Fs.inverted()


def _retarget(context, arm, src, label, scale_to_legs):
    from . import locomotion as lo
    scene = context.scene
    pairs = match([b.name for b in src.data.bones])
    need = {'hips', 'thigh.L', 'thigh.R', 'shin.L', 'shin.R'}
    if not need <= set(pairs):
        raise RuntimeError(f'Could not match the hips and legs by name (found: {", ".join(sorted(pairs)) or "none"})')
    pairs = {k: v for k, v in pairs.items() if k in arm.pose.bones}
    act_src = src.animation_data.action if src.animation_data else None
    if act_src is None:
        raise RuntimeError('That file has no motion')
    f0, f1 = (int(round(x)) for x in act_src.frame_range)
    # the legs' length ratio (for the hips' travel)
    def leg(ob, th, sh):
        b1, b2 = ob.data.bones[th], ob.data.bones[sh]
        M = ob.matrix_world
        return ((M @ b1.head_local) - (M @ b2.head_local)).length + ((M @ b2.head_local) - (M @ b2.tail_local)).length
    k = 1.0
    if scale_to_legs:
        ls = leg(src, pairs['thigh.L'], pairs['shin.L'])
        lt = leg(arm, 'thigh.L', 'shin.L')
        k = lt / ls if ls > 1e-9 else 1.0
    # constraints that would fight the posed bones (IK / its Copy Rotation): off while keying
    muted = []
    for pb in arm.pose.bones:
        for c in pb.constraints:
            if c.type in {'IK', 'COPY_ROTATION'} and not c.mute:
                c.mute = True
                muted.append(c)
    name = f'{arm.name}_{label}'
    old = bpy.data.actions.get(name)
    if old is not None:
        bpy.data.actions.remove(old)
    if arm.animation_data is None:
        arm.animation_data_create()
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data.action = act
    for pb in arm.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.scale = (1, 1, 1)
    context.view_layer.update()
    # the rest frames: where each bone's turn is measured from
    src_rest = {o: _rest_rot(src, src.data.bones[s]) for o, s in pairs.items()}
    tgt_rest = {o: _rest_rot(arm, arm.data.bones[o]) for o in pairs}
    hips_src_rest = src.matrix_world @ src.data.bones[pairs['hips']].head_local
    hips_tgt_rest = arm.matrix_world @ arm.data.bones['hips'].head_local
    A = _facing(src, pairs, arm)                     # (the source turned to face as our rig does)
    Ai = A.inverted()
    Wi = arm.matrix_world.inverted()
    iks = [n for n in ('foot.L_ik', 'foot.R_ik', 'hand.L_ik', 'hand.R_ik') if n in arm.pose.bones]
    keep_frame = scene.frame_current
    start = scene.frame_start
    levels = [['hips'], ['spine'], ['chest'], ['neck', 'shoulder.L', 'shoulder.R'], ['head', 'upper_arm.L', 'upper_arm.R'],
              ['forearm.L', 'forearm.R'], ['hand.L', 'hand.R'], ['thigh.L', 'thigh.R'], ['shin.L', 'shin.R'],
              ['foot.L', 'foot.R']]
    try:
        for i, f in enumerate(range(f0, f1 + 1)):
            scene.frame_set(f)
            frame = start + i
            for level in levels:
                for o in level:
                    if o not in pairs:
                        continue
                    pb = arm.pose.bones[o]
                    sp = src.pose.bones[pairs[o]]
                    R = A @ _world_rot(src, sp) @ src_rest[o].inverted() @ Ai @ tgt_rest[o]
                    head = (arm.matrix_world @ pb.matrix).to_translation()
                    if o == 'hips':
                        pos = src.matrix_world @ sp.head
                        head = hips_tgt_rest + A @ ((pos - hips_src_rest) * k)
                    pb.matrix = Wi @ (Matrix.Translation(head) @ R.to_4x4())
                context.view_layer.update()
            for o in pairs:
                pb = arm.pose.bones[o]
                pb.keyframe_insert('rotation_quaternion', frame=frame, group=o)
                if o == 'hips':
                    pb.keyframe_insert('location', frame=frame, group=o)
            for n in iks:                            # (the IK targets where the hands / feet are)
                end = arm.pose.bones.get(n[:-3])
                if end is None:
                    continue
                arm.pose.bones[n].matrix = end.matrix.copy()
                context.view_layer.update()
                arm.pose.bones[n].keyframe_insert('location', frame=frame, group=n)
                arm.pose.bones[n].keyframe_insert('rotation_quaternion', frame=frame, group=n)
    finally:
        for c in muted:
            c.mute = False
        scene.frame_set(keep_frame)
    n = f1 - f0 + 1
    scene.frame_end = max(scene.frame_end, start + n - 1)
    return act, dict(frames=n, bones=len(pairs), matched=sorted(pairs), scale=k, name=act.name)


def import_weights(context, mesh, path):
    """The armature and skin weights of ``path`` (FBX / GLB / glTF of this mesh rigged elsewhere) put on ``mesh``.
    Returns (armature, groups moved)."""
    ext = os.path.splitext(path)[1].lower()
    before = set(bpy.data.objects)
    if ext == '.fbx':
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext in {'.glb', '.gltf'}:
        bpy.ops.import_scene.gltf(filepath=path)
    else:
        raise RuntimeError('Import Rig + Weights reads FBX, GLB or glTF')
    new = [o for o in bpy.data.objects if o not in before]
    arm = next((o for o in new if o.type == 'ARMATURE'), None)
    srcs = [o for o in new if o.type == 'MESH' and o.vertex_groups]
    if arm is None or not srcs:
        for o in new:
            bpy.data.objects.remove(o)
        raise RuntimeError('That file has no armature with a weighted mesh')
    src = max(srcs, key=lambda o: len(o.data.vertices))
    for vg in list(mesh.vertex_groups):
        if src.vertex_groups.get(vg.name) is not None:
            mesh.vertex_groups.remove(vg)
    for g in src.vertex_groups:
        if mesh.vertex_groups.get(g.name) is None:
            mesh.vertex_groups.new(name=g.name)
    m = mesh.modifiers.new('MCH_WeightTransfer', 'DATA_TRANSFER')
    m.object = src
    m.use_object_transform = True
    m.use_vert_data = True
    m.data_types_verts = {'VGROUP_WEIGHTS'}
    m.vert_mapping = 'POLYINTERP_NEAREST'
    m.layers_vgroup_select_src = 'ALL'
    m.layers_vgroup_select_dst = 'NAME'
    keep = context.view_layer.objects.active
    n_groups = len(src.vertex_groups)
    context.view_layer.objects.active = mesh
    with context.temp_override(object=mesh, active_object=mesh):
        bpy.ops.object.modifier_apply(modifier=m.name)
    for o in new:
        if o is not arm:
            bpy.data.objects.remove(o)
    for m2 in [m2 for m2 in mesh.modifiers if m2.type == 'ARMATURE']:
        mesh.modifiers.remove(m2)
    mw = mesh.matrix_world.copy()
    mesh.parent = arm
    mesh.matrix_parent_inverse = arm.matrix_world.inverted()
    mesh.matrix_world = mw
    mod = mesh.modifiers.new('Armature', 'ARMATURE')
    mod.object = arm
    context.view_layer.objects.active = keep
    return arm, n_groups


class MCH_OT_loco_mocap(bpy.types.Operator):
    """Put a motion capture file (BVH: LaFAN1, CMU, Mixamo, ...) on this Human rig: its joints matched by name, the
    hips' travel scaled to these legs, the IK targets keyed with the hands and feet - one action"""
    bl_idname = 'mch.loco_mocap'
    bl_label = 'Apply Motion (BVH)'
    bl_options = {'REGISTER', 'UNDO'}
    filepath: bpy.props.StringProperty(subtype='FILE_PATH', options={'SKIP_SAVE'})
    filter_glob: bpy.props.StringProperty(default='*.bvh', options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        from .rigging import rig_of
        arm = rig_of(context.active_object)
        return arm is not None and arm.get('mch_rig') == 'BODY'

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        from .rigging import rig_of
        arm = rig_of(context.active_object)
        try:
            act, info = apply_bvh(context, arm, bpy.path.abspath(self.filepath))
        except RuntimeError as ex:
            self.report({'WARNING'}, str(ex))
            return {'CANCELLED'}
        self.report({'INFO'}, f'{act.name}: {info["frames"]} frames, {info["bones"]} bones matched')
        return {'FINISHED'}


class MCH_OT_rig_import_weights(bpy.types.Operator):
    """Import an armature with skin weights made elsewhere for this mesh (an AI auto-rigger's FBX / GLB - UniRig,
    Puppeteer, Mixamo): the weights moved onto the selected mesh and the mesh bound to that armature"""
    bl_idname = 'mch.rig_import_weights'
    bl_label = 'Import Rig + Weights'
    bl_options = {'REGISTER', 'UNDO'}
    filepath: bpy.props.StringProperty(subtype='FILE_PATH', options={'SKIP_SAVE'})
    filter_glob: bpy.props.StringProperty(default='*.fbx;*.glb;*.gltf', options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.type == 'MESH'

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        mesh = context.active_object
        try:
            arm, n = import_weights(context, mesh, bpy.path.abspath(self.filepath))
        except RuntimeError as ex:
            self.report({'WARNING'}, str(ex))
            return {'CANCELLED'}
        self.report({'INFO'}, f'{mesh.name} bound to {arm.name} ({n} weight groups moved)')
        return {'FINISHED'}


CLASSES = (MCH_OT_loco_mocap, MCH_OT_rig_import_weights)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(c)
        except RuntimeError:
            pass
