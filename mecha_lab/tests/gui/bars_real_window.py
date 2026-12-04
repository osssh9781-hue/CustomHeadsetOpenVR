"""Real window (0.24.393, user: "내가 영역 그으면 그 영역모양을 철창으로 만들어주는 툴"): the Bars profile (its button's
operator), then a REAL rectangle drag and a REAL lasso drag on a block make iron bars in the drawn shape."""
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


def islands(ob):
    import bmesh
    b = bmesh.new()
    b.from_mesh(ob.data)
    n = len(b.verts) and 0
    seen = set()
    for v in b.verts:
        if v in seen:
            continue
        n += 1
        st = [v]
        seen.add(v)
        while st:
            w_ = st.pop()
            for e in w_.link_edges:
                o = e.other_vert(w_)
                if o not in seen:
                    seen.add(o)
                    st.append(o)
    b.free()
    return n


def measure(new):
    if len(new) != 1:
        return ('made %d objects' % len(new), 0, 0, 0.0, 9.0, '?')
    ob = new[0]
    up = (ob.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()
    wz = [(ob.matrix_world @ v.co).z for v in ob.data.vertices]
    return (ob.mch_base.profile, islands(ob), len(ob.data.vertices), round(up.z, 4), round(min(wz), 4), ob.mch_base.last_error)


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
    sp3 = a.spaces.active
    with C.temp_override(window=w, area=a, region=r):
        for o in list(S.objects):
            if o.type == 'MESH':
                bpy.data.objects.remove(o)
        bpy.ops.mesh.primitive_cube_add(size=4, location=(0, 0, -2))
        block = C.active_object
        block.select_set(False)
        rv = sp3.region_3d
        rv.view_perspective = 'PERSP'
        rv.view_rotation = Euler((0.75, 0.0, 0.5)).to_quaternion()
        rv.view_location = (0.0, 0.0, -0.5)
        rv.view_distance = 11.0
        sp3.overlay.show_wireframes = True
        bpy.ops.mch.bar_tool(tool='BASE')
        bpy.ops.mch.side_page(page='TOOL')
        bpy.ops.mch.set_profile(profile='BARS')    # (the panel's profile button runs this; not clicked here)
    S.mch_brush.shape = 'RECT'
    S.mch_base.sketch = False
    log('profile set', S.mch_base.profile)
    yield from wait_draws(3)
    # 1) a REAL rectangle drag on the block's top
    a0, a1 = screen_xy((-1.5, -1.0, 0.0)), screen_xy((0.2, 1.2, 0.0))
    before = set(bpy.data.objects)
    yield from drag([(int(a0[0] + (a1[0] - a0[0]) * k / 10), int(a0[1] + (a1[1] - a0[1]) * k / 10)) for k in range(11)])
    new1 = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    report = [('rectangle', new1, measure(new1))]
    for o in C.selected_objects:                # (so no object card sits where the lasso starts)
        o.select_set(False)
    # 2) a REAL lasso drag (a round area) next to it
    S.mch_brush.shape = 'STROKE'                 # (Free Draw: a drag draws the closed outline)
    yield from wait_draws(2)
    before = set(bpy.data.objects)
    pts = [screen_xy((1.1 + 0.7 * math.cos(t * math.tau / 48), 0.0 + 0.9 * math.sin(t * math.tau / 48), 0.0))
           for t in range(51)]
    with C.temp_override(window=w, area=a, region=r):
        on = [ui_bars.hit(C, q[0] - r.x, w.height - q[1] - r.y)[0] for q in pts[:-1]]
    log('lasso points on the Mecha UI:', sum(on), 'of', len(on))
    # (in this test window the open cards cover the block's middle: the Mecha UI is turned off (its own toggle) for
    #  the lasso so the drag lands on the 3D view - still a REAL mouse lasso)
    ui_bars.UI_OFF[0] = True
    yield from wait_draws(3)
    yield from drag(pts)
    new2 = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    report.append(('lasso', new2, measure(new2)))
    ui_bars.UI_OFF[0] = False
    ok = True
    for tag, new, m in report:
        log(tag, *m)
        ok = ok and m[0] == 'BARS' and m[1] >= 4 and m[3] > 0.999 and -0.05 < m[4] <= 0.01 and m[5] == ''
    ui_bars.UI_OFF[0] = True                 # (the Mecha UI off for the picture)
    xdo('mousemove', 30, 540)
    with C.temp_override(window=w, area=a, region=r):
        rv = sp3.region_3d
        rv.view_location = (0.0, 0.0, -0.3)
        rv.view_distance = 7.5
    yield from wait_draws(3)
    shot('bars.png')
    # 0.24.394 (user: "십자 창살도") the rectangle's bars as a Cross Grid, the round one as Diamond (live)
    if len(new1) == 1 and len(new2) == 1:
        n_before = islands(new1[0])
        new1[0].mch_base.bars_style = 'CROSS'
        new2[0].mch_base.bars_style = 'DIAMOND'
        yield from wait_draws(4)                    # (in the window the live rebuild runs on the next update)
        yield 1.0
        n_cross = islands(new1[0])
        log('Cross Grid: pieces %d -> %d, err %r; Diamond err %r' % (n_before, n_cross, new1[0].mch_base.last_error,
                                                                     new2[0].mch_base.last_error))
        ok = ok and n_cross > n_before + 5 and new1[0].mch_base.last_error == '' and new2[0].mch_base.last_error == ''
        yield from wait_draws(3)
        shot('bars_cross.png')
    ui_bars.UI_OFF[0] = False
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
