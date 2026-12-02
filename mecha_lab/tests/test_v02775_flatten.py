"""0.24.377 Real + Ungroup (user: "메이크 인스턴스 리얼이랑 그룹 한 거 한 번에 없애 주는 거 만들어 줘"): one button - group
repetitions made real copies, groups (nested too) ungrouped (parts back in their collections, handles and group
collections gone), collection instances made real objects where they were (the empty gone); Work Scene's stand-in /
Light Copies left; with a selection only what is selected (and the groups it is in); in the Layers panel."""
import bpy
from _harness import check, fresh, summary
from mathutils import Vector

import mecha_lab
from mecha_lab import groups, layers_panel

fresh()
mecha_lab.register()
C = bpy.context
S = C.scene


def cube(name, loc):
    bpy.ops.mesh.primitive_cube_add(size=0.5, location=loc)
    o = C.active_object
    o.name = name
    return o


def select(objs):
    for o in list(C.selected_objects):
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    C.view_layer.objects.active = objs[0]


a, b = cube('A', (1, 0, 0)), cube('B', (2, 0, 0))
inner = groups.create(C, [a, b], name='Inner')
c = cube('Cc', (3, 0, 0))
outer = groups.create(C, [inner, c], name='Outer')
groups.set_repeat(C, outer, mode='MIRROR', axes=(True, False, False))
d1, d2 = cube('D1', (0, 4, 0)), cube('D2', (1, 4, 0))
other = groups.create(C, [d1, d2], name='Other')
# a collection instance (Blender's own)
src = bpy.data.collections.new('Kit')
S.collection.children.link(src)
k1 = bpy.data.objects.new('KitPart', bpy.data.meshes.new('kp'))
bpy.ops.mesh.primitive_cube_add(size=0.3)
k1 = C.active_object
k1.name = 'KitPart'
for col in list(k1.users_collection):
    col.objects.unlink(k1)
src.objects.link(k1)
src.hide_viewport = False
inst = bpy.data.objects.new('KitInstance', None)
inst.instance_type = 'COLLECTION'
inst.instance_collection = src
inst.location = (0, -5, 0)
S.collection.objects.link(inst)
special = bpy.data.objects.new('WorkStandIn', None)
special.instance_type = 'COLLECTION'
special.instance_collection = src
special['mch_work_of'] = src.name
S.collection.objects.link(special)

# selection first: only the Other group
select([d1])
r = bpy.ops.mch.flatten()
check(f'a part of "Other" selected: only its group ungrouped ({r}); Outer / Inner and the instance kept',
      r == {'FINISHED'} and 'Other' not in bpy.data.objects and groups.is_group(bpy.data.objects.get('Outer'))
      and groups.is_group(bpy.data.objects.get('Inner')) and 'KitInstance' in bpy.data.objects
      and d1.parent is None and d1.name in S.objects)
for o in list(C.selected_objects):
    o.select_set(False)
n_mesh0 = sum(1 for o in S.objects if o.type == 'MESH')
r = bpy.ops.mch.flatten()
handles = [o.name for o in S.objects if groups.is_group(o)]
gcolls = [c_.name for c_ in bpy.data.collections if groups.GROUP_KEY in c_]
check(f'nothing selected - the whole scene ({r}): no group handles ({handles}), no group collections ({gcolls})',
      r == {'FINISHED'} and not handles and not gcolls)
mirrored = [o for o in S.objects if o.type == 'MESH' and o.data == a.data and o != a]
check(f'the mirror repetition made real: A\'s mirrored copy at x {mirrored[0].matrix_world.translation.x:.2f}'
      if mirrored else 'the mirror repetition made real: no copy', bool(mirrored)
      and abs(mirrored[0].matrix_world.translation.x + 1.0) < 1e-4 and not any(groups.CARRIER_KEY in o for o in S.objects))
check(f'parts where they were, no parent: A {tuple(round(v, 3) for v in a.matrix_world.translation)}, '
      f'Cc {tuple(round(v, 3) for v in c.matrix_world.translation)}',
      (a.matrix_world.translation - Vector((1, 0, 0))).length < 1e-5 and a.parent is None and c.parent is None)
real = [o for o in S.objects if o.type == 'MESH' and o.data == k1.data and o != k1]
check(f'the collection instance made real: a KitPart copy at {tuple(round(v, 2) for v in real[0].matrix_world.translation) if real else None}'
      f', its empty gone', len(real) == 1 and (real[0].matrix_world.translation - Vector((0, -5, 0))).length < 1e-5
      and 'KitInstance' not in bpy.data.objects)
check('Work Scene\'s stand-in left as it was', 'WorkStandIn' in bpy.data.objects
      and bpy.data.objects['WorkStandIn'].instance_type == 'COLLECTION')
cells = [cl for cl in layers_panel._toolbar(C)]
from mecha_lab import work_scene
rows, _h = layers_panel.content(C, 0, 260, 1.0)
check('the Layers panel: "Real + Ungroup" beside Work Scene', any(getattr(i, 'label', '') == 'Real + Ungroup'
                                                                  for i in rows))
r = bpy.ops.mch.flatten()
check(f'again: nothing left to do, said ({r})', r == {'CANCELLED'})
# 0.24.379 (user's file: "메이크 리얼 해도 안 돼" - 166 parts emptied) a part in an instanced collection mirrored (Bisect)
# about a pivot outside it: made real elsewhere it must still look as the instance did
fresh()
mecha_lab.register()
S = C.scene
pivot = bpy.data.objects.new('World Pivot', None)
S.collection.objects.link(pivot)
kit = bpy.data.collections.new('MirrorKit')
S.collection.children.link(kit)
bpy.ops.mesh.primitive_cube_add(size=0.6, location=(0.5, 0, 0))
half = C.active_object
for col in list(half.users_collection):
    col.objects.unlink(half)
kit.objects.link(half)
mm = half.modifiers.new('MCH_Mirror', 'MIRROR')
mm.mirror_object = pivot
mm.use_bisect_axis[0] = True
S.collection.children.unlink(kit)                    # (the kit only shown through its instances, as in the file)
inst2 = bpy.data.objects.new('KitAway', None)
inst2.instance_type = 'COLLECTION'
inst2.instance_collection = kit
inst2.location = (0, 6, 0)
S.collection.objects.link(inst2)
C.view_layer.update()


def shown():
    dg = C.evaluated_depsgraph_get()
    out = []
    for i in dg.object_instances:
        if i.object.type == 'MESH':
            me = i.object.data
            ws = [i.matrix_world @ v.co for v in me.vertices]
            out.append((len(me.polygons), round(min(w.x for w in ws), 4), round(max(w.x for w in ws), 4),
                        round(min(w.y for w in ws), 4)))
    return sorted(out)


a_ = shown()
for o in list(C.selected_objects):
    o.select_set(False)
r = bpy.ops.mch.flatten()
b_ = shown()
check(f'a part mirrored (Bisect) about a pivot outside the instance: made real it looks as it did ({a_} -> {b_}), '
      f'its mirror pointed at a moved copy of the pivot', r == {'FINISHED'} and a_ == b_ and a_
      and any(o.name.startswith('World Pivot (real)') for o in S.objects))
summary()
