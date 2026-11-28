"""0.24.366 Rig > Guides (user: "지금은 그리면 내부로 선이 막 들어가서 지지직 그어진 게 나오는데 표면에 그리게", "내가 뼈를
하나하나 띄워서 그리는 옵션"): a line can be drawn On the Surface (it lies on the skin; the bones go into the middle of
the body under it), and One Stroke = One Bone (each stroke one bone, strokes drawn on from the last one's end chained,
the joints exactly where they meet).  Lines drawn before (through the body) work as they did."""
import json

import numpy as np
from mathutils import Vector
from _harness import bpy, check, fresh, summary

import mecha_lab
import kaiju_mesh as km
from mecha_lab import rig_guides as rgd, rigging as rg  # noqa: E402

mecha_lab.register(); fresh()
C = bpy.context
S = C.scene
ob = km.make(C)
K = {k: np.array(v, float) for k, v in km.SKELETON.items()}
st = S.mch_rig
check('the options: Draw On the Surface (default) / Through the Body, One Stroke = One Bone (off)',
      st.guide_place == 'SURFACE' and not st.guide_each)
Mi = ob.matrix_world.inverted()


def skin(p, up=(0.0, 0.0, 1.0)):
    """The skin above an inner point (a ray from far above it, as a view from the top would hit it)."""
    o = Vector(tuple(np.asarray(p) + np.array(up) * 50.0))
    d = Vector(tuple(-np.array(up)))
    ok, loc, _n, _i = ob.ray_cast(Mi @ o, (Mi.to_3x3() @ d).normalized())
    return np.array(tuple(ob.matrix_world @ loc)) if ok else np.asarray(p)


def seg(a, b, n=10):
    return np.array([K[a] * (1 - t) + K[b] * t for t in np.linspace(0, 1, n + 1)])


# 1 On the Surface: a body line drawn on the back comes into the middle of the body
body_in = np.vstack([seg('pelvis', 'chest'), seg('chest', 'neck')[1:]])
body_skin = np.array([skin(p) for p in body_in])
# (as the drawing tool does it: each point's view ray from above, the middle of the body along it)
bvh = rgd.body_bvh(ob)
rays, prev = [], None
for q in body_in:
    o, d = q + np.array([0.0, 0.0, 50.0]), np.array([0.0, 0.0, -1.0])
    sp = rgd.pick_span(rgd.body_spans(ob, o, d), tuple(o), tuple(d), prev)
    t = rgd.deepest(bvh, o, d, sp)
    rays.append((o, d, sp, t))
    prev = o + d * t
rgd.add_stroke(C, ob, body_skin, 'BODY', 'SURFACE', inner=rgd.even_depths(rays))
P = rgd.strokes(ob, inner=True)[0]
raw = rgd.strokes(ob)[0]
lift = float(np.mean(raw[:, 2] - body_in[:, 2]))


def middle(p):
    """Half way between the skin above and the skin below (the body's own middle there)."""
    top = skin(p)
    bot = skin(p, up=(0.0, 0.0, -1.0))
    return 0.5 * (top + bot)


mid = np.array([middle(p) for p in body_in])
err = float(np.mean(np.abs(P[:, 2] - mid[:, 2])))
check(f'a line on the skin ({lift * 100:.0f} cm above the spine) is shown on the skin and made into bones in the middle '
      f'of the body (mean {err * 100:.1f} cm off half way through it)', lift > 0.05 and err < 0.25 * lift)
zig = float(np.max(np.abs(np.diff(P[:, 2], 2)))) if len(P) > 2 else 0.0
check(f'... evened along the line: no zigzag (the largest bend in height {zig * 100:.1f} cm)', zig < 0.05)
bpy.ops.mch.rig_guide_edit(mode='ALL') if rgd.guides_of(ob) is not None else None
for o in list(C.selected_objects):
    o.select_set(False)
ob.select_set(True); C.view_layer.objects.active = ob
if rgd.guides_of(ob) is not None:
    g = rgd.guides_of(ob)
    g.data.splines.clear()

# 2 One Stroke = One Bone: the body as 3 strokes, each leg as 3 strokes (hip-knee, knee-ankle, ankle-toe), the joints
# where the strokes meet
strokes = [('BODY', 'pelvis', 'chest'), ('BODY', 'chest', 'neck'), ('BODY', 'neck', 'head')]
for s in 'LR':
    strokes += [('LEG', f'hip.{s}', f'knee.{s}'), ('LEG', f'knee.{s}', f'ankle.{s}'), ('LEG', f'ankle.{s}', f'toe.{s}')]
strokes += [('BONES', 'tail1', 'tail2'), ('BONES', 'tail2', 'tail3')]
for kind, a, b in strokes:
    rgd.add_stroke(C, ob, seg(a, b, 6), kind, 'MIDDLE', True)
check(f'{len(strokes)} strokes kept with their One Stroke = One Bone mark',
      rgd.line_each(ob) == [True] * len(strokes) and len(rgd.strokes(ob)) == len(strokes))
st.kind, st.bind = 'GUIDE', False
r = bpy.ops.mch.rig_make()
arm = C.active_object
legs = json.loads(arm['mch_legs'])
deform = [b for b in arm.data.bones if b.use_deform]
check(f'Make Rig: {len(legs)} legs from the leg strokes, {len(deform)} deforming bones', r == {'FINISHED'}
      and rg.is_rig(arm) and len(legs) == 2)
heads = [np.array(b.head_local) for b in deform]
want = ['chest', 'neck', 'knee.L', 'ankle.L', 'knee.R', 'ankle.R', 'tail2']
off = {k: min(float(np.linalg.norm(h - K[k])) for h in heads) for k in want}
check(f'a joint exactly where two strokes meet (largest {max(off.values()) * 1000:.1f} mm off)',
      max(off.values()) < 1e-3, off)
for base in legs:
    names = sorted(n for n in arm.data.bones.keys() if n.startswith(base + '.') and n[len(base) + 1:].isdigit())
    check(f'{base}: one bone per stroke ({len(names)} bones from 3 strokes), IK on its foot',
          len(names) == 3 and base + '.foot_ik' in arm.data.bones)
summary()
