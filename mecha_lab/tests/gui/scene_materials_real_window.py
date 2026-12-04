"""Real window (0.24.394, user: "심플 메테리얼 탭에 씬에 만들어 놓은 메테리얼 목록 띄워 주고, 오브젝트들 선택한 다음 그
메테리얼 누르면 적용"): the Simple tab lists the file's materials; a REAL click on one puts it on the selected objects."""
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
    mats = {}
    for nm, col in (('Red Paint', (0.8, 0.05, 0.05, 1)), ('Steel', (0.55, 0.57, 0.6, 1)), ('Gold Trim', (0.9, 0.65, 0.1, 1))):
        m = bpy.data.materials.new(nm)
        m.use_fake_user = True
        m.diffuse_color = col
        m.use_nodes = True
        bsdf = m.node_tree.nodes.get('Principled BSDF')
        if bsdf:
            bsdf.inputs['Base Color'].default_value = col
        mats[nm] = m
    with C.temp_override(window=w, area=a, region=r):
        for o in list(S.objects):
            if o.type == 'MESH':
                bpy.data.objects.remove(o)
        bpy.ops.mesh.primitive_cube_add(location=(-2.5, 0, 0))
        o1 = C.active_object
        bpy.ops.mesh.primitive_uv_sphere_add(location=(0, 0, 0))
        o2 = C.active_object
        bpy.ops.mesh.primitive_cone_add(location=(2.5, 0, 0))
        o3 = C.active_object
        bpy.ops.object.select_all(action='DESELECT')
        o1.select_set(True)
        o2.select_set(True)
        C.view_layer.objects.active = o2
        rv = sp3.region_3d
        rv.view_perspective = 'PERSP'
        rv.view_rotation = Euler((1.2, 0.0, 0.0)).to_quaternion()
        rv.view_location = (0.0, 0.0, 0.0)
        rv.view_distance = 12.0
        sp3.overlay.show_wireframes = True
        sp3.shading.type = 'SOLID'
        sp3.shading.color_type = 'MATERIAL'
        sp3.show_region_ui = False                     # (Blender's N panel off: it sits over the Mecha panel)
    yield from wait_draws(3)
    tab = panel_item('Simple')
    log('Simple tab in the panel:', tab is not None)
    if tab is not None:
        yield from press(tab)                          # (a REAL click on the tab)
    else:
        bpy.ops.mch.side_page(page='SIMPLE')
    yield from wait_draws(3)
    log('page', C.window_manager.mch_side_page)
    # (the test window's open cards leave the panel short: scroll it with the REAL mouse wheel until the button shows)
    it = None
    for _i in range(30):
        w, a, r = view3d()
        with C.temp_override(window=w, area=a, region=r):
            lay = sp.layout(C, r.width, r.height, ui_factor(C, r))
        cx_, cy_, cw_, ch_ = lay['clip']
        cand = next((i for i in lay['items'] if str(getattr(i, 'label', '')) == 'Gold Trim' and i.clickable()), None)
        if cand is not None and cand.y >= cy_ and cand.y + cand.h <= cy_ + ch_:
            it = cand
            break
        xdo('mousemove', int(r.x + cx_ + cw_ / 2), int(w.height - (r.y + cy_ + ch_ / 2)))
        yield 0.2
        log('  scroll', round(C.window_manager.mch_side_scroll), [str(i.label)[:14] for i in lay['items']
                                                                if i.kind in {'tbtn', 'pnote', 'shead'}])
        xdo('click', 5 if _i < 3 else 4)
        yield from wait_draws(2)
    log('panel scrolled to', round(C.window_manager.mch_side_scroll), 'view', round(lay['view']), 'content', round(lay['content']))
    ok = False
    if it is None:
        log('no "Gold Trim" button in the panel')
    else:
        w, a, r = view3d()
        cx, cy = it.x + it.w / 2, it.y + it.h / 2
        with C.temp_override(window=w, area=a, region=r):
            top = ui_bars.hit(C, cx, cy)[1]
        log('button', it.label, 'at', round(cx), round(cy), '| on top there:', getattr(top, 'label', None))
        shot('before_click.png')
        yield from press(it)                           # (a REAL click on the material's button)
        yield from wait_draws(3)
        got = [o.active_material.name if o.active_material else None for o in (o1, o2, o3)]
        log('materials after the click (cube, sphere, cone):', got)
        ok = got == ['Gold Trim', 'Gold Trim', None]
    xdo('mousemove', 700, 900)
    yield from wait_draws(3)
    shot('after_click.png')
    ui_bars.UI_OFF[0] = True                 # (the Mecha UI off for a second picture: the objects in sight)
    yield from wait_draws(3)
    shot('objects.png')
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
