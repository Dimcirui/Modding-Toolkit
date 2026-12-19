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
import os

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


def unity_armature(context, ws=None):
    """Match the recorded prefab and ordered outfits, then the selected pair.

    This also works after reopening without access to the Unity package.
    Never import a duplicate or take the first rig on an ambiguous retry.
    """
    rigs = [o for o in context.scene.objects if o.type == 'ARMATURE' and import_ops.KEY_SOURCE in o]
    if not rigs:
        return None

    def key(path):
        return os.path.normcase(os.path.normpath(bpy.path.abspath(path)))

    if ws is not None and ws.liltoon_prefab.strip():
        wanted = [key(ws.liltoon_prefab.strip())] + [key(p) for p in import_ops.outfit_paths(ws)]
        matches = []
        for rig in rigs:
            record = import_ops.read_source(rig)
            if record and [key(record["prefab"])] + [key(p) for p in record.get("outfits", ())] == wanted:
                matches.append(rig)
        if not matches:
            raise ValueError(T(_K + "different_prefab"))
        rigs = matches
    if len(rigs) == 1:
        return rigs[0]
    active = context.active_object
    if active is not None and active.select_get():
        arm = qm.armature(active) or qm.armature(active.parent)
        if arm in rigs:
            return arm
        source = qm.obj_prop(arm, qm.KEY_SRC) if arm is not None else None
        if source in rigs:
            if qm.obj_prop(source, qm.KEY_REF) != arm:
                raise ValueError(T(_K + "bad_pair"))
            return source
    raise ValueError(T(_K + "multiple_sources"))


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


def _source(kind, game):
    """(imported armature finder, import operator, colliders after chains) for *kind*."""
    if kind == 'MMD':
        from .. import mmd_flow
        return mmd_flow.mmd_armature, (lambda ws_attr: bpy.ops.mt.mmd_import(ws_attr=ws_attr)), True
    return (lambda ctx: unity_armature(ctx, _ws(ctx, game)),
            lambda ws_attr: bpy.ops.mt.unity_import(ws_attr=ws_attr, require_armature=True), False)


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


def _bone_budget_error(ref, game):
    """Catch guaranteed overflows before baking. Ignore loose vertices, tiny
    weights and influences that export's automatic cleanup could drop."""
    from .. import game_profile, pre_export_check as pc, pre_export_check_ops as checks
    from .. import weight_utils
    profile = game_profile.get(game)
    limit = profile.max_deform_bones
    if limit is None or len(ref.data.bones) <= limit:
        return None
    col = qm.mesh_collection_of(ref)
    if col is None:
        return None
    used = set()
    for obj in checks._mesh_objects(col):
        deform = weight_utils.deform_group_indices(obj, ref)
        names = {vg.index: vg.name for vg in obj.vertex_groups
                 if vg.index in deform and not vg.name.startswith("SHAPEKEY_")}
        if not names:
            continue
        faces = {loop.vertex_index for loop in obj.data.loops}
        for v in obj.data.vertices:
            if v.index not in faces:
                continue
            rows = sorted(((g.weight, g.group) for g in v.groups
                           if g.group in names and g.weight >= pc.EXPORT_MIN_WEIGHT), reverse=True)
            used.update(names[i] for _, i in rows[:profile.max_weights_per_vertex])
    if len(used) > limit:
        return T(_K + "bone_limit").format(game=game, n=len(used), limit=limit)
    return None


def run_model(op, context, game, kind='VRCHAT'):
    """Import, T-pose, convert, chains (and for MMD the body colliders): each only if
    not done yet.  The game skeleton when all are done, else None."""
    from ..chain_convert import chain_ext
    from ..quick_chain_ops import _own_collection
    g = game.lower()
    find, do_import, colliders = _source(kind, game)
    try:
        src = find(context)
        if src is None:
            if not _call(op, "import", do_import, f"{g}_quick_ws"):
                return False
            src = find(context)
            if src is None:
                op.report({'ERROR'}, T(_K + "no_armature"))
                return False
        if kind == 'VRCHAT':
            if not import_ops.read_source(src):
                raise ValueError(T(_K + "bad_source"))
            ref = qm.armature(qm.obj_prop(src, qm.KEY_REF))
            if ref is not None:
                if ref.get(qm.KEY_GAME, game) != game:
                    raise ValueError(T(_K + "different_game").format(game=ref[qm.KEY_GAME]))
                if qm.obj_prop(ref, qm.KEY_SRC) != src or ref.name not in context.scene.objects:
                    raise ValueError(T(_K + "bad_pair"))
    except ValueError as e:
        op.report({'ERROR'}, T(_K + "stopped").format(stage=T(_K + "import"), err=e))
        return False
    if not src.get(qm.KEY_DONE_SRC):
        if not _prepare(op, context, kind, src):
            return False
        _select(context, src)
        if (kind != 'VRCHAT' or not src.get(qm.KEY_TPOSED)) and not _call(
                op, "tpose", getattr(bpy.ops, g).quick_tpose):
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
    plan = None
    if kind == 'VRCHAT':
        from . import physics
        raw = ref.get(physics.KEY_PLAN)
        if raw is not None:
            try:
                plan = physics.Plan.load(raw)
            except ValueError as e:
                op.report({'ERROR'}, T(_K + "stopped").format(stage=T(_K + "chains"), err=e))
                return False
            # A clean empty plan is a valid static avatar. Unresolved roots
            # or failed bindings still need the normal diagnostics below.
            if not (plan.chains or plan.skipped or plan.notes or plan.missing_roots):
                op.report({'INFO'}, T(_K + "no_physics"))
                _select(context, ref)
                return ref
    made = False
    try:
        existing = _own_collection(ref, chain_ext(game).lstrip("."),
                                   scene=context.scene if kind == 'VRCHAT' else None)
        if existing is not None and plan is not None and plan.paths:
            physics._bound_groups(existing, ref, plan.paths, allow_extra=True)
    except ValueError as e:
        op.report({'ERROR'}, T(_K + "stopped").format(stage=T(_K + "chains"), err=e))
        return False
    if existing is None:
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
            kind = kind if kind in qm.KIND_PRESETS else self.KIND
            ref = run_model(self, context, game, kind)
            if not ref:
                return {'CANCELLED'}
            if kind == 'VRCHAT':
                error = _bone_budget_error(ref, game)
                if error:
                    self.report({'ERROR'}, error)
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
