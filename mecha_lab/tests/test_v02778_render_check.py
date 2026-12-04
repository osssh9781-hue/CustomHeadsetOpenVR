"""0.24.385 (user: "또 그 팔만 안 나와" - the file too big to send) Render Check: what is shown in the viewport but left
out of renders, and why; Render All Shown turns back on what this file can change."""
import bpy
from _harness import check, fresh, summary

import mecha_lab
from mecha_lab import render_hidden as rh

fresh()
mecha_lab.register()
C = bpy.context
S = C.scene


def cube(name, coll, loc):
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    coll.objects.link(ob)
    ob.location = loc
    return ob


arm = bpy.data.collections.new('Arm')
S.collection.children.link(arm)
inner = bpy.data.collections.new('Hand')
arm.children.link(inner)
a1 = cube('Upper', arm, (0, 0, 0))
a2 = cube('Finger', inner, (0, 0, 1))
inst = bpy.data.objects.new('ArmInst', None)
inst.instance_type, inst.instance_collection = 'COLLECTION', arm
S.collection.objects.link(inst)
folder = bpy.data.collections.new('Legs')
S.collection.children.link(folder)
leg = cube('Leg', folder, (2, 0, 0))
ray = cube('RayOff', S.collection, (3, 0, 0))
good = cube('Good', S.collection, (4, 0, 0))
mod = cube('ModOff', S.collection, (5, 0, 0))
m = mod.modifiers.new('Sol', 'SOLIDIFY')
check('nothing off: the check finds nothing', rh.render_check(C) == [])
m.show_render = False
# the arm's folder shown in the scene too? (only through the instance here)
S.collection.children.unlink(arm)
a1.hide_render = True
inner.hide_render = True
folder.hide_render = True
ray.visible_camera = False
rows = {o.name: [k for k, _d in w] for o, w, _ok in rh.render_check(C)}
check(f'found: {rows}', rows.get('Upper') == ['inst_obj'] and rows.get('Finger') == ['inst_folder']
      and rows.get('Leg') == ['folder'] and rows.get('RayOff') == ['ray'] and rows.get('ModOff') == ['mod']
      and 'Good' not in rows)
lines = rh.check_lines(C, ko=True)
check(f'the Korean lines: {lines[:2]}', lines[0].startswith('렌더 검사') and len(lines) == 6)
r = bpy.ops.mch.render_check()
check(f'the Render Check button ({r}) copies the list', r == {'FINISHED'} and rh.LAST_CHECK[0].startswith('Render Check'))
r = bpy.ops.mch.render_check_fix()
check(f'Render All Shown ({r}): all back on but the modifier (listed only)', r == {'FINISHED'} and not a1.hide_render and not inner.hide_render
      and not folder.hide_render and ray.visible_camera and not m.show_render
      and [o.name for o, _w, _ok in rh.render_check(C)] == ['ModOff'])  # (a modifier: only listed)
from mecha_lab import scene_diag  # noqa: E402
a1.hide_render = True
res = scene_diag.diagnose(C)
txt = scene_diag.report_text(res)
check('Scene Diagnose report lists it too', 'Upper' in txt and 'Render Check' in txt)
from mecha_lab import layers_panel  # noqa: E402
rows_, _h = layers_panel.content(C, 0, 260, 1.0)
check('the Layers window has the Render Check button', any(i.label == 'Render Check' for i in rows_))
# Quick Render says so when shown parts stay out (a folder's camera off), not for its own Hidden Stay Hidden
from mecha_lab import quick_render as qr  # noqa: E402
st = qr.settings(C)
a1.hide_render = False
folder.hide_render = True
st.hidden_stay_hidden = True
good.hide_set(True)
qr.prepare(C, st)
n = qr._missing(C)
qr.restore()
check(f'Quick Render: {n} shown part left out counted (the folder one), not its own Hidden Stay Hidden one', n == 1)
# 0.24.386 (user: "컬렉션 원본이 렌더 오브젝트 앞에 있어서 계속 보여서 끈 거야") Instances Only: the originals out of the
# view and renders, the instances kept - their folder (outside the scene, the originals also in the scene) excluded
kit = bpy.data.collections.new('Kit')
p1 = cube('KitPart', kit, (0, 0, 0))
S.collection.objects.link(p1)                      # (shown in the scene too, like the user's file)
ki = bpy.data.objects.new('KitInst', None)
ki.instance_type, ki.instance_collection = 'COLLECTION', kit
ki.location = (8, 0, 0)
S.collection.objects.link(ki)
kit.hide_render = True
rows = {o.name: [k for k, _d in w] for o, w, _ok in rh.render_check(C)}
check(f'the Render Check names the instance case: {rows.get("KitPart")}', rows.get('KitPart') == ['inst_src'])
for o in list(C.selected_objects):
    o.select_set(False)
ki.select_set(True)
r = bpy.ops.mch.instance_only()
lc = [x for x in C.view_layer.layer_collection.children if x.collection is kit]
C.view_layer.update()
dg = C.evaluated_depsgraph_get()
drawn = [i.object.original.name for i in dg.object_instances if i.is_instance and i.parent and i.parent.original is ki]
check(f'Instances Only ({r}): the original hidden ({not p1.visible_get()}), the folder excluded, its camera on, '
      f'the instance still shows it ({drawn})', r == {'FINISHED'} and not p1.visible_get() and lc and lc[0].exclude
      and not kit.hide_render and drawn == ['KitPart'] and list(p1.users_collection) == [kit])
# 0.24.387 (user's render: a piece left in the middle) a part where the hidden originals are, not in their folder
stray = cube('StrayBit', S.collection, (0, 0, 0))
stray.scale = (0.3, 0.3, 0.3)
far = cube('FarPart', S.collection, (30, 0, 0))
p1.scale = (2, 2, 2)
p1.data.from_pydata([(-1, -1, -1), (1, 1, 1)], [], [])
stray.data.from_pydata([(-1, -1, -1), (1, 1, 1)], [], [])
far.data.from_pydata([(-1, -1, -1), (1, 1, 1)], [], [])
C.view_layer.update()
st = [(o.name, c) for o, c in rh.strays(C)]
check(f'the piece left where the originals were is found: {st}', st == [('StrayBit', 'Kit')])
r = bpy.ops.mch.render_check()
rows = {o.name: [k for k, _d in w] for o, w, _ok in rh.render_check(C)}
check(f'Render Check lists it ({rows.get("StrayBit")}) and selects it', rows.get('StrayBit') == ['stray']
      and stray.select_get() and not far.select_get())
lc[0].exclude = False
check('the folder\'s checkbox on again: the original back to edit (and no piece called left over)',
      p1.visible_get() and rh.strays(C) == [])
summary()
