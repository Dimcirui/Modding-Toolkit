"""The Unity source list of quick make's lilToon material mode.

Both games' quick make workspaces hold a ``liltoon_sources`` collection of
``LilToonSource`` and a ``liltoon_prefab`` path; these operators edit the list of
the workspace named by ``ws_attr`` (``mhws_quick_ws``, ``re4_quick_ws``).
"""

import os

import bpy

from ..i18n import T


class LilToonSource(bpy.types.PropertyGroup):
    path: bpy.props.StringProperty(subtype='FILE_PATH')


def source_paths(ws):
    return [s.path for s in ws.liltoon_sources if s.path.strip()]


def fill_from_source(ws, path):
    """The first source names the project: its folder becomes the project folder and
    its name (without .unitypackage) the mod name."""
    ws.mods_dir = os.path.dirname(path)
    name = os.path.basename(path)
    if name.lower().endswith(".unitypackage"):
        name = name[:-len(".unitypackage")]
    ws.mod_name = name


class MT_OT_LilToonAddSource(bpy.types.Operator):
    bl_idname = "mt.liltoon_add_source"
    bl_label = "Add Source"
    bl_options = {'REGISTER', 'UNDO'}

    ws_attr: bpy.props.StringProperty(options={'HIDDEN'})
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    directory: bpy.props.StringProperty(subtype='DIR_PATH')
    filter_glob: bpy.props.StringProperty(default="*.unitypackage", options={'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        return T("core.liltoon.add_source_desc")

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        ws = getattr(context.scene, self.ws_attr, None)
        if ws is None:
            return {'CANCELLED'}
        path = bpy.path.abspath(self.filepath)
        if not os.path.isfile(path):                    # a folder picked, no file selected
            path = bpy.path.abspath(self.directory)
        path = os.path.normpath(path)
        if not os.path.exists(path):
            return {'CANCELLED'}
        if path not in source_paths(ws):
            if not source_paths(ws):
                fill_from_source(ws, path)
            ws.liltoon_sources.add().path = path
        from ..quick_make import locked_kinds
        if getattr(ws, "source_kind", 'VRCHAT') != 'VRCHAT' and 'VRCHAT' not in locked_kinds(ws):
            ws.source_kind = 'VRCHAT'                # adding a Unity source says what this is
        return {'FINISHED'}


class MT_OT_LilToonRemoveSource(bpy.types.Operator):
    bl_idname = "mt.liltoon_remove_source"
    bl_label = "Remove Source"
    bl_options = {'REGISTER', 'UNDO'}

    ws_attr: bpy.props.StringProperty(options={'HIDDEN'})
    index: bpy.props.IntProperty(options={'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        return T("core.liltoon.remove_source_desc")

    def execute(self, context):
        ws = getattr(context.scene, self.ws_attr, None)
        if ws is None or not 0 <= self.index < len(ws.liltoon_sources):
            return {'CANCELLED'}
        ws.liltoon_sources.remove(self.index)
        return {'FINISHED'}


def draw_sources(layout, ws, ws_attr):
    """The source list and the optional prefab (quick make's source box)."""
    col = layout.column(align=True)
    col.label(text=T("core.liltoon.sources"), icon='FILE_FOLDER')
    if not ws.liltoon_sources:
        row = col.row()
        row.active = False
        row.label(text=T("core.liltoon.no_sources"))
    for i, s in enumerate(ws.liltoon_sources):
        row = col.row(align=True)
        row.label(text=os.path.basename(s.path.rstrip("/\\")) or s.path, icon='PACKAGE')
        op = row.operator("mt.liltoon_remove_source", text="", icon='X')
        op.ws_attr, op.index = ws_attr, i
    col.operator("mt.liltoon_add_source", text=T("core.liltoon.add_source"), icon='ADD').ws_attr = ws_attr
    from ..unity.import_ops import draw_prefabs
    draw_prefabs(layout, ws, ws_attr)


classes = (LilToonSource, MT_OT_LilToonAddSource, MT_OT_LilToonRemoveSource)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
