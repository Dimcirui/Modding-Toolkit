"""Quick make's Create RE Chain: no dialog, no selection needed.

The armature is the selected RE Engine skeleton (a quick-make source stands
for the game skeleton it was converted to); with nothing selected, a scene
holding only the source and its game skeleton uses the game skeleton.  The
chains go into a new .chain / .chain2 collection named after the model, or
into the one collection of that format already bound to the skeleton, so a
second press adds only what is missing instead of a second collection.

The game's own one-click operator does the building, so its settings
(header tuning, collider filter, angle ramp, node shapes) stay in one place.
"""

import bpy

from .i18n import T
from . import quick_make as qm

_K = "core.quick_chain_ops."


def _quick_ref(obj):
    """*obj*'s game skeleton when it is a quick-make source, else *obj*."""
    ref = qm.armature(qm.obj_prop(obj, qm.KEY_REF)) if obj is not None else None
    return ref or obj


def chain_armature(context):
    """The armature to build chains on, or None."""
    active = context.active_object
    arm = qm.armature(active) or (qm.armature(active.parent) if active is not None else None)
    if arm is not None and (arm.select_get() or len(context.selected_objects) == 1):
        return _quick_ref(arm)
    picked = [o for o in context.selected_objects if o.type == 'ARMATURE']
    if len(picked) == 1:
        return _quick_ref(picked[0])
    # nothing picked (or something else): the scene's converted pair
    _src, ref = qm.scene_pair(context)
    return ref


def _collection_stem(context, arm, game):
    mesh_col = qm.mesh_collection_of(arm)
    if mesh_col is not None and ".mesh" in mesh_col.name:
        return mesh_col.name.split(".mesh")[0]
    ws = getattr(context.scene, f"{game.lower()}_quick_ws", None)
    name = getattr(ws, "mod_name", "").strip() if ws is not None else ""
    return qm.ascii_slug(name, arm.name) if name else arm.name


def _own_collection(arm, kind, *, scene=None):
    """Find a bound chain or CLSP. Unity retries and exports pass the scene:
    ambiguity must not look like absence and cause a third chain to be built."""
    from .collider_fit import collection_kind
    mine = []
    collections = bpy.data.collections if scene is None else scene.collection.children_recursive
    for col in collections:
        if collection_kind(col) != kind:
            continue
        bound = {getattr(o.constraints.get("BoneName"), "target", None)
                 for o in col.all_objects if kind == "clsp" or o.get("TYPE") == "RE_CHAIN_NODE"}
        if arm in bound:
            mine.append(col)
            if scene is not None and (len(mine) > 1 or bound - {None, arm}):
                raise ValueError(T("core.unity_flow.ambiguous_physics").format(
                    arm=arm.name, kind=kind, names=", ".join(c.name for c in mine)))
    return mine[0] if len(mine) == 1 else None


class MODDER_OT_QuickCreateChains(bpy.types.Operator):
    bl_idname = "modder.quick_create_chains"
    bl_label = "Create RE Chain"
    bl_options = {'REGISTER', 'UNDO'}

    game: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T(_K + "desc")

    @classmethod
    def poll(cls, context):
        from .compat import op_available
        if not op_available('re_chain', 'create_chain_settings'):
            cls.poll_message_set(T(_K + "poll_chain_editor"))
            return False
        if chain_armature(context) is None:
            cls.poll_message_set(T(_K + "poll_armature"))
            return False
        return True

    def execute(self, context):
        from .chain_convert import chain_ext
        game = self.game.upper()
        create = getattr(getattr(bpy.ops, game.lower(), None), "auto_create_chains", None)
        arm = chain_armature(context)
        if create is None or arm is None:
            self.report({'ERROR'}, T(_K + "poll_armature"))
            return {'CANCELLED'}
        fmt = chain_ext(game)
        kind = fmt.lstrip(".")
        src = qm.armature(qm.obj_prop(arm, qm.KEY_SRC)) or arm
        from .unity import import_ops
        unity = import_ops.KEY_SOURCE in src
        try:
            if unity:
                if import_ops.read_source(src) is None:
                    raise ValueError(T("core.unity_flow.bad_source"))
                if arm.get(qm.KEY_GAME, game) != game:
                    raise ValueError(T("core.unity_flow.different_game").format(game=arm[qm.KEY_GAME]))
                if qm.obj_prop(src, qm.KEY_REF) != arm or qm.obj_prop(arm, qm.KEY_SRC) != src:
                    raise ValueError(T("core.unity_flow.bad_pair"))
            target = _own_collection(arm, kind, scene=context.scene if unity else None)
            if unity and target is not None:
                # Never append guessed chains to explicit prefab paths on a retry.
                from .unity import physics
                if physics.KEY_PLAN in arm:
                    plan = physics.Plan.load(arm[physics.KEY_PLAN])
                    if physics.pending_paths(arm, target, plan):
                        return self._from_physbones(context, game, src, arm, append_to=target)
                self.report({'INFO'}, T(_K + "unity_existing").format(col=target.name))
                return {'FINISHED'}
        except ValueError as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        if target is None:
            if unity:
                return self._from_physbones(context, game, src, arm)
            from . import mmd_physics
            model = mmd_physics.gather(src)
            if model is not None:
                return self._from_mmd(context, game, src, arm, model)
        has_markers = any(pb.get("chain_role") in ("head", "branch_head") for pb in arm.pose.bones)

        if context.object is not None and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        qm.select_only(context, (arm,), arm)
        bpy.ops.object.mode_set(mode='POSE')
        toolpanel = getattr(context.scene, "re_chain_toolpanel", None)
        if target is not None and toolpanel is not None:
            # write into it: the operator falls back to the tool panel's collection
            toolpanel.chainCollection = target
        try:
            status = create('EXEC_DEFAULT',
                            auto_create_collection=target is None,
                            collection_name=_collection_stem(context, arm, game),
                            chain_format=fmt,
                            has_no_markers=not has_markers,
                            auto_refresh=True)
        finally:
            if context.object is not None and context.object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            qm.select_only(context, (arm,), arm)
        if status != {'FINISHED'}:
            return {'CANCELLED'}
        col = target or (toolpanel.chainCollection if toolpanel is not None else None)
        if col is not None:
            self.report({'INFO'}, T(_K + "done").format(arm=arm.name, col=col.name))
        return {'FINISHED'}


    def _from_physbones(self, context, game, src, arm, append_to=None):
        """A Unity avatar: its PhysBones and colliders say where the chains go."""
        from .unity import import_ops, physics
        from .liltoon.pipeline import LilToonError
        ws = getattr(context.scene, f"{game.lower()}_quick_ws", None)
        if context.object is not None and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        try:
            sources = None if arm.get(physics.KEY_PLAN) else import_ops.sources_of(ws)
            rep = physics.build(context, game, src, arm, sources,
                                _collection_stem(context, arm, game), append_to=append_to)
        except (ValueError, OSError, RuntimeError, LilToonError) as e:
            self.report({'ERROR'}, T(_K + "unity_failed").format(err=e))
            return {'CANCELLED'}
        finally:
            if context.object is not None and context.object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            qm.select_only(context, (arm,), arm)
        if rep["notes"]:
            self.report({'WARNING'}, T(_K + "unity_plan_notes").format(
                n=len(rep["notes"]), names="; ".join(rep["notes"][:4])))
        if rep["missing_roots"]:
            self.report({'WARNING'}, T(_K + "unity_missing_roots").format(
                n=len(rep["missing_roots"]), names=", ".join(rep["missing_roots"][:8])))
        elif rep["skipped"]:
            self.report({'WARNING'}, T(_K + "unity_skipped").format(n=rep["skipped"]))
        if not rep["groups"]:
            self.report({'WARNING'}, T(_K + "unity_none"))
            return {'CANCELLED'}
        from .unity import workspace
        arm[workspace.PHYSICS] = len(workspace.instances(import_ops.read_source(src)))
        for key, msg in (("collider_failed", "unity_collider_failed"),
                         ("planes_skipped", "unity_planes_skipped"), ("overflow", "unity_too_many"),
                         ("inside_skipped", "unity_inside"), ("body_skipped", "unity_body"),
                         ("planes_mixed", "unity_plane_sides"), ("mixed_spheres", "unity_spheres"),
                         ("slot_conflicts", "unity_slot_conflicts"),
                         ("contacts", "unity_contacts")):
            if rep[key]:
                self.report({'WARNING'}, T(_K + msg).format(n=len(rep[key]), names=", ".join(rep[key][:8])))
        if rep["planes_flipped"]:
            self.report({'INFO'}, T(_K + "unity_flipped").format(n=len(rep["planes_flipped"])))
        col = rep["collection"] + (" / " + rep["clsp"] if rep["clsp"] else "")
        self.report({'INFO'}, T(_K + "unity_done").format(
            chains=rep["chains"], groups=rep["groups"], colliders=rep["colliders"], slots=rep["slots"],
            limits=rep["limits"], col=col))
        return {'FINISHED'}


    def _from_mmd(self, context, game, src, arm, model):
        """An MMD model: its physics bodies say where the chains go and how loose they are."""
        from . import mmd_physics
        if context.object is not None and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        try:
            rep = mmd_physics.build(context, game, src, arm, model, _collection_stem(context, arm, game))
        except ValueError as e:
            self.report({'ERROR'}, T(_K + "mmd_failed").format(err=e))
            return {'CANCELLED'}
        finally:
            if context.object is not None and context.object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            qm.select_only(context, (arm,), arm)
        if not rep["groups"]:
            self.report({'WARNING'}, T(_K + "mmd_none"))
            return {'CANCELLED'}
        if rep["links"]:
            self.report({'INFO'}, T(_K + "mmd_links").format(n=rep["links"]))
        self.report({'INFO'}, T(_K + "mmd_done").format(
            groups=rep["groups"], limits=rep["limits"], kept=rep["locked"] + rep["free"],
            settings=rep["settings"], col=rep["collection"]))
        return {'FINISHED'}


classes = (MODDER_OT_QuickCreateChains,)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
