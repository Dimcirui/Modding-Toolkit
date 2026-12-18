"""Quick make's first step for Unity models: import what the avatar prefab shows.

From the workspace's Unity sources (unitypackages or folders) and its prefab (or
the one avatar prefab found in them), every model instance the prefab shows is
imported with the settings the VRChat port needs (binary FBX, the importer's
bone axes and leaf bones kept), then set to the prefab's default state:

* meshes whose GameObject or renderer is off by default are removed;
* blend shape weights the prefab overrides are set on the shape keys.

The armature records where it came from (``mtk_unity_source``) for later steps.
"""

import json
import os
import re

import bpy

from ..i18n import T
from . import fbx_tree, prefab_scene

#: VRC Avatar Descriptor's script (SDK3); marks the avatar prefab among the others
AVATAR_DESCRIPTOR = "67cc4cb7839cd3741b63733d5adf0442"
KEY_SOURCE = "mtk_unity_source"
_SUFFIX = re.compile(r"\.\d{3,}$")


def avatar_prefabs(sources):
    out = []
    for p in sources.prefabs():
        try:
            with open(p, encoding="utf-8", errors="ignore") as f:
                if AVATAR_DESCRIPTOR in f.read():
                    out.append(p)
        except OSError:
            continue
    return out


def _asset_path(guids):
    def get(guid):
        hit = guids.get(guid)
        if hit is None:
            return None
        return hit[0] if isinstance(hit, tuple) else hit
    return get


def _import_fbx(context, path, collection):
    """Objects the importer made, imported into *collection*."""
    view = context.view_layer
    before = set(bpy.data.objects)
    prev = view.active_layer_collection
    layer = _layer_of(view.layer_collection, collection)
    if layer is not None:
        view.active_layer_collection = layer
    try:
        bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=False,
                                 ignore_leaf_bones=False)
    finally:
        view.active_layer_collection = prev
    return [o for o in bpy.data.objects if o not in before]


def _layer_of(layer, collection):
    if layer.collection == collection:
        return layer
    for child in layer.children:
        hit = _layer_of(child, collection)
        if hit is not None:
            return hit
    return None


def _match(objects, model):
    """``{mesh object: renderer}`` by FBX node name (Blender's ``.001`` suffix ignored)."""
    by_name = {}
    for k, o in model.objects.items():
        if k >= 0 and model.nodes[k].is_mesh:
            by_name.setdefault(model.nodes[k].name, []).append(o)
    out, ambiguous = {}, []
    for ob in objects:
        if ob.type != 'MESH':
            continue
        name = ob.name if ob.name in by_name else _SUFFIX.sub("", ob.name)
        hits = by_name.get(name, ())
        if len(hits) != 1:
            if len(hits) > 1:
                ambiguous.append(ob.name)
            continue
        rend = next((c for c in hits[0].comps if c.kind == "Renderer"), None)
        if rend is not None:
            out[ob] = rend
    return out, ambiguous


def _set_weights(ob, weights):
    keys = ob.data.shape_keys
    if keys is None:
        return 0
    n = 0
    for i, w in weights.items():
        if i + 1 < len(keys.key_blocks):
            kb = keys.key_blocks[i + 1]
            v = w / 100.0
            if v > kb.slider_max:
                kb.slider_max = v
            kb.value = v
            n += 1
    return n


def import_prefab(context, sources, prefab):
    """Import the models *prefab* shows.  Returns a report dict."""
    notes = {}
    reader = prefab_scene.Reader(_asset_path(sources.guids), notes)
    scope = reader.read(prefab)
    models = prefab_scene.shown_models(scope)
    rep = dict(models=[], hidden=[], weights=0, ambiguous=[], ascii=[], notes=notes, armatures=[])
    if not models:
        return rep
    name = scope.roots[0].name if scope.roots else os.path.splitext(os.path.basename(prefab))[0]
    coll = bpy.data.collections.new(name)
    context.scene.collection.children.link(coll)
    for m in models:
        if not fbx_tree.is_binary_fbx(m.path):
            rep["ascii"].append(os.path.basename(m.path))
            continue
        made = _import_fbx(context, m.path, coll)
        rep["models"].append(os.path.basename(m.path))
        pairs, amb = _match(made, m)
        rep["ambiguous"] += amb
        for ob, rend in pairs.items():
            if not rend.live():
                rep["hidden"].append(ob.name)
                data = ob.data
                bpy.data.objects.remove(ob)
                if data is not None and data.users == 0:
                    bpy.data.meshes.remove(data)
            elif rend.weights:
                rep["weights"] += _set_weights(ob, rend.weights)
        for ob in made:
            try:
                if ob.type == 'ARMATURE':
                    ob[KEY_SOURCE] = json.dumps({"prefab": prefab, "fbx": m.path, "guid": m.guid,
                                                 "instance": m.root.path()}, ensure_ascii=False)
                    rep["armatures"].append(ob)
            except ReferenceError:                   # removed above
                continue
    return rep


class MT_OT_UnityImport(bpy.types.Operator):
    bl_idname = "mt.unity_import"
    bl_label = "Import from Unity Sources"
    bl_options = {'REGISTER', 'UNDO'}

    ws_attr: bpy.props.StringProperty(options={'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        return T("core.unity.import_desc")

    def execute(self, context):
        from ..liltoon.ops import source_paths
        from ..liltoon.pipeline import LilToonError, open_sources
        ws = getattr(context.scene, self.ws_attr, None)
        if ws is None:
            return {'CANCELLED'}
        paths = source_paths(ws)
        if not paths:
            self.report({'ERROR'}, T("core.unity.need_sources"))
            return {'CANCELLED'}
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        try:
            sources = open_sources(paths)
        except LilToonError as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        prefab = bpy.path.abspath(ws.liltoon_prefab).strip() if ws.liltoon_prefab.strip() else ""
        if not prefab:
            found = avatar_prefabs(sources)
            if len(found) != 1:
                names = ", ".join(os.path.basename(p) for p in found[:8]) or "-"
                self.report({'ERROR'}, T("core.unity.pick_prefab").format(n=len(found), names=names))
                return {'CANCELLED'}
            prefab = found[0]
            ws.liltoon_prefab = prefab
        if not os.path.isfile(prefab):
            self.report({'ERROR'}, T("core.unity.no_prefab").format(path=prefab))
            return {'CANCELLED'}
        try:
            rep = import_prefab(context, sources, prefab)
        except (OSError, ValueError, fbx_tree.FbxError) as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        for msg in rep["notes"]:
            self.report({'WARNING'}, T("core.unity.note").format(msg=msg))
        if rep["ascii"]:
            self.report({'ERROR'}, T("core.unity.ascii_fbx").format(names=", ".join(rep["ascii"])))
        if not rep["models"]:
            if not rep["ascii"]:
                self.report({'ERROR'}, T("core.unity.no_models"))
            return {'CANCELLED'}
        if rep["hidden"]:
            self.report({'INFO'}, T("core.unity.hidden").format(names=", ".join(rep["hidden"])))
        if rep["ambiguous"]:
            self.report({'WARNING'}, T("core.unity.ambiguous").format(names=", ".join(rep["ambiguous"])))
        arms = rep["armatures"]
        if len(arms) > 1:
            self.report({'WARNING'}, T("core.unity.multi_armature").format(n=len(arms)))
        if arms:
            for ob in context.selected_objects:
                ob.select_set(False)
            arms[0].select_set(True)
            context.view_layer.objects.active = arms[0]
        self.report({'INFO'}, T("core.unity.done").format(
            n=len(rep["models"]), prefab=os.path.basename(prefab), keys=rep["weights"]))
        return {'FINISHED'}


classes = (MT_OT_UnityImport,)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
