"""0.24.378 (user: "볼트 인서트도 엔터 누르면 어플라이 되게 해 줘"): in the Bolt Insert tool Enter makes the pockets real -
the selected bolts, or with none selected every bolt whose pocket is still live; the Apply Cut button as before
(the selected only)."""
import bpy
from _harness import check, fresh, summary
from mathutils import Vector

import mecha_lab
from mecha_lab import bolt_insert as bi

fresh()
mecha_lab.register()
C = bpy.context
S = C.scene
keys = [(op, k.get('type'), dict(p['properties']) if p else {}) for op, k, p in bi.TOOL_KEYMAP]
check(f'the tool\'s keys: Enter / numpad Enter -> Apply Cut (every) ({keys[-2:]})',
      ('mch.bolt_apply', 'RET', {'every': True}) in keys and ('mch.bolt_apply', 'NUMPAD_ENTER', {'every': True}) in keys)
bpy.ops.mesh.primitive_cube_add(size=2.0)
part = C.active_object
bs = S.mch_bolt
bs.cut = True
b1 = bi.place(C, part, Vector((0.4, 0, 1)), Vector((0, 0, 1)), bi.numbers(bs))
b2 = bi.place(C, part, Vector((-0.4, 0, 1)), Vector((0, 0, 1)), bi.numbers(bs))
b3 = bi.place(C, part, Vector((0, 0.5, 1)), Vector((0, 0, 1)), bi.numbers(bs))
for o in list(C.selected_objects):
    o.select_set(False)
b1.select_set(True)
C.view_layer.objects.active = b1
r = bpy.ops.mch.bolt_apply(every=True)
check(f'one bolt selected, Enter ({r}): its pocket real, the other two still live',
      r == {'FINISHED'} and not bi.live(C, b1) and bi.live(C, b2) and bi.live(C, b3) and b1.get(bi.APPLIED))
for o in list(C.selected_objects):
    o.select_set(False)
r = bpy.ops.mch.bolt_apply()
check(f'the Apply Cut button with nothing selected: as before, nothing ({r})', r == {'CANCELLED'} and bi.live(C, b2))
r = bpy.ops.mch.bolt_apply(every=True)
check(f'nothing selected, Enter ({r}): every live pocket real, the bolts stay, no Boolean left on the part '
      f'({[m.type for m in part.modifiers]})', r == {'FINISHED'} and not bi.live(C, b2) and not bi.live(C, b3)
      and all(o.name in S.objects for o in (b1, b2, b3)) and not any(m.type == 'BOOLEAN' for m in part.modifiers))
r = bpy.ops.mch.bolt_apply(every=True)
check(f'again: nothing left, said ({r})', r == {'CANCELLED'})
summary()
