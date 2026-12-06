import bpy

from .profile import PROFILE
from ...core.mdf_tex_processor_ui_base import MdfTexDialogBase
from .mdf_tex_processor import PLACEHOLDER_SLOT_TYPES, MHWS_FEATURE_CHANNELS, SLOT_NULLS, COMMON_SLOT_TYPES, NULL_TEX_BY_TYPE, TEXTURE_TYPE_ABBREV
from ...core.mdf_tex_processor_base import BASE_SLOT_CHANNEL_MAPS
from ...core.i18n import T


class MHWS_OT_MdfTexProcessorDialog(MdfTexDialogBase):
    bl_idname = "mhws.mdf_tex_processor_dialog"
    bl_label  = "MDF2 + Tex Processor"

    @classmethod
    def description(cls, context, properties):
        return T("mhws.mdf_tex_processor_ui.dialog_desc")

    _game_prefix       = "mhws"
    _settings_attr     = "mdf_tex_processor"
    _natives_root_key  = PROFILE.natives.root_key
    _root_label        = "Mod Root"
    _path_prefix_label = "natives/STM/Art/"
    _path_hint         = "e.g. Author/CharacterName/"
    _common_slot_types = COMMON_SLOT_TYPES
    _null_tex_by_type  = NULL_TEX_BY_TYPE
    _slot_nulls        = SLOT_NULLS
    _feature_channels  = MHWS_FEATURE_CHANNELS
    _placeholder_slots = PLACEHOLDER_SLOT_TYPES
    _channel_maps      = BASE_SLOT_CHANNEL_MAPS
    _abbrev_map        = TEXTURE_TYPE_ABBREV


classes = [MHWS_OT_MdfTexProcessorDialog]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
