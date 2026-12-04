"""0.24.394 Simple Material tab (user: "심플 메테리얼 탭에 내가 씬에 만들어 놓은 메테리얼 목록 띄워 주고, 오브젝트들 선택한
다음에 그 메테리얼 누르면 적용되게"): the file's materials listed as buttons; a click puts one on the selected objects."""
from _harness import bpy, check, fresh, summary

import mecha_lab
from mecha_lab import simple_material as sm, side_panel as sp

C = bpy.context
mecha_lab.register()
fresh()
for m in list(bpy.data.materials):
    bpy.data.materials.remove(m)
red = bpy.data.materials.new('Red Paint')
red.use_fake_user = True
steel = bpy.data.materials.new('Steel')
steel.use_fake_user = True
hidden = bpy.data.materials.new('.hidden_helper')
hidden.use_fake_user = True
orphan = bpy.data.materials.new('Orphan')                    # (no user, not kept: Blender drops it on save)
names = [m.name for m in sm.scene_materials()]
check('the list: the file\'s materials by name (not hidden "." ones, not unused orphans)',
      names == ['Red Paint', 'Steel'], names)
bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0))
a = C.active_object
a.data.materials.append(steel)
bpy.ops.mesh.primitive_uv_sphere_add(location=(3, 0, 0))
b = C.active_object
bpy.ops.mesh.primitive_cone_add(location=(6, 0, 0))
c = C.active_object
bpy.ops.object.select_all(action='DESELECT')
a.select_set(True)
b.select_set(True)
C.view_layer.objects.active = a
r = bpy.ops.mch.simple_material_assign(name='Red Paint')
check('click "Red Paint" with two selected: both get it (the slot replaced / a slot added)',
      r == {'FINISHED'} and a.active_material is red and b.active_material is red and len(a.material_slots) == 1, r)
check('the unselected object is untouched', c.active_material is None)
bpy.ops.object.select_all(action='DESELECT')
r = bpy.ops.mch.simple_material_assign(name='Steel')
check('nothing selected: cancelled with a message, nothing changed', r == {'CANCELLED'} and a.active_material is red, r)
r = bpy.ops.mch.simple_material_assign(name='Gone')
check('a missing name: cancelled', r == {'CANCELLED'}, r)
# the panel page shows them as buttons, the active object's own pressed
a.select_set(True)
C.view_layer.objects.active = a
items, h = sm.page(C, 0, 300, 1.0)
btns = [it for it in items if getattr(it, 'action', None) and it.action[0] == 'op'
        and it.action[1] == 'mch.simple_material_assign']
labels = [str(it.label) for it in btns]
check('the Simple page lists them as buttons', labels == ['Red Paint', 'Steel'], labels)
press = {str(it.label): bool(it.on) for it in btns}
check('the active object\'s material is shown pressed', press == {'Red Paint': True, 'Steel': False}, press)
check('each button carries its material name', [it.action[2].get('name') for it in btns] == ['Red Paint', 'Steel'])
from mecha_lab import i18n  # noqa: E402
i18n.force('KO')
items, h = sm.page(C, 0, 300, 1.0)
lab = [i18n.tr(it.label) for it in items if getattr(it, 'action', None) and it.action[0] == 'op'
       and it.action[1] == 'mch.simple_material_assign']
check('in Korean the material names stay as they are (not translated)', lab == ['Red Paint', 'Steel'], lab)
i18n.force(None)
summary()
