"""0.24.367 Perform - layered acting with the mouse / pen (user: "정해진 프레임에서 내가 발이나 팔을 각각 하나씩 잡고
움직이는 거야 ... 팔다리 몸통 다 따로 녹화 ... 부위마다 각각 속도 조정이 되고 처음 프레임이랑 끝 프레임을 맞출 수 있게
블렌딩"; "우선 마우스 펜으로 먼저 하자").  Dontcheva, Yngve, Popovic, "Layered Acting for Character Animation"
(SIGGRAPH 2003): one performer, one part at a time, the takes layered into the whole.

* a loop range (Start / End frames);
* Record: pick a control (a foot / hand IK target, the hips, a tail bone ...), press Record - the timeline plays (slower
  if wanted: Record Speed), the parts recorded before play along; hold the left button (mouse / pen) and move: the
  control follows, every frame kept.  Move: the control goes where the pointer is (on a plane through it: facing the
  view, the floor, the side or the front).  Aim: the bone turns to point at the pointer (tails, heads, spines);
* each take is a layer of its own (record it again: only that part changes) with its own Speed, Offset, Amount and
  Smooth; the layers are made to loop - the take stretched over the loop, its drift taken out, its end blended into its
  start (Blend frames) - and keyed into one action;
* Copy: a layer onto another control with a phase (a spider's 8 legs from one acted leg), mirrored left / right if
  wanted;
* Plant: a foot's take held still while it is on the ground (no sliding).
The takes live on the armature (``mch_perform``, JSON) so they can be changed and built again any time.
"""
import json
import math
import time

import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from mathutils import Matrix, Quaternion, Vector

KEY = 'mch_perform'
ACTION = '{}_Perform'


# ------------------------------------------------------------------------------------------------- the layers (data)
def layers(arm):
    try:
        return json.loads(arm.get(KEY, '[]'))
    except (TypeError, ValueError):
        return []


def save_layers(arm, ls):
    arm[KEY] = json.dumps(ls)


def new_layer(bone, mode, samples, **kw):
    """A take: ``samples`` [(frame, x, y, z)] - the pointer's points in the ARMATURE's space."""
    d = dict(name=bone, bone=bone, mode=mode, samples=[[float(f), float(x), float(y), float(z)] for f, x, y, z in samples],
             speed=1.0, offset=0.0, amount=1.0, smooth=0.3, mute=False, plant=False, src=None)
    d.update(kw)
    return d


def put_layer(arm, layer):
    """The take into the armature's layers (the old take of the same name replaced)."""
    ls = [x for x in layers(arm) if x['name'] != layer['name']]
    ls.append(layer)
    save_layers(arm, ls)
    return layer


def drop_layer(arm, name):
    ls = layers(arm)
    keep = [x for x in ls if x['name'] != name and not (x.get('src') or {}).get('from') == name]
    save_layers(arm, keep)
    return len(ls) - len(keep)


# ------------------------------------------------------------------------------------------------ the takes (numbers)
def resample(samples, start, end):
    """The take at every frame start..end (L, 3): between samples straight lines, before / after them the first /
    last point held."""
    L = int(end) - int(start) + 1
    if not samples:
        return None
    s = np.asarray(samples, np.float64)
    s = s[np.argsort(s[:, 0], kind='stable')]
    f = np.arange(int(start), int(end) + 1, dtype=np.float64)
    out = np.empty((L, 3))
    for a in range(3):
        out[:, a] = np.interp(f, s[:, 0], s[:, 1 + a])
    return out


def _smooth(v, sigma):
    """Gaussian along a LOOP (the ends wrap)."""
    if sigma <= 0.05 or len(v) < 3:
        return v
    r = int(math.ceil(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    L = len(v)
    idx = (np.arange(L)[:, None] + np.arange(-r, r + 1)[None, :]) % L
    return np.einsum('ij,ijk->ik', np.broadcast_to(k, idx.shape), v[idx])


def loop_fix(v, blend):
    """The take made to loop: its drift spread over it (the frame after the last - guessed from the last step - comes
    back to the first: no jump where it repeats), then the frames round the seam smoothed as a loop (``blend`` frames
    either side, fading out away from it: the speed matches across the seam too)."""
    L = len(v)
    if L < 3:
        return v
    v = v.copy()
    after = v[-1] + (v[-1] - v[-2])                  # (the frame after the last, if it went on)
    drift = after - v[0]
    v -= drift[None, :] * (np.arange(L) / float(L))[:, None]
    b = int(max(0, min(blend, L // 2)))
    if b >= 2:
        vs = _smooth(v, b / 2.0)
        d = np.minimum(np.arange(L) + 0.5, L - 0.5 - np.arange(L))
        w = np.clip(1.0 - d / float(b), 0.0, 1.0)
        w = (w * w * (3 - 2 * w))[:, None]
        v = v * (1 - w) + vs * w
    return v


def warp(v, speed, offset):
    """The take played ``speed`` x as fast (round the loop) and shifted by ``offset`` frames."""
    L = len(v)
    if abs(speed - 1.0) < 1e-6 and abs(offset) < 1e-6:
        return v
    t = (np.arange(L) * float(speed) - float(offset)) % L
    i0 = np.floor(t).astype(int) % L
    i1 = (i0 + 1) % L
    a = (t - np.floor(t))[:, None]
    return v[i0] * (1 - a) + v[i1] * a


def scale_amount(v, amount):
    """Bigger / smaller moves round the take's own middle."""
    if abs(amount - 1.0) < 1e-6:
        return v
    m = v.mean(axis=0)
    return m + (v - m) * float(amount)


def plant(v, leg_len):
    """A foot's take cleaned while it is on the ground (frames within 4 % of the leg's length of its lowest height):
    flat on the ground and gliding evenly from where it lands to where it lifts - an acted wobble / slip gone, an
    in-place cycle's steady slide back kept (no jump: the stretch keeps its own ends).  The up axis is Z of the
    armature's space."""
    L = len(v)
    if L < 4:
        return v
    v = v.copy()
    low = v[:, 2].min()
    down = v[:, 2] < low + 0.04 * max(leg_len, 1e-6)
    # (a stretch may run over the loop's seam: walk it from a frame in the air)
    if down.all():
        v[:, 2] = low
        return v
    s0 = int(np.flatnonzero(~down)[0])
    order = [(s0 + k) % L for k in range(L)]
    k = 0
    while k < L:
        if not down[order[k]]:
            k += 1
            continue
        j = k
        while j + 1 < L and down[order[j + 1]]:
            j += 1
        idx = [order[m] for m in range(k, j + 1)]
        if len(idx) >= 2:
            a0, a1 = v[idx[0]].copy(), v[idx[-1]].copy()
            for m, i in enumerate(idx):
                t = m / float(len(idx) - 1)
                v[i, :2] = a0[:2] * (1 - t) + a1[:2] * t
                v[i, 2] = low
        k = j + 1
    return v


def processed(layer, start, end, blend, leg_len=1.0):
    v = resample(layer['samples'], start, end)
    if v is None:
        return None
    v = loop_fix(v, blend)
    v = _smooth(v, 4.0 * float(layer.get('smooth', 0.3)))
    v = warp(v, float(layer.get('speed', 1.0)), float(layer.get('offset', 0.0)))
    v = scale_amount(v, float(layer.get('amount', 1.0)))
    if layer.get('plant') and layer.get('mode', 'MOVE') == 'MOVE':
        v = plant(v, leg_len)
    return v


def copy_values(v, rest_from, rest_to, phase, mirror, mode='MOVE'):
    """A take for another control: moved by the difference of their rest points, mirrored across the armature's X
    (left <-> right) if asked, ``phase`` of the loop later."""
    L = len(v)
    out = v.copy()
    if mode == 'MOVE':
        out = out - np.asarray(rest_from)[None, :]
        if mirror:
            out[:, 0] *= -1.0
        out = out + np.asarray(rest_to)[None, :]
    else:                                             # (aim points: relative to the bone's head the same way)
        out = out - np.asarray(rest_from)[None, :]
        if mirror:
            out[:, 0] *= -1.0
        out = out + np.asarray(rest_to)[None, :]
    k = int(round(float(phase) * L)) % L if L else 0
    return np.roll(out, k, axis=0)


# ---------------------------------------------------------------------------------------------- onto the armature
def rest_point(arm, bone, mode='MOVE'):
    """The control's rest point in the armature's space: its head (Move) / its tail (Aim)."""
    b = arm.data.bones[bone]
    return np.array(b.head_local if mode == 'MOVE' else b.tail_local)


def leg_length(arm, bone):
    """For Plant: the length of the chain the IK control drives (its IK constraint's), else 1 / 4 of the rig."""
    for pb in arm.pose.bones:
        for c in pb.constraints:
            if c.type == 'IK' and c.subtarget == bone:
                n, b, total = max(1, c.chain_count or 2), pb, 0.0
                for _ in range(n):
                    if b is None:
                        break
                    total += b.length
                    b = b.parent
                return total
    dims = arm.dimensions
    return max(dims) / 4.0 if max(dims) > 0 else 1.0


def _depth(arm, name):
    if name.startswith('grip.'):
        return 99
    b = arm.data.bones.get(name)
    d = 0
    while b is not None and b.parent is not None:
        d += 1
        b = b.parent
    return d


def values_of(arm, start, end, blend):
    """{layer name: (layer, values (L, 3))} for every layer that plays (copies resolved from their source)."""
    ls = layers(arm)
    byname = {x['name']: x for x in ls}
    out = {}
    for x in ls:
        if x.get('mute') or x.get('src'):
            continue
        if x['bone'] not in arm.pose.bones and x.get('mode') != 'GRIP':
            continue
        v = processed(x, start, end, blend, leg_length(arm, x['bone']) if x['bone'] in arm.pose.bones else 1.0)
        if v is not None:
            out[x['name']] = (x, v)
    for x in ls:
        src = x.get('src')
        if x.get('mute') or not src or x['bone'] not in arm.pose.bones:
            continue
        s = byname.get(src.get('from'))
        if s is None or s['name'] not in out:
            continue
        sv = out[s['name']][1]
        mode = s.get('mode', 'MOVE')
        v = copy_values(sv, rest_point(arm, s['bone'], mode), rest_point(arm, x['bone'], mode), src.get('phase', 0.0),
                        src.get('mirror', False), mode)
        if x.get('plant') and mode == 'MOVE':
            v = plant(v, leg_length(arm, x['bone']))
        out[x['name']] = (dict(x, mode=mode), v)
    return out


def _pose_set(arm, pb, mode, p):
    """``pb`` put so its head is at ``p`` (Move) / it points at ``p`` (Aim) - armature space, the current frame's
    parents."""
    if mode == 'MOVE':
        M = pb.bone.matrix_local.copy()
        if pb.parent is not None:              # (its rest turn kept, under its parent as posed now)
            M = pb.parent.matrix @ (pb.parent.bone.matrix_local.inverted() @ pb.bone.matrix_local)
        M.translation = Vector(p)
        loc = arm.convert_space(pose_bone=pb, matrix=M, from_space='POSE', to_space='LOCAL').to_translation()
        pb.location = loc
    else:
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = Quaternion()
        bpy.context.view_layer.update()
        M = pb.matrix.copy()
        y = (M.to_3x3() @ Vector((0, 1, 0))).normalized()
        want = Vector(p) - M.translation
        if want.length < 1e-9:
            return
        q = y.rotation_difference(want.normalized())
        M2 = (q.to_matrix().to_4x4() @ Matrix.Translation(-M.translation))
        M2 = Matrix.Translation(M.translation) @ M2 @ M
        L = arm.convert_space(pose_bone=pb, matrix=M2, from_space='POSE', to_space='LOCAL')
        pb.rotation_quaternion = L.to_quaternion()


def build(context, arm, start, end, blend):
    """All the layers keyed into the armature's Perform action (start..end, a loop: Cycles on every curve).  The
    controls no layer has are left as they are.  Returns (action, layers keyed)."""
    vals = values_of(arm, start, end, blend)
    if arm.animation_data is None:
        arm.animation_data_create()
    act = arm.animation_data.action
    name = ACTION.format(arm.name)
    if act is None or act.name != name:
        act = bpy.data.actions.get(name) or bpy.data.actions.new(name)
        arm.animation_data.action = act
    bones = {x['bone'] for x, _v in vals.values()}
    hands = [(x, v, limb_of(arm, x['bone'])) for x, v in vals.values()          # (0.24.369 feet too)
             if x.get('mode', 'MOVE') == 'MOVE' and x.get('assist', True)
             and (is_hand(x['bone']) or is_foot(x['bone']))]
    hands = [(x, v, lb) for x, v, lb in hands if lb is not None]
    bones |= {lb['pole'] for _x, _v, lb in hands if lb['pole']}
    grips = [(x, v) for x, v in vals.values() if x.get('mode') == 'GRIP']
    for x, _v in grips:                                                          # (0.24.369 the fingers)
        bones |= set(fingers_of(arm, x['bone'][-1]))
    bones |= {arm.pose.bones[lb['upper']].parent.name for x_, _v, lb in hands      # (0.24.368 the shoulder lift)
              if is_hand(x_['bone']) and arm.pose.bones[lb['upper']].parent is not None and arm.pose.bones[lb['upper']].parent.parent is not None
              and arm.pose.bones[lb['upper']].parent.name not in {x['bone'] for x, _v in vals.values()}}
    _clear_bones(arm, act, bones)
    S = context.scene
    keep = S.frame_current
    order = sorted(vals.values(), key=lambda xv: _depth(arm, xv[0]['bone']))
    L = int(end) - int(start) + 1
    try:
        for i in range(L):
            f = int(start) + i
            S.frame_set(f)
            for x, v in order:
                if x.get('mode') == 'GRIP':
                    set_grip(arm, x['bone'][-1], float(v[i][0]), key=f)
                    continue
                pb = arm.pose.bones[x['bone']]
                mode = x.get('mode', 'MOVE')
                _pose_set(arm, pb, mode, v[i])
                if mode == 'MOVE':
                    pb.keyframe_insert('location', frame=f, group=pb.name)
                else:
                    pb.keyframe_insert('rotation_quaternion', frame=f, group=pb.name)
                context.view_layer.update()
        assisted = {}
        if hands:
            assisted = _hand_assist(context, arm, hands, int(start), L)
        # (the loop's frame after the end = its start: Cycles then repeats every L frames, not L - 1)
        S.frame_set(int(end) + 1)
        for x, v in order:
            if x.get('mode') == 'GRIP':
                set_grip(arm, x['bone'][-1], float(v[0][0]), key=int(end) + 1)
                continue
            pb = arm.pose.bones[x['bone']]
            mode = x.get('mode', 'MOVE')
            _pose_set(arm, pb, mode, assisted[x['bone']]['W'][0] if x['bone'] in assisted else v[0])
            pb.keyframe_insert('location' if mode == 'MOVE' else 'rotation_quaternion', frame=int(end) + 1,
                               group=pb.name)
            context.view_layer.update()
        for b, a in assisted.items():
            _key_assist(context, arm, b, a, 0, int(end) + 1)
    finally:
        S.frame_set(keep)
    _cycles(arm, act, bones)
    S.frame_start, S.frame_end = int(start), int(end)
    return act, len(vals)


TOE_DOWN = 25.0            # Foot Assist: the most a lifted foot's toe dips (degrees)
TOE_LIFT = 0.12            # ... at this lift (share of the leg's length) and above
GRIP_MAX = 85.0            # Grip: a finger's first joint turned this far at a full fist (the others follow it)
GRIP_THUMB = 0.55          # ... the thumb by this share


def is_foot(name):
    n = name.lower()
    return n.endswith('_ik') and ('foot' in n or 'leg' in n or 'paw' in n) and not is_hand(name)


def fingers_of(arm, side):
    """The fingers' first bones of one hand (``side`` 'L' / 'R'): a Body rig's ``<finger>.01.<side>`` on the hand."""
    out = []
    for b in arm.data.bones:
        n = b.name
        if n.endswith(f'.01.{side}') and b.parent is not None and b.parent.name.startswith('hand'):
            out.append(n)
    return out


def set_grip(arm, side, value, key=None):
    """0.24.369 (user: "손가락 쪽 뼈는 내가 한 번에 웅크렸다 폈다 할 수 있게") every finger of one hand curled
    together: ``value`` 1 a fist, 0 as modelled, below 0 spread open; the first joint turns (the others copy it), the
    thumb less.  ``key``: a frame to key it on."""
    for n in fingers_of(arm, side):
        pb = arm.pose.bones[n]
        k = GRIP_THUMB if 'thumb' in n.lower() else 1.0
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = Quaternion(Vector((1, 0, 0)), math.radians(GRIP_MAX) * k * float(value))   # (+X: toward the palm - the bone's Z, measured)
        if key is not None:
            pb.keyframe_insert('rotation_quaternion', frame=key, group=pb.name)


def is_hand(name):
    n = name.lower()
    return n.endswith('_ik') and ('hand' in n or 'wrist' in n or 'claw' in n)


def limb_of(arm, ctrl):
    """The arm an IK control drives: {lower, upper, pole, end, a, b} (bone names, the two lengths), or None."""
    for pb in arm.pose.bones:
        for c in pb.constraints:
            if c.type == 'IK' and c.subtarget == ctrl and pb.parent is not None:
                end = ctrl[:-3] if ctrl.endswith('_ik') else ''
                return dict(lower=pb.name, upper=pb.parent.name, pole=c.pole_subtarget or '',
                            end=end if end in arm.pose.bones else '', a=pb.parent.length, b=pb.length)
    return None


REACH_SOFT = 0.85          # Hand Assist: past this share of the arm's full reach the hand eases to a stop
REACH_MAX = 0.98           # ... it never quite gets to the full stretch (the IK snapping straight)
DRAG = 0.35                # ... how much the hand trails behind its own movement (follow-through)
BEND_MAX = 35.0            # ... the most the hand bends off the forearm (degrees; it never twists against it)
ELBOW_DOWN = 0.25          # ... how much the elbow leans down besides keeping its rest way


def _signed_angle(v1, v2, axis):
    """The angle (radians) turning ``v1`` onto ``v2`` round ``axis`` (both taken square to it)."""
    a1 = v1 - axis * v1.dot(axis)
    a2 = v2 - axis * v2.dot(axis)
    if a1.length < 1e-12 or a2.length < 1e-12:
        return 0.0
    a1.normalize()
    a2.normalize()
    return math.atan2(axis.dot(a1.cross(a2)), max(-1.0, min(1.0, a1.dot(a2))))


def _soft_reach(S_, W, a, b):
    d = W - S_
    n = float(np.linalg.norm(d))
    full = (a + b) * REACH_MAX
    k = REACH_SOFT * full
    if n <= k or n < 1e-9:
        return W
    m = k + (full - k) * math.tanh((n - k) / max(full - k, 1e-9))
    return S_ + d / n * m


def _hand_assist(context, arm, hands, start, L):
    """0.24.367 (user: "손이라고 지정해 놓은 곳은 좀 더 보정이 안 되나, IK로 움직이면 손이 좀 어색할 것 같은데") a hand's
    take made to look like a hand moving: never stretched to the IK's snap (eased short of full reach), the elbow
    kept pointing down / back / out (its pole keyed - no flips), the hand turned along the forearm and trailing a
    little behind its own movement (follow-through), the turn smoothed round the loop.  Keys location (the eased
    point), rotation and the pole; returns {control: arrays} for the loop's extra end frame."""
    S = context.scene
    out = {}
    _shrug(context, arm, hands, start, L)
    sh = {x['bone']: np.zeros((L, 3)) for x, _v, _lb in hands}
    shr = {x['bone']: [Matrix.Identity(3)] * L for x, _v, _lb in hands}     # (the shoulder's turn from rest)
    for i in range(L):
        S.frame_set(start + i)
        context.view_layer.update()
        for x, _v, lb in hands:
            up_b = arm.pose.bones[lb['upper']]
            sh[x['bone']][i] = np.array(up_b.head)
            if up_b.parent is not None:
                shr[x['bone']][i] = up_b.parent.matrix.to_3x3() @ up_b.parent.bone.matrix_local.to_3x3().inverted()
    for x, v, lb in hands:
        a, b = lb['a'], lb['b']
        Sx = sh[x['bone']]
        hand_ = is_hand(x['bone'])
        # (a foot stays where it was put - planted on the ground; only a hand is eased short of its reach)
        W = np.array([_soft_reach(Sx[i], _off_head(Sx[i], np.asarray(v[i], float)), a, b) if hand_ else
                      np.asarray(v[i], float) for i in range(L)])
        # 0.24.368 (user: "꽈배기처럼 꼬였는데 이것도 리밋을 둬야") the elbow put where the upper arm only SWINGS from
        # its rest pose (no roll about itself: the shoulder's skin does not wring) - searched round the circle the
        # elbow can be on; the pole set the IK's own pole offset off it (measured at rest)
        bones_ = arm.data.bones
        S0 = Vector(bones_[lb['upper']].head_local)
        E0 = Vector(bones_[lb['lower']].head_local)
        W0 = Vector(bones_[lb['lower']].tail_local)
        y0 = (E0 - S0).normalized()
        n0 = (E0 - S0).cross(W0 - E0)
        ax0 = (W0 - S0).normalized()
        if lb['pole'] and lb['pole'] in bones_:
            rd = Vector(bones_[lb['pole']].head_local) - (S0 + W0) * 0.5
        else:
            rd = n0.cross(ax0)
        rd = (rd - ax0 * rd.dot(ax0)).normalized()
        ed0 = (E0 - (S0 + ax0 * (E0 - S0).dot(ax0)))
        straight0 = ed0.length < 1e-6 or n0.length < 1e-9
        ed0 = ed0.normalized() if not straight0 else rd
        n0 = n0.normalized() if n0.length > 1e-9 else ax0.orthogonal().normalized()
        delta = _signed_angle(rd, ed0, ax0)            # (the IK's elbow lies this far round from its pole)
        P = np.zeros((L, 3))
        last_ed = None
        for i in range(L):
            Sv, Wv = Vector(Sx[i]), Vector(W[i])
            u = Wv - Sv
            dn = max(u.length, 1e-9)
            u.normalize()
            x_ = (a * a - b * b + dn * dn) / (2 * dn)
            h = math.sqrt(max(a * a - x_ * x_, 0.0))
            R = shr[x['bone']][i]
            yr, nr = (R @ y0).normalized(), (R @ n0).normalized()
            c1 = u.orthogonal().normalized()
            c2 = u.cross(c1).normalized()
            best, best_ed = None, None
            for k in range(72):
                ph = 2 * math.pi * k / 72
                ed = c1 * math.cos(ph) + c2 * math.sin(ph)
                E = Sv + u * x_ + ed * h
                e = (E - Sv).normalized()
                n_act = (E - Sv).cross(Wv - E)
                if n_act.length < 1e-12:
                    continue
                n_pred = yr.rotation_difference(e) @ nr
                err = n_pred.angle(n_act.normalized())
                if last_ed is not None:
                    err += 0.15 * ed.angle(last_ed)
                if best is None or err < best:
                    best, best_ed = err, ed
            if best_ed is None or h < 1e-4 * (a + b):
                best_ed = last_ed if last_ed is not None else (R @ ed0).normalized()
            best_ed = (best_ed - u * best_ed.dot(u)).normalized()
            last_ed = best_ed
            pole_dir = Matrix.Rotation(-delta, 3, u) @ best_ed
            P[i] = np.array((Sv + Wv) * 0.5 + pole_dir * (a + b) * 0.6)
        A = None
        if not hand_:                                 # 0.24.369 a lifted foot's toe dips (by its height), flat down
            hgt = (W[:, 2] - W[:, 2].min()) / max(a + b, 1e-9)
            t_ = np.clip(hgt / TOE_LIFT, 0.0, 1.0)
            A = _smooth((t_ * t_ * (3 - 2 * t_) * TOE_DOWN)[:, None].repeat(3, 1), 1.5)[:, 0]
            A[hgt < 1e-4] = 0.0                       # (on the ground: flat, whatever the smoothing brought)
        out[x['bone']] = dict(W=W, P=P, D=None, lb=lb, A=A, hand=hand_)
    # 1. the eased point and the elbow's pole keyed; 2. the forearm read as the IK makes it, the hand turned along
    for i in range(L):
        S.frame_set(start + i)
        context.view_layer.update()
        for bname, a_ in out.items():
            _key_assist(context, arm, bname, a_, i, start + i, turn=False)
    for bname, a_ in out.items():
        a_['F'] = np.zeros((L, 3))
        a_['MF'] = [None] * L
    for i in range(L):
        S.frame_set(start + i)
        context.view_layer.update()
        for bname, a_ in out.items():
            lo = arm.pose.bones[a_['lb']['lower']]
            f = np.array(lo.tail - lo.head)
            a_['F'][i] = f / max(float(np.linalg.norm(f)), 1e-9)
            a_['MF'][i] = lo.matrix.to_3x3()
    for bname, a_ in out.items():
        W, D, b = a_['W'], a_['F'], a_['lb']['b']
        vel = (np.roll(W, -1, 0) - np.roll(W, 1, 0)) * 0.5
        sp = np.linalg.norm(vel, axis=1, keepdims=True)
        lag = -vel / np.maximum(sp, 1e-9) * np.clip(sp / max(b * 0.25, 1e-9), 0, 1) * DRAG
        D = D + lag
        D = _smooth(D / np.maximum(np.linalg.norm(D, axis=1, keepdims=True), 1e-9), 1.5)
        a_['D'] = D / np.maximum(np.linalg.norm(D, axis=1, keepdims=True), 1e-9)
    for i in range(L):
        S.frame_set(start + i)
        context.view_layer.update()
        for bname, a_ in out.items():
            _key_assist(context, arm, bname, a_, i, start + i, place=False)
    return out


UP_CONE = 20.0             # Hand Assist: the arm kept at least this far (degrees) out from straight up (off the head)
SHRUG_FROM = 80.0          # ... the shoulder starts lifting once the arm is this far up from hanging down (degrees)
SHRUG_SHARE = 0.33         # ... by this share of the arm's lift beyond that (the shoulder blade's turn)
SHRUG_MAX = 30.0           # ... at most (degrees)


def _off_head(S_, W):
    """0.24.368 (user's render: the raised arm pressed into the head) the shoulder-to-hand line kept UP_CONE out from
    straight up, toward the arm's own side."""
    u = W - S_
    n = float(np.linalg.norm(u))
    if n < 1e-9:
        return W
    u = u / n
    up = np.array([0.0, 0.0, 1.0])
    c = float(np.clip(u @ up, -1, 1))
    if c <= math.cos(math.radians(UP_CONE)):
        return W
    side = 1.0 if S_[0] >= 0 else -1.0
    out_ = np.array([side, 0.0, 0.0])
    h = u - up * c
    if np.linalg.norm(h) < 1e-6 or h @ out_ < 0:
        h = out_                                       # (straight up / leaning over the head: out to its side)
    h = h / max(float(np.linalg.norm(h)), 1e-9)
    a = math.radians(UP_CONE)
    return S_ + (up * math.cos(a) + h * math.sin(a)) * n


def _shrug(context, arm, hands, start, L):
    """0.24.368 (user's render: the arm raised over the head crushed the shoulder) the shoulder bone (the upper arm's
    parent) lifted as the arm goes up past the horizontal - SHRUG_SHARE of the lift beyond SHRUG_FROM, at most
    SHRUG_MAX - keyed; not when the shoulder has a take of its own."""
    S = context.scene
    own = {x['bone'] for x, _v, _lb in hands}
    jobs = []
    for x, v, lb in hands:
        if not is_hand(x['bone']):
            continue
        up_b = arm.pose.bones[lb['upper']]
        shb = up_b.parent
        if shb is None or shb.name in own or shb.parent is None:
            continue
        jobs.append((shb, lb, v))
    if not jobs:
        return
    for i in range(L + 1):
        f = start + (i % L) if i < L else start + L
        S.frame_set(f)
        context.view_layer.update()
        for shb, lb, v in jobs:
            shb.rotation_mode = 'QUATERNION'
            shb.rotation_quaternion = Quaternion()
            context.view_layer.update()
            Sp = np.array(arm.pose.bones[lb['upper']].head)
            u = np.asarray(v[i % L], float) - Sp
            n = float(np.linalg.norm(u))
            if n < 1e-9:
                continue
            elev = math.degrees(math.acos(float(np.clip(-(u / n)[2], -1, 1))))   # (0: hanging down, 180: up)
            th = min(SHRUG_MAX, max(0.0, elev - SHRUG_FROM) * SHRUG_SHARE)
            if th > 1e-3:
                M = shb.matrix.copy()
                d = (M.to_3x3() @ Vector((0, 1, 0))).normalized()
                axis = d.cross(Vector((0, 0, 1)))
                if axis.length > 1e-6:
                    R = Matrix.Rotation(math.radians(th), 4, axis.normalized())
                    h = M.translation.copy()
                    M2 = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ M
                    shb.rotation_quaternion = arm.convert_space(pose_bone=shb, matrix=M2, from_space='POSE',
                                                                to_space='LOCAL').to_quaternion()
            shb.keyframe_insert('rotation_quaternion', frame=f, group=shb.name)
        context.view_layer.update()


def _key_assist(context, arm, bname, a_, i, frame, place=True, turn=True):
    pb = arm.pose.bones[bname]
    lb = a_['lb']
    if place:
        if lb['pole'] and lb['pole'] in arm.pose.bones:
            pp = arm.pose.bones[lb['pole']]
            _pose_set(arm, pp, 'MOVE', a_['P'][i])
            pp.keyframe_insert('location', frame=frame, group=pp.name)
        _pose_set(arm, pb, 'MOVE', a_['W'][i])
        pb.keyframe_insert('location', frame=frame, group=pb.name)
    if turn and not a_.get('hand', True) and a_.get('A') is not None:
        # 0.24.369 the foot: its rest turn (flat, pointing as it did - no twist off the knee), the toe dipped by the
        # lift, about the foot's own side axis
        rest = pb.bone.matrix_local.to_3x3()
        side_ax = (rest @ Vector((1, 0, 0))).normalized()
        y = (rest @ Vector((0, 1, 0)))
        sgn = -1.0 if (Matrix.Rotation(0.1, 3, side_ax) @ y).z > y.z else 1.0     # (whichever way dips the toe)
        R = Matrix.Rotation(math.radians(float(a_['A'][i])) * sgn, 3, side_ax)
        M = (R @ rest).to_4x4()
        M.translation = Vector(a_['W'][i])
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = arm.convert_space(pose_bone=pb, matrix=M, from_space='POSE',
                                                   to_space='LOCAL').to_quaternion()
        pb.keyframe_insert('rotation_quaternion', frame=frame, group=pb.name)
        context.view_layer.update()
        return
    if not turn or a_.get('D') is None:
        context.view_layer.update()
        return
    # 0.24.368 the turn: the hand takes the forearm's own turn (its twist too - a hand turned by the rest axis alone
    # rolled against the forearm: the wrist / forearm twisted like a candy wrapper), then bends toward the trail
    # direction by at most BEND_MAX
    lo = arm.data.bones[lb['lower']]
    rel = lo.matrix_local.to_3x3().inverted() @ pb.bone.matrix_local.to_3x3()
    MF = a_['MF'][i]
    yf = (MF @ Vector((0, 1, 0))).normalized()
    want = Vector(a_['D'][i]).normalized()
    ang = yf.angle(want) if want.length > 0 else 0.0
    if ang > math.radians(BEND_MAX):
        want = yf.slerp(want, math.radians(BEND_MAX) / ang)
    q = yf.rotation_difference(want)
    base = MF @ rel                                   # (the hand riding the forearm as at rest)
    yh = (base @ Vector((0, 1, 0))).normalized()
    q2 = yh.rotation_difference((q @ yh).normalized())     # (the bend about the hand's own axis: no twist added)
    M = (q2.to_matrix() @ base).to_4x4()
    M.translation = Vector(a_['W'][i])
    pb.rotation_mode = 'QUATERNION'
    pb.rotation_quaternion = arm.convert_space(pose_bone=pb, matrix=M, from_space='POSE',
                                               to_space='LOCAL').to_quaternion()
    pb.keyframe_insert('rotation_quaternion', frame=frame, group=pb.name)
    context.view_layer.update()


def _fcurves(arm, act):
    """The action's F-curves for this armature (Blender 5's layered actions: through the slot's channelbag)."""
    try:
        from bpy_extras import anim_utils
        cb = anim_utils.action_get_channelbag_for_slot(act, arm.animation_data.action_slot)
        if cb is not None:
            return cb.fcurves
    except (ImportError, AttributeError):
        pass
    return getattr(act, 'fcurves', [])


def _clear_bones(arm, act, bones):
    fcs = _fcurves(arm, act)
    for fc in list(fcs):
        dp = fc.data_path
        for b in bones:
            if dp.startswith(f'pose.bones["{b}"].') and (dp.endswith('location') or dp.endswith('rotation_quaternion')):
                try:
                    fcs.remove(fc)
                except (RuntimeError, ReferenceError):
                    pass
                break


def _cycles(arm, act, bones):
    for fc in _fcurves(arm, act):
        if any(fc.data_path.startswith(f'pose.bones["{b}"].') for b in bones):
            if not any(m.type == 'CYCLES' for m in fc.modifiers):
                fc.modifiers.new('CYCLES')


# ------------------------------------------------------------------------------------------- pointer -> a point
def plane_normal(kind, view_dir):
    """The plane the pointer moves the control on: facing the view, the floor (Z), the side (X), the front (Y)."""
    return {'FLOOR': Vector((0, 0, 1)), 'SIDE': Vector((1, 0, 0)), 'FRONT': Vector((0, 1, 0))}.get(
        kind, Vector(view_dir).normalized())


def pointer_point(origin, direction, anchor, normal):
    """Where the pointer's ray (``origin``, ``direction``; world) meets the plane through ``anchor`` with ``normal``;
    None if it runs along it."""
    d = Vector(direction).normalized()
    n = Vector(normal).normalized()
    den = d.dot(n)
    if abs(den) < 1e-6:
        return None
    t = (Vector(anchor) - Vector(origin)).dot(n) / den
    return Vector(origin) + d * t


# ------------------------------------------------------------------------------------------------- the settings
class MCH_PG_Perform(bpy.types.PropertyGroup):
    start: IntProperty(name='Start', default=1, min=0, description='The loop\'s first frame')
    end: IntProperty(name='End', default=32, min=1, description='The loop\'s last frame')
    rec_speed: FloatProperty(name='Record Speed', default=0.5, min=0.1, max=1.0, subtype='FACTOR',
                             description='How fast the timeline plays while you act (slower: easier to be exact)')
    mode: EnumProperty(name='Mode', default='MOVE', items=[
        ('MOVE', 'Move', 'The control goes where the pointer is (feet, hands, hips)'),
        ('AIM', 'Aim', 'The bone turns to point at the pointer (a tail, the head, the spine)'),
        ('GRIP', 'Grip', 'The fingers of the selected hand curl together: drag down - a fist, up - open (pick the '
                         'hand or one of its fingers)')])
    plane: EnumProperty(name='Plane', default='VIEW', items=[
        ('VIEW', 'View', 'On a plane facing the view, through the control'),
        ('SIDE', 'Side', 'On the side plane (forward / up) through the control - a foot lifting and stepping'),
        ('FLOOR', 'Floor', 'On the floor plane (forward / sideways) through the control'),
        ('FRONT', 'Front', 'On the front plane (sideways / up) through the control')])
    blend: IntProperty(name='Blend', default=6, min=0, max=60,
                       description='Frames at the loop\'s end eased into its start (no jump where it repeats)')
    plant: BoolProperty(name='Plant', default=True,
                        description='Move takes of feet: held still while on the ground (no sliding)')
    copy_to: StringProperty(name='Copy To', description='The control a copy of the selected layer drives')
    copy_phase: FloatProperty(name='Phase', default=0.5, min=0.0, max=1.0, subtype='FACTOR',
                              description='How much of the loop later the copy moves (0.5: half a loop - the other '
                                          'leg)')
    copy_mirror: BoolProperty(name='Mirror', default=True, description='The copy mirrored left <-> right')
    active: StringProperty(name='Layer', description='The layer the Speed / Offset / Amount / Smooth below change')
    grip_l: FloatProperty(name='Left Fingers', default=0.0, min=-0.3, max=1.0, update=lambda self, c: _grip_now(c, 'L'),
                          description='Curl all the left hand\'s fingers now (1 a fist, 0 as modelled, below 0 open)')
    grip_r: FloatProperty(name='Right Fingers', default=0.0, min=-0.3, max=1.0, update=lambda self, c: _grip_now(c, 'R'),
                          description='Curl all the right hand\'s fingers now (1 a fist, 0 as modelled, below 0 open)')


def _grip_now(context, side):
    arm = _rig(context)
    st = settings(context)
    if arm is not None and st is not None:
        set_grip(arm, side, st.grip_l if side == 'L' else st.grip_r)


def side_of(name):
    """'L' / 'R' from a bone name (``hand.L_ik``, ``index.02.R`` ...), or ''."""
    for sd in ('L', 'R'):
        if name.endswith(f'.{sd}') or name.endswith(f'.{sd}_ik') or f'.{sd}.' in name:
            return sd
    return ''


def settings(context):
    return getattr(context.scene, 'mch_perform', None)


def _rig(context):
    from . import rigging
    return rigging.rig_of(context.active_object)


def _control(context, arm):
    pb = context.active_pose_bone
    if pb is not None and pb.id_data is arm:
        return pb
    b = arm.data.bones.active
    return arm.pose.bones.get(b.name) if b is not None else None


# ------------------------------------------------------------------------------------------------- recording
_REC = {}


def _draw_hud(op, context):
    try:
        import blf
        import gpu
        from gpu_extras.batch import batch_for_shader
        if context.region != op.region:
            return
        S = context.scene
        txt = (f'PERFORM  {op.bone}  frame {S.frame_current} / {op.end}   '
               f'{"RECORDING" if op.down else "hold the left button (mouse / pen) and move"}   Esc: stop')
        blf.size(0, 15)
        blf.color(0, 1.0, 0.35 if op.down else 0.9, 0.35 if op.down else 0.9, 1.0)
        blf.position(0, 20, 60, 0)
        blf.draw(0, txt)
    except Exception:
        pass


def _draw_path(op, context):
    try:
        import gpu
        from gpu_extras.batch import batch_for_shader
        if len(op.pts) < 2 or op.mode == 'GRIP':
            return
        M = op.arm.matrix_world
        pts = [tuple(M @ Vector(p[1:])) for p in op.pts]
        sh = gpu.shader.from_builtin('UNIFORM_COLOR')
        b = batch_for_shader(sh, 'LINE_STRIP', {'pos': pts})
        sh.uniform_float('color', (1.0, 0.4, 0.2, 1.0))
        gpu.state.line_width_set(2.0)
        b.draw(sh)
        gpu.state.line_width_set(1.0)
    except Exception:
        pass


class MCH_OT_perform_record(bpy.types.Operator):
    """Act the selected control: the timeline plays (the other layers along); hold the left button and move it - each
    frame kept as this control's layer"""
    bl_idname = 'mch.perform_record'
    bl_label = 'Record'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        arm = _rig(context)
        return arm is not None and context.mode == 'POSE' and _control(context, arm) is not None and \
            context.area is not None and context.area.type == 'VIEW_3D'

    def invoke(self, context, event):
        st = settings(context)
        self.arm = _rig(context)
        pb = _control(context, self.arm)
        self.bone, self.mode = pb.name, st.mode
        self.y0 = None
        if self.mode == 'GRIP':                       # 0.24.369 the hand's fingers, one value
            sd = side_of(pb.name)
            if not sd or not fingers_of(self.arm, sd):
                self.report({'WARNING'}, 'Grip: pick a hand (or one of its fingers) that has finger bones')
                return {'CANCELLED'}
            self.bone = f'grip.{sd}'
        self.start, self.end = int(st.start), max(int(st.start) + 1, int(st.end))
        self.pts, self.down = [], False
        self.region = context.region
        self.rv3d = context.region_data
        S = context.scene
        # the other layers play along (this control's old take left out while it is re-acted)
        old = [x for x in layers(self.arm) if x['name'] == self.bone]
        self.saved = old[0] if old else None
        if old:
            save_layers(self.arm, [x for x in layers(self.arm) if x['name'] != self.bone])
        if layers(self.arm):
            build(context, self.arm, self.start, self.end, st.blend)
        self.pb_name = pb.name
        self.keep_loc = tuple(pb.location)
        self.keep_rot = (pb.rotation_mode, tuple(pb.rotation_quaternion))
        S.frame_set(self.start)
        fps = S.render.fps / max(S.render.fps_base, 1e-6)
        self.step = 1.0 / max(1e-3, fps * float(st.rec_speed))
        self.t0 = time.perf_counter()
        self.timer = context.window_manager.event_timer_add(min(self.step, 0.02), window=context.window)
        self.hud = bpy.types.SpaceView3D.draw_handler_add(_draw_hud, (self, context), 'WINDOW', 'POST_PIXEL')
        self.path = bpy.types.SpaceView3D.draw_handler_add(_draw_path, (self, context), 'WINDOW', 'POST_VIEW')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _point(self, context, event):
        from bpy_extras import view3d_utils
        xy = (event.mouse_region_x, event.mouse_region_y)
        o = view3d_utils.region_2d_to_origin_3d(self.region, self.rv3d, xy)
        d = view3d_utils.region_2d_to_vector_3d(self.region, self.rv3d, xy)
        st = settings(context)
        pb = self.arm.pose.bones[self.bone]
        M = self.arm.matrix_world
        anchor = M @ (pb.head if self.mode == 'MOVE' else pb.tail)
        view = self.rv3d.view_rotation @ Vector((0, 0, -1))
        n = plane_normal(st.plane, view)
        if st.plane != 'VIEW':
            n = (M.to_3x3() @ n).normalized()
        p = pointer_point(o, d, anchor, n)
        return None if p is None else M.inverted() @ p

    def modal(self, context, event):
        context.area.tag_redraw()
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            return self._finish(context, keep=bool(self.pts))
        if event.type == 'LEFTMOUSE':
            self.down = event.value == 'PRESS'
            if self.down:
                self._sample(context, event)
            return {'RUNNING_MODAL'}
        if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE', 'PEN'} and self.down:
            self._sample(context, event)
            return {'RUNNING_MODAL'}
        if event.type == 'TIMER':
            # (the frame from the time gone by, not one a tick: a slow redraw must not stretch the take - frames it
            #  skips are filled in between the samples)
            S = context.scene
            f = self.start + int((time.perf_counter() - self.t0) / self.step)
            if f > self.end:
                return self._finish(context, keep=bool(self.pts))
            if f != S.frame_current:
                S.frame_set(f)
                if self.down:
                    self._sample(context, event)
            return {'RUNNING_MODAL'}
        return {'RUNNING_MODAL'} if event.type in {'LEFTMOUSE', 'MOUSEMOVE'} else {'PASS_THROUGH'}

    def _sample(self, context, event):
        if self.mode == 'GRIP':                       # (down: a fist, up: open; a quarter of the view's height)
            y = event.mouse_region_y
            if self.y0 is None:
                self.y0 = y
            val = max(-0.3, min(1.0, (self.y0 - y) / max(1.0, self.region.height * 0.25)))
            f = self.start + (time.perf_counter() - self.t0) / self.step
            self.pts.append([f, val, 0.0, 0.0])
            set_grip(self.arm, self.bone[-1], val)
            return
        p = self._point(context, event)
        if p is None:
            return
        # (the time it was there, in frames - every pointer move kept, however slow the view redraws)
        f = self.start + (time.perf_counter() - self.t0) / self.step
        if self.pts and abs(self.pts[-1][0] - f) < 1e-3:
            self.pts[-1] = [f, p.x, p.y, p.z]
        else:
            self.pts.append([f, p.x, p.y, p.z])
        pb = self.arm.pose.bones[self.bone]
        _pose_set(self.arm, pb, self.mode, (p.x, p.y, p.z))      # (the control follows while acting)

    def _finish(self, context, keep):
        wm = context.window_manager
        wm.event_timer_remove(self.timer)
        bpy.types.SpaceView3D.draw_handler_remove(self.hud, 'WINDOW')
        bpy.types.SpaceView3D.draw_handler_remove(self.path, 'WINDOW')
        st = settings(context)
        if keep:
            put_layer(self.arm, new_layer(self.bone, self.mode, self.pts, plant=bool(st.plant)
                                          and self.mode == 'MOVE' and 'foot' in self.bone.lower()))
            st.active = self.bone
        elif self.saved is not None:
            put_layer(self.arm, self.saved)
        act, n = build(context, self.arm, self.start, self.end, st.blend)
        context.scene.frame_set(self.start)
        self.report({'INFO'}, f'Perform: {self.bone} {"recorded" if keep else "unchanged"} ({len(self.pts)} frames); '
                              f'{n} layer(s) in {act.name}')
        return {'FINISHED'}


class MCH_OT_perform_build(bpy.types.Operator):
    """Key every layer again (after changing Speed / Offset / Amount / Smooth / Blend or the loop range)"""
    bl_idname = 'mch.perform_build'
    bl_label = 'Build'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        arm = _rig(context)
        return arm is not None and bool(layers(arm))

    def execute(self, context):
        st = settings(context)
        arm = _rig(context)
        act, n = build(context, arm, st.start, st.end, st.blend)
        self.report({'INFO'}, f'Perform: {n} layer(s) keyed into {act.name}, frames {st.start} - {st.end} (a loop)')
        return {'FINISHED'}


class MCH_OT_perform_layer(bpy.types.Operator):
    """Change a layer: Speed / Offset / Amount / Smooth, mute, delete"""
    bl_idname = 'mch.perform_layer'
    bl_label = 'Layer'
    bl_options = {'REGISTER', 'UNDO'}
    name: StringProperty()
    action: EnumProperty(items=[('SELECT', 'Select', ''), ('MUTE', 'Mute', ''), ('DELETE', 'Delete', ''),
                                ('SET', 'Set', '')], default='SELECT')
    key: StringProperty()
    value: FloatProperty()

    def execute(self, context):
        arm = _rig(context)
        st = settings(context)
        if arm is None:
            return {'CANCELLED'}
        if self.action == 'DELETE':
            drop_layer(arm, self.name)
        else:
            ls = layers(arm)
            for x in ls:
                if x['name'] == self.name:
                    if self.action == 'MUTE':
                        x['mute'] = not x.get('mute')
                    elif self.action == 'SET' and self.key in {'speed', 'offset', 'amount', 'smooth'}:
                        x[self.key] = float(self.value)
                    elif self.action == 'SET' and self.key in {'plant', 'assist'}:
                        x[self.key] = bool(self.value)
            save_layers(arm, ls)
            st.active = self.name
            if self.action == 'SELECT':
                return {'FINISHED'}
        if layers(arm):
            build(context, arm, st.start, st.end, st.blend)
        return {'FINISHED'}


class MCH_OT_perform_copy(bpy.types.Operator):
    """The selected layer onto another control (Copy To), Phase of the loop later, mirrored if asked - a spider's legs
    from one acted leg"""
    bl_idname = 'mch.perform_copy'
    bl_label = 'Copy Layer'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        arm = _rig(context)
        st = settings(context)
        return arm is not None and st is not None and any(
            x['name'] == st.active and (st.copy_to in arm.pose.bones or x.get('mode') == 'GRIP') for x in layers(arm))

    def execute(self, context):
        arm = _rig(context)
        st = settings(context)
        src = next(x for x in layers(arm) if x['name'] == st.active)
        if src.get('src'):
            src = next((x for x in layers(arm) if x['name'] == src['src'].get('from')), src)
        if src.get('mode') == 'GRIP':                 # (a grip: the other hand's fingers, Phase later)
            other = 'R' if src['bone'].endswith('L') else 'L'
            L_ = max(1, int(st.end) - int(st.start) + 1)
            sm = [[st.start + ((q[0] - st.start + st.copy_phase * L_) % L_), q[1], q[2], q[3]] for q in src['samples']]
            put_layer(arm, new_layer(f'grip.{other}', 'GRIP', sm, smooth=src.get('smooth', 0.3)))
            build(context, arm, st.start, st.end, st.blend)
            self.report({'INFO'}, f'Perform: grip.{other} copies {src["name"]}')
            return {'FINISHED'}
        layer = new_layer(st.copy_to, src.get('mode', 'MOVE'), [])
        layer['src'] = {'from': src['name'], 'phase': float(st.copy_phase), 'mirror': bool(st.copy_mirror)}
        layer['plant'] = bool(src.get('plant'))
        put_layer(arm, layer)
        act, n = build(context, arm, st.start, st.end, st.blend)
        self.report({'INFO'}, f'Perform: {st.copy_to} copies {src["name"]} ({st.copy_phase:.2f} of the loop later'
                              f'{", mirrored" if st.copy_mirror else ""})')
        return {'FINISHED'}


def leg_controls(arm, src):
    """The other IK controls of the same kind as ``src`` (feet with feet, hands with hands, a guide rig's legs with
    legs): each with its phase in an alternating gait and whether it is on the other side.  A leg's place is its
    rest point: front-to-back along Y (rank), the side by X; neighbours along a side and across the body alternate
    (a spider's alternating tetrapod, a quadruped's trot, the other foot of a biped)."""
    def kind(n):
        n = n.lower()
        return 'hand' if 'hand' in n or 'arm' in n else 'foot'
    k = kind(src)
    ctl = [b.name for b in arm.data.bones if b.name.endswith('_ik') and kind(b.name) == k]
    if src not in ctl:
        return []
    P = {n: Vector(arm.data.bones[n].head_local) for n in ctl}
    sx = P[src].x

    def side(n):
        return 0 if abs(P[n].x) < 1e-4 else (1 if P[n].x > 0 else -1)
    sides = {}
    for n in ctl:
        sides.setdefault(side(n), []).append(n)
    rank = {}
    for sd, ns in sides.items():
        for i, n in enumerate(sorted(ns, key=lambda q: P[q].y)):
            rank[n] = i
    me = (rank[src] + (0 if side(src) >= 0 else 1)) % 2
    out = []
    for n in ctl:
        if n == src:
            continue
        par = (rank[n] + (0 if side(n) >= 0 else 1)) % 2
        out.append((n, 0.5 if par != me else 0.0, side(n) != side(src) and abs(sx) > 1e-4))
    return out


class MCH_OT_perform_copy_all(bpy.types.Operator):
    """The selected layer onto every other leg (or hand) control: neighbours half a loop apart (spider, quadruped,
    biped alike), the other side mirrored"""
    bl_idname = 'mch.perform_copy_all'
    bl_label = 'Copy to All Legs'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        arm = _rig(context)
        st = settings(context)
        return arm is not None and st is not None and any(x['name'] == st.active and not x.get('src')
                                                          for x in layers(arm))

    def execute(self, context):
        arm = _rig(context)
        st = settings(context)
        src = next(x for x in layers(arm) if x['name'] == st.active)
        got = leg_controls(arm, src['bone'])
        if not got:
            self.report({'WARNING'}, f'Perform: no other IK controls like {src["bone"]}')
            return {'CANCELLED'}
        for n, ph, mir in got:
            layer = new_layer(n, src.get('mode', 'MOVE'), [])
            layer['src'] = {'from': src['name'], 'phase': ph, 'mirror': mir}
            layer['plant'] = bool(src.get('plant'))
            put_layer(arm, layer)
        build(context, arm, st.start, st.end, st.blend)
        self.report({'INFO'}, f'Perform: {src["name"]} copied to {len(got)} controls ' +
                    ', '.join(f'{n} {ph:g}{" mirrored" if m else ""}' for n, ph, m in got))
        return {'FINISHED'}


# ----------------------------------------------------------------------------------------------------- the panel
def draw(layout, context):
    st = settings(context)
    arm = _rig(context)
    if st is None or arm is None:
        return
    box = layout.box()
    box.label(text='PERFORM  (act each part with the mouse / pen)', icon='REC')
    r = box.row(align=True)
    r.prop(st, 'start')
    r.prop(st, 'end')
    r.prop(st, 'blend')
    r = box.row(align=True)
    r.prop(st, 'mode', expand=True)
    r = box.row(align=True)
    r.prop(st, 'plane', text='')
    r.prop(st, 'rec_speed', slider=True)
    if fingers_of(arm, 'L') or fingers_of(arm, 'R'):      # 0.24.369 all the fingers of a hand at once
        r = box.row(align=True)
        r.prop(st, 'grip_l', slider=True)
        r.prop(st, 'grip_r', slider=True)
    pb = _control(context, arm) if context.mode == 'POSE' else None
    r = box.row(align=True)
    r.scale_y = 1.3
    rec = (f'Record Grip ({side_of(pb.name) or "?"} hand)' if pb and st.mode == 'GRIP' else
           f'Record {pb.name}' if pb else 'Record (Pose Mode: pick a control)')
    r.operator('mch.perform_record', text=rec, icon='REC')
    r.prop(st, 'plant', toggle=True)
    ls = layers(arm)
    if not ls:
        box.label(text='Pose Mode: select a control (foot / hand IK, hips, tail ...), Record, hold left button and move',
                  icon='INFO')
        return
    col = box.column(align=True)
    for x in ls:
        rr = col.row(align=True)
        on = x['name'] == st.active
        rr.operator('mch.perform_layer', text=x['name'] + (f'  <- {x["src"]["from"]}' if x.get('src') else ''),
                    depress=on, icon='RADIOBUT_ON' if on else 'RADIOBUT_OFF').name = x['name']
        op = rr.operator('mch.perform_layer', text='', icon='HIDE_ON' if x.get('mute') else 'HIDE_OFF')
        op.name, op.action = x['name'], 'MUTE'
        op = rr.operator('mch.perform_layer', text='', icon='X')
        op.name, op.action = x['name'], 'DELETE'
    cur = next((x for x in ls if x['name'] == st.active), None)
    if cur is not None and not cur.get('src'):
        g = box.grid_flow(columns=2, align=True)
        for key, lab, vals in (('speed', 'Speed', (0.5, 1.0, 2.0)), ('offset', 'Offset', (-4.0, 0.0, 4.0)),
                               ('amount', 'Amount', (0.5, 1.0, 1.5)), ('smooth', 'Smooth', (0.0, 0.3, 1.0))):
            rr = g.row(align=True)
            rr.label(text=f'{lab} {cur.get(key, 0):.2f}')
            for v in vals:
                op = rr.operator('mch.perform_layer', text=f'{v:g}')
                op.name, op.action, op.key, op.value = cur['name'], 'SET', key, v
    if cur is not None and (is_hand(cur['bone']) or is_foot(cur['bone'])):       # 0.24.367 / 0.24.369 Assist
        on = cur.get('assist', True)
        op = box.operator('mch.perform_layer', text=('Hand' if is_hand(cur['bone']) else 'Foot') + ' Assist: ' +
                          ('On' if on else 'Off'), depress=on,
                          icon='VIEW_PAN')
        op.name, op.action, op.key, op.value = cur['name'], 'SET', 'assist', 0.0 if on else 1.0
    r = box.row(align=True)
    r.prop_search(st, 'copy_to', arm.pose, 'bones', text='Copy To')
    r = box.row(align=True)
    r.prop(st, 'copy_phase', slider=True)
    r.prop(st, 'copy_mirror', toggle=True)
    r.operator('mch.perform_copy', text='Copy', icon='DUPLICATE')
    r = box.row(align=True)
    r.operator('mch.perform_copy_all', text='Copy to All Legs', icon='MOD_ARRAY')
    r.operator('mch.perform_build', text='Build Loop', icon='FILE_REFRESH')


CLASSES = (MCH_PG_Perform, MCH_OT_perform_record, MCH_OT_perform_build, MCH_OT_perform_layer, MCH_OT_perform_copy,
           MCH_OT_perform_copy_all)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.mch_perform = bpy.props.PointerProperty(type=MCH_PG_Perform)


def unregister():
    if hasattr(bpy.types.Scene, 'mch_perform'):
        del bpy.types.Scene.mch_perform
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
