"""Real window (0.24.401, user: "컬렉션에 그리고 안 떠"): the Lasso Zone tool, a REAL drag over a collection
instance (its source collection excluded) - a Paint Zone on its source part, shown on the copy."""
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
    from mecha_lab import zones as zn, color_pick as cp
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
        src = bpy.data.collections.new('Src')
        S.collection.children.link(src)
        C.view_layer.active_layer_collection = C.view_layer.layer_collection.children['Src']
        bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0))
        part = C.active_object
        bpy.ops.mch.mech_shader_apply(preset='PAINTED')
        C.view_layer.active_layer_collection = C.view_layer.layer_collection
        inst = bpy.data.objects.new('Inst', None)
        inst.instance_type = 'COLLECTION'
        inst.instance_collection = src
        S.collection.objects.link(inst)
        inst.location = (3.0, 0.0, 0.0)
        C.view_layer.layer_collection.children['Src'].exclude = True
        for o in C.view_layer.objects:
            o.select_set(o == inst)
        C.view_layer.objects.active = inst
        rv = sp3.region_3d
        rv.view_perspective = 'ORTHO'
        rv.view_rotation = Euler((math.radians(90), 0.0, 0.0)).to_quaternion()     # (front)
        rv.view_location = (3.0, 0.0, 0.0)
        rv.view_distance = 6.0
        sp3.overlay.show_wireframes = True
        sp3.shading.type = 'MATERIAL'
        bpy.ops.mch.zone_tool(kind='PAINT')
    S.mch_brush.shape = 'RECT'
    yield from wait_draws(3)
    a0 = screen_xy((2.5, -1.0, -0.5))
    a1 = screen_xy((3.5, -1.0, 0.5))
    log('rect', a0, a1)
    ui_bars.UI_OFF[0] = True
    yield from wait_draws(2)
    yield from drag(rect(a0, a1))
    ui_bars.UI_OFF[0] = False
    yield from wait_draws(3)
    mat = part.active_material
    n = len(mat.mch_zones)
    log('zones on the source part after the real drag', n, 'active', C.view_layer.objects.active.name)
    ui_bars.UI_OFF[0] = True
    xdo('mousemove', 300, 1000)
    yield from wait_draws(4)
    yield 4.0
    yield from wait_draws(2)
    shot('zone_on_instance.png')
    ui_bars.UI_OFF[0] = False
    ui_bars.panel_floor = lambda *_a: 40.0        # (test window only: the panel reaches lower - 1080 px)
    with C.temp_override(window=w, area=a, region=r):
        sp3.show_region_ui = False
        bpy.ops.mch.bar_tool(tool='SELECT')
        bpy.ops.mch.side_page(page='MATERIAL')
        for o in C.view_layer.objects:
            o.select_set(o == inst)
        C.view_layer.objects.active = inst
    xdo('mousemove', 300, 1000)
    yield 6.0
    sw = None
    for _i in range(150):
        with C.temp_override(window=w, area=a, region=r):
            its = sp.items(C, r.width, r.height, ui_factor(C, r))
        sw = next((i for i in its if i.kind == 'swatch' and getattr(i, 'prop', '') == 'color'), None)
        if sw is not None and sw.y > 260:
            break
        with C.temp_override(window=w, area=a, region=r):
            sp.scroll_by(C, r.width, r.height, ui_factor(C, r), 60)
            a.tag_redraw()
        yield 0.3
    log('Mech page (instance selected): zone Color swatch', sw is not None and (round(sw.x), round(sw.y)))
    wh = None
    if sw is not None:
        yield from press(sw)                      # (a real click on the zone's Color)
        yield from wait_draws(3)
        with C.temp_override(window=w, area=a, region=r):
            its = sp.items(C, r.width, r.height, ui_factor(C, r))
        wh = next((i for i in its if i.kind == 'cwheel'), None)
    log('wheel after the real click', wh is not None)
    xdo('mousemove', 300, 1000)
    yield from wait_draws(3)
    shot('mech_page_instance.png')
    log('RESULT', 'OK' if n == 1 and wh is not None else 'FAIL')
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
