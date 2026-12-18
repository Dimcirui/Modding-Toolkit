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
    arms = [o for o in context.scene.objects if o.type == 'ARMATURE']
    if len(arms) == 2:
        for a in arms:
            ref = qm.armature(qm.obj_prop(a, qm.KEY_REF))
            if ref is not None and ref in arms:
                return ref
    return None


def _collection_stem(context, arm, game):
    mesh_col = qm.mesh_collection_of(arm)
    if mesh_col is not None and ".mesh" in mesh_col.name:
        return mesh_col.name.split(".mesh")[0]
    ws = getattr(context.scene, f"{game.lower()}_quick_ws", None)
    name = getattr(ws, "mod_name", "").strip() if ws is not None else ""
    return qm.ascii_slug(name, arm.name) if name else arm.name


def _own_collection(arm, kind):
    """The collection of *kind* whose nodes already follow *arm*, if exactly one."""
    from .collider_fit import collection_kind
    mine = []
    for col in bpy.data.collections:
        if collection_kind(col) != kind:
            continue
        bound = {getattr(o.constraints.get("BoneName"), "target", None)
                 for o in col.all_objects if o.get("TYPE") == "RE_CHAIN_NODE"}
        if arm in bound:
            mine.append(col)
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
        target = _own_collection(arm, kind)
        if target is None:
            src = qm.armature(qm.obj_prop(arm, qm.KEY_SRC)) or arm
            from .unity import import_ops
            if import_ops.read_source(src) is not None:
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


    def _from_physbones(self, context, game, src, arm):
        """A Unity avatar: its PhysBones and colliders say where the chains go."""
        from .unity import import_ops, physics
        ws = getattr(context.scene, f"{game.lower()}_quick_ws", None)
        if context.object is not None and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        try:
            rep = physics.build(context, game, src, arm, import_ops.sources_of(ws),
                                _collection_stem(context, arm, game))
        except (ValueError, OSError) as e:
            self.report({'ERROR'}, T(_K + "unity_failed").format(err=e))
            return {'CANCELLED'}
        finally:
            if context.object is not None and context.object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            qm.select_only(context, (arm,), arm)
        if not rep["groups"]:
            self.report({'WARNING'}, T(_K + "unity_none"))
            return {'CANCELLED'}
        for key, msg in (("missing_roots", "unity_missing_roots"), ("collider_failed", "unity_collider_failed"),
                         ("planes_skipped", "unity_planes_skipped")):
            if rep[key]:
                self.report({'WARNING'}, T(_K + msg).format(n=len(rep[key]), names=", ".join(rep[key][:8])))
        if rep["too_many"]:
            self.report({'WARNING'}, T(_K + "unity_too_many").format(n=rep["too_many"]))
        if rep["skipped"]:
            self.report({'WARNING'}, T(_K + "unity_skipped").format(n=rep["skipped"]))
        col = rep["collection"] + (" / " + rep["clsp"] if rep["clsp"] else "")
        self.report({'INFO'}, T(_K + "unity_done").format(
            chains=rep["chains"], groups=rep["groups"], colliders=rep["colliders"],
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
