"""The Fit Colliders button: fit a CLSP's colliders to the selected meshes' skin.

The dialog lists the meshes the armature deforms.  Which of them are skin is
the user's call (chain-skill 04: the body and the tight layers, not an open
coat or loose sleeves -- geometry cannot tell those apart); the default ticks
the meshes whose vertices are mostly not weighted to chain bones (a body with
breast jiggle bones stays ticked, hair and skirts do not), less those whose
name says shoe, sleeve, coat and the like (collider_fit.default_ticked).

With no CLSP on the armature yet, RE Chain Editor's bundled full body CLSP is
imported first (MH Wilds player skeleton); each of its shapes keeps its slot
bit, which is what the groups' CLSP Flags tick boxes name.
"""

import bpy

from . import collider_fit as cf
from .compat import op_available
from .i18n import T

_K = "core.collider_fit_ops."


class MODDER_FitColliderMesh(bpy.types.PropertyGroup):
    name: bpy.props.StringProperty()
    use: bpy.props.BoolProperty(default=True)
    share: bpy.props.FloatProperty()


def _clsp_items(self, context):
    arm = context.active_object
    if arm is None or arm.type != 'ARMATURE':
        return [('', '', '')]
    items = [(c.name, c.name, "") for c in cf.clsp_collections(arm)]
    return items or [('', T(_K + "none"), "")]


class MODDER_OT_FitColliders(bpy.types.Operator):
    bl_idname = "modder.fit_colliders"
    bl_label = "Fit Colliders to Skin"
    bl_options = {'REGISTER', 'UNDO'}

    meshes: bpy.props.CollectionProperty(type=MODDER_FitColliderMesh)
    clsp: bpy.props.EnumProperty(name="CLSP", items=_clsp_items)

    @classmethod
    def description(cls, context, properties):
        return T(_K + "desc")

    @classmethod
    def poll(cls, context):
        arm = context.active_object
        if arm is None or arm.type != 'ARMATURE':
            cls.poll_message_set(T(_K + "poll_armature"))
            return False
        if not op_available('re_chain', 'create_full_body_clsp') and not cf.clsp_collections(arm):
            cls.poll_message_set(T(_K + "poll_chain_editor"))
            return False
        return True

    def invoke(self, context, event):
        arm = context.active_object
        chain = cf.chain_bone_names(arm)
        self.meshes.clear()
        for obj in sorted(cf.deformed_meshes(arm), key=lambda o: o.name):
            share = cf.mesh_chain_share(obj, arm, chain)
            item = self.meshes.add()
            item.name = obj.name
            item.share = share
            item.use = cf.default_ticked(obj.name, share)
        if not self.meshes:
            self.report({'ERROR'}, T(_K + "no_meshes"))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        layout = self.layout
        arm = context.active_object
        if cf.clsp_collections(arm):
            layout.prop(self, "clsp", text=T(_K + "clsp"))
        else:
            layout.label(text=T(_K + "will_create"), icon='INFO')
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
        arm = context.active_object
        meshes = [bpy.data.objects[i.name] for i in self.meshes
                  if i.use and bpy.data.objects.get(i.name) is not None]
        if not meshes:
            self.report({'ERROR'}, T(_K + "no_ticked"))
            return {'CANCELLED'}
        col = bpy.data.collections.get(self.clsp) if self.clsp else None
        if col is None:
            col = _import_full_body(context, arm)
            if col is None:
                self.report({'ERROR'}, T(_K + "import_failed"))
                return {'CANCELLED'}
        fitted, skipped = cf.fit_collection(col, arm, meshes)
        if not fitted:
            self.report({'ERROR'}, T(_K + "nothing_fitted"))
            return {'CANCELLED'}
        if skipped:
            self.report({'WARNING'}, T(_K + "done_skipped").format(
                n=len(fitted), m=len(skipped), names=", ".join(skipped)))
        else:
            self.report({'INFO'}, T(_K + "done").format(n=len(fitted)))
        return {'FINISHED'}


def _import_full_body(context, arm):
    """Import RE Chain Editor's full body CLSP onto *arm*; the new collection or None."""
    if not op_available('re_chain', 'create_full_body_clsp'):
        return None
    before = {c.name for c in bpy.data.collections}
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    with context.temp_override(active_object=arm, object=arm):
        if bpy.ops.re_chain.create_full_body_clsp() != {'FINISHED'}:
            return None
    return next((c for c in bpy.data.collections if c.name not in before
                 and c.get("~TYPE") == "RE_CLSP_COLLECTION"), None)


classes = (MODDER_FitColliderMesh, MODDER_OT_FitColliders)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
