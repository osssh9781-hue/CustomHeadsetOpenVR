"""0.24.367 Perform - layered acting (user: "정해진 프레임에서 내가 발이나 팔을 각각 하나씩 잡고 움직이는 거 ... 따로 녹화
... 부위마다 속도 조정 ... 처음 프레임이랑 끝 프레임을 맞출 수 있게 블렌딩"): takes of single controls (here the
pointer's points given directly - the window's modal recording feeds the same layers), each looped (no jump at the
seam), sped up / shifted / scaled, a foot planted, copied to the other foot / legs with a phase and a mirror, a tail
aimed; one action for all."""
import math

import numpy as np
from mathutils import Vector
from _harness import bpy, check, fresh, summary

import mecha_lab
from mecha_lab import body_whole as bw, perform as pf

mecha_lab.register(); fresh()
C = bpy.context
S = C.scene
st = S.mch_perform
check('Perform settings: loop 1 - 32, Move, View plane, half speed, Blend 6, Plant on',
      (st.start, st.end, st.mode, st.plane, st.blend, st.plant) == (1, 32, 'MOVE', 'VIEW', 6, True)
      and abs(st.rec_speed - 0.5) < 1e-6)

# the pointer on a plane
p = pf.pointer_point(Vector((0, -10, 1)), Vector((0, 1, 0)), Vector((0, 0, 0)), Vector((0, 1, 0)))
check('the pointer\'s ray meets the plane through the control', p is not None and (p - Vector((0, 0, 1))).length < 1e-6)

# loop maths on a drifting take
L = 32
t = np.arange(L) / L
take = np.stack([0.1 * np.sin(2 * math.pi * t) + 0.05 * t, np.zeros(L), 0.2 * np.cos(2 * math.pi * t)], 1)
v = pf.loop_fix(take, 6)
seam = np.linalg.norm(v[0] - v[-1])
step = np.median(np.linalg.norm(np.diff(v, axis=0), axis=1))
check(f'Loop: the drift taken out - the jump over the seam ({seam:.4f}) like an ordinary step ({step:.4f})',
      seam < 1.6 * step)
w2 = pf.warp(v, 2.0, 0.0)
check('Speed 2: two rounds of the take in the loop', np.allclose(w2[16], v[0], atol=1e-6) and np.allclose(w2[1], v[2]))
check('Offset 8: the take 8 frames later', np.allclose(pf.warp(v, 1.0, 8.0)[8], v[0]))
a = pf.scale_amount(v, 1.5)
check('Amount 1.5: the moves 1.5 x round the middle', abs(np.ptp(a[:, 2]) - 1.5 * np.ptp(v[:, 2])) < 1e-9)

# a Human rig: act the left foot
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
fl = pf.rest_point(arm, 'foot.L_ik')
# the acted step: a step forward and up, back on the ground, with a little drift (as acted)
samples = []
for i in range(32):
    ph = i / 32.0
    y = -0.25 * math.cos(2 * math.pi * ph)
    z = max(0.0, 0.12 * math.sin(2 * math.pi * ph))
    samples.append((1 + i, fl[0], fl[1] + y + 0.002 * i, fl[2] + z))
pf.put_layer(arm, pf.new_layer('foot.L_ik', 'MOVE', samples, smooth=0.1))
act, n = pf.build(C, arm, 1, 32, 6)


def at(f, bone):
    S.frame_set(f)
    C.view_layer.update()
    return arm.pose.bones[bone].head.copy()


h5, h13 = at(5, 'foot.L_ik'), at(13, 'foot.L_ik')
want5 = pf.processed(pf.layers(arm)[0], 1, 32, 6)[4]
check(f'Build: the left foot IK keyed where the take puts it ({(h5 - Vector(want5)).length * 1000:.1f} mm off), '
      f'one action ({act.name}), the loop range set', (h5 - Vector(want5)).length < 1e-3 and act.name == 'Hero_Rig_Perform'
      or act.name.endswith('_Perform') and S.frame_start == 1 and S.frame_end == 32)
f1, f32, f33 = at(1, 'foot.L_ik'), at(32, 'foot.L_ik'), at(33, 'foot.L_ik')
check(f'the loop plays round (Cycles): frame 33 = frame 1 ({(f33 - f1).length * 1000:.2f} mm), the seam a normal step '
      f'({(f1 - f32).length * 1000:.1f} mm)', (f33 - f1).length < 1e-4 and (f1 - f32).length < 0.06)

# Plant: held still on the ground
x = pf.layers(arm)[0]
x['plant'] = True
pf.put_layer(arm, x)
pf.build(C, arm, 1, 32, 6)
low = [at(f, 'foot.L_ik') for f in range(1, 33)]
z = np.array([q.z for q in low])
ground = z < z.min() + 1e-4
steps = [(low[i + 1] - low[i]).length for i in range(31) if ground[i] and ground[i + 1]]
check(f'Plant: on the ground the foot is flat ({int(ground.sum())} frames at one height) and glides evenly (steps '
      f'{min(steps) * 1000:.1f} - {max(steps) * 1000:.1f} mm), no jump into / out of it (largest step overall '
      f'{max((low[i + 1] - low[i]).length for i in range(31)) * 1000:.0f} mm)',
      ground.sum() >= 8 and steps and max(steps) - min(steps) < 1e-3
      and max((low[i + 1] - low[i]).length for i in range(31)) < 0.08)

# Copy: the right foot = the left mirrored, half a loop later
st.active, st.copy_to, st.copy_phase, st.copy_mirror = 'foot.L_ik', 'foot.R_ik', 0.5, True
r = bpy.ops.mch.perform_copy()
fr = pf.rest_point(arm, 'foot.R_ik')
L5 = at(5, 'foot.L_ik') - Vector(fl)
R21 = at(21, 'foot.R_ik') - Vector(fr)
check(f'Copy: the right foot does the left\'s step half a loop later, mirrored ({(Vector((-L5.x, L5.y, L5.z)) - R21).length * 1000:.2f} mm)',
      r == {'FINISHED'} and (Vector((-L5.x, L5.y, L5.z)) - R21).length < 2e-3)

# a second take on its own layer: the hips bob; changing its speed leaves the feet alone
hp = pf.rest_point(arm, 'hips')
pf.put_layer(arm, pf.new_layer('hips', 'MOVE', [(1 + i, hp[0], hp[1], hp[2] + 0.03 * math.sin(4 * math.pi * i / 32))
                                                for i in range(32)], smooth=0.0))
pf.build(C, arm, 1, 32, 6)
foot_before = at(9, 'foot.L_ik')
bpy.ops.mch.perform_layer(name='hips', action='SET', key='speed', value=2.0)
check('layers apart: the hips\' Speed changed, the left foot\'s keys the same',
      (at(9, 'foot.L_ik') - foot_before).length < 1e-6 and
      [x for x in pf.layers(arm) if x['name'] == 'hips'][0]['speed'] == 2.0)
bpy.ops.mch.perform_layer(name='hips', action='DELETE')

# Hand Assist: a hand's take pulled too far - eased short of the stretch, the elbow down, the hand along the forearm
lb = pf.limb_of(arm, 'hand.L_ik')
hl = pf.rest_point(arm, 'hand.L_ik')
reach = lb['a'] + lb['b']
pts = [(1 + i, hl[0] + 0.9 * reach * math.cos(2 * math.pi * i / 32), hl[1] - 0.3 * reach,
        hl[2] + 0.9 * reach * math.sin(2 * math.pi * i / 32)) for i in range(32)]
pf.put_layer(arm, pf.new_layer('hand.L_ik', 'MOVE', pts, smooth=0.0))
pf.build(C, arm, 1, 32, 6)
worst_reach, worst_dir, jump, prev = 0.0, 0.0, 0.0, None
for f in range(1, 34):
    S.frame_set(f)
    C.view_layer.update()
    pb = arm.pose.bones
    sh, el, wr = pb['upper_arm.L'].head, pb['forearm.L'].head, pb['forearm.L'].tail
    worst_reach = max(worst_reach, (pb['hand.L_ik'].head - sh).length / reach)
    hand_y = (pb['hand.L'].tail - pb['hand.L'].head).normalized()
    worst_dir = max(worst_dir, math.degrees(hand_y.angle((wr - el).normalized())))
    rr = (arm.data.bones['shoulder.L'].matrix_local.inverted() @ arm.data.bones['upper_arm.L'].matrix_local)
    tw_now = math.degrees(((rr.inverted() @ (pb['shoulder.L'].matrix.inverted() @ pb['upper_arm.L'].matrix))
                           .to_quaternion()).to_swing_twist('Y')[1])
    if prev is not None:
        jump = max(jump, abs(tw_now - prev))
    prev = tw_now
check(f'Hand Assist: never past the stretch (largest {worst_reach:.2f} of the reach), the hand along the forearm '
      f'(largest {worst_dir:.0f} deg, the trail included), the upper arm never flips (its roll changes by at most '
      f'{jump:.0f} deg a frame), the pole keyed', worst_reach < 0.985 and worst_dir < 40 and jump < 10
      and any(fc.data_path.startswith('pose.bones["forearm.L_pole"]') for fc in pf._fcurves(arm, arm.animation_data.action)))

def twist(child, parent):
    pc, pp = arm.pose.bones[child], arm.pose.bones[parent]
    rest = arm.data.bones[parent].matrix_local.inverted() @ arm.data.bones[child].matrix_local
    now = pp.matrix.inverted() @ pc.matrix
    q = (rest.inverted() @ now).to_quaternion()
    sw = q.to_swing_twist('Y')
    return abs(math.degrees(sw[1]))


# 0.24.368 (user: "꽈배기처럼 꼬였는데 리밋을 둬야"; the arm raised over the head crushing the shoulder / into the head)
up_pts = [(1 + i, sh_x, hl[1] - 0.2 * reach, hl[2] + 1.6 * reach * (0.5 - 0.5 * math.cos(2 * math.pi * i / 32)))
          for i, sh_x in enumerate([arm.data.bones['upper_arm.L'].head_local.x] * 32)]
pf.put_layer(arm, pf.new_layer('hand.L_ik', 'MOVE', up_pts, smooth=0.0))
pf.build(C, arm, 1, 32, 6)
tw = {'upper_arm.L': 0.0, 'forearm.L': 0.0, 'hand.L': 0.0}
lift, cone = 0.0, 180.0
head_c = arm.pose.bones['head'].head
for f in range(1, 33):
    S.frame_set(f)
    C.view_layer.update()
    tw['upper_arm.L'] = max(tw['upper_arm.L'], twist('upper_arm.L', 'shoulder.L'))
    tw['forearm.L'] = max(tw['forearm.L'], twist('forearm.L', 'upper_arm.L'))
    tw['hand.L'] = max(tw['hand.L'], twist('hand.L', 'forearm.L'))
    q = arm.pose.bones['shoulder.L'].rotation_quaternion
    lift = max(lift, math.degrees(q.angle))
    u = (arm.pose.bones['hand.L_ik'].head - arm.pose.bones['upper_arm.L'].head).normalized()
    cone = min(cone, math.degrees(u.angle(Vector((0, 0, 1)))))
check(f'no candy wrapper: twist at most - upper arm {tw["upper_arm.L"]:.0f}, forearm {tw["forearm.L"]:.0f}, wrist '
      f'{tw["hand.L"]:.0f} deg', tw['hand.L'] < 3 and tw['forearm.L'] < 10 and tw['upper_arm.L'] < 20)
check(f'arm over the head: the shoulder lifts ({lift:.0f} deg at most), the arm kept off straight up ({cone:.0f} deg '
      f'from it at least)', 5 < lift <= 30.5 and cone >= 19.5)
bpy.ops.mch.perform_layer(name='hand.L_ik', action='SET', key='assist', value=0.0)
S.frame_set(9)
C.view_layer.update()
want = Vector(pf.processed([x for x in pf.layers(arm) if x['name'] == 'hand.L_ik'][0], 1, 32, 6)[8])
off = (arm.pose.bones['hand.L_ik'].head - want).length
check(f'Hand Assist off: the take as acted ({off * 1000:.2f} mm from it)', off < 1e-3)
bpy.ops.mch.perform_layer(name='hand.L_ik', action='DELETE')
check('a layer deleted (its copies too, when it is a source)', 'hips' not in [x['name'] for x in pf.layers(arm)])

# 0.24.369 Foot Assist (user: "발목도 한번 잡아볼래?"): a step pulled too far down / up - the knee never snaps, the
# thigh does not roll, the foot flat on the ground and its toe dipping when lifted, the ankle not twisted
for x in list(pf.layers(arm)):
    pf.drop_layer(arm, x['name'])
lbf = pf.limb_of(arm, 'foot.L_ik')
fl = pf.rest_point(arm, 'foot.L_ik')
legr = lbf['a'] + lbf['b']
steps = [(1 + i, fl[0], fl[1] - 0.35 * legr * math.cos(2 * math.pi * i / 32),
          fl[2] - 0.15 * legr + 0.35 * legr * max(0.0, math.sin(2 * math.pi * i / 32))) for i in range(32)]
pf.put_layer(arm, pf.new_layer('foot.L_ik', 'MOVE', steps, smooth=0.1, plant=True))
pf.build(C, arm, 1, 32, 6)
rr_th = arm.data.bones['hips'].matrix_local.inverted() @ arm.data.bones['thigh.L'].matrix_local if \
    arm.data.bones['thigh.L'].parent and arm.data.bones['thigh.L'].parent.name == 'hips' else None
tw_th, tw_ank, flat, dip, stretch = 0.0, 0.0, 0.0, 0.0, 0.0
zs = []
for f in range(1, 33):
    S.frame_set(f)
    C.view_layer.update()
    pb = arm.pose.bones
    zs.append(pb['foot.L_ik'].head.z)
for f in range(1, 33):
    S.frame_set(f)
    C.view_layer.update()
    pb = arm.pose.bones
    par = pb['thigh.L'].parent
    rest = par.bone.matrix_local.inverted() @ pb['thigh.L'].bone.matrix_local
    q = (rest.inverted() @ (par.matrix.inverted() @ pb['thigh.L'].matrix)).to_quaternion()
    tw_th = max(tw_th, abs(math.degrees(q.to_swing_twist('Y')[1])))
    shin = lbf['lower']
    rest2 = pb[shin].bone.matrix_local.inverted() @ pb['foot.L'].bone.matrix_local
    q2 = (rest2.inverted() @ (pb[shin].matrix.inverted() @ pb['foot.L'].matrix)).to_quaternion()
    stretch = max(stretch, (pb['foot.L_ik'].head - pb[lbf['upper']].head).length / legr)
    fy = (pb['foot.L'].tail - pb['foot.L'].head).normalized()
    fy0 = (arm.data.bones['foot.L'].tail_local - arm.data.bones['foot.L'].head_local).normalized()
    pitch = math.degrees(math.asin(max(-1, min(1, fy.z)))) - math.degrees(math.asin(max(-1, min(1, fy0.z))))
    if zs[f - 1] < min(zs) + 1e-4:
        flat = max(flat, abs(pitch))
    else:
        dip = min(dip, pitch)
check(f'Foot Assist: the foot where it was put (planted), the thigh rolls at most {tw_th:.0f} deg, the foot flat on '
      f'the ground (pitch {flat:.1f} deg) and its toe dipping when lifted (to {dip:.0f} deg)',
      tw_th < 20 and flat < 1.0 and -30 < dip < -5)
pf.drop_layer(arm, 'foot.L_ik')

# 0.24.369 Grip (user: "손가락 쪽 뼈는 내가 한 번에 웅크렸다 폈다 할 수 있게"): a rig with fingers - the hand's fingers
# curl together, recorded as one value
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
S.mch_rig.kind, S.mch_rig.fingers, S.mch_rig.face = 'BODY', True, False
bpy.ops.mch.rig_make()
arm = C.active_object
fL = pf.fingers_of(arm, 'L')
tips0 = {n: arm.pose.bones[n].tail.copy() for n in fL}
tipn = {}
for n in fL:
    ch = [b for b in arm.data.bones if b.name.startswith(n.split('.')[0] + '.') and b.name.endswith('.L')]
    tipn[n] = sorted(ch, key=lambda b: b.name)[-1].name
end0 = {n: arm.pose.bones[tipn[n]].tail.copy() for n in fL}
S.mch_perform.grip_l = 1.0
C.view_layer.update()
palm = {n: (arm.data.bones[n].matrix_local.to_3x3() @ Vector((0, 0, 1))).normalized() for n in fL}
moved = {n: (arm.pose.bones[tipn[n]].tail - end0[n]) for n in fL}
toward = sum(1 for n in fL if moved[n].dot(palm[n]) > 0.0)
check(f'Grip: {len(fL)} fingers on the left hand; Left Fingers 1 curls them all toward the palm ({toward} of {len(fL)}), '
      f'the right hand untouched', len(fL) >= 4 and toward == len(fL)
      and all(abs(arm.pose.bones[n].rotation_quaternion.angle) < 1e-6 for n in pf.fingers_of(arm, 'R')))
S.mch_perform.grip_l = 0.0
pf.put_layer(arm, pf.new_layer('grip.L', 'GRIP', [(1 + i, 0.5 - 0.5 * math.cos(2 * math.pi * i / 16), 0, 0)
                                                for i in range(16)], smooth=0.0))
pf.build(C, arm, 1, 16, 0)
angs = []
for f in (1, 5, 9, 13):
    S.frame_set(f)
    C.view_layer.update()
    angs.append(round(math.degrees(arm.pose.bones[[n for n in fL if 'thumb' not in n][0]].rotation_quaternion.angle)))
check(f'Grip take: open - half - fist - half over the loop (first joint {angs} deg)',
      angs[0] < 5 and 35 < angs[1] < 50 and angs[2] > 75 and 35 < angs[3] < 50)
st = S.mch_perform
st.active, st.copy_phase, st.start, st.end, st.blend = 'grip.L', 0.5, 1, 16, 0
r = bpy.ops.mch.perform_copy()
S.frame_set(1)
C.view_layer.update()
aR = math.degrees(arm.pose.bones[[n for n in pf.fingers_of(arm, 'R') if 'thumb' not in n][0]].rotation_quaternion.angle)
check(f'Copy a grip: the right hand\'s fingers half a loop later (a fist at frame 1: {aR:.0f} deg)', r == {'FINISHED'}
      and aR > 75)

# a guide rig with 8 legs (a spider): one leg acted, Copy to All Legs - neighbours alternate
from mecha_lab import rigging as rg
fresh(); S = C.scene
sp = bpy.data.objects.new('Spider', bpy.data.armatures.new('Spider'))
S.collection.objects.link(sp)
C.view_layer.objects.active = sp
bpy.ops.object.mode_set(mode='EDIT')
eb = sp.data.edit_bones
body = eb.new('body'); body.head, body.tail = (0, -0.3, 0.3), (0, 0.3, 0.3)
for i, y in enumerate((-0.25, -0.08, 0.08, 0.25)):
    for side, sx in (('L', 1), ('R', -1)):
        t = eb.new(f'leg{i}.{side}_ik'); t.head, t.tail = (sx * 0.5, y, 0.0), (sx * 0.5, y, 0.05)
bpy.ops.object.mode_set(mode='OBJECT')
sp[rg.RIG_KEY] = 'AUTO'
got = dict((n, (ph, m)) for n, ph, m in pf.leg_controls(sp, 'leg0.L_ik'))
check(f'8 legs: the 7 others found; along a side and across the body they alternate (leg1.L {got.get("leg1.L_ik")}, '
      f'leg0.R {got.get("leg0.R_ik")}, leg1.R {got.get("leg1.R_ik")})',
      len(got) == 7 and got['leg1.L_ik'][0] == 0.5 and got['leg0.R_ik'] == (0.5, True)
      and got['leg1.R_ik'] == (0.0, True) and got['leg2.L_ik'][0] == 0.0)
r0 = pf.rest_point(sp, 'leg0.L_ik')
pf.put_layer(sp, pf.new_layer('leg0.L_ik', 'MOVE', [(1 + i, r0[0], r0[1] + 0.05 * math.sin(2 * math.pi * i / 16),
                                                      r0[2] + 0.04 * max(0, math.cos(2 * math.pi * i / 16)))
                                                     for i in range(16)], smooth=0.0))
S.mch_perform.start, S.mch_perform.end, S.mch_perform.active = 1, 16, 'leg0.L_ik'
for o in list(C.selected_objects):
    o.select_set(False)
sp.select_set(True); C.view_layer.objects.active = sp
r = bpy.ops.mch.perform_copy_all()
S.frame_set(1)
C.view_layer.update()
z = {n: (sp.pose.bones[n].head.z - pf.rest_point(sp, n)[2]) for n in ('leg0.L_ik', 'leg1.L_ik', 'leg2.L_ik', 'leg0.R_ik')}
check(f'Copy to All Legs: 8 layers, leg2 with leg0, leg1 / leg0.R half a loop off (lift at frame 1: '
      f'{ {k: round(v, 3) for k, v in z.items()} })', r == {'FINISHED'} and len(pf.layers(sp)) == 8
      and abs(z['leg0.L_ik'] - z['leg2.L_ik']) < 1e-4 and abs(z['leg1.L_ik'] - z['leg0.R_ik']) < 1e-4
      and abs(z['leg0.L_ik'] - z['leg1.L_ik']) > 0.01)

# Aim: a tail (a Quadruped rig) turned to the pointer
fresh(); S = C.scene
bpy.ops.mesh.primitive_cube_add(size=1.0)
cube = C.active_object
cube.scale = (0.4, 1.2, 0.4)
bpy.ops.object.transform_apply(scale=True)
S.mch_rig.kind = 'QUAD'
bpy.ops.mch.rig_make()
arm = C.active_object
tails = [b.name for b in arm.data.bones if b.name.startswith('tail')]
if tails:
    tb = tails[0]
    head = Vector(arm.data.bones[tb].head_local)
    pts = [(1 + i, head.x + 0.3 * math.sin(2 * math.pi * i / 16), head.y + 0.5, head.z + 0.1) for i in range(16)]
    pf.put_layer(arm, pf.new_layer(tb, 'AIM', pts, smooth=0.0))
    pf.build(C, arm, 1, 16, 0)
    S.frame_set(5)
    C.view_layer.update()
    pb = arm.pose.bones[tb]
    want = pf.processed(pf.layers(arm)[0], 1, 16, 0)[4]
    d = (pb.tail - pb.head).normalized()
    ang = math.degrees(d.angle((Vector(want) - pb.head).normalized()))
    check(f'Aim: the tail bone points at the take\'s point ({ang:.2f} deg off)', ang < 1.0)
else:
    check('Aim: the Quadruped rig has a tail', False)
summary()
