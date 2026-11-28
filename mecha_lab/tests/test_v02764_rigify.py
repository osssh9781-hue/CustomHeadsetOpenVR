"""0.24.366 Rig > Make Rigify Rig (user: "리깅 확실하게 개선"): a Human rig made by the Rig tool handed to Rigify (bundled
with Blender) - its Basic Human metarig on our joints, generated, the body bound to the new rig; our rig kept."""
import numpy as np
from _harness import bpy, check, fresh, summary

import mecha_lab
from mecha_lab import body_whole as bw, rigging as rg, rigify_bridge as rb  # noqa: E402

mecha_lab.register(); fresh()
C = bpy.context
S = C.scene
S.cursor.location = (0, 0, 0)
S.mch_bodykit_new.height = 1.8
bpy.ops.mch.bodywhole_add()
kb, kr = bw.pair(C.active_object)
dg = C.evaluated_depsgraph_get()
me = bpy.data.meshes.new_from_object(kb.evaluated_get(dg), preserve_all_data_layers=False, depsgraph=dg)
body = bpy.data.objects.new('Hero', me); S.collection.objects.link(body)
bpy.data.objects.remove(kb); bpy.data.objects.remove(kr)
for o in list(C.selected_objects):
    o.select_set(False)
body.select_set(True); C.view_layer.objects.active = body
S.mch_rig.kind, S.mch_rig.fingers, S.mch_rig.face = 'BODY', False, False
bpy.ops.mch.rig_make()
arm = C.active_object
r = bpy.ops.mch.rig_rigify()
rig = C.active_object
names = set(rig.data.bones.keys()) if rig is not None and rig.type == 'ARMATURE' else set()
check(f'Make Rigify Rig: a Rigify rig ({rig.name if rig else None}, {len(names)} bones: DEF / ORG / MCH / controls), '
      f'our rig kept', r == {'FINISHED'} and rig is not arm and {'DEF-thigh.L', 'DEF-upper_arm.L', 'torso'} <= names
      and bpy.data.objects.get(arm.name) is not None)
place = rb.placement(arm)
off = max((rig.matrix_world @ rig.data.bones[f'DEF-{n}'].head_local - place[n][0]).length
          for n in ('thigh.L', 'shin.L', 'upper_arm.L', 'forearm.L', 'hand.L'))
check(f'its bones on our joints (largest {off * 1000:.1f} mm off)', off < 0.01)
mods = [m for m in body.modifiers if m.type == 'ARMATURE']
check('the body bound to the Rigify rig', len(mods) == 1 and mods[0].object is rig)
ctl = next((n for n in ('hand_ik.L', 'hand.ik.L', 'MCH-hand_ik.L') if n in rig.pose.bones), None)
before = np.array([v.co[:] for v in body.evaluated_get(C.evaluated_depsgraph_get()).data.vertices])
if ctl is not None:
    rig.pose.bones[ctl].location = (0.0, 0.0, 0.25)
C.view_layer.update()
after = np.array([v.co[:] for v in body.evaluated_get(C.evaluated_depsgraph_get()).data.vertices])
moved = float(np.max(np.linalg.norm(after - before, axis=1)))
check(f'moving its left hand IK control ({ctl}) bends the body ({moved * 100:.0f} cm)', ctl is not None and moved > 0.05)
check('Rigify turned off again after (the add-ons as they were)', 'rigify' not in C.preferences.addons.keys())
summary()
