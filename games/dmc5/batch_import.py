"""DMC5 batch import: core/scheme_batch_import.py on this game's export schemes."""

import bpy

from ...core.scheme_batch_import import build_import_classes
from .batch_export import EXPORTER

classes, _register_props, _unregister_props = build_import_classes(EXPORTER)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    _register_props()


def unregister():
    _unregister_props()
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
