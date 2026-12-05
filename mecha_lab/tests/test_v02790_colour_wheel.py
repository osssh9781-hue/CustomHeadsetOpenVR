"""0.24.400 (user: "컬러 피커들이 다 슬라이더로 바뀌었던데 원형 컬러 피커도 같이 나오는 걸로 - 슬라이더도 냅두고"): the side
panel's colour picker shows the colour wheel above the Hue / Saturation / Value bars (they stay); a press / drag on the
wheel sets hue (round it) and saturation (out from the middle), the value kept; Esc puts the colour back; the bars
read what the wheel set."""
import math
import types

from _harness import bpy, check, fresh, summary

import mecha_lab
from mecha_lab import color_pick as cp, live_ref, quick_hud, side_panel as sp  # noqa: E402

fresh()
mecha_lab.register()
C = bpy.context
bpy.ops.mesh.primitive_cube_add()
C.window_manager.mch_side_page = 'HDRI'
sp.FOLDED.discard('MATERIAL:background_colour')


def items():
    out, _h = sp.content(C, 'CUT', 0, 300, 1.0)
    return out


sw = next(i for i in items() if i.kind == 'swatch' and i.label == 'Colour')
cp.inline_open(sw.ref, sw.prop)
its = items()
wh = [i for i in its if i.kind == 'cwheel']
labels = [i.label for i in its]
check('open: one colour wheel, the bars (Hue / Saturation / Value) still there under it',
      len(wh) == 1 and all(n in labels for n in ('Hue', 'Saturation', 'Value', 'Pick (eyedropper)', 'Done'))
      and its[its.index(wh[0]) + 1].label == 'Hue' and wh[0].y > its[its.index(wh[0]) + 1].y)
w = wh[0]
check('the wheel is round (as wide as high), inside the panel, and edits that swatch\'s colour',
      abs(w.w - w.h) < 1e-6 and w.w > 100 and w.x >= 0 and w.x + w.w <= 300 and w.prop == sw.prop
      and live_ref.resolve(w.ref) == live_ref.resolve(sw.ref))
data = live_ref.resolve(sw.ref)
setattr(data, sw.prop, (0.2, 0.2, 0.2) + tuple(getattr(data, sw.prop))[3:])
v0 = cp.hsv_of(data, sw.prop)[2]
cx, cy, r = w.x + w.w / 2, w.y + w.h / 2, w.w / 2


def ev(mx, my, type_='MOUSEMOVE', value='NOTHING'):
    return types.SimpleNamespace(mouse_region_x=mx, mouse_region_y=my, type=type_, value=value)


op = types.SimpleNamespace(ui_item=w)
quick_hud.MCH_OT_quick_hud_press._wheel(op, C, ev(cx + r, cy))
h, s, v = cp.hsv_of(data, sw.prop)
check(f'pressed on the right rim: red, full (hue {h:.3f}, sat {s:.3f}), the value kept ({v:.3f} = {v0:.3f})',
      (h < 0.01 or h > 0.99) and s > 0.98 and abs(v - v0) < 0.01)
a = 2 * math.pi / 3
quick_hud.MCH_OT_quick_hud_press._wheel(op, C, ev(cx + math.cos(a) * r * 0.5, cy + math.sin(a) * r * 0.5))
h, s, v = cp.hsv_of(data, sw.prop)
check(f'dragged to 120 degrees, half way out: green, half saturated ({h:.3f}, {s:.3f})',
      abs(h - 1 / 3) < 0.01 and abs(s - 0.5) < 0.02 and abs(v - v0) < 0.01)
wm = C.window_manager
check('the bars read what the wheel set', abs(wm.mch_pick_h - 1 / 3) < 0.01 and abs(wm.mch_pick_s - 0.5) < 0.02)
quick_hud.MCH_OT_quick_hud_press._wheel(op, C, ev(cx + r * 3, cy))
check('dragged past the rim: full saturation (no jump)', cp.hsv_of(data, sw.prop)[1] > 0.98)
init = (0.2, 0.2, 0.2) + tuple(getattr(data, sw.prop))[3:]
op2 = types.SimpleNamespace(ui_item=w, init=init, _wheel=lambda c, e: None)
res = quick_hud.MCH_OT_quick_hud_press._modal_wheel(op2, C, ev(0, 0, 'ESC', 'PRESS'))
check('Esc: the colour back as it was', res == {'CANCELLED'} and
      max(abs(a_ - b_) for a_, b_ in zip(getattr(data, sw.prop), init)) < 1e-6)
setattr(data, sw.prop, (0.0, 0.0, 0.0) + tuple(getattr(data, sw.prop))[3:])
quick_hud.MCH_OT_quick_hud_press._wheel(op, C, ev(cx + r, cy))
check('a black colour: the wheel makes it bright enough to see (else nothing would change)',
      cp.hsv_of(data, sw.prop)[2] > 0.99)
bpy.ops.mch.color_inline_close()
check('Done: the wheel goes with the bars', not [i for i in items() if i.kind == 'cwheel'])
# the dialog picker (the Blender panel) keeps its own wheel and bars
import inspect
src = inspect.getsource(cp.draw)
check('the pop-up picker still has Blender\'s own wheel and the bars',
      'template_color_picker' in src and 'mch_pick_h' in src)
summary()
