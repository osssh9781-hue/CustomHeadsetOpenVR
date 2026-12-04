"""0.24.180 (user: "내가 눈을 끈 메쉬들을 렌더를 안 하게, 눈 끈 거만 한 번에 카메라 꺼지게 가능? 다시 켜는 것도"): two
buttons in the Layers window -

* **Hidden: No Render** - every part whose eye is off (its own, or its folder's) is left out of renders too (its camera
  off: ``hide_render``), all at once; each one so turned off is marked;
* **Render Again** - only the parts this turned off back in renders (a part you turned off yourself stays off).

0.24.270 (user: "눈 꺼 놓은 거는 렌더할 때 끌 수 있게 해 달라고 했는데 왜 계속 켜져 있어" - a hair with its eye off but its
camera on rendered in F12): **Auto** (on by default) - an eye turned off (the object's own eye, or its folder's eye in
the outliner / Layers window) turns its camera off at once, marked; the eye on again turns the camera back on (only the
ones Auto turned off).  So F12, the Rendered view and Quick Render all leave out what you hid.  Only the change is
acted on: a camera you turn on again yourself while the eye stays off is left on.  Folders switched off with Blender's
"Disable in Viewports" (the monitor) are not eyes and are left alone (Light Copies uses them).
"""
from __future__ import annotations

import time

import bpy

MARK = 'mch_render_off'
KINDS = {'MESH', 'CURVE', 'CURVES', 'SURFACE', 'META', 'FONT', 'POINTCLOUD', 'VOLUME'}


def eye_off(ob):
    try:
        return ob.hide_get() or not ob.visible_get()
    except RuntimeError:                              # (not in this view layer)
        return False


def instanced(scene):
    """0.24.381 (user: "이 팔 도대체 왜 렌더가 안 돼?") names of the objects a collection instance in the scene shows
    (nested instances too).  Their eye off only hides the original - the instance still shows them - but their
    camera off takes them out of the instance's render too: never turned off here, and put back if they were."""
    out = set()
    seen = set()

    def walk(coll):
        if coll is None or coll.name in seen:
            return
        seen.add(coll.name)
        for o in coll.objects:
            out.add(o.name)
            if o.instance_type == 'COLLECTION':
                walk(o.instance_collection)
        for ch in coll.children:
            walk(ch)
    try:
        for o in scene.objects:
            if o.instance_type == 'COLLECTION' and o.instance_collection is not None:
                walk(o.instance_collection)
    except (ReferenceError, AttributeError):
        pass
    return out


def hidden_parts(context):
    shown = instanced(context.scene)
    return [o for o in context.view_layer.objects if o.type in KINDS and eye_off(o) and o.name not in shown]


def turned_off(scene=None):
    return [o for o in bpy.data.objects if o.get(MARK)]


def no_render(context):
    """The eye-off parts out of renders.  Returns how many were turned off now."""
    n = 0
    for o in hidden_parts(context):
        if o.hide_render:
            continue                                  # (off already - yours: not marked, left as it is)
        o.hide_render = True
        o[MARK] = 1
        n += 1
    return n


def render_again():
    n = 0
    for o in turned_off():
        o.hide_render = False
        del o[MARK]
        n += 1
    return n


# --- 0.24.270 Auto ---------------------------------------------------------------------------------------------

_LAST = {}                                            # view layer key -> the names whose eye was off last time
_BUSY = [False]


def _eyes_off(view_layer):
    """Names of the parts whose eye is off: their own, or a folder's eye (a layer collection's hide_viewport)."""
    by_folder = set()

    def walk(lc, hidden):
        hidden = hidden or lc.hide_viewport
        if hidden and not lc.exclude:
            by_folder.update(o.name for o in lc.collection.objects)
        for ch in lc.children:
            walk(ch, hidden)
    walk(view_layer.layer_collection, False)
    out = set()
    for o in view_layer.objects:
        if o.type not in KINDS:
            continue
        try:
            if o.name in by_folder or o.hide_get(view_layer=view_layer):
                out.add(o.name)
        except (RuntimeError, TypeError):
            pass
    return out


def _in_layer(o, view_layer):
    try:
        return view_layer.objects.get(o.name) is o
    except (ReferenceError, AttributeError):
        return False


def fix_marks(scene, view_layer):
    """0.24.384 the cameras this turned off that should be on (eye on again, or what an instance shows) back on -
    run before a render and after a file is opened, Auto on or off.  Returns how many."""
    now = _eyes_off(view_layer)
    shown = instanced(scene)
    n = 0
    _BUSY[0] = True
    try:
        for o in turned_off():
            if (o.name not in now and _in_layer(o, view_layer)) or o.name in shown:
                try:
                    o.hide_render = False
                    del o[MARK]
                    n += 1
                except (AttributeError, ReferenceError, KeyError):
                    pass
    finally:
        _BUSY[0] = False
    return n


def auto_on(scene):
    return bool(getattr(scene, 'mch_hidden_auto', True))


def sync(scene, view_layer, first=False):
    """Eyes turned off since last time: their cameras off (marked); eyes back on: the marked cameras on."""
    key = (scene.name, view_layer.name)
    now = _eyes_off(view_layer)
    before = set() if first else _LAST.get(key)
    _LAST[key] = now
    if before is None:                                # (the first look after loading: what is hidden now)
        before = set()
    shown = instanced(scene)
    went_off, came_on = now - before - shown, before - now
    obs = bpy.data.objects
    _BUSY[0] = True
    try:
        for n in went_off:
            o = obs.get(n)
            if o is not None and not o.hide_render:
                o.hide_render = True
                o[MARK] = 1
        # 0.24.384 (user's file: 103 parts eye on, camera off, after reopening the file) every part this turned off
        # whose eye is on now goes back - not only the ones seen going on since the file was opened
        back = {o.name for o in turned_off() if o.name not in now and _in_layer(o, view_layer)}
        for n in came_on | back | {n for n in shown if n in obs and obs[n].get(MARK)}:
            o = obs.get(n)                            # (0.24.381 and an instance's original this had turned off)
            if o is not None and o.get(MARK):
                o.hide_render = False
                del o[MARK]
    finally:
        _BUSY[0] = False
    return len(went_off), len(came_on)


THROTTLE = 0.2              # 0.24.349 seconds between two looks while updates stream in (a drag, a sculpt stroke)
_LAST_T = [0.0]


def _later():
    """The look skipped during a burst of updates, made once it is over (the last state always counts)."""
    try:
        sc = bpy.context.scene
        if sc is not None:
            _on_update(sc, None, force=True)
    except (ReferenceError, AttributeError, RuntimeError):
        pass
    return None


def _on_update(scene, depsgraph=None, force=False):
    if _BUSY[0] or not auto_on(scene):
        return
    now = time.monotonic()
    if not force and not bpy.app.background and now - _LAST_T[0] < THROTTLE:   # (0.24.349 every object's eye
        #                                              was read at every update:
        if not bpy.app.timers.is_registered(_later):   #  ~1.3 ms with 2,000 objects; now ~5 times a second)
            bpy.app.timers.register(_later, first_interval=THROTTLE)
        return
    _LAST_T[0] = now
    try:
        ctx = bpy.context
        if getattr(ctx, 'mode', 'OBJECT') not in {'OBJECT'}:
            return                                    # (sculpting / editing: eyes are not touched there)
        vl = depsgraph.view_layer if depsgraph is not None else ctx.view_layer
        sync(scene, vl)
    except (ReferenceError, AttributeError, RuntimeError):
        pass


def _on_load(*_a):
    _LAST.clear()
    if not bpy.app.timers.is_registered(_after_load):
        bpy.app.timers.register(_after_load, first_interval=0.1)


def _after_load():
    """0.24.384 a file opened: the cameras left off by an older version that should be on, back on."""
    try:
        sc, vl = bpy.context.scene, bpy.context.view_layer
        if sc is not None and vl is not None:
            fix_marks(sc, vl)
    except (ReferenceError, AttributeError, RuntimeError):
        pass
    return None


def _auto_upd(self, context):
    sc = self if isinstance(self, bpy.types.Scene) else context.scene
    if sc.mch_hidden_auto:
        _LAST.pop((sc.name, context.view_layer.name), None)
        sync(sc, context.view_layer, first=True)
    else:
        render_again()


class MCH_OT_hidden_auto(bpy.types.Operator):
    """Auto: turning an eye off turns its camera off too (F12, Rendered view and Quick Render leave it out); the eye
    on again turns it back on"""
    bl_idname = 'mch.hidden_auto'
    bl_label = 'Hidden = No Render (Auto)'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        context.scene.mch_hidden_auto = not context.scene.mch_hidden_auto
        return {'FINISHED'}


class MCH_OT_hidden_no_render(bpy.types.Operator):
    """Every part with its eye off (its own or its folder's) left out of renders too - its camera off - all at once"""
    bl_idname = 'mch.hidden_no_render'
    bl_label = 'Hidden: No Render'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        n = no_render(context)
        self.report({'INFO'}, f'{n} hidden part{"s" if n != 1 else ""} left out of renders' if n else
                    'No hidden part to leave out of renders')
        return {'FINISHED'}


class MCH_OT_render_again(bpy.types.Operator):
    """The parts "Hidden: No Render" turned off back in renders (one you turned off yourself stays off)"""
    bl_idname = 'mch.render_again'
    bl_label = 'Render Again'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        n = render_again()
        self.report({'INFO'}, f'{n} part{"s" if n != 1 else ""} back in renders')
        return {'FINISHED'}


def toolbar_cells(context):
    """The Layers window's row: (label, action, enabled)."""
    hid = len([o for o in hidden_parts(context) if not o.hide_render])
    back = len(turned_off())
    auto = auto_on(context.scene)
    return [(('Auto: Hidden = No Render' if auto else 'Auto: Off'), ('op', 'mch.hidden_auto', {}), True),
            (f'No Render ({hid})', ('op', 'mch.hidden_no_render', {}), hid > 0),        # (the eye-off ones)
            (f'Render Again ({back})', ('op', 'mch.render_again', {}), back > 0)]


def toolbar_cells2(context):
    """0.24.382 a row of its own: the selected ones' cameras on."""
    n = selected_off(context)
    return [(f'Render Selected ({n})', ('op', 'mch.render_selected', {}), n > 0),
            ('Render Check', ('op', 'mch.render_check', {}), True),
            ('Instances Only', ('op', 'mch.instance_only', {}), any(o.instance_type == 'COLLECTION'
                                                                     for o in context.scene.objects))]


def _with_shown(objs):
    """``objs`` and, for a collection instance among them, every object it shows (nested ones too)."""
    out, seen = [], set()

    def add(o):
        if o.name in seen:
            return
        seen.add(o.name)
        out.append(o)
        if o.instance_type == 'COLLECTION' and o.instance_collection is not None:
            walk(o.instance_collection)

    done = set()

    def walk(coll):
        if coll.name in done:
            return
        done.add(coll.name)
        for o in coll.objects:
            add(o)
        for ch in coll.children:
            walk(ch)
    for o in objs:
        add(o)
    return out


def shown_by(instancers):
    """0.24.383 names of the objects these collection instances show (nested ones too), not the instancers."""
    own = {o.name for o in instancers}
    return {o.name for o in _with_shown(instancers)} - own


def render_on(objs):
    """0.24.382 (user: "뷰포트에서 내가 선택한 것들의 카메라를 한 번에 켜게") the cameras of ``objs`` on - an instance's
    shown objects too (an instance renders only what its originals let render).  Returns how many were off."""
    n = 0
    for o in _with_shown(objs):
        try:
            if o.hide_render:
                o.hide_render = False
                n += 1
            if o.get(MARK):
                del o[MARK]
        except (AttributeError, ReferenceError):
            pass
    return n


def selected_off(context):
    try:
        return sum(1 for o in _with_shown(list(context.selected_objects)) if o.hide_render)
    except (AttributeError, ReferenceError):
        return 0


class MCH_OT_render_selected(bpy.types.Operator):
    """Turn the selected objects' cameras on (back in F12, the Rendered view and Quick Render) - a collection
    instance's shown parts too"""
    bl_idname = 'mch.render_selected'
    bl_label = 'Render Selected'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(getattr(context, 'selected_objects', None))

    def execute(self, context):
        n = render_on(list(context.selected_objects))
        self.report({'INFO'}, f'Render on: {n} object(s)' if n else 'The selected ones render already')
        return {'FINISHED'}


# --- 0.24.385 Render Check (user: "또 그 팔만 안 나와" - the file too big to send) -----------------------------------
# What is shown in the viewport but left out of renders, and why - the object's camera, a folder's (collection's)
# camera, a collection instance's originals / folders, ray visibility, holdout, a modifier off in renders, a part
# linked from another .blend (changeable only there).

REASONS = {
    'camera': ('camera (render) off', '카메라 (렌더) 꺼짐'),
    'folder': ('its folder\'s camera off', '폴더 (컬렉션) 카메라 꺼짐'),
    'inst_obj': ('an original of a shown instance: camera off', '보이는 인스턴스의 원본: 카메라 꺼짐'),
    'inst_folder': ('a folder inside a shown instance: camera off', '보이는 인스턴스 안의 폴더: 카메라 꺼짐'),
    'inst_src': ('its folder\'s camera off - it is what a shown instance shows, so the instance is out too '
                 '(Instances Only hides the originals and keeps the instances)',
                 '폴더 카메라 꺼짐 - 보이는 인스턴스의 원본 폴더라 인스턴스도 빠짐 (원본만 숨기려면 "인스턴스만")'),
    'stray': ('renders where hidden originals are, but is not in their folder - part of it? select it, M into the folder',
              '숨긴 원본 자리에서 렌더되는데 그 폴더에 없음 - 원본 일부면 선택된 상태에서 M 으로 폴더에 넣기'),
    'ray': ('Visibility > Camera ray off', '가시성 > 카메라 레이 꺼짐'),
    'holdout': ('Holdout on (renders as a hole)', '홀드아웃 켜짐 (구멍으로 렌더)'),
    'layer': ('its folder is Holdout / Indirect Only in the view layer', '뷰 레이어에서 폴더가 홀드아웃 / 간접 전용'),
    'mod': ('a modifier on in the viewport, off in renders (shown only - not changed)',
            '뷰포트에선 켜지고 렌더에선 꺼진 모디파이어 (알려만 줌 - 안 바꿈)'),
    'linked': ('linked from another file - change it there', '다른 파일에서 링크됨 - 그 파일에서 바꿔야 함'),
}


def _coll_parents(scene):
    par = {}

    def walk(c):
        for ch in c.children:
            par.setdefault(ch.name, []).append(c)
            walk(ch)
    walk(scene.collection)
    return par


def _layer_flags(view_layer):
    out = {}

    def walk(lc):
        out[lc.collection.name] = (lc.holdout, lc.indirect_only)
        for ch in lc.children:
            walk(ch)
    walk(view_layer.layer_collection)
    return out


def _folder_off(o, par):
    """The first folder (this one or a parent) of ``o`` whose camera is off, in the scene tree - or None."""
    for c in o.users_collection:
        seen, todo = set(), [c]
        while todo:
            x = todo.pop()
            if x.name in seen:
                continue
            seen.add(x.name)
            if x.hide_render:
                return x
            todo += par.get(x.name, [])
    return None


def render_check(context):
    """[(object, [(reason key, detail)], fixable here)] - shown in the viewport but (partly) left out of renders."""
    scene, vl = context.scene, context.view_layer
    par = _coll_parents(scene)
    flags = _layer_flags(vl)
    out, seen = [], set()

    def add(o, why):
        if not why or o.name in seen:
            return
        seen.add(o.name)
        if o.library is not None or getattr(o, 'override_library', None) is not None:
            lib = o.library or getattr(o.override_library.reference, 'library', None)
            why.append(('linked', getattr(lib, 'filepath', '') or ''))
        out.append((o, why, o.library is None))

    def own(o):
        why = []
        if o.hide_render:
            why.append(('camera', ''))
        if hasattr(o, 'visible_camera') and not o.visible_camera:
            why.append(('ray', ''))
        if getattr(o, 'is_holdout', False):
            why.append(('holdout', ''))
        from . import light_copies
        for m in getattr(o, 'modifiers', ()):
            if m.show_viewport and not m.show_render and m.name != light_copies.MOD:   # (the light copy's own)
                why.append(('mod', f'{m.name} ({m.type})'))
        return why

    def walk_inst(coll, path, done):
        if coll is None or coll.name in done:
            return
        done.add(coll.name)
        for o in coll.objects:
            why = []
            if o.hide_render:
                why.append(('inst_obj', path))
            add(o, why)
            if o.instance_type == 'COLLECTION' and not o.hide_render:
                walk_inst(o.instance_collection, f'{path} > {o.name}', done)
        for ch in coll.children:
            if ch.hide_render:
                for o in _deep(ch):
                    add(o, [('inst_folder', f'{path} > {ch.name}')])
            else:
                walk_inst(ch, path, done)

    used_off = {o.instance_collection.name for o in vl.objects
                if o.instance_type == 'COLLECTION' and o.instance_collection is not None
                and o.instance_collection.hide_render}
    for o in vl.objects:
        try:
            if not o.visible_get():
                continue
        except RuntimeError:
            continue
        why = own(o) if (o.type in KINDS or o.instance_type == 'COLLECTION') else []
        f = _folder_off(o, par)
        if f is not None:                                 # (0.24.386 the folder a shown instance shows: say so)
            why.append(('inst_src' if f.name in used_off else 'folder', f.name))
        for c in o.users_collection:
            h, ind = flags.get(c.name, (False, False))
            if h or ind:
                why.append(('layer', c.name))
                break
        if o.type in KINDS:
            add(o, why)
        if o.instance_type == 'COLLECTION' and o.instance_collection is not None and not why:
            walk_inst(o.instance_collection, o.name, set())
        elif o.instance_type == 'COLLECTION' and why:
            add(o, why)
    for o, cname in strays(context):
        add(o, [('stray', cname)])
    return out


def _box(objs):
    from mathutils import Vector
    lo, hi = None, None
    for o in objs:
        if o.type not in KINDS:
            continue
        try:
            pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        except (AttributeError, ReferenceError):
            continue
        for p in pts:
            lo = p.copy() if lo is None else Vector(map(min, lo, p))
            hi = p.copy() if hi is None else Vector(map(max, hi, p))
    return lo, hi


def strays(context):
    """0.24.387 (user: the piece left in the middle after Instances Only) parts that render where the hidden originals
    of a collection instance are, but are not in that folder.  [(object, folder name)]"""
    from mathutils import Vector
    scene, vl = context.scene, context.view_layer
    out, seen = [], set()
    folders = {}
    for o in scene.objects:
        c = getattr(o, 'instance_collection', None)
        if o.instance_type == 'COLLECTION' and c is not None:
            folders[c.name] = c
    for c in folders.values():
        members = _deep(c)
        names = {m.name for m in members}
        try:
            shown = [m for m in members if vl.objects.get(m.name) is m and m.visible_get()]
        except RuntimeError:
            shown = []
        if shown or not members:                       # (originals shown: nothing hides there)
            continue
        lo, hi = _box(members)
        if lo is None:
            continue
        pad = max((hi - lo).length * 0.02, 1e-4)
        lo, hi = lo - Vector((pad,) * 3), hi + Vector((pad,) * 3)
        for o in vl.objects:
            if o.name in names or o.name in seen or o.type not in KINDS or o.hide_render:
                continue
            if o.type == 'MESH' and not len(o.data.vertices):
                continue                               # (nothing to render)
            try:
                if not o.visible_get():
                    continue
            except RuntimeError:
                continue
            a, b = _box([o])
            if a is None:
                continue
            if all(lo[i] <= a[i] and b[i] <= hi[i] for i in range(3)):   # (all of it inside the originals' box)
                seen.add(o.name)
                out.append((o, c.name))
    return out


def _deep(coll):
    from . import live_ref
    return live_ref.deep_objects(coll)


def render_check_fix(context):
    """Everything the check found that can be changed in this file turned back on: cameras (objects and folders),
    camera rays, holdout (a modifier off in renders is only listed).  Returns (fixed, linked ones left)."""
    n, left = 0, 0
    par = _coll_parents(context.scene)
    for o, why, ok in render_check(context):
        if not ok:
            left += 1
            continue
        keys = {k for k, _d in why}
        if keys <= {'mod', 'stray'}:
            continue
        try:
            if keys & {'camera', 'inst_obj'} and o.hide_render:
                o.hide_render = False
            if 'ray' in keys:
                o.visible_camera = True
            if 'holdout' in keys:
                o.is_holdout = False
            if 'folder' in keys:
                f = _folder_off(o, par)
                while f is not None:
                    f.hide_render = False
                    f = _folder_off(o, par)
            for k, d in why:
                if k == 'inst_src':
                    c = bpy.data.collections.get(d)
                    if c is not None and c.library is None:
                        c.hide_render = False
                if k == 'inst_folder':
                    c = bpy.data.collections.get(d.rsplit(' > ', 1)[-1])
                    if c is not None and c.library is None:
                        c.hide_render = False
            if o.get(MARK):
                del o[MARK]
            n += 1
        except (AttributeError, ReferenceError, RuntimeError, TypeError):
            left += 1
    return n, left


def check_lines(context, ko=False, limit=40):
    rows = render_check(context)
    if not rows:
        return ['렌더 검사: 뷰포트에 보이는 것은 모두 렌더됨' if ko else 'Render Check: everything shown renders']
    lines = [(f'렌더 검사: 보이는데 렌더에서 빠지는 것 {len(rows)} 개' if ko
              else f'Render Check: {len(rows)} shown but left out of renders')]
    for o, why, _ok in rows[:limit]:
        txt = '; '.join(REASONS[k][1 if ko else 0] + (f' ({d})' if d else '') for k, d in why)
        lines.append(f'  {o.name}: {txt}')
    if len(rows) > limit:
        lines.append(f'  ... +{len(rows) - limit}')
    return lines


class MCH_OT_render_check(bpy.types.Operator):
    """Find what is shown in the viewport but left out of renders, and why (camera off, a folder's camera off, an
    instance's originals, ray visibility, holdout, modifiers off in renders, linked from another file)"""
    bl_idname = 'mch.render_check'
    bl_label = 'Render Check'
    bl_options = {'REGISTER'}

    def execute(self, context):
        from . import i18n
        ko = i18n.lang() == 'KO'
        lines = check_lines(context, ko)
        print('\n'.join(lines))
        st = strays(context)
        if st:                                         # (0.24.387 the pieces left where originals hide: selected)
            for o in list(context.selected_objects):
                o.select_set(False)
            for o, _c in st:
                try:
                    o.select_set(True)
                except RuntimeError:
                    pass
            context.view_layer.objects.active = st[0][0]
        LAST_CHECK[:] = lines
        try:
            context.window_manager.clipboard = '\n'.join(lines)
        except (AttributeError, RuntimeError):
            pass
        if getattr(context, 'window', None) is not None and not bpy.app.background:
            try:
                bpy.ops.mch.render_check_show('INVOKE_DEFAULT')
            except RuntimeError:
                pass
        self.report({'INFO'}, lines[0] + (' (복사됨)' if ko else ' (copied)'))
        return {'FINISHED'}


LAST_CHECK = []


class MCH_OT_render_check_show(bpy.types.Operator):
    """The Render Check list"""
    bl_idname = 'mch.render_check_show'
    bl_label = 'Render Check'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=720, confirm_text='Render All Shown')

    def draw(self, context):
        col = self.layout.column(align=True)
        for ln in LAST_CHECK[:45]:
            col.label(text=ln)

    def execute(self, context):
        return bpy.ops.mch.render_check_fix()


class MCH_OT_render_check_fix(bpy.types.Operator):
    """Turn back on everything the Render Check found that this file can change (cameras of parts and folders,
    camera rays, holdout); parts linked from another file are listed - change them there"""
    bl_idname = 'mch.render_check_fix'
    bl_label = 'Render All Shown'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        n, left = render_check_fix(context)
        self.report({'INFO'} if not left else {'WARNING'},
                    f'Render on: {n}' + (f' - {left} linked from another file: open that file and press this there'
                                         if left else ''))
        return {'FINISHED'}


# --- 0.24.386 Instances Only (user: "컬렉션 원본이 렌더 오브젝트 앞에 있어서 계속 보여서 끈 거야") ------------------
# The originals of a collection instance out of the view (viewport and renders) while the instances still show:
# their folder is put in the scene's tree (if it was not), the originals stay only in it, and the folder is
# excluded from the view layer (its checkbox in the Outliner off - tick it again to edit the originals).
# A folder's camera off instead takes the instances out of renders too.

def _scene_colls(scene):
    return {scene.collection.name: scene.collection, **{c.name: c for c in scene.collection.children_recursive}}


def _layer_coll(view_layer, coll):
    todo = [view_layer.layer_collection]
    while todo:
        lc = todo.pop()
        if lc.collection is coll:
            return lc
        todo += list(lc.children)
    return None


def instance_only(context, instancers):
    """Returns the names of the folders done."""
    scene, vl = context.scene, context.view_layer
    done = []
    for inst in instancers:
        coll = getattr(inst, 'instance_collection', None)
        if inst.instance_type != 'COLLECTION' or coll is None or coll.name in done or coll.library is not None:
            continue
        if inst.name in coll.objects:
            continue                                  # (an instance inside its own folder: left alone)
        tree = _scene_colls(scene)
        if coll.name not in tree or coll is scene.collection:
            scene.collection.children.link(coll)
            tree = _scene_colls(scene)
        inside = set(_deep(coll))
        for o in inside:
            for u in list(o.users_collection):
                if u is coll or u.name not in tree or u in _with_children(coll):
                    continue
                if o is inst:
                    continue
                u.objects.unlink(o)               # (only in its folder now: the folder's checkbox shows / hides it)
        coll.hide_render = False                  # (the folder's camera off would take the instances out too)
        for o in inside:
            if o.get(MARK):
                o.hide_render = False
                del o[MARK]
        lc = _layer_coll(vl, coll)
        if lc is not None:
            lc.exclude = True
        done.append(coll.name)
    return done


def _with_children(coll):
    out, todo = [], [coll]
    while todo:
        c = todo.pop()
        out.append(c)
        todo += list(c.children)
    return out


class MCH_OT_instance_only(bpy.types.Operator):
    """The originals of the selected collection instances out of the view and renders, the instances kept: their
    folder is excluded from the view layer (tick its checkbox in the Outliner to edit the originals again).  Nothing
    selected: every collection instance in the scene"""
    bl_idname = 'mch.instance_only'
    bl_label = 'Instances Only'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        sel = [o for o in getattr(context, 'selected_objects', ()) if o.instance_type == 'COLLECTION']
        insts = sel or [o for o in context.scene.objects if o.instance_type == 'COLLECTION']
        done = instance_only(context, insts)
        if not done:
            self.report({'WARNING'}, 'No collection instance (select one)')
            return {'CANCELLED'}
        st = strays(context)
        if st:                                       # 0.24.387 pieces left where the originals were: selected + said
            for o in list(context.selected_objects):
                o.select_set(False)
            for o, _c in st:
                o.select_set(True)
            context.view_layer.objects.active = st[0][0]
            self.report({'WARNING'}, f'Originals out ({", ".join(done)}) - {len(st)} piece(s) left where they were, not '
                                     f'in the folder (selected: {", ".join(o.name for o, _c in st[:4])}) - part of it? '
                                     f'M into the folder')
            return {'FINISHED'}
        self.report({'INFO'}, f'Originals out, instances kept: {", ".join(done)} (Outliner checkbox: edit them again)')
        return {'FINISHED'}


CLASSES = (MCH_OT_instance_only, MCH_OT_hidden_auto, MCH_OT_hidden_no_render, MCH_OT_render_again, MCH_OT_render_selected,
           MCH_OT_render_check, MCH_OT_render_check_show, MCH_OT_render_check_fix)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.mch_hidden_auto = bpy.props.BoolProperty(
        name='Hidden = No Render (Auto)', default=True, update=_auto_upd,
        description='Turning an eye off turns its camera off too (F12, Rendered view and Quick Render leave it out); '
                    'the eye on again turns it back on')
    if _on_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_update)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)


def unregister():
    if bpy.app.timers.is_registered(_after_load):
        bpy.app.timers.unregister(_after_load)
    if bpy.app.timers.is_registered(_later):
        bpy.app.timers.unregister(_later)
    if _on_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_update)
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    if hasattr(bpy.types.Scene, 'mch_hidden_auto'):
        del bpy.types.Scene.mch_hidden_auto
    for c in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(c)
        except RuntimeError:
            pass
