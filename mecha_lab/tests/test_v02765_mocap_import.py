"""0.24.366 (user: "프로시절 애니메이션 - 기존 엔진 / 소스 가져올 수 있는 거"): Apply Motion (BVH) - a motion capture file
(LaFAN1 / Mixamo / CMU names, its character facing +Z as mocap does) on a Human rig made by the Rig tool: the joints
matched by name, turned as the source turns, facing our way, the hips' travel scaled to our legs, the IK targets keyed;
Import Rig + Weights - an armature with skin weights made elsewhere (an AI auto-rigger's FBX) put on our mesh."""
import os
import tempfile

import numpy as np
from mathutils import Vector
from _harness import bpy, check, fresh, summary

import mecha_lab
from mecha_lab import body_whole as bw, mocap as mc, rigging as rg  # noqa: E402

mecha_lab.register(); fresh()
C = bpy.context
S = C.scene
TMP = tempfile.mkdtemp(prefix='mch_mocap_')

check('joint names matched across conventions (Mixamo, LaFAN, Unreal)',
      mc.match(['mixamorig:Hips', 'mixamorig:LeftUpLeg', 'mixamorig:LeftLeg', 'mixamorig:RightArm'])
      == {'hips': 'mixamorig:Hips', 'thigh.L': 'mixamorig:LeftUpLeg', 'shin.L': 'mixamorig:LeftLeg',
          'upper_arm.R': 'mixamorig:RightArm'}
      and mc.match(['pelvis', 'thigh_l', 'calf_l', 'upperarm_r'])['shin.L'] == 'calf_l')


def joint(name, off, kids, depth):
    pad = '  ' * depth
    out = [f'{pad}JOINT {name}', f'{pad}{{', f'{pad}  OFFSET {off[0]} {off[1]} {off[2]}',
           f'{pad}  CHANNELS 3 Zrotation Xrotation Yrotation']
    if kids:
        for k in kids:
            out += joint(*k, depth + 1)
    else:
        out += [f'{pad}  End Site', f'{pad}  {{', f'{pad}    OFFSET 0 5 0', f'{pad}  }}']
    out.append(f'{pad}}}')
    return out


def side(s, sx):
    arm_ = (f'{s}Shoulder', (3 * sx, 12, 0), [(f'{s}Arm', (12 * sx, 0, 0), [(f'{s}ForeArm', (25 * sx, 0, 0),
                                                                              [(f'{s}Hand', (20 * sx, 0, 0), [])])])])
    leg = (f'{s}UpLeg', (9 * sx, 0, 0), [(f'{s}Leg', (0, -42, 0), [(f'{s}Foot', (0, -42, 0),
                                                                    [(f'{s}Toe', (0, -6, 12), [])])])])
    return arm_, leg


aL, lL = side('Left', 1)
aR, lR = side('Right', -1)
spine = ('Spine', (0, 10, 0), [('Spine1', (0, 10, 0), [('Spine2', (0, 10, 0), [
    ('Neck', (0, 15, 0), [('Head', (0, 10, 0), [])]), aL, aR])])])
order = []


def walk(j):
    order.append(j[0])
    for k in j[2]:
        walk(k)


for j in (spine, lL, lR):
    walk(j)
lines = ['HIERARCHY', 'ROOT Hips', '{', '  OFFSET 0 90 0', '  CHANNELS 6 Xposition Yposition Zposition Zrotation '
         'Xrotation Yrotation']
for j in (spine, lL, lR):
    lines += joint(*j, 1)
lines += ['}', 'MOTION', 'Frames: 3', 'Frame Time: 0.033333']
for f in range(3):
    vals = [0.0, 90.0, 10.0 if f == 2 else 0.0, 0.0, 0.0, 0.0]
    for n in order:
        vals += [0.0, -40.0 if (f == 2 and n == 'LeftUpLeg') else 0.0, 0.0]
    lines.append(' '.join(f'{v:.4f}' for v in vals))
bvh = os.path.join(TMP, 'test_walk.bvh')
with open(bvh, 'w') as fh:
    fh.write('\n'.join(lines) + '\n')

S.cursor.location = (0, 0, 0)
S.mch_bodykit_new.height = 1.8
bpy.ops.mch.bodywhole_add()
kb, kr = bw.pair(C.active_object)
dg = C.evaluated_depsgraph_get()
me = bpy.data.meshes.new_from_object(kb.evaluated_get(dg), preserve_all_data_layers=False, depsgraph=dg)
body = bpy.data.objects.new('Hero', me); S.collection.objects.link(body)
bpy.data.objects.remove(kb); bpy.data.objects.remove(kr)
for o in list(C.selected_objects):
    o.select_set(False)
body.select_set(True); C.view_layer.objects.active = body
S.mch_rig.kind, S.mch_rig.fingers, S.mch_rig.face = 'BODY', False, False
bpy.ops.mch.rig_make()
arm = C.active_object
S.frame_start = 1
r = bpy.ops.mch.loco_mocap(filepath=bvh)
act = arm.animation_data.action
check(f'Apply Motion: an action on the rig ({act.name if act else None}), the BVH skeleton gone',
      r == {'FINISHED'} and act is not None and not any(o.type == 'ARMATURE' and o is not arm for o in S.objects))
S.frame_set(1)
C.view_layer.update()
th0 = (arm.matrix_world @ arm.pose.bones['thigh.L'].tail) - (arm.matrix_world @ arm.pose.bones['thigh.L'].head)
hip0 = arm.matrix_world @ arm.pose.bones['hips'].head
S.frame_set(3)
C.view_layer.update()
th2 = (arm.matrix_world @ arm.pose.bones['thigh.L'].tail) - (arm.matrix_world @ arm.pose.bones['thigh.L'].head)
hip2 = arm.matrix_world @ arm.pose.bones['hips'].head
ang = float(np.degrees(th0.angle(th2)))
check(f'the left thigh swings as the source did ({ang:.0f} deg) and forward, the way our rig faces (y {th2.y - th0.y:+.3f})',
      30 < ang < 50 and th2.y < th0.y)
bn = arm.data.bones
lt = (bn['thigh.L'].head_local - bn['shin.L'].head_local).length + bn['shin.L'].length
want = -10.0 * lt / 84.0                             # (the source: 10 units forward, its leg 84 units)
check(f'the hips go forward (-Y) by the source travel scaled to these legs ({hip2.y - hip0.y:+.3f} m, {want:+.3f} '
      f'wanted)', abs((hip2.y - hip0.y) - want) < 0.1 * abs(want))
fk = arm.pose.bones['foot.L_ik'].matrix.to_translation()
ft = arm.pose.bones['foot.L'].matrix.to_translation()
check(f'the IK target keyed where the foot is ({(fk - ft).length * 1000:.1f} mm)', (fk - ft).length < 0.01)

# Import Rig + Weights: a rig made "elsewhere" (FBX), put on a copy of the mesh
fresh(); S = C.scene
bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.2, depth=2.0, location=(0, 0, 1.0))
src = C.active_object
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.subdivide(number_cuts=10); bpy.ops.object.mode_set(mode='OBJECT')
src.name = 'Tube'
other = src.copy(); other.data = src.data.copy(); other.name = 'MyTube'; S.collection.objects.link(other)
a = bpy.data.objects.new('ElseRig', bpy.data.armatures.new('ElseRig')); S.collection.objects.link(a)
C.view_layer.objects.active = a
bpy.ops.object.mode_set(mode='EDIT')
b1 = a.data.edit_bones.new('Lower'); b1.head, b1.tail = (0, 0, 0), (0, 0, 1)
b2 = a.data.edit_bones.new('Upper'); b2.head, b2.tail = (0, 0, 1), (0, 0, 2); b2.parent = b1; b2.use_connect = True
bpy.ops.object.mode_set(mode='OBJECT')
for o in list(C.selected_objects):
    o.select_set(False)
src.select_set(True); a.select_set(True); C.view_layer.objects.active = a
bpy.ops.object.parent_set(type='ARMATURE_AUTO')
fbx = os.path.join(TMP, 'else_rig.fbx')
for o in list(C.selected_objects):
    o.select_set(False)
src.select_set(True); a.select_set(True)
bpy.ops.export_scene.fbx(filepath=fbx, use_selection=True, add_leaf_bones=False)
bpy.data.objects.remove(src); bpy.data.objects.remove(a)
for o in list(C.selected_objects):
    o.select_set(False)
other.select_set(True); C.view_layer.objects.active = other
r = bpy.ops.mch.rig_import_weights(filepath=fbx)
mods = [m for m in other.modifiers if m.type == 'ARMATURE']
rig = mods[0].object if mods else None
top = [v for v in other.data.vertices if v.co.z > 0.8]
gi = other.vertex_groups.get('Upper')
wt = np.mean([next((g.weight for g in v.groups if g.group == gi.index), 0.0) for v in top]) if gi else 0.0
check(f'Import Rig + Weights: the mesh on the imported armature ({rig.name if rig else None}), its top on "Upper" '
      f'({wt:.2f}), the imported mesh gone', r == {'FINISHED'} and rig is not None and wt > 0.7
      and sum(1 for o in S.objects if o.type == 'MESH') == 1)
summary()
