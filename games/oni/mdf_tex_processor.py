import bpy

from .profile import PROFILE
from ...core.slot_defaults import SlotNulls
from ...core.mdf_tex_processor_base import (
    BASE_NULL_TEX_BY_TYPE, BASE_COMMON_SLOT_TYPES,
    make_collection_update_cb, mdf_collection_poll,
    MdfTexMaterialItem,
    MdfTexRefreshBase, MdfTexPickPBRBase, MdfTexPickDirectBase,
    MdfTexClearPBRBase, MdfTexClearDirectBase,
    MdfTexCopyMaterialBase, MdfTexPasteMaterialBase,
    MdfTexProcessBase,
    octahedral_normals_prop,
)
from .tex_config import ONI_TEX_VERSION, ONI_TEXTURE_TYPE_ABBREV, ONI_SLOT_CHANNEL_MAPS
from ...core.color_grade import color_grade_items, DEFAULT_MODE_INDEX

# ── ONI Constants ──────────────────────────────────────────────────────────────
# Version, suffixes and channel layouts are the ones games/oni/tex_config.py
# already gives the cross-game MDF port: one table per game, two readers.

#: The slot types ONI decodes as hemi-octahedral normals (the profile's).
ONI_OCTAHEDRAL_SLOT_TYPES = PROFILE.octahedral_slots

#: ONI's prefabs split alpha into a slot of its own, and pack SSS / translucency
#: / cavity / detail mask into one (see tex_config.py).
ONI_COMMON_SLOT_TYPES = BASE_COMMON_SLOT_TYPES | {'AlphaMap', 'SSSTranslucentCavityDetailMaskMap'}

#: Fallback only: assets/oni/vanilla_slot_defaults.json (measured on every
#: vanilla mdf2, 2026-12-06) decides first -- see core/slot_defaults.py.
ONI_NULL_TEX_BY_TYPE = {
    **BASE_NULL_TEX_BY_TYPE,
    'AlphaMap': 'systems/rendering/NullWhite.tex',
    'SSSTranslucentCavityDetailMaskMap': 'MaterialShader/Texture/NullTexture/Null_STCM.tex',
}

# ── Null checker + collection update callback ──────────────────────────────────

SLOT_NULLS = SlotNulls.for_game("oni", ONI_NULL_TEX_BY_TYPE)
_is_null_oni = SLOT_NULLS.is_null
_on_oni_collection_update = make_collection_update_cb(_is_null_oni)


# ── Settings PropertyGroup ─────────────────────────────────────────────────────



class ONIMdfTexProcessorSettings(bpy.types.PropertyGroup):
    octahedral_normals: octahedral_normals_prop()
    mdf_collection: bpy.props.PointerProperty(
        name="MDF Collection",
        type=bpy.types.Collection,
        description="Target MDF2 collection to process",
        poll=mdf_collection_poll,
        update=_on_oni_collection_update,
    )
    texture_base_path: bpy.props.StringProperty(
        name="Base Path",
        description="Path under natives/STM/Art/ (e.g. Author/CharacterName)",
        default="",
    )
    materials:             bpy.props.CollectionProperty(type=MdfTexMaterialItem)
    materials_index:       bpy.props.IntProperty()
    clipboard_json:        bpy.props.StringProperty(default="")
    mdf_loaded_collection: bpy.props.StringProperty(default="")
    # 与生成器同名同义的全局档，见 core/color_grade.py。默认 NONE。
    global_color_grade: bpy.props.EnumProperty(
        name="Colour Grade (Global)",
        description="Tone adjustment applied to every colour (sRGB) texture before encoding",
        items=lambda self, ctx: color_grade_items(),
        default=DEFAULT_MODE_INDEX,
    )
    global_disable_mipmaps: bpy.props.BoolProperty(
        name="Disable MipMaps (Global)",
        description="Override every material's own Generate MipMaps checkbox and skip mipmap generation entirely",
        default=False,
    )


# ── Operators ──────────────────────────────────────────────────────────────────

class ONI_OT_MdfTexRefresh(MdfTexRefreshBase):
    bl_idname      = "oni.mdf_tex_refresh"
    _settings_attr = "oni_mdf_tex_processor"
    _is_null_fn    = staticmethod(_is_null_oni)


class ONI_OT_MdfTexPickPBR(MdfTexPickPBRBase):
    bl_idname      = "oni.mdf_tex_pick_pbr"
    _settings_attr = "oni_mdf_tex_processor"


class ONI_OT_MdfTexPickDirect(MdfTexPickDirectBase):
    bl_idname      = "oni.mdf_tex_pick_direct"
    _settings_attr = "oni_mdf_tex_processor"


class ONI_OT_MdfTexClearPBR(MdfTexClearPBRBase):
    bl_idname      = "oni.mdf_tex_clear_pbr"
    _settings_attr = "oni_mdf_tex_processor"


class ONI_OT_MdfTexClearDirect(MdfTexClearDirectBase):
    bl_idname      = "oni.mdf_tex_clear_direct"
    _settings_attr = "oni_mdf_tex_processor"


class ONI_OT_MdfTexCopyMaterial(MdfTexCopyMaterialBase):
    bl_idname      = "oni.mdf_tex_copy_material"
    _settings_attr = "oni_mdf_tex_processor"


class ONI_OT_MdfTexPasteMaterial(MdfTexPasteMaterialBase):
    bl_idname      = "oni.mdf_tex_paste_material"
    _settings_attr = "oni_mdf_tex_processor"


class ONI_OT_MdfTexProcess(MdfTexProcessBase):
    bl_idname         = "oni.mdf_tex_process"
    _settings_attr    = "oni_mdf_tex_processor"
    _natives_root_key = PROFILE.natives.root_key
    _null_tex_by_type = ONI_NULL_TEX_BY_TYPE
    _slot_nulls       = SLOT_NULLS
    _channel_maps     = ONI_SLOT_CHANNEL_MAPS
    _srgb_slot_types = PROFILE.srgb_slots
    _octahedral_slot_types = ONI_OCTAHEDRAL_SLOT_TYPES
    _tex_version      = ONI_TEX_VERSION
    _abbrev_map       = ONI_TEXTURE_TYPE_ABBREV
    _use_art_prefix   = True
    _log_tag          = "ONI MDF Tex"


# ── Registration ───────────────────────────────────────────────────────────────

classes = [
    ONIMdfTexProcessorSettings,
    ONI_OT_MdfTexRefresh,
    ONI_OT_MdfTexPickPBR,
    ONI_OT_MdfTexPickDirect,
    ONI_OT_MdfTexClearPBR,
    ONI_OT_MdfTexClearDirect,
    ONI_OT_MdfTexCopyMaterial,
    ONI_OT_MdfTexPasteMaterial,
    ONI_OT_MdfTexProcess,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.oni_mdf_tex_processor = bpy.props.PointerProperty(
        type=ONIMdfTexProcessorSettings)
    # The port's table for ONI is registered by tex_config.py.


def unregister():
    del bpy.types.Scene.oni_mdf_tex_processor
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
