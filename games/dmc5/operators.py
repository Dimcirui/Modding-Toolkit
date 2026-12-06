import bpy

from ...core.re_chain_auto_ops import make_auto_create_chains

#: .chain, collider filter from the profile (core/re_chain_auto_ops.py).
DMC5_OT_AutoCreateChains = make_auto_create_chains("DMC5")

classes = [DMC5_OT_AutoCreateChains]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
