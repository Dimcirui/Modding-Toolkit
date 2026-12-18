"""Quick make's VRChat path: the steps that need no decision, run as one.

Two ways through it, sharing the same steps:

* **Model + Physics** -- import from the Unity sources, T-pose, convert, chains and
  colliders from the PhysBones.  The model can then be looked over (the import
  gives it preview materials) before the materials are generated;
* **Make Mod** -- the workspace form, then Model + Physics, materials, shape keys
  and export, with nothing to answer in between.

Each step that is already done is skipped, so a run that stopped (a missing
texture, a full slot) is picked up again from either button.  The steps are the
game's own quick-make operators; this module only orders them.

MMD runs the same steps (``core/mmd_flow.py``): its import goes through mmd_tools,
and since its physics brings no colliders, the body colliders follow the chains.
"""

import importlib

import bpy

from ..i18n import T
from .. import quick_make as qm
from . import import_ops

_K = "core.unity_flow."


def _game_module(game):
    root = __package__.rsplit(".", 2)[0]
    return importlib.import_module(f"{root}.games.{game.lower()}.quick_make")


def _ws(context, game):
    return getattr(context.scene, f"{game.lower()}_quick_ws", None)


def unity_armature(context):
    """The imported armature that carries the Unity source record, or None."""
    return next((o for o in context.scene.objects
                 if o.type == 'ARMATURE' and o.get(import_ops.KEY_SOURCE)), None)


def _select(context, ob):
    if context.object is not None and context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for o in context.selected_objects:
        o.select_set(False)
    if not ob.visible_get():
        ob.hide_set(False)
    ob.select_set(True)
    context.view_layer.objects.active = ob


def _call(op, stage, fn, *args, **kw):
    """Run one step; False (with the stage named) when it did not finish."""
    try:
        status = fn(*args, **kw)
    except RuntimeError as e:
        op.report({'ERROR'}, T(_K + "stopped").format(stage=T(_K + stage), err=str(e).strip()))
        return False
    if 'FINISHED' not in status:
        op.report({'ERROR'}, T(_K + "stopped").format(stage=T(_K + stage), err=""))
        return False
    return True


def _source(kind):
    """(imported armature finder, import operator, colliders after chains) for *kind*."""
    if kind == 'MMD':
        from .. import mmd_flow
        return mmd_flow.mmd_armature, (lambda ws_attr: bpy.ops.mt.mmd_import(ws_attr=ws_attr)), True
    return unity_armature, (lambda ws_attr: bpy.ops.mt.unity_import(ws_attr=ws_attr)), False


def _prepare(op, context, kind, src):
    """MMD: one material per texture and one object per material, before the T-pose."""
    if kind != 'MMD':
        return True
    from .. import mmd_flow
    if src.get(mmd_flow.KEY_PREPARED):
        return True
    _select(context, src)
    try:
        n, folded = mmd_flow.prepare_meshes(context, src)
    except RuntimeError as e:
        op.report({'ERROR'}, T(_K + "stopped").format(stage=T(_K + "prepare"), err=str(e).strip()))
        return False
    op.report({'INFO'}, T("core.mmd_flow.prepared").format(n=n, folded=folded))
    return True


def _has_colliders(ref, game):
    from .. import collider_fit as cf
    return bool(cf.collider_targets(ref, ("clsp",)))


def run_model(op, context, game, kind='VRCHAT'):
    """Import, T-pose, convert, chains (and for MMD the body colliders): each only if
    not done yet.  The game skeleton when all are done, else None."""
    from ..chain_convert import chain_ext
    from ..quick_chain_ops import _own_collection
    g = game.lower()
    find, do_import, colliders = _source(kind)
    src = find(context)
    if src is None:
        if not _call(op, "import", do_import, f"{g}_quick_ws"):
            return False
        src = find(context)
        if src is None:
            op.report({'ERROR'}, T(_K + "no_armature"))
            return False
    if not src.get(qm.KEY_DONE_SRC):
        if not _prepare(op, context, kind, src):
            return False
        _select(context, src)
        if not _call(op, "tpose", getattr(bpy.ops, g).quick_tpose):
            return False
        _select(context, src)
        twist = src.get(qm.KEY_TWIST)
        keep_twist = (not context.scene.mhw_suite_settings.ignore_aux_bones
                      if twist is None else bool(twist))
        if not _call(op, "convert", getattr(bpy.ops, g).quick_convert, 'EXEC_DEFAULT', keep_twist=keep_twist):
            return False
    ref = qm.armature(qm.obj_prop(src, qm.KEY_REF))
    if ref is None:
        op.report({'ERROR'}, T(_K + "no_armature"))
        return False
    made = False
    if _own_collection(ref, chain_ext(game).lstrip(".")) is None:
        _select(context, ref)
        if not _call(op, "chains", bpy.ops.modder.quick_create_chains, game=game):
            return False
        made = True
    # A .clsp shows whether they were made; a .chain game keeps them inside the chain
    # file, so there they are made right after the chains only.
    missing = chain_ext(game) == ".chain2" and not _has_colliders(ref, game)
    if colliders and (made or missing):
        _select(context, ref)
        if not _call(op, "colliders", bpy.ops.modder.fit_colliders, 'EXEC_DEFAULT', game=game):
            return False
    _select(context, ref)
    return ref


class ModelStep:
    """Model + Physics for one source kind (``KIND``); a subclass adds the operator."""
    KIND = 'VRCHAT'
    DESC = _K + "model_desc"
    bl_label = "Model + Physics"
    bl_options = {'REGISTER', 'UNDO'}

    game: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T(cls.DESC)

    def execute(self, context):
        game = self.game.upper()
        ws = _ws(context, game)
        if ws is None:
            return {'CANCELLED'}
        if not run_model(self, context, game, self.KIND):
            return {'CANCELLED'}
        self.report({'INFO'}, T(_K + "model_done"))
        return {'FINISHED'}


class MT_OT_UnityModel(ModelStep, bpy.types.Operator):
    bl_idname = "mt.unity_model"


class MakeModStep:
    """Make Mod for one source kind (``KIND``); a subclass adds the operator."""
    KIND = 'VRCHAT'
    DESC = _K + "make_desc"
    bl_label = "Make Mod"
    bl_options = {'REGISTER', 'UNDO'}

    game: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T(cls.DESC)

    def guess_name(self, context, ws):
        return qm.guess_mod_name(context)

    def invoke(self, context, event):
        ws = _ws(context, self.game.upper())
        if ws is None:
            return {'CANCELLED'}
        if not ws.mod_name.strip():
            ws.mod_name = self.guess_name(context, ws)
        return context.window_manager.invoke_props_dialog(self, width=480, title=T(_K + "make_title"))

    def draw(self, context):
        _game_module(self.game).draw_workspace(self.layout, context, make_mod=True)

    def execute(self, context):
        game = self.game.upper()
        g = game.lower()
        mod = _game_module(game)
        missing = mod.workspace_missing(context)
        if missing:
            for key in missing:
                self.report({'WARNING'}, T(key))
            return {'CANCELLED'}
        mod.apply_workspace(context)
        wm = context.window_manager
        wm.progress_begin(0, 4)
        try:
            # the dialog may have switched between MMD and VRChat
            kind = qm.source_kind(_ws(context, game))
            ref = run_model(self, context, game, kind if kind in qm.KIND_PRESETS else self.KIND)
            if not ref:
                return {'CANCELLED'}
            wm.progress_update(1)
            # each step leaves its own selection; the quick-make steps want the skeleton
            _select(context, ref)
            if not _call(self, "materials", getattr(bpy.ops, g).quick_materials, 'EXEC_DEFAULT'):
                return {'CANCELLED'}
            wm.progress_update(2)
            # shape keys: a model without any, or without a matching profile, still exports
            try:
                bpy.ops.mt.sks_configure_shape_keys('EXEC_DEFAULT', game=game, quick=True)
            except RuntimeError as e:
                self.report({'WARNING'}, T(_K + "shape_keys_skipped").format(err=str(e).strip()))
            wm.progress_update(3)
            from .. import export_filter
            export_filter.last_failures = None
            _select(context, ref)
            if not _call(self, "export", getattr(bpy.ops, g).quick_export, 'EXEC_DEFAULT'):
                return {'CANCELLED'}
            if export_filter.last_failures:
                self.report({'ERROR'}, T(_K + "export_failed").format(n=export_filter.last_failures))
                return {'CANCELLED'}
        finally:
            wm.progress_end()
        self.report({'INFO'}, T(_K + "make_done"))
        return {'FINISHED'}


class MT_OT_UnityMakeMod(MakeModStep, bpy.types.Operator):
    bl_idname = "mt.unity_make_mod"


classes = (MT_OT_UnityModel, MT_OT_UnityMakeMod)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
