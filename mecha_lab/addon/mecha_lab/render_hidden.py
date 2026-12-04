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
    return [(f'Render Selected ({n})', ('op', 'mch.render_selected', {}), n > 0)]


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


CLASSES = (MCH_OT_hidden_auto, MCH_OT_hidden_no_render, MCH_OT_render_again, MCH_OT_render_selected)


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
