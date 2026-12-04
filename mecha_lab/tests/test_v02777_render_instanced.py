"""0.24.381 (user's file, an arm made of collection instances: "이 팔 도대체 왜 렌더가 안 돼?"): the originals' eyes were
off (to see only the instances) and Auto turned their cameras off - which takes them out of the instances' render
too.  An original a collection instance shows is never turned off (Auto, Hidden: No Render), and one turned off
before is put back; an ordinary part with its eye off is still left out of renders."""
import bpy
from _harness import check, fresh, summary

import mecha_lab
from mecha_lab import render_hidden as rh

fresh()
mecha_lab.register()
C = bpy.context
S = C.scene
kit = bpy.data.collections.new('ArmKit')
S.collection.children.link(kit)
bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0))
orig = C.active_object
orig.name = 'ArmPart'
for c in list(orig.users_collection):
    c.objects.unlink(orig)
kit.objects.link(orig)
inst = bpy.data.objects.new('ArmInstance', None)
inst.instance_type = 'COLLECTION'
inst.instance_collection = kit
inst.location = (3, 0, 0)
S.collection.objects.link(inst)
bpy.ops.mesh.primitive_cube_add(location=(-3, 0, 0))
plain = C.active_object
plain.name = 'PlainPart'
S.mch_hidden_auto = True
rh.sync(S, C.view_layer, first=True)
orig.hide_set(True)
plain.hide_set(True)
rh._on_update(S, None, force=True)
check(f'eyes off: the instance\'s original keeps its camera ({not orig.hide_render}), the plain part is out of renders '
      f'({plain.hide_render})', not orig.hide_render and plain.hide_render and plain.get(rh.MARK))
# a file from before: the original turned off (marked) - put back
orig.hide_render = True
orig[rh.MARK] = 1
rh._on_update(S, None, force=True)
check('an original turned off before (marked): back in the render, the mark gone', not orig.hide_render
      and not orig.get(rh.MARK))
orig.hide_render = True                                 # (yours: not marked - left as it is)
rh._on_update(S, None, force=True)
check('one you turned off yourself (no mark): left off', orig.hide_render)
orig.hide_render = False
n = rh.no_render(C)
check(f'the Hidden: No Render button: the original left alone, {n} turned off', not orig.hide_render and n == 0)
# 0.24.382 (user: "뷰포트에서 내가 선택한 것들의 카메라를 한 번에 켜게") Render Selected
orig.hide_render = True
plain.hide_set(False)
plain.hide_render = True
for o in list(C.selected_objects):
    o.select_set(False)
inst.select_set(True)
plain.select_set(True)
C.view_layer.objects.active = plain
from mecha_lab import layers_panel  # noqa: E402
rows, _h = layers_panel.content(C, 0, 260, 1.0)
lab = [i.label for i in rows if i.label.startswith('Render Selected')]
check(f'the Layers window: {lab} (2 off: the plain part and what the selected instance shows)', lab == ['Render Selected (2)'])
r = bpy.ops.mch.render_selected()
check(f'Render Selected ({r}): the selected part and the selected instance\'s original render again',
      r == {'FINISHED'} and not plain.hide_render and not orig.hide_render and not plain.get(rh.MARK))
# 0.24.383 (user: "카메라 켜져 있는데 렌더가 안 돼") Quick Render's Hidden Stay Hidden / Selected Only left the eye-off
# original out at render time: what a rendered instance shows stays in
from mecha_lab import quick_render as qr  # noqa: E402
st = qr.settings(C)
orig.hide_render = False
orig.hide_set(True)
plain.hide_set(True)
st.hidden_stay_hidden, st.selected_only = True, False
qr.prepare(C, st)
check(f'Hidden Stay Hidden: the instance\'s eye-off original renders ({not orig.hide_render}), the plain eye-off part '
      f'does not ({plain.hide_render})', not orig.hide_render and plain.hide_render)
qr.restore()
plain.hide_set(False)
for o in list(C.selected_objects):
    o.select_set(False)
inst.select_set(True)
st.hidden_stay_hidden, st.selected_only = False, True
qr.prepare(C, st)
check(f'Selected Only, the instance selected: its original renders ({not orig.hide_render}), the unselected part does '
      f'not ({plain.hide_render})', not orig.hide_render and plain.hide_render)
qr.restore()
inst.hide_set(True)
st.hidden_stay_hidden, st.selected_only = True, False
qr.prepare(C, st)
check(f'the instance itself hidden: its original stays out too ({orig.hide_render})', orig.hide_render)
qr.restore()
check('restore(): all back', not orig.hide_render and not plain.hide_render)
# 0.24.384 (user's file: 103 parts with the eye on and the camera off, marked by an older Auto, after reopening the file)
orig.hide_set(False)
plain.hide_set(False)
inst.hide_set(False)
plain.hide_render = True
plain[rh.MARK] = 1
other = bpy.data.objects.new('EyeOffPart', bpy.data.meshes.new('EyeOffPart'))
S.collection.objects.link(other)
other.hide_set(True)
other.hide_render = True
other[rh.MARK] = 1
rh._on_load()
rh._after_load()
check(f'after opening a file: a marked part with its eye on renders again ({not plain.hide_render}), a marked eye-off '
      f'part stays off ({other.hide_render})', not plain.hide_render and not plain.get(rh.MARK) and other.hide_render)
plain.hide_render = True
plain[rh.MARK] = 1
rh._LAST.clear()
rh.sync(S, C.view_layer)
check('the first Auto look after loading: the same', not plain.hide_render and other.hide_render)
plain.hide_render = True
plain[rh.MARK] = 1
S.mch_hidden_auto = False
other[rh.MARK] = 1
other.hide_render = True
plain.hide_render = True
plain[rh.MARK] = 1
qr.prepare(C, st)
ok = not plain.hide_render
qr.restore()
check(f'Quick Render with Auto off: the marked eye-on part renders ({ok}) and stays on after', ok and not plain.hide_render)
summary()
