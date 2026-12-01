"""0.24.373 (user: "밴드 툴 있잖아 오브젝트 휘는 거 - 밑에 중간 바에 놔 줘, 누르면 오른쪽 탭에 툴로 설정 뜨게, 오리진 투
지오메트리 왼쪽에"): a Bend tile in the dock's actions, left of Origin to Geometry; its click opens the side panel's
Bend page - the Bend card (Bend button, then its values once on), as a tool's settings; no extra tab in the row."""
import bpy
from _harness import check, fresh, summary

import mecha_lab
from mecha_lab import ui_bars, side_panel, bend_any

fresh()
mecha_lab.register()
C = bpy.context
keys = [a[0] for a in ui_bars.ACTIONS]
check(f'the dock: Bend just left of Origin to Geometry ({keys})', 'bend' in keys
      and keys.index('bend') + 1 == keys.index('origin_geo')
      and dict((a[0], a[3]) for a in ui_bars.ACTIONS)['bend'] == ('op', 'mch.side_page', {'page': 'BEND'}))
r = bpy.ops.mch.side_page(page='BEND')
check(f'its click: the side panel\'s Bend page ({r})', r == {'FINISHED'} and side_panel.page(C) == 'BEND')


def texts(rows):
    out = []
    for it in rows:
        for a in ('label', 'text'):
            v = getattr(it, a, None)
            if isinstance(v, str) and v:
                out.append(v)
    return out


for o in list(C.selected_objects):
    o.select_set(False)
C.view_layer.objects.active = None
rows, _h = side_panel.content(C, 'CUT', 0, 280, 1.0)
check(f'nothing selected: a note to select a part ({texts(rows)[:3]})', any('Select a part' in t for t in texts(rows)))
bpy.ops.mesh.primitive_cube_add()
ob = C.active_object
rows, _h = side_panel.content(C, 'CUT', 0, 280, 1.0)
tx = texts(rows)
check(f'a part: the Bend card - the Bend button ({tx[:6]})', any(t == 'Bend' for t in tx))
bend_any.add(C, ob)
rows, _h = side_panel.content(C, 'CUT', 0, 280, 1.0)
tx = texts(rows)
check(f'bent: its values (Remove Bend, Freeze ...) ({tx[:10]})', any('Freeze' in t for t in tx)
      and any('Remove' in t for t in tx))
lay = side_panel.layout(C, 1600, 900, 1.0)
tabs = [i.label for i in lay['items'] if getattr(i, 'kind', '') == 'ptab']
check(f'no Bend tab in the page row (opened from its button): {tabs}', 'Bend' not in tabs and 'Tool' in tabs)
summary()
