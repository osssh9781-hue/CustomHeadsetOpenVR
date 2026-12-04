"""Real window (0.24.397, user: "알트 눌러서 옆면 보고 그리는데 그 기준 월드 축 쪽에다가 붙게, 빈 공간에 그릴 때"):
the view snapped with a REAL Alt + middle-mouse drag, then a REAL drag on empty space with Base Mesh - the part sits
on the world plane through the origin across that view (not at the 3D cursor's depth)."""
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




def screen_xy(p):
    from bpy_extras import view3d_utils
    w, a, r = view3d()
    c = view3d_utils.location_3d_to_region_2d(r, a.spaces.active.region_3d, Vector(p))
    return int(r.x + c.x), int(w.height - (r.y + c.y))


def drag(pts):
    xdo('mousemove', *pts[0])
    yield 0.4
    xdo('mousedown', 1)
    yield 0.3
    for q in pts[1:]:
        xdo('mousemove', *q)
        yield 0.04
    yield 0.3
    xdo('mouseup', 1)
    yield 2.5


def rect(a0, a1):
    return [(int(a0[0] + (a1[0] - a0[0]) * k / 10), int(a0[1] + (a1[1] - a0[1]) * k / 10)) for k in range(11)]


def alt_drag(pts):
    xdo('mousemove', *pts[0])
    yield 0.4
    xdo('keydown', 'alt')
    yield 0.2
    xdo('mousedown', 1)
    yield 0.3
    for q in pts[1:]:
        xdo('mousemove', *q)
        yield 0.05
    yield 0.3
    xdo('mouseup', 1)
    yield 0.2
    xdo('keyup', 'alt')
    yield 2.5


def flow():
    w, a, r = view3d()
    bpy.types.SpaceView3D.draw_handler_add(_count_draw, (), 'WINDOW', 'POST_PIXEL')
    yield 3.0
    focus()
    xdo('mousemove', 30, 540)
    yield 0.3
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
    sp3 = a.spaces.active
    with C.temp_override(window=w, area=a, region=r):
        for o in list(S.objects):
            if o.type == 'MESH':
                bpy.data.objects.remove(o)
        S.cursor.location = (3.0, 2.0, 1.0)
        rv = sp3.region_3d
        rv.view_perspective = 'PERSP'
        rv.view_rotation = Euler((1.35, 0.0, 1.45)).to_quaternion()     # nearly a side view, a little turned
        rv.view_location = (0.0, 0.0, 1.0)
        rv.view_distance = 9.0
        sp3.overlay.show_wireframes = True
        bpy.ops.mch.bar_tool(tool='BASE')
    S.mch_brush.shape = 'RECT'
    S.mch_base.profile = 'CHAMFER'
    S.mch_base.height = 0.5
    log('tool', S.mch_settings.mch_active_tool, '| World Axis Plane', S.mch_base.axis_plane, '| cursor',
        tuple(S.cursor.location))
    ui_bars.UI_OFF[0] = True
    yield from wait_draws(3)
    # 1) REAL Alt + middle-mouse drag: Blender snaps the view to the nearest axis view
    w, a, r = view3d()
    cx, cy = r.x + r.width // 2, w.height - (r.y + r.height // 2)
    xdo('mousemove', cx, cy)
    yield 0.3
    xdo('keydown', 'alt')
    yield 0.2
    xdo('mousedown', 2)
    yield 0.2
    for k in range(1, 8):
        xdo('mousemove', cx + 4 * k, cy)
        yield 0.05
    xdo('mouseup', 2)
    yield 0.2
    xdo('keyup', 'alt')
    yield from wait_draws(4)
    rv = sp3.region_3d
    from mecha_lab import base_mesh as bmm
    from mathutils import Vector as V
    vd = (rv.view_rotation @ V((0, 0, -1))).normalized()
    ax = bmm.axis_of_view(vd)
    log('1) after Alt + MMB: view dir', tuple(round(c, 3) for c in vd), '| axis', ax, '| perspective', rv.view_perspective)
    # 2) REAL drag on empty space
    before = set(bpy.data.objects)
    yield from drag(rect((cx - 120, cy - 160), (cx + 120, cy - 20)))
    yield from wait_draws(3)
    log('2) sketch on:', S.mch_base.sketch, '-> REAL Enter (Make Mesh)')
    if S.mch_base.sketch:
        xdo('mousemove', cx, cy + 200)
        yield 0.3
        xdo('key', 'Return')
        yield 2.0
        yield from wait_draws(3)
    new = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    ob = new[0] if len(new) == 1 else None
    if ob is not None:
        co = [ob.matrix_world @ v.co for v in ob.data.vertices]
        along = [c[ax] for c in co] if ax is not None else [0]
        log('2) new part', ob.name, ob.mch_base.profile, '| along the view axis', round(min(along), 3), '..',
            round(max(along), 3), '| cursor there', round(S.cursor.location[ax], 3) if ax is not None else None)
    else:
        log('2) new parts', [o.name for o in new])
    with C.temp_override(window=w, area=a, region=r):     # a turned look for the picture (the part + the axes)
        rv.view_perspective = 'PERSP'
        rv.view_rotation = Euler((1.1, 0.0, 0.8)).to_quaternion()
        rv.view_distance = 10.0
    yield from wait_draws(3)
    xdo('mousemove', 30, 540)
    yield from wait_draws(2)
    shot('axis_plane.png')
    ui_bars.UI_OFF[0] = False
    ok = ax is not None and ob is not None and abs(min(along) if vd[ax] < 0 else max(along)) < 0.02 \
        and abs(S.cursor.location[ax]) > 0.5
    log('RESULT', 'OK' if ok else 'FAIL')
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
