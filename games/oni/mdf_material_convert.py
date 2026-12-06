import bpy
from bpy.props import EnumProperty

from ...core.mdf_material_convert_base import MdfConvertMaterialDialogBase
from ...core.mdf_generator_base import load_preset_enum_items
from ...core.i18n import T
from .mdf_generator import ONI_GEN_GAME

_preset_choice_items_cache = []


def _oni_preset_choice_items(self, context):
    # Hardcoded to ONI rather than read off self/type(self) -- Blender's
    # dynamic items= callback doesn't reliably see plain class attributes on
    # the leaf subclass, only real bpy.props. See MdfConvertMaterialDialogBase's
    # docstring for the full explanation.
    global _preset_choice_items_cache
    _preset_choice_items_cache = load_preset_enum_items(ONI_GEN_GAME)
    return _preset_choice_items_cache


class ONI_OT_MdfConvertMaterial(MdfConvertMaterialDialogBase):
    bl_idname = "oni.mdf_convert_material_dialog"
    bl_label  = "Convert MDF Material"

    @classmethod
    def description(cls, context, properties):
        return T("oni.mdf_material_convert.dialog_desc")

    preset_choice: EnumProperty(name="Preset", items=_oni_preset_choice_items)

    _vanilla_asset_rel = "assets/oni/vanilla_tex_paths.txt"
    _log_tag           = "MDF Convert"


classes = [ONI_OT_MdfConvertMaterial]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
