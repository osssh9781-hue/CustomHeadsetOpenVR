"""Real window (0.24.402, user: "왜 레이어 이거 계속 그룹 편 채로 나와?"): collections (folders) show folded in the
Layers panel as groups do; a REAL click on a folder's arrow opens it, the group inside still folded."""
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
    from mecha_lab import groups, layers_panel as lp
    w, a, r = view3d()
    bpy.types.SpaceView3D.draw_handler_add(_count_draw, (), 'WINDOW', 'POST_PIXEL')
    yield 3.0
    focus()
    xdo('mousemove', 900, 540)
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
    with C.temp_override(window=w, area=a, region=r):
        for o in list(S.objects):
            if o.type == 'MESH':
                bpy.data.objects.remove(o)
        for c in list(S.collection.children):
            S.collection.children.unlink(c)
        robot = bpy.data.collections.new('Robot')
        S.collection.children.link(robot)
        props = bpy.data.collections.new('Props')
        S.collection.children.link(props)
        parts = []
        for i, nm in enumerate(('Arm', 'Hand', 'Finger')):
            bpy.ops.mesh.primitive_cube_add(size=0.5, location=(i * 1.0, 0, 0))
            C.active_object.name = nm
            parts.append(C.active_object)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(0, 2, 0))
        C.active_object.name = 'Head'
        parts.append(C.active_object)
        for o in parts:
            for c in list(o.users_collection):
                c.objects.unlink(o)
            robot.objects.link(o)
        bpy.ops.mesh.primitive_cylinder_add(radius=0.3, location=(3, 0, 0))
        C.active_object.name = 'Barrel'
        o = C.active_object
        for c in list(o.users_collection):
            c.objects.unlink(o)
        props.objects.link(o)
        g = groups.create(C, parts[:3], 'Robot Arm')
        bpy.ops.mch.bar_tool(tool='SELECT')
        bpy.ops.object.select_all(action='DESELECT')
        a.spaces.active.overlay.show_wireframes = True       # (the wireframe shown too)
    yield from wait_draws(3)

    def rows():
        w_, a_, r_ = view3d()
        with C.temp_override(window=w_, area=a_, region=r_):
            return lp.items(C, r_.width, r_.height, ui_factor(C, r_))
    its = rows()
    names = [str(i.label) for i in its if i.kind == 'lrow']
    arrow = next((i for i in its if i.kind == 'lfold' and i.action[1].endswith('coll:Robot')), None)
    log('rows at first:', names, '| Robot arrow open:', arrow and arrow.on)
    folded_first = (arrow is not None and not arrow.on and 'Robot' in names and 'Props' in names
                    and not {'Head', 'Barrel', g.name, 'Arm'} & set(names))
    shot('layers_coll_folded.png')
    ok2 = False
    if arrow is not None:
        yield from press(arrow)                        # (a REAL click on the arrow)
        yield from wait_draws(3)
        its2 = rows()
        names2 = [str(i.label) for i in its2 if i.kind == 'lrow']
        garrow = next((i for i in its2 if i.kind == 'lfold' and i.action[1].endswith('grp:' + g.name)), None)
        log('rows after the click:', names2, '| group arrow open:', garrow and garrow.on)
        ok2 = ('Head' in names2 and g.name in names2 and 'Arm' not in names2 and 'Barrel' not in names2
               and garrow is not None and not garrow.on)
        xdo('mousemove', 900, 700)
        yield from wait_draws(2)
        shot('layers_coll_open.png')
    log('RESULT', 'OK' if (folded_first and ok2) else 'FAIL')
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
