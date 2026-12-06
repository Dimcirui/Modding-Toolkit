import bpy

from .profile import PROFILE
from ...core.i18n import T
from ...core.mdf_tex_processor_ui_base import MdfTexDialogBase
from .mdf_tex_processor import (SLOT_NULLS, ONI_COMMON_SLOT_TYPES, ONI_NULL_TEX_BY_TYPE,
                                ONI_SLOT_CHANNEL_MAPS, ONI_TEXTURE_TYPE_ABBREV)


class ONI_OT_MdfTexProcessorDialog(MdfTexDialogBase):
    bl_idname = "oni.mdf_tex_processor_dialog"
    bl_label  = "MDF2 + Tex Processor"

    @classmethod
    def description(cls, context, properties):
        return T("oni.mdf_tex_processor_ui.dialog_desc")

    _game_prefix       = "oni"
    _settings_attr     = "oni_mdf_tex_processor"
    _natives_root_key  = PROFILE.natives.root_key
    _root_label        = "Mod Root"
    _path_prefix_label = "natives/STM/Art/"
    _path_hint         = "e.g. Author/CharacterName/"
    _common_slot_types = ONI_COMMON_SLOT_TYPES
    _null_tex_by_type  = ONI_NULL_TEX_BY_TYPE
    _slot_nulls        = SLOT_NULLS
    _channel_maps      = ONI_SLOT_CHANNEL_MAPS
    _abbrev_map        = ONI_TEXTURE_TYPE_ABBREV


classes = [ONI_OT_MdfTexProcessorDialog]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
