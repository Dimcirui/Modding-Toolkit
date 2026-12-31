"""
MDF2 Generator base — creates MDF2 + textures from Blender mesh materials.

Analyzes Principled BSDF node trees with three strategies per PBR input:
  DIRECT  — Image Texture (or Normal Map → Image Texture) directly connected
  SOLID   — Constant value / unlinked socket → generates 256×256 solid texture
  BAKE    — Complex node chain → uses Cycles to bake the result

Parallel to mdf_tex_processor_base but starts from Blender materials instead
of existing MDF2 materials.
"""

import bpy
import os
import json
import re
import tempfile
import shutil
import time
import types

from .i18n import T, get_lang
from .slot_defaults import SlotNulls
from .gen_slot_plan import plan_slots
from .gen_pipeline import SlotWriter, execute_plan
from .null_pixels import null_pixel
from .mdf_tex_processor_base import (
    BASE_SLOT_CHANNEL_MAPS, BASE_NULL_TEX_BY_TYPE, BASE_TEXTURE_TYPE_ABBREV,
    SRGB_SLOT_TYPES, PBR_DEFAULTS, PBR_TYPES, PBR_CHANNEL_SELECTABLE, _CH,
    _import_tex_utils, _compose_channels, channel_maps_consume_ao,
    make_mdf_path, make_disk_path, octahedral_slots,
)
from .slot_sources import (
    find_slot_sources, stage_source_file,
    find_shader_socket_image, find_shader_socket_value,
    find_shader_slot_supplies, shader_pbr_contributions, shader_slot_contributions,
    find_shader_slot_images, find_packed_shader_node,
)
from .slot_resolver import resolve_dds_format, write_slot_tex
from .shader_pack import PRESET_PATH_KEY, PRESET_LOCKED_KEY

# ── Principled BSDF socket → PBR type mapping ─────────────────────────────────

PRINCIPLED_INPUT_MAP = {
    'color':     'Base Color',
    'metallic':  'Metallic',
    'roughness': 'Roughness',
    'normal':    'Normal',
    'alpha':     'Alpha',
    'emissive':  'Emission Color',
    # 'ao' has no Principled BSDF socket — always defaults to SOLID 1.0
}

BAKE_SIZE_DEFAULT = 1024
SOLID_SIZE        = 8


# ── Node analysis ──────────────────────────────────────────────────────────────

def _find_principled_bsdf(material):
    if not material or not material.use_nodes:
        return None
    for node in material.node_tree.nodes:
        if node.type == 'BSDF_PRINCIPLED':
            return node
    return None


def _find_emission_shader(material):
    """Return the first Emission shader node in the material, or None."""
    if not material or not material.use_nodes:
        return None
    for node in material.node_tree.nodes:
        if node.type == 'EMISSION':
            return node
    return None


_MMD_DEV_NAME_HINTS = ('mmdshaderdev', 'mmd_shader', 'mmd shader')
_MMD_COLOR_SOCKET   = 'Base Tex'
_MMD_ALPHA_SOCKET   = 'Base Alpha'


def _find_mmd_shader_dev(material):
    """Return the MMDShaderDev node group if present, or None."""
    if not material or not material.use_nodes:
        return None
    for node in material.node_tree.nodes:
        if node.type == 'GROUP' and node.node_tree:
            if any(hint in node.node_tree.name.lower() for hint in _MMD_DEV_NAME_HINTS):
                return node
    return None


SHADER_MTK_PACK   = 'mtk_packed'
SHADER_PRINCIPLED = 'principled'
SHADER_EMISSION   = 'emission'
SHADER_MMD_DEV    = 'mmd_shader_dev'
SHADER_UNKNOWN    = 'unknown'


def _find_connected_shader(material):
    """Return (node, SHADER_*) for the shader wired to Material Output's Surface.

    Traverses through Mix Shader / Add Shader combinators via BFS so indirect
    connections are also resolved.  When no Material Output exists (e.g. a
    material with no output node at all) returns (None, SHADER_UNKNOWN).
    """
    if not material or not material.use_nodes:
        return None, SHADER_UNKNOWN

    nodes = material.node_tree.nodes
    output_node = next(
        (n for n in nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output),
        None,
    ) or next((n for n in nodes if n.type == 'OUTPUT_MATERIAL'), None)

    if output_node is None:
        return None, SHADER_UNKNOWN

    surface = output_node.inputs.get('Surface')
    if not surface or not surface.is_linked:
        return None, SHADER_UNKNOWN

    visited = set()
    queue = [surface.links[0].from_node]
    while queue:
        node = queue.pop(0)
        if id(node) in visited:
            continue
        visited.add(id(node))
        if node.type == 'GROUP' and node.node_tree is not None:
            # Tag on the datablock, not the node/group name: a user may rename
            # either.  Imported lazily to keep shader_pack out of this module's
            # import chain.
            from .shader_pack import TAG as _MTK_TAG
            if node.node_tree.get(_MTK_TAG):
                return node, SHADER_MTK_PACK
        if node.type == 'BSDF_PRINCIPLED':
            return node, SHADER_PRINCIPLED
        if node.type == 'EMISSION':
            return node, SHADER_EMISSION
        if node.type == 'GROUP' and node.node_tree:
            if any(h in node.node_tree.name.lower() for h in _MMD_DEV_NAME_HINTS):
                return node, SHADER_MMD_DEV
        # Recurse through shader combinators
        if node.type in ('MIX_SHADER', 'ADD_SHADER'):
            for inp in node.inputs:
                if inp.type == 'SHADER' and inp.is_linked:
                    queue.append(inp.links[0].from_node)

    return None, SHADER_UNKNOWN


def detect_shader_type(material):
    """Return SHADER_* constant for the dominant shader in the material.

    Prefers the shader actually connected to the Material Output so that idle
    nodes (e.g. a disconnected Principled BSDF sitting next to a connected
    MMDShaderDev group) are not mistaken for the active shader.
    Falls back to a tree-scan when no Material Output is present.
    """
    _, shader_type = _find_connected_shader(material)
    if shader_type != SHADER_UNKNOWN:
        return shader_type
    # Fallback: no Material Output node — check for any shader in tree
    if _find_principled_bsdf(material) is not None:
        return SHADER_PRINCIPLED
    if _find_emission_shader(material) is not None:
        return SHADER_EMISSION
    if _find_mmd_shader_dev(material) is not None:
        return SHADER_MMD_DEV
    return SHADER_UNKNOWN


def _collect_tex_images(node, found, visited):
    """Depth-first traversal collecting all TEX_IMAGE nodes upstream of *node*.
    Stops recursing when a TEX_IMAGE is reached (does not enter its own inputs).
    The *visited* set prevents re-visiting nodes in cyclic graphs."""
    if id(node) in visited:
        return
    visited.add(id(node))
    if node.type == 'TEX_IMAGE':
        found.append(node)
        return  # Don't recurse into TEX_IMAGE's own inputs (UV map, etc.)
    for inp in node.inputs:
        if inp.is_linked:
            _collect_tex_images(inp.links[0].from_node, found, visited)


def _find_single_tex_image_upstream(node):
    """Return the filepath if exactly one valid TEX_IMAGE is reachable upstream
    of *node*; return None if zero, two or more images are found.

    Used for normal-map aggressive penetration: any single-source chain
    (add-Z, Y-flip, Sep/Comb nodes, etc.) is treated as DIRECT.
    Multi-source chains (mix of two maps) correctly fall back to BAKE."""
    found = []
    _collect_tex_images(node, found, set())
    if len(found) != 1:
        return None
    img_node = found[0]
    if not img_node.image:
        return None
    path = bpy.path.abspath(img_node.image.filepath)
    return path if (path and os.path.isfile(path)) else None


def _direct_image_behind(link):
    """(path, channel) for the image feeding *link*, or None.

    Handles the two shapes a single channel can arrive in: straight off an Image
    Texture (Color -> 'R', Alpha -> 'A'), or through a Separate Color.  Anything
    else returns None so the caller can fall back to BAKE rather than guess.
    """
    node = link.from_node
    if node.type == 'TEX_IMAGE':
        if not node.image:
            return None
        path = bpy.path.abspath(node.image.filepath)
        if not path or not os.path.isfile(path):
            return None
        return path, ('A' if link.from_socket.name == 'Alpha' else 'R')

    if node.type in ('SEPARATE_COLOR', 'SEPCOLOR', 'SEPRGB'):
        ch = {'Red': 'R', 'R': 'R', 'Green': 'G', 'G': 'G',
              'Blue': 'B', 'B': 'B'}.get(link.from_socket.name)
        if ch is None:
            return None
        sep_in = node.inputs.get('Color') or node.inputs.get('Image')
        if sep_in is None or not sep_in.is_linked:
            return None
        inner = sep_in.links[0].from_node
        if inner.type != 'TEX_IMAGE' or not inner.image:
            return None
        path = bpy.path.abspath(inner.image.filepath)
        if not path or not os.path.isfile(path):
            return None
        return path, ch
    return None


#: PBR channels whose data is colour.  Their DIRECT sources are image files,
#: i.e. sRGB-encoded bytes, and every later step (composition, the measured-null
#: comparison, the TGA write, the _SRGB-tagged DDS) treats channel data as such.
_COLOR_PBR_TYPES = ('color', 'emissive')


def _encode_linear_color(rgba):
    """A Blender colour value (scene-linear) as the sRGB-encoded value an image
    file would hold for it; alpha untouched.

    Colour sockets and float-buffer bakes hold *linear* values.  Written raw into
    a BC7_UNORM_SRGB slot, the game then decodes them a second time: a picker
    grey of 0.5 is stored as 0.214 and comes out as 0.037 -- the solid and baked
    parts of a model rendered much darker than its textured parts.
    """
    from .color_grade import linear_to_srgb
    import numpy as np
    vals = [float(c) for c in list(rgba)[:4]]
    while len(vals) < 4:
        vals.append(1.0)
    rgb = linear_to_srgb(np.array(vals[:3], dtype=np.float32))
    return (float(rgb[0]), float(rgb[1]), float(rgb[2]), vals[3])


def _analyze_principled_input(principled_node, input_name, mat_name=None, pbr_type=None):
    """
    Returns ('DIRECT', filepath, source_channel) | ('SOLID', value) | ('BAKE', None).

    DIRECT:  Image Texture directly connected, via a Normal Map node, via a
             Separate Color/RGB node (functional channels), or — for normal maps
             only — via any single-source chain (aggressive penetration).
             Third element is 'R' (Color/RGB output) or 'A' (Alpha output).
    SOLID:   Socket unlinked — use default_value as a constant solid texture.
    BAKE:    Complex node chain — Cycles bake required.

    Normal map special rules
    ────────────────────────
    • NORMAL_MAP node Strength = 0 or 1  → penetrate (treat as DIRECT).
    • NORMAL_MAP node Strength in (0, 1) or linked → BAKE.
    • Any node chain with exactly one upstream TEX_IMAGE → DIRECT.
    • Two or more upstream TEX_IMAGEs (e.g. mix node) → BAKE.
    """
    _tag = f"[MDF Gen]   STRATEGY {mat_name}/{pbr_type}" if mat_name and pbr_type else "[MDF Gen]"

    socket = principled_node.inputs.get(input_name)
    if socket is None:
        # print(f"{_tag}: 输入端 '{input_name}' 不存在 → SOLID(0.0)", flush=True)
        return ('SOLID', 0.0)
    if not socket.is_linked:
        # print(f"{_tag}: '{input_name}' 未连接 → SOLID", flush=True)
        if pbr_type == 'normal':
            # Principled BSDF Normal socket's default_value is (0,0,0) — a meaningless
            # zero vector.  Blender uses the geometry normal at render time when this
            # socket is unlinked, which in tangent space encodes as (0.5, 0.5, 1.0).
            # Return that flat-normal constant so packed textures (NRR, RMT…) are
            # correct.  Matches the fallback already used for the Normal Map node path.
            return ('SOLID', (0.5, 0.5, 1.0, 1.0))
        if pbr_type in _COLOR_PBR_TYPES and socket.type == 'RGBA':
            return ('SOLID', _encode_linear_color(socket.default_value))
        return ('SOLID', socket.default_value)

    src = socket.links[0].from_node

    if src.type == 'TEX_IMAGE':
        if not src.image:
            # print(f"{_tag}: TEX_IMAGE({src.name}) 无图片数据 → BAKE", flush=True)
            return ('BAKE', None)
        path = bpy.path.abspath(src.image.filepath)
        if not path:
            # print(f"{_tag}: TEX_IMAGE({src.name}) 路径为空 → BAKE", flush=True)
            return ('BAKE', None)
        if not os.path.isfile(path):
            # print(f"{_tag}: TEX_IMAGE({src.name}) 文件不存在 → BAKE (路径: {path})", flush=True)
            return ('BAKE', None)
        from_sock = socket.links[0].from_socket
        src_ch = 'A' if from_sock.name == 'Alpha' else 'R'
        # print(f"{_tag}: TEX_IMAGE({src.name}) 文件有效 → DIRECT(ch={src_ch})", flush=True)
        return ('DIRECT', path, src_ch)

    if src.type == 'NORMAL_MAP':
        nm_color = src.inputs.get('Color')
        if not nm_color or not nm_color.is_linked:
            # print(f"{_tag}: Normal Map({src.name}) Color 未连接 → SOLID (默认法线 0.5,0.5,1.0)", flush=True)
            return ('SOLID', (0.5, 0.5, 1.0, 1.0))
        # Strength = 0 or 1 → treat as DIRECT (viewport-only scaling);
        # 0 < Strength < 1 or linked → bake required to capture the scaling.
        strength_inp = src.inputs.get('Strength')
        if strength_inp and strength_inp.is_linked:
            # print(f"{_tag}: Normal Map({src.name}) Strength 已连接 → BAKE", flush=True)
            return ('BAKE', None)
        sv = float(strength_inp.default_value) if strength_inp else 1.0
        if 0.0 < sv < 1.0:
            # print(f"{_tag}: Normal Map({src.name}) Strength={sv:.3f} ∈ (0,1) → BAKE", flush=True)
            return ('BAKE', None)
        # Penetrate through the Color input chain; succeed only if exactly one
        # source TEX_IMAGE is found (two or more means a mix/blend is in play).
        path = _find_single_tex_image_upstream(nm_color.links[0].from_node)
        if path:
            # print(f"{_tag}: Normal Map({src.name}) → DIRECT (穿透, Strength={sv})", flush=True)
            return ('DIRECT', path, 'R')
        # print(f"{_tag}: Normal Map({src.name}) → BAKE (多源或无效链路)", flush=True)
        return ('BAKE', None)

    # 'SEPARATE_COLOR' 是 Blender 3.3 以后 ShaderNodeSeparateColor 的 type；
    # 原先只写了 'SEPCOLOR'，那个字符串**任何版本都不存在**，所以这一支从来没有
    # 命中过 —— 接了分离颜色的 metallic/ao 一律掉进 BAKE。'SEPRGB' 是 3.3 之前的
    # 旧节点，留着兼容老工程（5.1 里 ShaderNodeSeparateRGB 已经注册不出来了）。
    if src.type in ('SEPARATE_COLOR', 'SEPCOLOR', 'SEPRGB'):
        sock_name = socket.links[0].from_socket.name
        ch = {'Red': 'R', 'R': 'R', 'Green': 'G', 'G': 'G', 'Blue': 'B', 'B': 'B'}.get(sock_name)
        if ch is not None:
            sep_in = src.inputs.get('Color') or src.inputs.get('Image')
            if sep_in and sep_in.is_linked:
                tex_src = sep_in.links[0].from_node
                if tex_src.type == 'TEX_IMAGE' and tex_src.image:
                    path = bpy.path.abspath(tex_src.image.filepath)
                    if path and os.path.isfile(path):
                        # print(f"{_tag}: SEPCOLOR({src.name}) ch={ch} → TEX_IMAGE({tex_src.name}) → DIRECT", flush=True)
                        return ('DIRECT', path, ch)
        # print(f"{_tag}: SEPCOLOR({src.name}) → BAKE (Alpha输出或链路不满足)", flush=True)
        return ('BAKE', None)

    # 1 - x：光泽度贴图接成粗糙度时最常见的接法。管线本来就有"取反"这个概念
    # (pbr_inv)，所以这不需要烘培，认出来记一个标志就行。
    if src.type == 'MATH' and src.operation == 'SUBTRACT':
        a, b = src.inputs[0], src.inputs[1]
        if (not a.is_linked) and b.is_linked and abs(float(a.default_value) - 1.0) < 1e-6:
            inner = _direct_image_behind(b.links[0])
            if inner:
                path, ch = inner
                return ('DIRECT', path, ch, True)
        return ('BAKE', None)

    if src.type == 'INVERT':
        fac = src.inputs.get('Fac')
        col = src.inputs.get('Color')
        if col is not None and col.is_linked and (fac is None or not fac.is_linked)                 and (fac is None or abs(float(fac.default_value) - 1.0) < 1e-6):
            inner = _direct_image_behind(col.links[0])
            if inner:
                path, ch = inner
                return ('DIRECT', path, ch, True)
        return ('BAKE', None)

    # Normal maps: catch-all aggressive penetration for chains that don't go
    # through a NORMAL_MAP node (e.g. Combine Color with white B slot,
    # or any other single-source chain the user built for viewport display).
    if pbr_type == 'normal':
        path = _find_single_tex_image_upstream(src)
        if path:
            # print(f"{_tag}: normal 穿透 ({src.type}({src.name})) → DIRECT", flush=True)
            return ('DIRECT', path, 'R')

    # print(f"{_tag}: '{input_name}' ← 未识别节点类型 '{src.type}'({src.name}) → BAKE", flush=True)
    return ('BAKE', None)


def analyze_material_strategies(material):
    """
    Returns dict {pbr_type: (strategy, value_or_path)} for all PBR types.
    'ao' always returns ('SOLID', 1.0).

    Handles three shader types:
      Principled BSDF — full PBR analysis per socket
      Emission        — color/emissive from Color socket; others SOLID defaults
      MMDShaderDev    — color from Base Tex, alpha from Base Alpha; others SOLID defaults
    Both non-Principled types are treated as toon-style emissive shaders.
    """
    # Resolve the shader that is actually wired to the Material Output so that
    # idle nodes (e.g. a disconnected Principled next to a connected MMDShaderDev)
    # do not shadow the real shader.
    shader_node, shader_type = _find_connected_shader(material)

    # No Material Output present — fall back to any shader found in the tree
    if shader_type == SHADER_UNKNOWN:
        from .slot_sources import find_packed_shader_node
        shader_node = find_packed_shader_node(material)
        if shader_node is not None:
            shader_type = SHADER_MTK_PACK
    if shader_type == SHADER_UNKNOWN:
        shader_node = _find_principled_bsdf(material)
        if shader_node is not None:
            shader_type = SHADER_PRINCIPLED
        else:
            shader_node = _find_emission_shader(material)
            if shader_node is not None:
                shader_type = SHADER_EMISSION
            else:
                shader_node = _find_mmd_shader_dev(material)
                if shader_node is not None:
                    shader_type = SHADER_MMD_DEV

    result = {}

    if shader_type == SHADER_MTK_PACK and shader_node is not None:
        # The packed shader declares which socket carries which quantity, so the
        # same per-socket analysis applies: a texture is DIRECT, a typed value is
        # SOLID, anything else needs a bake.  Without this the group's PBR panel
        # was invisible to the generator and every channel fell back to a neutral
        # default -- an albedo typed into the panel exported as black.
        from .slot_sources import find_shader_pbr_map
        _node, pbr_map = find_shader_pbr_map(material)
        for pbr_type, socket_name in pbr_map.items():
            result[pbr_type] = _analyze_principled_input(
                shader_node, socket_name, material.name, pbr_type)
        # Any quantity the spec does not expose (MHWI has no AO slot socket for
        # 'ao' to write back to, for instance) keeps its neutral value.
        for pbr_type in PBR_TYPES:
            if pbr_type not in result:
                neutral = PBR_DEFAULTS.get(pbr_type, [1.0])
                result[pbr_type] = ('SOLID', tuple(neutral)
                                    if pbr_type in ('color', 'emissive', 'normal')
                                    else neutral[0])
        return result

    if shader_type == SHADER_PRINCIPLED and shader_node is not None:
        for pbr_type, input_name in PRINCIPLED_INPUT_MAP.items():
            result[pbr_type] = _analyze_principled_input(shader_node, input_name, material.name, pbr_type)
        result['ao'] = ('SOLID', 1.0)
        return result

    # Non-Principled defaults (neutral values for unused channels)
    _NON_PBR_DEFAULTS = {
        'metallic':  0.0,
        'roughness': 1.0,
        'normal':    (0.5, 0.5, 1.0, 1.0),
        'alpha':     1.0,
        'emissive':  (0.0, 0.0, 0.0, 1.0),
        'color':     (0.0, 0.0, 0.0, 1.0),
    }
    for pbr_type in PRINCIPLED_INPUT_MAP:
        result[pbr_type] = ('SOLID', _NON_PBR_DEFAULTS.get(pbr_type, 0.0))

    if shader_type == SHADER_EMISSION and shader_node is not None:
        color_strat        = _analyze_principled_input(shader_node, 'Color', material.name, 'emissive')
        result['color']    = color_strat
        result['emissive'] = color_strat
    elif shader_type == SHADER_MMD_DEV and shader_node is not None:
        result['color']    = _analyze_principled_input(shader_node, _MMD_COLOR_SOCKET, material.name, 'color')
        result['alpha']    = _analyze_principled_input(shader_node, _MMD_ALPHA_SOCKET, material.name, 'alpha')
        result['emissive'] = result['color']

    result['ao'] = ('SOLID', 1.0)
    return result


def strategy_label(strategy):
    return {'DIRECT': 'Direct', 'SOLID': 'Solid', 'BAKE': 'Bake'}.get(strategy, '?')


def strategy_source_text(strat_val):
    """Where a channel comes from, for the dialog: the file name (plus the
    channel read when it is not the colour, and "1-x" for an inverted read),
    the constant, or "" for a bake -- the dialog says "bake" in the user's
    language itself."""
    if not strat_val:
        return ""
    kind = strat_val[0]
    if kind == 'DIRECT':
        text = os.path.basename(str(strat_val[1] or ""))
        if len(strat_val) > 2 and strat_val[2] not in (None, 'R'):
            text += f" · {strat_val[2]}"
        if len(strat_val) > 3 and strat_val[3]:
            text += " · 1-x"
        return text
    if kind == 'SOLID':
        v = strat_val[1]
        if isinstance(v, (int, float)):
            return f"{float(v):.2f}"
        return ", ".join(f"{float(c):.2f}" for c in list(v)[:3])
    return ""


def _slot_side_strategies(material):
    """Per-PBR-type strategy read from the packed shader's game-slot group,
    the SLOT counterpart to analyze_material_strategies()'s PBR-panel reading.

    shader_source is a hard switch: whichever side the user picks is what gets
    analysed and exported, full stop -- no falling back to the other side just
    because it happens to have data and this one doesn't.
    """
    supplies = find_shader_slot_supplies(material)
    slot_images = find_shader_slot_images(material, list(supplies.keys())) if supplies else {}
    result = {}
    for slot_type, pbr_types in supplies.items():
        path = slot_images.get(slot_type)
        for pt in pbr_types:
            if path:
                result[pt] = ('DIRECT', path, 'R')
            elif pt not in result:
                result[pt] = ('SOLID', PBR_DEFAULTS.get(pt, [1.0])[0] if pt not in ('color', 'emissive', 'normal')
                              else tuple(PBR_DEFAULTS.get(pt, [1.0])))
    for pt in PBR_TYPES:
        if pt not in result:
            neutral = PBR_DEFAULTS.get(pt, [1.0])
            result[pt] = ('SOLID', tuple(neutral) if pt in ('color', 'emissive', 'normal') else neutral[0])
    return result


def packed_shader_strategies(material, shader_source):
    """PBR-panel or game-slot analysis, whichever `shader_source` names."""
    return _slot_side_strategies(material) if shader_source == 'SLOT' else analyze_material_strategies(material)


def guess_shader_source_default(material):
    """Which side to preselect for a freshly refreshed packed-shader material.

    A strict waterfall, most deliberate connection first: a game-slot image
    beats a PBR image (a slot socket is a more deliberate, single-purpose
    connection than a Principled-style input), which beats a hand-typed
    non-default PBR value, which beats a hand-typed non-default slot value,
    which beats bare defaults everywhere -- a tie with nothing touched at all
    keeps the historical PBR default since nothing is lost either way.
    """
    supplies = find_shader_slot_supplies(material)
    slot_names = list(supplies.keys())
    slot_images = find_shader_slot_images(material, slot_names) if slot_names else {}
    if slot_images:
        return 'SLOT'

    pbr_given = shader_pbr_contributions(material)
    if any(v == 'IMAGE' for v in pbr_given.values()):
        return 'PBR'
    if any(v == 'VALUE' for v in pbr_given.values()):
        return 'PBR'

    slot_values = shader_slot_contributions(material, slot_names) if slot_names else {}
    if slot_values:
        return 'SLOT'

    return 'PBR'


def shader_source_update(self, context):
    """Recompute the strategy-analysis display when the PBR/Slot toggle flips.

    Refresh only snapshots strat_* once, so without this the grid stayed
    stuck on whatever it showed at refresh time no matter what the user
    picked afterward.
    """
    mat = bpy.data.materials.get(self.blender_material)
    if not mat:
        return
    strategies = packed_shader_strategies(mat, self.shader_source)
    parts = []
    for pt in ('color', 'normal', 'roughness', 'metallic', 'alpha', 'emissive'):
        sv = strategies.get(pt, ('?', None))
        parts.append(f"{pt[0].upper()}:{strategy_label(sv[0])}")
    self.strategy_display = '  '.join(parts)
    for pt in ('color', 'metallic', 'roughness', 'normal', 'alpha', 'emissive'):
        sv = strategies.get(pt, ('?', None))
        setattr(self, f"strat_{pt}", strategy_label(sv[0]))


def _emissive_strength_is_zero(material):
    """True if the shader that actually renders has no emission strength.

    For Principled BSDF and the packed shader: checks its Emission Strength socket.
    For Emission / MMDShaderDev shaders: always False (they are inherently emissive).

    The shader is resolved the same way analyze_material_strategies resolves it --
    the one wired to the Material Output, then the packed group, then any
    Principled.  This used to read the *first* Principled in the tree, which for
    a material converted to the packed shader is the old, disconnected one the
    conversion keeps (Emission Strength 0 by default in 4.x), and for a packed
    material made from the Add menu does not exist at all: either way the
    emissive slots were planned NULL ahead of the texture plugged into the group.
    """
    node, shader_type = _find_connected_shader(material)
    if shader_type in (SHADER_EMISSION, SHADER_MMD_DEV):
        return False
    if shader_type == SHADER_UNKNOWN:
        node = find_packed_shader_node(material)
        if node is not None:
            shader_type = SHADER_MTK_PACK
        else:
            node = _find_principled_bsdf(material)
            shader_type = SHADER_PRINCIPLED if node is not None else SHADER_UNKNOWN
    if shader_type == SHADER_MTK_PACK and node is None:
        node = find_packed_shader_node(material)
    if node is None or shader_type not in (SHADER_PRINCIPLED, SHADER_MTK_PACK):
        return True
    sock = node.inputs.get('Emission Strength')
    if sock is None:
        # A packed spec without the socket gives no evidence either way; do not
        # throw away an emissive texture on a guess.
        return shader_type == SHADER_PRINCIPLED
    return not sock.is_linked and float(sock.default_value) == 0.0


def _is_emissive_slot(slot_type):
    return 'missive' in slot_type.lower()


def _is_albedo_slot(slot_type, channel_maps):
    """True if any channel of this slot maps from the 'color' PBR type."""
    return any(
        isinstance(v, tuple) and v[0] == 'color'
        for v in channel_maps.get(slot_type, {}).values()
    )


#: ``{path: (mtime_ns, value)}`` -- keyed by content age, not just by path.
#:
#: A preset is a file the *user* edits, in RE Mesh Editor's own Presets folder, and
#: they edit it precisely when they are unhappy with what it produces.  A cache that
#: only keys on the path answers from the version they were unhappy with for the rest
#: of the session, with nothing on screen saying so.
_PRESET_EMISSIVE_CACHE: dict = {}
_PRESET_SNOW_MAP_CACHE: dict = {}


def _file_stamp(path):
    """``(mtime_ns, size)`` for a preset file, or None when it cannot be stat'd.

    Size is in there because **mtime alone does not detect an in-place rewrite**:
    measured on this project's own filesystem, 169 of 199 consecutive rewrites left
    ``st_mtime_ns`` unchanged, the timestamp being bucketed at roughly a millisecond
    and updated lazily.  Two saves seconds apart -- what a user actually does -- move
    it; two in the same millisecond do not.

    So this is a heuristic, deliberately, and it is only used where a miss is
    cosmetic: these answers decide whether the generator panel draws one extra row.
    The preset *contents* that reach an export are read fresh at execute time, never
    from here.  Re-reading a 40 KB JSON on every redraw to close the remaining gap
    would cost more than the gap is worth.
    """
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def _cached_by_stamp(cache, path, compute):
    """*compute(path)*, remembered until the file's ``_file_stamp`` changes."""
    stamp = _file_stamp(path)
    hit = cache.get(path)
    if hit is not None and hit[0] == stamp:
        return hit[1]
    value = compute(path)
    cache[path] = (stamp, value)
    return value


def preset_has_emissive_slots(preset_path, is_mrl3=False):
    """True if the preset JSON includes any emissive texture slot."""
    if not preset_path or preset_path == 'NONE' or not os.path.isfile(preset_path):
        return False
    return _cached_by_stamp(
        _PRESET_EMISSIVE_CACHE, preset_path,
        lambda p: _read_emissive_slots(p, is_mrl3))


def _read_emissive_slots(preset_path, is_mrl3=False):
    try:
        with open(preset_path, encoding='utf-8') as f:
            data = json.load(f)
        if is_mrl3:
            result = any(_is_emissive_slot(e.get('name', ''))
                         for e in data.get('Map List', []))
        else:
            result = any(_is_emissive_slot(b.get('Texture Type', ''))
                         for b in data.get('Texture Bindings', []))
    except Exception:
        result = False
    return result


def preset_has_albedo_blend_map(preset_path):
    """True if the preset JSON includes an AlbedoBlendMap slot (MRL3 only)."""
    if not preset_path or preset_path == 'NONE' or not os.path.isfile(preset_path):
        return False
    return _cached_by_stamp(_PRESET_SNOW_MAP_CACHE, preset_path,
                            _read_albedo_blend_map)


def _read_albedo_blend_map(preset_path):
    try:
        with open(preset_path, encoding='utf-8') as f:
            data = json.load(f)
        result = any(e.get('name', '') == 'AlbedoBlendMap'
                     for e in data.get('Map List', []))
    except Exception:
        result = False
    return result


_PRESET_SLOT_INFO_CACHE: dict = {}


def _read_preset_slot_info(preset_path, is_mrl3):
    """(slot types, master material, {slot: preset binding}) of a preset."""
    try:
        with open(preset_path, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        return ([], "", {})
    if is_mrl3:
        return ([e.get("name", "") for e in data.get("Map List", [])], "", {})
    binds = data.get("Texture Bindings", [])
    return ([b["Texture Type"] for b in binds],
            data.get("Material Header", {}).get("Master Material Path", ""),
            {b["Texture Type"]: b.get("Texture Path", "") for b in binds})


def entry_preset_path(mat_entry):
    """The preset an entry will generate from -- a locked prefab's override
    first, as _process_one_material reads it -- or "" when none is set."""
    if getattr(mat_entry, 'preset_locked', False) and getattr(mat_entry, 'preset_path_override', ''):
        path = mat_entry.preset_path_override
    else:
        path = mat_entry.material_preset
    return path if path and path != 'NONE' and os.path.isfile(path) else ""


# ── One material, both generators: prepare -> bake -> plan -> write ────────────
#
# The RE generator (MdfGenProcessBase below) and MHWI's (games/mhwi/
# mrl3_generator.py) differ only in how they find the preset, name the
# textures and fill in the material; everything between is here, and the
# dialog's "slot results" (preview_plan) runs the same analyse + plan.

def analyse_entry(mat, mat_entry, settings, *, log_tag, adopt=True):
    """What one entry will be generated from, before any bake.

    adopt: take over the packed shader's AO into the entry (the export does;
    the dialog only looks, and must not write to the entry while drawing).
    """
    strategies = packed_shader_strategies(mat, getattr(mat_entry, 'shader_source', 'PBR'))

    # A shader with AO plugged in is the user already saying "use this AO",
    # so honour it without making them tick the box again. Explicit settings
    # win: only an unset ao_image is filled in.
    use_ao   = getattr(mat_entry, 'use_ao', False)
    ao_image = getattr(mat_entry, 'ao_image', '')
    shader_ao = find_shader_socket_image(mat, 'AO')
    if shader_ao and not ao_image:
        if not adopt:
            use_ao, ao_image = True, shader_ao
        else:
            try:
                mat_entry.use_ao  = True
                mat_entry.ao_image = shader_ao
                strength = find_shader_socket_value(mat, 'AO Strength', 1.0)
                if hasattr(mat_entry, 'ao_strength'):
                    mat_entry.ao_strength = strength
                print(f"[{log_tag}]   AO from packed shader: "
                      f"{os.path.basename(shader_ao)} (strength {strength:.2f})")
            except Exception as e:
                print(f"[{log_tag}]   could not adopt the shader's AO: {e}")
            use_ao   = getattr(mat_entry, 'use_ao', False)
            ao_image = getattr(mat_entry, 'ao_image', '')

    # User-provided AO override (Blender has no built-in AO node). Channel and
    # invert are explicit UI choices here rather than node-analysed, since
    # there is no node chain to analyse for a plain file path -- mirrors the
    # channel/invert pair the processor's PBR panel offers for its AO input.
    ao_path = None
    if use_ao and ao_image:
        p = bpy.path.abspath(ao_image)
        if p and os.path.isfile(p):
            ao_path = p

    # A slot socket and the PBR inputs it covers can both be filled, and the
    # material's own shader_source is a hard switch between them -- not a
    # tie-break that lets whichever side has data win regardless of the pick,
    # which used to silently ignore the choice whenever only one side was
    # actually filled in. Per material, not global: one export can mix
    # materials that want the PBR panel with materials that want the game slots.
    prefer_slots = getattr(mat_entry, 'shader_source', 'PBR') == 'SLOT'
    if adopt:
        supplies = find_shader_slot_supplies(mat)
        pbr_given = shader_pbr_contributions(mat)
        contested = {slot for slot, q in supplies.items() if any(x in pbr_given for x in q)}
        if contested:
            print(f"[{log_tag}]   both panels filled for {', '.join(sorted(contested))} "
                  f"-> using the {'game slots' if prefer_slots else 'PBR inputs'}")

    return types.SimpleNamespace(
        strategies=strategies, ao_path=ao_path,
        ao_ch=getattr(mat_entry, 'ao_ch', 'R'), ao_inv=getattr(mat_entry, 'ao_inv', False),
        pbr_channels={}, pbr_inv={}, prefer_slots=prefer_slots,
        # Global toggles override every material's own checkbox -- "disable"
        # forces mipmaps off, "use toon" forces it on.
        use_toon=(getattr(mat_entry, 'use_toon', False)
                  or getattr(settings, 'global_use_toon', False)),
        mipmaps=(mat_entry.generate_mipmaps
                 and not getattr(settings, 'global_disable_mipmaps', False)),
        # 色调处理是全局档，没有逐材质开关 —— 它补的是整套素材的口径差，
        # 一张一张设只会让同一个模型的各部件对不上。
        grade_mode=getattr(settings, 'global_color_grade', 'NONE'),
        skip_textures=getattr(mat_entry, 'skip_textures', False),
        emi_zero=_emissive_strength_is_zero(mat),
    )


def finish_inputs(job, pbr_paths):
    """After the bake: the user's AO over the analysed one, then the per-input
    channel and invert overrides read off the DIRECT strategies."""
    if job.ao_path:
        job.strategies['ao'] = ('DIRECT', job.ao_path, job.ao_ch)
        pbr_paths['ao'] = job.ao_path
        job.pbr_inv['ao'] = job.ao_inv
    # Where an Image Texture's Alpha output (not Color) was connected, the
    # data is read from A instead of R; a 1-x connection (gloss used as
    # roughness) becomes an invert flag the composition applies, no bake.
    for pbr_type, sv in job.strategies.items():
        if sv[0] != 'DIRECT':
            continue
        if len(sv) > 2 and sv[2] != 'R':
            job.pbr_channels[pbr_type] = sv[2]
        if len(sv) > 3 and sv[3]:
            job.pbr_inv[pbr_type] = True
    return pbr_paths


def bake_entry(runner, context, mat, mat_entry, job, mesh_objects, temp_dir, bake_size,
               log_tag):
    """Resolve every PBR input to a file (baking where needed); the inputs no
    bake could produce are reported on ``runner._unresolved_channels``."""
    mat_name = mat_entry.blender_material
    mesh_obj = mesh_objects[0] if mesh_objects else None
    if mesh_objects:
        print(f"[{log_tag}]   '{mat_name}' → {len(mesh_objects)} 个网格: "
              f"{', '.join(o.name for o in mesh_objects)}")
    # Per-channel user size overrides (0 = use the global bake size). MHWI's
    # export ignored these until 2026-10-13 although its dialog offered them.
    sizes = {}
    for pt in _PBR_CHANNELS:
        override = getattr(mat_entry, f"bake_size_{pt}", 0)
        if override > 0:
            sizes[pt] = override
    pbr_paths = _get_pbr_paths(
        mat, job.strategies, temp_dir, bake_size, context, mesh_obj,
        channel_sizes=sizes or None, mesh_objects=mesh_objects)

    # 解析不出源的通道要报出来。以前这里只有一句 print：策略是 BAKE 而烘培没跑成
    # （没有网格、或者节点链看不懂），路径就是 None，合成拿不到东西，最后落成
    # null_xxx —— 用户看到的是"接了贴图却生成了空图"，而界面上一个字都没有。
    no_source = sorted(pt for pt, sv in job.strategies.items()
                       if sv and sv[0] == 'BAKE' and not pbr_paths.get(pt))
    if no_source:
        runner._unresolved_channels.append((mat_name, no_source))
        print(f"[{log_tag}]   !! no source for {mat_name}: "
              f"{', '.join(no_source)} -> these fall back to a null texture")
    return finish_inputs(job, pbr_paths)


def _plan_for(job, mat, slot_types, channel_maps, null_for, *,
              placeholder_slots, keep_unlisted):
    slot_direct = find_slot_sources(mat, slot_types)
    emissive_slots = {st for st in slot_types if _is_emissive_slot(st)}
    plan = plan_slots(
        slot_types, channel_maps,
        emissive_slots=emissive_slots, use_toon=job.use_toon, emi_zero=job.emi_zero,
        slot_direct=slot_direct, prefer_direct=job.prefer_slots,
        skip_textures=job.skip_textures, null_for=null_for,
        downgrade=lambda st: _try_downgrade_slot(
            st, job.strategies, job.pbr_channels, channel_maps),
        null_rgba=lambda st: null_pixel(null_for(st)),
        placeholder_slots=placeholder_slots, keep_unlisted=keep_unlisted)
    return plan, slot_direct, emissive_slots


def run_generator_slots(job, mat, slot_types, pbr_paths, writer, temp_dir, tex_name, *,
                        channel_maps, null_for, placeholder_slots=frozenset(),
                        keep_unlisted=lambda st: False, placeholder=None,
                        compose_extra=None, mat_entry=None, settings=None):
    """Plan and write one material's slots: ({slot: binding}, {slot: source file})."""
    plan, slot_direct, emissive_slots = _plan_for(
        job, mat, slot_types, channel_maps, null_for,
        placeholder_slots=placeholder_slots, keep_unlisted=keep_unlisted)
    albedo_slots = {st for st in slot_types if _is_albedo_slot(st, channel_maps)}
    # With no AO slot in this game's channel maps, an AO map can only survive
    # by being multiplied into the albedo. Where a slot does store it, that
    # path is used instead -- doing both would darken twice.
    bake_ao = bool(pbr_paths.get('ao')) and not channel_maps_consume_ao(channel_maps)

    flip_g = getattr(settings, 'flip_normal_g', False)
    ao_strength = getattr(mat_entry, 'ao_strength', 1.0)

    def compose(st):
        return _compose_channels(
            st, pbr_paths, job.pbr_channels, temp_dir, tex_name,
            pbr_inv=job.pbr_inv, channel_maps=channel_maps,
            normal_flip_g=flip_g,
            bake_ao_into_color=bake_ao,
            ao_strength=ao_strength,
            **(compose_extra or {}))

    # Everything compose() reads besides the strategies, for the shared cache key
    # (see gen_pipeline.composition_cache_key).
    ao_key = None
    if bake_ao:
        ao_src = pbr_paths.get('ao')
        ao_key = (os.path.normcase(os.path.normpath(ao_src)) if ao_src else None,
                  bool(job.pbr_inv.get('ao')), round(float(ao_strength), 6))
    cache_inputs = {
        'paths': pbr_paths, 'inv': job.pbr_inv, 'ao': ao_key,
        'flags': (bool(flip_g), tuple(sorted((compose_extra or {}).items()))),
    }

    return execute_plan(
        plan, slot_types, writer, channel_maps=channel_maps, strategies=job.strategies,
        pbr_channels=job.pbr_channels, slot_direct=slot_direct, compose=compose,
        solid=lambda rgba, suffix: _generate_solid_texture_path(
            rgba, temp_dir, tex_name + suffix, size=256),
        stage=lambda src, st: stage_source_file(src, temp_dir, tex_name, st),
        null_for=null_for, source_id=_make_source_id,
        placeholder=placeholder, placeholder_fallback=PLACEHOLDER_FALLBACK,
        emissive_slots=emissive_slots, albedo_slots=albedo_slots, use_toon=job.use_toon,
        cache_inputs=cache_inputs)


def preview_plan(mat_entry, settings, channel_maps, null_for, *, is_mrl3=False,
                 nulls=None, placeholder_slots=frozenset()):
    """[(slot_type, SlotPlan)] for the generator dialog's "slot results": the
    export's own analyse + plan, minus the bakes -- a bake that yields nothing
    still turns COMPOSE into a null at write time, which is what the "no
    source" warning is for.

    ``null_for(slot, mmtr, preset_binding)``; ``nulls`` (a SlotNulls) enables
    the RE loop's keep-vanilla rule for slots without a recipe.
    """
    mat = bpy.data.materials.get(mat_entry.blender_material)
    preset_path = entry_preset_path(mat_entry)
    if mat is None or not preset_path:
        return []
    slot_types, mmtr, preset_paths = _cached_by_stamp(
        _PRESET_SLOT_INFO_CACHE, preset_path,
        lambda p: _read_preset_slot_info(p, is_mrl3))
    job = analyse_entry(mat, mat_entry, settings, log_tag="", adopt=False)
    finish_inputs(job, {})

    def _keep_unlisted(st):
        if nulls is None:
            return False
        cur = preset_paths.get(st, "")
        return st not in nulls.hand and (nulls.is_runtime(cur) or nulls.is_vanilla(cur))

    plan, _, _ = _plan_for(
        job, mat, slot_types, channel_maps,
        lambda st: null_for(st, mmtr, preset_paths.get(st, "")),
        placeholder_slots=placeholder_slots,
        keep_unlisted=_keep_unlisted)
    return [(st, plan[st]) for st in slot_types]


# ── Preset loading ─────────────────────────────────────────────────────────────

_addon_dir_cache   = None
_addon_dir_cached  = False
_preset_dir_cache  = {}
_preset_items_cache = {}


def _get_re_mesh_editor_addon_dir():
    """Locate RE Mesh Editor add-on directory. Result is cached for the session.

    Detection is driven by a signature file unique to RE Mesh Editor
    (``modules/mdf/re_mdf_presets.py``) rather than the bl_info name or the
    package name.  The root folder name and bl_info name vary between releases
    and community forks (e.g. "RE-Mesh-Editor-main", "REME"), but the internal
    module layout — and therefore this file — is stable across them.  An enabled
    add-on is preferred over a merely-installed one.  The bl_info/package name
    heuristic is kept only as a last-resort fallback.
    """
    global _addon_dir_cache, _addon_dir_cached
    if _addon_dir_cached:
        return _addon_dir_cache
    import addon_utils

    sig_rel = os.path.join('modules', 'mdf', 're_mdf_presets.py')
    sig_match = None        # enabled add-on with signature file (best)
    sig_fallback = None     # installed-but-disabled add-on with signature file
    name_fallback = None    # name/package heuristic only (weakest)

    for mod in addon_utils.modules():
        mod_file = getattr(mod, '__file__', None)
        if not mod_file:
            continue
        addon_dir = os.path.dirname(mod_file)

        if os.path.isfile(os.path.join(addon_dir, sig_rel)):
            try:
                is_enabled = addon_utils.check(mod.__name__)[1]
            except Exception:
                is_enabled = False
            if is_enabled:
                sig_match = addon_dir
                break
            if sig_fallback is None:
                sig_fallback = addon_dir
            continue

        if name_fallback is None:
            pkg  = getattr(mod, '__package__', '') or getattr(mod, '__name__', '')
            try:
                name = mod.bl_info.get('name', '')
            except Exception:
                name = ''
            if ('RE Mesh' in name or 'REMeshEditor' in pkg
                    or 're_mesh_editor' in pkg.lower() or 'reme' in pkg.lower()):
                name_fallback = addon_dir

    _addon_dir_cache  = sig_match or sig_fallback or name_fallback
    _addon_dir_cached = True   # cache the miss too
    return _addon_dir_cache


_shader_source_items_cache = []


def get_shader_source_items(self, context):
    """Which of the packed shader's two panels this material exports from.

    Defined here rather than per game so the five generators share one set of
    labels.  A callback, not a literal list, because the labels go through T()
    and must follow a language switch.
    """
    global _shader_source_items_cache
    _shader_source_items_cache = [
        ('PBR',  T("core.mdf_generator_base.shader_source_pbr"),
                 T("core.mdf_generator_base.shader_source_pbr_desc"), 0),
        ('SLOT', T("core.mdf_generator_base.shader_source_slot"),
                 T("core.mdf_generator_base.shader_source_slot_desc"), 1),
    ]
    return _shader_source_items_cache


def mesh_collection_poll(self, col):
    """Restrict the Generator's Mesh Collection picker to RE Mesh collections
    (same filter used by batch export's collection pickers), so the ID
    browse dropdown doesn't get cluttered with MDF2/Chain/unrelated collections."""
    return col.get("~TYPE") == "RE_MESH_COLLECTION" or col.name.endswith(".mesh")


#: Games no RE Mesh Editor ships presets for: the generator reads the bundled
#: prefabs instead (same RE_MDF_MATERIAL json format), unless the user has made
#: a Presets/<code>/ folder of their own, which then wins as for every game.
_BUNDLED_PRESET_FALLBACK = {
    'ONIWOTS': 'oni',
}


def get_preset_dir_for_game(game_name):
    """Return path to RE Mesh Editor's Presets/{game_name}/ directory, or None.

    For a game in _BUNDLED_PRESET_FALLBACK, assets/mdf_presets/<folder>/ when
    RE Mesh Editor has no such directory."""
    if game_name in _preset_dir_cache:
        return _preset_dir_cache[game_name]
    result = None
    addon_dir = _get_re_mesh_editor_addon_dir()
    if addon_dir:
        d = os.path.join(addon_dir, 'Presets', game_name)
        result = d if os.path.isdir(d) else None
    if result is None and game_name in _BUNDLED_PRESET_FALLBACK:
        d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         'assets', 'mdf_presets', _BUNDLED_PRESET_FALLBACK[game_name])
        result = d if os.path.isdir(d) else None
    _preset_dir_cache[game_name] = result
    return result


def load_preset_enum_items(game_name):
    """EnumProperty items for one game's presets, rescanned when the folder changes.

    **The folder is rescanned on every call**, and the cached list is returned only
    when the scan finds the same names.  These are RE Mesh Editor's presets, i.e. the
    user's own folder, and they add to it mid-session -- ``invalidate_preset_cache``
    existed from the start for exactly that and **was never called from anywhere**,
    so the first scan of a session was in practice the only one and a preset saved
    afterwards stayed invisible until Blender restarted.

    Rescanning rather than trusting the directory's mtime, which is not a reliable
    signal for this: measured here, a second create and a delete both left it
    unchanged, being bucketed at roughly a millisecond and updated lazily.  It is not
    even a cheap signal -- ``stat`` on the folder costs 57 us against 87 us for the
    whole ``scandir``, so keying on it would buy 30 us and a class of misses.

    The cache is still worth having, for identity rather than for speed: Blender's C
    side keeps the pointers a dynamic ``items=`` callback returns, so an unchanged
    folder has to hand back the *same list object* rather than an equal one.
    """
    preset_dir = get_preset_dir_for_game(game_name)
    if not preset_dir:
        items = [('NONE', 'RE Mesh Editor presets not found', '')]
        _preset_items_cache[game_name] = (None, items)
        return items

    try:
        names = sorted(e.name for e in os.scandir(preset_dir)
                       if e.is_file() and e.name.endswith('.json'))
    except OSError:
        names = []

    hit = _preset_items_cache.get(game_name)
    if hit is not None and hit[0] == names:
        return hit[1]

    items = [(os.path.join(preset_dir, n), n[:-5], os.path.join(preset_dir, n))
             for n in names]
    if not items:
        items = [('NONE', f'No presets found for {game_name}', '')]
    _preset_items_cache[game_name] = (names, items)
    return items


def invalidate_preset_cache():
    """Clear all preset caches so the next draw() triggers a fresh filesystem scan."""
    global _addon_dir_cache, _addon_dir_cached
    _addon_dir_cache  = None
    _addon_dir_cached = False
    _preset_dir_cache.clear()
    _preset_items_cache.clear()
    _PRESET_EMISSIVE_CACHE.clear()
    _PRESET_SNOW_MAP_CACHE.clear()


# Slots written from a bundled placeholder DDS rather than a null -- SkinMap
# only; why, and why not BlendNormalMap, is in core/placeholder_tex.py. Left
# unoverridden by the user, _resolve_placeholder_slot below writes it through
# the same per-material make_disk_path/make_mdf_path convention every other
# slot uses -- *not* the preset's own embedded literal Texture Path
# (MK_MODS/Eku/Public/...), which belongs to whichever mod that preset was
# originally authored for, not this export.
from .placeholder_tex import (                       # noqa: E402 -- re-exported for the port
    PLACEHOLDER_SLOT_TYPES, PLACEHOLDER_FALLBACK, placeholder_dds as _prefab_placeholder_dds)


def _resolve_placeholder_slot(slot_type, tex_name, natives_root, base_path, temp_dir,
                              abbrev_map, tex_version, use_art_prefix,
                              image_to_dds, dds_to_tex, comp_cache,
                              platform_segment='STM'):
    """Write the bundled placeholder DDS for a PLACEHOLDER_SLOT_TYPES slot
    nothing overrode, and return the resulting mdf path -- same
    make_disk_path/make_mdf_path convention every other slot in this export
    uses, so the binding ends up pointing at this mod's own natives/STM/
    tree instead of the preset's borrowed literal path.

    Cached by (slot_type, source) exactly like the direct-slot-source branch
    above: every material in this batch that leaves this slot at its default
    points at the one shared physical file instead of each carrying its own
    copy of the same placeholder image.
    """
    src = _prefab_placeholder_dds(slot_type)
    if src is None:
        return None

    cache_key = (slot_type, 'MHWS_PLACEHOLDER', src)
    cached = comp_cache.get(cache_key)
    if cached is not None:
        return cached[2]

    disk_path = make_disk_path(
        natives_root, base_path, tex_name, slot_type,
        abbrev_map, tex_version, use_art_prefix, platform_segment,
    )
    write_slot_tex(
        src, disk_path, temp_dir,
        dds_fmt=None, generate_mipmaps=True,
        image_to_dds=image_to_dds,
        dds_to_tex=lambda p, o: dds_to_tex(p, tex_version, o),
    )
    mdf_path = make_mdf_path(base_path, tex_name, slot_type, abbrev_map, use_art_prefix)
    comp_cache[cache_key] = (src, disk_path, mdf_path)
    return mdf_path


def _locked_preset_for_material(material):
    """(preset_path, locked) stamped on ``material``'s packed-shader node by
    MTK_OT_ConvertToPackedShader (core/shader_ops.py), or (None, False) when
    the material was never converted through that dialog -- hand-authored,
    converted via MHWI's plain (dialog-less) path, or added via
    Add > MOD Toolkit rather than Convert.

    ``locked`` True means the path is a bundled prefab outside RE Mesh
    Editor's own Presets/ directory, so it cannot be represented by
    material_preset's own EnumProperty items at all -- the generator has to
    carry it separately (see MhwsGenMaterialEntry.preset_path_override) and
    show it read-only rather than as a re-pickable dropdown. False means an
    external preset the user picked in that same dialog: it *is* one of
    material_preset's own valid items, so it can just be assigned there
    directly and stay a normal, editable dropdown.
    """
    node = find_packed_shader_node(material)
    if node is None:
        return None, False
    return node.get(PRESET_PATH_KEY), bool(node.get(PRESET_LOCKED_KEY, False))


def guess_best_preset(material_name, preset_items):
    """Keyword-scoring heuristic — returns the best matching preset path."""
    if not preset_items or preset_items[0][0] == 'NONE':
        return 'NONE'

    mat_lower = material_name.lower()
    SCORES = {
        3: ['body', 'skin', 'eye', 'hair', 'face', 'decal', 'emissive', 'cloth'],
        2: ['_emi', 'emit', 'weapon', 'armor'],
        1: ['wp', 'ch', 'pl', 'em', 'sm', 'st', 'gm'],
    }

    best_score, best_len, best_path = -1, 9999, preset_items[0][0]
    for preset_path, preset_name, _ in preset_items:
        if preset_path == 'NONE':
            continue
        score = 0
        pl = preset_name.lower()
        for pts, kws in SCORES.items():
            for kw in kws:
                if kw in mat_lower and kw in pl:
                    score += pts
        if score > best_score or (score == best_score and len(preset_name) < best_len):
            best_score, best_len, best_path = score, len(preset_name), preset_path

    # Nothing matched: the shortest name would win, which among the bundled
    # prefabs (standard / hair / skin / ...) is hair.  A plain "standard" is the
    # right guess for an unrecognised name.  No RE Mesh Editor folder has one.
    if best_score == 0:
        for preset_path, preset_name, _ in preset_items:
            if preset_name.lower() == 'standard':
                return preset_path
    return best_path


# ── Solid texture generation ───────────────────────────────────────────────────

# ── Exact-byte image writing ───────────────────────────────────────────────────
# ``Image.save()`` does NOT write the numbers you put in ``pixels``.  Measured in
# Blender 5.1 with View Transform = Standard: assigning 0.5 and saving produces
# the byte 55, not 128 -- an sRGB->linear pass over the buffer.  Blender reads its
# own file back as 0.5 again, so the round trip *inside* Blender is self-consistent
# and the error is invisible from Python; but texconv and the game read the disk
# bytes, and those are wrong by a factor of ~2.3 in the mid-tones.
#
# Setting colorspace_settings to 'Non-Color' does not help (still 55 before the
# pixel assignment, 0 after it).  The only thing that round-trips exactly is
# writing the file ourselves -- core/tga_file.py quantises with Blender's own
# float->byte rule and was verified byte-exact through texconv.
#
# So: never hand a generated buffer to Image.save().  Go through here.
def _write_exact_rgba(arr, out_path_no_ext):
    """Write an (h, w, 4) float array in 0..1 to a TGA, returning its path.

    TGA rather than PNG because slot_resolver.write_slot_tex dispatches on the
    extension and .tga takes the normal texconv route (unlike .dds, which would
    take the passthrough branch and ship uncompressed).
    """
    from .tga_file import write_tga_rgba8
    out_path = out_path_no_ext + '.tga'
    write_tga_rgba8(out_path, arr)
    return out_path


def _generate_solid_texture_path(value, tmp_dir, name_hint, size=SOLID_SIZE):
    """
    Write a solid-colour PNG to tmp_dir and return its path.
    value: float scalar (greyscale) or colour sequence (r,g,b[,a]).
    """
    import numpy as np

    if isinstance(value, (int, float)):
        v = float(max(0.0, min(1.0, value)))
        pixel = [v, v, v, 1.0]
    else:
        vals = [float(max(0.0, min(1.0, c))) for c in list(value)[:4]]
        while len(vals) < 4:
            vals.append(1.0)
        pixel = vals

    # Built straight as an array: a solid colour never needed a bpy image, and
    # routing it through one is exactly how the value used to get mangled.
    arr = np.empty((size, size, 4), dtype=np.float32)
    arr[:, :] = pixel
    return _write_exact_rgba(arr, os.path.join(tmp_dir, f"_solid_{name_hint}"))


# ── Composition cache helpers ───────────────────────────────────────────────────

def _make_source_id(strat_val):
    """Return a hashable identifier for a PBR source, or None if uncacheable (BAKE).

    DIRECT → ('DIRECT', normalised_path)
    SOLID  → ('SOLID', (r, g, b, a))
    BAKE   → None
    """
    if not strat_val:
        return None
    strategy = strat_val[0]
    value    = strat_val[1]
    if strategy == 'DIRECT':
        # 通道和取反必须进键：同一个文件的 R/G/B/A 现在会被不同的 PBR 量各取一路
        # (metallic=R, ao=B, roughness=1-A 都来自同一张图)，只按路径缓存会把先算出来
        # 的那一路发给所有人。
        ch  = strat_val[2] if len(strat_val) > 2 else 'R'
        inv = bool(strat_val[3]) if len(strat_val) > 3 else False
        return ('DIRECT', os.path.normpath(value), ch, inv)
    if strategy == 'SOLID':
        if isinstance(value, (int, float)):
            v = round(float(value), 6)
            return ('SOLID', (v, v, v, 1.0))
        else:
            vals = [round(float(max(0.0, min(1.0, c))), 6) for c in list(value)[:4]]
            while len(vals) < 4:
                vals.append(1.0)
            return ('SOLID', tuple(vals))
    return None


def _resolve_solid_rgba(strat_val):
    """Return the 4-channel pixel value from a SOLID strategy, or None."""
    if not strat_val or strat_val[0] != 'SOLID':
        return None
    value = strat_val[1]
    if isinstance(value, (int, float)):
        v = float(max(0.0, min(1.0, value)))
        return (v, v, v, 1.0)
    else:
        vals = [float(max(0.0, min(1.0, c))) for c in list(value)[:4]]
        while len(vals) < 4:
            vals.append(1.0)
        return tuple(vals)


def _try_downgrade_slot(slot_type, strategies, pbr_channels, channel_maps):
    """If every PBR source used by *slot_type* is a constant, return the
    resulting RGBA pixel value as a 4-tuple; otherwise return None."""
    ch_map = channel_maps.get(slot_type)
    if ch_map is None:
        return None

    rgba = [0.0, 0.0, 0.0, 0.0]
    for out_ch_name, src in ch_map.items():
        out_i = _CH.get(out_ch_name)
        if out_i is None:
            return None

        if src is None:
            # Alpha channel (index 3) defaults to opaque to avoid premultiplied-alpha
            # issues when texconv converts the PNG to DDS (A=0 would zero all channels).
            rgba[out_i] = 1.0 if out_i == 3 else 0.0
        elif isinstance(src, (int, float)):
            rgba[out_i] = float(src)
        elif isinstance(src, tuple):
            pbr_type = src[0]
            in_ch_i  = src[1]
            invert   = len(src) > 2 and src[2] is True

            strat_val = strategies.get(pbr_type)
            if strat_val is None or strat_val[0] != 'SOLID':
                return None

            solid_rgba = _resolve_solid_rgba(strat_val)
            if solid_rgba is None:
                return None

            if pbr_type in PBR_CHANNEL_SELECTABLE:
                override = pbr_channels.get(pbr_type)
                if override:
                    in_ch_i = _CH.get(override, in_ch_i)

            val = solid_rgba[in_ch_i]
            if invert:
                val = 1.0 - val
            rgba[out_i] = val
        else:
            return None

    return tuple(rgba)


# ── Cycles baking ──────────────────────────────────────────────────────────────

def _bake_pbr_channel(material, pbr_type, mesh_obj, size, tmp_dir, context,
                      mesh_objects=None):
    """
    Bake one PBR channel from a Blender material via Cycles.
    Returns path to the saved PNG, or None on failure.

    Special handling:
      metallic    — temporarily routes Metallic link → Roughness, bakes as ROUGHNESS
      alpha       — temporarily routes Alpha link → Emission Color, bakes as EMIT
      emission/MMDShaderDev color/emissive — bakes as EMIT directly (no Principled needed)

    mesh_objects — optional list of mesh objects that share the same material;
                   all are selected during baking so Cycles covers every UV layout.
                   Falls back to mesh_obj when omitted / empty.
    """
    tree = material.node_tree
    shader_type = detect_shader_type(material)
    principled = _find_principled_bsdf(material) if shader_type == SHADER_PRINCIPLED else None

    if principled is None:
        # Emission / MMDShaderDev: can bake color/emissive channels as EMIT pass
        if pbr_type not in ('color', 'emissive'):
            return None
        if shader_type not in (SHADER_EMISSION, SHADER_MMD_DEV):
            return None

    img_name = f"__gen_bake_{pbr_type}"
    if img_name in bpy.data.images:
        bpy.data.images.remove(bpy.data.images[img_name])
    bake_img = bpy.data.images.new(img_name, width=size, height=size,
                                   alpha=False, float_buffer=True)

    orig_active_node = tree.nodes.active
    bake_node = tree.nodes.new('ShaderNodeTexImage')
    bake_node.image = bake_img
    tree.nodes.active = bake_node

    tmp_remove  = []   # new links to remove afterward
    tmp_restore = []   # (kind, ...) tuples describing what to undo
    guarded     = []   # (other material, its previous active node, guard node)
    guard_name  = "__gen_bake_guard"
    prev_active, prev_selected = None, None

    orig_engine = context.scene.render.engine
    # print(f"[MDF Gen]   烘培 {material.name}/{pbr_type}: 原始引擎={orig_engine}", flush=True)

    # ── Save Cycles GPU / device state ──────────────────────────────────────
    cycles_scene = context.scene.cycles
    orig_device  = cycles_scene.device
    orig_samples = cycles_scene.samples
    orig_compute_device_type = None
    orig_dev_use = {}
    try:
        cprefs = bpy.context.preferences.addons['cycles'].preferences
        orig_compute_device_type = cprefs.compute_device_type
        for d in cprefs.devices:
            orig_dev_use[d.name] = d.use
#         print(f"[MDF Gen]   烘培 {material.name}/{pbr_type}: 原始GPU后端={orig_compute_device_type}, "
#               f"活跃设备={[d.name for d in cprefs.devices if d.use]}", flush=True)
    except Exception:
        pass

    try:
        context.scene.render.engine = 'CYCLES'
        # print(f"[MDF Gen]   烘培 {material.name}/{pbr_type}: 切换后引擎={context.scene.render.engine}", flush=True)

        # ── Force GPU compute ───────────────────────────────────────────────
        try:
            cycles_scene.device = 'GPU'
            cycles_scene.samples = 1
            cprefs = bpy.context.preferences.addons['cycles'].preferences
            # Pick the first available GPU backend
            for dt in ('OPTIX', 'CUDA', 'HIP', 'METAL'):
                try:
                    cprefs.compute_device_type = dt
                    cprefs.get_devices()
                    if any(d.type == dt for d in cprefs.devices):
                        break
                except Exception:
                    continue
            for d in cprefs.devices:
                d.use = (d.type == cprefs.compute_device_type)
#             print(f"[MDF Gen]   烘培 {material.name}/{pbr_type}: "
#                   f"GPU后端={cprefs.compute_device_type}, "
#                   f"已启用={[d.name for d in cprefs.devices if d.use]}", flush=True)
        except Exception:
            pass

        bake_type   = 'EMIT' if principled is None else 'DIFFUSE'
        bake_kwargs = {}

        def _neutralise(sock_name, value):
            """Hold one Principled input at *value* for the bake, unlinking it if
            needed; the finally block below puts link and value back."""
            sock = principled.inputs.get(sock_name)
            if sock is None:
                return
            if sock.is_linked:
                tmp_restore.append(('link', sock.links[0].from_socket, sock))
                tree.links.remove(sock.links[0])
            orig = sock.default_value
            tmp_restore.append(('default', sock,
                                tuple(orig) if hasattr(orig, '__len__') else orig))
            sock.default_value = value

        if principled is not None:
            if pbr_type == 'color':
                bake_type   = 'DIFFUSE'
                bake_kwargs = {'pass_filter': {'COLOR'}}
                # Everything that takes energy away from the diffuse colour pass
                # is held neutral, linked or not.  Measured on 5.1 (base 0.8):
                # Metallic 1 or Transmission 1 bake pure black, Alpha 0.5 bakes
                # 167 instead of 231, Coat 1 bakes 223, and even the default
                # Specular IOR Level 0.5 costs 4 levels (227); with all of them
                # neutral the bake is exact.  Only the unlinked Metallic used to
                # be handled, so a metallic texture baked its metal areas black.
                _neutralise('Metallic', 0.0)
                _neutralise('Transmission Weight', 0.0)
                _neutralise('Coat Weight', 0.0)
                _neutralise('Specular IOR Level', 0.0)
                _neutralise('Alpha', 1.0)

            elif pbr_type == 'normal':
                bake_type = 'NORMAL'

            elif pbr_type == 'roughness':
                bake_type = 'ROUGHNESS'

            elif pbr_type == 'metallic':
                # Route Metallic source → Roughness socket, bake as ROUGHNESS
                bake_type   = 'ROUGHNESS'
                m_sock = principled.inputs.get('Metallic')
                r_sock = principled.inputs.get('Roughness')
                if m_sock and r_sock and m_sock.is_linked:
                    metal_from = m_sock.links[0].from_socket
                    if r_sock.is_linked:
                        rough_from = r_sock.links[0].from_socket
                        tmp_restore.append(('link', rough_from, r_sock))
                        tree.links.remove(r_sock.links[0])
                    lnk = tree.links.new(metal_from, r_sock)
                    tmp_remove.append(lnk)

            elif pbr_type == 'alpha':
                # Route Alpha source → Emission Color socket, bake as EMIT
                bake_type = 'EMIT'
                a_sock  = principled.inputs.get('Alpha')
                e_sock  = principled.inputs.get('Emission Color')
                if a_sock and e_sock and a_sock.is_linked:
                    alpha_from = a_sock.links[0].from_socket
                    if e_sock.is_linked:
                        emit_from = e_sock.links[0].from_socket
                        tmp_restore.append(('link', emit_from, e_sock))
                        tree.links.remove(e_sock.links[0])
                    lnk = tree.links.new(alpha_from, e_sock)
                    tmp_remove.append(lnk)
                # EMIT is Emission Color x Emission Strength, and 4.x defaults the
                # strength to 0: measured, an Alpha of 0.5 baked as 0, so the
                # material shipped fully transparent.  The Alpha input itself
                # also has to go to 1, or the emission is weighted by the alpha
                # it is supposed to be measuring (alpha squared).
                _neutralise('Emission Strength', 1.0)
                _neutralise('Alpha', 1.0)

            elif pbr_type == 'emissive':
                bake_type = 'EMIT'
                # Emission is weighted by Alpha too (measured: 188 -> 137 at
                # Alpha 0.5); the emissive map should not carry the cutout.
                _neutralise('Alpha', 1.0)

        # Activate all meshes that share this material (or just the single one)
        prev_active   = context.view_layer.objects.active
        prev_selected = list(context.selected_objects)
        for o in prev_selected:
            o.select_set(False)
        if mesh_objects:
            for mo in mesh_objects:
                mo.select_set(True)
            context.view_layer.objects.active = mesh_objects[0]
        else:
            mesh_obj.select_set(True)
            context.view_layer.objects.active = mesh_obj

        # Cycles bakes into the active Image Texture node of *every* material on
        # the selected objects, clearing it first -- so on a multi-material mesh
        # (still unseparated at this point) the user's own texture in material B,
        # typically the last node they clicked, was overwritten with material A's
        # bake: visible in the viewport, and lost for good once the file is saved.
        # Every other material gets a throwaway target for the duration.
        guard_img = bpy.data.images.new(guard_name, 8, 8, alpha=False, float_buffer=True)
        for o in (mesh_objects or [mesh_obj]):
            for slot in o.material_slots:
                om = slot.material
                if (om is None or om == material or not om.use_nodes
                        or any(g[0] == om for g in guarded)):
                    continue
                gnode = om.node_tree.nodes.new('ShaderNodeTexImage')
                gnode.image = guard_img
                guarded.append((om, om.node_tree.nodes.active, gnode))
                om.node_tree.nodes.active = gnode

        # print(f"[MDF Gen]   烘培 {material.name}/{pbr_type}: 开始 (type={bake_type}, size={size}, samples={cycles_scene.samples})", flush=True)
        bpy.ops.object.bake(type=bake_type, **bake_kwargs)

        from .mdf_tex_processor_base import image_to_array
        arr = image_to_array(bake_img)
        if pbr_type in _COLOR_PBR_TYPES:
            # The bake target is a float buffer, so these are linear values; a
            # colour channel has to land sRGB-encoded like an image file would.
            from .color_grade import linear_to_srgb
            arr[..., :3] = linear_to_srgb(arr[..., :3])
        out_path = _write_exact_rgba(
            arr, os.path.join(tmp_dir, f"_baked_{_slugify(material.name)}_{pbr_type}"))

        return out_path

    except Exception as e:
        print(f"[MDF Gen] Bake failed {material.name}/{pbr_type}: {e}")
        return None

    finally:
        for lnk in tmp_remove:
            try:
                tree.links.remove(lnk)
            except Exception:
                pass
        for item in tmp_restore:
            if item[0] == 'link':
                _, from_sock, to_sock = item
                tree.links.new(from_sock, to_sock)
            elif item[0] == 'default':
                _, sock, val = item
                sock.default_value = val
        tree.nodes.remove(bake_node)
        try:
            tree.nodes.active = orig_active_node
        except Exception:
            pass
        # Selection is restored here rather than after the bake: a failed bake
        # (no UVs, hidden mesh) used to leave the user's selection changed.
        if prev_selected is not None:
            for o in context.selected_objects:
                o.select_set(False)
            for o in prev_selected:
                try:
                    o.select_set(True)
                except (ReferenceError, RuntimeError):
                    pass
            context.view_layer.objects.active = prev_active
        for om, prev_node, gnode in guarded:
            try:
                om.node_tree.nodes.remove(gnode)
                om.node_tree.nodes.active = prev_node
            except Exception:
                pass
        if guard_name in bpy.data.images:
            bpy.data.images.remove(bpy.data.images[guard_name])
        if img_name in bpy.data.images:
            bpy.data.images.remove(bpy.data.images[img_name])
        context.scene.render.engine = orig_engine
        try:
            material.node_tree.update_tag()
        except Exception:
            pass
        # print(f"[MDF Gen]   烘培 {material.name}/{pbr_type}: 已恢复引擎={context.scene.render.engine}", flush=True)
        # Restore Cycles GPU / device state
        try:
            cycles_scene.device = orig_device
            cycles_scene.samples = orig_samples
        except Exception:
            pass
        if orig_compute_device_type is not None:
            try:
                cprefs = bpy.context.preferences.addons['cycles'].preferences
                cprefs.compute_device_type = orig_compute_device_type
                cprefs.get_devices()
                for d in cprefs.devices:
                    if d.name in orig_dev_use:
                        d.use = orig_dev_use[d.name]
#                 print(f"[MDF Gen]   烘培 {material.name}/{pbr_type}: "
#                       f"已恢复GPU后端={orig_compute_device_type}", flush=True)
            except Exception:
                pass


def _detect_max_tex_size(material):
    """扫描节点树，返回所有已加载图像中的最大边长；无贴图时返回 BAKE_SIZE_DEFAULT。"""
    max_size = 0
    if material and material.use_nodes:
        for node in material.node_tree.nodes:
            if node.type == 'TEX_IMAGE' and node.image:
                w, h = node.image.size
                max_size = max(max_size, w, h)
    if max_size <= 0:
        return BAKE_SIZE_DEFAULT
    # Bake at a size the game takes, rather than leave the export to resample.
    from .tex_size import snap_to_power_of_two
    return snap_to_power_of_two(max_size)


_PBR_CHANNELS = ('color', 'normal', 'roughness', 'metallic', 'alpha', 'emissive')


def detect_native_sizes(mat, strategies):
    """
    Return {channel: native_pixel_size} for all PBR channels.

    SOLID  → SOLID_SIZE (8)
    BAKE   → max texture size found in the material node tree
    DIRECT → size of the source image if loaded in bpy.data.images,
             otherwise falls back to the material's max texture size
    """
    from .tex_size import snap_to_power_of_two
    mat_max = _detect_max_tex_size(mat)
    sizes = {}
    for ch in _PBR_CHANNELS:
        sv = strategies.get(ch, ('SOLID', None))
        strat = sv[0]
        if strat == 'SOLID':
            sizes[ch] = SOLID_SIZE
        elif strat == 'BAKE':
            sizes[ch] = mat_max
        else:  # DIRECT
            path = sv[1] if len(sv) > 1 else None
            img_size = 0
            if path:
                for img in bpy.data.images:
                    if bpy.path.abspath(img.filepath) == path and img.size[0] > 0:
                        img_size = max(img.size[0], img.size[1])
                        break
            sizes[ch] = snap_to_power_of_two(img_size) if img_size > 0 else mat_max
    return sizes


def _nearest_pow2_leq(value, min_size=256):
    """Return the largest power-of-2 that is ≤ value and ≥ min_size."""
    if value <= min_size:
        return min_size
    p = 1
    while p * 2 <= value:
        p *= 2
    return p


def _maybe_resize_direct(src_path, target_size, tmp_dir):
    """
    If the source image is larger than target_size, save a scaled copy to
    tmp_dir and return its path.  Otherwise return src_path unchanged.
    Uses bpy.data.images so no Pillow dependency is required.
    """
    img = None
    try:
        # A private copy, read as data.  check_existing=True handed back the
        # user's own image: for a 16-bit PNG / TIFF / EXR (a float buffer) its
        # pixels are linearised by its sRGB colour space and premultiplied, and
        # were written raw -- the resized texture came out darker than the
        # source.  Colour space and alpha mode are set before the first .size,
        # which is what loads the buffer.
        img = bpy.data.images.load(src_path, check_existing=False)
        img.colorspace_settings.name = 'Non-Color'
        img.alpha_mode = 'CHANNEL_PACKED'
        w, h = img.size
        native = max(w, h)
        if native <= target_size:
            return src_path

        import hashlib
        tag = hashlib.md5(f"{src_path}_{target_size}".encode()).hexdigest()[:8]
        out_base = os.path.join(tmp_dir, f"resized_{tag}")

        from .mdf_tex_processor_base import image_to_array
        # Keep the aspect ratio: a non-square source used to be squashed square.
        k = target_size / native
        img.scale(max(1, round(w * k)), max(1, round(h * k)))
        return _write_exact_rgba(image_to_array(img), out_base)
    except Exception as e:
        print(f"[MDF Gen] resize failed for {src_path} → {target_size}px: {e}")
        return src_path
    finally:
        if img is not None:
            bpy.data.images.remove(img)


# ── Channel size override operator ─────────────────────────────────────────────

_VALID_POW2_SIZES = [256, 512, 1024, 2048, 4096, 8192]
_set_channel_size_items_cache: list = []


def _channel_size_enum_items(self, context):
    """Enum items callback for MHW_OT_SetChannelSize — avoids GC of string list."""
    global _set_channel_size_items_cache
    ns = self.native_size
    _set_channel_size_items_cache = [
        (str(s), f"{s}×{s}", "")
        for s in _VALID_POW2_SIZES
        if s <= ns
    ]
    return _set_channel_size_items_cache


class MHW_OT_SetChannelSize(bpy.types.Operator):
    bl_idname  = "mhw.set_channel_size"
    bl_label   = "Set Output Size"
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("core.mdf_generator_base.set_channel_size_desc")

    settings_attr: bpy.props.StringProperty()
    mat_name:      bpy.props.StringProperty()
    channel:       bpy.props.StringProperty()
    native_size:   bpy.props.IntProperty(default=1024)
    size:          bpy.props.EnumProperty(
        name="Output Size",
        description="Final output resolution for the baked/direct channel (square side length)",
        items=_channel_size_enum_items,
    )

    def invoke(self, context, event):
        settings = getattr(context.scene, self.settings_attr, None)
        current  = 0
        if settings:
            for entry in settings.material_list:
                if entry.blender_material == self.mat_name:
                    current = getattr(entry, f"bake_size_{self.channel}", 0)
                    break
        # Pre-select current override, or fall back to native (clamped to valid)
        target = current if current > 0 else self.native_size
        valid  = [s for s in _VALID_POW2_SIZES if s <= self.native_size]
        if valid:
            best = max((s for s in valid if s <= target), default=valid[0])
            self.size = str(best)
        return context.window_manager.invoke_props_dialog(self, width=200)

    def draw(self, context):
        col = self.layout.column()
        col.label(text=T("core.mdf_generator_base.native_size_label").format(size=self.native_size))
        col.prop(self, "size", text=T("core.mdf_generator_base.output_size_label"))

    def execute(self, context):
        settings = getattr(context.scene, self.settings_attr, None)
        if not settings:
            return {'CANCELLED'}
        for entry in settings.material_list:
            if entry.blender_material == self.mat_name:
                setattr(entry, f"bake_size_{self.channel}", int(self.size))
                return {'FINISHED'}
        return {'CANCELLED'}


# ── Shader source toggle operator ───────────────────────────────────────────
# Plain prop(expand=True) on a *dynamic* items= enum renders blank button text
# in Blender (works fine as a dropdown, only breaks in expand mode) -- so the
# PBR/Slot choice is drawn as two of these buttons instead, matching the
# toggle_blank/toggle_ccl/watermark_toggle pattern used elsewhere.

class MHW_OT_SetShaderSource(bpy.types.Operator):
    bl_idname  = "mhw.set_shader_source"
    bl_label   = "Set Shader Source"
    bl_options = {'INTERNAL', 'UNDO'}

    settings_attr: bpy.props.StringProperty()
    mat_name:      bpy.props.StringProperty()
    value:         bpy.props.StringProperty()

    def execute(self, context):
        settings = getattr(context.scene, self.settings_attr, None)
        if not settings:
            return {'CANCELLED'}
        for entry in settings.material_list:
            if entry.blender_material == self.mat_name:
                entry.shader_source = self.value
                return {'FINISHED'}
        return {'CANCELLED'}



#: What Copy / Paste carries between generator entries: the user's own choices,
#: not what Refresh derives. Bake sizes stay behind -- they are per texture.
_CLIPBOARD_FIELDS = (
    'material_preset', 'shader_source', 'use_toon', 'generate_mipmaps',
    'skip_textures', 'use_ao', 'ao_image', 'ao_ch', 'ao_inv', 'ao_strength',
    'hide_snow_overlay',
)


def ticked_entries(entries):
    """The entries Generate makes: the ticked ones."""
    return [e for e in entries if getattr(e, "generate", True)]


_TICK_DESC = {"ALL": "core.mdf_generator_ui_base.tick_all_desc",
              "NONE": "core.mdf_generator_ui_base.tick_none_desc",
              "INVERT": "core.mdf_generator_ui_base.tick_invert_desc"}


class MHW_OT_GenTickMaterials(bpy.types.Operator):
    """Tick every material in the generator's list, none, or swap them."""
    bl_idname  = "mhw.gen_tick_materials"
    bl_label   = "Tick Materials"
    bl_options = {'INTERNAL', 'UNDO'}

    settings_attr: bpy.props.StringProperty()
    action: bpy.props.EnumProperty(items=(('ALL', "All", ""), ('NONE', "None", ""),
                                          ('INVERT', "Invert", "")))

    @classmethod
    def description(cls, context, properties):
        return T(_TICK_DESC.get(properties.action, "core.mdf_generator_ui_base.tick_all_desc"))

    def execute(self, context):
        settings = getattr(context.scene, self.settings_attr, None)
        if settings is None:
            return {'CANCELLED'}
        for e in settings.material_list:
            e.generate = (True if self.action == 'ALL' else False if self.action == 'NONE'
                          else not e.generate)
        return {'FINISHED'}


def _entry_by_name(settings, mat_name):
    return next((e for e in settings.material_list if e.blender_material == mat_name), None)


class MHW_OT_GenCopyMaterial(bpy.types.Operator):
    bl_idname  = "mhw.gen_copy_material"
    bl_label   = "Copy Material Settings"
    bl_options = {'INTERNAL'}

    settings_attr: bpy.props.StringProperty()
    mat_name:      bpy.props.StringProperty()

    @classmethod
    def description(cls, context, properties):
        return T("core.mdf_generator_ui_base.copy_desc")

    def execute(self, context):
        settings = getattr(context.scene, self.settings_attr, None)
        entry = _entry_by_name(settings, self.mat_name) if settings else None
        if entry is None:
            return {'CANCELLED'}
        data = {f: getattr(entry, f) for f in _CLIPBOARD_FIELDS if hasattr(entry, f)}
        # A locked prefab's preset is not one of the dropdown's items, so there
        # is no preset of its to carry.
        if getattr(entry, 'preset_locked', False):
            data.pop('material_preset', None)
        settings.clipboard_json = json.dumps(data)
        self.report({'INFO'}, T("core.mdf_tex_processor_base.copied_material").format(name=self.mat_name))
        return {'FINISHED'}


class MHW_OT_GenPasteMaterial(bpy.types.Operator):
    bl_idname  = "mhw.gen_paste_material"
    bl_label   = "Paste Material Settings"
    bl_options = {'INTERNAL', 'UNDO'}

    settings_attr: bpy.props.StringProperty()
    mat_name:      bpy.props.StringProperty()

    @classmethod
    def description(cls, context, properties):
        return T("core.mdf_generator_ui_base.paste_desc")

    def execute(self, context):
        settings = getattr(context.scene, self.settings_attr, None)
        entry = _entry_by_name(settings, self.mat_name) if settings else None
        if entry is None:
            return {'CANCELLED'}
        if not settings.clipboard_json:
            self.report({'WARNING'}, T("core.mdf_tex_processor_base.clipboard_empty"))
            return {'CANCELLED'}
        data = json.loads(settings.clipboard_json)
        for field, value in data.items():
            if field not in _CLIPBOARD_FIELDS or not hasattr(entry, field):
                continue
            # A locked prefab keeps its preset; the PBR/slot choice only exists
            # on packed-shader materials.
            if field == 'material_preset' and getattr(entry, 'preset_locked', False):
                continue
            if field == 'shader_source' and not getattr(entry, 'uses_packed_shader', False):
                continue
            try:
                setattr(entry, field, value)
            except Exception:
                pass             # e.g. a preset the target's dropdown does not list
        return {'FINISHED'}

def _get_pbr_paths(material, strategies, tmp_dir, bake_size, context, mesh_obj,
                   channel_sizes=None, mesh_objects=None):
    """
    Resolve each PBR strategy to a file path.
    Returns dict {pbr_type: path_or_None}.

    mesh_objects — optional list of mesh objects sharing the same material;
                   forwarded to _bake_pbr_channel so every UV layout is baked.
    """
    paths = {}
    for pbr_type, strat_val in strategies.items():
        strategy    = strat_val[0]
        value       = strat_val[1]
        # Per-channel size override: 0 means "use global bake_size"
        ch_override = (channel_sizes or {}).get(pbr_type, 0)
        ch_size     = ch_override if ch_override > 0 else bake_size

        if strategy == 'DIRECT':
            src = value
            if ch_override > 0:
                src = _maybe_resize_direct(src, ch_override, tmp_dir)
            paths[pbr_type] = src

        elif strategy == 'SOLID':
            hint = f"{_slugify(material.name)}_{pbr_type}"
            paths[pbr_type] = _generate_solid_texture_path(
                value, tmp_dir, hint, size=SOLID_SIZE)

        elif strategy == 'BAKE':
            if mesh_obj:
                _t_bake = time.time()
                paths[pbr_type] = _bake_pbr_channel(
                    material, pbr_type, mesh_obj, ch_size, tmp_dir, context,
                    mesh_objects=mesh_objects)
                print(f"[MDF Gen]   烘培 {pbr_type}: {time.time() - _t_bake:.2f}s", flush=True)
            else:
                print(f"[MDF Gen] No mesh found for baking {material.name}/{pbr_type}, skipping")
                paths[pbr_type] = None
    return paths


# ── Mesh helpers ───────────────────────────────────────────────────────────────

def _slugify(name):
    """Convert to filesystem-safe slug (ASCII, no spaces)."""
    slug = re.sub(r'[^\w\-]', '_', name)
    return slug.strip('_') or 'material'


def _strip_blender_suffix(name):
    """
    Strip Blender's auto-generated duplicate suffix (.001, .002, …) from a
    material name so that 'MyMat.001' resolves to the same tex_name as 'MyMat'.
    Only strips when the suffix is purely numeric (Blender's pattern).
    """
    return re.sub(r'\.\d+$', '', name)


def re_name_map(material_names):
    """``{blender material: RE material name}``, the name used for the MDF material,
    the separated mesh (``Group_0_Sub_N__<name>``) and the texture files.

    Names that differ only by Blender's ``.001`` suffix share one name on purpose
    (an import duplicate of the same material).  Names that only collide once
    slugified -- ``skirts`` and ``skirts+`` both become ``skirts`` -- are different
    materials: the first in sort order keeps the slug, the rest get ``_1``, ``_2``...
    Sharing the slug there gave the MDF two materials of one name, which RE Mesh
    Editor refuses to export (and the textures of one overwrote the other's).
    """
    groups = {}
    for n in sorted(set(material_names), key=lambda n: (_strip_blender_suffix(n), n)):
        base = _strip_blender_suffix(n)
        groups.setdefault(_slugify(base), {}).setdefault(base, []).append(n)
    taken = set(groups)
    out = {}
    for slug, bases in groups.items():
        for i, names in enumerate(bases.values()):
            name = slug
            if i:
                k = i
                while f"{slug}_{k}" in taken:
                    k += 1
                name = f"{slug}_{k}"
                taken.add(name)
            for n in names:
                out[n] = name
    return out


def collection_name_map(mesh_col):
    """``re_name_map`` over every material the collection's meshes use ({} without one)."""
    if mesh_col is None:
        return {}
    return re_name_map({slot.material.name for o in mesh_col.all_objects if o.type == 'MESH'
                        for slot in o.material_slots if slot.material is not None})


def colliding_tex_names(entries):
    """``[(name, [blender materials])]`` for the names two or more *entries* share.

    _strip_blender_suffix is deliberate -- a ``Body.001`` is usually an import
    duplicate of ``Body`` and should land on the same files -- but when the two
    really are different materials, the later one silently overwrites the
    earlier one's textures and gets the same MDF material name.  The generator
    cannot tell the cases apart, so it says so instead of guessing.  (Names that
    only collide once slugified are told apart by ``re_name_map``.)
    """
    groups = {}
    for e in entries:
        mat = getattr(e, 'blender_material', '') or ''
        if mat:
            groups.setdefault(_strip_blender_suffix(mat), []).append(mat)
    return [(_slugify(n), ms) for n, ms in groups.items() if len(ms) > 1]


def report_tex_name_collisions(op, entries):
    clashes = colliding_tex_names(entries)
    if clashes:
        op.report({'WARNING'}, T("core.mdf_generator_base.tex_name_collision").format(
            n=len(clashes), names="; ".join(" / ".join(ms) for _n, ms in clashes[:3])))


# ── RE Engine Group_G_Sub_S__Name mesh naming ───────────────────────────────

_GROUP_SUB_RE = re.compile(r'^Group_(\d+)_Sub_(\d+)__(.+)$')


def _parse_group_sub_name(obj_name):
    """The embedded material name from an already-separated RE Engine mesh
    name (Group_G_Sub_S__Name), or None when obj_name doesn't match that
    shape at all, or when Name itself carries a Blender collision suffix
    (Name.001) -- that marks this particular object as a duplicate/copy
    whose embedded name is not trustworthy as *the* name for its material
    (see _material_name_for)."""
    m = _GROUP_SUB_RE.match(obj_name)
    if not m:
        return None
    name = m.group(3)
    if re.search(r'\.\d+$', name):
        return None
    return name


def _material_name_for(mat_name, mesh_objects, name_map=None):
    """The name to give this material's MDF2 materialName -- and, when it
    came from a mesh, the reason _separate_mesh_by_material below leaves
    that mesh's own name alone instead of churning it every generator run.

    Prefers the embedded name from an already-separated, standard-format
    mesh (Group_G_Sub_S__Name) over a slug of the Blender material's own
    name: an import that already split per material can carry the real
    intended name there even when the material datablock itself only has a
    generic one (e.g. "Material.003" after a merge that did not preserve
    names). Falls back to the original scheme -- a slug of the material's
    own name -- when no mesh has a trustworthy embedded name.

    _UseSC is deliberately *not* stripped here: that only ever affects the
    generated texture filenames/paths (see tex_name in
    _process_one_material), never the material's own name.
    """
    for obj in mesh_objects:
        name = _parse_group_sub_name(obj.name)
        if name is not None:
            return name
    if name_map and mat_name in name_map:
        return name_map[mat_name]
    return _slugify(_strip_blender_suffix(mat_name))


def import_read_preset_json():
    """Locate and return readPresetJSON from RE Mesh Editor."""
    import sys, importlib, inspect

    def _wrap_if_needed(fn):
        # Old RE Mesh Editor versions only accept (filepath,); wrap for compatibility.
        try:
            nparams = len(inspect.signature(fn).parameters)
        except (ValueError, TypeError):
            nparams = 2
        if nparams >= 2:
            return fn
        def _compat(filepath, targetCollection=None):
            return fn(filepath)
        return _compat

    for key, mod in sys.modules.items():
        if key.endswith('.modules.mdf.re_mdf_presets'):
            fn = getattr(mod, 'readPresetJSON', None)
            if fn:
                return _wrap_if_needed(fn)
    import addon_utils
    for mod in addon_utils.modules():
        pkg = getattr(mod, '__package__', None) or getattr(mod, '__name__', '')
        if not pkg:
            continue
        try:
            m = importlib.import_module(f"{pkg}.modules.mdf.re_mdf_presets")
            fn = getattr(m, 'readPresetJSON', None)
            if fn:
                return _wrap_if_needed(fn)
        except Exception:
            continue
    return None


def _import_create_mdf_collection():
    """Locate createMDFCollection from RE Mesh Editor's blender_re_mdf module."""
    import sys, importlib
    for key, mod in sys.modules.items():
        if key.endswith('.modules.mdf.blender_re_mdf'):
            fn = getattr(mod, 'createMDFCollection', None)
            if fn:
                return fn
    import addon_utils
    for mod in addon_utils.modules():
        pkg = getattr(mod, '__package__', None) or getattr(mod, '__name__', '')
        if not pkg:
            continue
        try:
            m = importlib.import_module(f"{pkg}.modules.mdf.blender_re_mdf")
            fn = getattr(m, 'createMDFCollection', None)
            if fn:
                return fn
        except Exception:
            continue
    return None


# ── MHWI (MHW Model Editor) utilities ─────────────────────────────────────────

def _get_mhwi_module_file():
    """Return the __file__ of MHW Model Editor's mrl3_presets module, or None."""
    import sys, importlib
    for key, mod in sys.modules.items():
        if key.endswith('.modules.mrl3.mrl3_presets'):
            return mod.__file__
    import addon_utils
    for mod in addon_utils.modules():
        pkg = getattr(mod, '__package__', None) or getattr(mod, '__name__', '')
        if not pkg:
            continue
        try:
            m = importlib.import_module(f"{pkg}.modules.mrl3.mrl3_presets")
            return m.__file__
        except Exception:
            continue
    return None


def get_mhwi_preset_dir():
    """Return path to MHW Model Editor's MaterialPresets/ directory, or None."""
    f = _get_mhwi_module_file()
    if not f:
        return None
    d = os.path.join(os.path.dirname(f), 'MaterialPresets')
    return d if os.path.isdir(d) else None


def bundled_mhwi_preset():
    """This addon's own copy of MHW Model Editor's ``Standard.json``, or None.

    MHW Model Editor ships ``MaterialPresets/`` empty, so a fresh install has no
    preset to pick and the generator refused to run at all.  The bundled copy is
    the floor under that: a generic ``PL_Mt`` material, which is what the user
    would have picked anyway.
    """
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        'assets', 'mhwi', 'mrl3_presets', 'Standard.json')
    return path if os.path.isfile(path) else None


#: (key, items) -- see load_mhwi_preset_enum_items.
_mhwi_preset_items_cache = (None, None)


def load_mhwi_preset_enum_items():
    """EnumProperty items from MHW Model Editor's MaterialPresets, else the
    bundled fallback.  'NONE' is only reached when even that is missing.

    Rescanned on every call like load_preset_enum_items, and for the same reason
    the unchanged result is handed back as the same list object: Blender keeps
    the pointers an items= callback returns, and core/stable_enum.py calls this
    from the enum's get()."""
    global _mhwi_preset_items_cache
    paths = []
    preset_dir = get_mhwi_preset_dir()
    if preset_dir:
        try:
            for entry in sorted(os.scandir(preset_dir), key=lambda e: e.name):
                if entry.is_file() and entry.name.endswith('.json'):
                    paths.append((entry.path, entry.name[:-5]))
        except Exception:
            pass
    key = (tuple(paths), get_lang())
    if _mhwi_preset_items_cache[0] == key:
        return _mhwi_preset_items_cache[1]
    if paths:
        items = [(path, name, path) for path, name in paths]
    else:
        fallback = bundled_mhwi_preset()
        if fallback:
            items = [(fallback, T("core.mdf_generator_base.mhwi_preset_bundled"), fallback)]
        else:
            items = [('NONE', T("core.mdf_generator_base.mhwi_preset_none"), '')]
    _mhwi_preset_items_cache = (key, items)
    return items


def _import_mhwi_create_collection():
    """Locate createCollection from MHW Model Editor's blender_functions module."""
    import sys, importlib
    for key, mod in sys.modules.items():
        if key.endswith('.modules.common.blender_functions'):
            fn = getattr(mod, 'createCollection', None)
            if fn:
                return fn
    import addon_utils
    for mod in addon_utils.modules():
        pkg = getattr(mod, '__package__', None) or getattr(mod, '__name__', '')
        if not pkg:
            continue
        try:
            m = importlib.import_module(f"{pkg}.modules.common.blender_functions")
            fn = getattr(m, 'createCollection', None)
            if fn:
                return fn
        except Exception:
            continue
    return None


def _import_mhwi_tex_convert():
    """Locate convertDDSFileToTex from MHW Model Editor."""
    import sys, importlib
    for key, mod in sys.modules.items():
        if key.endswith('.modules.tex.tex_function'):
            fn = getattr(mod, 'convertDDSFileToTex', None)
            if fn:
                return fn
    import addon_utils
    for mod in addon_utils.modules():
        pkg = getattr(mod, '__package__', None) or getattr(mod, '__name__', '')
        if not pkg:
            continue
        try:
            tm = importlib.import_module(f"{pkg}.modules.tex.tex_function")
            fn = getattr(tm, 'convertDDSFileToTex', None)
            if fn:
                return fn
        except Exception:
            continue
    return None


def _import_mhwi_read_preset():
    """Locate readPresetJSON from MHW Model Editor's mrl3_presets module."""
    import sys, importlib
    for key, mod in sys.modules.items():
        if key.endswith('.modules.mrl3.mrl3_presets'):
            fn = getattr(mod, 'readPresetJSON', None)
            if fn:
                return fn
    import addon_utils
    for mod in addon_utils.modules():
        pkg = getattr(mod, '__package__', None) or getattr(mod, '__name__', '')
        if not pkg:
            continue
        try:
            m = importlib.import_module(f"{pkg}.modules.mrl3.mrl3_presets")
            fn = getattr(m, 'readPresetJSON', None)
            if fn:
                return fn
        except Exception:
            continue
    return None


def _call_mhwi_read_preset(filepath, target_col):
    """
    Call MHW Model Editor's readPresetJSON with a specific target collection.

    readPresetJSON() reads from bpy.context.scene.mhw_mrl3_toolpanel.mrl3Collection
    and returns True/False instead of the new object.  We temporarily override the
    collection pointer, diff collection contents before/after, and return the new obj.
    """
    readPresetJSON = _import_mhwi_read_preset()
    if readPresetJSON is None:
        raise RuntimeError("Cannot find readPresetJSON from MHW Model Editor")

    before = {obj.name for obj in target_col.all_objects}

    toolpanel = bpy.context.scene.mhw_mrl3_toolpanel
    original_col = toolpanel.mrl3Collection
    toolpanel.mrl3Collection = target_col
    try:
        result = readPresetJSON(filepath)
    finally:
        toolpanel.mrl3Collection = original_col

    if not result:
        raise RuntimeError(f"readPresetJSON returned False for '{filepath}'")

    after = {obj.name for obj in target_col.all_objects}
    new_names = after - before
    if not new_names:
        raise RuntimeError("readPresetJSON succeeded but no new object in collection")

    return target_col.all_objects[next(iter(new_names))]


# ── Mesh helpers ───────────────────────────────────────────────────────────────

def _find_meshes_by_material(collection, material_name):
    """
    在指定集合中查找所有使用指定材质的 MESH 物体。
    返回 list，可能为空。

    借鉴 SmartBatchBake 阶段二的 find_same_material_objects 思路：
    遍历集合 → 检查每个物体的材质槽 → 收集匹配的网格。
    """
    if not collection or not material_name:
        return []
    matched = []
    for obj in collection.all_objects:
        if obj.type != 'MESH':
            continue
        for slot in obj.material_slots:
            if slot.material and slot.material.name == material_name:
                matched.append(obj)
                break
    return matched


def _separate_mesh_by_material(context, mesh_col, *, only=None):
    """
    Separate every multi-material mesh in the collection by material, then
    rename the resulting objects to RE Engine format: Group_0_Sub_N__MatName
    -- except ones that already are (_parse_group_sub_name), which are left
    untouched rather than churned (renumbered and possibly reslugified) on
    every single generator run. That is also what makes _material_name_for
    above trustworthy: a mesh this function leaves alone keeps the same name
    the material was just given.
    """
    # Snapshot — the list grows during separation
    initial = [o for o in mesh_col.all_objects if o.type == 'MESH']
    excluded = set(initial) - only if only is not None else set()
    initial = [o for o in initial if o not in excluded]

    for obj in context.scene.objects:
        obj.select_set(False)

    for obj in initial:
        if not obj.data or len(obj.data.materials) <= 1:
            continue
        context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.separate(type='MATERIAL')
        bpy.ops.object.mode_set(mode='OBJECT')
        obj.select_set(False)

    for obj in context.scene.objects:
        obj.select_set(False)

    all_mesh_objs = [o for o in mesh_col.all_objects if o.type == 'MESH']

    # Sub-indices already spoken for by objects being left alone, so the
    # freshly (re)named ones below don't collide with them.
    used_subs = set()
    to_rename = []
    for obj in all_mesh_objs:
        if _parse_group_sub_name(obj.name) is not None:
            used_subs.add(int(_GROUP_SUB_RE.match(obj.name).group(2)))
        elif obj not in excluded:
            to_rename.append(obj)

    name_map = re_name_map({o.data.materials[0].name for o in to_rename
                            if o.data.materials and o.data.materials[0] is not None})
    sub_index = 0
    for obj in sorted(to_rename, key=lambda o: o.name):
        while sub_index in used_subs:
            sub_index += 1
        mat  = obj.data.materials[0] if obj.data.materials else None
        slug = name_map[mat.name] if mat else f"unnamed_{sub_index}"
        new_name      = f"Group_0_Sub_{sub_index}__{slug}"
        obj.name      = new_name
        obj.data.name = new_name
        used_subs.add(sub_index)
        sub_index    += 1


# ── Base operator: Refresh ─────────────────────────────────────────────────────

# User-editable fields on a material_list entry. Preserved by name across a
# refresh instead of being wiped by clear()-and-rebuild; everything else
# (strategy_display, strat_*, native_size_*, uses_packed_shader,
# preset_locked, preset_path_override) is re-derived from the material every
# time since it reflects current material/shader state, not a user choice.
# Not every game's entry PropertyGroup has every field (e.g. only MHWI has
# hide_snow_overlay/ao_strength) -- getattr(..., None) below skips the rest.
_PRESERVED_ENTRY_FIELDS = (
    'generate', 'expanded', 'slots_expanded', 'material_preset', 'shader_source', 'use_toon',
    'generate_mipmaps', 'skip_textures',
    'use_ao', 'ao_image', 'ao_ch', 'ao_inv', 'ao_strength',
    'hide_snow_overlay',
    'bake_size_color', 'bake_size_normal', 'bake_size_roughness',
    'bake_size_metallic', 'bake_size_alpha', 'bake_size_emissive',
)


class MdfGenRefreshBase(bpy.types.Operator):
    bl_label   = "Refresh"
    bl_options = {'INTERNAL'}
    _settings_attr = ""
    _game_name     = ""

    @classmethod
    def _load_preset_items(cls):
        """Override in subclasses that use a different preset system (e.g. MHWI)."""
        return load_preset_enum_items(cls._game_name)

    def execute(self, context):
        cls      = type(self)
        settings = getattr(context.scene, cls._settings_attr)

        mesh_col = settings.mesh_collection
        if not mesh_col:
            self.report({'ERROR'}, T("core.mdf_generator_base.select_mesh_collection"))
            return {'CANCELLED'}

        mat_names = set()
        mesh_counts = {}
        for obj in mesh_col.all_objects:
            if obj.type == 'MESH':
                for mat in {m for m in obj.data.materials if m}:
                    mat_names.add(mat.name)
                    mesh_counts[mat.name] = mesh_counts.get(mat.name, 0) + 1

        if not mat_names:
            self.report({'ERROR'}, T("core.mdf_generator_base.no_materials_in_collection"))
            return {'CANCELLED'}

        preset_items = cls._load_preset_items()

        # Snapshot user-adjusted settings before rebuilding, keyed by material
        # name, so they can be re-applied instead of lost to clear().
        preserved = {}
        carried = {}
        for old in settings.material_list:
            preserved[old.blender_material] = {
                field: getattr(old, field, None) for field in _PRESERVED_ENTRY_FIELDS
            }
            if getattr(old, 'preset_locked', False) and getattr(old, 'preset_path_override', ""):
                carried[old.blender_material] = old.preset_path_override

        settings.material_list.clear()

        for mat_name in sorted(mat_names):
            mat = bpy.data.materials.get(mat_name)
            if not mat:
                continue

            shader_type  = detect_shader_type(mat)
            item = settings.material_list.add()
            item.blender_material = mat_name
            # Recorded once here rather than probed on every UI redraw.
            try:
                item.uses_packed_shader = (shader_type == SHADER_MTK_PACK)
            except AttributeError:
                pass

            if shader_type == SHADER_MTK_PACK:
                try:
                    item.shader_source = guess_shader_source_default(mat)
                except Exception:
                    pass
                strategies = packed_shader_strategies(mat, item.shader_source)
            else:
                strategies = analyze_material_strategies(mat)

            locked_path, locked = _locked_preset_for_material(mat)
            if locked and locked_path:
                # A bundled prefab -- not one of preset_items, so it cannot go
                # through material_preset at all. Carried separately; the
                # dropdown itself is left at whatever guess_best_preset would
                # give it (inert -- _process_one_material reads the override
                # first) and the UI shows a read-only label instead.
                try:
                    item.preset_locked = True
                    item.preset_path_override = locked_path
                except AttributeError:
                    pass
                best = guess_best_preset(mat_name, preset_items)
            elif locked_path:
                # An external preset picked in the same dialog -- a real
                # entry in preset_items, so it can be assigned normally and
                # stays a live, re-editable dropdown.
                try:
                    item.preset_locked = False
                    item.preset_path_override = ""
                except AttributeError:
                    pass
                best = locked_path
            elif mat_name in carried:
                # A bundled prefab put on the entry from outside (quick make's
                # Generate Materials): the material has no node to stamp it on,
                # so the entry is all that remembers it.
                try:
                    item.preset_locked = True
                    item.preset_path_override = carried[mat_name]
                except AttributeError:
                    pass
                best = guess_best_preset(mat_name, preset_items)
            else:
                try:
                    item.preset_locked = False
                    item.preset_path_override = ""
                except AttributeError:
                    pass
                best = guess_best_preset(mat_name, preset_items)
            try:
                item.material_preset = best
            except Exception:
                pass

            # Auto-enable toon for emissive-style shaders
            if shader_type in (SHADER_EMISSION, SHADER_MMD_DEV):
                try:
                    item.use_toon = True
                except Exception:
                    pass

            # Strategy summary shown in collapsed view
            parts = []
            for pt in ('color', 'normal', 'roughness', 'metallic', 'alpha', 'emissive'):
                sv = strategies.get(pt, ('?', None))
                parts.append(f"{pt[0].upper()}:{strategy_label(sv[0])}")
            item.strategy_display = '  '.join(parts)

            # Per-channel strategy labels and sources (for the detail view)
            for pt in ('color', 'metallic', 'roughness', 'normal', 'alpha', 'emissive'):
                sv = strategies.get(pt, ('?', None))
                setattr(item, f"strat_{pt}", strategy_label(sv[0]))
                try:
                    setattr(item, f"src_{pt}", strategy_source_text(sv))
                except AttributeError:
                    pass
            try:
                item.mesh_count = mesh_counts.get(mat_name, 0)
            except AttributeError:
                pass

            # Per-channel native sizes (for the resize button in the UI)
            native_sizes = detect_native_sizes(mat, strategies)
            for pt in _PBR_CHANNELS:
                try:
                    setattr(item, f"native_size_{pt}", native_sizes.get(pt, 0))
                except Exception:
                    pass

            # Re-apply this material's own previous adjustments, if any,
            # over the freshly-guessed defaults set above.
            old_values = preserved.get(mat_name)
            if old_values:
                for field, value in old_values.items():
                    if value is None:
                        continue
                    try:
                        setattr(item, field, value)
                    except Exception:
                        pass

        self.report({'INFO'}, T("core.mdf_generator_base.scanned_materials").format(n=len(settings.material_list)))
        return {'FINISHED'}


# ── Headless entry point ───────────────────────────────────────────────────────

#: Game code -> that game's MdfGenProcessBase subclass, registered by each game's
#: generator module.  The class is only used for its configuration attributes
#: (_tex_version, _abbrev_map, _channel_maps, ...); core code stays free of any
#: games/* import this way.
_GENERATORS = {}


def register_generator(game_code, process_cls):
    _GENERATORS[game_code] = process_cls


def unregister_generator(game_code):
    _GENERATORS.pop(game_code, None)


def generator_for(game_code):
    return _GENERATORS.get(game_code)


class _Runner:
    """Stands in for the operator instance: _process_one_material only uses
    ``self`` to collect the channels it could not resolve."""

    def __init__(self):
        self._unresolved_channels = []


def generate_materials(context, cls, entries, settings, mesh_col, mdf_col,
                       natives_root, base_path, tex_utils=None, read_preset=None):
    """Run *cls*'s per-material pipeline over *entries* into *mdf_col*.

    ``(generated, failed, unresolved channels)``.  *entries* only need the
    attributes a material_list entry has (blender_material, material_preset,
    generate_mipmaps, ...), so the pre-export check's 「使用生成器快捷生成」
    passes plain objects for the few materials it fills in, and the generator's
    own button passes its list -- one pipeline, so the two cannot drift apart.
    *base_path* is final (any _path_fixed_prefix already applied).
    """
    if tex_utils is None:
        tex_utils = _import_tex_utils()
    if read_preset is None:
        read_preset = import_read_preset_json()
        if read_preset is None:
            raise RuntimeError("RE Mesh Editor preset reader unavailable")
    image_to_dds, dds_to_tex = tex_utils
    runner = _Runner()
    temp_dir = tempfile.mkdtemp(prefix="mdf_gen_")
    comp_cache = {}  # (slot_type, source_ids, pbr_channels) → (composed, disk, mdf)
    ok = failed = 0
    try:
        for entry in entries:
            try:
                _t_mat = time.time()
                MdfGenProcessBase._process_one_material(
                    runner, context, entry, settings, mdf_col,
                    natives_root, base_path, temp_dir,
                    image_to_dds, dds_to_tex, read_preset, cls, mesh_col,
                    comp_cache,
                )
                ok += 1
                print(f"[{cls._log_tag}] OK: {entry.blender_material} ({time.time() - _t_mat:.2f}s)")
            except Exception as e:
                import traceback
                print(f"[{cls._log_tag}] FAIL {entry.blender_material}: {e}")
                traceback.print_exc()
                failed += 1
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
    return ok, failed, runner._unresolved_channels


class QuickEntry:
    """A material_list entry with the generator's defaults, for a material the
    user never refreshed into the panel.  Only the preset is chosen; everything
    else is what a fresh Refresh would put there."""

    def __init__(self, material, preset_path):
        self.blender_material = material.name
        locked_path, locked = _locked_preset_for_material(material)
        self.preset_locked = bool(locked and locked_path)
        self.preset_path_override = locked_path if self.preset_locked else ""
        self.material_preset = preset_path
        self.shader_source = guess_shader_source_default(material)
        self.use_toon = False
        self.generate_mipmaps = True
        self.skip_textures = False
        self.use_ao = False
        self.ao_image = ""
        self.ao_ch = 'R'
        self.ao_inv = False
        for pt in ('color', 'normal', 'roughness', 'metallic', 'alpha', 'emissive'):
            setattr(self, f"bake_size_{pt}", 0)


# ── Base operator: Process ─────────────────────────────────────────────────────

class MdfGenProcessBase(bpy.types.Operator):
    bl_label   = "Generate MDF2 + Textures"
    # 'UNDO': this creates the MDF/MRL3 objects and separates meshes, and an op
    # that creates scene data without it pushes no undo step at all -- the next
    # Ctrl+Z then crashes Blender in the outliner draw (measured on the reference-
    # model import and the batch importers).  Written files are not taken back.
    bl_options = {'REGISTER', 'UNDO'}

    _settings_attr     = ""
    _game_name         = ""
    _natives_root_key  = ""
    _tex_version       = 0
    _use_art_prefix    = True
    _path_fixed_prefix = ""   # Optional path segment prepended to texture_base_path (e.g. RE4)
    _abbrev_map        = {}
    _channel_maps      = {}
    _null_tex_by_type  = {}
    _slot_nulls        = None   # SlotNulls; built from _null_tex_by_type when unset
    # Slots written from a bundled DDS -- MHWS's SkinMap only. Per game: Rise has
    # a SkinMap slot too, bound to its own engine texture, and MHWS's skin tone
    # must not land in a Rise mod.
    _placeholder_slots = frozenset()
    # See MdfTexProcessBase._octahedral_slot_types: per game, none here.
    _octahedral_slot_types = frozenset()
    _srgb_slot_types   = SRGB_SLOT_TYPES   # the game's own set is its profile's srgb_slots
    _log_tag           = "MDF Gen"
    _bake_size         = BAKE_SIZE_DEFAULT

    def execute(self, context):
        _t_total = time.time()
        self._unresolved_channels = []
        cls      = type(self)
        settings = getattr(context.scene, cls._settings_attr)

        natives_root = context.scene.get(cls._natives_root_key, "")
        if not natives_root or not os.path.isdir(natives_root):
            self.report({'ERROR'}, T("core.mdf_generator_base.set_natives_root"))
            return {'CANCELLED'}

        mesh_col = settings.mesh_collection
        if not mesh_col:
            self.report({'ERROR'}, T("core.mdf_generator_base.select_mesh_collection"))
            return {'CANCELLED'}

        base_path = settings.texture_base_path.strip()
        if not base_path:
            self.report({'ERROR'}, T("core.mdf_generator_base.fill_base_path"))
            return {'CANCELLED'}

        if cls._path_fixed_prefix:
            base_path = cls._path_fixed_prefix.strip('/') + '/' + base_path.strip('/')

        if not settings.material_list:
            self.report({'ERROR'}, T("core.mdf_generator_base.click_refresh_first"))
            return {'CANCELLED'}

        print(f"[{cls._log_tag}] {'='*40}", flush=True)

        ImageListToDDS, DDSToTex = _import_tex_utils()

        _t_import = time.time()
        readPresetJSON = import_read_preset_json()
        # print(f"[{cls._log_tag}] 加载 Preset 模块: {time.time() - _t_import:.2f}s", flush=True)
        if readPresetJSON is None:
            self.report({'ERROR'}, T("core.mdf_generator_base.cannot_load_preset_tool"))
            return {'CANCELLED'}

        picked = ticked_entries(settings.material_list)
        if not picked:
            self.report({'ERROR'}, T("core.mdf_generator_base.none_ticked"))
            return {'CANCELLED'}

        mdf_col = self._get_or_create_mdf_collection(context, mesh_col, settings)

        export_count, fail_count, unresolved = generate_materials(
            context, cls, picked, settings, mesh_col, mdf_col,
            natives_root, base_path,
            tex_utils=(ImageListToDDS, DDSToTex), read_preset=readPresetJSON)
        self._unresolved_channels = unresolved

        _t_sep = time.time()
        try:
            _separate_mesh_by_material(context, mesh_col)
            print(f"[{cls._log_tag}] 分离网格: {time.time() - _t_sep:.2f}s", flush=True)
        except Exception as e:
            print(f"[{cls._log_tag}] Mesh separate/rename warning: {e}")

        print(f"[{cls._log_tag}] ★ 总耗时: {time.time() - _t_total:.2f}s ★", flush=True)
        report_tex_name_collisions(self, settings.material_list)
        if self._unresolved_channels:
            _n = sum(len(c) for _m, c in self._unresolved_channels)
            _detail = "; ".join("%s: %s" % (m, ", ".join(c))
                                for m, c in self._unresolved_channels[:3])
            self.report({'WARNING'}, T("core.mdf_generator_base.unresolved_channels")
                        .format(n=_n, names=_detail))
        if fail_count:
            self.report({'WARNING'}, T("core.mdf_generator_base.process_done_with_fail").format(
                export=export_count, fail=fail_count))
        else:
            self.report({'INFO'}, T("core.mdf_generator_base.process_done").format(n=export_count))
        return {'FINISHED'}  # MdfGenProcessBase

    # ── helpers ────────────────────────────────────────────────────────────────

    def _get_or_create_mdf_collection(self, context, mesh_col, settings):
        mdf_name = settings.mdf_collection_name.strip()
        if not mdf_name:
            mdf_name = (mesh_col.name.replace('.mesh', '.mdf2')
                        if '.mesh' in mesh_col.name
                        else mesh_col.name + ".mdf2")

        if mdf_name in bpy.data.collections:
            return bpy.data.collections[mdf_name]

        parent = next(
            (c for c in bpy.data.collections
             if mesh_col.name in [ch.name for ch in c.children]),
            None,
        )

        createMDFCollection = _import_create_mdf_collection()
        if createMDFCollection:
            return createMDFCollection(mdf_name, parent)

        # Fallback if RE Mesh Editor function is unavailable
        col = bpy.data.collections.new(mdf_name)
        col["~TYPE"] = "RE_MDF_COLLECTION"
        col.color_tag = "COLOR_05"
        if parent:
            parent.children.link(col)
        else:
            context.scene.collection.children.link(col)
        return col

    def _process_one_material(self, context, mat_entry, settings, mdf_col,
                               natives_root, base_path, temp_dir,
                               ImageListToDDS, DDSToTex, readPresetJSON, cls, mesh_col,
                               comp_cache):
        mat_name = mat_entry.blender_material
        mat = bpy.data.materials.get(mat_name)
        if not mat:
            raise ValueError(f"Material '{mat_name}' not found")

        preset_path = entry_preset_path(mat_entry)
        if not preset_path:
            p = (mat_entry.preset_path_override if getattr(mat_entry, 'preset_locked', False)
                 else mat_entry.material_preset)
            if not p or p == 'NONE':
                raise ValueError(f"No preset selected for '{mat_name}'")
            raise FileNotFoundError(f"Preset not found: {p}")

        # Find all mesh objects sharing this material (for baking across all UV layouts)
        mesh_objects = _find_meshes_by_material(mesh_col, mat_name)
        job = analyse_entry(mat, mat_entry, settings, log_tag=cls._log_tag)
        pbr_paths = bake_entry(self, context, mat, mat_entry, job, mesh_objects, temp_dir,
                               max(_detect_max_tex_size(mat), cls._bake_size), cls._log_tag)

        # materialName keeps _UseSC (it is a marker on the material itself);
        # tex_name feeds every texture filename/binding path below and must
        # not carry it -- mirrors core.mdf_tex_processor_base's own
        # mat_item.material_name.removesuffix('_UseSC').
        material_name = _material_name_for(mat_name, mesh_objects, collection_name_map(mesh_col))
        tex_name = material_name.removesuffix('_UseSC')

        with open(preset_path, encoding='utf-8') as f:
            preset_data = json.load(f)
        slot_types = [b["Texture Type"] for b in preset_data.get("Texture Bindings", [])]
        # Nulls follow the master material (core/slot_defaults.py), and a preset
        # binding that is already one of vanilla's defaults for the slot is kept.
        nulls = cls._slot_nulls or SlotNulls(cls._null_tex_by_type)
        preset_mmtr = preset_data.get("Material Header", {}).get("Master Material Path", "")
        preset_paths = {b["Texture Type"]: b.get("Texture Path", "")
                        for b in preset_data.get("Texture Bindings", [])}

        def _null(st):
            return nulls.null_for(st, preset_mmtr, preset_paths.get(st, ""))

        def _keep_unlisted(st):
            # A slot the hand table never listed was always left as the preset
            # had it. Keep doing that while the preset's binding is the game's
            # own texture (RE9 glass's FakeSpecular_PanoramaMap); the survey
            # default only replaces a path the game does not ship -- the preset
            # author's own asset, e.g. MK_MODS/....
            cur = preset_paths.get(st, "")
            return st not in nulls.hand and (nulls.is_runtime(cur) or nulls.is_vanilla(cur))

        def _mdf_path(st):
            return make_mdf_path(base_path, tex_name, st, cls._abbrev_map, cls._use_art_prefix)

        def _disk_path(st):
            # platform_segment matters for any game that is not natives/STM (DMC5
            # is x64).  getattr keeps every existing generator on the old
            # behaviour until its class declares one.
            return make_disk_path(natives_root, base_path, tex_name, st,
                                  cls._abbrev_map, cls._tex_version, cls._use_art_prefix,
                                  getattr(cls, '_platform_segment', 'STM'))

        def _placeholder(st):
            if not natives_root:
                return None
            return _resolve_placeholder_slot(
                st, tex_name, natives_root, base_path, temp_dir,
                cls._abbrev_map, cls._tex_version, cls._use_art_prefix,
                ImageListToDDS, DDSToTex, comp_cache,
                getattr(cls, '_platform_segment', 'STM'))

        writer = SlotWriter(
            cache=comp_cache, temp_dir=temp_dir, disk_path=_disk_path, binding=_mdf_path,
            srgb_slots=cls._srgb_slot_types, write_tex=write_slot_tex,
            resolve_format=resolve_dds_format, image_to_dds=ImageListToDDS,
            dds_to_tex=lambda p, o: DDSToTex(p, cls._tex_version, o),
            mipmaps=job.mipmaps, grade_mode=job.grade_mode, log_tag=cls._log_tag,
            mip_quality=getattr(settings, 'global_mip_quality', None))
        slot_mdf_paths, _files = run_generator_slots(
            job, mat, slot_types, pbr_paths, writer, temp_dir, tex_name,
            channel_maps=cls._channel_maps, null_for=_null,
            placeholder_slots=cls._placeholder_slots,
            keep_unlisted=_keep_unlisted, placeholder=_placeholder,
            compose_extra=dict(octahedral=octahedral_slots(cls, settings)),
            mat_entry=mat_entry, settings=settings)

        # Create MDF2 material from preset and update texture binding paths
        _t = time.time()
        mat_obj = readPresetJSON(preset_path, mdf_col)
        # print(f"[{cls._log_tag}]   创建MDF2材质: {time.time() - _t:.2f}s", flush=True)
        if mat_obj is None:
            raise RuntimeError(f"readPresetJSON returned None for '{mat_name}'")

        mat_obj.re_mdf_material.materialName = material_name
        # Generating again replaces the material of that name: left, the mdf2
        # held two materials called the same, and which one the game took was
        # down to their order.
        for old in [o for o in getattr(mdf_col, "all_objects", ())
                    if o is not mat_obj and o.get("~TYPE") == "RE_MDF_MATERIAL"
                    and getattr(o.re_mdf_material, "materialName", None) == material_name]:
            bpy.data.objects.remove(old)
        for binding in mat_obj.re_mdf_material.textureBindingList_items:
            if binding.textureType in slot_mdf_paths:
                binding.path = slot_mdf_paths[binding.textureType]
