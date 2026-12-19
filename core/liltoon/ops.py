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


# Only immutable path snapshots cross the thread boundary. The main thread owns
# Blender data, the job table and redraws. A replaced future cannot publish.
_pool = None
_checks = {}


def _poll_checks():
    busy = False
    changed = False
    for owner, (key, future, result) in list(_checks.items()):
        if future is None:
            continue
        if not future.done():
            busy = True
            continue
        try:
            result = future.result()
        except Exception as exc:
            result = {"failed": {"": str(exc)}}
        _checks[owner] = (key, None, result)
        changed = True
    if changed:
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()
    return 0.2 if busy else None


def _check(ws, ws_attr, refresh=False):
    global _pool
    owner = (ws.id_data.as_pointer(), ws_attr)
    paths = tuple(os.path.abspath(bpy.path.abspath(p)) for p in source_paths(ws))
    prefabs = [ws.liltoon_prefab] + [o.path for o in ws.unity_outfits]
    key = paths, tuple(os.path.abspath(bpy.path.abspath(p)) for p in prefabs if p.strip())
    old = _checks.get(owner)
    if old and old[0] == key and not refresh:
        return old[2]
    if old and old[1] is not None:
        old[1].cancel()
    if not paths:
        _checks.pop(owner, None)
        return {}
    from .source_check import check_with_hints
    if _pool is None:
        from concurrent.futures import ThreadPoolExecutor
        _pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="UnitySources")
    _checks[owner] = (key, _pool.submit(check_with_hints, *key), None)
    if not bpy.app.timers.is_registered(_poll_checks):
        bpy.app.timers.register(_poll_checks, first_interval=0.2, persistent=True)
    return None


class MT_OT_LilToonCheckSources(bpy.types.Operator):
    bl_idname = "mt.liltoon_check_sources"
    bl_label = "Check Unity Sources"

    ws_attr: bpy.props.StringProperty(options={'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        return T("core.liltoon.recheck")

    def execute(self, context):
        ws = getattr(context.scene, self.ws_attr, None)
        if ws is None:
            return {'CANCELLED'}
        # Editing a nested file may not change the source directory's mtime.
        from ..unity import import_ops
        import_ops._cache.pop("sources", None)
        _check(ws, self.ws_attr, refresh=True)
        return {'FINISHED'}


_CHECK_LABELS = {
    "failed": "core.liltoon.check_failed",
    "conflict": "core.liltoon.check_conflict",
    "material": "core.liltoon.check_material",
    "main": "core.liltoon.check_main",
    "aux": "core.liltoon.check_aux",
    "unreadable": "core.liltoon.check_unreadable",
    "incomplete": "core.liltoon.check_incomplete",
}


def _draw_check(col, ws, ws_attr):
    result = _check(ws, ws_attr)
    if result is None:
        col.label(text=T("core.liltoon.checking"), icon='TIME')
    elif result:
        box = col.box()
        for kind, label in _CHECK_LABELS.items():
            hits = result.get(kind)
            if not hits:
                continue
            row = box.row()
            row.alert = kind not in ("aux", "incomplete")
            row.label(text=T(label).format(n=len(hits)), icon='ERROR')
            box.label(text=next(iter(hits.values())), icon='BLANK1')
        if "material" in result:
            box.label(text=T("core.liltoon.add_material_pack"), icon='INFO')
        if "main" in result or "aux" in result:
            box.label(text=T("core.liltoon.add_texture_pack"), icon='INFO')
        for path, count in result.get("suggestions", {}).items():
            row = box.row()
            row.operator_context = 'EXEC_DEFAULT'
            name = os.path.join(os.path.basename(os.path.dirname(path)), os.path.basename(path))
            label = T("core.liltoon.add_match").format(name=name, n=count)
            op = row.operator("mt.liltoon_add_source", text=label, icon='ADD')
            op.ws_attr, op.filepath = ws_attr, path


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
        if not os.path.isfile(path) and self.directory:  # a folder picked, no file selected
            path = bpy.path.abspath(self.directory)
        if not path:
            return {'CANCELLED'}
        path = os.path.normpath(path)
        if not os.path.exists(path):
            return {'CANCELLED'}
        from .pipeline import source_root
        root = source_root(path)
        existing = {os.path.normcase(source_root(os.path.normpath(bpy.path.abspath(p))))
                    for p in source_paths(ws)}
        if os.path.normcase(root) not in existing:
            if not source_paths(ws):
                fill_from_source(ws, path)
            ws.liltoon_sources.add().path = root
            _check(ws, self.ws_attr)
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
        _check(ws, self.ws_attr)
        return {'FINISHED'}


def draw_sources(layout, ws, ws_attr):
    """The source list and the optional prefab (quick make's source box)."""
    col = layout.column(align=True)
    header = col.row(align=True)
    header.label(text=T("core.liltoon.sources"), icon='FILE_FOLDER')
    if ws.liltoon_sources:
        header.operator("mt.liltoon_check_sources", text="", icon='FILE_REFRESH').ws_attr = ws_attr
    if not ws.liltoon_sources:
        row = col.row()
        row.active = False
        row.label(text=T("core.liltoon.no_sources"))
    for i, s in enumerate(ws.liltoon_sources):
        row = col.row(align=True)
        path = os.path.normpath(s.path)
        name = os.path.basename(path)
        if name.lower() == "assets" or sum(os.path.basename(os.path.normpath(p)) == name
                                           for p in source_paths(ws)) > 1:
            name = os.path.join(os.path.basename(os.path.dirname(path)), name)
        row.label(text=name or s.path, icon='PACKAGE')
        op = row.operator("mt.liltoon_remove_source", text="", icon='X')
        op.ws_attr, op.index = ws_attr, i
    col.operator("mt.liltoon_add_source", text=T("core.liltoon.add_source"), icon='ADD').ws_attr = ws_attr
    _draw_check(col, ws, ws_attr)
    from ..unity.import_ops import draw_prefabs
    draw_prefabs(layout, ws, ws_attr)


classes = (LilToonSource, MT_OT_LilToonCheckSources, MT_OT_LilToonAddSource, MT_OT_LilToonRemoveSource)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    global _pool
    if bpy.app.timers.is_registered(_poll_checks):
        bpy.app.timers.unregister(_poll_checks)
    for _, future, _ in _checks.values():
        if future is not None:
            future.cancel()
    _checks.clear()
    if _pool is not None:
        _pool.shutdown(wait=True)
        _pool = None
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
