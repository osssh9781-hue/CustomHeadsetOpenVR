"""Right-hand sidebar content: settings of ONE tool at a time.

Each ``draw_<tool>`` receives the layout of the contextual ``MCH_PT_main``
panel.  Mirror, Radial Array and Surface Conform keep their own sub-panels
(their polls use ``tool_state.tool_is``).
"""
import bpy

from . import tool_state as ts


def _hint(layout, *lines):
    col = layout.column(align=True)
    col.scale_y = 0.8
    for text in lines:
        col.label(text=text)


def _section(layout, title, icon='NONE'):
    box = layout.box()
    box.label(text=title, icon=icon)
    return box


def draw_edge_finish(layout, context, mode):
    """0.19.2: cut edge Bevel / Chamfer as sliders right under the lasso settings
    (Cut tool; Base Mesh: its bevel sides)."""
    if mode == 'CUT':
        cut = context.scene.mch_cut
        box = layout.box()
        box.label(text='Edge Finish (new cut edges)', icon='MOD_BEVEL')
        box.row(align=True).prop(cut, 'edge_finish', expand=True)
        if cut.edge_finish != 'NONE':
            c = box.column(align=True)
            c.prop(cut, 'finish_width', slider=True)
            if cut.edge_finish == 'BEVEL':
                c.prop(cut, 'finish_segments', slider=True)
                c.prop(cut, 'finish_profile', slider=True)
            r = box.row(align=True)
            r.prop(cut, 'finish_clamp')
            r.prop(cut, 'finish_crisp')
            if not context.scene.mch_settings.auto_apply:
                box.label(text='Edge Finish is skipped in Live mode', icon='INFO')
    elif mode == 'BASE':
        from . import base_mesh
        ob = base_mesh.active_live_base(context)
        p = ob.mch_base if ob is not None else context.scene.mch_base
        box = layout.box()
        box.label(text='Edge Bevel / Chamfer', icon='MOD_BEVEL')
        row = box.row(align=True)
        for pid, label in (('FLAT', 'None'), ('BEVEL', 'Bevel'), ('CHAMFER', 'Chamfer')):
            row.operator('mch.set_profile', text=label, depress=(p.profile == pid)).profile = pid
        if p.profile in {'BEVEL', 'CHAMFER'}:
            box.row(align=True).prop(p, 'bevel_sides', expand=True)
            if p.bevel_sides != 'NONE':
                c = box.column(align=True)
                c.prop(p, 'bevel_width', slider=True)
                if p.profile == 'BEVEL':
                    c.prop(p, 'bevel_segments', slider=True)


def draw_shape_options(layout, context, mode):
    brush = context.scene.mch_brush
    shape = brush.shape
    name = ts.SHAPE_BY_ID[shape][1]
    if shape == 'STROKE' and mode == 'MASK':
        name = 'Free Draw (open brush stroke)'
    elif shape == 'STROKE':
        name = 'Free Draw (closed outline)'
    box = _section(layout, 'Shape: ' + name + '  (palette top-left / RMB)', 'SELECT_SET')
    if mode != 'MASK' and hasattr(context.scene, 'mch_settings'):        # 0.24.95 the global Resolution
        r = box.row(align=True)
        r.prop(context.scene.mch_settings, 'geo_res', text='Resolution (all tools)', slider=True)
        r.operator('mch.apply_resolution', text='Apply to Parts')
        r = box.row(align=True)
        r.prop(context.scene.mch_settings, 'geo_draft', text='Fast Preview While Dragging')
        sub = r.row(align=True)
        sub.active = context.scene.mch_settings.geo_draft
        sub.prop(context.scene.mch_settings, 'geo_draft_res', text='Preview')
    col = box.column(align=True)
    if shape in {'CIRCLE', 'ELLIPSE'}:
        col.prop(brush, 'circle_segments')
    elif shape == 'CURVE_LASSO':
        col.prop(brush, 'curve_resolution')
        _hint(box, 'Points start as straight corners', 'Click a point: soft > medium > strong > straight',
              'Drag a point, or a blue handle to set the rounding', 'Double-click anywhere: close & apply')
    elif shape == 'STROKE':
        if mode != 'MASK':
            sb = box.box()
            sb.prop(brush, 'stab_enable')
            sc = sb.column(align=True)
            sc.active = brush.stab_enable
            sc.prop(brush, 'stab_strength', slider=True)
            sc.prop(brush, 'stab_radius', slider=True)
            sc.prop(brush, 'stab_guide')
        col.prop(brush, 'stroke_spacing')
        col.prop(brush, 'stroke_smooth')
        col.prop(brush, 'stroke_simplify')
        if mode == 'MASK':
            col.prop(brush, 'mask_brush_radius')
            _hint(box, 'Hold LMB and paint; faces under the brush path')
        else:
            _hint(box, 'Hold LMB and draw; release closes the outline')
    elif shape == 'LASSO':
        if mode not in {'MASK', 'BASE'}:
            col.prop(brush, 'line_open')
            from . import cut_presets
            box.label(text='Preset shapes (stamp: click = place, drag = size / rotate):')
            cut_presets.draw_builtin_row(box)
        _hint(box, 'Click points, hold LMB to draw freely', 'Double-click anywhere: close & apply',
              '2 points + Enter = straight line cut (Cut/Split)')
        draw_edge_finish(box, context, mode)
    elif shape == 'CUSTOM':
        from . import cut_presets
        cut_presets.draw_builtin_row(box)
        row = box.row(align=True)
        from .workspace_ui import isz
        row.template_icon_view(context.scene, 'mch_png_preset', show_labels=True, scale=isz(5.0),
                               scale_popup=isz(5.0))
        row = box.row(align=True)
        row.operator('mch.import_cut_png', text='Import PNG / JPG', icon='IMPORT')
        if context.scene.mch_png_preset != 'NONE' and not cut_presets.is_builtin(context.scene.mch_png_preset):
            row.operator('mch.delete_cut_preset', text='', icon='TRASH')
        col = box.column(align=True)
        col.prop(brush, 'custom_size')
        col.prop(brush, 'custom_rotation')
        col.prop(brush, 'custom_drag_rotate')
        _hint(box, 'Click = stamp at Stamp Radius, drag = size')
    if shape in {'LASSO', 'RECT'}:
        sub = box.column(align=True)
        sub.label(text='Outline corners (2D shape, not the 3D edge):')
        sub.row(align=True).prop(brush, 'outline_corner', expand=True)
        if brush.outline_corner != 'NONE':
            sub.prop(brush, 'outline_radius')
            if brush.outline_corner == 'ROUND':
                sub.prop(brush, 'outline_segments')


def draw_slow_line(layout, context):
    """0.24.36 Slow Line (Lazy Mouse) on / off in every drawing tool: Free Draw / Line strokes follow the mouse
    slowly and smoothly (careful lines)."""
    brush = context.scene.mch_brush
    box = layout.box()
    row = box.row(align=True)
    row.prop(brush, 'stab_enable', text='Slow Line (Lazy Mouse)', toggle=True, icon='MOD_SMOOTH')
    if brush.stab_enable:
        col = box.column(align=True)
        col.prop(brush, 'stab_strength', slider=True)
        col.prop(brush, 'stab_radius', slider=True)
        col.prop(brush, 'stab_guide')
        if brush.shape != 'STROKE':
            box.label(text='Works while you hold and drag (Free Draw shape)', icon='INFO')


def draw_targets(layout, context):
    """0.24.34 Auto Target / Selected Only / Active for every tool that draws on a mesh (same setting as Cut)."""
    col = layout.column(align=True)
    col.prop(context.scene.mch_cut, 'targets', expand=True)
    if context.scene.mch_cut.targets != 'AUTO':
        from . import target_rules
        col.label(text='Draws on ' + target_rules.label(context) + ' (others are looked through)', icon='RESTRICT_SELECT_OFF')


def draw_gn_edge(layout, context, mode='CUT'):
    """0.24.41 GN Edge: its own menu (not mixed with Edge Finish) - the border of the drawn area chamfered /
    rounded by a Geometry Nodes sweep."""
    cut = context.scene.mch_cut
    box = _section(layout, 'GN Edge (Geometry Nodes)', 'GEOMETRY_NODES')
    box.row(align=True).prop(cut, 'gn_finish', expand=True)
    if mode == 'CUT':                                     # 0.24.46 Ramp: a sloped cut, deep at one side
        box.prop(cut, 'gn_ramp', toggle=True, icon='MOD_SMOOTH')
        if cut.gn_ramp:
            c = box.column(align=True)
            c.prop(cut, 'depth', text='Ramp Depth (Cut Depth)')
            c.prop(cut, 'gn_ramp_length', slider=True)
            c.prop(cut, 'gn_ramp_soft', slider=True)
            c.prop(cut, 'gn_ramp_res')
            if cut.gn_finish == 'NONE':                   # 0.24.76 bent edges: one floor per flat face
                box.row(align=True).prop(cut, 'gn_ramp_steep', expand=True)
            box.label(text='Deep side: the first edge (change it after: < > / Pick Edge)', icon='INFO')
            from . import ramp_edit
            ramp_edit.draw_panel(box, context)
    if cut.gn_finish == 'NONE':
        return
    box.row(align=True).prop(cut, 'gn_method', expand=True)       # 0.24.364
    c = box.column(align=True)
    c.prop(cut, 'gn_width')
    if cut.gn_finish == 'BEVEL':
        c.prop(cut, 'gn_segments', slider=True)
    if mode == 'SPLIT':
        box.row(align=True).prop(cut, 'gn_sides', expand=True)
        if not cut.split_cap:
            box.label(text='Needs Cap Split ON', icon='INFO')
    box.label(text='Edge Finish is skipped while GN Edge is on', icon='INFO')
    if not context.scene.mch_settings.auto_apply:
        box.label(text='GN Edge needs Auto Apply ON', icon='ERROR')


def draw_cut(layout, context, mode='CUT'):
    s = context.scene.mch_settings
    cut = context.scene.mch_cut
    col = layout.column(align=True)
    col.prop(cut, 'depth_mode', expand=True)
    if cut.depth_mode == 'SURFACE':
        col.prop(cut, 'depth')
        col.row(align=True).prop(cut, 'depth_floor', expand=True)   # 0.24.95 Follow / Level / Flat
    col.prop(cut, 'targets', expand=True)
    col.prop(s, 'auto_apply', text='Auto Apply (OFF = live, editable cutter)')
    if mode == 'SPLIT':
        col.prop(cut, 'split_cap')


    if mode == 'SPLIT':
        box = _section(layout, 'Split', 'MOD_EDGESPLIT')
        box.row(align=True).prop(cut, 'split_mode', expand=True)
        if cut.split_mode == 'GAP':
            box.prop(cut, 'gap_width')
            if not s.auto_apply:
                box.label(text='Gap Split needs Auto Apply ON', icon='ERROR')
        box = _section(layout, 'Cut edge finish per side (new edges only)', 'MOD_BEVEL')
        if not cut.split_cap:
            box.label(text='Needs Cap Split ON', icon='INFO')
        for side, label in (('a', 'Side A (original object)'), ('b', 'Side B (new _Split part)')):
            sub = box.column(align=True)
            sub.label(text=label)
            sub.row(align=True).prop(cut, f'side_{side}_finish', expand=True)
            if getattr(cut, f'side_{side}_finish') != 'NONE':
                sub.prop(cut, f'side_{side}_width')
                if getattr(cut, f'side_{side}_finish') == 'BEVEL':
                    sub.prop(cut, f'side_{side}_segments')
        box.operator('mch.split_swap_sides', icon='ARROW_LEFTRIGHT')
        if cut.side_a_finish != 'NONE' or cut.side_b_finish != 'NONE':
            r = box.row(align=True)
            r.prop(cut, 'finish_clamp')
            r.prop(cut, 'finish_crisp')
    elif context.scene.mch_brush.shape != 'LASSO':
        draw_edge_finish(layout, context, 'CUT')     # with the lasso it sits under the lasso settings

    draw_gn_edge(layout, context, mode)

    box = _section(layout, 'Advanced', 'PREFERENCES')
    c = box.column(align=True)
    c.prop(cut, 'solver')
    if cut.solver in {'AUTO', 'EXACT'}:
        c.prop(cut, 'hole_tolerant')
        c.prop(cut, 'hipoly')                  # 0.24.86
    c.prop(cut, 'sheet_thick')                 # 0.24.278
    c.prop(cut, 'shared_mesh')
    c.prop(cut, 'fast_line')
    c.prop(cut, 'line_cap')

    row = layout.row(align=True)
    row.operator('mch.cut_finalize', text='Apply Live Cut', icon='CHECKMARK')
    if mode == 'CUT':
        row.operator('mch.surface_cut', text='Knife Edges', icon='EDITMODE_HLT')
    if mode == 'CUT':
        _hint(layout, 'LMB draw: remove inside | Alt: keep inside',
              'Double-click anywhere / click start point / Enter: apply',
              'Esc: back to Select | F + mouse: brush size',
              'Ctrl+Z: undo last point, then last cut', 'RMB: shapes | RMB double-click: exit tool',
              'PNG shape: R / Shift+R rotates 15°', 'All selected meshes are cut (Targets: Selected)')
    else:
        _hint(layout, 'LMB draw: split into two parts', 'Inside becomes "<name>_Split"',
              'Double-click anywhere / click start point / Enter: apply',
              'Esc: back to Select | F + mouse: brush size', 'RMB: shapes | RMB double-click: exit tool')


def draw_split(layout, context):
    draw_cut(layout, context, 'SPLIT')


def draw_boolean(layout, context):
    s = context.scene.mch_settings
    col = layout.column(align=True)
    row = col.row(align=True)
    row.scale_y = 1.4
    op = row.operator('mch.boolean', text='Difference', icon='REMOVE')
    op.operation = 'DIFFERENCE'
    op = row.operator('mch.boolean', text='Union', icon='ADD')
    op.operation = 'UNION'
    row = col.row(align=True)
    op = row.operator('mch.boolean', text='Intersect', icon='SELECT_INTERSECT')
    op.operation = 'INTERSECT'
    row.operator('mch.slice', text='Slice (keep both)', icon='MOD_EDGESPLIT')
    col.separator()
    col.prop(s, 'auto_apply')
    col.prop(s, 'keep_cutter')
    col.prop(context.scene.mch_cut, 'shared_mesh')
    from . import boolean_roles
    cutter, targets = boolean_roles(context)
    box = layout.box()
    box.label(text='CUTTER: ' + (cutter.name + '  (active, yellow)' if cutter else '-'), icon='MOD_BOOLEAN')
    box.label(text=f'TARGETS: {len(targets)} other selected mesh(es)', icon='MESH_DATA')
    if cutter is None or not targets:
        box.label(text='Select targets, then the cutter LAST', icon='ERROR')
    _hint(layout, 'Active (yellow) = cutter, applied to every other selected mesh',
          'B: Difference (MECHA LAB workspace only)')


def draw_fuse(layout, context):
    from . import fuse_target_from_context
    target = fuse_target_from_context(context)
    if target:
        p = target.mch_fuse
        layout.label(text='LIVE PREVIEW | ' + target.name, icon='GEOMETRY_NODES')
        layout.label(text='Source: ' + (p.source.name if p.source else 'Missing'))
        layout.prop(p, 'mode', expand=True)
        if p.mode == 'SEAM':
            layout.prop(p, 'edge_style', expand=True)
            layout.prop(p, 'radius', text=('Chamfer Width' if p.edge_style == 'CHAMFER' else 'Fillet Width'),
                        slider=True)
            if p.edge_style == 'FILLET':
                layout.prop(p, 'segments')
        else:
            layout.prop(p, 'voxel_size')
            layout.prop(p, 'smooth_iterations')
            layout.prop(p, 'smooth_factor')
        row = layout.row(align=True)
        op = row.operator('mch.smart_fuse_source', text='Edit Source', icon='EDITMODE_HLT')
        op.action = 'EDIT'
        op = row.operator('mch.smart_fuse_source', text='Preview', icon='HIDE_OFF')
        op.action = 'HIDE'
        layout.prop(p, 'delete_source_on_confirm')
        row = layout.row(align=True)
        row.scale_y = 1.3
        row.operator('mch.smart_fuse_confirm', text='CONFIRM / APPLY', icon='CHECKMARK')
        row.operator('mch.smart_fuse_cancel', text='CANCEL', icon='CANCEL')
        return
    from . import fuse_pending_elsewhere
    pending = fuse_pending_elsewhere(context)
    if pending is not None:
        box = layout.box()
        box.label(text='Unconfirmed preview on: ' + pending.name, icon='INFO')
        box.label(text='Select it to Confirm / Cancel (a new fuse is possible)')
    s = context.scene.mch_settings
    layout.label(text='Select exactly 2 overlapping meshes')
    layout.prop(s, 'fuse_mode', expand=True)
    if s.fuse_mode == 'SEAM':
        layout.prop(s, 'fuse_edge_style', expand=True)
        layout.prop(s, 'fuse_radius', text='Seam Width', slider=True)
        if s.fuse_edge_style == 'FILLET':
            layout.prop(s, 'fuse_segments')
    else:
        layout.prop(s, 'fuse_voxel_size')
        layout.prop(s, 'fuse_smooth_iterations')
        layout.prop(s, 'fuse_smooth_factor')
    row = layout.row()
    row.scale_y = 1.4
    row.operator('mch.smart_fuse', text='CREATE LIVE SMART FUSE', icon='MOD_BEVEL')
    _hint(layout, 'Active (yellow) object keeps the result',
          'Works best: closed meshes that really overlap',
          'Touching-only / open meshes: refused with a message')


def draw_mask(layout, context):
    s = context.scene.mch_settings
    if context.mode == 'EDIT_MESH':
        layout.operator('mch.mask_selected_faces', text='ADD SELECTED FACES', icon='FACESEL')
    layout.prop(s, 'mch_mask_thickness')
    row = layout.row(align=True)
    row.operator('mch.mask_extract', text='EXTRACT & RAISE', icon='MOD_SOLIDIFY')
    row.operator('mch.mask_clear', text='CLEAR', icon='X')
    box = layout.box()
    box.label(text='Status: PARTIAL', icon='INFO')
    _hint(box, 'Painted faces are selected in their ENTIRETY',
          'Subdivide large polygons for smaller mask patches',
          'Mask does NOT protect from Cut/Boolean yet',
          'Alt+draw erases')


def _live_curve_carrier(context):
    ob = context.active_object
    if ob is None:
        return None
    if ob.get('mch_path'):
        ob = bpy.data.objects.get(ob.get('mch_carrier', ''))
    if ob is not None and ob.get('mch_role') in {'PANEL', 'CURVE', 'ARRAY'}:
        return ob
    return None


def draw_live_curve_controls(layout, context):
    """Live Mesh Curve settings of the selected result (sweep or curve array)."""
    carrier = _live_curve_carrier(context)
    if carrier is None:
        return
    p = carrier.mch_live
    box = _section(layout, 'LIVE: ' + carrier.name, 'CURVE_BEZCURVE')
    row = box.row(align=True)
    row.operator('mch.path_handles_all', text='All Smooth', icon='HANDLE_AUTO').kind = 'AUTO'
    row.operator('mch.path_handles_all', text='All Straight', icon='HANDLE_VECTOR').kind = 'VECTOR'
    col = box.column(align=True)
    col.prop(p, 'resolution')
    if carrier.get('mch_role') in {'PANEL', 'CURVE'}:
        col.prop(p, 'shape')
        if p.shape == 'ROUND':
            col.prop(p, 'profile_segments')
        if p.shape == 'CUSTOM':
            col.prop(p, 'custom_profile')
        col.prop(p, 'width')
        col.prop(p, 'depth')
    else:
        col.prop(p, 'spacing')
        col.prop(p, 'array_scale')
    col = box.column(align=True)
    col.prop(p, 'rot_x')
    col.prop(p, 'rot_y')
    col.prop(p, 'rot_z')
    col.prop(p, 'twist')
    _hint(box, 'Tab on the path: click/double-click a point = Smooth <-> Straight')
    box.operator('mch.bake_live', text='CONFIRM / APPLY', icon='CHECKMARK')


def draw_draw(layout, context):
    s = context.scene.mch_settings
    layout.prop(s, 'path_draw_mode', expand=True)
    layout.prop(s, 'path_point_type', expand=True)
    if s.path_draw_mode == 'FREE':
        layout.prop(s, 'path_sample_px')
    layout.prop(s, 'profile_shape')
    if s.profile_shape == 'CUSTOM':
        layout.prop(s, 'profile_preset')
    row = layout.row(align=True)
    row.prop(s, 'line_width')
    row.prop(s, 'line_depth')
    row = layout.row(align=True)
    row.scale_y = 1.3
    op = row.operator('mch.draw_path', text='Draw Panel Cut', icon='MOD_BOOLEAN')
    op.kind = 'PANEL'
    op = row.operator('mch.draw_path', text='Draw Curve', icon='CURVE_BEZCURVE')
    op.kind = 'CURVE'
    row = layout.row(align=True)
    op = row.operator('mch.edit_handles', text='Straight')
    op.shape = 'VECTOR'
    op = row.operator('mch.edit_handles', text='Smooth')
    op.shape = 'AUTOMATIC'
    _hint(layout, 'Free: LMB drag (smooth) | Polyline: LMB points', 'Click/double-click a point: Smooth <-> Straight',
          'S: new point type | Shift+click: 45° | Enter/RMB: finish')
    draw_live_curve_controls(layout, context)


def draw_array(layout, context):
    s = context.scene.mch_settings
    layout.prop(s, 'array_source')
    layout.prop(s, 'array_spacing')
    layout.prop(s, 'array_scale')
    row = layout.row()
    row.scale_y = 1.3
    op = row.operator('mch.draw_path', text='Draw Array Path', icon='MOD_ARRAY')
    op.kind = 'ARRAY'
    layout.prop(s, 'point_radius')
    layout.operator('mch.point_radius', text='Set Selected Point Size')
    layout.prop(s, 'path_point_type', expand=True)
    _hint(layout, 'Path edit: G move / V handles')
    draw_live_curve_controls(layout, context)


def draw_edit(layout, context):
    ob = context.active_object
    carrier = ob
    if ob and ob.get('mch_path'):
        carrier = bpy.data.objects.get(ob.get('mch_carrier', ''))
    if carrier and carrier.get('mch_role') in {'PANEL', 'CURVE', 'ARRAY'}:
        props = carrier.mch_live
        layout.label(text='Mode: ' + carrier.get('mch_role'))
        layout.prop(props, 'path')
        if carrier.get('mch_role') in {'PANEL', 'CURVE'}:
            layout.prop(props, 'shape')
            if props.shape == 'CUSTOM':
                layout.prop(props, 'custom_profile')
            layout.prop(props, 'width')
            layout.prop(props, 'depth')
        if carrier.get('mch_role') == 'ARRAY':
            layout.prop(props, 'source')
            layout.prop(props, 'spacing')
            layout.prop(props, 'array_scale')
        layout.operator('mch.bake_live', text='CONFIRM / APPLY', icon='CHECKMARK')
    else:
        layout.label(text='Select a generated path or result')
    layout.prop(context.scene.mch_settings, 'delete_path_on_bake')
    layout.separator()
    layout.operator('mch.cut_finalize', text='Apply Live Cut (selected cutter)', icon='CHECKMARK')


def draw_library(layout, context):
    s = context.scene.mch_settings
    layout.prop(s, 'library_path')
    layout.prop(s, 'asset_name')
    row = layout.row(align=True)
    op = row.operator('mch.save_asset', text='Save Mesh', icon='MESH_CUBE')
    op.kind = 'MESH'
    op = row.operator('mch.save_asset', text='Save Curve Section', icon='CURVE_BEZCIRCLE')
    op.kind = 'PROFILE'
    layout.prop(s, 'mesh_preset')
    layout.operator('mch.insert_asset', text='Insert Mesh from Library', icon='IMPORT')
    layout.prop(s, 'profile_preset')
    _hint(layout, 'Saved as individual .blend files', 'FBX / Asset Browser cutters: not implemented')


_AREA = {}


def _voxel_shown(context, ob, points):
    """0.24.243 (user: "리메시만 들어가면 버벅") the window's "about N points (voxel ...)" line: the mesh's area was
    measured on every redraw of the window (0.1 s on half a million faces, more on a big sculpt) - now kept until
    the mesh's point / face count changes, or 3 s passed."""
    import time
    from . import mesh_area_local
    try:
        me = ob.data
        key = (ob.name, me.name, len(me.vertices), len(me.polygons), len(ob.modifiers))
    except (AttributeError, ReferenceError):
        return 0.0
    now = time.monotonic()
    hit = _AREA.get(ob.name)
    if hit is None or hit[0] != key or now - hit[2] > 3.0:
        hit = (key, mesh_area_local(context, ob, voxel_weighted=True), now)
        _AREA[ob.name] = hit
    a = hit[1]
    if a <= 0.0 or points <= 0:
        return 0.0
    return max(1e-4, (a / float(points)) ** 0.5)


_KEYS = {'t': -9.0, 'v': []}


def _remesh_keys(context):
    """0.24.243 the Run Key row: the keymaps were read through on every redraw of the window (17 ms) - kept 3 s."""
    import time
    from . import workspace_ui as wsui
    now = time.monotonic()
    if now - _KEYS['t'] > 3.0:
        try:
            _KEYS['v'] = [(km, it) for km, it in wsui.hotkey_items(context) if wsui.hotkey_id(it)[1] == 'REMESH']
        except (AttributeError, ReferenceError, TypeError):
            _KEYS['v'] = []
        _KEYS['t'] = now
    out = []
    for km, it in _KEYS['v']:
        try:
            it.type                                  # (still there)
            out.append((km, it))
        except ReferenceError:
            _KEYS['t'] = -9.0
    return out


def draw_remesh(layout, context):
    s = context.scene.mch_settings
    from . import retopo_bake                        # 0.24.241 Retopo + Bake - 0.24.256 (user: "리토포 + 베이크를 가장
    retopo_bake.draw(layout, context, colour='07')   # 위로") first, its own colour; the sections below keep theirs
    layout.operator('mch.sculpt_move', icon='BRUSH_DATA')
    layout.separator()
    layout.prop(s, 'join_remesh')
    # 0.24.59 ZBrush numbers: points (the voxel size is worked out); Voxel Size stays as the other way
    layout.row().prop(s, 'remesh_by', expand=True)
    if s.remesh_by == 'POINTS':
        layout.prop(s, 'target_points')
        row = layout.row(align=True)
        row.operator('mch.remesh_points', text='Half').factor = 0.5
        row.operator('mch.remesh_points', text='Same').factor = 1.0
        row.operator('mch.remesh_points', text='Double').factor = 2.0
        from . import point_counts, voxel_for_points
        from .quick_hud import points_text
        ob = context.active_object
        act, _tot = point_counts(context)
        if ob is not None and ob.type == 'MESH' and act:
            v = _voxel_shown(context, ob, s.target_points)
            layout.label(text=f'Now {points_text(act)} points  ->  about {points_text(s.target_points)}  '
                                   f'(voxel {v:.4f})')
    else:
        layout.prop(s, 'voxel_size')
    row = layout.row(align=True)
    row.prop(s, 'smooth_iterations')
    row.prop(s, 'smooth_factor')
    layout.prop(s, 'apply_remesh')
    if s.apply_remesh:
        layout.prop(s, 'apply_existing')
    layout.operator('mch.one_click_remesh', text='REMESH + SMOOTH', icon='MOD_REMESH')
    # 0.24.20 a key that runs it right away (from any tool); Save in the Hotkeys box keeps it
    from . import workspace_ui as wsui
    for _km, item in _remesh_keys(context):
            row = layout.row(align=True)
            row.label(text='Run Key', icon='EVENT_R')
            row.prop(item, 'type', text='', full_event=True)
            row.operator('mch.hotkeys_save', text='', icon='FILE_TICK')
            break
    _hint(layout, 'Voxel remesh loses UVs / attributes')
    from . import lowpoly, quad_remesh
    quad_remesh.draw(layout, context)                # 0.24.48 quads that keep the cut / boolean edges
    lowpoly.draw(layout, context)                    # 0.23.22 sculpt -> low poly base mesh


def draw_surface_curve(layout, context):
    from . import surface_curve
    surface_curve.draw(layout, context)


def draw_clothing(layout, context):
    from . import clothing_gen
    clothing_gen.draw(layout, context)


def draw_hood(layout, context):
    from . import hood_gen
    hood_gen.draw(layout, context)


def draw_scarf(layout, context):
    from . import scarf_gen
    scarf_gen.draw(layout, context)


def draw_hair(layout, context):
    from . import creature_hair
    creature_hair.draw(layout, context)


def draw_cape(layout, context):
    from . import cape_gen
    cape_gen.draw(layout, context)


def draw_scarf_cape(layout, context):
    from . import cape_gen
    cape_gen.draw(layout, context, 'ACROSS')


def draw_flower(layout, context):
    from . import flower_plate
    flower_plate.draw(layout, context)


def draw_scales(layout, context):
    from . import creature_scales
    creature_scales.draw(layout, context)


def draw_bridge(layout, context):
    from . import bridge_patch
    bridge_patch.draw(layout, context)


def draw_scale_brush(layout, context):
    from . import scale_brush
    scale_brush.draw(layout, context)


def draw_spike(layout, context):
    from . import creature_spike
    creature_spike.draw(layout, context)


def draw_belt(layout, context):
    from . import belt_maker
    belt_maker.draw(layout, context)


def draw_cplate(layout, context):
    from . import creature_plate
    creature_plate.draw(layout, context)


def draw_pose(layout, context):
    from . import deform_tools
    deform_tools.draw(layout, context)


def _draw_base_sketch(layout, context, base_mesh):
    """0.14.1 Sketch First: toggle + the pending orange sketch."""
    sp = base_mesh.scene_defaults(context)
    box = layout.box()
    row = box.row(align=True)
    row.prop(sp, 'sketch', icon='GREASEPENCIL', toggle=True)
    row.prop(sp, 'surface_align', icon='SNAP_FACE', toggle=True)
    row.prop(sp, 'invert_height', icon='ARROW_LEFTRIGHT', toggle=True)     # 0.24.37 height grows back
    if hasattr(sp, 'axis_plane'):
        box.prop(sp, 'axis_plane', icon='ORIENTATION_GLOBAL', toggle=True)    # 0.24.397 empty space, axis view
    if hasattr(sp, 'alt_mode'):
        box.column(align=True).prop(sp, 'alt_mode', expand=True)            # 0.24.37 Alt: Height / Through / like Cut
        if sp.alt_mode in {'HEIGHT', 'RAMP'}:
            box.prop(sp, 'carve_depth')                                     # 0.24.38 0 = Height
            if sp.profile not in {'CHAMFER', 'BEVEL'}:                      # 0.24.76 bent edges: a floor per face
                box.row(align=True).prop(sp, 'carve_steep', expand=True)
            if sp.alt_mode == 'RAMP':                                       # 0.24.44 deep at the first edge
                box.prop(sp, 'ramp_length', slider=True)
                box.prop(sp, 'ramp_soft', slider=True)
                box.prop(sp, 'resolution', text='Ramp Resolution')         # 0.24.47 more points = smoother
                box.label(text='Deep side: the first edge (change it after: < > / Pick Edge)', icon='INFO')
        elif sp.alt_mode == 'INSIDE':
            box.prop(sp, 'inside_skin', slider=True)                        # 0.24.38 the skin left front / back
        from . import ramp_edit                                             # 0.24.45 pick the deep side later
        ramp_edit.draw_panel(box, context)
    data = base_mesh.sketch_data(context.scene)
    if not sp.sketch and data is None:
        box.label(text='Each outline becomes a mesh at once (Alt: cutter)')
        return
    if data is None:
        col = box.column(align=True)
        col.scale_y = 0.8
        col.label(text='Draw: add to the orange sketch', icon='ADD')
        col.label(text='Alt + draw: subtract from it', icon='REMOVE')
        col.label(text='Enter: make the mesh', icon='CHECKMARK')
        return
    adds = sum(1 for it in data['items'] if it['op'] == 'ADD')
    box.label(text=f'Sketch: {adds} added, {len(data["items"]) - adds} subtracted', icon='GREASEPENCIL')
    row = box.row(align=True)
    row.scale_y = 1.3
    row.operator('mch.base_sketch_commit', text='Make Mesh  (Enter)', icon='CHECKMARK').cutter = False
    row.operator('mch.base_sketch_commit', text='Cut In  (Alt+Enter)', icon='MOD_BOOLEAN').cutter = True
    row = box.row(align=True)
    row.operator('mch.base_sketch_undo', text='Last Shape  (Backspace)', icon='LOOP_BACK')
    row.operator('mch.base_sketch_clear', text='Clear  (Esc)', icon='X')


def draw_base(layout, context):
    from . import base_mesh
    _draw_base_sketch(layout, context, base_mesh)
    ob = base_mesh.active_live_base(context)
    if ob is not None:
        p = ob.mch_base
        box = _section(layout, 'LIVE: ' + ob.name, 'MESH_CUBE')
        if p.last_error:
            box.label(text=p.last_error, icon='ERROR')
        if ob.get('mch_base_notes'):
            box.label(text=ob['mch_base_notes'], icon='INFO')
        if ob.get('mch_base_attach'):                # 0.24.57 a line with its ends on meshes
            box.row().prop(ob.mch_base, 'attach_curve', expand=True)
        target = box
    else:
        p = base_mesh.scene_defaults(context)
        target = layout
        layout.label(text='Settings for the next shape', icon='MESH_CUBE')
    row = target.row(align=True)          # 0.24.20 Base Mesh / Creature Base Mesh each show their own profiles
    for pid, label, _d, _stem, icon in base_mesh.profiles_for(context, ob):
        row.operator('mch.set_profile', text=label, icon=icon, depress=(p.profile == pid)).profile = pid
    col = target.column(align=True)
    creature = p.profile in base_mesh.CREATURE_PROFILES
    if creature:                    # 0.24.20 Height = the top (0 = Auto); thin parts stay thin
        col.prop(p, 'peak')
        if p.profile in {'RIDGE', 'PILLOW'}:
            col.prop(p, 'edge_round', slider=True)
        col.prop(p, 'outline_smooth', slider=True)
        col.prop(p, 'resolution')
    else:
        col.prop(p, 'height')
    if p.profile == 'CUSHION':             # 0.24.20 Cushion: Height = total thickness, Edge Round = puffy rim
        col.prop(p, 'edge_round', slider=True)
        col.prop(p, 'outline_smooth', slider=True)
        col.prop(p, 'resolution')
    if p.profile == 'DOME':
        col.prop(p, 'wall')
        col.prop(p, 'roundness', slider=True)
        col.prop(p, 'resolution')
    elif p.profile in {'BEVEL', 'CHAMFER'}:
        target.row(align=True).prop(p, 'bevel_sides', expand=True)
        if p.bevel_sides != 'NONE':
            col = target.column(align=True)
            both = p.bevel_sides == 'BOTH'
            col.prop(p, 'bevel_width', text='Top Width' if both and not p.bevel_link else 'Width')
            if p.profile == 'BEVEL':
                col.prop(p, 'bevel_segments', text='Top Segments' if both and not p.bevel_link else 'Segments')
            if both:
                col.prop(p, 'bevel_link')
                if not p.bevel_link:
                    col.prop(p, 'bevel_width_bottom')
                    if p.profile == 'BEVEL':
                        col.prop(p, 'bevel_segments_bottom')
        col = target.column(align=True)
    if p.profile == 'DOME':
        target.label(text='Dome: Bevel Sides not used (the top is the bulge)', icon='INFO')
    elif p.profile == 'PUFF':
        target.label(text='Puff: round on both sides, thin parts become tubes', icon='INFO')
    elif p.profile == 'RIDGE':
        target.label(text='Ridge: a sharp ridge along the middle (diamond section)', icon='INFO')
    elif p.profile == 'PILLOW':
        target.label(text='Pillow: flat top, only the edge is round', icon='INFO')
    elif p.profile == 'CUSHION':
        target.label(text='Cushion: puffy both sides, a seam around the edge', icon='INFO')
    elif p.profile == 'CYLINDER':           # 0.24.389
        target.label(text='Side Cylinder: box long side = length, short side = diameter', icon='INFO')
    elif p.profile == 'BARS':               # 0.24.393 Bars (철창)
        target.row(align=True).prop(p, 'bars_style', expand=True)     # 0.24.394 Straight / Cross / Diamond
        if hasattr(p, 'bars_frame_style'):                              # 0.24.398 the frame like the bars
            target.row(align=True).prop(p, 'bars_frame_style', expand=True)
        bc = target.column(align=True)
        bc.prop(p, 'bars_spacing')
        bc.prop(p, 'bars_thick')
        if getattr(p, 'bars_frame_style', 'BAND') == 'BAND':
            bc.prop(p, 'bars_frame')
        bc.prop(p, 'bars_angle')
        bc.prop(p, 'bars_cross')
        target.prop(p, 'bars_round')
        if getattr(p, 'bars_frame_style', 'BAND') == 'BAND':
            target.label(text='Bars: a frame along the outline, bars across it (Height = frame depth)', icon='INFO')
        else:
            target.label(text='Bars: the frame and the bars, one thickness, lying on the surface', icon='INFO')
    elif p.profile == 'FLAT':
        target.label(text='Flat: no bevel (choose Bevel / Chamfer for Bevel Sides)', icon='INFO')
    col.prop(p, 'offset')
    if ob is not None and p.embed > 0:
        col.prop(p, 'embed')
    if p.profile in {'FLAT', 'BEVEL', 'CHAMFER'} and hasattr(p, 'mold_count') and ts.mold_on(context):   # 0.24.305
        # 0.24.295 Side Molding: bands standing out round the side wall, along the drawn outline
        mold = target.box()
        mold.prop(p, 'mold_count')
        if p.mold_count > 0:
            c2 = mold.column(align=True)
            c2.prop(p, 'mold_thick')
            c2.prop(p, 'mold_width', text='Molding Width (0: Auto)')
            mold.row(align=True).prop(p, 'mold_shape', expand=True)
        if hasattr(context.scene, 'mch_moldcut'):     # 0.24.304 Mold Cut (the Alt carve's own moldings)
            from . import mold_cut
            mold_cut.draw(target.box(), context.scene.mch_moldcut, context)
        if hasattr(p, 'emold_top'):                   # 0.24.298 Top / Bottom Edge Molding
            em = target.box()
            em.label(text='Edge Molding')
            r_ = em.row(align=True)
            r_.prop(p, 'emold_top', text='Top', toggle=True)
            r_.prop(p, 'emold_bottom', text='Bottom', toggle=True)
            em.prop(p, 'emold_dome')                  # 0.24.299 (on its own too)
            if p.emold_top or p.emold_bottom:
                c3 = em.column(align=True)
                c3.prop(p, 'emold_out', text='Out')
                c3.prop(p, 'emold_band', text='Height (0: Auto)')
                if p.emold_top:
                    c3.prop(p, 'emold_lip')
                em.row(align=True).prop(p, 'emold_shape', expand=True)
    # 0.24.103: line-swept custom Alpha profile is shared with Press Cut Alt+Draw.
    if not creature:
        section = target.box()
        section.label(text='Line Section (shares Press Cut stamps)', icon='CURVE_PATH')
        section.prop(p, 'profile_sweep', text='Section')
        if p.profile_sweep != 'OFF':
            section.prop(p, 'section_width')
            section.prop(p, 'section_rotation')
            section.prop(p, 'section_twist')
            section.prop(p, 'section_taper', slider=True)
            row = section.row(align=True)         # 0.24.112 the bends: Sharp (mitre) / Round (+ radius)
            row.prop(p, 'line_corner', expand=True)
            if p.line_corner == 'ROUND':
                section.prop(p, 'corner_radius', slider=True)
            row = section.row(align=True)
            row.label(text='Section')
            row.prop(p, 'line_up', expand=True)
            section.prop(p, 'line_detail', slider=True)          # 0.24.121
            row = section.row(align=True)
            row.label(text='Ends')
            row.prop(p, 'line_end', expand=True)
            if p.profile_sweep == 'ALPHA':
                from .workspace_ui import isz
                section.template_icon_view(context.scene.mch_press, 'shape', show_labels=True, scale=isz(4.0))
                row = section.row(align=True)
                row.operator('mch.import_cut_png', text='Import PNG / JPG', icon='IMPORT')
                if ob is not None and ob.get(base_mesh.SWEEP_KEY):
                    row.operator('mch.base_section_use_alpha', text='Use Press Shape', icon='FILE_REFRESH')
                    try:
                        import json
                        name = json.loads(ob[base_mesh.SWEEP_KEY]).get('section_name', '')
                        if name:
                            section.label(text='Live section: ' + name[:50], icon='INFO')
                    except (ValueError, KeyError):
                        pass
            section.label(text='Draw Line: sweep selected Press Cut shape (skips Sketch First)')
    # 0.24.102 Side Depth Guide: from front silhouette to side profile.
    depthrow = target.box()
    depthrow.prop(context.scene.mch_base, 'depth_mode', text='Depth Guide Mode')
    if context.scene.mch_base.depth_mode:
        depthrow.label(text='Draw base in front view; turn to side view')
        if ob is not None:
            depthrow.operator('mch.depth_side_guide', text='Draw Side Guide', icon='GREASEPENCIL')
            if ob.get('mch_base_depth_guide'):
                depthrow.operator('mch.depth_side_clear', text='Clear Guide', icon='X')
    if ob is not None:                      # 0.24.20 bend the made shape (up / down, sideways)
        col = target.column(align=True)
        col.label(text='Bend', icon='MOD_SIMPLEDEFORM')
        col.row(align=True).prop(p, 'bend_style', expand=True)
        col.prop(p, 'bend_up')
        col.prop(p, 'bend_side')
        if abs(p.bend_up) > 1e-6 or abs(p.bend_side) > 1e-6:
            if p.bend_style == 'ANGLE':
                col.prop(p, 'bend_round', slider=True)
                col.prop(p, 'bend_round_in', slider=True)
            col.prop(p, 'bend_pos', slider=True)
            col.prop(p, 'bend_axis')
        target.operator('mch.base_freeze', icon='FREEZE')
    _hint(layout, 'Draw: creates a NEW object', 'Alt + draw: cut it INTO the mesh below (Boolean),',
          '  bevel sides flipped (Top <-> Bottom)', 'Placed on the surface under the shape, else 3D cursor',
          'Leaving the tool (Esc / other tool / other tab)', '  applies only the shapes made in this session',
          'RMB: profiles | RMB x2: exit tool')


def draw_loft(layout, context):
    from . import loft_surface
    ob = loft_surface._active_loft(context)
    p = ob.mch_loft if ob is not None else context.scene.mch_loft
    row = layout.row(align=True)
    row.scale_y = 1.3
    row.operator('mch.loft_create', icon='SURFACE_DATA')
    row.operator('mch.sweep_create', icon='CURVE_PATH')
    _hint(layout, 'Loft: select 2+ curves (active = first)', 'Sweep: profile + path (active = path)')
    if ob is not None:
        box = _section(layout, ('LIVE: ' if p.live else '') + ob.name, 'SURFACE_DATA')
        err = ob.get('mch_loft_error')
        if err:
            box.label(text=err, icon='ERROR')
        if p.mode == 'LOFT':
            for i, e in enumerate(p.curves):
                r = box.row(align=True)
                r.prop(e, 'curve', text=str(i + 1))
                r.prop(e, 'reverse', text='', icon='ARROW_LEFTRIGHT')
                op = r.operator('mch.loft_move', text='', icon='TRIA_UP')
                op.index, op.direction = i, -1
                op = r.operator('mch.loft_move', text='', icon='TRIA_DOWN')
                op.index, op.direction = i, 1
        else:
            box.prop(p, 'profile')
            box.prop(p, 'path')
        target = box
    else:
        target = layout.box()
        target.label(text='Defaults for new surfaces')
    col = target.column(align=True)
    col.prop(p, 'samples')
    col.prop(p, 'segments')
    if p.mode == 'LOFT':
        col.prop(p, 'smoothness', slider=True)
        col.prop(p, 'auto_align')
        col.prop(p, 'twist')
        col.prop(p, 'close_loft')
    else:
        col.prop(p, 'sweep_scale')
        col.prop(p, 'sweep_twist')
    col.prop(p, 'thickness')
    col.prop(p, 'cap_ends')
    col.prop(p, 'flip_normals')
    if ob is not None:
        row = target.row(align=True)
        row.operator('mch.loft_rebuild', icon='FILE_REFRESH')
        row.operator('mch.loft_apply', icon='CHECKMARK')
    _hint(layout, 'NURBS-like interpolated mesh, not CAD NURBS patches')


def draw_zbrush(layout, context):
    from . import zbrush_bridge, lowpoly
    lowpoly.draw(layout, context)                    # 0.23.22 sculpt -> low poly base mesh
    s = context.scene.mch_zbrush
    row = layout.row(align=True)
    row.scale_y = 1.4
    row.operator('mch.export_mesh', text='Export Selected', icon='EXPORT').scope = 'SELECTED'   # no ZBrush link needed
    row.operator('mch.export_mesh', text='Export Visible', icon='HIDE_OFF').scope = 'VISIBLE'
    row = layout.row(align=True)
    row.scale_y = 1.4
    row.operator('mch.zbrush_send', icon='EXPORT')
    row.operator('mch.zbrush_import', icon='IMPORT')
    layout.operator('mch.zbrush_open_folder', icon='FILE_FOLDER')
    col = layout.column(align=True)
    col.prop(s, 'exchange_dir')
    col.prop(s, 'zbrush_exe')
    found = zbrush_bridge.zbrush_path(s)                # 0.24.194 found by itself
    row = col.row(align=True)
    row.operator('mch.zbrush_find', icon='VIEWZOOM')
    row.prop(s, 'launch', toggle=True)
    col.label(text=('ZBrush: ' + found) if found else 'ZBrush: not found (pick ZBrush.exe above)',
              icon='CHECKMARK' if found else 'ERROR')
    col.prop(s, 'scale')
    row = col.row(align=True)
    row.prop(s, 'forward_axis')
    row.prop(s, 'up_axis')
    col.prop(s, 'apply_modifiers')
    col.prop(s, 'split_ngons')
    col.prop(s, 'send_max_points')                      # 0.24.130 a lighter copy for ZBrush
    col.prop(s, 'keep_backup')
    col.prop(s, 'import_all')
    rows = zbrush_bridge.manifest_rows(s)
    if rows:
        box = _section(layout, 'Sent objects', 'OUTLINER')
        for name, fname, state in rows[:20]:
            box.label(text=f'{name}  [{state}]', icon='CHECKMARK' if state == 'CHANGED' else 'DOT')
    from . import goz_bridge                            # 0.24.195 GoZ (experimental), next to the OBJ bridge
    goz_bridge.draw(layout, context)
    _hint(layout, 'Above: OBJ bridge (files, by hand)',
          'Each object = its own OBJ (no auto Join)', 'ZBrush: Tool > Import, work,',
          'then Tool > Export to the SAME file', 'Back here: Import Back')


def draw_subd(layout, context):
    from . import subd_plane
    ob = subd_plane.active_subd(context)
    row = layout.row()
    row.scale_y = 1.4
    row.operator('mch.subd_plane_create', icon='MESH_PLANE')
    if ob is None:
        p = context.scene.mch_subd
        target = layout.box()
        target.label(text='Settings for the next plane')
        target.prop(p, 'size')
        act = context.active_object
        if act is not None and act.type == 'MESH':
            layout.operator('mch.subd_adopt', icon='MODIFIER')
    else:
        p = ob.mch_subd
        target = _section(layout, 'LIVE: ' + ob.name, 'MOD_SUBSURF')
    col = target.column(align=True)
    col.prop(p, 'simple_levels', slider=True)
    col.prop(p, 'cc_levels', slider=True)
    col = target.column(align=True)
    col.prop(p, 'thickness')
    col.prop(p, 'offset', slider=True)
    col.prop(p, 'even_thickness')
    col.prop(p, 'use_creases')
    box = _section(layout, 'Edge Crease (Ctrl + click an edge)', 'EDGESEL')
    box.prop(context.scene.mch_subd, 'crease_value', slider=True)
    if ob is not None:
        row = layout.row()
        row.scale_y = 1.3
        row.operator('mch.subd_apply_all', icon='CHECKMARK')
    _hint(layout, 'Drag a point: move it.  Drag an outline edge: a new face out of it (Shift: move the edge)',
          'Alt + click a point: remove it.  Ctrl + click an edge: crease on / off',
          'Bring a point onto another: it snaps and joins it (Ctrl while dragging: no snap)',
          'Simple and Catmull-Clark work together (two sliders)', 'Order: Simple -> Catmull-Clark -> Solidify')


def draw_primitive(layout, context):
    """0.14: the shapes are on the panel itself (no menu to open first):
    ghost placement on top, then Station Primitive, then the old live
    parametric primitives (folded)."""
    from . import primitive_tools as prim, primitive_place, station_primitive
    if station_primitive.active_station_primitive(context) is not None:
        station_primitive.draw(layout, context)
        primitive_place.draw(layout, context)
        return
    ob = prim.active_primitive(context)
    if ob is None:
        primitive_place.draw(layout, context)
    station_primitive.draw(layout, context)
    st = primitive_place.state(context)
    if ob is None and st is not None:
        layout.prop(st, 'show_live', icon='TRIA_DOWN' if st.show_live else 'TRIA_RIGHT', emboss=False)
        if not st.show_live:
            return
    p = ob.mch_primitive if ob is not None else context.scene.mch_primitive
    box = layout.box()
    box.label(text='LIVE PARAMETRIC PRIMITIVE', icon='GEOMETRY_NODES')
    if ob is not None:
        box.label(text='LIVE: ' + ob.name, icon='GEOMETRY_NODES')
        box.label(text='Change shape:')
        prim.draw_kind_grid(box, 'mch.primitive_switch', p.kind)
    else:
        box.label(text='New live primitive (editable later):')
        prim.draw_kind_grid(box, 'mch.primitive_create')
        box.label(text='Settings for new primitives')
    col = box.column(align=True)
    if p.kind == 'BOX':
        col.label(text='BOTTOM FACE')
        row=col.row(align=True);row.prop(p,'bottom_x');row.prop(p,'bottom_y')
        col.label(text='TOP FACE')
        row=col.row(align=True);row.prop(p,'top_x');row.prop(p,'top_y')
        col.prop(p,'height')
    elif p.kind in {'CYLINDER','CONE'}:
        col.prop(p,'height')
        col.prop(p,'radius_top')
        col.prop(p,'radius_bottom')
        col.prop(p,'segments')
    elif p.kind == 'SPHERE':
        col.prop(p,'radius');col.prop(p,'segments');col.prop(p,'rings')
    elif p.kind == 'CAPSULE':
        col.prop(p,'radius');col.prop(p,'length');col.prop(p,'segments');col.prop(p,'rings')
        if p.length < 2*p.radius:
            col.label(text='Min total length = 2 x radius', icon='INFO')
    if p.kind in {'BOX','CYLINDER','CONE'}:
        hole=box.box()
        hole.prop(p,'hole_enabled',text='Central Through Hole (Z)')
        if p.hole_enabled:
            hole.prop(p,'hole_radius')
            row=hole.row(align=True)
            row.prop(p,'hole_offset_x');row.prop(p,'hole_offset_y')
            hole.label(text='Use radius smaller than the solid cross-section',icon='INFO')
    edge=box.box()
    edge.label(text='EDGE FINISH',icon='MOD_BEVEL')
    edge.prop(p,'bevel_width')
    edge.prop(p,'bevel_segments')
    if ob is not None:
        row=layout.row();row.scale_y=1.3
        row.operator('mch.primitive_apply',text='APPLY TO MESH',icon='CHECKMARK')


def draw_plate(layout, context):
    from . import armor_plate
    armor_plate.draw(layout, context)


def draw_wrinkle(layout, context):
    from . import cloth_wrinkle
    cloth_wrinkle.draw(layout, context)


def draw_extract(layout, context):
    from . import face_extract
    face_extract.draw(layout, context)


def draw_molding(layout, context):
    from . import edge_molding
    edge_molding.draw(layout, context)


def draw_hollow(layout, context):
    from . import hollow_shell
    hollow_shell.draw(layout, context)


def draw_along(layout, context):
    from . import along_curve
    along_curve.draw(layout, context)


def draw_cable(layout, context):
    from . import cable
    cable.draw(layout, context)


def draw_hide(layout, context):
    from . import box_hide
    box_hide.draw(layout, context)


def draw_detail(layout, context):
    from . import plate_detail
    plate_detail.draw(layout, context, 'DETAIL')


def draw_detail2(layout, context):
    from . import plate_detail
    plate_detail.draw(layout, context, 'DETAIL2')


def draw_line_curve(layout, context):
    from . import curve_tube
    curve_tube.draw_line(layout, context)


def draw_detail3(layout, context):
    from . import plate_detail
    plate_detail.draw(layout, context, 'DETAIL3')


def draw_detail4(layout, context):
    from . import plate_detail
    plate_detail.draw(layout, context, 'DETAIL4')


def draw_face_pop(layout, context):
    from . import face_pop               # 0.24.179 Face Pop
    face_pop.draw(layout, context)


def draw_bbevel(layout, context):
    from . import bool_bevel             # 0.24.178 Boolean Bevel
    bool_bevel.draw(layout, context)


def draw_press(layout, context):
    from . import press_cut
    press_cut.draw(layout, context)


def draw_screw(layout, context):
    from . import screw_stamp
    screw_stamp.draw(layout, context)


def draw_cloth_drape(layout, context):
    from . import cloth_drape
    cloth_drape.draw(layout, context)


def draw_lasso_zone(layout, context):
    from . import zones
    zones.draw(layout, context)


def draw_wrinkle_lines(layout, context):
    from . import wrinkle_lines
    wrinkle_lines.draw(layout, context)


def draw_tube(layout, context):
    from . import curve_tube
    curve_tube.draw(layout, context)


def draw_concept_move(layout, context):
    from . import concept_move
    concept_move.draw(layout, context)


def draw_path_move(layout, context):
    from . import concept_move
    concept_move.draw_path(layout, context)


def draw_silhouette_move(layout, context):
    from . import concept_move
    concept_move.draw_path(layout, context, silhouette=True)


def draw_smart_move(layout, context):
    from . import smart_move
    smart_move.draw(layout, context)


def draw_perforate(layout, context):
    from . import perforate
    perforate.draw(layout, context)


def draw_surface_draw(layout, context):
    from . import surface_draw
    surface_draw.draw(layout, context, 'BAND')


def draw_geo_sculpt(layout, context):
    from . import geo_sculpt
    geo_sculpt.draw(layout, context)


def draw_greeble(layout, context):
    from . import greeble_line
    greeble_line.draw(layout, context)


def draw_scale_line(layout, context):
    from . import greeble_line
    greeble_line.draw(layout, context, 'CREATURE')


def draw_feather_line(layout, context):
    from . import greeble_line
    greeble_line.draw(layout, context, 'FEATHER')


def draw_fur(layout, context):
    from . import creature_fur
    creature_fur.draw(layout, context)


def draw_wing(layout, context):
    from . import insect_wing
    insect_wing.draw(layout, context)


def _module_drawer(name):
    def draw_it(layout, context):
        import importlib
        importlib.import_module('.' + name, __package__).draw(layout, context)
    return draw_it


def _muscle_drawer(tool):
    def draw_it(layout, context):
        from . import muscle_gen
        muscle_gen.draw(layout, context, tool)
    return draw_it


def draw_omass(layout, context):
    from . import organic_mass
    organic_mass.draw(layout, context)


def draw_membrane(layout, context):
    from . import creature_membrane
    creature_membrane.draw(layout, context)


def _print_drawer(name):
    def draw_it(layout, context):
        from . import print3d
        getattr(print3d, name)(layout, context)
    return draw_it


def _weather_drawer(kind):
    def draw_it(layout, context):
        from . import weathering
        weathering.draw(layout, context, kind)
    return draw_it


def draw_radial_sym(layout, context):
    from . import radial_sym
    radial_sym.draw(layout, context)


DRAWERS = {
    'GSCULPT': draw_geo_sculpt,
    'GREEBLE': draw_greeble,
    'CGREEBLE': draw_scale_line,
    'FGREEBLE': draw_feather_line,
    'FUR': draw_fur,
    'MEMBRANE': draw_membrane,
    'WING': draw_wing,
    'OMASS': draw_omass,
    'MHOLE': _module_drawer('mecha_holes'),
    'LARRAY': _module_drawer('line_array'),
    'SPRING': _module_drawer('spring_gen'),
    'TIREGEN': _module_drawer('tire_gen'),
    'CYLGEN': _module_drawer('actuator_gen'),
    'BOLT': _module_drawer('bolt_insert'),
    'WIRE': _module_drawer('wire_gen'),
    'JOINT': _module_drawer('joint_gen'),
    'TURBINE': _module_drawer('turbine_gen'),
    'ACUT': _module_drawer('array_cut'),
    'SDF': _module_drawer('sdf_builder'),
    'PLANAR': _module_drawer('clean_flat'),
    'ECLEAR': _module_drawer('edge_clear'),
    'MUSCLE': _muscle_drawer('MUSCLE'),
    'BODYKIT': _module_drawer('body_kit'),
    'RIG': _module_drawer('rigging'),            # 0.24.241
    'MMUSCLE': _muscle_drawer('MMUSCLE'),
    'WDIRT': _weather_drawer('DIRT'), 'WDUST': _weather_drawer('DUST'), 'WLEAF': _weather_drawer('LEAVES'),
    'WSNOW': _weather_drawer('SNOW'),
    'PMEASURE': _print_drawer('draw_measure'), 'PCUT': _print_drawer('draw_cut'),        # 0.24.164 3D Print
    'RSYM': draw_radial_sym,
    'SDRAW': draw_surface_draw,
    'PERF': draw_perforate,
    'CMOVE': draw_concept_move, 'CPATH': draw_path_move, 'SMOVE': draw_silhouette_move, 'SMART': draw_smart_move,
    'CUT': draw_cut, 'SPLIT': draw_split, 'BOOLEAN': draw_boolean, 'FUSE': draw_fuse,
    'MASK': draw_mask, 'DRAW': draw_draw, 'ARRAY': draw_array, 'EDIT': draw_edit,
    'LIBRARY': draw_library, 'REMESH': draw_remesh, 'POSE': draw_pose,
    'BASE': draw_base, 'MBASE': draw_base, 'MPLATE': draw_plate, 'LOFT': draw_loft, 'ZBRUSH': draw_zbrush, 'SUBD': draw_subd,
    'PRIMITIVE': draw_primitive, 'PLATE': draw_plate, 'WRINKLE': draw_wrinkle, 'CDRAPE': draw_cloth_drape, 'ZONE': draw_lasso_zone, 'WLINES': draw_wrinkle_lines, 'CBASE': draw_base,
    'CPLATE': draw_cplate, 'BELT': draw_belt, 'SPIKE': draw_spike,
    'SCALES': draw_scales, 'SBRUSH': draw_scale_brush, 'BRIDGE': draw_bridge, 'FLOWER': draw_flower, 'CAPE': draw_cape, 'SCAPE': draw_scarf_cape, 'HAIR': draw_hair, 'GARMENT': draw_clothing, 'HOOD': draw_hood, 'SCARF': draw_scarf, 'SCURVE': draw_surface_curve,
    'BBEVEL': draw_bbevel,
    'FPOP': draw_face_pop,
    'EXTRACT': draw_extract, 'MOLDING': draw_molding, 'HOLLOW': draw_hollow, 'ALONG': draw_along,
    'CABLE': draw_cable, 'TUBE': draw_tube, 'TUBE_SAME': draw_line_curve, 'DETAIL3': draw_detail3, 'DETAIL4': draw_detail4, 'HIDE': draw_hide, 'DETAIL': draw_detail, 'DETAIL2': draw_detail2, 'SCREW': draw_screw, 'PRESS': draw_press,
    # MIRROR, RADIAL, SURFACE: own sub-panels.
}
