"""One-click RE chain for a game, from its profile alone.

MHWilds, RE4, MH Rise and RE9 each have their own copy of this operator
(``games/<g>/operators.py``), grown apart over time: their own strings, their
own format choice, MHWilds' header toggle.  The games added after them get this
one instead, which reads everything game-specific from the profile
(core/game_profile.py):

    container   ``chain_format`` -> .chain or .chain2 (no choice offered: the
                game loads one of them)
    header      ``chain2_header`` -> written into a new collection's header
    collider    ``collider_filter`` -> every Chain Settings' colliderFilterInfoPath
    GUESS bits  ``code`` -> how groupDefaultAttr is re-mapped for a .chain game

The file *version* is not set here: it is chosen when the collection is
exported (chain_convert.export_operator_for).
"""

import bpy

from .i18n import T
from . import chain_convert, poll_msg
from .re_chain_utils import REChainConfig, auto_create_re_chains, _is_valid_chain_collection
from .standard_ops import _run_bone_color_refresh

_K = "core.re_chain_auto."


def _settings_mode_items(self, context):
    return [
        ('SHARED',   T("core.re_chain_utils.settings_mode_shared"),
         T("core.re_chain_utils.settings_mode_shared_desc")),
        ('SEPARATE', T("core.re_chain_utils.settings_mode_separate"), T(_K + "separate_desc")),
        ('GUESS',    T(_K + "guess"), T(_K + "guess_desc")),
    ]


def make_auto_create_chains(game_code):
    """The ``<game>.auto_create_chains`` operator class for *game_code*."""
    prefix = game_code.lower()
    ext = chain_convert.chain_ext(game_code)
    col_items = []

    def _col_items(self, context):
        return col_items

    class AutoCreateChains(bpy.types.Operator):
        bl_idname = f"{prefix}.auto_create_chains"
        bl_label = "Auto Create RE Chain"
        bl_options = {'REGISTER', 'UNDO'}

        chain_collection: bpy.props.EnumProperty(name="Chain Collection", items=_col_items)
        settings_mode: bpy.props.EnumProperty(name="Settings Mode", items=_settings_mode_items,
                                                default=2)  # GUESS
        auto_create_collection: bpy.props.BoolProperty(name="Auto Create Collection",
                                                       default=False)
        collection_name: bpy.props.StringProperty(name="Collection Name", default="")
        straighten_orientation: bpy.props.BoolProperty(name="Straighten Bone Orientation",
                                                       default=False)
        has_no_markers: bpy.props.BoolProperty(default=False, options={'HIDDEN'})
        auto_refresh: bpy.props.BoolProperty(name="Auto Refresh Bone Colors", default=False)
        apply_angle_ramp: bpy.props.BoolProperty(name="Auto Apply Angle Ramp", default=True)
        fix_rest_clearance: bpy.props.BoolProperty(name="Fix Rest Contact", default=True)

        @classmethod
        def description(cls, context, properties):
            return T(_K + "desc").format(ext=ext)

        @classmethod
        def poll(cls, context):
            return (poll_msg.pose_mode_armature(cls, context)
                    and poll_msg.addon(cls, 're_chain', 'create_chain_settings',
                                       "RE Chain Editor"))

        def invoke(self, context, event):
            arm = context.active_object
            self.has_no_markers = not any(
                pb.get("chain_role") in ("head", "branch_head")
                for pb in (arm.pose.bones if arm and arm.type == 'ARMATURE' else []))
            if not self.collection_name:
                col_name = context.scene.get("REMeshLastImportedCollection", "")
                if col_name and ".mesh" in col_name:
                    self.collection_name = col_name.split(".mesh")[0]
            # Only this game's container: a .chain collection is no target for a
            # .chain2 game, nor the other way round.
            col_items[:] = [(c.name, c.name, "") for c in bpy.data.collections
                            if _is_valid_chain_collection(c)
                            and chain_convert.chain_file_type_for(c.name) == ext.lstrip(".")]
            toolpanel = getattr(context.scene, 're_chain_toolpanel', None)
            if toolpanel and toolpanel.chainCollection:
                cur = toolpanel.chainCollection.name
                if any(i[0] == cur for i in col_items):
                    self.chain_collection = cur
            if not col_items:
                self.auto_create_collection = True
            return context.window_manager.invoke_props_dialog(self, width=360)

        def draw(self, context):
            layout = self.layout
            if self.has_no_markers:
                box = layout.box()
                box.alert = True
                col = box.column(align=True)
                col.label(text=T(_K + "no_markers_warning"), icon='ERROR')
                col.label(text=T(_K + "no_markers_suggestion"))
                layout.prop(self, "auto_refresh", text=T(_K + "auto_refresh"))
                if not self.auto_refresh:
                    return
                layout.separator()
            layout.prop(self, "auto_create_collection", text=T(_K + "auto_create_collection"))
            if self.auto_create_collection:
                row = layout.row(align=True)
                row.prop(self, "collection_name", text=T("core.re_chain_utils.collection"))
                row.label(text=ext)
            else:
                layout.prop(self, "chain_collection", text=T(_K + "chain_collection"))
            layout.prop(self, "settings_mode", text=T("core.re_chain_utils.settings_mode"),
                        expand=True)
            layout.prop(self, "straighten_orientation", text=T(_K + "straighten"))
            layout.prop(self, "apply_angle_ramp", text=T(_K + "apply_angle_ramp"))
            layout.prop(self, "fix_rest_clearance",
                        text=T("core.re_chain_utils.fix_rest_clearance"))

        def execute(self, context):
            armature = context.active_object
            if self.has_no_markers:
                if not self.auto_refresh:
                    return {'CANCELLED'}
                ok, msg = _run_bone_color_refresh(context, armature)
                if not ok:
                    self.report({'ERROR'}, msg)
                    return {'CANCELLED'}
            config = REChainConfig(
                chain_format=ext,
                chain_file_type=ext.lstrip("."),
                auto_create_collection=self.auto_create_collection,
                collection_name=self.collection_name,
                # Written to a new collection's header only, and only for chain2.
                tuning=chain_convert.chain2_header(game_code) or None,
                game=game_code,
                settings_mode=self.settings_mode,
                selected_collection=self.chain_collection,
                straighten_orientation=self.straighten_orientation,
                collider_filter_path=chain_convert.collider_filter(game_code),
                apply_angle_ramp=self.apply_angle_ramp,
                fix_rest_clearance=self.fix_rest_clearance,
            )
            status = auto_create_re_chains(context, armature, config, report=self.report)
            if status == {'CANCELLED'}:
                self.report({'ERROR'}, T("core.re_chain_utils.create_chain_failed"))
                return {'CANCELLED'}
            self.report({'INFO'}, T(_K + "done"))
            return {'FINISHED'}

    AutoCreateChains.__name__ = f"{game_code}_OT_AutoCreateChains"
    AutoCreateChains.__qualname__ = AutoCreateChains.__name__
    return AutoCreateChains
