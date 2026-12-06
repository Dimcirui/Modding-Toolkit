import bpy
import os
import shutil

from .profile import PROFILE
from ...core.i18n import T
from ...core import optional_editors
from ...core.scheme_batch_export import unlocked_slots

#: What "Ignore Slot Limits" can add to an entry (core/scheme_batch_export.unlocked_slots).
UNLOCK_EXTS = {"chain": "chain.53", "jcns": "jcns.22", "gpuc": "gpuc.221108868"}


def ignore_slot_limits(scene):
    settings = getattr(scene, "mhw_suite_settings", None)
    return bool(getattr(settings, "re4_ignore_slot_limits", False))
from ...core.re_mesh_compat import call_re_mesh_op, re_mesh_op_available
from ...core import console_export
from ...core import export_autofix
from ...core import mod_root
from ...core.export_verify import checked
from ...core import json_cache
from ...core import shapekey_export


def _get_export_schemes_dir():
    addon_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    d = os.path.join(addon_dir, "assets", "export_schemes", "re4")
    os.makedirs(d, exist_ok=True)
    return d


_scheme_cache = []

def get_schemes_callback(self, context):
    global _scheme_cache
    _scheme_cache = []
    d = _get_export_schemes_dir()
    if os.path.exists(d):
        for f in sorted(os.listdir(d)):
            if f.endswith('.json'):
                name = f.replace('.json', '')
                _scheme_cache.append((f, name, ""))
    if not _scheme_cache:
        _scheme_cache.append(('NONE', "No scheme", ""))
    return _scheme_cache


def _load_scheme(filename):
    return json_cache.load(os.path.join(_get_export_schemes_dir(), filename))


def _make_key(character_id, entry_id, suffix):
    key = f"re4ex_{character_id}_{entry_id}_{suffix}"
    return key.replace(" ", "_").replace("(", "").replace(")", "")


def _get_binding(scene, character_id, entry_id, suffix):
    return scene.get(_make_key(character_id, entry_id, suffix), "")


def _set_binding(scene, character_id, entry_id, suffix, value):
    scene[_make_key(character_id, entry_id, suffix)] = value


def _make_en_key(character_id, entry_id, suffix):
    key = f"re4en_{character_id}_{entry_id}_{suffix}"
    return key.replace(" ", "_").replace("(", "").replace(")", "")


def _get_enabled(scene, character_id, entry_id, suffix):
    return scene.get(_make_en_key(character_id, entry_id, suffix), True)


def _set_enabled(scene, character_id, entry_id, suffix, value):
    scene[_make_en_key(character_id, entry_id, suffix)] = value


# Simplified mode keys
def _get_simplified_group_key(character_id, group_name, suffix):
    key = f"re4sg_{character_id}_{group_name}_{suffix}"
    return key.replace(" ", "_").replace("(", "").replace(")", "").replace("-", "_")


def _get_simplified_group_binding(scene, character_id, group_name, suffix):
    return scene.get(_get_simplified_group_key(character_id, group_name, suffix), "")


def _set_simplified_group_binding(scene, character_id, group_name, suffix, value):
    scene[_get_simplified_group_key(character_id, group_name, suffix)] = value


def _get_simplified_empty_key(character_id, suffix):
    return f"re4se_{character_id}_{suffix}"


def _get_simplified_empty_binding(scene, character_id, suffix):
    return scene.get(_get_simplified_empty_key(character_id, suffix), "")


def _set_simplified_empty_binding(scene, character_id, suffix, value):
    scene[_get_simplified_empty_key(character_id, suffix)] = value


def resolve_mesh_mdf2(scene, character_id, group, entry, use_simplified):
    """``(mesh_col_name, mdf2_col_name)`` this entry currently resolves to
    under the given mode -- "" for a slot with nothing bound (disabled, or
    simplified mode has nothing picked yet). The single place that decides
    "what collection backs this entry's mesh/mdf2 right now", read by both
    the real export loop (``_run_export``) and the pre-export check, so a
    future change to the mode-resolution rules can't make them disagree.

    Chain and the "empty"-scheme blank-copy filename overrides are left to
    the export loop: chain is not part of what pre_export_check inspects, and
    a blank copy has no Blender data behind it for either caller to read.
    """
    if use_simplified:
        group_name = group["name"]
        simp = entry.get("simplified", "user")
        if simp == "user":
            return (_get_simplified_group_binding(scene, character_id, group_name, "mesh"),
                    _get_simplified_group_binding(scene, character_id, group_name, "mdf2"))
        elif simp == "empty":
            return (_get_simplified_empty_binding(scene, character_id, "mesh"),
                    _get_simplified_empty_binding(scene, character_id, "mdf2"))
        return "", ""  # "skip", or any future unknown value

    entry_id = entry["id"]
    mesh_col = (_get_binding(scene, character_id, entry_id, "mesh")
                if _get_enabled(scene, character_id, entry_id, "mesh") else "")
    mdf2_col = (_get_binding(scene, character_id, entry_id, "mdf2")
                if _get_enabled(scene, character_id, entry_id, "mdf2") else "")
    return mesh_col, mdf2_col


def bound_pairs(scene, scheme, use_simplified):
    """``[(group name, mdf_col, mesh_col)]`` for every distinct mesh / mdf2
    pair this batch exports -- what auto-fix runs over.  Wider than the check's
    pairs: an entry with only a mesh bound still gets its weights cleaned.
    Reads through ``resolve_mesh_mdf2`` like the export loop, so both modes
    (and simplified mode's shared "empty" binding) resolve the same way."""
    character_id = scheme["character_id"]
    out, seen = [], set()
    for group in scheme.get("groups", []):
        for entry in group["entries"]:
            mesh_name, mdf_name = resolve_mesh_mdf2(scene, character_id, group, entry, use_simplified)
            mesh = bpy.data.collections.get(mesh_name) if mesh_name else None
            mdf = bpy.data.collections.get(mdf_name) if mdf_name else None
            key = (mdf.name if mdf else None, mesh.name if mesh else None)
            if (mdf is None and mesh is None) or key in seen:
                continue
            seen.add(key)
            out.append((group["name"], mdf, mesh))
    return out


#: Scheme character -> the model SKS files RE4 bindings under: its actor
#: (RE4R/Adapter.lua actor_of_path -- cha000 is Leon, cha200/800/801/803 Ada).
#: SKS drives no other character's face.
SKS_ACTORS = {"re4_leon": "leon", "re4_ada": "ada"}


def part_id(mesh_path):
    """SKS's RE4 part ID: the mesh file name without .mesh ("cha000_10")."""
    return os.path.basename(mesh_path.replace("\\", "/")).split(".mesh", 1)[0]


def sks_face_part(scene, scheme, use_simplified):
    """The exported part with the most shape keys, slot 1x (the head) on a tie,
    then scheme order; None when no exported mesh has any.  SKS saves a sculpt
    preset against that part (API.lua primary_part), so the export does too."""
    best, best_rank = None, None
    character_id = scheme["character_id"]
    for group in scheme.get("groups", []):
        for entry in group["entries"]:
            if not entry.get("mesh"):
                continue
            mesh_name, _mdf = resolve_mesh_mdf2(scene, character_id, group, entry, use_simplified)
            col = bpy.data.collections.get(mesh_name) if mesh_name else None
            n = len(shapekey_export.part_names(col)) if col is not None else 0
            if not n:
                continue
            pid = part_id(entry["mesh"])
            rank = (n, pid.rsplit("_", 1)[-1].startswith("1"))
            if best_rank is None or rank > best_rank:
                best, best_rank = pid, rank
    return best


MESH_SETTINGS = {
    "exportAllLODs": True,
    "autoSolveRepeatedUVs": True,
    "preserveSharpEdges": True,
    "rotate90": True,
    "useBlenderMaterialName": False,
    "preserveBoneMatrices": False,
    "exportBoundingBoxes": False,
}


def _do_export_mesh(filepath, collection_name):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    # Shape-key mode and key filter of the batch export running, if any.
    with shapekey_export.filtered(collection_name):
        checked(filepath, lambda: call_re_mesh_op('exportfile', filepath=filepath, targetCollection=collection_name,
                                                  **MESH_SETTINGS, **shapekey_export.export_kwargs()))

def _do_export_mdf2(filepath, collection_name):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    checked(filepath, lambda: bpy.ops.re_mdf.exportfile(filepath=filepath, targetCollection=collection_name))

def _do_export_chain(filepath, collection_name):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    checked(filepath, lambda: bpy.ops.re_chain.exportfile(filepath=filepath, targetCollection=collection_name))

def _do_export_fbxskel(filepath, armature_name):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    checked(filepath, lambda: bpy.ops.re_fbxskel.exportfile(filepath=filepath, targetArmature=armature_name))


def _get_armature_from_collection(col_name):
    if not col_name or col_name not in bpy.data.collections:
        return None
    arms = [o for o in bpy.data.collections[col_name].objects if o.type == 'ARMATURE']
    return arms[0] if len(arms) == 1 else None


def _find_body_arm_for_fbxskel(scene, scheme, use_simplified):
    character_id = scheme["character_id"]
    body_groups = scheme.get("body_groups_for_fbxskel", [])
    groups_by_name = {g["name"]: g for g in scheme.get("groups", [])}
    for group_name in body_groups:
        col_name = None
        if use_simplified:
            col_name = _get_simplified_group_binding(scene, character_id, group_name, "mesh")
        else:
            group = groups_by_name.get(group_name)
            if group:
                for entry in group["entries"]:
                    if entry.get("mesh"):
                        binding = _get_binding(scene, character_id, entry["id"], "mesh")
                        if binding:
                            col_name = binding
                            break
        if col_name:
            arm = _get_armature_from_collection(col_name)
            if arm is not None:
                return arm
    return None

def _get_blank_path(filetype, filename=None):
    """Return the path to a blank file in blank_files/re4/.
    If filename is given, use that directly; otherwise fall back to blank.<filetype>."""
    addon_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    name = filename if filename else f"blank.{filetype}"
    return os.path.join(addon_dir, "assets", "blank_files", "re4", name)


class RE4_OT_BatchExport(bpy.types.Operator):
    """RE4 batch exporter"""
    bl_idname = "re4.batch_export"
    bl_label = "RE4 Batch Export"
    bl_options = {'REGISTER'}

    def execute(self, context):
        show_console = console_export.get_preferences(context).show_console_on_batch_export
        with console_export.kept_open_for_export(show_console):
            return self._run_export(context)

    def _run_export(self, context):
        scene = context.scene
        settings = scene.mhw_suite_settings

        if not re_mesh_op_available('exportfile'):
            self.report({'ERROR'}, "RE Mesh Editor not installed")
            return {'CANCELLED'}

        natives_root = mod_root.read(scene, PROFILE.natives.root_key)
        if not natives_root or not os.path.isdir(natives_root):
            self.report({'ERROR'}, "Set natives root directory first")
            return {'CANCELLED'}

        scheme_file = settings.re4_export_scheme
        if not scheme_file or scheme_file == 'NONE':
            self.report({'ERROR'}, "No export scheme selected")
            return {'CANCELLED'}

        scheme = _load_scheme(scheme_file)
        if not scheme:
            self.report({'ERROR'}, f"Failed to load: {scheme_file}")
            return {'CANCELLED'}

        # Auto-fix only after every check above has passed: an export that
        # cancels must not leave its fixes behind. Persistent fixes first (one
        # undo step), then the temporary ones wrap the export itself and come
        # off again even if it raises.
        pairs = bound_pairs(scene, scheme, scene.get("re4_use_simplified", True))
        ids = export_autofix.enabled_items(context, 'RE4')
        done = export_autofix.apply(context, 'RE4', pairs, ids)
        meshes = [mesh for _g, _mdf, mesh in pairs if mesh is not None]
        with export_autofix.temporary(context, 'RE4', pairs, ids) as tmp, \
                shapekey_export.session(context, 'RE4', meshes, natives_root) as sk:
            result = self._export(context, scene, settings, natives_root, scheme)
            self._write_sks(sk, scene, scheme, natives_root)
        fixed = {k: v for k, v in list(done.items()) + list(tmp.items()) if v}
        if fixed:
            print("[RE4] auto-fix: " + ", ".join(f"{k}={v}" for k, v in fixed.items()))
            self.report({'INFO'}, T("core.pre_export_check_ops.autofix_done").format(
                n=sum(fixed.values())))
        return result

    def _write_sks(self, sk, scene, scheme, natives_root):
        """SKS preset and names table.  The model is the actor and so is its
        binding's part (Adapter.lua model_of / representative_of: "leon" ->
        mods/leon/leon.json), which SKS falls back to for every part of that
        actor; the sculpt preset targets the face part."""
        if not shapekey_export.writes_sks_files(sk):
            return
        actor = SKS_ACTORS.get(scheme["character_id"])
        if actor is None:
            print(f"[RE4] SKS: no actor for {scheme['character_id']}, preset and names skipped")
            self.report({'INFO'}, T("core.shapekey_export.preset_no_model").format(
                who=scheme["character_id"]))
            return
        face = sks_face_part(scene, scheme, scene.get("re4_use_simplified", True))
        paths, msg = shapekey_export.write_presets(
            sk, natives_root, actor, actor, face or actor, target_part=face)
        if msg:
            self.report({'INFO'}, T(msg).format(n=len(paths)))

    def _export(self, context, scene, settings, natives_root, scheme):
        character_id = scheme["character_id"]
        base_path = scheme["base_path"].replace("\\", "/")
        use_simplified = scene.get("re4_use_simplified", True)
        use_blank = settings.re4_use_blank_export
        use_body_arm = settings.re4_use_body_arm

        export_count = 0
        fail_count = 0
        skip_count = 0

        export_cache = {}

        def make_full(rel, bp_override=None):
            bp = (bp_override or base_path).replace("/", os.sep)
            return os.path.join(natives_root, "natives", bp, rel.replace("/", os.sep))

        def try_export(func, filepath, target, label):
            nonlocal export_count, fail_count, skip_count
            if not target or target == "NONE":
                skip_count += 1
                return
            if func == _do_export_fbxskel:
                if target not in bpy.data.objects or bpy.data.objects[target].type != 'ARMATURE':
                    print(f"[RE4] SKIP {label}: armature '{target}' not found")
                    skip_count += 1
                    return
            else:
                if target not in bpy.data.collections:
                    print(f"[RE4] SKIP {label}: collection '{target}' not found")
                    skip_count += 1
                    return

            cache_key = (func.__name__, target)
            if cache_key in export_cache:
                try:
                    source_filepath = export_cache[cache_key]
                    os.makedirs(os.path.dirname(filepath), exist_ok=True)
                    shutil.copy2(source_filepath, filepath)
                    print(f"[RE4] {label}: {target} [CACHED] -> {os.path.basename(filepath)}")
                    export_count += 1
                except Exception as err:
                    print(f"[RE4] FAILED {label} [CACHE COPY]: {err}")
                    fail_count += 1
                return

            try:
                print(f"[RE4] {label}: {target} -> {os.path.basename(filepath)}")
                func(filepath, target)
                export_cache[cache_key] = filepath
                export_count += 1
            except Exception as err:
                print(f"[RE4] FAILED {label}: {err}")
                fail_count += 1

        def try_blank(filetype, filepath, label, filename=None):
            nonlocal export_count, skip_count
            blank_src = _get_blank_path(filetype, filename)
            if os.path.isfile(blank_src):
                os.makedirs(os.path.dirname(filepath), exist_ok=True)
                shutil.copy2(blank_src, filepath)
                print(f"[RE4] {label}: BLANK -> {os.path.basename(filepath)}")
                export_count += 1
            else:
                print(f"[RE4] SKIP blank (file not found): {blank_src}")
                skip_count += 1

        # 收集 fbxskel 配置（延迟到 mesh 之后执行）
        fbxskel_raw = scheme.get("fbxskel", "")
        fbxskel_paths = ([fbxskel_raw] if isinstance(fbxskel_raw, str) else list(fbxskel_raw))
        fbxskel_paths = [p for p in fbxskel_paths if p]
        fbx_enabled = _get_enabled(scene, character_id, "_fbxskel", "fbxskel")
        fbx_arm = _get_binding(scene, character_id, "_fbxskel", "fbxskel")

        # --- Per entry ---
        for group in scheme["groups"]:
            group_name = group["name"]
            grp_bp = group.get("base_path")
            for entry in group["entries"]:
                entry_id = entry["id"]
                simp = entry.get("simplified", "user")

                if use_simplified:
                    if simp == "skip":
                        continue
                    elif simp == "user":
                        mesh_col, mdf2_col = resolve_mesh_mdf2(scene, character_id, group, entry, use_simplified)
                        chain_col = _get_simplified_group_binding(scene, character_id, group_name, "chain")
                    elif simp == "empty":
                        if use_blank:
                            if entry.get("mesh"):
                                try_blank("mesh", make_full(entry["mesh"], grp_bp), f"MESH {entry_id}",
                                          entry.get("blank_mesh"))
                            if entry.get("mdf2"):
                                for m in entry["mdf2"]:
                                    try_blank("mdf2", make_full(m, grp_bp), f"MDF2 {entry_id}",
                                              entry.get("blank_mdf2"))
                            if entry.get("chain"):
                                try_blank("chain", make_full(entry["chain"], grp_bp), f"CHAIN {entry_id}",
                                          entry.get("blank_chain"))
                            continue
                        else:
                            mesh_col, mdf2_col = resolve_mesh_mdf2(scene, character_id, group, entry, use_simplified)
                            chain_col = _get_simplified_empty_binding(scene, character_id, "chain")
                    else:
                        continue

                    if entry.get("mesh"):
                        if mesh_col:
                            try_export(_do_export_mesh, make_full(entry["mesh"], grp_bp), mesh_col, f"MESH {entry_id}")
                        elif use_blank:
                            try_blank("mesh", make_full(entry["mesh"], grp_bp), f"MESH {entry_id}")

                    if entry.get("mdf2"):
                        if mdf2_col:
                            for m in entry["mdf2"]:
                                try_export(_do_export_mdf2, make_full(m, grp_bp), mdf2_col, f"MDF2 {entry_id}")
                        elif use_blank:
                            for m in entry["mdf2"]:
                                try_blank("mdf2", make_full(m, grp_bp), f"MDF2 {entry_id}")

                    if entry.get("chain"):
                        if chain_col:
                            try_export(_do_export_chain, make_full(entry["chain"], grp_bp), chain_col, f"CHAIN {entry_id}")
                        elif use_blank:
                            try_blank("chain", make_full(entry["chain"], grp_bp), f"CHAIN {entry_id}")

                else:
                    # Normal mode: per-entry bindings
                    mesh_col, mdf2_col = resolve_mesh_mdf2(scene, character_id, group, entry, use_simplified)

                    mesh_en  = _get_enabled(scene, character_id, entry_id, "mesh")
                    if entry.get("mesh"):
                        if mesh_en and mesh_col:
                            try_export(_do_export_mesh, make_full(entry["mesh"], grp_bp), mesh_col, f"MESH {entry_id}")
                        elif mesh_en and use_blank:
                            try_blank("mesh", make_full(entry["mesh"], grp_bp), f"MESH {entry_id}")

                    mdf2_en  = _get_enabled(scene, character_id, entry_id, "mdf2")
                    if entry.get("mdf2"):
                        if mdf2_en and mdf2_col:
                            for m in entry["mdf2"]:
                                try_export(_do_export_mdf2, make_full(m, grp_bp), mdf2_col, f"MDF2 {entry_id}")
                        elif mdf2_en and use_blank:
                            for m in entry["mdf2"]:
                                try_blank("mdf2", make_full(m, grp_bp), f"MDF2 {entry_id}")

                    chain_en  = _get_enabled(scene, character_id, entry_id, "chain")
                    chain_col = _get_binding(scene, character_id, entry_id, "chain")
                    if entry.get("chain"):
                        if chain_en and chain_col:
                            try_export(_do_export_chain, make_full(entry["chain"], grp_bp), chain_col, f"CHAIN {entry_id}")
                        elif chain_en and use_blank:
                            try_blank("chain", make_full(entry["chain"], grp_bp), f"CHAIN {entry_id}")

                    # jcns / gpuc the vanilla part ships, while their editor is
                    # installed (core/scheme_batch_export.py does the same).  RE4's
                    # gpuc is Keep Structure only: a cloth imported from its file.
                    for slot, path in optional_editors.entry_slots("re4", entry.get("mesh")):
                        col = _get_binding(scene, character_id, entry_id, slot)
                        if col and _get_enabled(scene, character_id, entry_id, slot):
                            try_export(optional_editors.EXPORTERS[optional_editors.slot_type(slot)],
                                       os.path.join(natives_root, "natives", path.replace("/", os.sep)),
                                       col, f"{optional_editors.slot_label(slot)} {entry_id}")

                    # "Ignore Slot Limits": the slots the vanilla part lacks.
                    if ignore_slot_limits(scene):
                        for slot, rel in unlocked_slots("re4", entry, UNLOCK_EXTS):
                            col = _get_binding(scene, character_id, entry_id, slot)
                            if col and _get_enabled(scene, character_id, entry_id, slot):
                                func = _do_export_chain if slot == "chain" else optional_editors.EXPORTERS[slot]
                                try_export(func, make_full(rel, grp_bp), col,
                                           f"{optional_editors.slot_label(slot)} {entry_id}")

        # --- FBXSKEL（在 mesh 之后执行，借助 mesh 导出对骨架唯一性的校验）---
        if fbxskel_paths and fbx_enabled:
            if use_body_arm:
                from .operators import do_fakebone, _get_native_skeletons_dir
                from ...core.bone_utils import align_armatures_by_name, keep_unmatched_relative
                native_file = scheme.get("native_skeleton", "")
                if not native_file:
                    self.report({'WARNING'}, T("re4.batch_export.body_arm_no_native_preset"))
                    fail_count += 1
                else:
                    native_path = os.path.join(_get_native_skeletons_dir(), native_file)
                    if not os.path.isfile(native_path):
                        self.report({'WARNING'}, T("re4.batch_export.body_arm_native_missing").format(file=native_file))
                        fail_count += 1
                    else:
                        body_arm_obj = _find_body_arm_for_fbxskel(scene, scheme, use_simplified)
                        if body_arm_obj is not None:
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
                                    do_fakebone(context, native_copy, native_path)
                                label_prefix = (T("re4.batch_export.label_body_arm_fakebone") if settings.re4_use_fakebone
                                                else T("re4.batch_export.label_body_arm"))
                                for fbxskel_path in fbxskel_paths:
                                    full = os.path.join(natives_root, "natives", "STM", fbxskel_path.replace("/", os.sep))
                                    try_export(_do_export_fbxskel, full, native_copy.name, f"{label_prefix} {os.path.basename(fbxskel_path)}")
                            except Exception as err:
                                print(f"[RE4] FAILED {T('re4.batch_export.label_body_arm')}: {err}")
                                fail_count += 1
                            finally:
                                if native_copy is not None and native_copy.name in bpy.data.objects:
                                    bpy.data.objects.remove(native_copy, do_unlink=True)
                                context.view_layer.objects.active = prev_active
                                for o in prev_sel:
                                    if o.name in bpy.data.objects:
                                        o.select_set(True)
            elif fbx_arm:
                if settings.re4_use_fakebone:
                    from .operators import do_fakebone, _get_native_skeletons_dir
                    native_file = scheme.get("native_skeleton", "")
                    if not native_file:
                        self.report({'WARNING'}, T("re4.batch_export.fakebone_no_native_selected"))
                        fail_count += 1
                    else:
                        native_path = os.path.join(_get_native_skeletons_dir(), native_file)
                        if not os.path.isfile(native_path):
                            self.report({'WARNING'}, T("re4.batch_export.fakebone_native_missing").format(file=native_file))
                            fail_count += 1
                        else:
                            user_arm_obj = bpy.data.objects.get(fbx_arm)
                            if user_arm_obj is None:
                                self.report({'WARNING'}, T("re4.batch_export.fakebone_arm_not_found").format(arm=fbx_arm))
                                fail_count += 1
                            else:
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
                                    do_fakebone(context, arm_copy, native_path)
                                    for fbxskel_path in fbxskel_paths:
                                        full = os.path.join(natives_root, "natives", "STM", fbxskel_path.replace("/", os.sep))
                                        label = T("re4.batch_export.label_fakebone")
                                        try_export(_do_export_fbxskel, full, arm_copy.name, f"{label} {os.path.basename(fbxskel_path)}")
                                except Exception as err:
                                    print(f"[RE4] FAILED {T('re4.batch_export.label_fakebone')}: {err}")
                                    fail_count += 1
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
                else:
                    for fbxskel_path in fbxskel_paths:
                        full = os.path.join(natives_root, "natives", "STM", fbxskel_path.replace("/", os.sep))
                        try_export(_do_export_fbxskel, full, fbx_arm, f"FBXSKEL {os.path.basename(fbxskel_path)}")

        if fail_count > 0:
            self.report({'WARNING'}, T("core.export.done_with_fail").format(
                exported=export_count, failed=fail_count, skipped=skip_count))
        else:
            self.report({'INFO'}, T("core.export.done").format(
                exported=export_count, skipped=skip_count))
        return {'FINISHED'}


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
    RE4_OT_BatchExport,
    RE4_OT_SetNativesRoot,
]

def register():
    for cls in classes:
        bpy.utils.register_class(cls)

def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
