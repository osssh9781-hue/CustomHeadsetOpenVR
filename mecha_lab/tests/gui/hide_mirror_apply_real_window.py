"""Real window (0.24.397, user: "박스 하이드 미러랑 관련해서 버그가 좀 있는 것 같아"): a half part open at the seam
with the Mecha Mirror, hidden with a REAL drag, then the REAL "Apply Box Hide" button - failed before with
"Evaluated geometry from modifier does not contain a mesh"."""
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
    from mecha_lab import box_hide, symmetry as sym
    import bmesh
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
        bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0))
        block = C.active_object
        bm = bmesh.new()
        bm.from_mesh(block.data)
        for v in bm.verts:
            v.co.x = v.co.x * 0.75 + 0.75
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(abs(v.co.x) < 1e-6 for v in f.verts)],
                         context='FACES_ONLY')
        bm.to_mesh(block.data)
        bm.free()
        sym.set_mode(C, block, 'MIRROR')
        rv = sp3.region_3d
        rv.view_perspective = 'PERSP'
        rv.view_rotation = Euler((0.9, 0.0, 0.4)).to_quaternion()
        rv.view_location = (0.0, 0.0, 0.0)
        rv.view_distance = 9.0
        sp3.overlay.show_wireframes = True
        bpy.ops.mch.bar_tool(tool='HIDE')
    S.mch_brush.shape = 'RECT'
    S.mch_hide.follow_symmetry = True
    log('tool', S.mch_settings.mch_active_tool, '| modifiers', [m.name for m in block.modifiers])
    ui_bars.UI_OFF[0] = True
    yield from wait_draws(3)
    # 1) a REAL drag over the right end: hidden on both sides
    yield from drag(rect(screen_xy((0.9, -0.6, 1.0)), screen_xy((1.8, 0.6, 1.0))))
    log('1) hidden', box_hide.is_hidden(block), '| modifiers', [m.name for m in block.modifiers])
    xdo('mousemove', 30, 540)
    yield from wait_draws(3)
    shot('mirror_hidden.png')
    ui_bars.UI_OFF[0] = False
    yield from wait_draws(3)
    # 2) the REAL "Apply Box Hide" button (Blender's N panel, Mecha Lab tab)
    btn = panel_item('Apply Box Hide')
    if btn is not None:
        log('2) Mecha panel button')
        yield from press(btn)
    else:
        log('2) N panel button at', (1484, 939))
        xdo('mousemove', 1484, 939)
        yield 0.6
        xdo('click', 1)
        yield 2.0
    yield from wait_draws(3)
    dg = C.evaluated_depsgraph_get()
    me = block.evaluated_get(dg).data
    xs = [v.co.x for v in me.vertices]
    applied = not box_hide.is_hidden(block)
    span = (round(min(xs), 2), round(max(xs), 2)) if xs else None
    log('2) applied', applied, '| modifiers', [m.name for m in block.modifiers], '| evaluated faces', len(me.polygons),
        'x', span)
    rep = [l for l in open(os.path.join(OUT, 'blender.log')).read().splitlines() if 'does not contain' in l] \
        if os.path.exists(os.path.join(OUT, 'blender.log')) else []
    log('2) error lines in the log', rep)
    ui_bars.UI_OFF[0] = True        # (the cards off for a clear look at the part)
    xdo('mousemove', 30, 540)
    yield from wait_draws(3)
    shot('mirror_applied.png')
    ui_bars.UI_OFF[0] = False
    # the drag was a notch through the part's end (y -0.6 .. 0.6), on both sides: the ends stay, more faces
    ok = applied and span == (-1.5, 1.5) and len(me.polygons) > 10 \
        and [m.name for m in block.modifiers] == ['MCH_Mirror'] and not rep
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
