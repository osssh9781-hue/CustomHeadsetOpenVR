"""Real window (0.24.401, the Paint Zone's Color;, user: "원형 컬러피커도 같이 나오는 걸로 - 슬라이더도 냅두고"): a real click on a Mech
colour opens the picker in the side panel with the wheel; a real drag on the wheel sets the colour."""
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


def wheel_item():
    w, a, r = view3d()
    with C.temp_override(window=w, area=a, region=r):
        its = sp.items(C, r.width, r.height, ui_factor(C, r))
    return next((i for i in its if i.kind == 'cwheel'), None)


def swatch_item(label):
    w, a, r = view3d()
    with C.temp_override(window=w, area=a, region=r):
        its = sp.items(C, r.width, r.height, ui_factor(C, r))
    return next((i for i in its if i.kind == 'swatch' and getattr(i, 'prop', '') == label), None)


def flow():
    from mecha_lab import color_pick as cp, live_ref
    ui_bars.panel_floor = lambda *_a: 40.0        # (test window only: the panel down to near the bottom - 1080 px)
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
    with C.temp_override(window=w, area=a, region=r):
        for o in list(C.scene.objects):
            if o.type == 'MESH':
                bpy.data.objects.remove(o)
        bpy.ops.mesh.primitive_cube_add()
        bpy.ops.mch.mech_shader_apply()
        from mecha_lab import zones as zn
        cam_m = a.spaces.active.region_3d
        vm_ = cam_m.view_matrix.copy(); wm_ = cam_m.window_matrix.copy()
        sq = [(r.width * 0.45, r.height * 0.45), (r.width * 0.55, r.height * 0.45), (r.width * 0.55, r.height * 0.55),
              (r.width * 0.45, r.height * 0.55)]
        zn.add_paint_zone(C, C.active_object, sq, vm_, wm_, cam_m.is_perspective, r.width, r.height,
                          color=(0.8, 0.35, 0.0))
        a.spaces.active.show_region_ui = False
        bpy.ops.mch.bar_tool(tool='SELECT')
        bpy.ops.mch.side_page(page='MATERIAL')
    a.spaces.active.overlay.show_wireframes = True
    xdo('mousemove', 300, 1200)
    yield 8.0
    sw = None
    for _i in range(150):
        sw = swatch_item('color')
        if sw is not None:
            break
        with C.temp_override(window=w, area=a, region=r):
            sp.scroll_by(C, r.width, r.height, ui_factor(C, r), 60)
            a.tag_redraw()
        yield 0.3
    yield from wait_draws(2)
    sw = swatch_item('color')
    log('swatch', sw is not None and (round(sw.x), round(sw.y)))
    with C.temp_override(window=w, area=a, region=r):
        hin, hit_it = ui_bars.hit(C, sw.x + sw.w / 2, sw.y + sw.h / 2)
    log('hit at the swatch', hin, hit_it is not None and (hit_it.kind, hit_it.label, getattr(hit_it, 'prop', '')))
    log('region', r.x, r.y, r.width, r.height, 'win h', w.height, 'sw', sw.x, sw.y, sw.w, sw.h)
    yield from press(sw)                              # a real click on the swatch
    yield from wait_draws(3)
    log('INLINE after the click', cp.INLINE[1], cp.INLINE[0] is not None)
    shot('after_click.png')
    wh = None
    for _i in range(40):                              # (the panel scrolled until the whole wheel is in view)
        wh = wheel_item()
        if wh is not None and wh.y > 60:
            break
        with C.temp_override(window=w, area=a, region=r):
            sp.scroll_by(C, r.width, r.height, ui_factor(C, r), 60)
            a.tag_redraw()
        yield 0.3
    yield from wait_draws(3)
    wh = wheel_item()
    log('wheel after the real click', wh is not None and (round(wh.x), round(wh.y), round(wh.w)))
    if wh is not None and wh.y < 20:                  # (below the window: scrolled up into view)
        with C.temp_override(window=w, area=a, region=r):
            sp.scroll_by(C, r.width, r.height, ui_factor(C, r), -(20 - wh.y) - wh.h)
        yield from wait_draws(3)
        wh = wheel_item()
    shot('wheel_open.png')
    data = live_ref.resolve(wh.ref)
    before = tuple(getattr(data, wh.prop))[:3]
    cx, cy, rad = wh.x + wh.w / 2, wh.y + wh.h / 2, wh.w / 2
    to_s = lambda px, py: (int(r.x + px), int(w.height - (r.y + py)))
    pts = [to_s(cx + (-rad * 0.9) * t, cy) for t in [k / 8 for k in range(9)]]   # centre -> left rim (cyan)
    yield from drag(pts)
    yield from wait_draws(3)
    h, s, v = cp.hsv_of(data, wh.prop)
    log('after the drag: hsv', round(h, 3), round(s, 3), round(v, 3), 'before rgb', [round(x, 3) for x in before])
    shot('wheel_dragged.png')
    wm = C.window_manager
    log('bars read', round(wm.mch_pick_h, 3), round(wm.mch_pick_s, 3))
    still = wheel_item() is not None
    log('picker still open after the drag', still)
    with C.temp_override(window=w, area=a, region=r):
        sp.scroll_by(C, r.width, r.height, ui_factor(C, r), 170)
        a.tag_redraw()
    yield from wait_draws(3)
    xdo('mousemove', 300, 1000)
    yield from wait_draws(2)
    shot('wheel_and_bars.png')
    ok = wh is not None and abs(h - 0.5) < 0.03 and abs(s - 0.9) < 0.05 and still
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
