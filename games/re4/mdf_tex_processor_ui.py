import bpy

from .profile import PROFILE
from ...core.i18n import T
from ...core.mdf_tex_processor_ui_base import MdfTexDialogBase
from .mdf_tex_processor import (SLOT_NULLS, RE4_COMMON_SLOT_TYPES, RE4_NULL_TEX_BY_TYPE,
                                RE4_SLOT_CHANNEL_MAPS, RE4_TEXTURE_TYPE_ABBREV)


class RE4_OT_MdfTexProcessorDialog(MdfTexDialogBase):
    """MDF2 Processor - process textures on top of an existing MDF2 material"""
    bl_idname = "re4.mdf_tex_processor_dialog"
    bl_label  = "MDF2 + Tex Processor"

    @classmethod
    def description(cls, context, properties):
        return T("re4.mdf_tex_processor_ui.dialog_desc")

    _game_prefix       = "re4"
    _settings_attr     = "re4_mdf_tex_processor"
    _natives_root_key  = PROFILE.natives.root_key
    _root_label        = "Natives Root"
    _path_prefix_label = "natives/STM/_Chainsaw/Character/ch/"
    _path_hint         = "e.g. Author/Name/"
    _common_slot_types = RE4_COMMON_SLOT_TYPES
    _null_tex_by_type  = RE4_NULL_TEX_BY_TYPE
    _slot_nulls        = SLOT_NULLS
    _channel_maps      = RE4_SLOT_CHANNEL_MAPS
    _abbrev_map        = RE4_TEXTURE_TYPE_ABBREV


classes = [RE4_OT_MdfTexProcessorDialog]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
