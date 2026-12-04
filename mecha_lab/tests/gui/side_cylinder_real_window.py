"""Real window (0.24.389, user: "베이스 메쉬에 이렇게 박스 그리면 옆으로 된 원기둥 나오는 모드"): the Side Cylinder
profile (its button's operator), then a REAL rectangle drag on a block makes a cylinder lying on its side."""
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
    S.mch_brush.shape = 'RECT'
    S.mch_base.sketch = False
    yield from wait_draws(3)
    w, a, r = view3d()
    with C.temp_override(window=w, area=a, region=r):
        labels = [(getattr(i, 'label', ''), i) for i in ui_bars.all_items(C)]
    it = next((i for l, i in labels if l == 'Side Cylinder' and i.clickable()), None)
    log('Mecha UI tile', it and (it.label, round(it.x), round(it.y)), '| profile tiles seen:',
        [l for l, i in labels if l in ('Flat', 'Chamfer', 'Bevel', 'Cushion', 'Side Cylinder')])
    with C.temp_override(window=w, area=a, region=r):
        bpy.ops.mch.set_profile(profile='CYLINDER')    # (the panel's profile button runs this; not clicked here)
    log('profile set', S.mch_base.profile)
    yield from wait_draws(2)
    a0, a1 = screen_xy((-1.4, -0.45, 0.0)), screen_xy((1.4, 0.45, 0.0))
    before = set(bpy.data.objects)
    xdo('mousemove', *a0)
    yield 0.4
    xdo('mousedown', 1)
    yield 0.3
    for k in range(1, 11):
        xdo('mousemove', int(a0[0] + (a1[0] - a0[0]) * k / 10), int(a0[1] + (a1[1] - a0[1]) * k / 10))
        yield 0.06
    yield 0.3
    xdo('mouseup', 1)
    yield 2.5
    new = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    xdo('mousemove', 30, 540)
    ui_bars.UI_OFF[0] = True                 # (the Mecha UI off for the picture: the cylinder in sight)
    if new:
        with C.temp_override(window=w, area=a, region=r):
            rv = sp3.region_3d
            rv.view_location = new[0].matrix_world.translation
            rv.view_distance = 7.0
    yield from wait_draws(3)
    shot('side_cylinder.png')
    ui_bars.UI_OFF[0] = False
    ok = False
    if len(new) == 1:
        ob = new[0]
        p = [v.co for v in ob.data.vertices]          # (its own frame: XY the drawing plane, Z toward the view)
        xs, ys, zs = [q.x for q in p], [q.y for q in p], [q.z for q in p]
        L = max(max(xs) - min(xs), max(ys) - min(ys))
        D = min(max(xs) - min(xs), max(ys) - min(ys))
        H = max(zs) - min(zs)
        log('made', ob.name, ob.mch_base.profile, 'length %.2f diameter %.2f height %.2f bottom %.2f' % (L, D, H, min(zs)))
        # 0.24.391 (user: "표면 쪽에 붙어서"): drawn from a slanted view it still lies on the block's top
        up = (ob.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()
        wz = [(ob.matrix_world @ v.co).z for v in ob.data.vertices]
        log('its up . the top normal %.4f, lowest world z %.4f (the top is z 0)' % (up.z, min(wz)))
        ok = ob.mch_base.profile == 'CYLINDER' and L > 1.8 * D and abs(H - D) < 0.05 * D and up.z > 0.999 \
            and -0.05 < min(wz) <= 0.0
    log('new objects', [o.name for o in new])
    # 0.24.390 (user: "파이는 것도 원기둥 옆면으로"): a REAL Alt + rectangle drag on the block -> a round channel
    for o in new:
        bpy.data.objects.remove(o)
    with C.temp_override(window=w, area=a, region=r):
        rv = sp3.region_3d
        rv.view_location = (0.0, 0.0, -0.5)
        rv.view_distance = 11.0
    yield from wait_draws(3)
    n0 = len(block.data.vertices)
    b0, b1 = screen_xy((-1.2, 0.6, 0.0)), screen_xy((1.2, 1.2, 0.0))
    xdo('mousemove', *b0)
    yield 0.4
    xdo('keydown', 'alt')
    yield 0.2
    xdo('mousedown', 1)
    yield 0.3
    for k in range(1, 11):
        xdo('mousemove', int(b0[0] + (b1[0] - b0[0]) * k / 10), int(b0[1] + (b1[1] - b0[1]) * k / 10))
        yield 0.06
    yield 0.3
    xdo('mouseup', 1)
    yield 0.2
    xdo('keyup', 'alt')
    yield 2.5
    pts = [block.matrix_world @ v.co for v in block.data.vertices]
    groove = [q for q in pts if -1.0 < q.z < -1e-3]
    deep = min((q.z for q in groove), default=0.0)
    # (a round channel: every groove point the same distance from its axis, which lies on the top - a flat pocket
    #  would have a flat floor and straight walls)
    import numpy as np
    g = np.array([(q.x, q.y) for q in groove]) if groove else np.zeros((0, 2))
    spread = 9.0
    if len(g) > 6:
        c = g.mean(axis=0)
        u = np.linalg.svd(g - c)[2][0]                      # the channel's long direction
        side = (g - c) @ np.array([-u[1], u[0]])
        sides = np.array([math.hypot(sd, q.z) for sd, q in zip(side, groove)])
        spread = float(sides.max() - sides.min())
    ok2 = len(block.data.vertices) > n0 + 20 and spread < 0.05 * max(-deep, 1e-6) and deep < -0.05
    log('Alt drag: block points %d -> %d, deepest %.3f, groove points off the round by %.4f'
        % (n0, len(block.data.vertices), deep, spread))
    ui_bars.UI_OFF[0] = True
    with C.temp_override(window=w, area=a, region=r):
        rv = sp3.region_3d
        rv.view_location = (0.0, 1.0, -0.3)
        rv.view_rotation = Euler((1.15, 0.0, 0.35)).to_quaternion()
        rv.view_distance = 5.5
    xdo('mousemove', 30, 540)
    yield from wait_draws(3)
    shot('channel.png')
    ui_bars.UI_OFF[0] = False
    log('RESULT', 'OK' if (ok and ok2) else 'FAIL')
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
