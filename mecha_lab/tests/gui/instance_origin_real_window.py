"""Real window (0.24.392, user: "왜 콜렉션에는 오리진 투 지오메트리랑 오리진 투 커서가 안 먹혀?"): a collection instance
selected, REAL clicks on the middle bar's Origin to Geometry / Origin to 3D Cursor move its origin, nothing moves."""
import os
import subprocess
import sys
import time

import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'addon'))
import mecha_lab  # noqa: E402
from mecha_lab import side_panel as sp, ui_bars  # noqa: E402
from mecha_lab.ui_gpu import ui_factor  # noqa: E402
from mathutils import Euler, Vector  # noqa: E402
import math  # noqa: E402

OUT = sys.argv[-1]
os.makedirs(OUT, exist_ok=True)
LOG = open(os.path.join(OUT, 'log.txt'), 'w')


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True)
    LOG.write(s + '\n')
    LOG.flush()


mecha_lab.register()
C = bpy.context


def xdo(*args):
    subprocess.run(['xdotool', *map(str, args)], check=False)


def wins():
    r = subprocess.run(['xdotool', 'search', '--name', 'Blender'], capture_output=True, text=True)
    return r.stdout.split()


def focus(wid=None):
    for w_ in ([wid] if wid else wins()):
        subprocess.run(['xdotool', 'windowfocus', '--sync', w_], check=False)


def view3d():
    for w in C.window_manager.windows:
        for a in w.screen.areas:
            if a.type == 'VIEW_3D':
                return w, a, next(r for r in a.regions if r.type == 'WINDOW')
    return None, None, None


def shot(name):
    path = os.path.join(OUT, name)
    os.system(f'import -window root "{path}"')
    log('shot', name, os.path.exists(path))
    return path


DRAWS = {'n': 0, 'last': 0.0}


def _count_draw():
    DRAWS['n'] += 1
    DRAWS['last'] = time.perf_counter()


def wait_draws(n, limit=120.0):
    """Until ``n`` more redraws of the 3D view happened (the panel shows what sp.items says)."""
    w, a, r = view3d()
    n0 = DRAWS['n']
    t0 = time.perf_counter()
    while DRAWS['n'] < n0 + n and time.perf_counter() - t0 < limit:
        a.tag_redraw()
        yield 0.1


def view_change_draw(a, rv, angle):
    """Seconds from a view change to the end of the redraw it causes."""
    n0 = DRAWS['n']
    t0 = time.perf_counter()
    rv.view_rotation = Euler((1.0, 0.0, angle)).to_quaternion()
    a.tag_redraw()
    while DRAWS['n'] == n0 and time.perf_counter() - t0 < 120:
        yield 0.01
    return DRAWS['last'] - t0


def press(it):
    w, a, r = view3d()
    x, y = int(r.x + it.x + it.w / 2), int(w.height - (r.y + it.y + it.h / 2))
    xdo('mousemove', x, y)
    yield 0.6
    xdo('click', 1)
    yield 1.0


def panel_item(label):
    w, a, r = view3d()
    with C.temp_override(window=w, area=a, region=r):
        its = sp.items(C, r.width, r.height, ui_factor(C, r))
    return next((i for i in its if getattr(i, 'label', '') == label and i.clickable()), None)


def scrolled_item(label):
    """The panel scrolled until the cell ``label`` is in its window; the cell (after two redraws), or None."""
    w, a, r = view3d()
    C.window_manager.mch_side_scroll = 0.0
    yield from wait_draws(2)
    for _i in range(40):
        it = panel_item(label)
        if it is not None:
            yield from wait_draws(2)
            return panel_item(label)
        with C.temp_override(window=w, area=a, region=r):
            sp.scroll_by(C, r.width, r.height, ui_factor(C, r), 120)
        yield from wait_draws(1)
    return None




def bar_item(label):
    w, a, r = view3d()
    with C.temp_override(window=w, area=a, region=r):
        return next((i for i in ui_bars.all_items(C) if getattr(i, 'label', '') == label and i.clickable()), None)


def press_free(it):
    """A REAL click on a point of the button nothing else is drawn over (another card can lie over part of it)."""
    w, a, r = view3d()
    spot = None
    with C.temp_override(window=w, area=a, region=r):
        for fy in (0.5, 0.3, 0.7, 0.15, 0.85):
            for fx in (0.5, 0.3, 0.7, 0.15, 0.85):
                px, py = it.x + it.w * fx, it.y + it.h * fy
                _in, top = ui_bars.hit(C, px, py)
                if top is not None and getattr(top, 'label', '') == it.label:
                    spot = (px, py)
                    break
            if spot:
                break
    log('free spot on', it.label, spot)
    if spot is None:
        return
    xdo('mousemove', int(r.x + spot[0]), int(w.height - (r.y + spot[1])))
    yield 0.6
    xdo('click', 1)
    yield 1.0


def shown(inst):
    coll = inst.instance_collection
    return [inst.matrix_world @ ((o.matrix_world @ v.co) - Vector(coll.instance_offset))
            for o in coll.all_objects if o.type == 'MESH' for v in o.data.vertices]


def flow():
    w, a, r = view3d()
    bpy.types.SpaceView3D.draw_handler_add(_count_draw, (), 'WINDOW', 'POST_PIXEL')
    yield 3.0
    focus()
    xdo('mousemove', 30, 540)
    yield 0.3
    xdo('key', 'Escape')
    yield 0.5
    xdo('key', 'Escape')
    yield 0.5
    with C.temp_override(window=w, area=a, region=r):
        ws = next((x for x in bpy.data.workspaces if x.name.startswith('MECHA LAB')), None)
        if ws is None:
            bpy.ops.mch.workspace_open()
            ws = next((x for x in bpy.data.workspaces if x.name.startswith('MECHA LAB')), None)
        w.workspace = ws
    yield 3.0
    w, a, r = view3d()
    S = C.scene
    with C.temp_override(window=w, area=a, region=r):
        for o in list(S.objects):
            if o.type == 'MESH':
                bpy.data.objects.remove(o)
        arm = bpy.data.collections.new('Arm')
        S.collection.children.link(arm)
        bpy.ops.mesh.primitive_cylinder_add(radius=0.4, depth=2.0, location=(2.5, 1.0, 1.0))
        part = C.active_object
        for c in list(part.users_collection):
            c.objects.unlink(part)
        arm.objects.link(part)
        C.view_layer.layer_collection.children['Arm'].exclude = True
        inst = bpy.data.objects.new('Arm Instance', None)
        inst.instance_type, inst.instance_collection = 'COLLECTION', arm
        S.collection.objects.link(inst)
        for o in C.selected_objects:
            o.select_set(False)
        inst.select_set(True)
        C.view_layer.objects.active = inst
        try:
            bpy.ops.mch.bar_tool(tool='SELECT')       # (the Cut tool's settings card would cover the bar)
        except RuntimeError as ex:
            log('select tool', ex)
    yield from wait_draws(3)
    before = shown(inst)
    res = {}
    it = bar_item('Origin to Geometry')
    w, a, r = view3d()
    with C.temp_override(window=w, area=a, region=r):
        cov = ui_bars.hit(C, it.x + it.w / 2, it.y + it.h / 2)[1]
    if cov is None or cov.label != it.label:          # (the middle bar's button lies under another card here)
        log('middle bar button covered by', cov and cov.label, '- the Actions card Origin button instead')
        it = bar_item('Origin')
    w, a, r = view3d()
    log('button', it and it.label, 'at window', int(r.x + it.x + it.w / 2), int(w.height - (r.y + it.y + it.h / 2)),
        'size', round(it.w), round(it.h), 'tool', C.scene.mch_settings.mch_active_tool)
    from mecha_lab import bottom_bar
    calls = []
    _orig = bottom_bar.MCH_OT_object_tidy.execute

    def _spy(self, context):
        calls.append((self.action, [o.name for o in context.selected_editable_objects]))
        return _orig(self, context)
    bottom_bar.MCH_OT_object_tidy.execute = _spy
    yield from press_free(it)
    yield from wait_draws(2)
    loc = inst.matrix_world.translation.copy()
    still = max((p - q).length for p, q in zip(before, shown(inst)))
    log('after Origin to Geometry: handle', tuple(round(x, 3) for x in loc), 'moved on screen', round(still, 6))
    res['Origin to Geometry'] = (loc - Vector((2.5, 1.0, 1.0))).length < 1e-3 and still < 1e-4
    S.cursor.location = (-1.0, -1.5, 0.0)
    it2 = bar_item('Origin to 3D Cursor')
    with C.temp_override(window=w, area=a, region=r):
        cov = ui_bars.hit(C, it2.x + it2.w / 2, it2.y + it2.h / 2)[1]
    if cov is not None and cov.label == it2.label:
        yield from press_free(it2)
    else:
        log('Origin to 3D Cursor button covered here: its operator run instead (NOT a real click)')
        with C.temp_override(window=w, area=a, region=r):
            bpy.ops.mch.object_tidy(action='ORIGIN_CURSOR')
    yield from wait_draws(2)
    loc = inst.matrix_world.translation.copy()
    still = max((p - q).length for p, q in zip(before, shown(inst)))
    log('after Origin to 3D Cursor: handle', tuple(round(x, 3) for x in loc), 'moved on screen', round(still, 6))
    res['Origin to 3D Cursor'] = (loc - Vector((-1.0, -1.5, 0.0))).length < 1e-3 and still < 1e-4
    log('operator calls', calls)
    shot('origin.png')
    for k, v in res.items():
        log(('PASS ' if v else 'FAIL ') + k)
    log('RESULT', 'OK' if all(res.values()) else 'FAIL')
    bpy.ops.wm.quit_blender()
    yield 1.0


gen = None


def run():
    global gen
    try:
        if gen is None:
            gen = flow()
        return next(gen)
    except StopIteration:
        return None
    except Exception as ex:
        import traceback
        traceback.print_exc()
        log('ERROR', repr(ex))
        bpy.ops.wm.quit_blender()
        return None


bpy.app.timers.register(run, first_interval=2.0)
