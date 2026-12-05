"""Real window repro (user: "박스 하이드에서 알트 누르고 베이스 메쉬가 안 돼"): Alt + draw on empty space with Box
Hide in several ways - rectangle, free draw, click lasso, Sketch on, a part whose origin is away from its mesh."""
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
    from mecha_lab import box_hide, cut_engine as ce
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
        bpy.ops.mesh.primitive_cube_add(size=2, location=(-2.5, 0, 0))
        rv = sp3.region_3d
        rv.view_perspective = 'PERSP'
        rv.view_rotation = Euler((0.9, 0.0, 0.4)).to_quaternion()
        rv.view_location = (0.0, 0.0, 0.0)
        rv.view_distance = 12.0
        sp3.overlay.show_wireframes = True
        bpy.ops.mch.bar_tool(tool='HIDE')
    log('tool', S.mch_settings.mch_active_tool, '| sketch', S.mch_brush.sketch_first, '| targets', S.mch_cut.targets)
    ui_bars.UI_OFF[0] = True
    yield from wait_draws(3)
    results = {}

    def newparts(before):
        return [o.name for o in bpy.data.objects if o not in before and o.type == 'MESH'
                and not o.name.startswith('MCH_Hide')]

    # A) rectangle
    S.mch_brush.shape = 'RECT'
    before = set(bpy.data.objects)
    yield from alt_drag(rect(screen_xy((1.0, -0.5, 0.0)), screen_xy((2.0, 0.5, 0.0))))
    results['A rect'] = newparts(before)
    # B) free draw (STROKE): a round outline
    S.mch_brush.shape = 'STROKE'
    import math as _m
    c = screen_xy((1.5, 2.2, 0.0))
    pts = [(int(c[0] + 60 * _m.cos(k * _m.tau / 24)), int(c[1] + 45 * _m.sin(k * _m.tau / 24))) for k in range(25)]
    before = set(bpy.data.objects)
    yield from alt_drag(pts)
    results['B free draw'] = newparts(before)
    # C) click lasso (LASSO): Alt held, four clicks, Enter
    S.mch_brush.shape = 'LASSO'
    before = set(bpy.data.objects)
    q = [screen_xy(p) for p in ((1.0, -2.6, 0.0), (2.0, -2.6, 0.0), (2.0, -1.8, 0.0), (1.0, -1.8, 0.0))]
    xdo('mousemove', *q[0])
    yield 0.3
    xdo('keydown', 'alt')
    yield 0.2
    for p in q:
        xdo('mousemove', *p)
        yield 0.2
        xdo('click', 1)
        yield 0.3
    xdo('key', 'Return')
    yield 0.3
    xdo('keyup', 'alt')
    yield 2.5
    results['C click lasso'] = newparts(before)
    # D) Sketch on: Alt rectangle, then Enter
    S.mch_brush.shape = 'RECT'
    S.mch_brush.sketch_first = True
    before = set(bpy.data.objects)
    yield from alt_drag(rect(screen_xy((3.0, -0.5, 0.0)), screen_xy((4.0, 0.5, 0.0))))
    results['D sketch on'] = newparts(before)
    # D2) Sketch on, a Box Hide sketch going over the cube: Alt still takes away from the sketch (no new part)
    before = set(bpy.data.objects)
    yield from drag(rect(screen_xy((-3.2, -0.6, 1.0)), screen_xy((-1.8, 0.6, 1.0))))
    from mecha_lab import lasso_sketch as _ls
    sk = _ls.data(S)
    n_items = len(sk['items']) if sk else 0
    yield from alt_drag(rect(screen_xy((-2.8, -0.2, 1.0)), screen_xy((-2.2, 0.2, 1.0))))
    sk = _ls.data(S)
    log('D2 sketch items', n_items, '->', len(sk['items']) if sk else 0, '| new parts', newparts(before))
    d2_ok = sk is not None and len(sk['items']) > n_items and not newparts(before)
    xdo('mousemove', *screen_xy((0.0, -3.0, 0.0)))      # (the pointer in the viewport for the key)
    yield 0.3
    xdo('key', 'Return')
    yield 2.5
    d2_hidden = box_hide.is_hidden(bpy.data.objects['Cube'])
    log('D2 Enter: cube hidden', d2_hidden)
    d2_ok = d2_ok and d2_hidden
    S.mch_brush.sketch_first = False
    try:
        from mecha_lab import lasso_sketch
        lasso_sketch.clear(S)
    except Exception:
        pass
    # E) a part whose origin sits away from its mesh (origin at x = 3.5, mesh at x = -2.5 .. far)
    with C.temp_override(window=w, area=a, region=r):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0.0, 3.5, 0.0))
        off = C.active_object
        off.name = 'Offset'
        for v in off.data.vertices:
            v.co.x -= 6.0
        off.location.x = 3.5
    yield from wait_draws(2)
    before = set(bpy.data.objects)
    yield from alt_drag(rect(screen_xy((3.0, 3.0, 0.0)), screen_xy((4.0, 4.0, 0.0))))
    results['E near another part\'s origin'] = newparts(before)
    for k, v in results.items():
        log(k, '->', v)
    xdo('mousemove', 30, 540)
    yield from wait_draws(3)
    shot('repro.png')
    ui_bars.UI_OFF[0] = False
    log('RESULT', 'OK' if all(len(v) == 1 for v in results.values()) and d2_ok else 'FAIL')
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
