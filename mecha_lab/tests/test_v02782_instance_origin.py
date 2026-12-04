"""0.24.392 (user: "왜 콜렉션에는 오리진 투 지오메트리랑 오리진 투 커서가 안 먹혀?"): Origin to Geometry / Origin to 3D Cursor on
a collection instance - the collection's Instance Offset moves, every instance of it stays where it is on screen."""
from _harness import bpy, check, fresh, summary
from mathutils import Vector

import mecha_lab
from mecha_lab import bottom_bar

C = bpy.context
mecha_lab.register()


def shown(inst):
    """World positions of what an instance shows (its collection's mesh corners)."""
    coll = inst.instance_collection
    out = []
    for o in coll.all_objects:
        if o.type == 'MESH':
            for v in o.data.vertices:
                p = o.matrix_world @ v.co
                out.append(inst.matrix_world @ (p - Vector(coll.instance_offset)))
    return out


def same(a, b, tol=1e-4):
    return len(a) == len(b) and all((p - q).length < tol for p, q in zip(a, b))


fresh()
arm = bpy.data.collections.new('Arm')
C.scene.collection.children.link(arm)
bpy.ops.mesh.primitive_cube_add(size=1, location=(3, 1, 2))
part = C.active_object
for c in list(part.users_collection):
    c.objects.unlink(part)
arm.objects.link(part)
C.view_layer.layer_collection.children['Arm'].exclude = True
insts = []
for loc, rz in (((0, 0, 0), 0.0), ((-5, 4, 1), 1.2)):
    e = bpy.data.objects.new('ArmInst', None)
    e.instance_type, e.instance_collection = 'COLLECTION', arm
    e.location, e.rotation_euler = loc, (0, 0, rz)
    C.scene.collection.objects.link(e)
    insts.append(e)
C.view_layer.update()
before = [shown(e) for e in insts]
for o in C.selected_objects:
    o.select_set(False)
insts[0].select_set(True)
C.view_layer.objects.active = insts[0]
r = bpy.ops.mch.object_tidy(action='ORIGIN_GEOMETRY')
C.view_layer.update()
check('Origin to Geometry on a collection instance: done (it did nothing before)', r == {'FINISHED'}, r)
check(f'... the collection origin = the middle of its part {tuple(round(x, 3) for x in arm.instance_offset)}',
      (Vector(arm.instance_offset) - Vector((3, 1, 2))).length < 1e-4)
check('... the instance handle moved onto the part (world (3, 1, 2))',
      (insts[0].matrix_world.translation - Vector((3, 1, 2))).length < 1e-4, tuple(insts[0].matrix_world.translation))
check('... both instances look the same as before (nothing moved on screen)',
      all(same(b, shown(e)) for b, e in zip(before, insts)))
C.scene.cursor.location = (1.0, -2.0, 0.5)
r = bpy.ops.mch.object_tidy(action='ORIGIN_CURSOR')
C.view_layer.update()
check('Origin to 3D Cursor: the handle at the cursor, nothing moved on screen',
      r == {'FINISHED'} and (insts[0].matrix_world.translation - Vector((1.0, -2.0, 0.5))).length < 1e-4
      and all(same(b, shown(e)) for b, e in zip(before, insts)), tuple(insts[0].matrix_world.translation))
# a mesh and an instance together: both done
bpy.ops.mesh.primitive_cube_add(size=1, location=(8, 0, 0))
m = C.active_object
m.data.transform(__import__('mathutils').Matrix.Translation((1, 0, 0)))
insts[0].select_set(True)
r = bpy.ops.mch.object_tidy(action='ORIGIN_GEOMETRY')
C.view_layer.update()
check('a mesh and an instance picked together: the mesh origin to its middle, the instance to its part',
      r == {'FINISHED'} and (m.matrix_world.translation - Vector((9, 0, 0))).length < 1e-4
      and (insts[0].matrix_world.translation - Vector((3, 1, 2))).length < 1e-4)
# a plain mesh alone: as before
for o in C.selected_objects:
    o.select_set(False)
m.select_set(True)
C.view_layer.objects.active = m
C.scene.cursor.location = (0, 0, 0)
r = bpy.ops.mch.object_tidy(action='ORIGIN_CURSOR')
check('a plain mesh: Origin to 3D Cursor as before', r == {'FINISHED'} and m.matrix_world.translation.length < 1e-4)
from mecha_lab import mecha_menu
check('the Ctrl+Alt menu Origin button is on for a collection instance',
      mecha_menu._needs_ok(type('X', (), {'active_object': insts[1], 'selected_objects': [insts[1]]})(), 'origin'))
summary()
