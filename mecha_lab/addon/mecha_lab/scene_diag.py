"""0.24.374 Scene Diagnose (user: "오래 만들어서 모디파이어가 쌓인 건지 메쉬가 많아서 그런 건지 엄청 버벅이는데" - the file is
too big to send: "씬 진단 버튼 만들어 줘").

One click (the Render page's Performance section) and the scene is measured, nothing in it changed:
* every visible part computed again once (its modifiers: live cuts, GN Edge, Bend, Subdivision ...): how long that
  takes in all, and for each part and each of its modifiers (Blender's own per-modifier timer);
* what the viewport draws: the triangles of each part (after its modifiers) and the time one redraw takes;
* what an undo step has to copy (the meshes' own size), Blender's Undo Steps, and data no longer used by anything
  (kept in memory and in the file until it is purged).
The slowest parts first, each with what makes it slow and what to do; "Copy Report" puts the whole report on the
clipboard (to paste it in a message)."""
from __future__ import annotations

import time

import bpy

RESULT = {}                  # the last diagnosis (kept for the panel while this Blender runs)
TOP = 8                      # parts listed in the panel
EVAL_MAX = 3000              # visible parts each computed again on their own (timed) - at most


def _tris(me):
    try:
        return max(0, len(me.loops) - 2 * len(me.polygons))
    except (AttributeError, ReferenceError, RuntimeError):
        return 0


def _fmt(n):
    return f'{n / 1e6:.1f} M' if n >= 1e6 else (f'{n / 1e3:.0f} K' if n >= 1e3 else str(int(n)))


def _ms(s):
    return f'{s * 1000:.0f} ms' if s >= 0.001 else f'{s * 1000:.1f} ms'


def _orphans():
    out = {}
    for name in ('meshes', 'materials', 'images', 'node_groups', 'curves', 'hair_curves', 'textures'):
        coll = getattr(bpy.data, name, None)
        if coll is None:
            continue
        n = sum(1 for d in coll if d.users == 0 and not getattr(d, 'use_fake_user', False))
        if n:
            out[name] = n
    return out


def diagnose(context):
    """Measure the scene (nothing in it is changed).  Returns the result dict (also kept in ``RESULT``)."""
    vl = context.view_layer
    obs = [o for o in context.scene.objects if o.type in {'MESH', 'CURVE', 'CURVES', 'FONT', 'SURFACE'}]
    try:
        vis = [o for o in obs if o.visible_get(view_layer=vl)]
    except (TypeError, RuntimeError):
        vis = obs
    dg = context.evaluated_depsgraph_get()
    for o in vis:                                   # (every visible part computed again, once)
        o.update_tag(refresh={'DATA'})
    t0 = time.perf_counter()
    dg.update()
    total = time.perf_counter() - t0
    parts = []
    for o in vis:
        try:
            oe = o.evaluated_get(dg)
        except (RuntimeError, ReferenceError):
            continue
        mods = []
        for m, me_ in zip(o.modifiers, oe.modifiers):
            if not m.show_viewport:
                continue
            mods.append((m.name, m.type, float(getattr(me_, 'execution_time', 0.0) or 0.0), m))
        ms = sum(x[2] for x in mods)
        tris = _tris(oe.data) if o.type == 'MESH' and oe.data is not None else 0
        base = len(o.data.polygons) if o.type == 'MESH' and o.data is not None else 0
        parts.append({'name': o.name, 'time': ms, 'mods': sorted([x[:3] for x in mods], key=lambda x: -x[2]),
                      'tris': tris,
                      'base': base, 'eval': None, 'ob': o, 'm': mods})
    # 0.24.375 (the user's report: 4.2 s to compute all again, the modifiers only 0.1 s of it) each part computed
    # again on its own and timed (what an update with nothing to do costs taken off): what its modifiers' timers
    # miss shows too - drivers, constraints, a part that others hang on (its cutters, its copies)
    base_t = []
    for _i in range(3):
        t1 = time.perf_counter()
        dg.update()
        base_t.append(time.perf_counter() - t1)
    idle = min(base_t)
    for p in parts[:EVAL_MAX]:
        p['ob'].update_tag(refresh={'DATA'})
        t1 = time.perf_counter()
        dg.update()
        p['eval'] = max(0.0, time.perf_counter() - t1 - idle)
    # 0.24.376 (the user's report: every part "on its own 4-8 ms" - an update's own cost in a scene of 741 parts, not
    # the part's) what most parts take is the floor: only what a part takes beyond it is its own
    ev = sorted(p['eval'] for p in parts if p['eval'] is not None)
    floor = ev[len(ev) // 2] if ev else 0.0
    for p in parts:
        if p['eval'] is not None:
            p['eval'] = max(0.0, p['eval'] - floor)
    for p in parts:
        p['cost'] = max(p['time'], p['eval'] or 0.0)
        p['tips'] = _tips(p.pop('ob'), p.pop('m'), p['tris'], p['base'], p['eval'])
    parts.sort(key=lambda p: (-p['cost'], -p['tris']))
    from . import perf_view
    draw = perf_view.frame_ms()
    meshes = [m for m in bpy.data.meshes if m.users]
    verts = sum(len(m.vertices) for m in meshes)
    polys = sum(len(m.polygons) for m in meshes)
    loops = sum(len(m.loops) for m in meshes)
    mb = (verts * 12 + loops * 8 + polys * 12) / 1e6      # (positions, corners, faces - attributes on top)
    steps = getattr(context.preferences.edit, 'undo_steps', 0)
    rendered = []                                   # 0.24.376 (user: "렌더 켜고 작업해서 그래") views drawn by the render
    try:                                            # engine: every change sends the scene to it again
        for win in context.window_manager.windows:
            for area in win.screen.areas:
                if area.type == 'VIEW_3D' and area.spaces.active.shading.type == 'RENDERED':
                    rendered.append(context.scene.render.engine)
    except (AttributeError, ReferenceError):
        pass
    res = {'total': total, 'parts': parts, 'draw': draw, 'tris': sum(p['tris'] for p in parts),
           'n_vis': len(vis), 'n_all': len(obs), 'mesh_mb': mb, 'mesh_polys': polys, 'undo_steps': steps,
           'orphans': _orphans(), 'time': time.time(), 'rendered': rendered,
           'top_tris': max(parts, key=lambda p: p['tris']) if parts else None}
    res['advice'] = _advice(res)
    try:                                            # 0.24.385 the Render Check in the report too
        from . import render_hidden
        res['render_check'] = render_hidden.check_lines(context)
    except Exception:                               # (the measuring report never fails for it)
        res['render_check'] = []
    RESULT.clear()
    RESULT.update(res)
    return res


def _tips(o, mods, tris, base, ev=None):
    """What makes this part slow, and what to do (short)."""
    tips = []
    if base > 0 and tris == 0:
        tips.append(('empty', ('Shows nothing after its modifiers (a cut took all of it?) - select it and check',
                               '모디파이어 뒤에 아무것도 안 보임 (컷이 전부 잘랐나?) - 선택해서 확인')))
    if ev is not None and ev > 0.1 and ev > 2.0 * sum(x[2] for x in mods):
        tips.append(('own', (f'Computing it again takes {_ms(ev)} on its own, more than its modifiers - what hangs on '
                             f'it (cutters, copies, drivers) is computed with it: hide it while you work elsewhere',
                             f'혼자 다시 계산 {_ms(ev)} (모디파이어보다 큼 - 여기 걸린 커터 / 복사본 / 드라이버도 같이): '
                             f'다른 곳 작업할 땐 숨기기')))
    by = {}
    for name, typ, t, m in mods:
        by.setdefault(typ, []).append((name, t, m))
    b = by.get('BOOLEAN', [])
    if b:
        tips.append(('cut', (f'{len(b)} live cut(s) {_ms(sum(x[1] for x in b))}: Apply them when the shape is done '
                             f'(Live Stack > Apply All)',
                             f'라이브 컷 {len(b)} 개 {_ms(sum(x[1] for x in b))}: 모양이 끝났으면 적용 (실시간 스택 > 전체 적용)')))
    nodes = by.get('NODES', [])
    if nodes and sum(x[1] for x in nodes) > 0.02:
        nm = ", ".join(x[0] for x in nodes[:3])
        tips.append(('gn', (f'Geometry Nodes ({nm}) {_ms(sum(x[1] for x in nodes))}: apply when final',
                            f'지오메트리 노드 ({nm}) {_ms(sum(x[1] for x in nodes))}: 최종이면 적용')))
    sd = [x for x in by.get('SUBSURF', []) + by.get('MULTIRES', []) if getattr(x[2], 'levels', 0) > 0]
    if sd:
        lv = max(x[2].levels for x in sd)
        tips.append(('subd', (f'Subdivision level {lv} in the viewport: Subdiv 0 (renders keep it)',
                              f'서브디비전 뷰포트 레벨 {lv}: Subdiv 0 (렌더는 그대로)')))
    if base >= 1_000_000:
        tips.append(('dense', (f'{_fmt(base)} faces of its own: Decimate (Mesh Tools) or hide it while you work '
                               f'elsewhere', f'자체 면 {_fmt(base)}: 데시메이트 (메쉬 도구) 또는 다른 곳 작업할 때 숨기기')))
    elif tris >= 2_000_000:
        tips.append(('dense', (f'{_fmt(tris)} triangles shown: hide it while you work elsewhere',
                               f'보이는 삼각형 {_fmt(tris)}: 다른 곳 작업할 때 숨기기')))
    if len(mods) >= 8:
        tips.append(('stack', (f'{len(mods)} modifiers stacked: apply the finished ones',
                               f'모디파이어 {len(mods)} 개 쌓임: 끝난 것은 적용')))
    return tips


def _advice(r):
    """[(English, 한글)] - what to do, the most useful first."""
    out = []
    if r['total'] > 0.5:
        out.append((f'Every change to these parts computes them again: {_ms(r["total"])} for all - the slowest below',
                    f'파트를 바꿀 때마다 다시 계산: 전체 {_ms(r["total"])} - 느린 순서는 아래'))
    if r.get('rendered'):
        eng = 'Cycles' if 'CYCLES' in r['rendered'] else r['rendered'][0].replace('BLENDER_', '').title()
        tp = r.get('top_tris')
        big = (f' - "{tp["name"]}" alone is {_fmt(tp["tris"])} of the {_fmt(r["tris"])} triangles'
               if tp and tp['tris'] > 0.3 * max(r['tris'], 1) else '')
        out.insert(0, (f'The view is Rendered ({eng}): each change sends the scene to it again ({_fmt(r["tris"])} '
                       f'triangles){big}. Model in Solid / Material Preview, check in Rendered; or Fast (VIEW row: '
                       f'fewer samples, half resolution) and hide the heaviest parts',
                       f'뷰가 렌더 ({eng}) 상태: 바꿀 때마다 장면 전체 ({_fmt(r["tris"])} 삼각형) 를 렌더러에 다시 보냄'
                       + (f' - "{tp["name"]}" 하나가 {_fmt(tp["tris"])}' if big else '')
                       + '. 모델링은 솔리드 / 머티리얼 미리보기로, 확인할 때만 렌더; 또는 빠르게 (보기 줄: 샘플 적게, 해상도 절반) '
                         '+ 무거운 파트 숨기기'))
    mods = sum(p['time'] for p in r['parts'])
    if r['total'] > 1.0 and mods < 0.3 * r['total']:
        big = [p for p in r['parts'] if (p.get('eval') or 0) > 0.1][:3]
        names = ', '.join(f'{p["name"]} {_ms(p["eval"])}' for p in big)
        out.append((f'Modifiers are only {_ms(mods)} of it - each part timed on its own below (Blender computes all of '
                    f'them again after an Undo)' + (f': {names}' if names else ''),
                    f'모디파이어는 {_ms(mods)} 뿐 - 파트별 단독 시간은 아래 (되돌리기 하면 전부 다시 계산)'
                    + (f': {names}' if names else '')))
    if r['draw'] is not None and r['draw'] > 50:
        out.append((f'Drawing the view takes {r["draw"]:.0f} ms: Fast (VIEW row) or hide the heaviest parts',
                    f'화면 그리기 {r["draw"]:.0f} ms: 빠르게 (보기 줄) 켜거나 무거운 파트 숨기기'))
    if r['tris'] > 20_000_000:
        out.append((f'{_fmt(r["tris"])} triangles shown: hide the parts you are not working on',
                    f'보이는 삼각형 {_fmt(r["tris"])}: 작업 안 하는 파트는 숨기기'))
    if r['mesh_mb'] > 500 and r['undo_steps'] > 16:
        out.append((f'The meshes are {r["mesh_mb"]:.0f} MB and Undo keeps {r["undo_steps"]} steps: '
                    f'Preferences > System > Undo Steps 10-16 (each step copies what changed)',
                    f'메쉬 {r["mesh_mb"]:.0f} MB, 되돌리기 {r["undo_steps"]} 단계: 환경설정 > 시스템 > Undo Steps 10~16 '
                    f'(단계마다 바뀐 것을 복사)'))
    n = sum(r['orphans'].values())
    if n:
        what = ", ".join(f"{v} {k}" for k, v in r["orphans"].items())
        out.append((f'{n} unused data blocks kept ({what}): File > Clean Up > Purge Unused Data',
                    f'안 쓰는 데이터 {n} 개 ({what}): 파일 > 정리 > 사용 안 하는 데이터 제거'))
    if not out:
        out.append(('Nothing stands out: the scene is not heavy to compute or draw',
                    '눈에 띄는 원인 없음: 계산 / 그리기 모두 무겁지 않음'))
    return out


def report_text(r=None):
    r = r or RESULT
    if not r:
        return ''
    lines = ['Mecha Lab - Scene Diagnose',
             (f'View: Rendered ({", ".join(sorted(set(r["rendered"])))})' if r.get('rendered') else 'View: Solid / Material')
             + f' | Visible parts: {r["n_vis"]} of {r["n_all"]} | compute all again: {_ms(r["total"])} | '
             f'drawing: {"%.0f ms" % r["draw"] if r["draw"] is not None else "(move the view to measure)"} | '
             f'triangles shown: {_fmt(r["tris"])}',
             f'Meshes: {_fmt(r["mesh_polys"])} faces, about {r["mesh_mb"]:.0f} MB | Undo Steps: {r["undo_steps"]} | '
             f'unused data: {sum(r["orphans"].values())}', '']
    lines += ['* ' + a[0] for a in r['advice']]
    lines += [''] + r.get('render_check', [])          # 0.24.385 what is shown but not rendered
    lines.append('')
    for p in r['parts'][:30]:
        mods = ', '.join(f'{n} ({t_}) {_ms(s)}' for n, t_, s in p['mods'][:6])
        ev = f' (on its own {_ms(p["eval"])})' if p.get('eval') is not None else ''
        lines.append(f'{p["name"]}: modifiers {_ms(p["time"])}{ev}, {_fmt(p["tris"])} tris shown '
                     f'({_fmt(p["base"])} faces own)'
                     + (f' | {mods}' if mods else ''))
        for _k, tip in p['tips']:
            lines.append(f'    - {tip[0]}')
    return '\n'.join(lines)


class MCH_OT_scene_diagnose(bpy.types.Operator):
    """Measure what makes the scene slow - each visible part's modifiers computed again once (timed), the triangles
    drawn, the meshes' size for undo, unused data - nothing in the scene is changed"""
    bl_idname = 'mch.scene_diagnose'
    bl_label = 'Scene Diagnose'
    bl_options = {'REGISTER'}

    def execute(self, context):
        win = getattr(context, 'window', None)
        try:
            if win is not None:
                win.cursor_set('WAIT')
            r = diagnose(context)
        finally:
            if win is not None:
                try:
                    win.cursor_set('DEFAULT')
                except (AttributeError, ReferenceError):
                    pass
        print(report_text(r))
        try:
            from . import side_panel
            side_panel.dirty()
        except (ImportError, AttributeError):
            pass
        if getattr(context, 'window', None) is not None and not bpy.app.background:
            try:                                     # (the report in a window of its own: readable whatever room the
                bpy.ops.mch.scene_diag_show('INVOKE_DEFAULT')   #  side panel has)
            except RuntimeError:
                pass
        slow = r['parts'][0] if r['parts'] else None
        self.report({'INFO'}, f'Scene: compute all {_ms(r["total"])}'
                    + (f', slowest "{slow["name"]}" {_ms(slow["time"])}' if slow else '')
                    + ' - the list on the Render page; Copy Report for all of it')
        return {'FINISHED'}


class MCH_OT_scene_diag_show(bpy.types.Operator):
    """The last Scene Diagnose report in a window: the slowest parts (click = select), what to do, Copy Report"""
    bl_idname = 'mch.scene_diag_show'
    bl_label = 'Scene Diagnose'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        if not RESULT:
            return {'CANCELLED'}
        return context.window_manager.invoke_popup(self, width=720)

    def execute(self, context):
        return {'FINISHED'}

    def draw(self, context):
        from . import i18n
        ko = i18n.lang() == 'KO'
        r = RESULT
        lay = self.layout
        col = lay.column(align=True)
        col.label(text='씬 진단' if ko else 'Scene Diagnose', icon='INFO')
        dr = f'{r["draw"]:.0f} ms' if r['draw'] is not None else ('(뷰를 움직이면 잼)' if ko else '(move the view)')
        col.label(text=(f'보이는 파트 {r["n_vis"]} / {r["n_all"]} · 다시 계산 {_ms(r["total"])} · 그리기 {dr} · '
                        f'삼각형 {_fmt(r["tris"])}') if ko else
                  (f'Visible parts {r["n_vis"]} / {r["n_all"]} · compute again {_ms(r["total"])} · drawing {dr} · '
                   f'{_fmt(r["tris"])} triangles'))
        col.label(text=(f'메쉬 {_fmt(r["mesh_polys"])} 면 (약 {r["mesh_mb"]:.0f} MB) · Undo Steps {r["undo_steps"]} · '
                        f'안 쓰는 데이터 {sum(r["orphans"].values())}') if ko else
                  (f'Meshes {_fmt(r["mesh_polys"])} faces (about {r["mesh_mb"]:.0f} MB) · Undo Steps '
                   f'{r["undo_steps"]} · unused data {sum(r["orphans"].values())}'))
        box = lay.box().column(align=True)
        for a in r['advice']:
            box.label(text=a[1] if ko else a[0], icon='RIGHTARROW_THIN')
        lay.label(text='느린 파트 (클릭 = 선택)' if ko else 'Slowest parts (click = select)')
        shown = 0
        for p in r['parts']:
            if shown >= 12 or (p['cost'] < 0.001 and p['tris'] < 100_000):
                continue
            shown += 1
            b = lay.box().column(align=True)
            top = ', '.join(f'{n} {_ms(t)}' for n, _ty, t in p['mods'][:3] if t > 0.0005)
            o = b.operator('mch.perf_part', text=f'{p["name"]}   {_ms(p["cost"])}   {_fmt(p["tris"])} tris'
                           + (f'   ({top})' if top else ''), emboss=True)
            o.name, o.action = p['name'], 'SELECT'
            for _k, tip in p['tips']:
                b.label(text=tip[1] if ko else tip[0])
        if not shown:
            lay.label(text='계산이 무거운 파트 없음' if ko else 'No part is heavy to compute')
        lay.operator('mch.scene_diag_copy', icon='COPYDOWN')


class MCH_OT_scene_diag_copy(bpy.types.Operator):
    """Copy the last Scene Diagnose report to the clipboard (to paste it in a message)"""
    bl_idname = 'mch.scene_diag_copy'
    bl_label = 'Copy Report'
    bl_options = {'INTERNAL'}

    def execute(self, context):
        txt = report_text()
        if not txt:
            return {'CANCELLED'}
        context.window_manager.clipboard = txt
        self.report({'INFO'}, 'Scene report copied - paste it (Ctrl+V)')
        return {'FINISHED'}


def rows(b, context, sx, sw):
    """The Performance section's Diagnose rows (perf_view.section)."""
    from . import mech_shader_ui as mu, i18n
    ko = i18n.lang() == 'KO'
    cells = [mu.button('Scene Diagnose', 'mch.scene_diagnose')]
    if RESULT:
        cells.append(mu.button('Copy Report', 'mch.scene_diag_copy'))
    b.place_row(cells, sx, sw, columns=len(cells))
    r = RESULT
    if not r:
        return
    b.note(('note', (f'다시 계산: 전체 {_ms(r["total"])} · 보이는 파트 {r["n_vis"]} 개' if ko else
                     f'Compute again: {_ms(r["total"])} for all {r["n_vis"]} visible parts'), r['total'] > 0.5,
            None, None, None, True), sx, sw)
    for a in r['advice']:
        b.note(('note', a[1] if ko else a[0], False, None, None, None, True), sx, sw)
    for p in r['parts'][:TOP]:
        if p['cost'] < 0.001 and p['tris'] < 100_000:
            continue
        top = p['mods'][0] if p['mods'] else None
        label = f'{p["name"]}  {_ms(p["cost"])}' + (f' · {top[0]} {_ms(top[2])}' if top and top[2] > 0.0005 else '') \
            + f' · {_fmt(p["tris"])}'
        b.place_row([mu._cell('tbtn', label, ('op', 'mch.perf_part', {'name': p['name'], 'action': 'SELECT'}))],
                    sx, sw, columns=1)
        for _k, tip in p['tips'][:2]:
            b.note(('note', '  ' + (tip[1] if ko else tip[0]), False, None, None, None, True), sx, sw)


CLASSES = (MCH_OT_scene_diagnose, MCH_OT_scene_diag_show, MCH_OT_scene_diag_copy)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(c)
        except RuntimeError:
            pass
    RESULT.clear()
