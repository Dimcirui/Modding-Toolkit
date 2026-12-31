import bpy
import os

from .profile import PROFILE
from ...core.mdf_tex_processor_base import (
    BASE_SLOT_CHANNEL_MAPS, BASE_NULL_TEX_BY_TYPE, BASE_TEXTURE_TYPE_ABBREV,
    BASE_COMMON_SLOT_TYPES,
    PBR_TYPES, PBR_TYPE_LABELS, PBR_CHANNEL_SELECTABLE, SRGB_SLOT_TYPES,
    _CH_ENUM_ITEMS,
    make_null_checker, make_collection_update_cb, mdf_collection_poll,
    MdfTexMaterialItem,
    MdfTexRefreshBase, MdfTexPickPBRBase, MdfTexPickDirectBase,
    MdfTexClearPBRBase, MdfTexClearDirectBase,
    MdfTexCopyMaterialBase, MdfTexPasteMaterialBase,
    MdfTexProcessBase,
    octahedral_normals_prop,
)
from ...core.color_grade import color_grade_items, DEFAULT_MODE_INDEX

# ── DMC5 Constants (built from a real 3Dmigoto dump + real mdf2 materials) ──────

# DMC5 纹理版本号 (.tex.NNN) -- 用户提供: 11
DMC5_TEX_VERSION = 11

DMC5_TEXTURE_TYPE_ABBREV = {
    **BASE_TEXTURE_TYPE_ABBREV,
    'BaseMetalMap': 'ALBM',
    'AlphaTranslucentOcclusionEmissiveMap': 'ATOS',
    'TimeLock_EmissiveColor': 'TIMELOCK',
}

# DMC5's albedo slot is BaseMetalMap (RGB colour + A metallic), not the
# BaseDielectricMap every other RE Engine game uses -- so it has to be declared
# here, or its textures go out as BC7_UNORM and render washed out.  Measured
# against the vanilla files rather than assumed (scanning the unpacked
# character/player tree: 2814 .tex, _analysis/tools/_scan_tex_formats.py), every
# ALBM is sRGB-tagged (742x BC7_UNORM_SRGB + 5x BC1_UNORM_SRGB) while ATOS is
# linear throughout (617x BC1/BC7_UNORM) -- i.e. the packed slots were already
# right and only the colour ones were missing from the base set.
#
# TimeLock_EmissiveColor is the time-stop emissive colour map: same category
# (emissive colour and nothing else), but it has no file in the vanilla tree to
# check against, so it is included on that reasoning alone.
#: The profile's srgb_slots: SRGB_SLOT_TYPES, those two and the other colour slots.
DMC5_SRGB_SLOT_TYPES = PROFILE.srgb_slots

# DMC5 channel maps: base colour RGB + metallic A (direct, NOT inverted);
# ATOS-E packs alpha R / translucency G / AO B / emissive A; TimeLock is a
# time-stop emissive colour map (RGB = emissive, A unused).
DMC5_SLOT_CHANNEL_MAPS = {
    **BASE_SLOT_CHANNEL_MAPS,
    # Unlike RE4/RE9 -- whose shaders rebuild the normal's Z themselves, which is
    # why the shared table writes a constant 1.0 into B -- DMC5's two most-used
    # materials read all three channels.  Measured from the main-pass shaders
    # (_analysis/samples/shaders/, character_default + env_emissive): they sample
    # this texture, decode 2c-1 on each channel and weight r.x / r.y / r.z into
    # the TBN; roughness comes from A times VAR_Roughness.
    #
    # So B has to carry a real Z.  'normal_z' reconstructs it from R/G rather
    # than copying whatever the source holds -- see _compose_channels, and note
    # the slot row in the dialog says so, so nobody wonders why B is not white.
    'NormalRoughnessMap': {
        'R': ('normal', 0),
        'G': ('normal', 1),
        'B': 'normal_z',
        'A': ('roughness', 0),
    },
    'BaseMetalMap': {
        'R': ('color', 0),
        'G': ('color', 1),
        'B': ('color', 2),
        'A': ('metallic', 0),
    },
    'AlphaTranslucentOcclusionEmissiveMap': {
        'R': ('alpha', 0),
        'G': ('translucency', 0),
        'B': ('ao', 0),
        # A is a MASK, not a colour.  The main-pass shader multiplies it into
        # ``BaseMetalMap.rgb x VAR_EmissiveColor``, i.e. the glow's colour comes
        # from the albedo texture and the material parameter -- this channel only
        # says where it glows and how strongly.  Mapping it to ('emissive', 0)
        # used to copy a source colour map's R channel in here, which silently
        # killed any glow whose colour is not mostly red (a blue emissive map has
        # almost nothing in R).  Hence the dedicated 'emissive_mask' input.
        'A': ('emissive_mask', 0),
    },
    # Same R/G/B as the Emissive variant, but the fourth channel is NOT an
    # emissive mask -- DMC5 reads it as a SPECULAR REFLECTANCE map:
    #     (A - 1) * VAR_Use_SpecularReflectanceMap + 1, then * VAR_SpecularReflectance
    # and packs the result into RT1.w.  The SSS quantity itself is the material
    # parameter VAR_SSS_Channel (written into RT3.w), not a texture -- which is
    # why nothing is gained by keeping the base table's ('sss', 0) here.
    # Overridden with the neutral 1.0: unmodulated reflectance, which is exactly
    # what "no specular map" means, so nothing changes unless someone connects an
    # input and would otherwise write SSS data into a reflectance channel.
    'AlphaTranslucentOcclusionSSSMap': {
        'R': ('alpha', 0),
        'G': ('translucency', 0),
        'B': ('ao', 0),
        'A': 1.0,
    },
    'TimeLock_EmissiveColor': {
        'R': ('emissive', 0),
        'G': ('emissive', 1),
        'B': ('emissive', 2),
        'A': None,
    },
}

DMC5_COMMON_SLOT_TYPES = BASE_COMMON_SLOT_TYPES | {
    'BaseMetalMap',
    'AlphaTranslucentOcclusionEmissiveMap',
    'TimeLock_EmissiveColor',
}

DMC5_NULL_TEX_BY_TYPE = {
    **BASE_NULL_TEX_BY_TYPE,
    'BaseMetalMap': 'systems/rendering/NullBlack.tex',
    'AlphaTranslucentOcclusionEmissiveMap': 'systems/rendering/NullATOS.tex',
    'TimeLock_EmissiveColor': 'systems/rendering/NullBlack.tex',
}

# ── Null checker + collection update callback ──────────────────────────────────

_is_null_dmc5              = make_null_checker(DMC5_NULL_TEX_BY_TYPE)
_on_dmc5_collection_update = make_collection_update_cb(_is_null_dmc5)


# ── Settings PropertyGroup ─────────────────────────────────────────────────────

class DMC5MdfTexProcessorSettings(bpy.types.PropertyGroup):
    # The three global fields every other game's settings class carries.  The
    # shared dialog (core/mdf_tex_processor_ui_base.py) draws all three, and two
    # of them without an hasattr guard, so a settings class missing any of them
    # breaks the dialog's draw rather than silently hiding a control.
    octahedral_normals: octahedral_normals_prop()
    mdf_collection: bpy.props.PointerProperty(
        name="MDF Collection",
        type=bpy.types.Collection,
        description="Target MDF2 collection to process",
        poll=mdf_collection_poll,
        update=_on_dmc5_collection_update,
    )
    texture_base_path: bpy.props.StringProperty(
        name="Base Path",
        description="Path under natives/x64/ (e.g. character/player/pl0300_vergil)",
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

class DMC5_OT_MdfTexRefresh(MdfTexRefreshBase):
    bl_idname      = "dmc5.mdf_tex_refresh"
    _settings_attr = "dmc5_mdf_tex_processor"
    _is_null_fn    = staticmethod(_is_null_dmc5)


class DMC5_OT_MdfTexPickPBR(MdfTexPickPBRBase):
    bl_idname      = "dmc5.mdf_tex_pick_pbr"
    _settings_attr = "dmc5_mdf_tex_processor"


class DMC5_OT_MdfTexPickDirect(MdfTexPickDirectBase):
    bl_idname      = "dmc5.mdf_tex_pick_direct"
    _settings_attr = "dmc5_mdf_tex_processor"


class DMC5_OT_MdfTexClearPBR(MdfTexClearPBRBase):
    bl_idname      = "dmc5.mdf_tex_clear_pbr"
    _settings_attr = "dmc5_mdf_tex_processor"


class DMC5_OT_MdfTexClearDirect(MdfTexClearDirectBase):
    bl_idname      = "dmc5.mdf_tex_clear_direct"
    _settings_attr = "dmc5_mdf_tex_processor"


class DMC5_OT_MdfTexCopyMaterial(MdfTexCopyMaterialBase):
    bl_idname      = "dmc5.mdf_tex_copy_material"
    _settings_attr = "dmc5_mdf_tex_processor"


class DMC5_OT_MdfTexPasteMaterial(MdfTexPasteMaterialBase):
    bl_idname      = "dmc5.mdf_tex_paste_material"
    _settings_attr = "dmc5_mdf_tex_processor"


class DMC5_OT_MdfTexProcess(MdfTexProcessBase):
    bl_idname         = "dmc5.mdf_tex_process"
    _settings_attr    = "dmc5_mdf_tex_processor"
    _natives_root_key = PROFILE.natives.root_key
    _null_tex_by_type = DMC5_NULL_TEX_BY_TYPE
    _channel_maps     = DMC5_SLOT_CHANNEL_MAPS
    _tex_version      = DMC5_TEX_VERSION
    _abbrev_map       = DMC5_TEXTURE_TYPE_ABBREV
    _srgb_slot_types  = DMC5_SRGB_SLOT_TYPES
    _use_art_prefix    = False
    _path_fixed_prefix = ""   # DMC5 assets 直接放 natives/x64/<base> 下（re4 才有固定前缀）
    _platform_segment  = "x64"  # DMC5 用 natives/x64/ (不是 STM)
    _log_tag           = "DMC5 MDF Tex"


# ── Registration ───────────────────────────────────────────────────────────────

class DMC5_OT_SetNativesRoot(bpy.types.Operator):
    """选择 DMC5 Mod 根目录（natives 的上级）；选深或选浅了按 core/mod_root 的规则纠正。"""
    bl_idname = "dmc5.set_natives_root"
    bl_label = "Set Natives Root"
    bl_options = {'REGISTER'}
    directory: bpy.props.StringProperty(subtype='DIR_PATH')

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        # A root picked one level too deep (…/natives, …/natives/x64) or one
        # too shallow (the folder holding the mod) is corrected here; see
        # core/mod_root.py for the rules.
        from ...core import mod_root
        from ...core.i18n import T
        mod_root.clear_cache()
        path, status = mod_root.normalize(self.directory.rstrip("/\\"))
        context.scene[PROFILE.natives.root_key] = path
        if status == mod_root.AMBIGUOUS:
            self.report({'WARNING'}, T("core.mod_root.ambiguous"))
        else:
            self.report({'INFO'}, f"DMC5 Mod root: {path}")
        return {'FINISHED'}


classes = [
    DMC5MdfTexProcessorSettings,
    DMC5_OT_SetNativesRoot,
    DMC5_OT_MdfTexRefresh,
    DMC5_OT_MdfTexPickPBR,
    DMC5_OT_MdfTexPickDirect,
    DMC5_OT_MdfTexClearPBR,
    DMC5_OT_MdfTexClearDirect,
    DMC5_OT_MdfTexCopyMaterial,
    DMC5_OT_MdfTexPasteMaterial,
    DMC5_OT_MdfTexProcess,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.dmc5_mdf_tex_processor = bpy.props.PointerProperty(
        type=DMC5MdfTexProcessorSettings)
    from ...core.mdf_port_tex import register_game_tex_config
    register_game_tex_config(
        "DMC5",
        abbrev_map=DMC5_TEXTURE_TYPE_ABBREV,
        channel_maps=DMC5_SLOT_CHANNEL_MAPS,
        tex_version=DMC5_TEX_VERSION,
        use_art_prefix=False,
        path_fixed_prefix="",   # 无共享前缀：DMC5 的贴图直接放在 natives/x64/<base_path> 下
        null_tex_by_type=DMC5_NULL_TEX_BY_TYPE,
        srgb_slot_types=DMC5_SRGB_SLOT_TYPES,
        natives_root_key=PROFILE.natives.root_key,
        # Built from REE-Lib's cached DMC5 file list, which that tool reconstructs
        # from the game exe + pak contents and validates by hashing (DMC5's pak
        # carries no path table of its own). Spelling matches what mdf bindings
        # store: no natives/x64/ prefix, no .11 suffix, lowercase.
        vanilla_asset_rel="assets/dmc5/vanilla_tex_paths.txt",
        # natives/<platform>/ -- DMC5 uses x64, not the STM every other RE game
        # here uses. The pre-export check resolves texture paths through this,
        # so leaving it at the STM default made every custom texture look missing.
        platform_segment="x64",
    )


def unregister():
    from ...core.mdf_port_tex import unregister_game_tex_config
    unregister_game_tex_config("DMC5")
    del bpy.types.Scene.dmc5_mdf_tex_processor
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
