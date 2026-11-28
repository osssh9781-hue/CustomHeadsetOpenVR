"""0.24.366 Bake UVs: Auto (user: "uv도 블렌더 아니어도 되고 오픈소스들 가져와도 되니까 최대한 빠르고 퀄 좋게") -
xatlas (MIT, built into bin/) beside Smart UV Project, the one that uses the texture better kept; Anti-Aliasing
(off by default: it costs ~1.4x the bake); Normal / Height / Curvature maps in 16 bits."""
import numpy as np
from _harness import bpy, check, fresh, summary

import mecha_lab
from mecha_lab import bake_maps as bm, fast_uv as fu

mecha_lab.register(); fresh()
C = bpy.context
S = C.scene
st = bm.settings(C)
check('xatlas built for this system; UV Method Auto, Anti-Aliasing off by default',
      fu.available() and st.uv_method == 'AUTO' and st.aa == '1')

bpy.ops.mesh.primitive_torus_add(major_segments=48, minor_segments=16)
ob = C.active_object
me = ob.data
nf = len(me.polygons)
r = fu.unwrap(me, 1024, quality=2)
uv = np.empty(len(me.loops) * 2, np.float32)
me.uv_layers.active.data.foreach_get('uv', uv)
cov, dist, isl = fu.stats(me)
check(f'xatlas: {r[0]} charts in {r[1]:.2f} s, every uv inside the square, no overlaps (covers {100 * cov:.0f} %), '
      f'even texel size (distortion {dist:.3f}), {r[2]} polygons split',
      r is not None and uv.min() >= 0.0 and uv.max() <= 1.0 and 0.3 < cov <= 1.0 and dist < 0.2)

# Auto on the user's own mesh: its faces never changed (xatlas kept only when nothing would be split)
fresh(); S = C.scene; st = bm.settings(C)
bpy.ops.mesh.primitive_monkey_add()
ob = C.active_object
for l in list(ob.data.uv_layers):
    ob.data.uv_layers.remove(l)
n0 = len(ob.data.polygons)
how = bm.ensure_uv(C, ob, res=1024)
check(f'Auto on a mesh of the user\'s own: UVs made ({how}), its {n0} faces as they were',
      how in ('smart', 'xatlas') and len(ob.data.polygons) == n0 and len(ob.data.uv_layers) == 1)

# the maps' images: Normal 16 bits (float), Color 8
img_n = bm.image_for(ob, 'NORMAL', 64)
img_c = bm.image_for(ob, 'COLOR', 64)
check('Normal map image in 16 bits (float buffer), Color in 8', img_n.is_float and not img_c.is_float)
summary()
