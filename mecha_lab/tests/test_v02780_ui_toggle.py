"""0.24.388 (user: "메카랩 UI 한 번에 껐다 켜는 버튼도 만들어 줘, 왼쪽 위에"): a button in the top left corner turns every
Mecha Lab card off (only it stays) and back on."""
import bpy
from _harness import check, fresh, summary

import mecha_lab
from mecha_lab import ui_bars

fresh()
mecha_lab.register()
C = bpy.context


class R:
    width, height = 1920, 1080


from mecha_lab.mecha_menu import Item  # noqa: E402
ui_bars.ts.is_mecha_workspace = lambda w: True   # (the MECHA LAB screen)
ui_bars._build_all_cards = lambda c, r, k: [Item('card', 500, 500, 100, 100) for _ in range(6)]   # (no window here)


items = ui_bars._build_all(C, R, 1.0)
tog = [i for i in items if i.action == ('op', 'mch.ui_toggle', {})]
check(f'UI on: the cards ({len(items)} items) and the toggle in the top left ({[(t.label, round(t.x), round(t.y)) for t in tog]})',
      len(items) > 5 and len(tog) == 1 and tog[0].x < 200 and tog[0].y + tog[0].h > 1080 - 120 and tog[0].label == 'Mecha UI: On')
r = bpy.ops.mch.ui_toggle()
items = ui_bars._build_all(C, R, 1.0)
check(f'pressed ({r}): only the button (and its card) stays ({[i.label for i in items]})', r == {'FINISHED'} and len(items) == 2
      and items[0].kind == 'card' and items[1].label == 'Mecha UI: Off')
bpy.ops.mch.ui_toggle()
items = ui_bars._build_all(C, R, 1.0)
check(f'pressed again: all back ({len(items)} items)', len(items) > 5 and not ui_bars.UI_OFF[0])
summary()
