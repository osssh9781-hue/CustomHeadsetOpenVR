"""0.24.388 (user: "내가 만들어 놓은 메테리얼에 메크 메테리얼 추가하면 기존에 링크 해 놨던 게 다 끊기는데") Layer Over My
Material: every part sharing the user's material gets the new one (they stay linked); their own node links are kept;
Back to Mine puts theirs back on all of them."""
import bpy
from _harness import check, fresh, summary

import mecha_lab

fresh()
mecha_lab.register()
C = bpy.context
m = bpy.data.materials.new('MyMat')
m.use_nodes = True
nt = m.node_tree
bs = nt.nodes['Principled BSDF']
tex = nt.nodes.new('ShaderNodeTexNoise')
ramp = nt.nodes.new('ShaderNodeValToRGB')
nt.links.new(tex.outputs['Fac'], ramp.inputs['Fac'])
nt.links.new(ramp.outputs['Color'], bs.inputs['Base Color'])
obs = []
for i in range(3):
    bpy.ops.mesh.primitive_cube_add(location=(i * 3, 0, 0))
    obs.append(C.active_object)
    C.active_object.data.materials.append(m)
bpy.ops.mesh.primitive_cube_add(location=(0, 5, 0))
other = C.active_object
other.data.materials.append(bpy.data.materials.new('Other'))
for o in C.selected_objects:
    o.select_set(False)
obs[0].select_set(True)
C.view_layer.objects.active = obs[0]
r = bpy.ops.mch.material_over(kind='MECH')
new = obs[0].active_material
check(f'Layer Over ({r}) with one part selected: all 3 sharing "MyMat" get "{new.name}" - still one material',
      r == {'FINISHED'} and all(o.active_material is new for o in obs) and other.active_material.name == 'Other')
lk = {(l.from_node.name, l.to_node.name) for l in new.node_tree.links}
check('their own links kept in it', ('Noise Texture', 'Color Ramp') in lk and ('Color Ramp', 'Principled BSDF') in lk)
r = bpy.ops.mch.material_over_back()
check(f'Back to Mine ({r}): "MyMat" back on all 3', all(o.active_material is m for o in obs))
r = bpy.ops.mch.material_over(kind='MECH', every=False)
check('Every Part With It off: only the selected part', obs[0].active_material is not m and obs[1].active_material is m)
summary()
