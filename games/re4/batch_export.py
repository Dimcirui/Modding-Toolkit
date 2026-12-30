"""RE4 scheme batch export -- the shared exporter in core/scheme_batch_export.py,
configured for RE4, plus the two things only RE4 does:

- its scheme fbxskel (``.skeleton.5`` for Leon, two ``.fbxskel.5`` for Ada and Luis) is
  written after the parts, from the bound armature, from the vanilla skeleton
  aligned to the body's armature ("Use Body Armature"), and either way optionally
  with fake bones (``games/re4/operators.do_fakebone``, "假头法");
- SKS's preset and names are filed under the actor (Leon / Ada / Luis), not the scheme.

Operator ids (``re4.*``) and scene keys (``re4ex_`` / ``re4en_`` / ``re4sg_`` /
``re4se_`` / ``re4_use_simplified``) are the ones RE4's own exporter used, so
bindings saved in existing .blend files read back.  A file that never toggled
simplified mode is in it, as before (``simplified_default``).
"""

import os
import re

import bpy

from .profile import PROFILE
from .data_maps import FAKEBONE_ENDS
from .fakebone_mounts import MOUNTS
from ...core.i18n import T
from ...core import mod_root
from ...core import shapekey_export
from ...core.scheme_batch_export import SchemeExportSpec, SchemeExporter, do_export_fbxskel

#: A bone name in a skeleton file: UTF-16LE, identifier-like, 3+ characters.
_SKELETON_NAME = re.compile(rb"(?:[A-Za-z_]\x00)(?:[A-Za-z0-9_.]\x00){2,}")


def skeleton_bone_names(path):
    """The bone names a ``.skeleton.5`` / ``.fbxskel.5`` file stores."""
    with open(path, "rb") as f:
        data = f.read()
    return {m.group().decode("utf-16le") for m in _SKELETON_NAME.finditer(data)}


#: What "Ignore Slot Limits" can add to an entry (core/scheme_batch_export.unlocked_slots).
UNLOCK_EXTS = {"chain": "chain.53", "jcns": "jcns.22", "gpuc": "gpuc.221108868"}

SPEC = SchemeExportSpec(
    code="RE4", op_prefix="re4", key_prefix="re4", title="RE4 Batch Exporter",
    scheme_dir="re4", blank_dir="re4",
    natives_root_key=PROFILE.natives.root_key,
    scheme_setting="re4_export_scheme", blank_setting="re4_use_blank_export",
    # The scheme's fbxskel paths are below natives/STM (export_scheme_fbxskel).
    fbxskel_base="STM",
    check_game="RE4", autofix_game="RE4",
    unlock_setting="re4_ignore_slot_limits", unlock_exts=UNLOCK_EXTS,
    slots=("mesh", "mdf2", "chain"),
    # RE4 ships no blank .chain: an unbound one prints a skip, as it always did.
    no_blank_types=(),
    entry_toggles=True,
    simplified_default=True, scheme_fbxskel_last=True,
)

#: Scheme character -> the model SKS files RE4 bindings under: its actor
#: (RE4R/Adapter.lua actor_of_path -- cha000 is Leon, cha100/102 Ashley,
#: cha200/800/801/803 Ada, cha300/chi100 Luis).  Ashley and Luis have an actor but
#: no calibration yet, so SKS applies their presets but reads no expressions from
#: their faces.
SKS_ACTORS = {"re4_leon": "leon", "re4_ashley": "ashley", "re4_ada": "ada",
              "re4_luis": "luis"}


def part_id(mesh_path):
    """SKS's RE4 part ID: the mesh file name without .mesh ("cha000_10")."""
    return os.path.basename(mesh_path.replace("\\", "/")).split(".mesh", 1)[0]


def _fbxskel_paths(scheme):
    raw = scheme.get("fbxskel", "")
    return [p for p in ([raw] if isinstance(raw, str) else list(raw)) if p]


def _skeleton_batches(scheme, paths, fakebone):
    """Ada's campaign and DLC have distinct body bindings and mount sets.
    Prefer the matching group, falling back to the other for shared bodies.
    """
    if not fakebone or scheme.get("native_skeleton") != "ada.fbxskel.5":
        yield scheme, paths
        return
    roots = {g["name"]: g.get("base_path", scheme.get("base_path", "")).lower()
             for g in scheme.get("groups", [])}
    for path in paths:
        folder = os.path.dirname(path).replace("\\", "/").lower()
        groups = sorted(scheme.get("body_groups_for_fbxskel", []),
                        key=lambda name: not roots.get(name, "").endswith(folder))
        yield dict(scheme, body_groups_for_fbxskel=groups), [path]


class RE4Exporter(SchemeExporter):

    # ── SKS ─────────────────────────────────────────────────────────────────

    def sks_face_part(self, scene, scheme, use_simplified):
        """The exported part with the most shape keys, slot 1x (the head) on a tie,
        then scheme order; None when no exported mesh has any.  SKS saves a sculpt
        preset against that part (API.lua primary_part), so the export does too."""
        best, best_rank = None, None
        character_id = scheme["character_id"]
        for group in scheme.get("groups", []):
            for entry in group["entries"]:
                if not entry.get("mesh"):
                    continue
                mesh_name, _mdf = self.resolve_mesh_mdf2(scene, character_id, group, entry, use_simplified)
                col = bpy.data.collections.get(mesh_name) if mesh_name else None
                n = len(shapekey_export.part_names(col)) if col is not None else 0
                if not n:
                    continue
                pid = part_id(entry["mesh"])
                rank = (n, pid.rsplit("_", 1)[-1].startswith("1"))
                if best_rank is None or rank > best_rank:
                    best, best_rank = pid, rank
        return best

    def _export_shapekey_session(self, op, context, scene, settings, natives_root, scheme,
                                 scheme_file, meshes):
        with shapekey_export.session(context, 'RE4', meshes, natives_root) as sk:
            result = self._export(op, context, scene, settings, natives_root, scheme)
            self._write_sks(op, sk, scene, scheme, natives_root)
        return result

    def _write_sks(self, op, sk, scene, scheme, natives_root):
        """SKS preset and names table.  The model is the actor and so is its
        binding's part (Adapter.lua model_of / representative_of: "leon" ->
        mods/leon/leon.json), which SKS falls back to for every part of that
        actor; the sculpt preset targets the face part."""
        if not shapekey_export.writes_sks_files(sk):
            return
        actor = SKS_ACTORS.get(scheme["character_id"])
        if actor is None:
            print(f"[RE4] SKS: no actor for {scheme['character_id']}, preset and names skipped")
            op.report({'INFO'}, T("core.shapekey_export.preset_no_model").format(
                who=scheme["character_id"]))
            return
        face = self.sks_face_part(scene, scheme, self.use_simplified(scene))
        paths, msg = shapekey_export.write_presets(
            sk, natives_root, actor, actor, face or actor, target_part=face)
        if msg:
            op.report({'INFO'}, T(msg).format(n=len(paths)))

    # ── scheme fbxskel ──────────────────────────────────────────────────────

    def _body_armature(self, scene, scheme, use_simplified):
        """The armature of the first bound mesh collection among the scheme's
        ``body_groups_for_fbxskel`` -- only a collection holding exactly one."""
        character_id = scheme["character_id"]
        groups_by_name = {g["name"]: g for g in scheme.get("groups", [])}
        for group_name in scheme.get("body_groups_for_fbxskel", []):
            col_name = None
            if use_simplified:
                col_name = self.get_group_binding(scene, character_id, group_name, "mesh")
            else:
                group = groups_by_name.get(group_name)
                if group:
                    for entry in group["entries"]:
                        if entry.get("mesh"):
                            binding = self.get_binding(scene, character_id, entry["id"], "mesh")
                            if binding:
                                col_name = binding
                                break
            if col_name and col_name in bpy.data.collections:
                arms = [o for o in bpy.data.collections[col_name].objects if o.type == 'ARMATURE']
                if len(arms) == 1:
                    return arms[0]
        return None

    def export_scheme_fbxskel(self, op, context, scene, settings, natives_root, scheme, run):
        fbxskel_paths = _fbxskel_paths(scheme)
        character_id = scheme["character_id"]
        if not fbxskel_paths or not self.get_enabled(scene, character_id, "_fbxskel", "fbxskel"):
            return
        fbx_arm = self.get_binding(scene, character_id, "_fbxskel", "fbxskel")

        def full_path(p):
            return os.path.join(natives_root, "natives", "STM", p.replace("/", os.sep))

        batches = _skeleton_batches(scheme, fbxskel_paths, settings.re4_use_fakebone)
        if settings.re4_use_body_arm:
            for preset, paths in batches:
                self._export_body_arm(op, context, scene, settings, preset, paths, full_path, run)
        elif fbx_arm:
            extra = self._bones_not_in_native(scheme, fbxskel_paths, fbx_arm)
            if extra:
                shown = ", ".join(extra[:8]) + (" ..." if len(extra) > 8 else "")
                op.report({'WARNING'}, T("re4.batch_export.skeleton_extra_bones").format(
                    n=len(extra), bones=shown))
                print(f"[RE4] FBXSKEL skipped, bones not in the native skeleton: {', '.join(extra)}")
                run.count("fail")
                return
            if settings.re4_use_fakebone:
                for preset, paths in batches:
                    self._export_fakebone(op, context, preset, fbx_arm, paths, full_path, run)
            else:
                for p in fbxskel_paths:
                    run.try_export(do_export_fbxskel, full_path(p), fbx_arm,
                                   f"FBXSKEL {os.path.basename(p)}")

    @staticmethod
    def _bones_not_in_native(scheme, fbxskel_paths, arm_name):
        """Non-native bones other than fixed equipment helpers and fake bones.

        Every bone a ``.skeleton.5`` names is driven by animation, so a physics
        bone listed there stops every chain of the character from moving.  Only
        the ``.skeleton.5`` kind is checked (Leon); Ada's ``.fbxskel.5`` is a
        different file and nothing is known to break there.
        """
        if not any(p.endswith(".skeleton.5") for p in fbxskel_paths):
            return []
        from .operators import _get_native_skeletons_dir
        native_file = scheme.get("native_skeleton", "")
        arm = bpy.data.objects.get(arm_name)
        if not native_file or arm is None or arm.type != 'ARMATURE':
            return []
        try:
            native = skeleton_bone_names(os.path.join(_get_native_skeletons_dir(), native_file))
        except OSError:
            return []
        if not native:
            return []
        allowed = native.union(MOUNTS.get(native_file, ()), FAKEBONE_ENDS)
        return sorted(b.name for b in arm.data.bones if b.name not in allowed)

    def _export_body_arm(self, op, context, scene, settings, scheme, fbxskel_paths, full_path, run):
        """The vanilla skeleton aligned to the body's armature (with fake bones
        when that is on too)."""
        from .operators import do_fakebone, _get_native_skeletons_dir
        from ...core.bone_utils import align_armatures_by_name, keep_unmatched_relative
        native_file = scheme.get("native_skeleton", "")
        if not native_file:
            op.report({'WARNING'}, T("re4.batch_export.body_arm_no_native_preset"))
            run.count("fail")
            return
        native_path = os.path.join(_get_native_skeletons_dir(), native_file)
        if not os.path.isfile(native_path):
            op.report({'WARNING'}, T("re4.batch_export.body_arm_native_missing").format(file=native_file))
            run.count("fail")
            return
        body_arm_obj = self._body_armature(scene, scheme, self.use_simplified(scene))
        if body_arm_obj is None:
            return
        prev_active = context.view_layer.objects.active
        prev_sel = [o for o in context.selected_objects]
        for o in prev_sel:
            o.select_set(False)
        native_copy = None
        try:
            bpy.ops.re_fbxskel.importfile(filepath=native_path)
            native_copy = context.active_object
            if native_copy is None or native_copy.type != 'ARMATURE':
                raise RuntimeError(T("re4.batch_export.native_import_failed").format(path=native_path))
            native_copy.select_set(False)
            before = {b.name: b.matrix_local.copy() for b in native_copy.data.bones}
            align_armatures_by_name(body_arm_obj, native_copy, mode='FULL')
            # Bones only Leon's skeleton has keep their place on their
            # parent: the alignment carries them along by translation
            # only, which left L/R_Help_Elbow_s 44 deg and 19 cm off
            # the upper arm on a ported body.
            keep_unmatched_relative(
                native_copy, {b.name for b in body_arm_obj.data.bones}, before)
            if settings.re4_use_fakebone:
                do_fakebone(context, native_copy, native_path, body=body_arm_obj, slot=fbxskel_paths[0])
            label_prefix = (T("re4.batch_export.label_body_arm_fakebone") if settings.re4_use_fakebone
                            else T("re4.batch_export.label_body_arm"))
            for p in fbxskel_paths:
                run.try_export(do_export_fbxskel, full_path(p), native_copy.name,
                               f"{label_prefix} {os.path.basename(p)}")
        except Exception as err:
            print(f"[RE4] FAILED {T('re4.batch_export.label_body_arm')}: {err}")
            run.count("fail")
        finally:
            if native_copy is not None and native_copy.name in bpy.data.objects:
                bpy.data.objects.remove(native_copy, do_unlink=True)
            context.view_layer.objects.active = prev_active
            for o in prev_sel:
                if o.name in bpy.data.objects:
                    o.select_set(True)

    def _export_fakebone(self, op, context, scheme, fbx_arm, fbxskel_paths, full_path, run):
        """A copy of the bound armature with fake bones added."""
        from .operators import do_fakebone, _get_native_skeletons_dir
        native_file = scheme.get("native_skeleton", "")
        if not native_file:
            op.report({'WARNING'}, T("re4.batch_export.fakebone_no_native_selected"))
            run.count("fail")
            return
        native_path = os.path.join(_get_native_skeletons_dir(), native_file)
        if not os.path.isfile(native_path):
            op.report({'WARNING'}, T("re4.batch_export.fakebone_native_missing").format(file=native_file))
            run.count("fail")
            return
        user_arm_obj = bpy.data.objects.get(fbx_arm)
        if user_arm_obj is None:
            op.report({'WARNING'}, T("re4.batch_export.fakebone_arm_not_found").format(arm=fbx_arm))
            run.count("fail")
            return
        prev_active = context.view_layer.objects.active
        prev_sel = [o for o in context.selected_objects]
        for o in prev_sel:
            o.select_set(False)
        # A hand copy rather than bpy.ops.object.duplicate(): that
        # works on the selection, and select_set() silently does
        # nothing on an armature hidden with H, unselectable, or in a
        # hidden collection -- the copy then failed (and before that
        # guard existed, the user's own rig was edited and deleted).
        # Linked to the scene root, so its visibility is its own.
        arm_copy = user_arm_obj.copy()
        arm_copy.data = user_arm_obj.data.copy()
        copy_data = arm_copy.data
        context.scene.collection.objects.link(arm_copy)
        arm_copy.hide_viewport = False
        arm_copy.hide_select = False
        arm_copy.hide_set(False)
        context.view_layer.objects.active = arm_copy
        arm_copy.select_set(True)
        try:
            do_fakebone(context, arm_copy, native_path, slot=fbxskel_paths[0])
            label = T("re4.batch_export.label_fakebone")
            for p in fbxskel_paths:
                run.try_export(do_export_fbxskel, full_path(p), arm_copy.name,
                               f"{label} {os.path.basename(p)}")
        except Exception as err:
            print(f"[RE4] FAILED {T('re4.batch_export.label_fakebone')}: {err}")
            run.count("fail")
        finally:
            if context.mode != 'OBJECT':
                try:
                    bpy.ops.object.mode_set(mode='OBJECT')
                except RuntimeError:
                    pass
            if arm_copy.name in bpy.data.objects:
                bpy.data.objects.remove(arm_copy, do_unlink=True)
            if copy_data.users == 0:
                bpy.data.armatures.remove(copy_data)
            context.view_layer.objects.active = prev_active
            for o in prev_sel:
                if o.name in bpy.data.objects:
                    o.select_set(True)

    def draw_scheme_fbxskel(self, layout, scene, settings, scheme, character_id):
        fbxskel_paths = _fbxskel_paths(scheme)
        if not fbxskel_paths:
            return
        OPS = self.ops
        layout.separator()
        box = layout.box()
        row = box.row(align=True)
        fbx_en = self.get_enabled(scene, character_id, "_fbxskel", "fbxskel")
        op = row.operator(OPS.toggle_entry, text="",
                          icon='CHECKBOX_HLT' if fbx_en else 'CHECKBOX_DEHLT', emboss=False)
        op.character_id = character_id; op.entry_id = "_fbxskel"; op.suffix = "fbxskel"
        fbx_label = f"FBXSKEL (×{len(fbxskel_paths)})" if len(fbxskel_paths) > 1 else "FBXSKEL"
        row.label(text=fbx_label, icon='ARMATURE_DATA')
        if not settings.re4_use_body_arm:
            cur_arm = self.get_binding(scene, character_id, "_fbxskel", "fbxskel")
            op_p = row.operator(OPS.pick_armature, text=cur_arm if cur_arm else "Select armature...",
                                icon='DOWNARROW_HLT')
            op_p.character_id = character_id
        # 假头法
        row2 = box.row(align=True)
        row2.prop(settings, "re4_use_fakebone", text=T("ui.prop.use_fakebone"), icon='BONE_DATA')
        if settings.re4_use_fakebone:
            native_skel = scheme.get("native_skeleton", "")
            if native_skel:
                row2.label(text=native_skel, icon='FILE')
            else:
                row2.label(text=T("re4.batch_export_ui.preset_missing_native_skeleton"), icon='ERROR')
        # 使用身体骨架
        row3 = box.row(align=True)
        row3.prop(settings, "re4_use_body_arm", text=T("ui.prop.use_body_armature"), icon='ARMATURE_DATA')
        if settings.re4_use_body_arm:
            body_groups = scheme.get("body_groups_for_fbxskel", [])
            if body_groups:
                row3.label(text=" > ".join(body_groups), icon='INFO')
            else:
                row3.label(text=T("re4.batch_export_ui.preset_missing_body_groups"), icon='ERROR')


EXPORTER = RE4Exporter(SPEC)

get_schemes_callback = EXPORTER.schemes_callback
_load_scheme = EXPORTER.load_scheme
resolve_mesh_mdf2 = EXPORTER.resolve_mesh_mdf2
bound_pairs = EXPORTER.bound_pairs
# The old module's binding helpers, still called by name from export scripts
# (the Karin baselines' s15 / s19b / s25c).
_get_binding = EXPORTER.get_binding
_set_binding = EXPORTER.set_binding
_get_simplified_group_binding = EXPORTER.get_group_binding
_set_simplified_group_binding = EXPORTER.set_group_binding


class RE4_OT_SetNativesRoot(bpy.types.Operator):
    """Select the RE4 mod root directory (the parent of natives)"""
    bl_idname = "re4.set_natives_root"
    bl_label = "Set Natives Root"
    bl_options = {'REGISTER'}
    directory: bpy.props.StringProperty(subtype='DIR_PATH')

    @classmethod
    def description(cls, context, properties):
        return T("re4.batch_export.set_natives_root_desc")

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        # A root picked one level too deep (…/natives, …/natives/STM) or one
        # too shallow (the folder holding the mod) is corrected here; see
        # core/mod_root.py for the rules.
        mod_root.clear_cache()
        path, status = mod_root.normalize(self.directory.rstrip("/\\"))
        context.scene[PROFILE.natives.root_key] = path
        if status == mod_root.AMBIGUOUS:
            self.report({'WARNING'}, T("core.mod_root.ambiguous"))
        else:
            self.report({'INFO'}, f"RE4 Mod root: {path}")
        return {'FINISHED'}


classes = [
    RE4_OT_SetNativesRoot,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
