"""0.24.397 Box Hide + a live Mirror on a half part that is OPEN at the seam (the usual way to model a mirrored
half): Apply Box Hide and Split Off Hidden failed ("Evaluated geometry from modifier does not contain a mesh").
Blender applies a modifier that is not first to the base mesh alone; the Manifold flag had been read off the
mirrored (closed) mesh, and the Manifold solver gives nothing for the open half.  The flag follows the base mesh
for the apply now, and a failed Split Off leaves no half-made piece behind."""
_src = open(__file__.replace('test_v02786_mirrorhide_apply.py', 'test_v0200.py')).read()
exec(_src.split('\nfresh()\nmecha_lab.register()')[0])

fresh()
mecha_lab.register()
C = bpy.context
S = C.scene
import bmesh
from mecha_lab import box_hide as bh, core_geometry as cg, symmetry as sym

S.mch_brush.shape = 'LASSO'
S.mch_brush.line_open = False
MODE[0], NATIVE[0] = 'HIDE', 'mecha.box_hide'
S.mch_settings.mch_active_tool = 'HIDE'
S.mch_cut.targets = 'AUTO'
S.mch_hide.cap = True
S.mch_hide.follow_symmetry = True


def open_half():
    """x 0 .. 1, no face on the seam (the Mirror closes it)."""
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    b = cube('Body', 2.0)
    for v in b.data.vertices:
        v.co.x = v.co.x * 0.5 + 0.5
    bm = bmesh.new()
    bm.from_mesh(b.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(abs(v.co.x) < 1e-6 for v in f.verts)], context='FACES_ONLY')
    bm.to_mesh(b.data)
    bm.free()
    b.data.update()
    sym.set_mode(C, b, 'MIRROR')
    C.view_layer.update()
    return b


def ev(ob):
    dg = C.evaluated_depsgraph_get()
    dg.update()
    me = ob.evaluated_get(dg).data
    xs = [v.co.x for v in me.vertices]
    bm = bmesh.new()
    bm.from_mesh(me)
    nm = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    return len(me.polygons), round(min(xs), 2), round(max(xs), 2), nm


R = lambda x0, x1: [(500 + x0 * 100, 300), (500 + x1 * 100, 300), (500 + x1 * 100, 700), (500 + x0 * 100, 700)]

b = open_half()
check('the open half + Mirror is one closed solid', ev(b) == (10, -1.0, 1.0, 0), ev(b))
r, m = lasso(R(0.6, 1.4))
check('Box Hide on the end: hidden on both sides', bh.is_hidden(b) and ev(b)[1:] == (-0.6, 0.6, 0), (m, ev(b)))
try:
    ok = bh.apply(C, b)
    err = ''
except RuntimeError as ex:
    ok, err = False, str(ex)
check('Apply Box Hide works (failed before: "does not contain a mesh")', ok and not bh.is_hidden(b), err)
check('... both ends gone, closed, the Mirror still live', ev(b) == (10, -0.6, 0.6, 0)
      and [x.name for x in b.modifiers] == ['MCH_Mirror'], (ev(b), [x.name for x in b.modifiers]))
check('... the half is still open at the seam (the Mirror closes it)', len(b.data.polygons) == 5)

b = open_half()
r, m = lasso(R(0.6, 1.4))
try:
    piece = bh.split_off(C, b)
    err = ''
except (RuntimeError, cg.CutError) as ex:
    piece, err = None, str(ex)
check('Split Off Hidden works', piece is not None and not bh.is_hidden(b), err)
check('... the rest: both ends gone, closed', ev(b) == (10, -0.6, 0.6, 0), ev(b))
check('... the piece: both ends (two closed boxes)', piece is not None and ev(piece) == (12, -1.0, 1.0, 0),
      piece and ev(piece))

b = open_half()
r, m = lasso(R(-0.3, 0.3))
check('Box Hide across the seam: the middle hidden', bh.is_hidden(b) and ev(b)[0] == 12, ev(b))
try:
    ok = bh.apply(C, b)
except RuntimeError as ex:
    ok = False
check('... Apply works: two closed pieces', ok and ev(b) == (12, -1.0, 1.0, 0), ev(b))

b = open_half()
mod_names = []
r, m = lasso(R(0.6, 1.4))
mod = b.modifiers[bh.MOD]
live = cg.gn_get(mod, bh._ident(mod.node_group, 'Manifold'))
check('the live view keeps its flag (read off the mirrored mesh)', live is True, live)
summary()
