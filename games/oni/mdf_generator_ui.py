import bpy

from .profile import PROFILE
from .mdf_generator import ONI_GEN_GAME, ONI_OT_MdfGenProcess
from ...core.mdf_generator_base import get_preset_dir_for_game
from ...core.mdf_generator_ui_base import MdfGenDialogBase


class ONI_OT_MdfGeneratorDialog(MdfGenDialogBase):
    bl_idname  = "oni.mdf_generator_dialog"
    bl_label   = "MDF2 Generator"

    _game_prefix       = "oni"
    _settings_attr     = "oni_mdf_generator"
    _natives_root_key  = PROFILE.natives.root_key
    _path_prefix_label = "natives/STM/Art/"
    _path_hint         = "e.g. Author/CharacterName/"
    _desc_key          = "oni.mdf_generator_ui.dialog_desc"
    _preset_dir_missing_key = "oni.mdf_generator_ui.preset_dir_not_found"
    _empty_hint_key    = "oni.mdf_generator_ui.select_mesh_then_refresh"
    _process_cls       = ONI_OT_MdfGenProcess

    def _preset_dir(self):
        return get_preset_dir_for_game(ONI_GEN_GAME)


classes = [ONI_OT_MdfGeneratorDialog]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
