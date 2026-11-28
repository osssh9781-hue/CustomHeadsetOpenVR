"""0.24.366 (user: "리깅 확실하게 개선", research: the jiggle never left Blender, the walk had flat feet and no start /
stop): Bake Jiggle keeps the swing as keys (and turns the playback jiggle off); Auto Animation's Foot Roll (heel strike,
push-off over the toes) and Start / Stop (the steps grow from standing and shrink to a stop) - both off by default:
the cycles as before."""
import numpy as np
from _harness import bpy, check, fresh, summary

import mecha_lab
from mecha_lab import body_whole as bw, locomotion as lo, rigging as rg  # noqa: E402

mecha_lab.register(); fresh()
C = bpy.context
S = C.scene

# --- Bake Jiggle ---
st = S.mch_rig
bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.15, radius2=0.02, depth=2.0, location=(0, 0, 1.0))
tail = C.active_object
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.subdivide(number_cuts=12); bpy.ops.object.mode_set(mode='OBJECT')
st.kind, st.bones, st.jiggle, st.stiffness, st.damping = 'CHAIN', 6, True, 0.2, 0.2
bpy.ops.mch.rig_make()
arm = C.active_object
names = [b.name for b in arm.data.bones]
S.frame_start, S.frame_end = 1, 24
arm.animation_data_create()
for f, x in ((1, 0.0), (8, 0.6), (24, 0.6)):
    arm.location.x = x
    arm.keyframe_insert('location', frame=f)
r = bpy.ops.mch.rig_jiggle_bake()
act = arm.animation_data.action
from mecha_lab.locomotion import _fcurves  # noqa: E402
paths = {fc.data_path for fc in _fcurves(act)}
keyed = [n for n in names if any(p.startswith(f'pose.bones["{n}"]') for p in paths)]
check(f'Bake Jiggle: the chain bones keyed ({len(keyed)} of {len(names)}), the playback jiggle off',
      r == {'FINISHED'} and len(keyed) >= len(names) - 1 and arm.get(rg.SPRING_KEY, '{}') == '{}')
S.frame_set(12)
C.view_layer.update()
pb = arm.pose.bones[names[-1]]
tip = arm.matrix_world @ pb.tail
straight = arm.matrix_world @ arm.data.bones[names[-1]].tail_local
check(f'... the keys play the swing (the tip {abs(straight.x - tip.x):.3f} m off straight at frame 12, no handler)',
      abs(straight.x - tip.x) > 0.01)

# --- a walking human ---
fresh(); S = C.scene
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
ls = S.mch_loco
check('Foot Roll 0 and Start / Stop off by default', ls.foot_roll == 0.0 and not ls.ease)


def foot_track(name='foot.L_ik'):
    lo.make_cycle(C, arm, ls)
    out = []
    for f in range(S.frame_start, S.frame_end + 1):
        S.frame_set(f)
        m = arm.pose.bones[name].matrix
        out.append((np.array(m.to_translation()), np.array(m.to_3x3().col[1])))
    return out


ls.gait, ls.in_place = 'WALK', True
flat = foot_track()
ls.foot_roll = 1.0
rolled = foot_track()
pitch_flat = max(abs(float(np.degrees(np.arcsin(np.clip(y[2] / max(np.linalg.norm(y), 1e-9), -1, 1))))) for _p, y in flat)
pitch_roll = max(abs(float(np.degrees(np.arcsin(np.clip(y[2] / max(np.linalg.norm(y), 1e-9), -1, 1))))) for _p, y in rolled)
check(f'Foot Roll: the foot pitches on the ground (largest pitch {pitch_flat:.0f} deg flat -> {pitch_roll:.0f} deg rolled)',
      pitch_roll > pitch_flat + 10.0)
ls.foot_roll = 0.0
again = foot_track()
same = max(float(np.linalg.norm(a[0] - b[0])) for a, b in zip(flat, again))
check(f'Foot Roll back to 0: the cycle as before ({same * 1000:.3f} mm)', same < 1e-5)

ls.in_place, ls.loops = False, 3
plain = foot_track('root')
ls.ease = True
eased = foot_track('root')
d_plain = abs(plain[-1][0][1] - plain[0][0][1])
d_eased = abs(eased[-1][0][1] - eased[0][0][1])
F = lo.plan(arm, ls)['frames']
v0 = abs(eased[2][0][1] - eased[0][0][1]) / 2
vmid = abs(eased[len(eased) // 2 + 1][0][1] - eased[len(eased) // 2 - 1][0][1]) / 2
check(f'Start / Stop: it starts from standing (speed {v0 * 1000:.1f} mm/frame at the start, {vmid * 1000:.1f} in the '
      f'middle) and goes less far ({d_eased:.2f} m, full speed {d_plain:.2f} m)',
      v0 < 0.2 * vmid and d_eased < d_plain and vmid > 0)
summary()
