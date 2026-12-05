"""0.24.398 Bars (user: "창살이랑 프레임이랑 똑같은 두께 똑같은 모양으로 해줘"): the frame is a bar too - as thick as the
bars, round or square like them, its outer side on the drawn outline; the bars end inside it.  Flat Band (the old
frame) and No Frame stay as choices."""
import math

import bmesh
from _harness import bpy, check, fresh, non_manifold, summary
from mathutils import Quaternion

import mecha_lab
from mecha_lab import base_mesh as bm_mod, core_geometry as cg

TOP = cg.OrthoProjector(Quaternion())
C = bpy.context
mecha_lab.register()
BOX = [(300, 300), (700, 300), (700, 700), (300, 700)]


def make(loops, **kw):
    fresh()
    C.scene.cursor.location = (0, 0, 0)
    C.scene.mch_settings.mch_active_tool = 'BASE'
    s = C.scene.mch_base
    s.profile, s.sketch = 'BARS', False
    for k, v in kw.items():
        setattr(s, k, v)
    before = set(bpy.data.objects)
    msg = bm_mod.perform_base(C, loops, TOP)
    new = [o for o in bpy.data.objects if o not in before]
    return (new[0] if len(new) == 1 else None), msg


def pieces(ob):
    """[(verts in world)] per connected piece."""
    b = bmesh.new()
    b.from_mesh(ob.data)
    b.verts.ensure_lookup_table()
    seen, out = set(), []
    for v in b.verts:
        if v.index in seen:
            continue
        st, grp = [v], []
        seen.add(v.index)
        while st:
            w = st.pop()
            grp.append(ob.matrix_world @ w.co)
            for e in w.link_edges:
                o = e.other_vert(w)
                if o.index not in seen:
                    seen.add(o.index)
                    st.append(o)
        out.append(grp)
    b.free()
    return out


def span(vs, i):
    return max(v[i] for v in vs) - min(v[i] for v in vs)


check('the frame is "Like the Bars" at first', C.scene.mch_base.bars_frame_style == 'BAR')
ob, msg = make([BOX])
s = ob.mch_base if ob else None
check('a box: bars with a bar-like frame, every piece closed', ob is not None and non_manifold(ob) == 0
      and s.last_error == '', (msg, s and s.last_error))
ps = pieces(ob)
frame = max(ps, key=lambda g: span(g, 0) * span(g, 1))
bars = [g for g in ps if g is not frame]
t = s.bars_thick
tb = span(bars[0], 2) if bars else 0.0
check(f'the frame is as thick as a bar: depth {span(frame, 2):.4f} = a bar\'s {tb:.4f} (Bar Thickness {t:.4f}, 10 sides)',
      bars and abs(span(frame, 2) - tb) < 1e-5 and abs(tb - t) < t * 0.06, (span(frame, 2), tb))
check('... every bar the same', bars and all(abs(span(g, 2) - tb) < 1e-5 for g in bars),
      [round(span(g, 2), 4) for g in bars[:3]])
zf = (max(v.z for v in frame) + min(v.z for v in frame)) / 2
zb = (max(v.z for v in bars[0]) + min(v.z for v in bars[0])) / 2
check('... frame and bars at the same height (their middles line up)', abs(zf - zb) < 1e-4, (zf, zb))
zmin = min(v.z for g in ps for v in g)
check(f'everything lies ON the drawn plane (lowest point z {zmin:.4f}, not floating at half the Height)',
      -1e-4 < zmin < t * 0.05, zmin)
W = span(frame, 0)
check(f'the frame\'s outer side is the drawn outline ({W:.3f} wide = the drawn 4.0)', abs(W - 4.0) < 0.01, W)
# the frame's side seen from the top: one bar thick (the drawn box's inner hole is W - 2t)
inner_x = min(v.x for v in frame if v.x > 0)
check(f'the frame is one bar wide from above (inner edge at {inner_x:.4f} = 2 - {t})', abs(inner_x - (2.0 - t)) < t * 0.05,
      inner_x)
ends_in = all(min(v.y for v in g) <= -2.0 + t * 0.75 and max(v.y for v in g) >= 2.0 - t * 0.75 for g in bars)
check('the bars reach into the frame (they touch it, nothing floats)', ends_in)
check('... and nothing sticks out of the drawn box', all(abs(v.x) <= 2.0 + 1e-4 and abs(v.y) <= 2.0 + 1e-4 for g in ps for v in g))
# round frame like round bars: verts per ring; square bars -> a square frame
nv_round = len(frame)
s.bars_round = False
ps2 = pieces(ob)
fr2 = max(ps2, key=lambda g: span(g, 0) * span(g, 1))
check(f'square bars -> a square frame too ({nv_round} -> {len(fr2)} verts), closed, still bar-thick',
      len(fr2) * 10 == nv_round * 4 and non_manifold(ob) == 0 and abs(span(fr2, 2) - t) < t * 0.01,
      (nv_round, len(fr2), span(fr2, 2)))
s.bars_round = True
# live thickness: the frame follows
s.bars_thick = t * 2
ps3 = pieces(ob)
fr3 = max(ps3, key=lambda g: span(g, 0) * span(g, 1))
check('live Bar Thickness x2: the frame gets thicker with the bars', abs(span(fr3, 2) - 2 * tb) < t * 0.02
      and non_manifold(ob) == 0, span(fr3, 2))
s.bars_thick = t
# Flat Band: the old frame (Frame Width wide, Height deep)
s.bars_frame_style = 'BAND'
ps4 = pieces(ob)
fr4 = max(ps4, key=lambda g: span(g, 0) * span(g, 1))
check('Flat Band: the old frame (Height deep)', abs(span(fr4, 2) - s.height) < 1e-4 and s.last_error == '',
      span(fr4, 2))
s.bars_frame_style = 'NONE'
ps5 = pieces(ob)
check('No Frame: only the bars', len(ps5) == len(ps) - 1 and s.last_error == '', (len(ps5), len(ps)))
s.bars_frame_style = 'BAR'
# a round lasso area, a hole, the Cross / Diamond grids
circ = [(500 + 200 * math.cos(a * math.tau / 40), 500 + 200 * math.sin(a * math.tau / 40)) for a in range(40)]
obc, msg = make([circ])
check('a round area: a round bar frame + bars, closed', obc is not None and non_manifold(obc) == 0
      and obc.mch_base.last_error == '', msg)
obh, msg = make([BOX, [(450, 450), (550, 450), (550, 550), (450, 550)]])
check('an area with a hole: a bar ring round the hole too, closed', obh is not None and non_manifold(obh) == 0
      and len(pieces(obh)) >= 4, msg)
for style in ('CROSS', 'DIAMOND'):
    obs, msg = make([BOX], bars_style=style)
    check(f'{style} grid with the bar frame: closed, no error', obs is not None and non_manifold(obs) == 0
          and obs.mch_base.last_error == '', msg)
# a free-hand stroke outline (many close points, a sharp corner)
star = []
for a in range(10):
    r = 200 if a % 2 == 0 else 90
    star.append((500 + r * math.cos(a * math.tau / 10), 500 + r * math.sin(a * math.tau / 10)))
obst, msg = make([star])
check('a star (sharp corners): the frame follows it, closed', obst is not None and non_manifold(obst) == 0, msg)
try:
    obt, msg = make([BOX], bars_thick=5.0)
    msg = obt.mch_base.last_error if obt else msg
except cg.CutError as ex:
    obt, msg = None, str(ex)
check('a bar thicker than the shape: a message (Bar Thickness), not a crash', 'Bar Thickness' in msg, msg)
ob, _m = make([BOX])
ob.mch_base.bars_thick = 5.0
check('... the same set live: an error message, the object kept', 'Bar Thickness' in ob.mch_base.last_error,
      ob.mch_base.last_error)
ob.mch_base.bars_thick = 0.025
check('... back to a good thickness: the error clears', ob.mch_base.last_error == '' and non_manifold(ob) == 0)
check('the frame choice is carried and saved with the others',
      'bars_frame_style' in bm_mod.SETTING_KEYS and 'bars_frame_style' in bm_mod.CARRY_KEYS)
summary()
