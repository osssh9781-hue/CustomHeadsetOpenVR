"""0.24.374 Scene Diagnose (user: "모디파이어가 쌓인 건지 메쉬가 많아서 그런 건지 엄청 버벅이는데" / "씬 진단 버튼
만들어 줘"): one click measures each visible part's modifiers (computed again once, timed), the triangles shown,
the meshes' size for undo, unused data - the slowest parts first with what to do; nothing in the scene changed;
Copy Report puts it all on the clipboard; the rows on the Render page."""
import bpy
from _harness import check, fresh, summary

import mecha_lab
from mecha_lab import scene_diag as sd

fresh()
mecha_lab.register()
C = bpy.context
S = C.scene


def add(kind, name, loc):
    if kind == 'monkey':
        bpy.ops.mesh.primitive_monkey_add(location=loc)
    else:
        bpy.ops.mesh.primitive_cube_add(location=loc)
    o = C.active_object
    o.name = name
    return o


heavy = add('monkey', 'Heavy', (0, 0, 0))
m = heavy.modifiers.new('Remesh', 'REMESH')
m.mode, m.voxel_size = 'VOXEL', 0.012
cut = add('monkey', 'Cutty', (4, 0, 0))
for i in range(3):
    c = add('cube', f'Cutter{i}', (4 + 0.3 * i, 0, 0.5))
    c.scale = (0.3, 0.3, 0.3)
    c.hide_set(True)
    b = cut.modifiers.new(f'Cut{i}', 'BOOLEAN')
    b.object = c
sub = add('monkey', 'Subby', (8, 0, 0))
s_ = sub.modifiers.new('Sub', 'SUBSURF')
s_.levels = 2
light = add('cube', 'Light', (12, 0, 0))
orphan = bpy.data.meshes.new('Orphan')
before = {o.name: (len(o.modifiers), tuple(m.show_viewport for m in o.modifiers), len(o.data.polygons))
          for o in S.objects if o.type == 'MESH'}
r = bpy.ops.mch.scene_diagnose()
res = sd.RESULT
names = [p['name'] for p in res['parts']]
check(f'{r}: measured {res["n_vis"]} visible parts, compute all {res["total"] * 1000:.0f} ms, slowest first ({names})',
      r == {'FINISHED'} and names[0] == 'Heavy' and names.index('Cutty') < names.index('Light')
      and res['parts'][0]['time'] > 0.005)
hp = res['parts'][0]
check(f'each modifier timed (Heavy: {[(n, round(t * 1000, 1)) for n, _t, t, _m in hp["mods"]]}), its triangles '
      f'({hp["tris"]:,} shown, {hp["base"]:,} its own)', hp['mods'][0][0] == 'Remesh' and hp['tris'] > 50_000
      and hp['base'] < 1000)
cp = next(p for p in res['parts'] if p['name'] == 'Cutty')
sp_ = next(p for p in res['parts'] if p['name'] == 'Subby')
check(f'what to do: Cutty - {[t[0][:40] for t in cp["tips"]]}; Subby - {[t[0][:40] for t in sp_["tips"]]}',
      any(k == 'cut' for k, _t in cp['tips']) and any(k == 'subd' for k, _t in sp_['tips']))
check(f'unused data found ({res["orphans"]}) and said: {[a[0][:50] for a in res["advice"]]}',
      res['orphans'].get('meshes', 0) >= 1 and any('Purge' in a[0] for a in res['advice'])
      and all(len(a) == 2 for a in res['advice']))
after = {o.name: (len(o.modifiers), tuple(m.show_viewport for m in o.modifiers), len(o.data.polygons))
         for o in S.objects if o.type == 'MESH'}
check('nothing in the scene changed (parts, their modifiers on / off, their meshes; the unused mesh kept)',
      before == after and bpy.data.meshes.get('Orphan') is not None)
r = bpy.ops.mch.scene_diag_copy()
txt = sd.report_text()
clip = C.window_manager.clipboard
check(f'Copy Report ({r}): the whole report ({len(txt)} characters, {txt.count(chr(10)) + 1} lines) on the clipboard '
      f'({"in the background: no clipboard to read back" if bpy.app.background else len(clip)})',
      r == {'FINISHED'} and 'Scene Diagnose' in txt and 'Heavy' in txt and 'Remesh' in txt
      and (bpy.app.background or clip == txt))
from mecha_lab import side_panel, mech_shader_ui
rows, _h = mech_shader_ui.hdri_content(C, 0, 280, 1.0)
labels = [getattr(i, 'label', '') for i in rows]
check(f'the Render page: the Scene Diagnose button, Copy Report, the slowest part ({[l for l in labels if "Heavy" in l][:1]})',
      'Scene Diagnose' in labels and 'Copy Report' in labels and any(l.startswith('Heavy') for l in labels))
summary()
