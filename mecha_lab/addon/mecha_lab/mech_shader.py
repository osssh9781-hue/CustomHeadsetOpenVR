"""0.24.95 Mech Shader (user: "메카닉 쉐이더 프리셋 만들어 주라 - 플라스틱, 쇠, 페인트, 페인트 조금 까진 쇠, 위에 흙 묻은 거,
눈 묻은 거, 기스 난 거, 쇠 질감 여러 가지, 그리고 에미션, 기스 난 거에 녹슨 거 보이는 거 - 슬라이더로 조절 가능하게, 그리고
천, 러프니스 조정, 러프니스나 저런 맵 같은 거는 각자 프리셋 있어서 한 10개 정도, 내가 넘기면 바로바로 바뀌게"; then "프로시저럴
말고 너가 러프니스 맵이랑 베이스 맵 직접 만들어서 해 줘").

One material of layers, each a mask times a look, every pattern a texture MAP (``mech_maps/<slot>/<id>.png|jpg``,
seamless) put on the part with box projection (object space: no UVs needed).  The maps are photo textures (896 px,
the user's pack, made to tile and to fit the shader by ``tools_dev/import_photo_maps.py``; Base maps get height maps,
Rust maps coverage masks from it); the few the pack could not give are made by ``tools_dev/make_mech_maps.py``:

    base (colour x a Base map, metallic, roughness + a Roughness map)
    paint (coverage) - chipped at the edges (Edge Wear x a Chips map) and through the scratches (a Scratches map)
    rust (Rust colour map, its own mask map, in the crevices and in the scratches / chips: Rust in Scratches)
    dirt (in the crevices, a Dirt map), snow (on what faces up, a Snow map), emission (an Emission map, or the
    edges / panel lines / scratches), cloth (a Weave map + sheen)

Ten maps per slot; a step to the next map swaps one image in the material's nodes - it changes at once.  The material
presets (Steel, Chipped Paint, Rusty Scratches, Snowy Metal, Cloth Canvas ...) set every slider and map.  Edges and
crevices come from the mesh (``store_curvature``: the ``mch_curv`` attribute; Cycles adds the Bevel node's edges).
"""
from __future__ import annotations

import math
import os

import bpy
import numpy as np
from bpy.props import EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, PointerProperty, StringProperty

KEY = 'mch_mech'                    # the material's settings (PropertyGroup on bpy.types.Material)
CURV = 'mch_curv'
VERSION = 15                         # (the node tree's layout: an older one is made anew; 9: the lasso Zones' hubs,
#                                      10: a zone's own wear, 11: its boundary line in the bump, 12: Base Color HSV,
#                                      13: the shading Bevel, 14: a zone's paint covers the base texture, 15: the
#                                      Project Scale + Follow Object Scale)
# 0.24.95 (user: "메테리얼 탭에 베벨도 - 조금 베벨, 중간 베벨, 많이 베벨 프리셋 + 세부 조정 슬라이더") the edges rounded
# in the shading (Cycles' Bevel node into the normal - the mesh stays sharp): (id, label, radius m, samples)
BEVEL_PRESETS = (('OFF', 'Off', 0.0, 8), ('SMALL', 'Small', 0.004, 8), ('MEDIUM', 'Medium', 0.012, 8),
                 ('LARGE', 'Large', 0.03, 12))
MAP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mech_maps')

# slot -> (label, tiles per unit (x Map Scale), colour map (sRGB) or data, [(id, label)])
# 0.24.95 the user's sci-fi pack ("우리 기존 메테리얼 탭에 넣을 베이스 컬러랑 러프니스"): 20 materials, each a Base map
# (its colour taken out - the colour is the preset's - its detail and colour variation kept) and a Roughness map
SCIFI_MAPS = [('TITANIUM', 'Titanium Satin'), ('CERAKOTE', 'Gunmetal Cerakote'), ('IVORY', 'Ivory Ceramic'),
              ('NAVAL', 'Naval Blue Enamel'), ('OLIVE', 'Military Olive'), ('OXIDE', 'Oxide Red Paint'),
              ('YELLOW', 'Industrial Yellow'), ('ARCTIC', 'Arctic White'), ('TWILL', 'Carbon Twill'),
              ('FCARBON', 'Forged Carbon'), ('ARAMID', 'Aramid Weave'), ('ELASTOMER', 'Black Elastomer'),
              ('NICKEL', 'Nickel Alloy'), ('HEAT_TI', 'Heat Titanium'), ('OX_COPPER', 'Oxidized Copper'),
              ('THERMAL', 'Thermal Ceramic'), ('ABLATIVE', 'Ablative Composite'), ('MICROHEX', 'Microhex Composite'),
              ('CERMET', 'Titanium Cermet'), ('BIOMETAL', 'Alien Biometal')]
MAPS = {
    'base': ('Base', 1.5, True, [('FLAT', 'Flat'), ('MOTTLED', 'Mottled'), ('BRUSHED', 'Brushed'),
                                 ('CAST', 'Cast / Pitted'), ('FORGED', 'Forged'), ('HEAT', 'Heat Tint'),
                                 ('PATINA', 'Patina'), ('PEEL', 'Peeling Paint'), ('CARBON', 'Carbon Fibre'),
                                 ('CAMO', 'Camo')] + SCIFI_MAPS),
    'rough': ('Roughness', 1.5, False, [('CLEAN', 'Clean'), ('FINE', 'Fine Noise'), ('SMUDGE', 'Smudges'),
                                        ('FINGER', 'Fingerprints'), ('BRUSHED', 'Brushed'), ('PATCHY', 'Patchy'),
                                        ('GRUNGE', 'Grunge'), ('WATER', 'Water Spots'), ('STREAKS', 'Rain Streaks'),
                                        ('WORN', 'Worn Polish')] + SCIFI_MAPS),
    'chip': ('Chips', 1.5, False, [('SOFT', 'Soft Wear'), ('FLAKES', 'Flakes'), ('BIG', 'Big Chips'),
                                   ('DOTS', 'Dots'), ('CRACKED', 'Cracked'), ('PEEL', 'Peeling'),
                                   ('SCUFF', 'Scuffs'), ('GRAIN', 'Fine Grain'), ('BLOTCH', 'Blotches'),
                                   ('EDGE', 'Edges Only')]),
    'scratch': ('Scratches', 0.9, False, [('FINE', 'Fine'), ('LONG', 'Long Lines'), ('CROSS', 'Cross Hatch'),
                                          ('RANDOM', 'Random'), ('DEEP', 'Deep Gouges'), ('SWIRL', 'Swirls'),
                                          ('SCUFFED', 'Scuffed'), ('VERTICAL', 'Vertical'), ('CLAW', 'Claw Marks'),
                                          ('MICRO', 'Micro')]),
    'rust': ('Rust', 1.5, True, [('SPOTS', 'Spots'), ('PATCHES', 'Patches'), ('STREAKS', 'Run Streaks'),
                                 ('PITTED', 'Pitted'), ('FLAKY', 'Flaky'), ('HEAVY', 'Heavy'), ('EDGES', 'At Edges'),
                                 ('BLOOM', 'Bloom'), ('FINE', 'Fine Dust'), ('WATERLINE', 'Water Line')]),
    'dirt': ('Dirt', 1.2, False, [('DUST', 'Dust'), ('MUD', 'Mud'), ('SPLASH', 'Splashes'), ('GRIME', 'Grime'),
                                  ('STREAKS', 'Drips'), ('SOOT', 'Soot'), ('OIL', 'Oil Stains'), ('SAND', 'Sand'),
                                  ('CAKED', 'Caked'), ('SMEAR', 'Smears')]),
    'snow': ('Snow', 1.0, False, [('POWDER', 'Powder'), ('PATCHY', 'Patchy'), ('FROST', 'Frost'),
                                  ('DRIFT', 'Drifts'), ('CRUST', 'Crust'), ('SLUSH', 'Slush'), ('FLAKES', 'Flakes'),
                                  ('HEAVY', 'Heavy'), ('ICE', 'Ice'), ('WIND', 'Wind Blown')]),
    'emit': ('Emission', 1.5, False, [('FULL', 'Whole'), ('EDGES', 'Edges'), ('CREVICES', 'Panel Lines'),
                                      ('SCRATCH', 'Scratches'), ('STRIPES', 'Stripes'), ('GRID', 'Grid Lines'),
                                      ('CIRCUIT', 'Circuit'), ('DOTS', 'Dots'), ('HEX', 'Hex Grid'),
                                      ('CRACKS', 'Glowing Cracks')]),
    'weave': ('Weave', 2.0, False, [('CANVAS', 'Canvas'), ('DENIM', 'Denim'), ('NYLON', 'Nylon'),
                                    ('RIPSTOP', 'Ripstop'), ('WOOL', 'Wool'), ('FELT', 'Felt'),
                                    ('QUILT', 'Quilted'), ('LEATHER', 'Leather'), ('KNIT', 'Knit'),
                                    ('MESH', 'Mesh Net'), ('BURLAP', 'Burlap')]),   # (0.24.95 the user's photo)
}
MAP_KEYS = tuple(MAPS)
# what each emission map glows on: (constant, edges, crevices, scratches, its own image)
# maps the material always uses (not stepped): dust on what faces up, grime streaks down the walls, a broad colour
# variation - (slot, map, tiles per unit)
FIXED = {'dust': ('dirt', 'DUST', 1.0), 'streak': ('dirt', 'STREAKS', 1.0), 'vary': ('rough', 'PATCHY', 0.35)}
EMIT_SOURCE = {'FULL': (1, 0, 0, 0, 0), 'EDGES': (0, 1, 0, 0, 0), 'CREVICES': (0, 0, 1, 0, 0),
               'SCRATCH': (0, 0, 0, 1, 0)}

# ---- material presets: every slider + the maps
BASE = dict(base_color=(0.77, 0.78, 0.78), base_hue=0.0, base_sat=1.0, base_val=1.0, metallic=1.0, roughness=0.35, rough_amount=0.35, paint=0.0,
            paint_color=(0.55, 0.06, 0.04), paint_rough=0.45, edge_wear=0.0, scratches=0.0, rust=0.0,
            rust_scratch=0.0, rust_color=(1.0, 1.0, 1.0), dirt=0.0, dirt_color=(0.16, 0.12, 0.08), snow=0.0,
            emission=0.0, emit_color=(0.1, 0.7, 1.0), cloth=0.0, bump=1.0, coat=0.0, ao=0.5,
            h_base=0.3, h_scratch=0.6, h_chip=0.5, h_rust=0.6, h_dirt=0.4, h_snow=0.7, h_weave=0.7,
            aniso=0.0, dust=0.0, streaks=0.0, variation=0.3, primer=0.0, primer_color=(0.52, 0.52, 0.5),
            paint_pattern=0.35, dirt_low=0.0, map_scale=1.0, glass=0.0, ior=1.5, alpha=1.0, snow_soft=0.25,
            dirt_top=0.0,
            # 0.24.95 edge wear options (user: "엣지 까지는 옵션은 좀 더 편하게 많이 - 엣지 텍스처랑 색깔, 까지는 마스크,
            # 러프니스"): the defaults are the old fixed values, so every material looks as before
            chip_follow=0.65, chip_reach=0.0, chip_soft=0.04, chip_breakup=0.0, chip_scale=1.0,
            edge_mat=0.0, edge_color=(0.75, 0.75, 0.76), edge_metal=1.0, edge_rough=0.3, edge_polish=1.0,
            edge_map='FLAT',
            # 0.24.95 (user: "스크래치 색깔 조절도 넣어 주라"): the scratches' own colour, Tint 0 = as before (the metal
            # underneath, a little brighter)
            scratch_color=(0.85, 0.85, 0.86), scratch_tint=0.0,
            dust_color=(0.6, 0.57, 0.52),        # (0.24.95 user: "더스트 색깔 조정도" - the old fixed dust colour)
            base_map='MOTTLED', rough_map='SMUDGE', chip_map='FLAKES', scratch_map='FINE', rust_map='PATCHES',
            dirt_map='GRIME', snow_map='POWDER', emit_map='EDGES', weave_map='CANVAS')


def _lin(c):
    """A colour picked on screen (sRGB) as the scene-linear value Blender's colour properties hold."""
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


BASE = {k: (_lin(v) if k.endswith('color') else v) for k, v in BASE.items()}


def _m(**kw):
    d = dict(BASE)
    d.update({k: (_lin(v) if k.endswith('color') else v) for k, v in kw.items()})
    return d


PRESETS = [
    ('PLASTIC', 'Glossy Plastic', _m(coat=0.3, h_base=0.15, variation=0.1, base_color=(0.85, 0.85, 0.82), metallic=0.0,
                                     roughness=0.25, rough_amount=0.15, base_map='FLAT', rough_map='FINE')),
    ('PLASTIC_MATTE', 'Matte Plastic', _m(h_base=0.3, base_color=(0.12, 0.13, 0.14), metallic=0.0, roughness=0.6,
                                          rough_amount=0.25, base_map='FLAT', rough_map='GRUNGE')),
    ('RUBBER', 'Rubber', _m(h_base=0.4, base_color=(0.04, 0.04, 0.045), metallic=0.0, roughness=0.85, rough_amount=0.2,
                            base_map='FLAT', rough_map='FINE')),
    ('STEEL', 'Steel', _m(variation=0.12, h_base=0.25, base_color=(0.77, 0.78, 0.78), roughness=0.3, base_map='MOTTLED',
                          rough_map='SMUDGE')),
    ('BRUSHED', 'Brushed Aluminium', _m(variation=0.12, h_base=0.1, aniso=0.75, base_color=(0.91, 0.92, 0.92),
                                        roughness=0.3, rough_amount=0.45, base_map='BRUSHED', rough_map='BRUSHED')),
    ('GUNMETAL', 'Gunmetal', _m(variation=0.15, h_base=0.2, coat=0.15, base_color=(0.42, 0.43, 0.45), roughness=0.38,
                                base_map='MOTTLED', rough_map='FINGER')),
    ('CAST', 'Cast Iron', _m(h_base=0.6, bump=1.2, dust=0.25, base_color=(0.45, 0.45, 0.46), roughness=0.7,
                             rough_amount=0.45, base_map='CAST', rough_map='GRUNGE')),
    ('FORGED', 'Forged Steel', _m(variation=0.15, h_base=0.6, bump=1.0, base_color=(0.7, 0.7, 0.71), roughness=0.4,
                                  base_map='FORGED', rough_map='WORN')),
    ('HEAT', 'Exhaust Metal', _m(h_base=0.2, streaks=0.3, base_color=(0.8, 0.78, 0.75), roughness=0.35, base_map='HEAT',
                                 rough_map='SMUDGE')),
    ('BRASS', 'Brass', _m(h_base=0.3, base_color=(0.96, 0.88, 0.62), roughness=0.3, base_map='MOTTLED',
                          rough_map='SMUDGE')),
    ('COPPER', 'Copper Patina', _m(h_base=0.6, base_color=(0.62, 0.36, 0.25), roughness=0.4, base_map='PATINA',
                                   rough_map='PATCHY')),
    ('CARBON', 'Carbon Fibre', _m(map_scale=2.0, coat=1.0, h_base=0.3, base_color=(0.1, 0.1, 0.11), metallic=0.0,
                                  roughness=0.25, base_map='CARBON', rough_map='CLEAN')),
    ('PAINTED', 'Painted Metal', _m(coat=0.35, h_base=0.25, paint=1.0, paint_color=(0.62, 0.62, 0.6), paint_rough=0.42,
                                    base_map='FLAT', rough_map='FINE')),
    ('CAMO', 'Camo Paint', _m(paint_pattern=1.0, primer=0.3, h_base=0.2, paint=1.0, paint_color=(0.36, 0.4, 0.26),
                              paint_rough=0.6, base_map='CAMO', rough_map='GRUNGE', edge_wear=0.15)),
    ('CHIPPED', 'Chipped Paint', _m(primer=0.5, coat=0.2, h_chip=0.7, paint=1.0, paint_color=(0.75, 0.55, 0.08),
                                    edge_wear=0.35, chip_map='FLAKES', scratches=0.15)),
    ('SCRATCHED', 'Scratched Metal', _m(h_scratch=0.7, roughness=0.32, scratches=0.6, scratch_map='RANDOM',
                                        rough_map='SMUDGE')),
    ('RUSTY', 'Rusty Scratches', _m(primer=0.4, primer_color=(0.45, 0.18, 0.1), h_rust=0.7, paint=1.0,
                                    paint_color=(0.2, 0.28, 0.2), edge_wear=0.25, scratches=0.55, rust=0.15,
                                    rust_scratch=0.85, scratch_map='FINE', rust_map='SPOTS')),
    ('RUSTED', 'Rusted Steel', _m(h_rust=0.9, bump=1.3, base_color=(0.5, 0.5, 0.5), roughness=0.6, rust=0.7,
                                  rust_map='HEAVY', dirt=0.3, streaks=0.5)),
    ('DIRTY', 'Dirty Metal', _m(dirt_top=0.2, dirt_low=0.3, h_dirt=0.5, roughness=0.45, dirt=0.55, dirt_map='GRIME',
                                scratches=0.2, streaks=0.45, dust=0.35)),
    ('MUDDY', 'Muddy Paint', _m(dirt_top=0.35, dirt_low=0.85, h_dirt=0.9, bump=1.2, dust=0.25, paint=1.0,
                                paint_color=(0.35, 0.38, 0.28), edge_wear=0.2, dirt=0.5, dirt_map='MUD')),
    ('SNOWY', 'Snowy Metal', _m(snow_soft=0.3, h_snow=0.9, paint=1.0, paint_color=(0.18, 0.2, 0.24), edge_wear=0.15,
                                snow=0.45, snow_map='PATCHY')),
    ('BATTLE', 'Battle Worn', _m(primer=0.6, primer_color=(0.45, 0.18, 0.1), dirt_low=0.45, bump=1.2, paint=1.0,
                                 paint_color=(0.42, 0.45, 0.4), edge_wear=0.4, scratches=0.45, rust=0.25,
                                 rust_scratch=0.6, dirt=0.4, chip_map='BIG', streaks=0.35, dust=0.25)),
    ('EMISSIVE', 'Emissive Panel', _m(coat=0.2, paint=1.0, paint_color=(0.08, 0.09, 0.1), emission=6.0,
                                      emit_color=(0.1, 0.75, 1.0), emit_map='CREVICES')),
    ('CIRCUIT', 'Glowing Circuit', _m(map_scale=0.5, coat=0.3, paint=1.0, paint_color=(0.05, 0.06, 0.07), emission=5.0,
                                      emit_color=(0.2, 1.0, 0.4), emit_map='CIRCUIT')),
    ('GLOW_SCRATCH', 'Glowing Scratches', _m(paint=1.0, paint_color=(0.1, 0.1, 0.11), scratches=0.5, emission=8.0,
                                             emit_color=(1.0, 0.35, 0.05), emit_map='SCRATCH')),
    ('GLASS', 'Clear Glass', _m(base_color=(0.97, 0.98, 0.98), metallic=0.0, roughness=0.02, rough_amount=0.05,
                                glass=1.0, ior=1.5, h_base=0.0, variation=0.0, base_map='FLAT', rough_map='CLEAN')),
    ('GLASS_FROSTED', 'Frosted Glass', _m(base_color=(0.95, 0.96, 0.97), metallic=0.0, roughness=0.35, rough_amount=0.3,
                                          glass=1.0, ior=1.5, h_base=0.1, variation=0.0, base_map='FLAT',
                                          rough_map='FINE')),
    ('VISOR', 'Tinted Visor', _m(base_color=(0.3, 0.55, 0.7), metallic=0.0, roughness=0.04, rough_amount=0.1, glass=1.0,
                                 ior=1.52, coat=1.0, h_base=0.0, variation=0.0, base_map='FLAT', rough_map='FINGER')),
    ('HOLO', 'Hologram', _m(base_color=(0.1, 0.3, 0.4), metallic=0.0, roughness=0.2, alpha=0.35, emission=3.0,
                            emit_color=(0.2, 0.85, 1.0), emit_map='GRID', h_base=0.0, variation=0.0, base_map='FLAT')),
    ('CLOTH', 'Cloth Canvas', _m(h_weave=0.9, base_color=(0.36, 0.33, 0.24), metallic=0.0, roughness=0.8,
                                 rough_amount=0.2, cloth=1.0, base_map='FLAT', weave_map='CANVAS')),
    ('CLOTH_DENIM', 'Cloth Denim', _m(h_weave=0.9, base_color=(0.12, 0.17, 0.3), metallic=0.0, roughness=0.75,
                                      cloth=1.0, base_map='MOTTLED', weave_map='DENIM')),
    ('CLOTH_NYLON', 'Cloth Nylon', _m(h_weave=0.7, base_color=(0.08, 0.09, 0.1), metallic=0.0, roughness=0.55,
                                      cloth=1.0, base_map='FLAT', weave_map='RIPSTOP')),
    ('CLOTH_PADDED', 'Cloth Padded', _m(h_weave=1.0, bump=1.5, base_color=(0.25, 0.28, 0.2), metallic=0.0,
                                        roughness=0.75, cloth=1.0, base_map='FLAT', weave_map='QUILT', dirt=0.25,
                                        dirt_map='DUST')),
    # 0.24.95 (user: "옷 패턴에 이거도 넣어 줘" - a coarse burlap weave photo): the Burlap weave map
    ('CLOTH_BURLAP', 'Cloth Burlap', _m(map_scale=0.5, h_weave=1.0, bump=1.3, base_color=(0.55, 0.46, 0.32),
                                        metallic=0.0, roughness=0.88, rough_amount=0.15, cloth=1.0, base_map='MOTTLED',
                                        weave_map='BURLAP', variation=0.4)),        # (a coarse weave: Map Scale 0.5)
    ('LEATHER', 'Leather', _m(h_weave=0.8, base_color=(0.22, 0.12, 0.07), metallic=0.0, roughness=0.55, cloth=0.6,
                              base_map='MOTTLED', weave_map='LEATHER')),
] + [
    # 0.24.95 the user's sci-fi pack: each on its own Base + Roughness map; the colour and roughness are the maps'
    # own means (``tools_dev/import_photo_maps.py --scifi`` prints them), Roughness Map 1 = the map's contrast as made.
    # Coatings are a Paint over metal (Paint Pattern 1: the map shows in the paint; edge wear shows the metal)
    (k, n, _m(**dict(dict(base_map=k, rough_map=k, rough_amount=1.0, variation=0.12), **kw))) for k, n, kw in (
        ('TITANIUM', 'Titanium Satin', dict(base_color=(0.54, 0.538, 0.537), roughness=0.52, h_base=0.2)),
        ('CERAKOTE', 'Gunmetal Cerakote', dict(paint=1.0, paint_pattern=1.0, paint_color=(0.33, 0.332, 0.337),
                                               paint_rough=0.48, coat=0.1, h_base=0.3)),
        ('IVORY', 'Ivory Ceramic', dict(paint=1.0, paint_pattern=1.0, paint_color=(0.908, 0.869, 0.801),
                                        paint_rough=0.6, coat=0.2, h_base=0.2)),
        ('NAVAL', 'Naval Blue Enamel', dict(paint=1.0, paint_pattern=1.0, paint_color=(0.287, 0.407, 0.548),
                                            paint_rough=0.46, coat=0.3, h_base=0.25)),
        ('OLIVE', 'Military Olive', dict(paint=1.0, paint_pattern=1.0, paint_color=(0.364, 0.366, 0.245),
                                         paint_rough=0.51, coat=0.1, h_base=0.25)),
        ('OXIDE', 'Oxide Red Paint', dict(paint=1.0, paint_pattern=1.0, paint_color=(0.663, 0.237, 0.186),
                                          paint_rough=0.5, coat=0.2, h_base=0.25)),
        ('YELLOW', 'Industrial Yellow', dict(paint=1.0, paint_pattern=1.0, paint_color=(0.843, 0.64, 0.192),
                                             paint_rough=0.56, coat=0.2, h_base=0.25)),
        ('ARCTIC', 'Arctic White', dict(paint=1.0, paint_pattern=1.0, paint_color=(0.841, 0.836, 0.82),
                                        paint_rough=0.59, coat=0.2, h_base=0.2)),
        ('TWILL', 'Carbon Twill', dict(base_color=(0.244, 0.242, 0.235), metallic=0.0, roughness=0.36, coat=0.6,
                                       h_base=0.4)),
        ('FCARBON', 'Forged Carbon', dict(base_color=(0.255, 0.255, 0.253), metallic=0.0, roughness=0.32, coat=0.8,
                                          h_base=0.2)),
        ('ARAMID', 'Aramid Weave', dict(base_color=(0.734, 0.599, 0.342), metallic=0.0, roughness=0.52, coat=0.2,
                                        h_base=0.5)),
        ('ELASTOMER', 'Black Elastomer', dict(base_color=(0.215, 0.216, 0.218), metallic=0.0, roughness=0.5,
                                              h_base=0.4)),
        ('NICKEL', 'Nickel Alloy', dict(base_color=(0.642, 0.607, 0.564), roughness=0.47, h_base=0.2)),
        ('HEAT_TI', 'Heat Titanium', dict(base_color=(0.447, 0.416, 0.422), roughness=0.47, h_base=0.15)),
        ('OX_COPPER', 'Oxidized Copper', dict(base_color=(0.687, 0.417, 0.286), roughness=0.42, h_base=0.3)),
        ('THERMAL', 'Thermal Ceramic', dict(base_color=(0.359, 0.358, 0.358), metallic=0.0, roughness=0.53,
                                            h_base=0.5)),
        ('ABLATIVE', 'Ablative Composite', dict(base_color=(0.435, 0.34, 0.269), metallic=0.0, roughness=0.48,
                                                h_base=0.5)),
        ('MICROHEX', 'Microhex Composite', dict(base_color=(0.314, 0.315, 0.316), metallic=0.0, roughness=0.43,
                                                coat=0.2, h_base=0.4)),
        ('CERMET', 'Titanium Cermet', dict(base_color=(0.619, 0.612, 0.599), metallic=0.3, roughness=0.58,
                                           h_base=0.4)),
        ('BIOMETAL', 'Alien Biometal', dict(base_color=(0.374, 0.383, 0.311), roughness=0.37, h_base=0.5)))
]
PRESET_IDS = tuple(p[0] for p in PRESETS)

# 0.24.95 Edge Wear presets: only the edge wear's own settings (the mask, what shows at the chips, the primer, its
# depth) - put on top of any material.  'PRESET' gives back the material preset's own.
WEAR_KEYS = ('edge_wear', 'chip_map', 'chip_follow', 'chip_reach', 'chip_soft', 'chip_breakup', 'chip_scale',
             'edge_mat', 'edge_color', 'edge_metal', 'edge_rough', 'edge_map', 'edge_polish', 'primer',
             'primer_color', 'h_chip')
_W0 = dict(edge_wear=0.3, chip_map='FLAKES', chip_follow=0.65, chip_reach=0.0, chip_soft=0.04, chip_breakup=0.0,
           chip_scale=1.0, edge_mat=0.0, edge_color=(0.75, 0.75, 0.76), edge_metal=1.0, edge_rough=0.3,
           edge_map='FLAT', edge_polish=1.0, primer=0.0, primer_color=(0.52, 0.52, 0.5), h_chip=0.5)


def _w(**kw):
    d = dict(_W0)
    d.update(kw)
    return {k: (_lin(v) if k.endswith('color') else v) for k, v in d.items()}


WEAR_PRESETS = [
    ('NONE', 'No Wear', _w(edge_wear=0.0, h_chip=0.0)),
    ('SCUFF', 'Light Scuffs', _w(edge_wear=0.15, chip_map='SCUFF', chip_follow=0.8, chip_soft=0.12, h_chip=0.2,
                                 edge_polish=1.5)),
    ('RUBBED', 'Rubbed Edges', _w(edge_wear=0.3, chip_map='SOFT', chip_follow=0.95, chip_soft=0.3, edge_polish=2.0,
                                  h_chip=0.1)),
    ('POLISHED', 'Polished Bare Edges', _w(edge_wear=0.35, chip_map='SOFT', chip_follow=0.9, chip_soft=0.15,
                                           edge_mat=1.0, edge_color=(0.9, 0.9, 0.9), edge_rough=0.15,
                                           edge_map='BRUSHED', edge_polish=2.0, h_chip=0.3)),
    ('CHIPPED', 'Chipped Paint', _w(edge_wear=0.35, chip_map='FLAKES', primer=0.5, h_chip=0.7)),
    ('FLAKES', 'Paint Flakes', _w(edge_wear=0.4, chip_map='FLAKES', chip_follow=0.55, chip_soft=0.015,
                                  chip_breakup=0.5, h_chip=0.8)),
    ('HEAVY', 'Heavy Chips', _w(edge_wear=0.55, chip_map='BIG', chip_reach=0.5, chip_breakup=0.3, primer=0.3,
                                h_chip=0.9)),
    ('BATTLE', 'Battle Damage', _w(edge_wear=0.5, chip_map='BIG', chip_reach=0.35, chip_breakup=0.6, primer=0.6,
                                   primer_color=(0.45, 0.18, 0.1), edge_mat=0.6, edge_color=(0.45, 0.45, 0.47),
                                   edge_rough=0.45, edge_map='CAST', h_chip=0.9)),
    ('PRIMER_GREY', 'Grey Primer Showing', _w(edge_wear=0.3, primer=0.8, primer_color=(0.55, 0.55, 0.53))),
    ('PRIMER_RED', 'Red Oxide Primer', _w(edge_wear=0.3, primer=0.8, primer_color=(0.45, 0.18, 0.1))),
    ('PRIMER_ZINC', 'Zinc Chromate Primer', _w(edge_wear=0.3, primer=0.8, primer_color=(0.6, 0.62, 0.28))),
    ('PEELING', 'Peeling Paint', _w(edge_wear=0.45, chip_map='PEEL', chip_follow=0.35, chip_soft=0.02, h_chip=0.8)),
    ('CRACKED', 'Cracked Paint', _w(edge_wear=0.35, chip_map='CRACKED', chip_follow=0.3, chip_soft=0.02,
                                    h_chip=0.6)),
    ('DOTS', 'Pitted Dots', _w(edge_wear=0.3, chip_map='DOTS', chip_follow=0.5, chip_scale=1.5)),
    ('BLOTCH', 'Blotchy Wear', _w(edge_wear=0.35, chip_map='BLOTCH', chip_follow=0.45, chip_soft=0.1)),
    ('SANDBLAST', 'Sand Blasted', _w(edge_wear=0.35, chip_map='GRAIN', chip_soft=0.2, chip_scale=2.0, edge_mat=1.0,
                                     edge_color=(0.62, 0.62, 0.6), edge_rough=0.7, edge_map='CAST',
                                     edge_polish=0.0)),
    ('BRASS', 'Brass Underneath', _w(edge_wear=0.35, edge_mat=1.0, edge_color=(0.96, 0.88, 0.62), edge_rough=0.3,
                                     edge_map='MOTTLED')),
    ('COPPER', 'Copper Underneath', _w(edge_wear=0.35, edge_mat=1.0, edge_color=(0.88, 0.58, 0.44),
                                       edge_rough=0.35, edge_map='MOTTLED')),
    ('DARK_STEEL', 'Dark Steel Underneath', _w(edge_wear=0.35, edge_mat=1.0, edge_color=(0.45, 0.46, 0.48),
                                               edge_rough=0.4, edge_map='FORGED')),
    ('ALUMINIUM', 'Bright Aluminium Edges', _w(edge_wear=0.3, chip_map='SCUFF', edge_mat=1.0,
                                               edge_color=(0.91, 0.92, 0.92), edge_rough=0.25, edge_map='BRUSHED',
                                               edge_polish=1.5)),
    ('HEAT', 'Heat-Tinted Edges', _w(edge_wear=0.35, edge_mat=1.0, edge_color=(0.8, 0.7, 0.6), edge_rough=0.35,
                                     edge_map='HEAT')),
    ('RUSTY', 'Rusty Edges', _w(edge_wear=0.35, chip_breakup=0.5, edge_mat=1.0, edge_color=(0.45, 0.22, 0.1),
                                edge_metal=0.0, edge_rough=0.85, edge_map='CAST', h_chip=0.6)),
    ('PLASTIC', 'Plastic Stress Whitening', _w(edge_wear=0.25, chip_map='SOFT', chip_follow=0.95, chip_soft=0.25,
                                               edge_mat=1.0, edge_color=(0.8, 0.8, 0.78), edge_metal=0.0,
                                               edge_rough=0.6, edge_polish=0.0, h_chip=0.0)),
    ('CARBON', 'Carbon Showing', _w(edge_wear=0.3, edge_mat=1.0, edge_color=(0.12, 0.12, 0.13), edge_metal=0.0,
                                    edge_rough=0.3, edge_map='CARBON')),
]
WEAR_ITEMS = [('PRESET', 'As the Material Preset', 'The edge wear the material preset has')] + \
    [(k, n, n) for k, n, _s in WEAR_PRESETS]
SLIDERS = tuple(k for k in BASE if not k.endswith('_map'))
MAP_PROPS = {k: k + '_map' for k in MAP_KEYS}
_SYNCING = [False]


def map_path(slot, ident):
    """The file of map ``ident`` of ``slot`` (.png or .jpg) - None when missing."""
    for ext in ('.png', '.jpg'):
        p = os.path.join(MAP_DIR, slot, ident + ext)
        if os.path.isfile(p):
            return p
    return None


def map_image(slot, ident, mask=False, data=False):
    """The map as a Blender image (loaded once, shared), colour space set: data maps Non-Color."""
    p = map_path(slot, ident + ('_mask' if mask else ''))
    if p is None:
        return None
    img = bpy.data.images.load(p, check_existing=True)
    want = 'sRGB' if (MAPS[slot][2] and not mask and not data) else 'Non-Color'
    try:
        if img.colorspace_settings.name != want:
            img.colorspace_settings.name = want
    except TypeError:
        pass
    return img


# -----------------------------------------------------------------------------
# a tiny node graph builder
# -----------------------------------------------------------------------------

class Builder:
    def __init__(self, nt, origin=(0.0, 0.0)):
        self.nt = nt
        self.n = 0
        self.ox, self.oy = origin                    # (0.24.95 over the user's material: ours right of theirs)

    def node(self, kind, name=None):
        nd = self.nt.nodes.new(kind)
        nd.location = (self.ox + 200 * (self.n % 12), self.oy - 160 * (self.n // 12))
        self.n += 1
        if name:
            nd.name = nd.label = name
        return nd

    def link(self, out, inp):
        self.nt.links.new(out, inp)

    def put(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.link(v, sock)
        elif v is not None:
            sock.default_value = v

    def math(self, op, a, b=None, clamp=False):
        nd = self.node('ShaderNodeMath')
        nd.operation = op
        nd.use_clamp = clamp
        self.put(nd.inputs[0], a)
        if b is not None:
            self.put(nd.inputs[1], b)
        return nd.outputs[0]

    def vmath(self, op, a, b=None, fac=None):
        nd = self.node('ShaderNodeVectorMath')
        nd.operation = op
        self.put(nd.inputs[0], a)
        if b is not None:
            self.put(nd.inputs[1], b)
        if fac is not None:
            self.put(nd.inputs['Scale'], fac)
        if op in {'DOT_PRODUCT', 'LENGTH', 'DISTANCE'}:
            return nd.outputs['Value']
        return nd.outputs['Vector']

    def _mix(self, kind, fac, a, b, blend='MIX'):
        nd = self.node('ShaderNodeMix')
        nd.data_type = kind
        nd.clamp_factor = True
        if kind == 'RGBA':
            nd.blend_type = blend
        sock = {s.identifier: s for s in nd.inputs}
        suffix = 'Float' if kind == 'FLOAT' else 'Color'
        self.put(sock['Factor_Float'], fac)
        self.put(sock['A_' + suffix], a)
        self.put(sock['B_' + suffix], b)
        return next(s for s in nd.outputs if s.identifier == 'Result_' + suffix)

    def mixf(self, fac, a, b):
        return self._mix('FLOAT', fac, a, b)

    def mixc(self, fac, a, b, blend='MIX'):
        return self._mix('RGBA', fac, a, b, blend)

    def maprange(self, v, lo, hi, to_lo=0.0, to_hi=1.0):
        nd = self.node('ShaderNodeMapRange')
        nd.clamp = True
        self.put(nd.inputs['Value'], v)
        self.put(nd.inputs[1], lo)
        self.put(nd.inputs[2], hi)
        self.put(nd.inputs[3], to_lo)
        self.put(nd.inputs[4], to_hi)
        return nd.outputs['Result']

    def value(self, name, v=0.0):
        nd = self.node('ShaderNodeValue', 'mch:' + name)
        nd.outputs[0].default_value = v
        return nd.outputs[0]

    def rgb(self, name, c=(1.0, 1.0, 1.0)):
        nd = self.node('ShaderNodeRGB', 'mch:' + name)
        nd.outputs[0].default_value = (*c, 1.0)
        return nd.outputs[0]

    def image(self, name, vector):
        """A box-projected map (its image is set by ``sync``)."""
        nd = self.node('ShaderNodeTexImage', 'mch:img:' + name)
        nd.projection = 'BOX'
        nd.projection_blend = 0.3
        nd.extension = 'REPEAT'
        nd.interpolation = 'Linear'
        self.link(vector, nd.inputs['Vector'])
        return nd

    def threshold_s(self, v, amount, soft):
        """``threshold`` with the softness a socket (a slider)."""
        v = self.math('MULTIPLY', v, self.math('SUBTRACT', 1.0 - 1e-3, soft), clamp=True)
        top = self.math('SUBTRACT', 1.0, amount)
        return self.maprange(v, self.math('SUBTRACT', top, soft), top)

    def threshold(self, v, amount, soft):
        """Nothing (amount 0) .. everything (amount 1): ``v`` (0..1) cut at 1 - amount, ``soft`` wide.  ``v`` is
        squeezed under 1 - soft first, so amount 0 really is none."""
        v = self.math('MULTIPLY', v, 1.0 - soft - 1e-3, clamp=True)
        top = self.math('SUBTRACT', 1.0, amount)
        return self.maprange(v, self.math('SUBTRACT', top, soft), top)


def scaled_object(b, tc):
    """0.24.95 (user: "매번 오브젝트마다 스케일 지정하는 게 좀 그런데 - 오브젝트 스케일 쓰면 가능할 것 같은데") the
    Object coordinates x the object's own scale on each axis (Follow Object Scale, on): a part scaled up shows its maps
    as big as one not scaled - the maps' size the same over the whole project; they still stick to the part when it
    moves / turns.  ``mch:obj_scale`` 0: the plain Object coordinates (as before)."""
    comb = b.node('ShaderNodeCombineXYZ', 'mch:obj_axes')
    for i, ax in enumerate(((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))):
        t = b.node('ShaderNodeVectorTransform')
        t.vector_type, t.convert_from, t.convert_to = 'VECTOR', 'OBJECT', 'WORLD'
        t.inputs['Vector'].default_value = ax
        b.link(b.vmath('LENGTH', t.outputs['Vector']), comb.inputs[i])
    on = b.value('obj_scale', 1.0)
    s = b.vmath('ADD', b.vmath('SCALE', b.vmath('SUBTRACT', comb.outputs['Vector'], (1.0, 1.0, 1.0)), fac=on),
                (1.0, 1.0, 1.0))
    return b.vmath('MULTIPLY', tc.outputs['Object'], s)


def project_values(mat, scene=None):
    """The scene's Project Scale / Follow Object Scale into the material's nodes (Mech or Creature)."""
    sc = scene or getattr(bpy.context, 'scene', None)
    nodes = mat.node_tree.nodes if mat is not None and mat.node_tree is not None else None
    if nodes is None:
        return
    for name, val in (('project_scale', float(getattr(sc, 'mch_map_scale', 1.0))),
                      ('obj_scale', 1.0 if getattr(sc, 'mch_obj_scale', True) else 0.0)):
        nd = nodes.get('mch:' + name)
        if nd is not None and nd.outputs[0].default_value != val:
            nd.outputs[0].default_value = val


def _project_update(self, context):
    """Project Scale / Follow Object Scale changed: every Mech / Creature material in the file follows (an older
    one made anew first)."""
    from . import creature_shader as cs
    for m in bpy.data.materials:
        if is_mech(m):
            sync(m)
        elif cs.is_creature(m):
            cs.sync(m)


# -----------------------------------------------------------------------------
# the material
# -----------------------------------------------------------------------------

ZONE_WEAR = ('edge_wear', 'scratches', 'dirt', 'dirt_top', 'dirt_low', 'rust')     # (a Paint Zone's Own Wear)


def build(mat):
    """The Mech Shader node tree in ``mat`` (made anew).  0.24.95 over the user's own material
    (``material_overlay``): their nodes stay, their surface is the coat - chips / scratches through it to the
    Surface (the metal under it), primer round the chips, rust / dirt / dust / streaks / snow / a Zone's paint on
    top."""
    from . import material_overlay as mo
    mat.use_nodes = True
    nt = mat.node_tree
    over = mo.clear_ours(mat)
    b = Builder(nt, mo.origin(mat) if over else (0.0, 0.0))
    out = b.node('ShaderNodeOutputMaterial')
    bsdf = b.node('ShaderNodeBsdfPrincipled', 'mch:bsdf')
    b.link(bsdf.outputs['BSDF'], out.inputs['Surface'])
    tc = b.node('ShaderNodeTexCoord')
    ocoord = scaled_object(b, tc)                       # (0.24.95 Follow Object Scale)
    gscale = b.math('MULTIPLY', b.value('map_scale', 1.0), b.value('project_scale', 1.0))   # (x the Project Scale)
    cscale = b.value('chip_scale', 1.0)                 # (0.24.95 the chip mask's own size)
    maps = {}
    for slot in MAP_KEYS:
        sc = b.math('MULTIPLY', gscale, MAPS[slot][1])
        if slot == 'chip':
            sc = b.math('MULTIPLY', sc, cscale)
        sc.node.name = 'mch:scale:' + slot
        vec = b.vmath('SCALE', ocoord, fac=sc)
        maps[slot] = b.image(slot, vec)
        if slot == 'rust':
            maps['rust_mask'] = b.image('rust_mask', vec)
        if slot == 'base':
            maps['base_h'] = b.image('base_h', vec)
            maps['edge_tex'] = b.image('edge_tex', vec)        # (0.24.95 the bare edge's own texture: a Base map)
    for name, (slot, _ident, tiles) in FIXED.items():         # (dust, grime streaks, colour variation: one map each)
        sc = b.math('MULTIPLY', gscale, tiles)
        sc.node.name = 'mch:scale:' + name
        maps[name] = b.image(name, b.vmath('SCALE', ocoord, fac=sc))
    img = {k: nd.outputs['Color'] for k, nd in maps.items()}
    v = {k: b.value(k) for k in ('base_hue', 'base_sat', 'base_val', 'metallic', 'roughness', 'rough_amount', 'paint',
                                 'paint_rough', 'edge_wear',
                                 'scratches', 'rust', 'rust_scratch', 'dirt', 'snow', 'emission', 'cloth', 'bump',
                                 'edge_width', 'coat', 'ao', 'h_base', 'h_scratch', 'h_chip', 'h_rust', 'h_dirt',
                                 'h_snow', 'h_weave', 'aniso', 'dust', 'streaks', 'variation', 'primer',
                                 'paint_pattern', 'dirt_low', 'glass', 'ior', 'alpha', 'snow_soft', 'dirt_top',
                                 'chip_follow', 'chip_reach', 'chip_soft', 'chip_breakup', 'edge_mat', 'edge_metal',
                                 'edge_rough', 'edge_polish', 'scratch_tint')}
    c = {k: b.rgb(k) for k in ('base_color', 'paint_color', 'rust_color', 'dirt_color', 'emit_color',
                               'primer_color', 'edge_color', 'scratch_color', 'dust_color')}
    w = {k: b.value('emit_w_' + k) for k in ('const', 'edge', 'cav', 'scratch', 'pattern')}
    # 0.24.95 lasso Zones (``zones.py``; user: "메카닉 할 때 내가 라쏘로 그은 영역 색이랑 재질 다르게"): hubs the zones'
    # projected masks / colours link into.  Inside a zone the paint is the zone's - its colour, roughness, metallic and
    # coverage - so the chips, primer, scratches, dirt, rust still go over it as over any paint
    zh = {}
    for k in ('mask', 'cover', 'rough', 'metal'):
        nd = b.node('ShaderNodeMath', 'mch:zone_' + k)
        nd.operation = 'ADD'
        nd.use_clamp = True
        nd.inputs[0].default_value = 0.0
        nd.inputs[1].default_value = 0.0
        zh[k] = nd.outputs[0]
    # (0.24.95 user: "기존에 있던 텍스처가 안 사라져" - a zone's paint covers the material's own texture: its pattern in
    #  the paint, its relief, its roughness map - 1 where covered; the zone's Base Texture slider lets it through)
    nd = b.node('ShaderNodeMath', 'mch:zone_hide')
    nd.operation = 'ADD'
    nd.use_clamp = True
    nd.inputs[0].default_value = nd.inputs[1].default_value = 0.0
    zh['hide'] = nd.outputs[0]
    keep_tex = b.math('SUBTRACT', 1.0, zh['hide'])
    zc = b.node('ShaderNodeMix', 'mch:zone_color')
    zc.data_type = 'RGBA'
    zsock = {sk.identifier: sk for sk in zc.inputs}
    zsock['Factor_Float'].default_value = 0.0
    zsock['A_Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    zcol = next(sk for sk in zc.outputs if sk.identifier == 'Result_Color')
    # (a zone with Own Wear: its own chips / scratches / dirt / rust amounts inside it - "똑같이 넣는 거랑 다르게 넣는
    #  거 옵션으로")
    own = b.node('ShaderNodeMath', 'mch:zone_own')
    own.operation = 'ADD'
    own.use_clamp = True
    own.inputs[0].default_value = own.inputs[1].default_value = 0.0
    for k in ZONE_WEAR:
        nd = b.node('ShaderNodeMath', 'mch:zone_w_' + k)
        nd.operation = 'ADD'
        nd.inputs[0].default_value = nd.inputs[1].default_value = 0.0
        v[k] = b.mixf(own.outputs[0], v[k], nd.outputs[0])
    v['paint'] = b.mixf(zh['mask'], v['paint'], zh['cover'])
    # (over the user's material: their surface is a coat of paint everywhere - the chips / primer / scratches cut it)
    v['over'] = b.value('over', 1.0 if over else 0.0)
    v['paint'] = b.math('MAXIMUM', v['paint'], v['over'])
    v['paint_rough'] = b.mixf(zh['mask'], v['paint_rough'], zh['rough'])
    c['paint_color'] = b.mixc(zh['mask'], c['paint_color'], zcol)
    # edges / crevices: the mesh's convexity (mch_curv) + Cycles' Bevel normal
    att = b.node('ShaderNodeAttribute', 'mch:curv')
    att.attribute_type = 'GEOMETRY'
    att.attribute_name = CURV
    curv = att.outputs['Factor']
    geo = b.node('ShaderNodeNewGeometry')
    bev = b.node('ShaderNodeBevel', 'mch:bevel')
    bev.samples = 8
    b.put(bev.inputs['Radius'], v['edge_width'])
    bev_edge = b.math('MULTIPLY', b.math('SUBTRACT', 1.0, b.vmath('DOT_PRODUCT', bev.outputs['Normal'],
                                                                  geo.outputs['Normal'])), 12.0, clamp=True)
    edge = b.math('MAXIMUM', b.math('MULTIPLY', curv, 1.0, clamp=True), bev_edge)
    cav = b.math('MULTIPLY', curv, -1.0, clamp=True)
    aon = b.node('ShaderNodeAmbientOcclusion', 'mch:ao_node')
    aon.samples = 16
    aon.inputs['Distance'].default_value = 0.15
    occl = b.maprange(aon.outputs['AO'], 0.95, 0.35)                      # (open 0 .. tucked in 1)
    cav = b.math('MAXIMUM', cav, b.math('MULTIPLY', occl, v['ao']))
    up = b.node('ShaderNodeSeparateXYZ')
    b.link(geo.outputs['Normal'], up.inputs['Vector'])
    nz = up.outputs['Z']
    # masks
    # (0.24.95 the chip mask's shape: Follow Edges - the edges vs the Chips map, Reach - how far in from the edges,
    #  Breakup - ragged borders, Softness - flaked (hard) .. rubbed (soft); the defaults are the old fixed 0.65 / 0.04)
    edge_r = b.math('MULTIPLY', edge, b.math('ADD', 1.0, b.math('MULTIPLY', v['chip_reach'], 3.0)), clamp=True)
    chip_in = b.math('ADD', b.math('MULTIPLY', edge_r, v['chip_follow']),
                     b.math('MULTIPLY', img['chip'], b.math('SUBTRACT', 1.0, v['chip_follow'])))
    chip_in = b.math('ADD', chip_in, b.math('MULTIPLY', b.math('SUBTRACT', img['dust'], 0.5),
                                            b.math('MULTIPLY', v['chip_breakup'], 0.8)), clamp=True)
    chip = b.threshold_s(chip_in, v['edge_wear'], v['chip_soft'])
    scratch = b.threshold(img['scratch'], b.math('MULTIPLY', v['scratches'], 0.75), 0.05)
    bare = b.math('MAXIMUM', chip, scratch)
    # (real chipped paint: paint, then a band of primer, then the metal - the primer chip is the wider one)
    wider = b.math('ADD', b.math('MULTIPLY', v['edge_wear'], b.math('ADD', 1.0, b.math('MULTIPLY', v['primer'], 0.6))),
                   b.math('MULTIPLY', v['primer'], 0.08))
    wide = b.threshold_s(chip_in, b.math('MINIMUM', wider, 1.0), v['chip_soft'])
    primer = b.math('MULTIPLY', b.math('MULTIPLY', v['paint'], b.math('SUBTRACT', wide, chip, clamp=True)),
                    b.math('SUBTRACT', 1.0, scratch), clamp=True)
    paint = b.math('MULTIPLY', v['paint'], b.math('SUBTRACT', 1.0, b.math('MAXIMUM', bare, wide)), clamp=True)
    # (the rust's edge broken up by the fine dust map: real rust eats in ragged, not in clean blobs)
    rust_base = b.threshold(b.math('ADD', b.math('ADD', b.math('MULTIPLY', cav, 0.5),
                                                 b.math('MULTIPLY', img['rust_mask'], 0.6)),
                                   b.math('MULTIPLY', b.math('SUBTRACT', img['dust'], 0.5), 0.3), clamp=True),
                            v['rust'], 0.12)
    rust_in = b.math('MULTIPLY', b.math('MULTIPLY', bare, v['rust_scratch']),
                     b.math('ADD', 0.45, b.math('MULTIPLY', img['rust_mask'], 0.55)), clamp=True)
    rust = b.math('MAXIMUM', rust_base, rust_in)
    gz = b.node('ShaderNodeSeparateXYZ')
    b.link(tc.outputs['Generated'], gz.inputs['Vector'])
    low = b.maprange(gz.outputs['Z'], 0.6, 0.0)                       # (the part's bottom 1 .. 60 % up 0)
    # dirt, three ways (0.24.95 user: "흙도 안에 낀 거, 바깥에 위에 묻은 거, 아래 묻은 거 슬라이드로"): in the crevices,
    # on what faces up, low on the part (splashed up from the ground) - each its own amount, the dirt map breaks all up
    d_cav = b.threshold(b.math('ADD', b.math('MULTIPLY', cav, 0.7), b.math('MULTIPLY', img['dirt'], 0.45),
                               clamp=True), v['dirt'], 0.15)
    d_top = b.threshold(b.math('ADD', b.math('MULTIPLY', b.math('MAXIMUM', nz, 0.0), 0.65),
                               b.math('MULTIPLY', img['dirt'], 0.5), clamp=True), v['dirt_top'], 0.2)
    d_low = b.threshold(b.math('ADD', b.math('MULTIPLY', low, 0.75), b.math('MULTIPLY', img['dirt'], 0.45),
                               clamp=True), v['dirt_low'], 0.2)
    dirt = b.math('MULTIPLY', b.math('MAXIMUM', b.math('MAXIMUM', d_cav, d_top), d_low), 0.92)
    # snow: its edge as soft as the slider says (0.24.95 user: "스노우가 너무 칼같이 떨어지는 거 같고")
    snow = b.threshold_s(b.math('ADD', b.math('MULTIPLY', nz, 0.8), b.math('MULTIPLY', img['snow'], 0.3), clamp=True),
                         b.math('MULTIPLY', v['snow'], 1.1), v['snow_soft'])
    side = b.math('SUBTRACT', 1.0, b.math('ABSOLUTE', nz))                # (walls 1, floors / tops 0)
    streak = b.threshold(b.math('MULTIPLY', b.math('ADD', b.math('MULTIPLY', img['streak'], 0.85),
                                                   b.math('MULTIPLY', cav, 0.3)), side, clamp=True),
                         v['streaks'], 0.25)
    streak = b.math('MULTIPLY', streak, b.math('SUBTRACT', 1.0, snow))
    dust = b.threshold(b.math('ADD', b.math('MULTIPLY', b.math('MAXIMUM', nz, 0.0), 0.6),
                              b.math('MULTIPLY', img['dust'], 0.5), clamp=True), v['dust'], 0.2)
    dust = b.math('MULTIPLY', b.math('MULTIPLY', dust, 0.85), b.math('SUBTRACT', 1.0, snow))
    worn = b.math('MULTIPLY', b.math('MULTIPLY', edge, v['edge_wear']), b.math('SUBTRACT', 1.0, paint))
    cloth = v['cloth']
    weave = img['weave']
    # colour: base x its map (the map is about 0.5 grey: x2), scratches bright, paint, rust, dirt, snow
    base_col = b.vmath('SCALE', b.mixc(1.0, c['base_color'], img['base'], 'MULTIPLY'), fac=2.0)
    # 0.24.95 (user: "베이스 컬러 컬러 조절 탭에 휴 · 새츄레이션 · 밸류 조절도") Hue / Saturation / Value of the base
    # colour with its Base map (Hue 0, Saturation 1, Value 1: as it was)
    hsv = b.node('ShaderNodeHueSaturation', 'mch:hsv:base')
    b.link(b.math('ADD', v['base_hue'], 0.5), hsv.inputs['Hue'])
    b.link(v['base_sat'], hsv.inputs['Saturation'])
    b.link(v['base_val'], hsv.inputs['Value'])
    hsv.inputs['Fac'].default_value = 1.0
    b.link(base_col, hsv.inputs['Color'])
    base_col = hsv.outputs['Color']
    base_col = b.mixc(b.math('MULTIPLY', scratch, v['metallic']), base_col,
                      b.mixc(0.4, base_col, (1.0, 1.0, 1.0, 1.0)))
    base_col = b.mixc(b.math('MULTIPLY', cloth, 0.45), base_col,
                      b.mixc(weave, b.mixc(0.5, base_col, (0.0, 0.0, 0.0, 1.0)), base_col))
    paint_col = b.mixc(b.math('MULTIPLY', v['paint_pattern'], keep_tex), c['paint_color'],
                       b.vmath('SCALE', b.mixc(1.0, c['paint_color'], img['base'], 'MULTIPLY'), fac=2.0))
    # (0.24.95 what shows at the chips: the material underneath (Edge Material 0) .. the Edge Color x its texture,
    #  Edge Metallic / Roughness (1))
    emask = b.math('MULTIPLY', chip, v['edge_mat'])
    edge_col = b.vmath('SCALE', b.mixc(1.0, c['edge_color'], img['edge_tex'], 'MULTIPLY'), fac=2.0)
    under = b.mixc(emask, base_col, edge_col)
    col = b.mixc(paint, b.mixc(primer, under, c['primer_color']), paint_col)
    # (0.24.95 the scratches tinted their own colour: Scratch Tint 0 = the material underneath, 1 = Scratch Color)
    col = b.mixc(b.math('MULTIPLY', scratch, v['scratch_tint']), col, c['scratch_color'])
    rust_col = b.mixc(1.0, img['rust'], c['rust_color'], 'MULTIPLY')
    col = b.mixc(rust, col, rust_col)
    col = b.mixc(dirt, col, b.mixc(0.5, c['dirt_color'], b.mixc(1.0, c['dirt_color'], img['dirt'], 'MULTIPLY')))
    # (worn edges of bare metal polished a little brighter; the whole surface a little uneven - nothing is one colour)
    col = b.mixc(b.math('MULTIPLY', worn, b.math('MULTIPLY', v['metallic'], b.math('MULTIPLY', v['edge_polish'], 0.35))),
                 col, b.vmath('SCALE', col, fac=1.35))
    col = b.vmath('SCALE', col, fac=b.math('ADD', 1.0, b.math('MULTIPLY', b.math('SUBTRACT', img['vary'], 0.5),
                                                              b.math('MULTIPLY', v['variation'], 1.2))))
    streak_col = b.mixc(b.math('MULTIPLY', v['rust'], 1.5), b.vmath('SCALE', c['dirt_color'], fac=4.0),
                        b.mixc(1.0, _lin((0.5, 0.24, 0.1)) + (1.0,), c['rust_color'], 'MULTIPLY'))
    col = b.mixc(b.math('MULTIPLY', streak, 0.6), col, b.mixc(1.0, col, streak_col, 'MULTIPLY'))
    col = b.mixc(dust, col, c['dust_color'])
    col = b.mixc(snow, col, (0.88, 0.9, 0.94, 1.0))
    b.link(col, bsdf.inputs['Base Color'])
    keep = b.math('MULTIPLY', b.math('SUBTRACT', 1.0, b.math('ADD', paint, primer), clamp=True),
                  b.math('MULTIPLY', b.math('SUBTRACT', 1.0, rust),
                         b.math('MULTIPLY', b.math('SUBTRACT', 1.0, dirt), b.math('SUBTRACT', 1.0, snow))))
    keep = b.math('MULTIPLY', keep, b.math('SUBTRACT', 1.0, b.math('MAXIMUM', dust, b.math('MULTIPLY', streak, 0.5))))
    metal = b.mixf(emask, v['metallic'], v['edge_metal'])
    b.link(b.math('ADD', b.math('MULTIPLY', b.math('MULTIPLY', metal, keep), b.math('SUBTRACT', 1.0, cloth)),
                  b.math('MULTIPLY', b.math('MULTIPLY', paint, zh['mask']), zh['metal']), clamp=True),
           bsdf.inputs['Metallic'])                                       # (+ a zone's metallic paint)
    # roughness: the base + its map, the paint's own, rougher scratches, rust / dirt / snow, cloth
    var = b.math('MULTIPLY', v['rough_amount'], b.math('SUBTRACT', img['rough'], 0.5))
    r = b.math('ADD', v['roughness'], var, clamp=True)
    r = b.mixf(emask, r, b.math('ADD', v['edge_rough'], b.math('MULTIPLY', var, 0.5), clamp=True))
    r = b.mixf(paint, r, b.math('ADD', v['paint_rough'], b.math('MULTIPLY', b.math('MULTIPLY', var, 0.5), keep_tex),
                                clamp=True))
    r = b.mixf(primer, r, 0.72)
    r = b.math('ADD', r, b.math('MULTIPLY', scratch, 0.18), clamp=True)
    r = b.math('SUBTRACT', r, b.math('MULTIPLY', worn, b.math('MULTIPLY', v['edge_polish'], 0.2)),
               clamp=True)                                                       # (rubbed edges: polished)
    r = b.mixf(rust, r, b.math('ADD', 0.72, b.math('MULTIPLY', img['rust_mask'], 0.25)))
    r = b.mixf(dirt, r, 0.93)
    r = b.mixf(b.math('MULTIPLY', streak, 0.6), r, 0.8)
    r = b.mixf(dust, r, 0.92)
    r = b.mixf(snow, r, 0.55)
    r = b.mixf(b.math('MULTIPLY', cloth, 0.6), r, b.math('ADD', 0.7, b.math('MULTIPLY', weave, 0.25)))
    b.link(r, bsdf.inputs['Roughness'])
    b.put(bsdf.inputs['Sheen Weight'], b.math('MULTIPLY', cloth, 0.45))
    bsdf.inputs['Sheen Roughness'].default_value = 0.5
    unbroken = b.math('MULTIPLY', b.math('SUBTRACT', 1.0, scratch),
                      b.math('MULTIPLY', b.math('SUBTRACT', 1.0, rust),
                             b.math('MULTIPLY', b.math('SUBTRACT', 1.0, dirt), b.math('SUBTRACT', 1.0, snow))))
    unbroken = b.math('MULTIPLY', unbroken, b.math('SUBTRACT', 1.0, b.math('MAXIMUM', dust, streak)))
    unbroken = b.math('MULTIPLY', unbroken, b.math('SUBTRACT', 1.0, b.math('MAXIMUM', chip, primer)))
    b.link(b.math('MULTIPLY', v['coat'], unbroken), bsdf.inputs['Coat Weight'])
    # brushed metal: the highlight stretched across the brush lines.  The maps' lines run along the image's v, which
    # box projection lays along z on the walls and along x on top: the tangent is the image's u (object y, or x on
    # the walls facing y), taken to world space
    on = b.node('ShaderNodeSeparateXYZ')
    b.link(tc.outputs['Normal'], on.inputs['Vector'])
    ay = b.math('ABSOLUTE', on.outputs['Y'])
    faces_y = b.math('MULTIPLY', b.math('GREATER_THAN', ay, b.math('ABSOLUTE', on.outputs['X'])),
                     b.math('GREATER_THAN', ay, b.math('ABSOLUTE', on.outputs['Z'])))
    tan = b.node('ShaderNodeVectorTransform', 'mch:tangent')
    tan.vector_type, tan.convert_from, tan.convert_to = 'VECTOR', 'OBJECT', 'WORLD'
    b.link(b.mixc(faces_y, (0.0, 1.0, 0.0, 1.0), (1.0, 0.0, 0.0, 1.0)), tan.inputs['Vector'])
    b.link(tan.outputs['Vector'], bsdf.inputs['Tangent'])
    b.link(b.math('MULTIPLY', v['aniso'], b.math('MULTIPLY', b.math('SUBTRACT', 1.0, paint), keep)),
           bsdf.inputs['Anisotropic'])
    b.link(b.math('ADD', 0.04, b.math('MULTIPLY', var, 0.3), clamp=True), bsdf.inputs['Coat Roughness'])
    # relief: scratches / chips cut in, rust / snow / weave stand out, the roughness map a little
    # relief: every layer its own height (the Base map's height map, scratches / chips cut in, rust / dirt / snow /
    # weave stand out), all x Height
    h = b.math('MULTIPLY', b.math('MULTIPLY', b.math('SUBTRACT', img['base_h'], 0.5), v['h_base']), keep_tex)
    h = b.math('ADD', h, b.math('MULTIPLY', scratch, b.math('MULTIPLY', v['h_scratch'], -1.0)))
    h = b.math('ADD', h, b.math('MULTIPLY', b.math('MULTIPLY', chip, b.math('ADD', 0.3, b.math('MULTIPLY', v['paint'],
                                                                                            0.7))),
                                b.math('MULTIPLY', v['h_chip'], -1.0)))
    h = b.math('ADD', h, b.math('MULTIPLY', b.math('MULTIPLY', rust, b.math('ADD', img['rust_mask'], 0.2)),
                                v['h_rust']))
    h = b.math('ADD', h, b.math('MULTIPLY', b.math('MULTIPLY', dirt, b.math('ADD', img['dirt'], 0.3)), v['h_dirt']))
    h = b.math('ADD', h, b.math('MULTIPLY', b.math('MULTIPLY', snow, b.math('ADD', b.math('MULTIPLY', img['snow'], 0.5),
                                                                        0.6)), v['h_snow']))
    h = b.math('ADD', h, b.math('MULTIPLY', primer, b.math('MULTIPLY', v['h_chip'], -0.5)))
    h = b.math('ADD', h, b.math('MULTIPLY', b.math('MULTIPLY', b.math('MULTIPLY', cloth, weave), v['h_weave']),
                                keep_tex))
    h = b.math('ADD', h, b.math('MULTIPLY', dust, b.math('MULTIPLY', img['dust'], 0.25)))
    zh_h = b.node('ShaderNodeMath', 'mch:zone_height')        # (0.24.95 the zones' boundary lines: raised / engraved)
    zh_h.operation = 'ADD'
    zh_h.inputs[0].default_value = zh_h.inputs[1].default_value = 0.0
    h = b.math('ADD', h, zh_h.outputs[0])
    bump = b.node('ShaderNodeBump', 'mch:bumpnode')
    b.put(bump.inputs['Strength'], b.math('MINIMUM', v['bump'], 1.0))
    bump.inputs['Distance'].default_value = 0.004
    b.link(b.math('MULTIPLY', h, b.math('MAXIMUM', v['bump'], 1.0)), bump.inputs['Height'])
    b.link(bump.outputs['Normal'], bsdf.inputs['Normal'])
    # (0.24.95 the shading Bevel: rounded edges under the bump - linked in by ``_bevel`` only while its radius > 0)
    bevl = b.node('ShaderNodeBevel', 'mch:bevel_look')
    bevl.samples = 8
    bevl.inputs['Radius'].default_value = 0.0
    # emission: the map's mask (constant / edges / crevices / scratches / its own image)
    em = b.math('ADD', b.math('ADD', w['const'], b.math('MULTIPLY', w['edge'], edge)),
                b.math('ADD', b.math('MULTIPLY', w['cav'], cav),
                       b.math('ADD', b.math('MULTIPLY', w['scratch'], scratch),
                              b.math('MULTIPLY', w['pattern'], img['emit']))), clamp=True)
    # glass and alpha (0.24.95 user: "유리 재질, 알파 이런 거 다 만질 수 있게"): see-through where nothing covers it
    cover = b.math('MAXIMUM', b.math('MAXIMUM', paint, rust), b.math('MAXIMUM', dirt, snow))
    b.link(b.math('MULTIPLY', v['glass'], b.math('SUBTRACT', 1.0, cover), clamp=True),
           bsdf.inputs['Transmission Weight'])
    b.link(v['ior'], bsdf.inputs['IOR'])
    a_cov = b.math('MAXIMUM', b.math('MAXIMUM', rust, dirt), snow)
    b.link(b.math('ADD', v['alpha'], b.math('MULTIPLY', b.math('SUBTRACT', 1.0, v['alpha']), a_cov), clamp=True),
           bsdf.inputs['Alpha'])
    b.link(c['emit_color'], bsdf.inputs['Emission Color'])
    b.link(b.math('MULTIPLY', em, v['emission']), bsdf.inputs['Emission Strength'])
    if over:                                # (their surface where their coat is still on and nothing covers it)
        vis = b.math('MULTIPLY', paint, mo.keep_not(b, zh['mask'], rust, dirt, snow, dust, (streak, 0.6)))
        vis.node.name = 'mch:over_vis'
        mo.finish(b, mat, out, bsdf, vis, c['emit_color'], b.math('MULTIPLY', em, v['emission']))
    mat['mch_mech'] = VERSION
    try:                                    # (0.24.95 its lasso Zones back on the new tree)
        from . import zones
        zones.relink(mat)
    except (ImportError, AttributeError):
        pass
    return mat


def is_mech(mat):
    return mat is not None and bool(mat.get('mch_mech')) and mat.node_tree is not None \
        and mat.node_tree.nodes.get('mch:bsdf') is not None


def sync(mat):
    """The material's settings written into its nodes (a slider moved / a map stepped: at once)."""
    if not is_mech(mat):
        return
    if mat.get('mch_mech', 0) < VERSION:                          # (an older Mech Shader: made anew)
        build(mat)
    st = getattr(mat, KEY)
    nodes = mat.node_tree.nodes

    def setv(name, val):
        nd = nodes.get('mch:' + name)
        if nd is not None:
            nd.outputs[0].default_value = (*val, 1.0) if isinstance(val, tuple) else val
    for k in SLIDERS:
        val = getattr(st, k)
        setv(k, tuple(val) if k.endswith('color') else float(val))
    setv('map_scale', float(st.map_scale))
    setv('edge_width', float(st.edge_width))
    nd = nodes.get('mch:img:edge_tex')                        # (0.24.95 the bare edge's texture: a Base map)
    if nd is not None:
        img = map_image('base', st.edge_map)
        if nd.image != img:
            nd.image = img
    for slot in MAP_KEYS:
        ident = getattr(st, MAP_PROPS[slot])
        nd = nodes.get('mch:img:' + slot)
        if nd is not None:
            img = map_image(slot, ident)
            if nd.image != img:
                nd.image = img
        if slot == 'base':
            nd = nodes.get('mch:img:base_h')
            if nd is not None:
                img = map_image('base', ident + '_height', data=True)
                if nd.image != img:
                    nd.image = img
        if slot == 'rust':
            nd = nodes.get('mch:img:rust_mask')
            if nd is not None:
                img = map_image(slot, ident, mask=True)
                if nd.image != img:
                    nd.image = img
    for name, (slot, ident, _tiles) in FIXED.items():
        nd = nodes.get('mch:img:' + name)
        if nd is not None and nd.image is None:
            nd.image = map_image(slot, ident, data=True)
    _see_through(mat, st)
    _bevel(mat, st)
    project_values(mat)
    src = EMIT_SOURCE.get(st.emit_map, (0, 0, 0, 0, 1))
    for k, val in zip(('const', 'edge', 'cav', 'scratch', 'pattern'), src):
        setv('emit_w_' + k, float(val))
    try:                                    # (0.24.95 Split Zones with "Same Wear": they follow this material)
        from . import zones
        zones.follow(mat)
    except (ImportError, AttributeError):
        pass


def _bevel(mat, st):
    """The shading Bevel: its radius / samples; its normal into the bump's while the radius is above 0 (off: not
    linked - no cost in Cycles)."""
    nt = mat.node_tree
    bev, bump = nt.nodes.get('mch:bevel_look'), nt.nodes.get('mch:bumpnode')
    if bev is None or bump is None:
        return
    bev.inputs['Radius'].default_value = st.bevel_radius
    if bev.samples != st.bevel_samples:
        bev.samples = st.bevel_samples
    sock = bump.inputs['Normal']
    on = st.bevel_radius > 0.0
    linked = sock.is_linked and sock.links[0].from_node == bev
    if on and not linked:
        nt.links.new(bev.outputs['Normal'], sock)
    elif not on and sock.is_linked:
        for lk in list(sock.links):
            nt.links.remove(lk)


def bevel_preset(st):
    """The Bevel preset the settings are (or 'CUSTOM')."""
    for ident, _n, r, smp in BEVEL_PRESETS:
        if abs(st.bevel_radius - r) < 1e-6 and (ident == 'OFF' or st.bevel_samples == smp):
            return ident
    return 'CUSTOM'


def _see_through(mat, st):
    """EEVEE: a glassy Mech material refracts (its Raytrace Refraction on), a see-through one blends smoothly; off
    again when not (only on the Mech material itself - the scene's settings are not touched)."""
    glassy = st.glass > 0.0
    try:
        for name in ('use_raytrace_refraction', 'use_screen_refraction'):
            if hasattr(mat, name) and getattr(mat, name) != glassy:
                setattr(mat, name, glassy)
        if hasattr(mat, 'surface_render_method'):
            want = 'BLENDED' if (st.alpha < 1.0 and not glassy) else 'DITHERED'
            if mat.surface_render_method != want:
                mat.surface_render_method = want
    except (AttributeError, TypeError):
        pass


def apply_preset(mat, ident):
    """Every slider and map of a material preset (one sync at the end)."""
    spec = next((p[2] for p in PRESETS if p[0] == ident), None)
    if spec is None:
        return False
    st = getattr(mat, KEY)
    _SYNCING[0] = True
    try:
        for k, val in spec.items():
            setattr(st, k, val)
        if st.preset != ident:
            st.preset = ident
        if st.wear_preset != 'PRESET':                 # (the edge wear is the material preset's own again)
            st.wear_preset = 'PRESET'
    finally:
        _SYNCING[0] = False
    sync(mat)
    return True


LAYERS_OFF = ('edge_wear', 'scratches', 'rust', 'rust_scratch', 'dirt', 'dirt_top', 'dirt_low', 'snow', 'dust',
              'streaks', 'primer', 'emission')


def clear_layers(mat):
    """0.24.344 (user: "메크 메테리얼 추가하면 기본으로 더스트인지 러스트인지가 켜져 있는데 처음엔 다 꺼져 있고 내가 하나씩
    키고 싶어"): every wear / weather layer off - chips, scratches, rust, dirt (crevices, top, low), snow, dust, rain
    streaks, primer, glow; the surface's own look untouched (one sync at the end)."""
    st = getattr(mat, KEY)
    _SYNCING[0] = True
    try:
        for k in LAYERS_OFF:
            if hasattr(st, k):
                setattr(st, k, 0.0)
    finally:
        _SYNCING[0] = False
    sync(mat)


def apply_wear(mat, ident):
    """0.24.95 An Edge Wear preset: only the edge wear's settings (WEAR_KEYS) - 'PRESET' = the material preset's."""
    st = getattr(mat, KEY)
    if ident == 'PRESET':
        spec = next((p[2] for p in PRESETS if p[0] == st.preset), BASE)
    else:
        spec = next((p[2] for p in WEAR_PRESETS if p[0] == ident), None)
        if spec is None:
            return False
    _SYNCING[0] = True
    try:
        for k in WEAR_KEYS:
            setattr(st, k, spec.get(k, BASE[k]))
        if st.wear_preset != ident:
            st.wear_preset = ident
    finally:
        _SYNCING[0] = False
    sync(mat)
    return True


# -----------------------------------------------------------------------------
# edges and crevices from the mesh
# -----------------------------------------------------------------------------

WEAR_WIDTH = 0.025          # a rounding this tight (x the mesh's size) counts as a full edge / crevice


SCALE_ALPHA = 0.3          # (a point standing out by 0.3 x the smoothing radius from its smoothed place: a full edge)
SCALE_PASSES = 40          # (the most smoothing passes: very dense meshes get a narrower band, still full strength)


def _scale_convexity(co, nrm, ev, ln, reach):
    """0.24.95 Each point's convexity at the wear width: the points smoothed (diffused over about ``reach``), then
    how far each stands out of its smoothed place along its normal (+ out: an edge, - in: a crevice), over that
    radius.  A sharp edge reads full across a band the wear width wide however dense the mesh; bumps much smaller
    than the wear width (skin, pores) are smoothed away and read little; a gentle dome reads little.  None when the
    mesh's edges are about the wear width or longer (nothing to smooth: the per-edge measure is enough)."""
    nv = len(co)
    if nv < 3 or not len(ln):
        return None
    L = float(np.median(ln))
    passes = int(min(SCALE_PASSES, round((reach / max(L, 1e-12)) ** 2)))
    if passes < 2:
        return None
    a, b = ev[:, 0], ev[:, 1]
    w = np.exp(-(ln / reach) ** 2)                    # (a long edge passes nothing on)
    wn = np.bincount(a, w, nv) + np.bincount(b, w, nv)
    P = co.copy()
    for _ in range(passes):
        s = np.empty_like(P)
        for c in range(3):
            s[:, c] = np.bincount(a, w * P[b, c], nv) + np.bincount(b, w * P[a, c], nv)
        P = (P + s) / (1.0 + wn)[:, None]
    radius = L * np.sqrt(passes)
    d = np.einsum('ij,ij->i', co - P, nrm)
    k = np.clip(d / (SCALE_ALPHA * radius), -1.0, 1.0)
    # (a point with an edge longer than the wear width: its value is spread over that long edge by the shader - faded
    #  by wear width / its longest edge, so a coarse face next to a bevel does not read as edge far into the face)
    longest = np.zeros(nv)
    np.maximum.at(longest, a, ln)
    np.maximum.at(longest, b, ln)
    return k * np.clip(reach / np.maximum(longest, 1e-12), 0.0, 1.0)


SHARP_SIN = 0.34            # an edge leaving a point's tangent plane by more than ~20 degrees: a hard corner


def store_curvature(me, smooth=4, width=WEAR_WIDTH):
    """Each point's convexity (+1 an edge, -1 a crevice, 0 flat or gently curved) into the float point attribute
    ``mch_curv``.  Along each of its edges: a neighbour L away dropping h below the tangent plane bends 2h / L^2
    = 1 / radius, times ``width`` x the mesh's size (a rounding that tight or tighter is a full edge, a big gentle
    dome stays clean), capped at 1 - or a full edge / crevice at once when the edge leaves the plane steeply (a hard
    corner, even on a low-poly part).  Capped per edge BEFORE the average (a tight bevel's huge bend no longer
    outweighs the flat around it), then smoothed ``smooth`` times over neighbours within about the wear width only
    (a long edge of a coarse face passes nothing on - before, a big flat face a few points from its bevel read as all
    edge).  Returns the number of points."""
    nv = len(me.vertices)
    if nv == 0 or not len(me.edges):
        return 0
    co = np.empty(nv * 3)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    nrm = np.empty(nv * 3)
    me.vertex_normals.foreach_get('vector', nrm)
    nrm = nrm.reshape(-1, 3)
    ev = np.empty(len(me.edges) * 2, np.int64)
    me.edges.foreach_get('vertices', ev)
    ev = ev.reshape(-1, 2)
    d = co[ev[:, 1]] - co[ev[:, 0]]
    l2 = np.einsum('ij,ij->i', d, d)
    ok = l2 > 1e-18
    d, ev2, l2 = d[ok], ev[ok], l2[ok]
    ln = np.sqrt(l2)
    size = float(np.linalg.norm(co.max(0) - co.min(0))) or 1.0
    reach = width * size

    def bend(nd):                                     # nd: the neighbour's height over the tangent plane
        k = np.clip(-2.0 * nd / l2 * reach, -1.0, 1.0)
        return np.where(np.abs(nd) > SHARP_SIN * ln, -np.sign(nd), k)
    ka = bend(np.einsum('ij,ij->i', nrm[ev2[:, 0]], d))               # (b below a's tangent plane: convex at a)
    kb = bend(-np.einsum('ij,ij->i', nrm[ev2[:, 1]], d))
    acc = np.zeros(nv)
    cnt = np.zeros(nv)
    np.add.at(acc, ev2[:, 0], ka)
    np.add.at(acc, ev2[:, 1], kb)
    np.add.at(cnt, ev2[:, 0], 1)
    np.add.at(cnt, ev2[:, 1], 1)
    k = np.clip(acc / np.maximum(cnt, 1), -1.0, 1.0)
    w = np.exp(-(ln / reach) ** 2)
    wn = np.zeros(nv)
    np.add.at(wn, ev2[:, 0], w)
    np.add.at(wn, ev2[:, 1], w)
    for _ in range(max(0, int(smooth))):
        s = np.zeros(nv)
        np.add.at(s, ev2[:, 0], w * k[ev2[:, 1]])
        np.add.at(s, ev2[:, 1], w * k[ev2[:, 0]])
        k = (k + s) / (1.0 + wn)
    # 0.24.95 on a dense mesh a sharp edge is one row of points: averaged with the flat on either side it read only
    # ~0.46 of an edge (a DynaMesh cube's edges 0.13).  The convexity at the wear width (below) holds it; the stronger
    # of the two is kept, so a coarse part (edges longer than the wear width: no smoothing there) reads as before
    ks = _scale_convexity(co, nrm, ev2, ln, reach)
    if ks is not None:
        k = np.where(np.abs(ks) > np.abs(k), ks, k)
    k = k.astype(np.float32)
    att = me.attributes.get(CURV)
    if att is not None and (att.domain != 'POINT' or att.data_type != 'FLOAT'):
        me.attributes.remove(att)
        att = None
    if att is None:
        att = me.attributes.new(CURV, 'FLOAT', 'POINT')
    att.data.foreach_set('value', k)
    me.update()
    return nv


# -----------------------------------------------------------------------------
# settings
# -----------------------------------------------------------------------------

def _update(self, context):
    if _SYNCING[0]:
        return
    mat = self.id_data
    sync(mat)


def _preset_update(self, context):
    if _SYNCING[0]:
        return
    apply_preset(self.id_data, self.preset)


def _wear_update(self, context):
    if _SYNCING[0]:
        return
    apply_wear(self.id_data, self.wear_preset)


def _map_items(slot):
    return [(k, label, f'{MAPS[slot][0]} map: {label}') for k, label in MAPS[slot][3]]


def _color(name, default):
    return FloatVectorProperty(name=name, subtype='COLOR', size=3, min=0.0, max=1.0, default=default,
                               update=_update)


def _slider(name, default, lo=0.0, hi=1.0, desc=''):
    return FloatProperty(name=name, default=default, min=lo, max=hi, update=_update, description=desc)


class MCH_PG_MechShader(bpy.types.PropertyGroup):
    preset: EnumProperty(name='Preset', items=[(k, n, n) for k, n, _s in PRESETS], default='STEEL',
                         update=_preset_update)
    base_color: _color('Base Color', BASE['base_color'])
    base_hue: FloatProperty(name='Hue', default=0.0, min=-0.5, max=0.5, update=_update,
                            description='Base Color (with its Base map): shift the hue')
    base_sat: FloatProperty(name='Saturation', default=1.0, min=0.0, max=2.0, update=_update,
                            description='Base Color (with its Base map): 0 grey, 1 as it is, 2 twice as strong')
    base_val: FloatProperty(name='Value', default=1.0, min=0.0, max=2.0, update=_update,
                            description='Base Color (with its Base map): darker / brighter')
    metallic: _slider('Metallic', 1.0, desc='0 = plastic / paint underneath, 1 = metal')
    roughness: _slider('Roughness', 0.35)
    rough_amount: _slider('Roughness Map', 0.25, desc='How much the roughness map varies the roughness')
    paint: _slider('Paint', 0.0, desc='Paint coverage (0 = bare material)')
    paint_color: _color('Paint Color', BASE['paint_color'])
    paint_rough: _slider('Paint Roughness', 0.45)
    edge_wear: _slider('Edge Wear', 0.0, desc='Paint chipped off the edges (and the Chips map)')
    scratches: _slider('Scratches', 0.0)
    scratch_color: _color('Scratch Color', BASE['scratch_color'])
    scratch_tint: _slider('Scratch Tint', 0.0, desc='The scratches\' colour: 0 the material underneath (bare metal, a '
                                                   'little brighter), 1 the Scratch Color')
    rust: _slider('Rust', 0.0, desc='Rust in the crevices (and the Rust map)')
    rust_scratch: _slider('Rust in Scratches', 0.0, desc='Rust showing in the scratches and chips')
    rust_color: _color('Rust Tint', BASE['rust_color'])
    dirt: _slider('Dirt in Crevices', 0.0, desc='Dirt packed into the crevices, grooves and inner corners')
    dirt_top: _slider('Dirt on Top', 0.0, desc='Dirt / mud lying on what faces up')
    dirt_color: _color('Dirt Color', BASE['dirt_color'])
    snow: _slider('Snow', 0.0, desc='Snow on what faces up')
    snow_soft: _slider('Snow Softness', 0.25, 0.01, 0.6, desc='How softly the snow thins out at its edges')
    emission: _slider('Emission', 0.0, 0.0, 50.0, desc='Glow strength')
    emit_color: _color('Emission Color', BASE['emit_color'])
    cloth: _slider('Cloth', 0.0, desc='Fabric: weave relief + sheen, never metallic')
    bump: _slider('Height', 1.0, 0.0, 4.0, desc='All the bump at once (the layers\' heights below x this)')
    h_base: _slider('Base Height', 0.3, desc='Bump of the Base map\'s own height map (pits, dents, brush lines, '
                                            'orange peel, carbon weave)')
    h_scratch: _slider('Scratch Depth', 0.6, desc='How deep the scratches cut in')
    h_chip: _slider('Chip Depth', 0.5, desc='The paint\'s thickness at the chipped edges')
    h_rust: _slider('Rust Height', 0.6, desc='How much the rust flakes stand out')
    h_dirt: _slider('Dirt Height', 0.4, desc='How thick the dirt / mud is caked on')
    h_snow: _slider('Snow Height', 0.7, desc='How thick the snow lies')
    h_weave: _slider('Weave Height', 0.7, desc='Relief of the cloth weave')
    aniso: _slider('Brushed', 0.0, desc='Anisotropic highlight of bare metal, stretched across the brush lines '
                                        '(Cycles)')
    dust: _slider('Dust', 0.0, desc='Fine dust settled on what faces up')
    dust_color: _color('Dust Color', BASE['dust_color'])
    streaks: _slider('Grime Streaks', 0.0, desc='Dirt / rust run down the walls (rust tints them)')
    primer: _slider('Primer', 0.0, desc='A band of primer between the paint and the metal at the chips (its width)')
    primer_color: _color('Primer Color', BASE['primer_color'])
    paint_pattern: _slider('Paint Pattern', 0.35, desc='How much the Base map shows in the paint (camo: 1)')
    dirt_low: _slider('Dirt from Below', 0.0, desc='Dirt low on the part, splashed up from the ground')
    glass: _slider('Glass', 0.0, desc='See-through (transmission): glass, clear plastic, visors - Metallic 0. '
                                      'EEVEE: the material\'s refraction is turned on with it')
    ior: _slider('IOR', 1.5, 1.0, 3.0, desc='Index of refraction (glass 1.5, water 1.33, diamond 2.4)')
    alpha: _slider('Alpha', 1.0, desc='Opacity: 1 solid, 0 invisible (holograms, decals)')
    variation: _slider('Variation', 0.3, desc='The surface a little uneven in colour, as nothing real is one colour')
    coat: _slider('Clear Coat', 0.0, desc='A glossy coat over the surface (lacquered paint, carbon), broken by '
                                          'scratches, rust, dirt, snow')
    ao: _slider('Crevice AO', 0.5, desc='Crevices found by ambient occlusion too (dirt / rust gather there)')
    map_scale: _slider('Map Scale', 1.0, 0.05, 20.0, desc='Every map repeated more (bigger number = finer)')
    edge_width: _slider('Edge Width (Cycles)', 0.02, 0.0, 0.5, desc='Cycles: how wide the Bevel finds edges')
    bevel_radius: FloatProperty(name='Bevel Radius', default=0.0, min=0.0, soft_max=0.1, max=1.0, unit='LENGTH',
                                precision=4, update=_update,
                                description='Cycles: the edges rounded in the shading this wide (the mesh stays sharp; '
                                            '0 off).  Material Preview (EEVEE) shows the edges sharp')
    bevel_samples: IntProperty(name='Bevel Samples', default=8, min=2, max=32, update=_update,
                               description='Cycles: how smooth the rounding is (more: smoother, slower)')
    base_map: EnumProperty(name='Base Map', items=_map_items('base'), default='MOTTLED', update=_update)
    rough_map: EnumProperty(name='Roughness Map', items=_map_items('rough'), default='SMUDGE', update=_update)
    chip_map: EnumProperty(name='Chips Map', items=_map_items('chip'), default='FLAKES', update=_update)
    scratch_map: EnumProperty(name='Scratches Map', items=_map_items('scratch'), default='FINE', update=_update)
    rust_map: EnumProperty(name='Rust Map', items=_map_items('rust'), default='PATCHES', update=_update)
    dirt_map: EnumProperty(name='Dirt Map', items=_map_items('dirt'), default='GRIME', update=_update)
    snow_map: EnumProperty(name='Snow Map', items=_map_items('snow'), default='POWDER', update=_update)
    emit_map: EnumProperty(name='Emission Map', items=_map_items('emit'), default='EDGES', update=_update)
    weave_map: EnumProperty(name='Weave Map', items=_map_items('weave'), default='CANVAS', update=_update)
    # 0.24.95 edge wear options (user: "엣지 까지는 옵션은 좀 더 편하게 많이 - 엣지 텍스처랑 색깔, 까지는 마스크, 러프니스,
    # 프리셋으로도 많이")
    wear_preset: EnumProperty(name='Edge Wear Preset', items=WEAR_ITEMS, default='PRESET', update=_wear_update,
                              description='Edge wear only (the mask, what shows at the chips, the primer) - put on '
                                          'top of this material')
    chip_follow: _slider('Follow Edges', 0.65, desc='Chips only along the edges (1) .. wherever the Mask map says (0)')
    chip_reach: _slider('Reach', 0.0, desc='How far in from the edges the chips reach')
    chip_soft: _slider('Softness', 0.04, 0.005, 0.5, desc='Chip borders: hard flakes (low) .. soft rubbed wear (high)')
    chip_breakup: _slider('Breakup', 0.0, desc='Ragged, broken-up chip borders')
    chip_scale: _slider('Mask Scale', 1.0, 0.1, 10.0, desc='The mask map repeated more (bigger = smaller chips)')
    edge_mat: _slider('Edge Material', 0.0, desc='What shows at the chips: 0 the material underneath, 1 the Edge '
                                                 'Color / Texture / Metallic / Roughness below')
    edge_color: _color('Edge Color', BASE['edge_color'])
    edge_metal: _slider('Edge Metallic', 1.0)
    edge_rough: _slider('Edge Roughness', 0.3)
    edge_polish: _slider('Edge Polish', 1.0, 0.0, 3.0, desc='Bare edges rubbed brighter and smoother')
    edge_map: EnumProperty(name='Edge Texture', items=_map_items('base'), default='FLAT', update=_update,
                           description='The bare edge\'s texture (a Base map)')


def active_mech(context):
    ob = getattr(context, 'active_object', None)
    mat = getattr(ob, 'active_material', None) if ob is not None else None
    return mat if is_mech(mat) else None


TEMPLATE = '.MCH Mech Template'


def _template():
    """0.24.366 (profiling: ~1.8 s per Apply, all of it ``build`` - Blender updates the whole node tree on every
    nodes.new / links.new, so a big tree costs more per node) the tree is built once into a hidden material and every
    new Mech Shader is a copy of it (one call in C).  The same tree: ``build`` on a fresh material, its settings the
    defaults (``apply_preset`` / ``sync`` set them after).  Made again when the layout changes (VERSION)."""
    tpl = bpy.data.materials.get(TEMPLATE)
    if tpl is not None and (tpl.get('mch_mech', 0) != VERSION or not is_mech(tpl)):
        bpy.data.materials.remove(tpl)
        tpl = None
    if tpl is None:
        tpl = bpy.data.materials.new(TEMPLATE)
        build(tpl)
    return tpl


def new_material(preset='STEEL', name=None):
    label = dict((k, n) for k, n, _s in PRESETS).get(preset, preset)
    try:
        mat = _template().copy()
        mat.name = name or 'Mech ' + label
    except (RuntimeError, ReferenceError, AttributeError):
        mat = bpy.data.materials.new(name or 'Mech ' + label)
        build(mat)
    apply_preset(mat, preset)
    return mat


def assign(context, objs, mat, edges=True):
    """``mat`` on every mesh of ``objs`` (its first slot) and their convexity stored.  Returns how many."""
    n = 0
    for ob in objs:
        if ob is None or ob.type != 'MESH':
            continue
        if ob.data.materials:
            ob.data.materials[0] = mat
        else:
            ob.data.materials.append(mat)
        ob.active_material_index = 0
        if edges:
            mode = ob.mode
            try:
                if mode == 'EDIT':
                    bpy.ops.object.mode_set(mode='OBJECT')
                store_curvature(ob.data)
            finally:
                if mode == 'EDIT':
                    bpy.ops.object.mode_set(mode='EDIT')
        n += 1
    return n


def _targets(context):
    obs = [o for o in context.selected_objects if o.type == 'MESH']
    ob = context.active_object
    if ob is not None and ob.type == 'MESH' and ob not in obs:
        obs.append(ob)
    return obs


class MCH_OT_mech_shader_apply(bpy.types.Operator):
    """A new Mech Shader material on the selected meshes (the preset shown), their edges / crevices measured"""
    bl_idname = 'mch.mech_shader_apply'
    bl_label = 'Apply Mech Shader'
    bl_options = {'REGISTER', 'UNDO'}
    preset: StringProperty(default='')

    def execute(self, context):
        obs = _targets(context)
        if not obs:
            self.report({'WARNING'}, 'Mech Shader: select a mesh')
            return {'CANCELLED'}
        cur = active_mech(context)
        preset = self.preset or (getattr(cur, KEY).preset if cur is not None else
                                 context.scene.mch_mech_preset)
        mat = new_material(preset)
        n = assign(context, obs, mat)
        _look(context)
        self.report({'INFO'}, f'Mech Shader "{mat.name}" on {n} mesh(es)')
        return {'FINISHED'}


class MCH_OT_mech_shader_step(bpy.types.Operator):
    """Next / previous preset of this list (the material changes at once)"""
    bl_idname = 'mch.mech_shader_step'
    bl_label = 'Mech Shader Step'
    bl_options = {'REGISTER', 'UNDO'}
    prop: StringProperty(default='preset')
    step: bpy.props.IntProperty(default=1)

    def execute(self, context):
        mat = active_mech(context)
        if mat is None:
            if self.prop != 'preset':
                return {'CANCELLED'}
            ids = PRESET_IDS
            sc = context.scene
            i = ids.index(sc.mch_mech_preset) if sc.mch_mech_preset in ids else 0
            sc.mch_mech_preset = ids[(i + self.step) % len(ids)]
            return bpy.ops.mch.mech_shader_apply(preset=sc.mch_mech_preset) if _targets(context) else {'FINISHED'}
        st = getattr(mat, KEY)
        items = [i.identifier for i in st.bl_rna.properties[self.prop].enum_items]
        cur = getattr(st, self.prop)
        setattr(st, self.prop, items[(items.index(cur) + self.step) % len(items)])
        return {'FINISHED'}


def users_of(mat):
    """The objects whose material slots hold ``mat``."""
    return [o for o in bpy.data.objects if any(sl.material == mat for sl in getattr(o, 'material_slots', ()))]


def unlink(context, objs, mat):
    """0.24.95 (user: "메테리얼 링크 끊는 버튼") ``objs`` get their own copy of ``mat`` (its settings as they are);
    the other parts keep ``mat``.  One copy shared by ``objs``.  A mesh shared with other objects (a linked copy)
    gets the copy on the object's slot, so the others stay.  Returns (the copy or None, parts moved, parts left)."""
    objs = [o for o in objs if o is not None and any(sl.material == mat for sl in o.material_slots)]
    others = [o for o in users_of(mat) if o not in objs]
    if not objs or not others:
        return None, len(objs), len(others)
    new = mat.copy()
    for ob in objs:
        shared = ob.data is not None and ob.data.users > 1 and any(o.data == ob.data for o in others)
        for sl in ob.material_slots:
            if sl.material != mat:
                continue
            if shared:
                sl.link = 'OBJECT'
            sl.material = new
    return new, len(objs), len(others)


class MCH_OT_mech_shader_unlink(bpy.types.Operator):
    """The selected parts get their own copy of this material (its settings as they are) - changing it no longer
    changes the other parts that had the same material"""
    bl_idname = 'mch.mech_shader_unlink'
    bl_label = 'Unlink Material'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        from . import creature_shader as cs
        mat = active_mech(context) or cs.active_creature(context)          # (0.24.95 a Creature material too)
        if mat is None:
            self.report({'WARNING'}, 'Unlink: the active part has no Mech / Creature material')
            return {'CANCELLED'}
        new, moved, left = unlink(context, _targets(context), mat)
        if new is None:
            self.report({'INFO'}, f'Unlink: "{mat.name}" is used by the selected part(s) only - already its own')
            return {'CANCELLED'}
        self.report({'INFO'}, f'Unlink: {moved} part(s) now use "{new.name}", {left} keep "{mat.name}"')
        return {'FINISHED'}


class MCH_OT_mech_bevel(bpy.types.Operator):
    """Round the edges in the shading (Cycles' Bevel): Off / Small / Medium / Large - then the Radius and Samples
    sliders fine-tune it.  Material Preview (EEVEE) shows the edges sharp"""
    bl_idname = 'mch.mech_bevel'
    bl_label = 'Shading Bevel'
    bl_options = {'REGISTER', 'UNDO'}
    preset: EnumProperty(items=[(k, n, '') for k, n, _r, _s in BEVEL_PRESETS], default='MEDIUM')

    @classmethod
    def poll(cls, context):
        return active_mech(context) is not None

    def execute(self, context):
        st = getattr(active_mech(context), KEY)
        _k, name, radius, samples = next(p for p in BEVEL_PRESETS if p[0] == self.preset)
        st.bevel_samples = samples
        st.bevel_radius = radius
        self.report({'INFO'}, f'Bevel: {name}' + (f' ({radius * 1000:.0f} mm)' if radius else ''))
        return {'FINISHED'}


class MCH_OT_mech_shader_edges(bpy.types.Operator):
    """Measure the edges and crevices again (after the mesh changed): edge wear, rust and dirt follow them"""
    bl_idname = 'mch.mech_shader_edges'
    bl_label = 'Update Edges'
    bl_options = {'REGISTER', 'UNDO'}
    smooth: bpy.props.IntProperty(default=4, min=0, max=60)

    def execute(self, context):
        n = 0
        for ob in _targets(context):
            mode = ob.mode
            if mode == 'EDIT':
                bpy.ops.object.mode_set(mode='OBJECT')
            store_curvature(ob.data, smooth=self.smooth)
            if mode == 'EDIT':
                bpy.ops.object.mode_set(mode='EDIT')
            n += 1
        self.report({'INFO'}, f'Mech Shader: edges measured on {n} mesh(es)')
        return {'FINISHED'}


def _look(context):
    """The viewport in Material Preview (the shader shows) - only when it is in Solid."""
    for sp in _views(context):
        if sp.shading.type == 'SOLID':
            sp.shading.type = 'MATERIAL'


def _views(context):
    screen = getattr(context, 'screen', None)
    for area in screen.areas if screen else []:
        if area.type == 'VIEW_3D':
            for sp in area.spaces:
                if sp.type == 'VIEW_3D':
                    yield sp


# -----------------------------------------------------------------------------
# HDRI: one of Blender's own studio-light worlds (datafiles/studiolights/world/*.exr) as the scene's world
# -----------------------------------------------------------------------------

WORLD = 'MCH HDRI'
USER = 'U:'                 # the HDRI list: 'U:<file>' a file in the user's HDRI folder, '<file>' a built-in one
HDRI_EXT = ('.exr', '.hdr', '.jpg', '.jpeg', '.png', '.tif', '.tiff')
BLUR_IMAGE = 'MCH HDRI blur'
_HDRI_ITEMS = []
_HDRI_KEPT = []             # (old item lists: Blender may still hold their strings)
_HDRI_KEY = [None]


def hdri_dir():
    return bpy.utils.system_resource('DATAFILES', path=os.path.join('studiolights', 'world')) or ''


# 0.24.95 the add-on's own sci-fi HDRIs (user: "HDRI 도 만들어 줘 빨리! 배경보다도 라이팅"): lighting set-ups for
# hard-surface work made by tools_dev/make_scifi_hdris.py - 'M:<file>' in the HDRI list
MECHA = 'M:'
MECHA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hdris')
MECHA_HDRIS = (('scifi_studio', 'Sci-Fi Studio'), ('hangar_bay', 'Hangar Bay'), ('ship_corridor', 'Ship Corridor'),
               ('neon_lab', 'Neon Lab'), ('orbital_window', 'Orbital Window'), ('red_alert', 'Red Alert'),
               ('reactor_core', 'Reactor Core'), ('landing_pad', 'Landing Pad'))
MECHA_GROUP = 'Sci-Fi Lighting'


def mecha_hdri_files():
    """[(file, name)] of the add-on's own HDRIs that are there."""
    return [(k + '.exr', n) for k, n in MECHA_HDRIS if os.path.isfile(os.path.join(MECHA_DIR, k + '.exr'))]


def user_hdri_dir():
    """The user's HDRI folder (add-on preferences, HDRI Folder; 0.24.95 user: "hdri 파일은 다운받아서 폴더에 넣어
    놓고 그거 연결해서 불러오게") - '' when not set or missing."""
    from .workspace_ui import pref
    d = pref('hdri_folder', '') or ''
    d = bpy.path.abspath(d) if d else ''
    return d if d and os.path.isdir(d) else ''


def hdri_files():
    try:
        return sorted(f for f in os.listdir(hdri_dir()) if f.lower().endswith(('.exr', '.hdr')))
    except OSError:
        return []


_SCAN = {'dir': None, 'time': 0.0, 'files': [], 'sig': None, 'full': 0.0}
SCAN_EVERY = 2.0              # (seconds: the folders' change times are looked at at most this often - the list is asked a lot)
SCAN_FULL = 30.0              # (seconds: the whole tree walked again at most this often when no folder says it changed -
#                                a disk whose change times are coarse)
SCAN_MAX = 5000               # (files at most)


def _pic_size(path):
    """(width, height) of a .png / .jpg / .tif from its header (nothing loaded), None when it cannot tell."""
    import struct
    try:
        with open(path, 'rb') as f:
            head = f.read(26)
            if head[:8] == b'\x89PNG\r\n\x1a\n':
                return struct.unpack('>II', head[16:24])
            if head[:2] == b'\xff\xd8':
                f.seek(2)
                while True:
                    m = f.read(2)
                    if len(m) < 2 or m[0] != 0xFF:
                        return None
                    if m[1] in (0xD8, 0x01) or 0xD0 <= m[1] <= 0xD7:
                        continue
                    ln = struct.unpack('>H', f.read(2))[0]
                    if m[1] in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                        h, w = struct.unpack('>xHH', f.read(5))
                        return w, h
                    f.seek(ln - 2, 1)
            if head[:4] in (b'II*\x00', b'MM\x00*'):
                e = '<' if head[:2] == b'II' else '>'
                f.seek(struct.unpack(e + 'I', head[4:8])[0])
                n = struct.unpack(e + 'H', f.read(2))[0]
                dims = {}
                for _i in range(n):
                    tag, typ, _cnt, val = struct.unpack(e + 'HHI4s', f.read(12))
                    if tag in (256, 257):
                        dims[tag] = struct.unpack(e + ('H' if typ == 3 else 'I'), val[:2 if typ == 3 else 4])[0]
                if 256 in dims and 257 in dims:
                    return dims[256], dims[257]
    except (OSError, struct.error):
        return None
    return None


_PANO = {}


def _is_panorama(path):
    """An HDRI file (.hdr / .exr), or a picture shaped like a panorama (2:1, at least 512 wide) - the previews and
    photos kept next to HDRIs are not (0.24.95 user: "hdri 폴더에 이미지들까지 다 불러와져서 이상한 거 다 들어왔어")."""
    if path.lower().endswith(('.hdr', '.exr')):
        return True
    try:
        key = (path, os.stat(path).st_mtime)
    except OSError:
        return False
    if key not in _PANO:
        wh = _pic_size(path)
        _PANO[key] = bool(wh) and wh[0] >= 512 and abs(wh[0] - 2 * wh[1]) <= max(2, wh[0] // 100)
    return _PANO[key]


def hidden_hdris():
    """The user's HDRIs taken out of the list (Remove): their paths in the folder."""
    from .workspace_ui import pref
    return {ln for ln in (pref('hdri_hidden', '') or '').split('\n') if ln}


def _scan_user_hdris(d):
    """Every HDRI in ``d`` and the folders inside it, any depth (0.24.95 user: "폴더 안에 다 분류가 되어 있는데 일일이
    클릭하기 귀찮아서 그 폴더 안에 있는 거 감지해서 들어가게"): paths relative to ``d`` ('/' between folders), folder
    by folder; hidden folders (a name starting with .) left out.  Returns (files, the folders' change times)."""
    from .workspace_ui import pref
    out, sig = [], []
    all_pics = bool(pref('hdri_all_images', False))
    for root, dirs, files in os.walk(d):
        dirs[:] = sorted(x for x in dirs if not x.startswith('.'))
        try:
            sig.append((root, os.stat(root).st_mtime))
        except OSError:
            pass
        rel = os.path.relpath(root, d)
        rel = '' if rel == '.' else rel.replace(os.sep, '/') + '/'
        for f in sorted(files):
            if f.lower().endswith(HDRI_EXT) and not f.startswith('.') and (all_pics or _is_panorama(os.path.join(root, f))):
                out.append(rel + f)
                if len(out) >= SCAN_MAX:
                    return out, tuple(sig)
    return out, tuple(sig)


def user_hdri_files():
    """The user's HDRIs: paths relative to the HDRI folder - the folders inside it too (looked through again when
    one of them changed, at most every SCAN_EVERY seconds)."""
    import time
    d = user_hdri_dir()
    if not d:
        return []
    now = time.monotonic()
    if _SCAN['dir'] == d and now - _SCAN['time'] < SCAN_EVERY:
        return _SCAN['files']
    if _SCAN['dir'] == d and _SCAN['sig'] is not None and now - _SCAN['full'] < SCAN_FULL and _unchanged(_SCAN['sig']):
        _SCAN['time'] = now                   # (0.24.95 "캐무거워": no folder changed - not walked again; a big tree of
        return _SCAN['files']                 #  HDRIs was listed whole every 2 s)
    try:
        files, sig = _scan_user_hdris(d)
    except OSError:
        files, sig = [], None
    hidden = hidden_hdris()
    files = [f for f in files if f not in hidden]
    if files == _SCAN['files'] and _SCAN['dir'] == d:
        files = _SCAN['files']                # (the same list: the HDRI list is not made again)
    _SCAN.update(dir=d, time=now, files=files, sig=sig, full=now)
    return files


def _unchanged(sig):
    """The folders of the last walk still have the change times they had (a file or folder added / removed changes
    its folder's)."""
    for root, mt in sig:
        try:
            if os.stat(root).st_mtime != mt:
                return False
        except OSError:
            return False
    return True


def rescan():
    _SCAN['time'] = 0.0
    _SCAN['sig'] = None
    _HDRI_KEY[0] = None


def _set_hidden(names):
    from .workspace_ui import prefs
    pr = prefs()
    if pr is None:
        raise RuntimeError('the Mecha Lab preferences are not available')
    pr.hdri_hidden = '\n'.join(sorted(names))
    rescan()


def remove_hdri(context, ident):
    """Take one of the user's HDRIs out of the list (its file is not touched); the list moves on to the next one.
    Returns its name."""
    if not ident.startswith(USER):
        raise RuntimeError('only your own HDRIs (*) can be removed from the list - Blender\'s built-in ones stay')
    ids = [i[0] for i in _hdri_items(None, context)]
    nxt = None
    if ident in ids:
        k = ids.index(ident)
        rest = ids[k + 1:] + ids[:k][::-1]
        nxt = next((i for i in rest if i != ident), None)
    _set_hidden(hidden_hdris() | {ident[len(USER):]})
    sc = context.scene
    if sc.mch_mech_hdri == ident or sc.mch_mech_hdri not in [i[0] for i in _hdri_items(None, context)]:
        new = [i[0] for i in _hdri_items(None, context)]
        sc.mch_mech_hdri = nxt if nxt in new else new[0]
    return ident[len(USER):]


def remove_all_hdris(context):
    """Every HDRI of the user's folder out of the list: the folder is let go (Choose Folder again brings them
    back); no file is touched.  Returns how many went."""
    from .workspace_ui import prefs
    n = len(user_hdri_files())
    pr = prefs()
    if pr is None:
        raise RuntimeError('the Mecha Lab preferences are not available')
    pr.hdri_folder = ''
    pr.hdri_hidden = ''
    rescan()
    sc = context.scene
    ids = [i[0] for i in _hdri_items(None, context)]
    if sc.mch_mech_hdri not in ids:
        sc.mch_mech_hdri = ids[0]
    return n


def restore_hdris():
    """The removed HDRIs back in the list."""
    n = len(hidden_hdris())
    _set_hidden(set())
    return n


def hdri_group(ident):
    """The folder (inside the user's HDRI folder) an HDRI list entry is in: '' at its top or a built-in one."""
    if not ident.startswith(USER):
        return ''
    rel = ident[len(USER):]
    return rel.rsplit('/', 1)[0] if '/' in rel else ''


def hdri_path(ident):
    """The file of HDRI list entry ``ident``."""
    if ident.startswith(USER):
        d = user_hdri_dir()
        return os.path.normpath(os.path.join(d, *ident[len(USER):].split('/'))) if d else ''
    if ident.startswith(MECHA):
        return os.path.join(MECHA_DIR, ident[len(MECHA):])
    return os.path.join(hdri_dir(), ident)


def _hdri_items(self, context):
    import zlib
    d = user_hdri_dir()
    files = user_hdri_files()
    stamp = (d, tuple(files))
    if _HDRI_KEY[0] != stamp or not _HDRI_ITEMS:
        if _HDRI_ITEMS:
            _HDRI_KEPT.append(list(_HDRI_ITEMS))
        _HDRI_ITEMS.clear()
        builtin = hdri_files()

        def num(ident):                       # (stable: files come and go; Blender's first HDRI is 0 - a scene that
            if builtin and ident == builtin[0]:   # never picked one shows it, not a blank list and a warning per look)
                return 0
            return (zlib.crc32(ident.encode()) & 0x7fffffff) or 1
        for f in files:                       # (in the folders inside it too: '* Folder / Name')
            ident = USER + f
            label = '* ' + ' / '.join(os.path.splitext(f)[0].split('/'))
            _HDRI_ITEMS.append((ident, label, hdri_path(ident), 'FILE_IMAGE', num(ident)))
        for f, name in mecha_hdri_files():    # (0.24.95 the add-on's own sci-fi lighting, before Blender's)
            ident = MECHA + f
            _HDRI_ITEMS.append((ident, name, f'Mecha Lab sci-fi lighting: {name}', 'LIGHT', num(ident)))
        for f in builtin:
            _HDRI_ITEMS.append((f, os.path.splitext(f)[0].title(), f'Blender\'s built-in HDRI {f}', 'WORLD', num(f)))
        if not _HDRI_ITEMS:
            _HDRI_ITEMS.append(('NONE', 'None', 'No HDRI found', 'ERROR', 0))
        _HDRI_KEY[0] = stamp
    return _HDRI_ITEMS


# --- HDRI previews (0.24.95 user: "hdri 도 미리 보기 넣어 줘") ----------------------------------------------------
# (0.24.95 user: "hdri 뭉탱이로 불러왔더니 캐무거워": a preview is made in a second Blender (``hdri_thumbs.py``) - the
#  window's Blender never reads a whole HDRI for it - and kept in the add-on's own folder for the next session; only
#  the previews of the folders open on the HDRI page are asked for)
HDRI_THUMB = (256, 128)
ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mech_icons')
_THUMB_QUEUE = []                 # [(source, out)] waiting
_THUMB_FAILED = set()
_THUMB_JOB = {}                   # the worker running: proc, outs, seen, list, log


def make_hdri_thumb(src_path, out_path, size=HDRI_THUMB):
    """A small picture of HDRI ``src_path`` (the whole panorama, PNG): made small by Blender, its brightness set
    by its mean (a dark night HDRI still shows), tone mapped, sRGB."""
    from . import hdri_thumbs
    return hdri_thumbs.make_thumb(src_path, out_path, size)


def thumb_dir():
    """Where the previews of the user's HDRIs are kept: the add-on's own folder (Blender's extension user folder -
    kept for the next session; the user's HDRI folder and Blender's settings are not touched), else Blender's
    temporary folder."""
    import tempfile
    try:
        d = bpy.utils.extension_path_user(__package__, path='hdri_thumbs', create=True)
    except (AttributeError, ValueError, TypeError, OSError, RuntimeError):
        d = os.path.join(bpy.app.tempdir or tempfile.gettempdir(), 'mch_hdri_thumbs')
        os.makedirs(d, exist_ok=True)
    return d


def _thumb_out(path):
    import zlib
    try:
        info = os.stat(path)
    except OSError:
        return None
    key = zlib.crc32(f'{path}|{info.st_mtime}|{info.st_size}'.encode()) & 0xffffffff
    return os.path.join(thumb_dir(), f'{key:08x}.png')


def hdri_icon(ident):
    """'file:<png>' of an HDRI's preview - Blender's own come with the add-on, the user's are made once (in a second
    Blender, off the window); '' until it is there."""
    if ident.startswith(MECHA):                       # (0.24.95 made with them: tools_dev/make_scifi_hdris.py)
        p = os.path.join(ICON_DIR, 'hdri_mch_' + os.path.splitext(ident[len(MECHA):])[0] + '.png')
        return 'file:' + p if os.path.isfile(p) else ''
    if not ident.startswith(USER):
        p = os.path.join(ICON_DIR, 'hdri_' + os.path.splitext(ident)[0] + '.png')
        if os.path.isfile(p):
            return 'file:' + p
    return picture_icon(hdri_path(ident))


def picture_icon(path):
    """'file:<png>' of a small preview of picture ``path`` (made once in a second Blender, kept); '' until then."""
    out = _thumb_out(path)
    if out is None:
        return ''
    if os.path.isfile(out):
        return 'file:' + out
    if path in _THUMB_FAILED or os.path.isfile(out + '.fail'):
        _THUMB_FAILED.add(path)
        return ''
    if all(q[0] != path for q in _THUMB_QUEUE) and out not in _THUMB_JOB.get('outs', ()):
        _THUMB_QUEUE.append((path, out))
        if not bpy.app.timers.is_registered(_thumb_tick):
            bpy.app.timers.register(_thumb_tick, first_interval=0.1)
    return ''


def _redraw():
    try:
        from . import ui_bars
        ui_bars.bump()
        for w in bpy.context.window_manager.windows:
            for a in w.screen.areas:
                if a.type == 'VIEW_3D':
                    a.tag_redraw()
    except (AttributeError, ReferenceError, ImportError):
        pass


def _worker_cmd(list_path):
    """A second Blender in background mode (no user settings: factory start-up), or this python with the bpy
    module."""
    import sys
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hdri_thumbs.py')
    binary = bpy.app.binary_path
    if binary and os.path.basename(binary).lower().startswith('blender'):
        return [binary, '-b', '--factory-startup', '--threads', str(THUMB_THREADS), '--python', script, '--', list_path]
    return [sys.executable, script, list_path]


THUMB_THREADS = 1                 # (the preview worker: one core - the rest left to the window)


def thumbs_in_background():
    """Previews made in a second Blender: with a window (headless Blender makes them itself, one per tick, unless
    MECH_BG_FORCE asks for the worker - the tests)."""
    import sys
    if bpy.app.background and not os.environ.get('MECH_BG_FORCE'):
        return False
    return bool(bpy.app.binary_path) or bool(getattr(sys, 'executable', ''))


def _start_worker(jobs):
    import json
    import subprocess
    import tempfile
    d = tempfile.mkdtemp(prefix='mch_thumbs_')
    lst = os.path.join(d, 'list.json')
    with open(lst, 'w', encoding='utf-8') as f:
        json.dump(jobs, f)
    log = open(os.path.join(d, 'log.txt'), 'w')
    kw = {}
    if os.name == 'nt':                        # (no console window, below the window's Blender)
        kw['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(
            subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)
    try:
        proc = subprocess.Popen(_worker_cmd(lst), stdout=log, stderr=subprocess.STDOUT, cwd=d, **kw)
    except OSError as ex:
        log.close()
        print('Mech Shader: could not start the HDRI preview worker', ex)
        return False
    _THUMB_JOB.clear()
    _THUMB_JOB.update(proc=proc, outs=[o for _s, o in jobs], srcs=[s for s, _o in jobs], seen=set(), dir=d, log=log)
    return True


def _end_worker():
    j = dict(_THUMB_JOB)
    _THUMB_JOB.clear()
    try:
        j['log'].close()
    except (KeyError, OSError, ValueError):
        pass
    if j.get('outs'):
        # (a worker that stopped half-way - a file that crashed it: that one marked, not tried again)
        for src, out in zip(j['srcs'], j['outs']):
            if not os.path.isfile(out) and not os.path.isfile(out + '.fail'):
                if j['proc'].returncode not in (0, None):
                    _THUMB_FAILED.add(src)
                    try:
                        with open(out + '.fail', 'w', encoding='utf-8') as f:
                            f.write(f'{src}\nthe preview worker stopped on it\n')
                    except OSError:
                        pass
                break
    for f in ('list.json', 'log.txt'):
        try:
            os.remove(os.path.join(j.get('dir', ''), f))
        except OSError:
            pass
    try:
        os.rmdir(j.get('dir', ''))
    except OSError:
        pass


def cancel_thumbs():
    """Stop making previews (the worker killed, the queue emptied)."""
    _THUMB_QUEUE.clear()
    p = _THUMB_JOB.get('proc')
    if p is not None and p.poll() is None:
        try:
            p.kill()
            p.wait(timeout=5)
        except Exception:
            pass
    if _THUMB_JOB:
        _THUMB_JOB['outs'] = []
        _end_worker()


def thumbs_pending():
    """How many previews are still being made."""
    n = len(_THUMB_QUEUE)
    if _THUMB_JOB:
        n += sum(1 for o in _THUMB_JOB['outs'] if o not in _THUMB_JOB['seen'])
    return n


def _thumb_tick():
    """The worker watched (new previews: the panel redrawn); when it is done, the next batch.  Headless, or no
    worker: one preview per tick here (a big HDRI takes a moment to read)."""
    if _THUMB_JOB:
        new = [o for o in _THUMB_JOB['outs'] if o not in _THUMB_JOB['seen']
               and (os.path.isfile(o) or os.path.isfile(o + '.fail'))]
        if new:
            _THUMB_JOB['seen'].update(new)
            _redraw()
        if _THUMB_JOB['proc'].poll() is None:
            return 0.4
        _end_worker()
        _redraw()
    if not _THUMB_QUEUE:
        return None
    jobs = [(s, o) for s, o in _THUMB_QUEUE if not os.path.isfile(o) and s not in _THUMB_FAILED]
    _THUMB_QUEUE.clear()
    if not jobs:
        return None
    if thumbs_in_background() and _start_worker(jobs):
        return 0.4
    src, out = jobs[0]
    _THUMB_QUEUE.extend(jobs[1:])
    try:
        make_hdri_thumb(src, out)
    except (RuntimeError, OSError, ValueError, MemoryError) as ex:
        print('Mech Shader: no HDRI preview for', src, ex)
        _THUMB_FAILED.add(src)
    _redraw()
    return 0.05 if _THUMB_QUEUE else None


def _let_go(img):
    """0.24.95 ("캐무거워"): an HDRI the page loaded and nothing uses any more - removed, its pixels freed (each HDRI
    looked at stayed in memory until the file was saved and opened again; a 16k one is over a gigabyte).  Images
    the user had in the file before are never removed."""
    try:
        if img is not None and img.get('mch_hdri_own') and img.users == 0:
            bpy.data.images.remove(img)
    except (ReferenceError, RuntimeError):
        pass


def hdri_world(scene):
    """The scene's world when it is the Mech Shader HDRI, else None."""
    w = scene.world
    return w if w is not None and w.get('mch_hdri') else None


def _blurred(src, amount, key):
    """A blurred copy of HDRI ``src`` for what the camera sees (0.24.95 user: "hdri 에 블러"): made small first by
    Blender (a big HDRI is not read whole), blurred round the panorama, kept in the .blend (packed)."""
    import numpy as np
    w0, h0 = src.size
    if not w0 or not h0:
        return None
    W = max(64, int(1024 * (1.0 - 0.7 * amount)))
    H = max(32, W // 2)
    tmp = src.copy()
    try:
        tmp.scale(W, H)
        px = np.empty(W * H * 4, np.float32)
        tmp.pixels.foreach_get(px)
    finally:
        bpy.data.images.remove(tmp)
    a = px.reshape(H, W, 4)
    if not src.is_float:                              # (an 8-bit panorama: sRGB to scene linear)
        rgb = a[..., :3]
        a[..., :3] = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    sigma = amount * W / 20.0
    if sigma > 0.3:
        fy = np.fft.fftfreq(H)[:, None]
        fx = np.fft.fftfreq(W)[None, :]
        g = np.exp(-2.0 * (np.pi * sigma) ** 2 * (fx ** 2 + (2.0 * fy) ** 2))
        for c in range(3):
            a[..., c] = np.maximum(np.real(np.fft.ifft2(np.fft.fft2(a[..., c]) * g)), 0.0)
    img = bpy.data.images.get(BLUR_IMAGE)
    if img is not None and (tuple(img.size) != (W, H) or not img.is_float):
        bpy.data.images.remove(img)
        img = None
    if img is None:
        img = bpy.data.images.new(BLUR_IMAGE, W, H, alpha=False, float_buffer=True)
    img.pixels.foreach_set(a.ravel())
    img['mch_blur_key'] = key
    try:
        img.file_format = 'OPEN_EXR'
        img.pack()
    except (RuntimeError, TypeError, AttributeError):
        pass
    return img


def hdri_sync(scene):
    """The HDRI world's image / strength / rotation / background blur from the scene's settings.  Returns the world
    or None."""
    w = hdri_world(scene)
    if w is None:
        return None
    nt = w.node_tree
    if not _world_current(w):                   # (an HDRI world made before the colour / the picture)
        _world_nodes(w)
        nt = w.node_tree
    env, bg, mp = nt.nodes.get('mch:env'), nt.nodes.get('mch:bg'), nt.nodes.get('mch:map')
    if env is None or bg is None or mp is None:
        return None
    path = hdri_path(scene.mch_mech_hdri)
    if path and os.path.isfile(path) and (env.image is None or os.path.normcase(bpy.path.abspath(env.image.filepath))
                                          != os.path.normcase(path)):
        old = env.image
        known = {i.name for i in bpy.data.images}
        img = bpy.data.images.load(path, check_existing=True)
        if img.name not in known:
            img['mch_hdri_own'] = True        # (loaded by the HDRI page: let go again when another is picked)
        env.image = img
        _let_go(old)
    bg.inputs['Strength'].default_value = scene.mch_mech_hdri_strength
    mp.inputs['Rotation'].default_value[2] = scene.mch_mech_hdri_rot
    w.cycles_visibility.camera = True          # (hidden: the camera sees the Background Colour - below)
    nt.nodes['mch:bg_hide'].outputs[0].default_value = 0.0 if scene.mch_mech_hdri_show else 1.0
    nt.nodes['mch:bg_color'].inputs['Color'].default_value = (*scene.mch_mech_hdri_bg_color, 1.0)
    _backdrop_sync(scene, nt)
    eb, on = nt.nodes.get('mch:env_blur'), nt.nodes.get('mch:blur_on')
    if eb is not None and on is not None:
        blur = float(scene.mch_mech_hdri_blur)
        on.outputs[0].default_value = 1.0 if blur > 0.0 and env.image is not None else 0.0
        if blur > 0.0 and env.image is not None:
            key = f'{env.image.name}|{blur:.3f}'
            if eb.image is None or eb.image.get('mch_blur_key') != key:
                eb.image = _blurred(env.image, blur, key)
    return w


def _world_nodes(w):
    """The HDRI world's nodes: the HDRI lights the scene, the camera sees it - or its blurred copy."""
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new('ShaderNodeTexCoord')
    mp = nt.nodes.new('ShaderNodeMapping')
    mp.name = 'mch:map'
    env = nt.nodes.new('ShaderNodeTexEnvironment')
    env.name = 'mch:env'
    eb = nt.nodes.new('ShaderNodeTexEnvironment')
    eb.name = 'mch:env_blur'
    lp = nt.nodes.new('ShaderNodeLightPath')
    on = nt.nodes.new('ShaderNodeValue')
    on.name = 'mch:blur_on'
    on.outputs[0].default_value = 0.0
    fac = nt.nodes.new('ShaderNodeMath')
    fac.operation = 'MULTIPLY'
    mix = nt.nodes.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.name = 'mch:blur_mix'
    bg = nt.nodes.new('ShaderNodeBackground')
    bg.name = 'mch:bg'
    # 0.24.95 (user: "hdri 에서 배경 안 보이게 할 때 내가 원하는 배경 색깔 선택하게") the background hidden: the camera
    # sees a colour of its own (Background Colour), the HDRI still lights the scene
    bgc = nt.nodes.new('ShaderNodeBackground')
    bgc.name = 'mch:bg_color'
    hide = nt.nodes.new('ShaderNodeValue')
    hide.name = 'mch:bg_hide'
    hide.outputs[0].default_value = 0.0
    hfac = nt.nodes.new('ShaderNodeMath')
    hfac.operation = 'MULTIPLY'
    smix = nt.nodes.new('ShaderNodeMixShader')
    smix.name = 'mch:bg_mix'
    out = nt.nodes.new('ShaderNodeOutputWorld')
    for i, n in enumerate((tc, mp, env, eb, lp, on, fac, mix, bg, bgc, hide, hfac, smix, out)):
        n.location = (-1500 + 200 * i, -120 * (i % 2))
    sock = {x.identifier: x for x in mix.inputs}
    nt.links.new(tc.outputs['Generated'], mp.inputs['Vector'])
    nt.links.new(mp.outputs['Vector'], env.inputs['Vector'])
    nt.links.new(mp.outputs['Vector'], eb.inputs['Vector'])
    nt.links.new(lp.outputs['Is Camera Ray'], fac.inputs[0])
    nt.links.new(on.outputs[0], fac.inputs[1])
    nt.links.new(fac.outputs[0], sock['Factor_Float'])
    nt.links.new(env.outputs['Color'], sock['A_Color'])
    nt.links.new(eb.outputs['Color'], sock['B_Color'])
    nt.links.new(next(o for o in mix.outputs if o.identifier == 'Result_Color'), bg.inputs['Color'])
    nt.links.new(lp.outputs['Is Camera Ray'], hfac.inputs[0])
    nt.links.new(hide.outputs[0], hfac.inputs[1])
    nt.links.new(hfac.outputs[0], smix.inputs[0])
    nt.links.new(bg.outputs['Background'], smix.inputs[1])
    nt.links.new(bgc.outputs['Background'], smix.inputs[2])
    nt.links.new(smix.outputs['Shader'], out.inputs['Surface'])
    # 0.24.95 (user: "배경 컬러 말고 내가 원하는 배경 이미지를 넣을 수 있게") the background hidden: a picture behind the
    # model - the frame's window coordinates, fitted (``backdrops.fit_scale``), the Colour round it (its alpha 0)
    bmap = nt.nodes.new('ShaderNodeMapping')
    bmap.name = 'mch:bgimg_map'
    bmap.vector_type = 'POINT'
    btex = nt.nodes.new('ShaderNodeTexImage')
    btex.name = 'mch:bgimg'
    btex.extension = 'CLIP'
    btex.interpolation = 'Linear'
    bal = nt.nodes.new('ShaderNodeMix')
    bal.data_type = 'RGBA'
    bal.name = 'mch:bgimg_alpha'
    bon = nt.nodes.new('ShaderNodeValue')
    bon.name = 'mch:bgimg_on'
    bon.outputs[0].default_value = 0.0
    bpick = nt.nodes.new('ShaderNodeMix')
    bpick.data_type = 'RGBA'
    bpick.name = 'mch:bgimg_pick'
    for i, n in enumerate((bmap, btex, bal, bon, bpick)):
        n.location = (-300 + 200 * i, -420)
    nt.links.new(tc.outputs['Window'], bmap.inputs['Vector'])
    nt.links.new(bmap.outputs['Vector'], btex.inputs['Vector'])
    sa = {x.identifier: x for x in bal.inputs}
    nt.links.new(btex.outputs['Alpha'], sa['Factor_Float'])
    # (0.24.95 user: "사진에 컬러램프 기능 넣어 주라 - 대비랑 색 같은 거 내가 조절"): Brightness / Contrast, then
    # (Colour Ramp on) the picture's light and dark mapped to the ramp's colours
    bbc = nt.nodes.new('ShaderNodeBrightContrast')
    bbc.name = 'mch:bgimg_bc'
    bbw = nt.nodes.new('ShaderNodeRGBToBW')
    bbw.name = 'mch:bgimg_bw'
    bramp = nt.nodes.new('ShaderNodeValToRGB')
    bramp.name = 'mch:bgimg_ramp'
    els = bramp.color_ramp.elements
    els[0].position, els[0].color = 0.0, (0.02, 0.022, 0.028, 1.0)
    els[1].position, els[1].color = 1.0, (0.92, 0.92, 0.92, 1.0)
    bron = nt.nodes.new('ShaderNodeValue')
    bron.name = 'mch:bgimg_ramp_on'
    bron.outputs[0].default_value = 0.0
    brm = nt.nodes.new('ShaderNodeMix')
    brm.data_type = 'RGBA'
    brm.name = 'mch:bgimg_rampmix'
    for i, n in enumerate((bbc, bbw, bramp, bron, brm)):
        n.location = (-300 + 200 * i, -680)
    nt.links.new(btex.outputs['Color'], bbc.inputs['Color'])
    nt.links.new(bbc.outputs['Color'], bbw.inputs['Color'])
    nt.links.new(bbw.outputs['Val'], bramp.inputs['Fac'])
    sr = {x.identifier: x for x in brm.inputs}
    nt.links.new(bron.outputs[0], sr['Factor_Float'])
    nt.links.new(bbc.outputs['Color'], sr['A_Color'])
    nt.links.new(bramp.outputs['Color'], sr['B_Color'])
    nt.links.new(next(o for o in brm.outputs if o.identifier == 'Result_Color'), sa['B_Color'])
    sp_ = {x.identifier: x for x in bpick.inputs}
    nt.links.new(bon.outputs[0], sp_['Factor_Float'])
    nt.links.new(next(o for o in bal.outputs if o.identifier == 'Result_Color'), sp_['B_Color'])
    nt.links.new(next(o for o in bpick.outputs if o.identifier == 'Result_Color'), bgc.inputs['Color'])


WORLD_NODES = ('mch:map', 'mch:env', 'mch:env_blur', 'mch:blur_on', 'mch:blur_mix', 'mch:bg', 'mch:bg_color',
               'mch:bg_hide', 'mch:bg_mix', 'mch:bgimg_map', 'mch:bgimg', 'mch:bgimg_alpha', 'mch:bgimg_on',
               'mch:bgimg_pick', 'mch:bgimg_bc', 'mch:bgimg_bw', 'mch:bgimg_ramp', 'mch:bgimg_ramp_on',
               'mch:bgimg_rampmix')


def _world_current(w):
    """The HDRI world has every node this version uses (else it is made anew)."""
    nt = w.node_tree
    return nt is not None and all(nt.nodes.get(n) is not None for n in WORLD_NODES)


def _backdrop_sync(scene, nt):
    """The picture behind the model (when the HDRI background is hidden and Background is Picture)."""
    from . import backdrops
    bmap, btex, bon = nt.nodes.get('mch:bgimg_map'), nt.nodes.get('mch:bgimg'), nt.nodes.get('mch:bgimg_on')
    bal, bpick = nt.nodes.get('mch:bgimg_alpha'), nt.nodes.get('mch:bgimg_pick')
    if None in (bmap, btex, bon, bal, bpick):
        return
    col = (*scene.mch_mech_hdri_bg_color, 1.0)
    {x.identifier: x for x in bal.inputs}['A_Color'].default_value = col
    {x.identifier: x for x in bpick.inputs}['A_Color'].default_value = col
    want = getattr(scene, 'mch_mech_hdri_bg_mode', 'COLOR') == 'IMAGE'
    path = backdrops.path(getattr(scene, 'mch_mech_hdri_bg_image', '')) if want else ''
    if path and os.path.isfile(path):
        old = btex.image
        if old is None or os.path.normcase(bpy.path.abspath(old.filepath)) != os.path.normcase(path):
            known = {i.name for i in bpy.data.images}
            img = bpy.data.images.load(path, check_existing=True)
            if img.name not in known:
                img['mch_hdri_own'] = True       # (loaded here: let go again when another is picked)
            btex.image = img
            _let_go(old)
        img = btex.image
        ia = (img.size[0] / img.size[1]) if img.size[0] and img.size[1] else backdrops.aspect(path)
        sx, sy = backdrops.fit_scale(backdrops.frame_aspect(scene), ia, scene.mch_mech_hdri_bg_fit)
        btex.extension = 'EXTEND' if scene.mch_mech_hdri_bg_fit == 'FILL' else 'CLIP'   # 0.24.141 depth of field edge
        bmap.inputs['Scale'].default_value = (sx, sy, 1.0)
        bmap.inputs['Location'].default_value = (0.5 - 0.5 * sx, 0.5 - 0.5 * sy, 0.0)
        bon.outputs[0].default_value = 1.0
        bbc, bron = nt.nodes.get('mch:bgimg_bc'), nt.nodes.get('mch:bgimg_ramp_on')
        if bbc is not None:
            bbc.inputs['Bright'].default_value = float(getattr(scene, 'mch_mech_hdri_bg_bright', 0.0))
            bbc.inputs['Contrast'].default_value = float(getattr(scene, 'mch_mech_hdri_bg_contrast', 0.0))
        if bron is not None:
            bron.outputs[0].default_value = 1.0 if getattr(scene, 'mch_mech_hdri_bg_ramp', False) else 0.0
    else:
        bon.outputs[0].default_value = 0.0


def set_hdri(context):
    """The scene's world becomes the HDRI (the one it had is remembered for Off); Material Preview shows it."""
    sc = context.scene
    path = hdri_path(sc.mch_mech_hdri)
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(path or sc.mch_mech_hdri)
    w = hdri_world(sc)
    if w is None:
        w = bpy.data.worlds.get(WORLD)
        if w is None or not w.get('mch_hdri'):
            w = bpy.data.worlds.new(WORLD)
        w['mch_hdri'] = 1
        w['mch_prev_world'] = sc.world.name if sc.world is not None else ''
        _world_nodes(w)
        sc.world = w
    elif not _world_current(w):
        _world_nodes(w)                               # (an HDRI world from before the blur / colour: its nodes anew)
    hdri_sync(sc)
    for sp in _views(context):
        if sp.shading.type == 'SOLID':
            sp.shading.type = 'MATERIAL'
        sp.shading.use_scene_world = True
    return w


def hdri_off(context):
    """The world the scene had before Set HDRI back; Material Preview back on its own studio light."""
    sc = context.scene
    w = hdri_world(sc)
    if w is None:
        return False
    sc.world = bpy.data.worlds.get(w.get('mch_prev_world', '')) or None
    for sp in _views(context):
        sp.shading.use_scene_world = False
    return True


def _hdri_update(self, context):
    hdri_sync(context.scene)


class MCH_OT_mech_hdri(bpy.types.Operator):
    """Light the scene with one of Blender's built-in HDRIs (the scene's world becomes it; Off gives the old one
back).  The arrows step to the next HDRI"""
    bl_idname = 'mch.mech_hdri'
    bl_label = 'Set HDRI'
    bl_options = {'REGISTER', 'UNDO'}
    action: EnumProperty(items=[('SET', 'Set', ''), ('OFF', 'Off', '')], default='SET')
    step: bpy.props.IntProperty(default=0)
    ident: StringProperty(default='', options={'SKIP_SAVE'})      # (0.24.95 a preview clicked: that HDRI)

    def execute(self, context):
        sc = context.scene
        if self.ident and self.action == 'SET':
            if self.ident not in [i[0] for i in _hdri_items(None, context)]:
                self.report({'WARNING'}, f'HDRI: {self.ident} is not in the list')
                return {'CANCELLED'}
            sc.mch_mech_hdri = self.ident
        if self.action == 'OFF':
            if not hdri_off(context):
                self.report({'INFO'}, 'HDRI: the scene\'s world is not the Mech Shader HDRI')
            return {'FINISHED'}
        if self.step:
            ids = [i[0] for i in _hdri_items(None, context)]
            cur = sc.mch_mech_hdri
            sc.mch_mech_hdri = ids[((ids.index(cur) if cur in ids else 0) + self.step) % len(ids)]
        try:
            set_hdri(context)
        except FileNotFoundError as ex:
            self.report({'WARNING'}, f'HDRI: not found ({ex})')
            return {'CANCELLED'}
        return {'FINISHED'}


def _row(layout, data, prop, label=None, map_slot=None):
    r = layout.row(align=True)
    r.operator('mch.mech_shader_step', text='', icon='TRIA_LEFT').prop = prop
    op = r.operator('mch.mech_shader_step', text='', icon='TRIA_RIGHT')
    op.prop = prop
    op.step = 1
    r.prop(data, prop, text=label or '')
    return r


def _map_row(layout, st, slot):
    """[<] [>] the map's name: a step swaps the map at once."""
    r = layout.row(align=True)
    a = r.operator('mch.mech_shader_step', text='', icon='TRIA_LEFT')
    a.prop, a.step = MAP_PROPS[slot], -1
    nxt = r.operator('mch.mech_shader_step', text='', icon='TRIA_RIGHT')
    nxt.prop, nxt.step = MAP_PROPS[slot], 1
    r.prop(st, MAP_PROPS[slot], text=MAPS[slot][0])


def draw(layout, context):
    sc = context.scene
    box = layout.box()
    box.label(text='Mech Shader', icon='MATERIAL')
    mat = active_mech(context)
    if mat is None:
        r = box.row(align=True)
        left = r.operator('mch.mech_shader_step', text='', icon='TRIA_LEFT')
        left.prop, left.step = 'preset', -1
        right = r.operator('mch.mech_shader_step', text='', icon='TRIA_RIGHT')
        right.prop, right.step = 'preset', 1
        r.prop(sc, 'mch_mech_preset', text='')
        box.operator('mch.mech_shader_apply', icon='CHECKMARK').preset = ''
        from . import material_overlay as mo
        if mo.user_material(context) is not None:        # (0.24.95 ours over the user's own material)
            op = box.operator('mch.material_over', icon='NODE_MATERIAL')
            op.kind, op.preset = 'MECH', ''
        box.label(text='Select meshes, then Apply (or step the preset)')
        return
    st = getattr(mat, KEY)
    r = box.row(align=True)
    left = r.operator('mch.mech_shader_step', text='', icon='TRIA_LEFT')
    left.prop, left.step = 'preset', -1
    right = r.operator('mch.mech_shader_step', text='', icon='TRIA_RIGHT')
    right.prop, right.step = 'preset', 1
    r.prop(st, 'preset', text='')
    box.label(text=mat.name)
    col = box.column(align=True)                     # (the surface itself: 0.24.95 user: "베이스 컬러, 러프니스, 메탈릭,
    col.label(text='Surface', icon='SHADING_RENDERED')                                     # 유리 재질, 알파 다 만질 수 있게")
    col.prop(st, 'base_color')
    r = col.row(align=True)
    for p_, t_ in (('base_hue', 'Hue'), ('base_sat', 'Sat'), ('base_val', 'Val')):
        r.prop(st, p_, text=t_, slider=True)
    col.prop(st, 'metallic', slider=True)
    col.prop(st, 'roughness', slider=True)
    r = col.row(align=True)                          # (0.24.95 the shading Bevel - Cycles)
    for k_, n_, _r, _s in BEVEL_PRESETS:
        r.operator('mch.mech_bevel', text=n_, depress=bevel_preset(st) == k_).preset = k_
    r = col.row(align=True)
    r.prop(st, 'bevel_radius', text='Bevel')
    r.prop(st, 'bevel_samples', text='Samples')
    col.prop(st, 'glass', slider=True)
    if st.glass > 0.0:
        col.prop(st, 'ior', slider=True)
    col.prop(st, 'alpha', slider=True)
    col.prop(st, 'coat', slider=True)
    col.prop(st, 'aniso', slider=True)
    col = box.column(align=True)
    _map_row(col, st, 'base')
    col.prop(st, 'h_base', slider=True)
    col.prop(st, 'variation', slider=True)
    for slot, amount, extra, after, height in (
            ('rough', 'rough_amount', (), (), None),
            ('chip', 'edge_wear', ('paint', 'paint_color', 'paint_rough', 'paint_pattern', 'primer', 'primer_color'),
             ('chip_follow', 'chip_reach', 'chip_soft', 'chip_breakup', 'chip_scale', 'edge_mat', 'edge_color',
              'edge_metal', 'edge_rough', 'edge_polish'), 'h_chip'),
            ('scratch', 'scratches', ('scratch_color', 'scratch_tint'), (), 'h_scratch'),
            ('rust', 'rust', ('rust_scratch', 'rust_color'), (), 'h_rust'),
            ('dirt', 'dirt', ('dirt_color',), ('dirt_top', 'dirt_low', 'dust', 'dust_color', 'streaks'), 'h_dirt'),
            ('snow', 'snow', (), ('snow_soft',), 'h_snow'),
            ('emit', 'emission', ('emit_color',), (), None), ('weave', 'cloth', (), (), 'h_weave')):
        sub = box.column(align=True)
        if slot == 'chip':                            # 0.24.95 Edge Wear presets
            rw = sub.row(align=True)
            a = rw.operator('mch.mech_shader_step', text='', icon='TRIA_LEFT')
            a.prop, a.step = 'wear_preset', -1
            nx = rw.operator('mch.mech_shader_step', text='', icon='TRIA_RIGHT')
            nx.prop, nx.step = 'wear_preset', 1
            rw.prop(st, 'wear_preset', text='')
        for e in extra:
            sub.prop(st, e, slider=not e.endswith('color'))
        sub.prop(st, amount, slider=True)
        for e in after:
            sub.prop(st, e, slider=not e.endswith('color'))
        _map_row(sub, st, slot)
        if slot == 'chip':
            sub.prop(st, 'edge_map')
        if height:
            sub.prop(st, height, slider=True)
    col = box.column(align=True)
    col.prop(st, 'bump', slider=True)
    col.prop(st, 'ao', slider=True)
    col.prop(st, 'map_scale')
    col.prop(st, 'edge_width')
    r = box.row(align=True)
    r.operator('mch.mech_shader_unlink', text='Unlink', icon='UNLINKED')    # 0.24.95 its own copy
    r.operator('mch.mech_shader_edges', icon='MOD_EDGESPLIT')
    r.operator('mch.mech_shader_apply', text='New Copy', icon='DUPLICATE').preset = st.preset
    # (0.24.137 the HDRI list gone; 0.24.142 the background has its own panel at the top of the tab: bg_color)


def draw_background(layout, context):
    """0.24.137 the background box; 0.24.142 drawn by the sidebar's own Background panel (bg_color.draw_panel)."""
    from . import bg_color
    box = layout.box()
    box.label(text='Background' + (' (on)' if bg_color.on(context.scene) else ''), icon='WORLD')
    bg_color.draw_panel(box, context)


def draw_hdri(layout, context):
    sc = context.scene
    box = layout.box()
    on = hdri_world(sc) is not None
    box.label(text='HDRI' + (' (on)' if on else ''), icon='WORLD')
    r = box.row(align=True)
    a = r.operator('mch.mech_hdri', text='', icon='TRIA_LEFT')
    a.action, a.step = 'SET', -1
    b = r.operator('mch.mech_hdri', text='', icon='TRIA_RIGHT')
    b.action, b.step = 'SET', 1
    r.prop(sc, 'mch_mech_hdri', text='')
    from .workspace_ui import prefs
    pr = prefs()
    if pr is not None:
        box.prop(pr, 'hdri_folder', text='Folder')
    col = box.column(align=True)
    col.prop(sc, 'mch_mech_hdri_strength')
    col.prop(sc, 'mch_mech_hdri_rot')
    col.prop(sc, 'mch_mech_hdri_blur', slider=True)
    col.prop(sc, 'mch_mech_hdri_show')
    if not sc.mch_mech_hdri_show:
        col.prop(sc, 'mch_mech_hdri_bg_mode', expand=True)
        if sc.mch_mech_hdri_bg_mode == 'IMAGE':
            col.prop(sc, 'mch_mech_hdri_bg_fit', expand=True)
            col.prop(sc, 'mch_mech_hdri_bg_bright')
            col.prop(sc, 'mch_mech_hdri_bg_contrast')
            col.prop(sc, 'mch_mech_hdri_bg_ramp')
            w_ = hdri_world(sc)
            rn = w_.node_tree.nodes.get('mch:bgimg_ramp') if w_ is not None and w_.node_tree else None
            if sc.mch_mech_hdri_bg_ramp and rn is not None:
                col.template_color_ramp(rn, 'color_ramp', expand=True)
        col.prop(sc, 'mch_mech_hdri_bg_color')
    r = box.row(align=True)
    r.operator('mch.mech_hdri', text='Set HDRI', icon='WORLD').action = 'SET'
    r.operator('mch.mech_hdri', text='Off', icon='X').action = 'OFF'


class MCH_PT_mech_shader(bpy.types.Panel):
    bl_idname = 'MCH_PT_mech_shader'
    bl_label = 'Mech Shader'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Mecha Lab'
    bl_order = 80

    @classmethod
    def poll(cls, context):
        from . import tool_state as ts
        return context.mode in {'OBJECT', 'SCULPT'} and ts.sidebar_select(context)

    def draw(self, context):
        draw(self.layout, context)


CLASSES = (MCH_PG_MechShader, MCH_OT_mech_shader_apply, MCH_OT_mech_shader_step, MCH_OT_mech_bevel, MCH_OT_mech_shader_edges,
           MCH_OT_mech_shader_unlink, MCH_OT_mech_hdri, MCH_PT_mech_shader)
SCENE_PROPS = ('mch_mech_preset', 'mch_mech_hdri', 'mch_mech_hdri_strength', 'mch_mech_hdri_rot',
               'mch_mech_hdri_show', 'mch_mech_hdri_blur', 'mch_mech_hdri_bg_color', 'mch_map_scale', 'mch_obj_scale')


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    from . import mech_shader_ui                      # 0.24.95 the Material page of the Mecha Lab side panel
    mech_shader_ui.register()
    from . import backdrops                           # 0.24.95 a picture behind the model
    backdrops.register()
    bpy.types.Material.mch_mech = PointerProperty(type=MCH_PG_MechShader)
    T = bpy.types.Scene
    T.mch_mech_preset = EnumProperty(name='Mech Shader Preset', items=[(k, n, n) for k, n, _s in PRESETS],
                                     default='STEEL')
    # 0.24.95 (user: "한 프로젝트 할 때는 전부 비슷한 스케일일 거 아니야 - 그거 전체적으로 조정 못 해?")
    T.mch_map_scale = FloatProperty(name='Project Scale', default=1.0, min=0.05, max=20.0, update=_project_update,
                                    description='Every Mech / Creature material\'s maps in this file at once (x each '
                                    'material\'s own Map Scale; bigger = finer)')
    T.mch_obj_scale = bpy.props.BoolProperty(name='Follow Object Scale', default=True, update=_project_update,
                                             description='A part scaled up (its object scale) shows its maps as big '
                                             'as one not scaled - one map size over the whole project')
    T.mch_mech_hdri = EnumProperty(name='HDRI', items=_hdri_items, update=_hdri_update,
                                   description='Blender\'s built-in HDRIs (Set HDRI makes it the scene\'s world)')
    T.mch_mech_hdri_strength = FloatProperty(name='Strength', default=1.0, min=0.0, soft_max=5.0,
                                             update=_hdri_update)
    T.mch_mech_hdri_rot = FloatProperty(name='Rotation', subtype='ANGLE', default=0.0, update=_hdri_update)
    T.mch_mech_hdri_blur = FloatProperty(name='Background Blur', default=0.0, min=0.0, max=1.0, subtype='FACTOR',
                                         update=_hdri_update,
                                         description='The HDRI behind the model blurred (the lighting stays sharp)')
    T.mch_mech_hdri_show = bpy.props.BoolProperty(name='Show Background', default=True,
                                                  update=_hdri_update,
                                                  description='The camera sees the HDRI behind the model (off: the '
                                                  'Background Colour instead - the HDRI still lights the model)')
    T.mch_mech_hdri_bg_color = bpy.props.FloatVectorProperty(
        name='Background Colour', subtype='COLOR', size=3, min=0.0, max=1.0, default=(0.18, 0.18, 0.2),
        update=_hdri_update, description='What the camera sees behind the model when the HDRI background is hidden')


def unregister():
    from . import backdrops, mech_shader_ui
    backdrops.unregister()
    mech_shader_ui.unregister()
    for attr, owner in [('mch_mech', bpy.types.Material)] + [(p, bpy.types.Scene) for p in SCENE_PROPS]:
        try:
            delattr(owner, attr)
        except AttributeError:
            pass
    for c in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(c)
        except RuntimeError:
            pass
