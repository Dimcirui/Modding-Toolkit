"""Quick make's MMD path: the VRChat path's steps, with a PMX for a source.

* **Import** -- mmd_tools' own PMX import (``mmd_tools.import_model``), with its
  physics, so the chains can come from the rigid bodies (``core/mmd_physics.py``).
  The armature is tagged with the file it came from; that is how the later steps
  find it again.
* **Model + Physics** / **Make Mod** -- ``core/unity/quick_flow.py``'s steps
  (T-pose, convert, chains, then the body colliders the PMX does not bring;
  materials, shape keys, export), each skipped when already done.
"""

import os

import bpy

from .i18n import T
from . import quick_make as qm
from .unity import quick_flow

_K = "core.mmd_flow."
#: the PMX an armature was imported from, by this path
KEY_SOURCE = "mt_mmd_source"
PMX_EXTS = (".pmx", ".pmd")


def mmd_armature(context):
    """The armature this path imported, or None."""
    return next((o for o in context.scene.objects
                 if o.type == 'ARMATURE' and o.get(KEY_SOURCE)), None)


def mmd_tools_ready():
    from .compat import op_available
    return op_available('mmd_tools', 'import_model')


def pmx_path(ws):
    """The workspace's PMX as an absolute path ('' when unset)."""
    raw = getattr(ws, "mmd_pmx", "").strip()
    return os.path.normpath(bpy.path.abspath(raw)) if raw else ""


class MT_OT_MMDImport(bpy.types.Operator):
    bl_idname = "mt.mmd_import"
    bl_label = "Import PMX"
    bl_options = {'REGISTER', 'UNDO'}

    ws_attr: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T(_K + "import_desc")

    def execute(self, context):
        ws = getattr(context.scene, self.ws_attr, None)
        if ws is None:
            return {'CANCELLED'}
        if not mmd_tools_ready():
            self.report({'ERROR'}, T(_K + "no_mmd_tools"))
            return {'CANCELLED'}
        path = pmx_path(ws)
        if not path:
            self.report({'ERROR'}, T(_K + "need_pmx"))
            return {'CANCELLED'}
        if not os.path.isfile(path) or not path.lower().endswith(PMX_EXTS):
            self.report({'ERROR'}, T(_K + "pmx_missing").format(path=path))
            return {'CANCELLED'}
        if context.object is not None and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        before = set(bpy.data.objects)
        status = bpy.ops.mmd_tools.import_model('EXEC_DEFAULT', filepath=path)
        if 'FINISHED' not in status:
            return {'CANCELLED'}
        arms = [o for o in bpy.data.objects if o not in before and o.type == 'ARMATURE']
        if not arms:
            self.report({'ERROR'}, T(_K + "no_armature"))
            return {'CANCELLED'}
        arm = arms[0]
        arm[KEY_SOURCE] = path
        if hasattr(ws, "source_kind") and qm.source_kind(ws) != 'MMD':
            ws.source_kind = 'MMD'
        self.report({'INFO'}, T(_K + "imported").format(name=arm.name))
        return {'FINISHED'}


# ── meshes: one material per texture, one object per material ───────────────

#: set on the armature once its meshes are prepared
KEY_PREPARED = "mt_mmd_meshes_prepared"


def _is_transparent(mat):
    mm = getattr(mat, "mmd_material", None)
    if mm is not None and float(getattr(mm, "alpha", 1.0)) < 0.999:
        return True
    return getattr(mat, "blend_method", "OPAQUE") not in ("OPAQUE", "CLIP") \
        if hasattr(mat, "blend_method") else False


def material_key(mat):
    """Materials with the same key become one: the same base colour texture file and
    the same transparency.  A material without a texture is its own."""
    from .mesh_utils import base_color_key
    tex = base_color_key(mat)
    if tex is None:
        return ("own", mat.name if mat is not None else "")
    return (tex, _is_transparent(mat))


def merge_materials(meshes):
    """Point every slot at one material per key, across *meshes*, and fold the
    duplicate slots into one.  Returns how many materials were folded into another."""
    canon = {}
    folded = set()
    for obj in meshes:
        for slot in obj.material_slots:
            mat = slot.material
            if mat is None:
                continue
            keep = canon.setdefault(material_key(mat), mat)
            if keep is not mat:
                folded.add(mat.name)
                slot.material = keep
    for obj in meshes:
        me = obj.data
        first = {}
        remap = []
        for i, mat in enumerate(me.materials):
            remap.append(first.setdefault(mat.name if mat else None, i))
        if remap == list(range(len(remap))):
            continue
        idx = [0] * len(me.polygons)
        me.polygons.foreach_get("material_index", idx)
        me.polygons.foreach_set("material_index", [remap[i] if i < len(remap) else i for i in idx])
        for i in reversed(range(len(remap))):
            if remap[i] != i:
                me.materials.pop(index=i)
        me.update()
    return len(folded)


def prepare_meshes(context, arm):
    """MMD's single many-material mesh -> merged materials, then one object per material.
    Returns ``(objects, folded materials)``."""
    from . import mesh_utils, pose_bake
    meshes = [m for m in pose_bake.attached_meshes(arm) if m.type == 'MESH']
    for m in meshes:
        if m.data.users > 1:
            m.data = m.data.copy()
    folded = merge_materials(meshes)
    multi = [m for m in meshes if len(m.data.materials) > 1]
    n = len(meshes) - len(multi)
    if multi:
        k, _keys, _groups = mesh_utils.separate_by_materials(context, multi)
        n += k
    arm[KEY_PREPARED] = True
    return n, folded


def _guess_name(context, ws):
    arm = mmd_armature(context)
    if arm is not None:
        return qm.guess_mod_name(context)
    path = pmx_path(ws)
    return os.path.splitext(os.path.basename(path))[0] if path else qm.guess_mod_name(context)


class MT_OT_MMDModel(quick_flow.ModelStep, bpy.types.Operator):
    bl_idname = "mt.mmd_model"
    KIND = 'MMD'
    DESC = _K + "model_desc"


class MT_OT_MMDMakeMod(quick_flow.MakeModStep, bpy.types.Operator):
    bl_idname = "mt.mmd_make_mod"
    KIND = 'MMD'
    DESC = _K + "make_desc"

    def guess_name(self, context, ws):
        return _guess_name(context, ws)


classes = (MT_OT_MMDImport, MT_OT_MMDModel, MT_OT_MMDMakeMod)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
