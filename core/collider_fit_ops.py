"""The Create Body Colliders button: a full body collider set on the armature.

The set is RE Chain Editor's full body CLSP, its bones renamed to the rig's
(collider_fit.body_pairs).  Unticked, "Fit to the model's shape" places the
CLSP's own shapes, rebuilt on the rig's bones (collider_fit.place_preset), as
RE Chain Editor's Create Full Body CLSP does on a Wilds rig.  Ticked, they are
fitted to the skin of the meshes ticked below it.  Which meshes are skin is the
user's call (chain-skill 04: the body and the tight layers, not an open coat or
loose sleeves -- geometry cannot tell those apart); the default ticks the
meshes whose vertices are mostly not weighted to chain bones (a body with
breast jiggle bones stays ticked, hair and skirts do not), less those whose
name says shoe, sleeve, coat and the like (collider_fit.default_ticked).

Where the set goes depends on the game's format: a chain2 + clsp game takes a
new CLSP collection or an existing CLSP / chain2 one; a chain game keeps its
colliders in the .chain, so it takes an existing chain collection only.
Colliders the target already has on the same bones are reshaped, not doubled;
others in it are left alone.  In a CLSP each shape keeps its slot bit, which
is what the groups' CLSP Flags tick boxes name.
"""

import bpy

from . import collider_fit as cf
from . import game_profile
from .compat import op_available
from .i18n import T

_K = "core.collider_fit_ops."
NEW = "__NEW_CLSP__"


def _kinds(game):
    """Collection kinds the game's colliders can go into."""
    prof = game_profile.get(game) if game else None
    if prof is not None and prof.chain_format == "chain":
        return ("chain",)
    return ("clsp", "chain2")


def _is_chain_game(game):
    return _kinds(game) == ("chain",)


class MODDER_FitColliderMesh(bpy.types.PropertyGroup):
    name: bpy.props.StringProperty()
    use: bpy.props.BoolProperty(default=True)
    share: bpy.props.FloatProperty()


def _armature(context):
    """The active armature (or the active mesh's); with neither, a quick-make scene's
    game skeleton, so the button works whatever is selected."""
    obj = context.active_object
    if obj is not None and obj.type == 'ARMATURE':
        return obj
    if obj is not None and obj.type == 'MESH' and obj.parent is not None and obj.parent.type == 'ARMATURE':
        return obj.parent
    from .quick_make import find_pair
    _src, ref = find_pair(context)
    return ref


def _target_items(self, context):
    arm = _armature(context)
    items = []
    if not _is_chain_game(self.game):
        items.append((NEW, T(_K + "new_clsp"), ""))
    if arm is not None and arm.type == 'ARMATURE':
        for c in cf.collider_targets(arm, _kinds(self.game)):
            items.append((c.name, f"{c.name}  ({cf.collection_kind(c)})", ""))
    return items or [('', T(_K + "no_chain_collection"), "")]


class MODDER_OT_FitColliders(bpy.types.Operator):
    bl_idname = "modder.fit_colliders"
    bl_label = "Create Body Colliders"
    bl_options = {'REGISTER', 'UNDO'}

    meshes: bpy.props.CollectionProperty(type=MODDER_FitColliderMesh)
    game: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target: bpy.props.EnumProperty(name="Target", items=_target_items)
    fit: bpy.props.BoolProperty(name="Fit to the model's shape", default=False)

    @classmethod
    def description(cls, context, properties):
        return T(_K + "desc")

    @classmethod
    def poll(cls, context):
        arm = _armature(context)
        if arm is None or arm.type != 'ARMATURE':
            cls.poll_message_set(T(_K + "poll_armature"))
            return False
        if not op_available('re_chain', 'collision_from_bone'):
            cls.poll_message_set(T(_K + "poll_chain_editor"))
            return False
        return True

    def invoke(self, context, event):
        arm = _armature(context)
        chain = cf.chain_bone_names(arm)
        self.meshes.clear()
        shares = [(cf.mesh_chain_share(obj, arm, chain), obj) for obj in cf.deformed_meshes(arm)]
        # least chain-bone share first: the body and close layers lead, cloth trails
        for share, obj in sorted(shares, key=lambda so: (so[0], so[1].name)):
            item = self.meshes.add()
            item.name = obj.name
            item.share = share
            item.use = cf.default_ticked(obj.name, share)
        if _is_chain_game(self.game) and not cf.collider_targets(arm, ("chain",)):
            self.report({'ERROR'}, T(_K + "no_chain_collection"))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "target", text=T(_K + "target"))
        layout.label(text=T(_K + ("target_hint_chain" if _is_chain_game(self.game)
                                  else "target_hint")), icon='INFO')
        layout.prop(self, "fit", text=T(_K + "fit"))
        if not self.fit:
            layout.label(text=T(_K + "preset_hint"))
            return
        if not self.meshes:
            layout.label(text=T(_K + "no_meshes"), icon='ERROR')
            return
        col = layout.column(align=True)
        col.label(text=T(_K + "meshes"))
        col.label(text=T(_K + "meshes_hint"))
        box = layout.box().column(align=True)
        for item in self.meshes:
            row = box.row(align=True)
            row.prop(item, "use", text=item.name)
            sub = row.row()
            sub.alignment = 'RIGHT'
            sub.label(text=T(_K + "chain_share").format(p=round(item.share * 100)))

    def execute(self, context):
        arm = _armature(context)
        meshes = [bpy.data.objects[i.name] for i in self.meshes
                  if i.use and bpy.data.objects.get(i.name) is not None]
        if self.fit and not meshes:
            self.report({'ERROR'}, T(_K + ("no_ticked" if self.meshes else "no_meshes")))
            return {'CANCELLED'}
        if self.target == NEW:
            col = _new_clsp(arm)
        else:
            col = bpy.data.collections.get(self.target) if self.target else None
        if col is None:
            self.report({'ERROR'}, T(_K + "no_chain_collection"))
            return {'CANCELLED'}
        body = cf.body_pairs([b.name for b in arm.data.bones], bits=cf.collection_kind(col) == "clsp")
        if not body:
            self.report({'ERROR'}, T(_K + "no_body_bones"))
            return {'CANCELLED'}
        made = _ensure_body(context, col, arm, body)
        if made is None:
            self.report({'ERROR'}, T(_K + "create_failed"))
            return {'CANCELLED'}
        roots, created = made
        if self.fit:
            fitted, skipped = cf.fit_collection(col, arm, meshes, only=set(roots))
        else:
            fitted, skipped = cf.place_preset(col, arm, roots, body)
        # A collider made just now with no skin to fit (a head in another part),
        # or no bones to place it by, is a default-sized guess: leave it out.
        dropped = [o for o in created if o.name in skipped]
        names = [_bone_label(o) for o in dropped]
        skipped = [n for n in skipped if n not in {o.name for o in dropped}]
        for o in dropped:
            for child in list(o.children):
                bpy.data.objects.remove(child)
            bpy.data.objects.remove(o)
        if not fitted:
            if self.target == NEW and not col.all_objects:
                bpy.data.collections.remove(col)
            self.report({'ERROR'}, T(_K + "nothing_fitted"))
            return {'CANCELLED'}
        if names:
            self.report({'INFO'}, T(_K + ("dropped" if self.fit else "dropped_preset")).format(
                n=len(names), names=", ".join(names)))
        _clear_rest_contacts(arm, self.report)
        if skipped:
            self.report({'WARNING'}, T(_K + "done_skipped").format(
                n=len(fitted), m=len(skipped), names=", ".join(skipped)))
        else:
            self.report({'INFO'}, T(_K + ("done" if self.fit else "placed")).format(n=len(fitted)))
        return {'FINISHED'}


def _clear_rest_contacts(arm, report):
    """Shrink the nodes of *arm*'s chains that the colliders touch at rest --
    what one-click chain creation does when the colliders come first (quick
    make builds the chains first).  Nodes already clear are left alone."""
    from . import rest_clearance
    shrunk, stuck = 0, []
    for col in bpy.data.collections:
        if col.get("~TYPE") != "RE_CHAIN_COLLECTION":
            continue
        if not any(getattr(o.constraints.get("BoneName"), "target", None) == arm
                   for o in col.all_objects if o.get("TYPE") == "RE_CHAIN_NODE"):
            continue
        try:
            contacts = rest_clearance.check(col, arm, rest_clearance.clsp_for(arm))
            shrunk += rest_clearance.apply(contacts)
        except Exception as e:      # a broken chain must not cost the colliders
            print(f"[FitColliders] rest clearance skipped on {col.name}: {e!r}")
            continue
        stuck += [c["node"].name for c in contacts if c["new_radius"] is None]
    if shrunk:
        report({'INFO'}, T("core.re_chain_utils.clearance_shrunk").format(n=shrunk))
    if stuck:
        shown = ", ".join(stuck[:8]) + (" …" if len(stuck) > 8 else "")
        report({'WARNING'}, T("core.re_chain_utils.clearance_stuck").format(
            n=len(stuck), names=shown))


def _bone_label(root):
    """``start > end`` of a capsule root, the bones it sits on."""
    ends = [cf._bone_of(cf._child(root, k)) if cf._child(root, k) else "?"
            for k in (cf.CAP_START, cf.CAP_END)]
    return ends[0] if ends[0] == ends[1] else " > ".join(ends)


def _new_clsp(arm):
    """An empty CLSP collection where RE Chain Editor's import would put one:
    beside the armature's mesh collection."""
    parent = None
    if arm.users_collection and arm.users_collection[0].get("~TYPE") == "RE_MESH_COLLECTION":
        parent = next((c for c in bpy.data.collections
                       if arm.users_collection[0].name in c.children), None)
    col = bpy.data.collections.new("body.clsp")
    col.color_tag = "COLOR_02"
    col["~TYPE"] = "RE_CLSP_COLLECTION"
    (parent or bpy.context.scene.collection).children.link(col)
    return col


def _ensure_body(context, col, arm, body):
    """``(roots, created)``: the capsule roots of the body set in *col*, made
    with RE Chain Editor's Create Collision From Bone where the collection
    lacks one, and which of them were made now; None on failure."""
    have = {}
    for c in cf.read_colliders(col, arm):
        have.setdefault(frozenset((c["start_bone"], c["end_bone"])), []).append(c["obj"])
    kind = cf.collection_kind(col)
    tool = context.scene.re_chain_toolpanel
    saved = (tool.chainCollection, tool.chainFileType, tool.collisionShape)
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    roots, created = [], []
    try:
        tool.chainCollection = col
        if kind != "clsp":
            tool.chainFileType = kind
        tool.collisionShape = "CAPSULE"
        for start, end, bit in body:
            pool = have.get(frozenset((start, end)))
            if pool:
                roots.append(pool.pop(0))
                continue
            before = set(col.all_objects)
            pbs = [arm.pose.bones[start]] + ([arm.pose.bones[end]] if end != start else [])
            with context.temp_override(active_object=arm, object=arm,
                                       selected_pose_bones=pbs):
                bpy.ops.re_chain.collision_from_bone()
            root = next((o for o in col.all_objects if o not in before
                         and o.get("TYPE") == cf.CAP_ROOT), None)
            if root is None:
                return None
            for child, bone in ((cf._child(root, cf.CAP_START), start),
                                (cf._child(root, cf.CAP_END), end)):
                con = child.constraints.get("BoneName") if child else None
                if con is not None:
                    con.subtarget = bone
            if kind == "clsp":
                root.re_chain_chaincollision.clspBitFlag0 = bit
            roots.append(root)
            created.append(root)
    finally:
        tool.chainCollection, tool.chainFileType = saved[:2]
        if saved[2]:
            tool.collisionShape = saved[2]
    return roots, created


classes = (MODDER_FitColliderMesh, MODDER_OT_FitColliders)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
