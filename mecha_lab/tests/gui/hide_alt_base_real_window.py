"""Real window (0.24.396, user: "박스 하이드 할 때 도형 말고 그냥 바깥에다가 알트 누르고 그으면 베이스 메쉬처럼, 기본은
챔퍼"): in Box Hide, REAL drags - over the block hides; Alt on empty space makes a Chamfer Base Mesh part; Alt over the
hidden hole shows it again."""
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
    from mecha_lab import box_hide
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
        bpy.ops.mesh.primitive_cube_add(size=2, location=(-1.5, 0, 0))
        block = C.active_object
        rv = sp3.region_3d
        rv.view_perspective = 'PERSP'
        rv.view_rotation = Euler((0.9, 0.0, 0.4)).to_quaternion()
        rv.view_location = (0.0, 0.0, 0.0)
        rv.view_distance = 10.0
        sp3.overlay.show_wireframes = True
        bpy.ops.mch.bar_tool(tool='HIDE')
    S.mch_brush.shape = 'RECT'
    log('tool', S.mch_settings.mch_active_tool, '| Alt-on-empty-space profile', S.mch_hide.base_profile)
    # (the test window's open cards cover the middle: the Mecha UI off for the drags - still REAL mouse drags)
    ui_bars.UI_OFF[0] = True
    yield from wait_draws(3)
    # 1) a plain drag over the block: hides that part
    yield from drag(rect(screen_xy((-1.9, -0.4, 1.0)), screen_xy((-1.1, 0.4, 1.0))))
    hid = box_hide.is_hidden(block)
    log('1) drag over the block: hidden part', hid)
    # 2) Alt + drag on empty space (right of the block): a Base Mesh part
    before = set(bpy.data.objects)
    yield from alt_drag(rect(screen_xy((1.0, -0.6, 0.0)), screen_xy((2.6, 0.6, 0.0))))
    new = [o for o in bpy.data.objects if o not in before and o.type == 'MESH' and not o.name.startswith('MCH_Hide')]
    prof = new[0].mch_base.profile if len(new) == 1 and hasattr(new[0], 'mch_base') else None
    log('2) Alt + drag on empty space: new', [o.name for o in new], 'profile', prof)
    # 3) Alt + drag over the whole hidden hole: it comes back, no new part
    before = set(bpy.data.objects)
    yield from alt_drag(rect(screen_xy((-2.0, -0.5, 1.0)), screen_xy((-1.0, 0.5, 1.0))))
    new3 = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    back = not box_hide.is_hidden(block)
    log('3) Alt + drag over the hidden hole: shown again', back, '| new objects', [o.name for o in new3])
    with C.temp_override(window=w, area=a, region=r):
        rv = sp3.region_3d
        rv.view_distance = 8.0
    xdo('mousemove', 30, 540)
    yield from wait_draws(3)
    shot('hide_alt_base.png')
    ui_bars.UI_OFF[0] = False
    ok = hid and prof == 'CHAMFER' and back and not new3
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
