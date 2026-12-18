"""Scheme-driven batch export, shared by the games whose mods are a fixed set of part
files: RE9, Onimusha (ONI) and DMC5.

A *scheme* (``assets/export_schemes/<game>/<character>.json``) lists a character's
parts -- grouped by what they are (arm, hair, cloak...) -- and for each part the
files the game loads: one mesh, one or more mdf2, and optionally sfur / chain2 /
clsp / gpuc.  The user binds Blender collections to parts; export writes each bound
collection to every path the part lists, and (optionally) a built-in blank file to
the parts left unbound, which is how a mod hides a vanilla part.

This was RE9's exporter, ``games/re9/batch_export(_ui).py``, until ONI needed the same
thing.  A third copy next to RE4's would have been three forks of one dialog, so the
body moved here unchanged and everything game-specific became a field of
:class:`SchemeExportSpec`.  RE9 keeps its operator ids and scene keys byte for byte --
bindings saved in existing .blend files are read back under the same names.

``build_classes(exporter)`` returns the operator / list classes for one game; each game
module registers its own set.  The class *bodies* live here once.
"""

import os
import shutil

import bpy
from bpy.props import BoolProperty, CollectionProperty, IntProperty, StringProperty

from .i18n import T
from . import ui_text_wrap
from .re_mesh_compat import call_re_mesh_op, re_mesh_op_available
from .bone_utils import align_armatures_by_name, keep_unmatched_relative
from . import console_export
from . import mod_root
from . import export_filter
from .export_verify import checked
from . import poll_msg
from . import json_cache
from . import shapekey_export
from . import optional_editors

#: Slots a part can carry besides its mesh.  ``gpuc`` (Onimusha's cloth-sim cache)
#: is written as a blank file, or -- with RE GPUC Editor installed -- from a bound
#: collection; ``.jcns`` likewise needs REE JCNS Editor.  Neither is in the scheme
#: files: which parts ship one is core/optional_editors.entry_slots' table.
SLOTS = ("mesh", "mdf2", "sfur", "chain2", "clsp")

#: Every slot type an entry can name, ``SLOTS`` plus ``chain`` -- the older .chain
#: (DMC5's, RE4's), exported by ``re_chain`` rather than ``re_chain2``.  A game's
#: own subset is ``SchemeExportSpec.slots``.
ALL_SLOTS = SLOTS + ("chain",)

MESH_SETTINGS = {
    "exportAllLODs": True,
    "autoSolveRepeatedUVs": True,
    "preserveSharpEdges": True,
    "rotate90": True,
    "useBlenderMaterialName": False,
    "preserveBoneMatrices": False,
    "exportBoundingBoxes": False,
}


#: Types with no meaningful empty file, skipped instead of blanked -- the same
#: call MHRS made for .chain (games/mhrs/batch_export.py NO_BLANK_FILE_TYPES).
#: There were never blank chain2/clsp files, so these slots only ever printed
#: "SKIP blank (file not found)".
NO_BLANK_FILE_TYPES = {"chain2", "clsp"}


def _addon_dir():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ── Exporters (also borrowed by games/mhws/batch_export.py via re9) ──────────

def do_export_mesh(filepath, collection_name):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    # Shape-key mode and key filter of the batch export running, if any.
    with shapekey_export.filtered(collection_name):
        checked(filepath, lambda: call_re_mesh_op('exportfile', filepath=filepath, targetCollection=collection_name,
                                                  **MESH_SETTINGS, **shapekey_export.export_kwargs()))


def do_export_mdf2(filepath, collection_name):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    checked(filepath, lambda: bpy.ops.re_mdf.exportfile(filepath=filepath, targetCollection=collection_name))


def do_export_sfur(filepath, collection_name):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    checked(filepath, lambda: bpy.ops.re_sfur.exportfile(filepath=filepath, targetCollection=collection_name))


def _fbxskel_has_use_pose():
    """True when ``re_fbxskel.exportfile`` takes ``usePose`` (RE-Mesh-Editor-MeshFixes;
    upstream and the 4.3 RE-Mesh-Editor do not)."""
    try:
        return "usePose" in bpy.ops.re_fbxskel.exportfile.get_rna_type().properties.keys()
    except (AttributeError, KeyError, RuntimeError):
        return False


def _write_fbxskel(filepath, armature_name, **kw):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    checked(filepath, lambda: bpy.ops.re_fbxskel.exportfile(
        filepath=filepath, targetArmature=armature_name, **kw))


def do_export_fbxskel(filepath, armature_name):
    """Write *armature_name* to *filepath* from its rest pose, which is what the
    meshes are bound to.

    ``re_fbxskel.exportfile`` writes the current pose by default (``usePose``
    True, which multiplies each bone's ``matrix_basis`` in).  Where the operator
    has ``usePose`` it is passed False; an older RE Mesh Editor has no such
    option, so every pose bone is put at rest for the call and restored after."""
    if _fbxskel_has_use_pose():
        _write_fbxskel(filepath, armature_name, usePose=False)
        return
    from mathutils import Matrix
    arm = bpy.data.objects.get(armature_name)
    if arm is None or arm.type != 'ARMATURE':
        raise RuntimeError(f"armature '{armature_name}' not found")
    saved = {pb.name: pb.matrix_basis.copy() for pb in arm.pose.bones}
    try:
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        _write_fbxskel(filepath, armature_name)
    finally:
        for pb in arm.pose.bones:
            if pb.name in saved:
                pb.matrix_basis = saved[pb.name]


def do_export_chain2(filepath, collection_name):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    checked(filepath, lambda: bpy.ops.re_chain2.exportfile(filepath=filepath, targetCollection=collection_name))


def do_export_clsp(filepath, collection_name):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    checked(filepath, lambda: bpy.ops.re_clsp.exportfile(filepath=filepath, targetCollection=collection_name))


def do_export_chain(filepath, collection_name):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    checked(filepath, lambda: bpy.ops.re_chain.exportfile(filepath=filepath, targetCollection=collection_name))


#: Physics slots an exporter writes itself, by type.
PHYSICS_EXPORTERS = {"chain2": do_export_chain2, "clsp": do_export_clsp, "chain": do_export_chain}

#: Exporter per collection-bound slot.
SLOT_EXPORTERS = {"mesh": do_export_mesh, "mdf2": do_export_mdf2, "sfur": do_export_sfur,
                  **PHYSICS_EXPORTERS}

#: The ``SchemeExportSpec.blank_layout`` values.  ``"type"``: one blank per file
#: type, ``blank_files/<dir>/blank.<type>`` (or an entry's own ``blank_mesh``).
#: ``"mirror"``: one blank per game file, at the file's own natives path below
#: ``blank_files/<dir>/`` with the platform folder left out -- DMC5's layout,
#: where each part's blank keeps that part's joints.
BLANK_LAYOUTS = ("type", "mirror")


def entry_default_enabled(group, entry):
    """Whether an entry's slots start ticked: the entry's ``enabled``, else its
    group's ``default_enabled``, else True.  DMC5's weapon groups ship False, so
    an untouched weapon is neither exported nor blanked and the game keeps the
    vanilla one."""
    return entry.get("enabled", group.get("default_enabled", True))


def mirrored_blank_rel(natives_relpath, platform_segment):
    """*natives_relpath* (below ``natives/``, ``/``-separated) with a leading
    platform folder (``x64``, ``STM``) dropped: where "mirror" keeps its blank."""
    segs = [s for s in natives_relpath.replace("\\", "/").split("/") if s]
    if segs and platform_segment and segs[0].lower() == platform_segment.lower():
        segs = segs[1:]
    return "/".join(segs)


def unlocked_slots(game, entry, exts):
    """``[(slot, path relative to the entry's base)]`` that "Ignore Slot Limits"
    adds to an entry: every type in *exts* its vanilla part does not ship, under
    the mesh's own name beside the mesh -- the game loads them only from a .pfb
    edited to.  jcns / gpuc only while their editor can export."""
    mesh = entry.get("mesh")
    if not mesh or not exts:
        return []
    folder, _sep, name = mesh.rpartition("/")
    stem = name.split(".")[0]
    vanilla = {slot for slot, _p in optional_editors.entry_slots(game, mesh, list(optional_editors.EDITORS))}
    usable = optional_editors.available_slots()
    out = []
    for ft, ext in exts.items():
        if ft in optional_editors.EDITORS:
            if ft not in usable or ft in vanilla or entry.get(ft):
                continue
        elif entry.get(ft):
            continue
        out.append((ft, (folder + "/" if folder else "") + f"{stem}.{ext}"))
    return out


def _as_list(value):
    return value if isinstance(value, list) else [value]


class SchemeExportSpec:
    """What differs between two games using this exporter.

    *op_prefix*        bl_idname namespace and class-name prefix (``re9`` ->
                       ``re9.batch_export``, ``RE9_OT_BatchExport``).
    *key_prefix*       scene custom-property prefix for bindings.  Never change it
                       for a shipped game: it is how saved bindings are found.
    *fbxskel_base*     path under ``natives/`` the scheme's ``fbxskel`` is relative to.
    *native_skeleton_dir*  ``assets/native_skeletons/<dir>``; when it holds a file
                       named like the scheme's fbxskel, the vanilla skeleton is
                       aligned to the user's rig and exported instead of the rig.
    *mdf_active_game*  RE Mesh Editor's ``activeGame`` for the export.  mdf2 version
                       51 is RE9's and Onimusha's both, and REME picks the layout
                       from that scene setting alone -- so it is set for the run and
                       put back, or an RE9 export after an Onimusha import writes
                       Onimusha's layout.
    *check_game* / *autofix_game*  the game key for the pre-export check and the
                       auto-fix, or None where that game is not registered there.
    *sks_parts*        for an SKS game, the part IDs SKS gives the character's
                       slots (a group's slot is the last word of its name), head
                       first; the SKS sculpt preset targets one of them.
    *unlock_setting* / *unlock_exts*  the "Ignore Slot Limits" toggle and the file
                       extensions (with version) of the slots it can add -- see
                       unlocked_slots().

    Added for DMC5; each default is what RE9 and ONI did before it existed:

    *slots*            the slot types this game's schemes bind, a subset of
                       ``ALL_SLOTS`` (DMC5: mesh, mdf2, chain).  Copy / paste /
                       clear-all walk these.
    *blank_layout*     ``"type"`` or ``"mirror"``, see ``BLANK_LAYOUTS``.
    *platform_segment* the natives platform folder a "mirror" blank path drops.
    *no_blank_types*   types skipped instead of blanked.  Under "mirror" the
                       file's presence decides, so DMC5 passes ``()``.
    *entry_toggles*    draw a checkbox per slot in the normal-mode entry list.
                       Without them an entry a scheme ships switched off
                       (``enabled`` / ``default_enabled`` False) cannot be turned on.
    *wrap_notes*       wrap an entry's ``note`` to the detail column (otherwise it
                       is appended to the id and clipped at the box edge).
    *has_simplified*   offer "Use Simplified Export" at all.
    *triangulate_setting* / *triangulate_game*  a mhw_suite_settings toggle and the
                       core/export_prep game key: when the toggle is on, the head
                       meshes among the bound mesh collections are triangulated for
                       the export.
    *op_ids*           ``{name: bl_idname}`` for the operators whose id is not
                       ``<op_prefix>.<name>`` (names as in ``_Ops``): a game that had
                       its own exporter keeps the ids it shipped with.

    Added for RE4:

    *simplified_default*  what simplified mode reads as before the user has toggled
                       it.  RE4's exporter started in simplified mode, so a .blend
                       saved without the key must keep doing so.
    *scheme_fbxskel_last*  write the scheme's fbxskel after the parts rather than
                       before (RE4's order: a mesh export has already refused a
                       collection with more than one armature by then).

    What RE4 does with its fbxskel and SKS files is not a field: it subclasses
    SchemeExporter, as Onimusha does, and overrides export_scheme_fbxskel,
    draw_scheme_fbxskel and _export_shapekey_session.
    """

    def __init__(self, code, op_prefix, key_prefix, title, scheme_dir, blank_dir,
                 natives_root_key, scheme_setting, blank_setting, fbxskel_base,
                 native_skeleton_dir=None, mdf_active_game=None,
                 check_game=None, autofix_game=None, sks_parts=(),
                 unlock_setting=None, unlock_exts=None,
                 slots=SLOTS, blank_layout="type", platform_segment=None,
                 no_blank_types=None, entry_toggles=False, wrap_notes=False,
                 has_simplified=True,
                 simplified_default=False, scheme_fbxskel_last=False,
                 triangulate_setting=None, triangulate_game=None, op_ids=None):
        unknown = set(slots) - set(ALL_SLOTS)
        if unknown:
            raise ValueError(f"{code}: unknown slot types {sorted(unknown)}")
        if blank_layout not in BLANK_LAYOUTS:
            raise ValueError(f"{code}: blank_layout {blank_layout!r} not in {BLANK_LAYOUTS}")
        if blank_layout == "mirror" and not platform_segment:
            raise ValueError(f"{code}: a mirrored blank layout needs platform_segment")
        if bool(triangulate_setting) != bool(triangulate_game):
            raise ValueError(f"{code}: triangulate_setting and triangulate_game go together")
        unknown = set(op_ids or ()) - set(_Ops.NAMES)
        if unknown:
            raise ValueError(f"{code}: unknown operators in op_ids {sorted(unknown)}")
        self.op_ids = dict(op_ids or {})
        self.slots = tuple(slots)
        self.blank_layout = blank_layout
        self.platform_segment = platform_segment
        self.no_blank_types = frozenset(NO_BLANK_FILE_TYPES if no_blank_types is None
                                        else no_blank_types)
        self.entry_toggles = entry_toggles
        self.wrap_notes = wrap_notes
        self.has_simplified = has_simplified
        self.simplified_default = simplified_default
        self.scheme_fbxskel_last = scheme_fbxskel_last
        self.triangulate_setting = triangulate_setting
        self.triangulate_game = triangulate_game
        self.code = code
        self.op_prefix = op_prefix
        self.key_prefix = key_prefix
        self.title = title
        self.scheme_dir = scheme_dir
        self.blank_dir = blank_dir
        self.natives_root_key = natives_root_key
        self.scheme_setting = scheme_setting
        self.blank_setting = blank_setting
        self.fbxskel_base = fbxskel_base
        self.native_skeleton_dir = native_skeleton_dir
        self.mdf_active_game = mdf_active_game
        self.check_game = check_game
        self.autofix_game = autofix_game
        self.sks_parts = tuple(sks_parts)
        self.unlock_setting = unlock_setting
        self.unlock_exts = dict(unlock_exts or {})


class _Run:
    """One export run's writers, handed to SchemeExporter.export_scheme_fbxskel.
    ``try_export(func, path, target, label)`` / ``try_blank(type, path, label)``
    count what they do; ``count("export" | "fail" | "skip")`` is for anything else."""

    def __init__(self, **kw):
        self.__dict__.update(kw)


class SchemeExporter:
    """Scheme loading, binding storage and the export run for one game."""

    def __init__(self, spec):
        self.spec = spec
        #: EnumProperty items must outlive the callback (Blender keeps the C
        #: strings), so one persistent list per game -- see core/ref_skeleton.py.
        self._scheme_cache = []

        # A plain function, not the bound method: EnumProperty(items=...) accepts
        # only a real function object and rejects a bound method outright
        # ("expected a sequence of tuples ... or a function").
        def schemes_callback(_self, context):
            return self._schemes_items()
        self.schemes_callback = schemes_callback
        self.ops = _Ops(spec.op_prefix, spec.op_ids)

    # ── paths ───────────────────────────────────────────────────────────────

    def schemes_dir(self):
        d = os.path.join(_addon_dir(), "assets", "export_schemes", self.spec.scheme_dir)
        os.makedirs(d, exist_ok=True)
        return d

    def native_skeletons_dir(self):
        if not self.spec.native_skeleton_dir:
            return ""
        return os.path.join(_addon_dir(), "assets", "native_skeletons", self.spec.native_skeleton_dir)

    def port_armature(self, scene, scheme, character_id):
        """The armature of a bound mesh collection that a cross-game port made for
        this game, or None.

        Stands in for an unbound scheme fbxskel.  A ported body keeps the source
        model's proportions, so leaving the vanilla skeleton file in place gives the
        game's joint positions under the model's bind poses: shoulders, spine and
        fingers come out displaced (RE9, measured in game).  A body that was not
        ported is left alone -- writing a skeleton file is the user's call there.
        """
        from .mesh_port_ops import PORT_TARGET_PROP
        for group in scheme.get("groups", ()):
            for entry in group.get("entries", ()):
                if not entry.get("mesh"):
                    continue
                col = bpy.data.collections.get(
                    self.get_binding(scene, character_id, entry["id"], "mesh") or "")
                if col is None:
                    continue
                for obj in col.all_objects:
                    arm = obj if obj.type == 'ARMATURE' else obj.find_armature()
                    if arm is not None and arm.data.get(PORT_TARGET_PROP) == self.spec.code:
                        return arm
        return None

    def native_skeleton_for(self, fbxskel_path):
        d = self.native_skeletons_dir()
        return os.path.join(d, os.path.basename(fbxskel_path)) if d else ""

    def blank_path(self, filetype, filename=None):
        """``blank_files/<game>/<filename>``, else the game's generic ``blank.<type>``.

        *filename* is an entry's own ``blank_mesh`` -- RE4's convention, and the
        reason it exists: a part whose prefab has components that look up its own
        joints by name needs a blank that still carries them.  Onimusha's cloak is
        the measured case: its PlayerCloakController / MultiChainManager copy the
        mantle joints, the generic blank has none of them, and the game crashed
        loading it (2026-10-14).
        """
        d = os.path.join(_addon_dir(), "assets", "blank_files", self.spec.blank_dir)
        if filename:
            return os.path.join(d, filename)
        plain = os.path.join(d, f"blank.{filetype}")
        if os.path.isfile(plain):
            return plain
        # Some blanks carry their version in the name, as the game files do
        # (re9's is blank.sfur.5); looking for "blank.sfur" alone never found it,
        # so every unbound RE9 sfur slot was skipped instead of blanked.
        try:
            versioned = sorted(f for f in os.listdir(d) if f.startswith(f"blank.{filetype}."))
        except OSError:
            versioned = []
        return os.path.join(d, versioned[0]) if versioned else plain

    def mirrored_blank_path(self, natives_relpath):
        """The "mirror" layout's blank for the game file at *natives_relpath*
        (below ``natives/``): ``blank_files/<dir>/<that path minus the platform
        folder>``.  No fallback to a generic blank -- a part without its own
        blank is skipped, as DMC5's exporter does."""
        rel = mirrored_blank_rel(natives_relpath, self.spec.platform_segment)
        return os.path.join(_addon_dir(), "assets", "blank_files", self.spec.blank_dir,
                            rel.replace("/", os.sep))

    # ── schemes ─────────────────────────────────────────────────────────────

    def _schemes_items(self):
        cache = self._scheme_cache
        cache.clear()
        d = self.schemes_dir()
        if os.path.exists(d):
            for f in sorted(os.listdir(d)):
                if f.endswith('.json'):
                    cache.append((f, f.replace('.json', ''), ""))
        if not cache:
            cache.append(('NONE', "No scheme", ""))
        return cache

    def load_scheme(self, filename):
        return json_cache.load(os.path.join(self.schemes_dir(), filename))

    # ── bindings (scene custom properties) ──────────────────────────────────

    @staticmethod
    def _clean(key):
        return key.replace(" ", "_").replace("(", "").replace(")", "")

    def _key(self, character_id, entry_id, suffix):
        return self._clean(f"{self.spec.key_prefix}ex_{character_id}_{entry_id}_{suffix}")

    def get_binding(self, scene, character_id, entry_id, suffix):
        return scene.get(self._key(character_id, entry_id, suffix), "")

    def set_binding(self, scene, character_id, entry_id, suffix, value):
        scene[self._key(character_id, entry_id, suffix)] = value

    def _en_key(self, character_id, entry_id, suffix):
        return self._clean(f"{self.spec.key_prefix}en_{character_id}_{entry_id}_{suffix}")

    def get_enabled(self, scene, character_id, entry_id, suffix, default=True):
        """*default* is what an untouched slot reads as: entry_default_enabled()
        for an entry's slots.  The toggle writes the key, so it must be called
        with the same default the checkbox was drawn with."""
        return scene.get(self._en_key(character_id, entry_id, suffix), default)

    def set_enabled(self, scene, character_id, entry_id, suffix, value):
        scene[self._en_key(character_id, entry_id, suffix)] = value

    def _sg_key(self, character_id, group_name, suffix):
        return self._clean(f"{self.spec.key_prefix}sg_{character_id}_{group_name}_{suffix}").replace("-", "_")

    def get_group_binding(self, scene, character_id, group_name, suffix):
        return scene.get(self._sg_key(character_id, group_name, suffix), "")

    def set_group_binding(self, scene, character_id, group_name, suffix, value):
        scene[self._sg_key(character_id, group_name, suffix)] = value

    def _se_key(self, character_id, suffix):
        return f"{self.spec.key_prefix}se_{character_id}_{suffix}"

    def get_empty_binding(self, scene, character_id, suffix):
        return scene.get(self._se_key(character_id, suffix), "")

    def set_empty_binding(self, scene, character_id, suffix, value):
        scene[self._se_key(character_id, suffix)] = value

    @property
    def simplified_key(self):
        return f"{self.spec.key_prefix}_use_simplified"

    def use_simplified(self, scene):
        return self.spec.has_simplified and scene.get(self.simplified_key, self.spec.simplified_default)

    def unlocked(self, scene):
        settings = getattr(scene, "mhw_suite_settings", None)
        return bool(self.spec.unlock_setting and getattr(settings, self.spec.unlock_setting, False))

    # ── resolution (shared by export, check and auto-fix) ───────────────────

    def resolve_mesh_mdf2(self, scene, character_id, group, entry, use_simplified):
        """``(mesh_col_name, mdf2_col_name)`` this entry currently resolves to
        under the given mode -- "" for a slot with nothing bound (disabled, or
        simplified mode has nothing picked yet). The single place that decides
        "what collection backs this entry's mesh/mdf2 right now", read by both
        the real export loop and the pre-export check, so a future change to
        the mode-resolution rules can't make them disagree.

        sfur/chain2/clsp and the "empty"-scheme blank-copy path are left to the
        export loop: none of them are part of what pre_export_check inspects, and
        a blank copy has no Blender data behind it for either caller to read.
        """
        if use_simplified:
            group_name = group["name"]
            simp = entry.get("simplified", "user")
            if simp == "user":
                return (self.get_group_binding(scene, character_id, group_name, "mesh"),
                        self.get_group_binding(scene, character_id, group_name, "mdf2"))
            elif simp == "empty":
                return (self.get_empty_binding(scene, character_id, "mesh"),
                        self.get_empty_binding(scene, character_id, "mdf2"))
            return "", ""  # "skip", or any future unknown value

        entry_id = entry["id"]
        default = entry_default_enabled(group, entry)
        mesh_col = (self.get_binding(scene, character_id, entry_id, "mesh")
                    if self.get_enabled(scene, character_id, entry_id, "mesh", default) else "")
        mdf2_col = (self.get_binding(scene, character_id, entry_id, "mdf2")
                    if self.get_enabled(scene, character_id, entry_id, "mdf2", default) else "")
        return mesh_col, mdf2_col

    def bound_pairs(self, scene, scheme, use_simplified):
        """``[(group name, mdf_col, mesh_col)]`` for every distinct mesh / mdf2
        pair this batch exports -- what auto-fix runs over.  Wider than the check's
        pairs: an entry with only a mesh bound still gets its weights cleaned."""
        character_id = scheme["character_id"]
        out, seen = [], set()
        for group in scheme.get("groups", []):
            for entry in group["entries"]:
                mesh_name, mdf_name = self.resolve_mesh_mdf2(scene, character_id, group, entry, use_simplified)
                mesh = bpy.data.collections.get(mesh_name) if mesh_name else None
                mdf = bpy.data.collections.get(mdf_name) if mdf_name else None
                key = (mdf.name if mdf else None, mesh.name if mesh else None)
                if (mdf is None and mesh is None) or key in seen:
                    continue
                seen.add(key)
                out.append((group["name"], mdf, mesh))
        return out

    def gather_check_pairs(self, scene, character_id, scheme, use_simplified):
        """``[(label, mdf_col, mesh_col), ...]`` for whatever this batch would
        actually export.  Simplified mode checks once per group (the group-level
        binding covers every "user" entry in it together); normal mode checks
        once per entry."""
        pairs = []
        for group in scheme["groups"]:
            group_name = group["name"]
            if use_simplified:
                user_entries = [e for e in group["entries"] if e.get("simplified") == "user"]
                if not user_entries or not any(e.get("mdf2") for e in user_entries):
                    continue
                mesh_name, mdf_name = self.resolve_mesh_mdf2(
                    scene, character_id, group, {"simplified": "user"}, True)
                mdf_col = bpy.data.collections.get(mdf_name) if mdf_name else None
                if mdf_col is None:
                    continue
                mesh_col = bpy.data.collections.get(mesh_name) if mesh_name else None
                pairs.append((group_name, mdf_col, mesh_col))
            else:
                for entry in group["entries"]:
                    if not entry.get("mdf2"):
                        continue
                    mesh_name, mdf_name = self.resolve_mesh_mdf2(scene, character_id, group, entry, False)
                    mdf_col = bpy.data.collections.get(mdf_name) if mdf_name else None
                    if mdf_col is None:
                        continue
                    mesh_col = bpy.data.collections.get(mesh_name) if mesh_name else None
                    pairs.append((f"{group_name} / {entry['id']}", mdf_col, mesh_col))
        return pairs

    # ── the run ─────────────────────────────────────────────────────────────

    def run(self, op, context):
        """The batch export operator's body; *op* is the operator (for report)."""
        from . import export_autofix
        spec = self.spec
        scene = context.scene
        settings = scene.mhw_suite_settings

        if not re_mesh_op_available('exportfile'):
            op.report({'ERROR'}, "RE Mesh Editor not installed")
            return {'CANCELLED'}

        natives_root = mod_root.read(scene, spec.natives_root_key)
        if not natives_root or not os.path.isdir(natives_root):
            op.report({'ERROR'}, "Set natives root directory first")
            return {'CANCELLED'}

        scheme_file = getattr(settings, spec.scheme_setting)
        if not scheme_file or scheme_file == 'NONE':
            op.report({'ERROR'}, "No export scheme selected")
            return {'CANCELLED'}

        scheme = self.load_scheme(scheme_file)
        if not scheme:
            op.report({'ERROR'}, f"Failed to load: {scheme_file}")
            return {'CANCELLED'}

        mdf_panel = getattr(scene, "re_mdf_toolpanel", None)
        prev_game = getattr(mdf_panel, "activeGame", None) if mdf_panel is not None else None
        if spec.mdf_active_game and mdf_panel is not None:
            mdf_panel.activeGame = spec.mdf_active_game
        try:
            if spec.autofix_game is None:
                return self._export_with_shapekeys(op, context, scene, settings, natives_root,
                                                   scheme, scheme_file)
            # Auto-fix only after every check above has passed: an export that
            # cancels must not leave its fixes behind. Persistent fixes first (one
            # undo step), then the temporary ones wrap the export itself and come
            # off again even if it raises.
            pairs = self.bound_pairs(scene, scheme, self.use_simplified(scene))
            if spec.check_game is not None and not op.from_dialog:
                from . import pre_export_check_ops as pec
                pec.check_for_script(op, context, spec.check_game, pairs, natives_root)
            ids = export_autofix.enabled_items(context, spec.autofix_game)
            done = export_autofix.apply(context, spec.autofix_game, pairs, ids)
            with export_autofix.temporary(context, spec.autofix_game, pairs, ids) as tmp:
                result = self._export_with_shapekeys(op, context, scene, settings, natives_root,
                                                     scheme, scheme_file)
            fixed = {k: v for k, v in list(done.items()) + list(tmp.items()) if v}
            if fixed:
                print(f"[{spec.code}] auto-fix: " + ", ".join(f"{k}={v}" for k, v in fixed.items()))
                op.report({'INFO'}, T("core.pre_export_check_ops.autofix_done").format(
                    n=sum(fixed.values())))
            return result
        finally:
            if spec.mdf_active_game and mdf_panel is not None and prev_game is not None:
                mdf_panel.activeGame = prev_game

    def _export_with_shapekeys(self, op, context, scene, settings, natives_root, scheme, scheme_file):
        """_export under this game's shape-key settings, then the SKS preset.
        A game shapekey_export does not know (DMC5) exports without either;
        with the spec's triangulate toggle on, the bound head meshes are
        triangulated around all of it."""
        game = self.spec.code
        meshes = [mesh for _label, _mdf, mesh in
                  self.bound_pairs(scene, scheme, self.use_simplified(scene)) if mesh is not None]
        tri = self.spec.triangulate_setting
        if tri and getattr(settings, tri, False):
            from .export_prep import triangulated_for_export
            objects = {obj for collection in meshes for obj in collection.all_objects}
            with triangulated_for_export(objects, self.spec.triangulate_game) as touched:
                if touched:
                    print(f"[{game}] triangulating {len(touched)} face mesh(es) for export")
                return self._export_shapekey_session(op, context, scene, settings, natives_root,
                                                     scheme, scheme_file, meshes)
        return self._export_shapekey_session(op, context, scene, settings, natives_root,
                                             scheme, scheme_file, meshes)

    def _export_shapekey_session(self, op, context, scene, settings, natives_root, scheme,
                                 scheme_file, meshes):
        game = self.spec.code
        if game not in shapekey_export.GAMES:
            return self._export(op, context, scene, settings, natives_root, scheme)
        with shapekey_export.session(context, game, meshes, natives_root) as sk:
            result = self._export(op, context, scene, settings, natives_root, scheme)
            model = shapekey_export.GAMES[game].get("model")
            if model:
                paths, msg = shapekey_export.write_presets(
                    sk, natives_root, model, model, os.path.splitext(scheme_file)[0],
                    target_part=self.sks_face_part(scene, scheme, self.use_simplified(scene)))
                if msg:
                    op.report({'INFO'}, T(msg).format(n=len(paths)))
        return result

    def sks_face_part(self, scene, scheme, use_simplified):
        """The SKS part the sculpt preset targets: of the slots in
        ``spec.sks_parts``, the one whose exported meshes carry the most shape
        keys, the earlier slot on a tie; None when none has any.  It is what SKS's
        own save writes for the player (API.lua primary_part: the part with the
        most channels), so exported and in-game presets look the same.  Only
        actor instances compare a preset's target with the part (ActorInstances.lua),
        and only games whose adapter has additional_faces run them; elsewhere the
        target is metadata."""
        best, best_n = None, 0
        for slot in self.spec.sks_parts:
            names = set()
            for group in scheme.get("groups", []):
                if group["name"].split()[-1:] != [slot]:
                    continue
                for entry in group["entries"]:
                    mesh_name, _mdf = self.resolve_mesh_mdf2(
                        scene, scheme["character_id"], group, entry, use_simplified)
                    col = bpy.data.collections.get(mesh_name) if mesh_name else None
                    if col is not None:
                        names.update(shapekey_export.part_names(col))
            if len(names) > best_n:
                best, best_n = slot, len(names)
        return best

    def export_scheme_fbxskel(self, op, context, scene, settings, natives_root, scheme, run):
        """The scheme-level fbxskel: the bound armature, or -- with a native
        skeleton for it -- the vanilla skeleton aligned to that armature."""
        spec = self.spec
        tag = f"[{spec.code}]"
        character_id = scheme["character_id"]
        # --- FBXSKEL ---
        fbxskel_path = scheme.get("fbxskel", "")
        if fbxskel_path:
            fbx_enabled = self.get_enabled(scene, character_id, "_fbxskel", "fbxskel")
            fbx_arm = self.get_binding(scene, character_id, "_fbxskel", "fbxskel")
            if fbx_enabled and not fbx_arm:
                port_arm = self.port_armature(scene, scheme, character_id)
                if port_arm is not None:
                    fbx_arm = port_arm.name
                    print(f"{tag} FBXSKEL: unbound, using the ported body's armature {fbx_arm}")
            if fbx_enabled and fbx_arm:
                full = os.path.join(natives_root, "natives", spec.fbxskel_base.replace("/", os.sep),
                                    fbxskel_path.replace("/", os.sep))
                native_path = self.native_skeleton_for(fbxskel_path)
                if native_path and os.path.isfile(native_path):
                    user_arm_obj = bpy.data.objects.get(fbx_arm)
                    if user_arm_obj is None or user_arm_obj.type != 'ARMATURE':
                        print(f"{tag} SKIP FBXSKEL: armature '{fbx_arm}' not found")
                        run.count("skip")
                    else:
                        prev_active = context.view_layer.objects.active
                        prev_sel = [o for o in context.selected_objects]
                        for o in prev_sel:
                            o.select_set(False)
                        native_copy = source_copy = None
                        try:
                            bpy.ops.re_fbxskel.importfile(filepath=native_path)
                            native_copy = context.view_layer.objects.active
                            if native_copy is None or native_copy.type != 'ARMATURE':
                                raise RuntimeError(f"导入原生骨架失败: {native_path}")
                            native_copy.select_set(False)
                            # RE Mesh Editor 的 Dimcirui 分支导入 RE9 骨架时默认换轴（每根骨存
                            # 自己的 C，导出时乘回）。原生骨架和用户骨架各自换没换轴不一定一致，
                            # 而且 C 由各自的静止姿态算出：直接照抄朝向会把用户的朝向配上原生
                            # 骨架的 C。所以两边都先回到文件轴向再对齐，结果与换轴之前一致（实测 0°）。
                            from .mesh_port_ops import file_axes_copy, revert_reme_axes
                            if native_copy.data.get("REMeshBoneAxes") == "RE9":
                                revert_reme_axes(native_copy)
                            source_copy = file_axes_copy(user_arm_obj)
                            # 仅对齐位置/朝向，不生成假骨骼——把原生骨架（含仅存在于原生骨架
                            # 中的骨骼）整体对齐到用户绑定的骨架比例上，再导出对齐后的副本
                            src = source_copy or user_arm_obj
                            before = {b.name: b.matrix_local.copy() for b in native_copy.data.bones}
                            align_armatures_by_name(src, native_copy, mode='FULL')
                            # 原生骨架独有的骨（RE9 的 L_Wep/R_Wep、ToesEnd）保持它对父骨的原生
                            # 相对变换：对齐只带着它平移，父骨一转（A-Pose 原生骨架对到 T-Pose
                            # 身体上）它就对父骨歪了，武器挂点实测偏 66°。
                            keep_unmatched_relative(
                                native_copy, {b.name for b in src.data.bones}, before)
                            print(f"{tag} FBXSKEL (对齐原生骨架): {fbx_arm} -> {os.path.basename(full)}")
                            do_export_fbxskel(full, native_copy.name)
                            run.count("export")
                        except Exception as err:
                            print(f"{tag} FAILED FBXSKEL (对齐原生骨架): {err}")
                            run.count("fail")
                        finally:
                            if native_copy is not None and native_copy.name in bpy.data.objects:
                                bpy.data.objects.remove(native_copy, do_unlink=True)
                            if source_copy is not None:
                                data = source_copy.data
                                bpy.data.objects.remove(source_copy, do_unlink=True)
                                bpy.data.armatures.remove(data)
                            context.view_layer.objects.active = prev_active
                            for o in prev_sel:
                                if o.name in bpy.data.objects:
                                    o.select_set(True)
                else:
                    run.try_export(do_export_fbxskel, full, fbx_arm, "FBXSKEL")

    # ── dialog ──────────────────────────────────────────────────────────────

    def draw_scheme_fbxskel(self, layout, scene, settings, scheme, character_id):
        """The dialog's box for the scheme-level fbxskel."""
        OPS = self.ops
        fbxskel_path = scheme.get("fbxskel", "")
        if fbxskel_path:
            layout.separator()
            box = layout.box()
            row = box.row(align=True)
            fbx_en = self.get_enabled(scene, character_id, "_fbxskel", "fbxskel")
            op = row.operator(OPS.toggle_entry, text="",
                              icon='CHECKBOX_HLT' if fbx_en else 'CHECKBOX_DEHLT', emboss=False)
            op.character_id = character_id; op.entry_id = "_fbxskel"; op.suffix = "fbxskel"
            row.label(text="FBXSKEL", icon='ARMATURE_DATA')
            cur_arm = self.get_binding(scene, character_id, "_fbxskel", "fbxskel")
            op_p = row.operator(OPS.pick_armature, text=cur_arm if cur_arm else "Select armature...",
                                icon='DOWNARROW_HLT')
            op_p.character_id = character_id
            if not cur_arm:
                port_arm = self.port_armature(scene, scheme, character_id)
                if port_arm is not None:
                    box.label(text=T("core.scheme_batch_export.port_armature_default").format(
                        name=port_arm.name), icon='INFO')

            native_path = self.native_skeleton_for(fbxskel_path)
            row2 = box.row(align=True)
            if native_path and os.path.isfile(native_path):
                row2.label(text=T("core.scheme_batch_export.will_align_native_skeleton").format(
                    name=os.path.basename(native_path)), icon='ARMATURE_DATA')
            else:
                row2.label(text=T("core.scheme_batch_export.native_skeleton_not_found"), icon='ERROR')

    def _export(self, op, context, scene, settings, natives_root, scheme):
        spec = self.spec
        tag = f"[{spec.code}]"
        character_id = scheme["character_id"]
        base_path = scheme["base_path"].replace("\\", "/")
        use_simplified = self.use_simplified(scene)
        use_blank = getattr(settings, spec.blank_setting)

        export_count = 0
        fail_count = 0
        skip_count = 0

        # Cache for identical exports: (func_name, target) -> exported_filepath
        export_cache = {}

        def make_full(rel, bp_override=None):
            bp = (bp_override or base_path).replace("/", os.sep)
            return os.path.join(natives_root, "natives", bp, rel.replace("/", os.sep))

        def try_export(func, filepath, target, label):
            nonlocal export_count, fail_count, skip_count
            if not export_filter.allowed(filepath):
                print(f"{tag} {label}: not in this export, left as is")
                return
            if not target or target == "NONE":
                skip_count += 1
                return
            # Check target exists
            if func is do_export_fbxskel:
                if target not in bpy.data.objects or bpy.data.objects[target].type != 'ARMATURE':
                    print(f"{tag} SKIP {label}: armature '{target}' not found")
                    skip_count += 1
                    return
            else:
                if target not in bpy.data.collections:
                    print(f"{tag} SKIP {label}: collection '{target}' not found")
                    skip_count += 1
                    return

            cache_key = (func.__name__, target)
            if cache_key in export_cache:
                try:
                    source_filepath = export_cache[cache_key]
                    os.makedirs(os.path.dirname(filepath), exist_ok=True)
                    shutil.copy2(source_filepath, filepath)
                    print(f"{tag} {label}: {target} [CACHED] -> {os.path.basename(filepath)}")
                    export_count += 1
                except Exception as err:
                    print(f"{tag} FAILED {label} [CACHE COPY]: {err}")
                    fail_count += 1
                return

            try:
                print(f"{tag} {label}: {target} -> {os.path.basename(filepath)}")
                func(filepath, target)
                export_cache[cache_key] = filepath
                export_count += 1
            except Exception as err:
                print(f"{tag} FAILED {label}: {err}")
                fail_count += 1

        natives_dir = os.path.join(natives_root, "natives")

        def try_blank(filetype, filepath, label, filename=None):
            nonlocal export_count, skip_count
            if not export_filter.allowed(filetype):
                print(f"{tag} {label}: not in this export, left as is")
                return
            if filetype in spec.no_blank_types:
                print(f"{tag} {label}: not bound, left as is (no blank for {filetype})")
                skip_count += 1
                return
            if spec.blank_layout == "mirror":
                blank_src = self.mirrored_blank_path(
                    os.path.relpath(filepath, natives_dir).replace(os.sep, "/"))
            else:
                blank_src = self.blank_path(filetype, filename)
            if os.path.isfile(blank_src):
                os.makedirs(os.path.dirname(filepath), exist_ok=True)
                shutil.copy2(blank_src, filepath)
                print(f"{tag} {label}: BLANK -> {os.path.basename(filepath)}")
                export_count += 1
            else:
                print(f"{tag} SKIP blank (file not found): {blank_src}")
                skip_count += 1

        def count(kind):
            nonlocal export_count, fail_count, skip_count
            if kind == "export":
                export_count += 1
            elif kind == "fail":
                fail_count += 1
            else:
                skip_count += 1

        #: What export_scheme_fbxskel gets to write with.
        run = _Run(try_export=try_export, try_blank=try_blank, make_full=make_full, count=count)

        if not spec.scheme_fbxskel_last:
            if export_filter.allowed("skeleton"):
                self.export_scheme_fbxskel(op, context, scene, settings, natives_root, scheme, run)

        # --- Per entry ---
        for group in scheme["groups"]:
            group_name = group["name"]
            grp_bp = group.get("base_path")  # Optional per-group base_path override
            for entry in group["entries"]:
                entry_id = entry["id"]
                simp = entry.get("simplified", "user")
                # A part that must never be replaced by the blank opts out with
                # "no_blank": exported when bound, left untouched otherwise, in both
                # modes.  Onimusha's gauntlet (ch001_00_60) is one -- the user's
                # finding, 2026-10-14: blanking it does not work in game.
                entry_blank = use_blank and not entry.get("no_blank", False)
                # What an untouched toggle reads as; True unless the scheme says
                # otherwise.  Simplified mode has no toggles and ignores it.
                en_default = entry_default_enabled(group, entry)

                # gpuc: a cloth-sim cache with no Blender-side data, so the only
                # thing a mod can put there is the blank -- written whenever the
                # part's mesh is being replaced, since a vanilla cache built for
                # the vanilla mesh's vertices must not drive a different mesh.
                def blank_gpuc():
                    # A cloth bound per entry is exported in its place (below).
                    if (not use_simplified and optional_editors.available("gpuc")
                            and self.get_binding(scene, character_id, entry_id, "gpuc")
                            and self.get_enabled(scene, character_id, entry_id, "gpuc", en_default)):
                        return
                    for g in _as_list(entry["gpuc"]):
                        try_blank("gpuc", make_full(g, grp_bp), f"GPUC {entry_id}")

                if use_simplified:
                    # Determine mesh/mdf2 collection based on simplified rule
                    if simp == "skip":
                        continue
                    elif simp == "user":
                        mesh_col, mdf2_col = self.resolve_mesh_mdf2(scene, character_id, group, entry, use_simplified)
                    elif simp == "empty":
                        if entry_blank:
                            # Use built-in blank files directly for empty entries
                            if entry.get("mesh"):
                                try_blank("mesh", make_full(entry["mesh"], grp_bp), f"MESH {entry_id}",
                                      entry.get("blank_mesh"))
                            if entry.get("mdf2"):
                                for m in entry["mdf2"]:
                                    try_blank("mdf2", make_full(m, grp_bp), f"MDF2 {entry_id}")
                            if entry.get("sfur"):
                                try_blank("sfur", make_full(entry["sfur"], grp_bp), f"SFUR {entry_id}")
                            if entry.get("chain2"):
                                for c in _as_list(entry["chain2"]):
                                    try_blank("chain2", make_full(c, grp_bp), f"CHAIN2 {entry_id}")
                            if entry.get("chain"):
                                for c in _as_list(entry["chain"]):
                                    try_blank("chain", make_full(c, grp_bp), f"CHAIN {entry_id}")
                            if entry.get("gpuc"):
                                blank_gpuc()
                            continue
                        else:
                            mesh_col, mdf2_col = self.resolve_mesh_mdf2(scene, character_id, group, entry, use_simplified)
                    else:
                        continue

                    # sfur
                    sfur_col = ""
                    rule_sfur = entry.get("simplified_sfur", simp)
                    if rule_sfur == "user" and entry.get("sfur"):
                        sfur_col = self.get_group_binding(scene, character_id, group_name, "sfur")
                    elif rule_sfur == "empty" and entry.get("sfur"):
                        if entry_blank:
                            try_blank("sfur", make_full(entry["sfur"], grp_bp), f"SFUR {entry_id}")
                        else:
                            sfur_col = self.get_empty_binding(scene, character_id, "sfur")

                    # chain2
                    rule_chain2 = entry.get("simplified_chain2", simp)
                    if rule_chain2 == "user" and entry.get("chain2"):
                        chain2_col = self.get_group_binding(scene, character_id, group_name, "chain2")
                        if chain2_col:
                            for c in _as_list(entry["chain2"]):
                                try_export(do_export_chain2, make_full(c, grp_bp), chain2_col, f"CHAIN2 {entry_id}")
                        elif entry_blank and "chain2" not in spec.no_blank_types:
                            for c in _as_list(entry["chain2"]):
                                try_blank("chain2", make_full(c, grp_bp), f"CHAIN2 {entry_id}")
                    elif rule_chain2 == "empty" and entry.get("chain2"):
                        if entry_blank:
                            for c in _as_list(entry["chain2"]):
                                try_blank("chain2", make_full(c, grp_bp), f"CHAIN2 {entry_id}")
                        else:
                            chain2_col = self.get_empty_binding(scene, character_id, "chain2")
                            if chain2_col:
                                for c in _as_list(entry["chain2"]):
                                    try_export(do_export_chain2, make_full(c, grp_bp), chain2_col, f"CHAIN2 {entry_id}")

                    # clsp
                    rule_clsp = entry.get("simplified_clsp", simp)
                    if rule_clsp == "user" and entry.get("clsp"):
                        clsp_col = self.get_group_binding(scene, character_id, group_name, "clsp")
                        if clsp_col:
                            for c in _as_list(entry["clsp"]):
                                try_export(do_export_clsp, make_full(c, grp_bp), clsp_col, f"CLSP {entry_id}")
                        elif entry_blank and "clsp" not in spec.no_blank_types:
                            for c in _as_list(entry["clsp"]):
                                try_blank("clsp", make_full(c, grp_bp), f"CLSP {entry_id}")
                    elif rule_clsp == "empty" and entry.get("clsp"):
                        if entry_blank:
                            for c in _as_list(entry["clsp"]):
                                try_blank("clsp", make_full(c, grp_bp), f"CLSP {entry_id}")
                        else:
                            clsp_col = self.get_empty_binding(scene, character_id, "clsp")
                            if clsp_col:
                                for c in _as_list(entry["clsp"]):
                                    try_export(do_export_clsp, make_full(c, grp_bp), clsp_col, f"CLSP {entry_id}")

                    # chain (.chain): the same rules, under "simplified_chain"
                    rule_chain = entry.get("simplified_chain", simp)
                    if rule_chain == "user" and entry.get("chain"):
                        chain_col = self.get_group_binding(scene, character_id, group_name, "chain")
                        if chain_col:
                            for c in _as_list(entry["chain"]):
                                try_export(do_export_chain, make_full(c, grp_bp), chain_col, f"CHAIN {entry_id}")
                        elif entry_blank and "chain" not in spec.no_blank_types:
                            for c in _as_list(entry["chain"]):
                                try_blank("chain", make_full(c, grp_bp), f"CHAIN {entry_id}")
                    elif rule_chain == "empty" and entry.get("chain"):
                        if entry_blank:
                            for c in _as_list(entry["chain"]):
                                try_blank("chain", make_full(c, grp_bp), f"CHAIN {entry_id}")
                        else:
                            chain_col = self.get_empty_binding(scene, character_id, "chain")
                            if chain_col:
                                for c in _as_list(entry["chain"]):
                                    try_export(do_export_chain, make_full(c, grp_bp), chain_col, f"CHAIN {entry_id}")

                    # Export mesh
                    if entry.get("mesh"):
                        if mesh_col:
                            try_export(do_export_mesh, make_full(entry["mesh"], grp_bp), mesh_col, f"MESH {entry_id}")
                            if entry.get("gpuc"):
                                blank_gpuc()
                        elif entry_blank:
                            try_blank("mesh", make_full(entry["mesh"], grp_bp), f"MESH {entry_id}",
                                      entry.get("blank_mesh"))
                            if entry.get("gpuc"):
                                blank_gpuc()

                    # Export mdf2s
                    if entry.get("mdf2"):
                        if mdf2_col:
                            for m in entry["mdf2"]:
                                try_export(do_export_mdf2, make_full(m, grp_bp), mdf2_col, f"MDF2 {entry_id}")
                        elif entry_blank:
                            for m in entry["mdf2"]:
                                try_blank("mdf2", make_full(m, grp_bp), f"MDF2 {entry_id}")

                    # Export sfur (collection-bound; blank case handled above)
                    if entry.get("sfur") and sfur_col:
                        try_export(do_export_sfur, make_full(entry["sfur"], grp_bp), sfur_col, f"SFUR {entry_id}")

                else:
                    # Normal mode: use per-entry bindings
                    mesh_col, mdf2_col = self.resolve_mesh_mdf2(scene, character_id, group, entry, use_simplified)

                    mesh_en = self.get_enabled(scene, character_id, entry_id, "mesh", en_default)
                    if entry.get("mesh"):
                        if mesh_en and mesh_col:
                            try_export(do_export_mesh, make_full(entry["mesh"], grp_bp), mesh_col, f"MESH {entry_id}")
                            if entry.get("gpuc"):
                                blank_gpuc()
                        elif mesh_en and entry_blank:
                            try_blank("mesh", make_full(entry["mesh"], grp_bp), f"MESH {entry_id}",
                                      entry.get("blank_mesh"))
                            if entry.get("gpuc"):
                                blank_gpuc()

                    mdf2_en = self.get_enabled(scene, character_id, entry_id, "mdf2", en_default)
                    if entry.get("mdf2"):
                        if mdf2_en and mdf2_col:
                            for m in entry["mdf2"]:
                                try_export(do_export_mdf2, make_full(m, grp_bp), mdf2_col, f"MDF2 {entry_id}")
                        elif mdf2_en and entry_blank:
                            for m in entry["mdf2"]:
                                try_blank("mdf2", make_full(m, grp_bp), f"MDF2 {entry_id}")

                    sfur_en = self.get_enabled(scene, character_id, entry_id, "sfur", en_default)
                    sfur_col = self.get_binding(scene, character_id, entry_id, "sfur")
                    if entry.get("sfur"):
                        if sfur_en and sfur_col:
                            try_export(do_export_sfur, make_full(entry["sfur"], grp_bp), sfur_col, f"SFUR {entry_id}")
                        elif sfur_en and entry_blank:
                            try_blank("sfur", make_full(entry["sfur"], grp_bp), f"SFUR {entry_id}")

                    chain2_en = self.get_enabled(scene, character_id, entry_id, "chain2", en_default)
                    chain2_col = self.get_binding(scene, character_id, entry_id, "chain2")
                    if entry.get("chain2"):
                        if chain2_en and chain2_col:
                            for c in _as_list(entry["chain2"]):
                                try_export(do_export_chain2, make_full(c, grp_bp), chain2_col, f"CHAIN2 {entry_id}")
                        elif chain2_en and entry_blank:
                            for c in _as_list(entry["chain2"]):
                                try_blank("chain2", make_full(c, grp_bp), f"CHAIN2 {entry_id}")

                    clsp_en = self.get_enabled(scene, character_id, entry_id, "clsp", en_default)
                    clsp_col = self.get_binding(scene, character_id, entry_id, "clsp")
                    if entry.get("clsp"):
                        if clsp_en and clsp_col:
                            for c in _as_list(entry["clsp"]):
                                try_export(do_export_clsp, make_full(c, grp_bp), clsp_col, f"CLSP {entry_id}")
                        elif clsp_en and entry_blank:
                            for c in _as_list(entry["clsp"]):
                                try_blank("clsp", make_full(c, grp_bp), f"CLSP {entry_id}")

                    # .chain -- one file or a list (DMC5's shinmajin wings ship two)
                    chain_en = self.get_enabled(scene, character_id, entry_id, "chain", en_default)
                    chain_col = self.get_binding(scene, character_id, entry_id, "chain")
                    if entry.get("chain"):
                        if chain_en and chain_col:
                            for c in _as_list(entry["chain"]):
                                try_export(do_export_chain, make_full(c, grp_bp), chain_col, f"CHAIN {entry_id}")
                        elif chain_en and entry_blank:
                            for c in _as_list(entry["chain"]):
                                try_blank("chain", make_full(c, grp_bp), f"CHAIN {entry_id}")

                    # A part's own fbxskel (DMC5: body and head each ship one),
                    # from the armature bound to that entry -- a copy without the
                    # physics bones, typically.  Written only when bound; it has no
                    # toggle and no blank, as in DMC5's exporter.
                    if entry.get("fbxskel"):
                        fbx_arm = self.get_binding(scene, character_id, entry_id, "fbxskel")
                        if fbx_arm:
                            try_export(do_export_fbxskel, make_full(entry["fbxskel"], grp_bp), fbx_arm,
                                       f"FBXSKEL {os.path.basename(entry['fbxskel'])}")

                    # jcns / gpuc the vanilla part ships, while their editor is
                    # installed.  Per entry only: each file belongs to one part.
                    # An unbound one is left alone (a vanilla gpuc is blanked
                    # with the mesh, above).
                    for slot, path in optional_editors.entry_slots(spec.scheme_dir, entry.get("mesh")):
                        col = self.get_binding(scene, character_id, entry_id, slot)
                        if col and self.get_enabled(scene, character_id, entry_id, slot, en_default):
                            try_export(optional_editors.EXPORTERS[optional_editors.slot_type(slot)],
                                       os.path.join(natives_root, "natives", path.replace("/", os.sep)),
                                       col, f"{optional_editors.slot_label(slot)} {entry_id}")

                    # "Ignore Slot Limits": the slots the vanilla part lacks.
                    if self.unlocked(scene):
                        for slot, rel in unlocked_slots(spec.scheme_dir, entry, spec.unlock_exts):
                            col = self.get_binding(scene, character_id, entry_id, slot)
                            if col and self.get_enabled(scene, character_id, entry_id, slot, en_default):
                                func = PHYSICS_EXPORTERS.get(slot) or optional_editors.EXPORTERS[slot]
                                try_export(func, make_full(rel, grp_bp), col,
                                           f"{optional_editors.slot_label(slot)} {entry_id}")

        if spec.scheme_fbxskel_last:
            if export_filter.allowed("skeleton"):
                self.export_scheme_fbxskel(op, context, scene, settings, natives_root, scheme, run)

        from . import export_filter as _ef
        _ef.note_failures(fail_count)
        if fail_count > 0:
            op.report({'WARNING'}, T("core.export.done_with_fail").format(
                exported=export_count, failed=fail_count, skipped=skip_count))
        else:
            op.report({'INFO'}, T("core.export.done").format(
                exported=export_count, skipped=skip_count))
        return {'FINISHED'}


# ============================================================
# UI
# ============================================================

EXPORTER_WINDOW_WIDTH = 600

#: EnumProperty items must outlive the callback -- the same rule
#: SchemeExporter.__init__ follows with its per-game _scheme_cache.  The schemes
#: dropdown has one, but the Collection and Armature pickers below were still
#: rebuilding their list on every access.  Blender keeps no reference to a
#: callback's item strings, so such a list can be collected mid-draw: the labels
#: come out garbled, and a non-ASCII identifier read back in execute() raises
#: UnicodeDecodeError (an ASCII name happens to survive, being valid UTF-8
#: either way).  Same guard core/pre_export_check_ops.py and mdf_port_ops use.
_enum_cache = {}


def _cached(key, items):
    cache = _enum_cache.setdefault(key, [])
    cache.clear()
    cache.extend(items)
    return cache


def _get_filtered_collections(suffix):
    result = []
    type_map = {"mesh": "RE_MESH_COLLECTION", "mdf2": "RE_MDF_COLLECTION", "sfur": "RE_SFUR_COLLECTION", "chain2": "RE_CHAIN_COLLECTION",
                "chain": "RE_CHAIN_COLLECTION",
                **{ft: optional_editors.collection_type(ft) for ft in optional_editors.EDITORS}}
    name_sfx_map = {"mesh": ".mesh", "mdf2": ".mdf2", "sfur": ".sfur", "chain2": ".chain", "clsp": ".clsp",
                    "chain": ".chain", "jcns": ".jcns", "gpuc": ".gpuc"}
    target_type = type_map.get(suffix, "")
    name_sfx = name_sfx_map.get(suffix, "")
    for c in bpy.data.collections:
        col_type = c.get("~TYPE", "")
        # Match by type
        if target_type and col_type == target_type:
            icon = f"COLLECTION_{c.color_tag}" if c.color_tag != "NONE" else "OUTLINER_COLLECTION"
            result.append((c.name, c.name, "", icon, len(result)))
            continue
        # Match by extension
        if name_sfx and (c.name.endswith(name_sfx) or f"{name_sfx}." in c.name):
            result.append((c.name, c.name, "", "OUTLINER_COLLECTION", len(result)))
    if not result:
        result.append(("NONE", "No matching collections", "", "ERROR", 0))
    return _cached(f"scheme_collection_{suffix}", result)


def _get_armatures():
    result = []
    for obj in bpy.data.objects:
        if obj.type == 'ARMATURE':
            result.append((obj.name, obj.name, "", 'ARMATURE_DATA', len(result)))
    if not result:
        result.append(("NONE", "No armatures", "", "ERROR", 0))
    return _cached("scheme_armature", result)


def group_supported_slots(scheme, group_name):
    """Which slots a group actually shows a picker for, mirroring
    _draw_group_detail_simplified's own gating -- needed again by paste, so it
    can skip a slot the target group has no picker for at all."""
    group = next((g for g in scheme["groups"] if g["name"] == group_name), None) if scheme else None
    if group is None:
        return {}
    entries = group["entries"]
    if not any(e.get("simplified") == "user" for e in entries):
        return {}
    return {
        "mesh": True,
        "mdf2": True,
        "sfur": any(e.get("sfur") and e.get("simplified_sfur", e.get("simplified", "user")) != "skip"
                   for e in entries),
        "chain2": any(e.get("chain2") and e.get("simplified_chain2", e.get("simplified", "user")) != "skip"
                     for e in entries),
        "clsp": any(e.get("clsp") and e.get("simplified_clsp", e.get("simplified", "user")) != "skip"
                   for e in entries),
        "chain": any(e.get("chain") and e.get("simplified_chain", e.get("simplified", "user")) != "skip"
                    for e in entries),
    }


def _mark_group_issues(groups, report):
    """Set ``has_issues`` on each group list item whose pair label carries an
    error in the report -- either the bare group name (simplified) or
    ``"<group> / <entry>"`` (normal)."""
    from . import pre_export_check_ops as pec
    parts = pec.pr.parts_with_errors(report)
    for item in groups:
        prefix_entry = item.group_name + " / "
        item.has_issues = any(p == item.group_name or p.startswith(prefix_entry)
                              for p in parts)


#: Per-session clipboard for copy/paste of a group's bindings.  Module-level, not
#: Scene data -- it is per-session clipboard state, not part of the .blend.  Shared
#: across games on purpose: nothing can paste across games anyway, since a paste
#: only applies slots the target group has and both sides name the same collections.
_group_clipboard = {}


class _Ops:
    """bl_idnames for one game, so draw code reads ``OPS.pick_binding``."""

    NAMES = ("batch_export", "batch_export_dialog", "toggle_entry", "toggle_simplified",
             "pick_binding", "pick_armature", "clear_sg", "clear_se",
             "copy_group_bindings", "paste_group_bindings", "clear_normal_binding",
             "clear_all_bindings", "set_natives_root")

    def __init__(self, prefix, overrides=None):
        overrides = overrides or {}
        for name in self.NAMES:
            setattr(self, name, overrides.get(name, f"{prefix}.{name}"))


def build_classes(exp):
    """The operator, property-group and UI-list classes for *exp*'s game."""
    spec = exp.spec
    P = spec.op_prefix.upper()
    OPS = exp.ops

    class BatchExport(bpy.types.Operator):
        bl_idname = OPS.batch_export
        bl_label = f"{spec.code} Batch Export"
        bl_options = {'REGISTER'}
        from_dialog: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

        def execute(self, context):
            show_console = console_export.get_preferences(context).show_console_on_batch_export
            with console_export.kept_open_for_export(show_console):
                return exp.run(self, context)

    class ToggleEntry(bpy.types.Operator):
        bl_idname = OPS.toggle_entry
        bl_label = "Toggle"
        bl_options = {'INTERNAL'}
        character_id: StringProperty()
        entry_id: StringProperty()
        suffix: StringProperty()
        #: What the untouched slot reads as (entry_default_enabled).  It must be
        #: the default the checkbox was drawn with, or the first click on a slot a
        #: scheme ships unticked reads True, writes False and seems to do nothing.
        default_enabled: BoolProperty(default=True)

        def execute(self, context):
            current = exp.get_enabled(context.scene, self.character_id, self.entry_id, self.suffix,
                                      self.default_enabled)
            exp.set_enabled(context.scene, self.character_id, self.entry_id, self.suffix, not current)
            return {'FINISHED'}

    class ToggleSimplified(bpy.types.Operator):
        bl_idname = OPS.toggle_simplified
        bl_label = "Toggle Simplified"
        bl_options = {'INTERNAL'}

        def execute(self, context):
            context.scene[exp.simplified_key] = not exp.use_simplified(context.scene)
            return {'FINISHED'}

    # One operator for 5 slots x 3 scopes; the scope/slot pair arrives as
    # operator properties.  'EMPTY' has no call site -- the per-entry "empty"
    # bindings are only ever cleared, never picked -- but the capability exists.
    class PickBinding(bpy.types.Operator):
        bl_idname = OPS.pick_binding
        bl_label = "Pick Collection"
        bl_options = {'INTERNAL'}
        bl_property = "collection_name"

        #: 'ENTRY' | 'GROUP' | 'EMPTY'. A plain string, not an enum, because
        #: bl_property already designates collection_name as the searched enum.
        scope: StringProperty(default="ENTRY")
        slot: StringProperty()
        character_id: StringProperty()
        entry_id: StringProperty()
        group_name: StringProperty()
        collection_name: bpy.props.EnumProperty(
            name="Collection",
            items=lambda self, ctx: _get_filtered_collections(optional_editors.slot_type(self.slot))
        )

        def invoke(self, context, event):
            context.window_manager.invoke_search_popup(self)
            return {'RUNNING_MODAL'}

        def execute(self, context):
            if self.collection_name != "NONE":
                scene = context.scene
                if self.scope == "GROUP":
                    exp.set_group_binding(scene, self.character_id, self.group_name, self.slot,
                                          self.collection_name)
                elif self.scope == "EMPTY":
                    exp.set_empty_binding(scene, self.character_id, self.slot, self.collection_name)
                elif self.scope == "ENTRY":
                    exp.set_binding(scene, self.character_id, self.entry_id, self.slot,
                                    self.collection_name)
                else:
                    # Silently doing nothing is how a typo'd scope would hide.
                    self.report({'ERROR'}, f"unknown pick scope {self.scope!r}")
                    return {'CANCELLED'}
            return {'FINISHED'}

    class PickArmature(bpy.types.Operator):
        bl_idname = OPS.pick_armature
        bl_label = "Pick Armature"
        bl_options = {'INTERNAL'}
        bl_property = "armature_name"
        character_id: StringProperty()
        #: "_fbxskel" is the scheme's own fbxskel; an entry id, that part's.
        entry_id: StringProperty(default="_fbxskel")
        armature_name: bpy.props.EnumProperty(name="Armature",
                                              items=lambda self, ctx: _get_armatures())

        def invoke(self, context, event):
            context.window_manager.invoke_search_popup(self)
            return {'RUNNING_MODAL'}

        def execute(self, context):
            if self.armature_name != "NONE":
                exp.set_binding(context.scene, self.character_id, self.entry_id or "_fbxskel",
                                "fbxskel", self.armature_name)
            return {'FINISHED'}

    class ClearSimplifiedGroup(bpy.types.Operator):
        bl_idname = OPS.clear_sg
        bl_label = "Clear Group Binding"
        bl_options = {'INTERNAL'}
        character_id: StringProperty()
        group_name: StringProperty()
        suffix: StringProperty()

        def execute(self, context):
            exp.set_group_binding(context.scene, self.character_id, self.group_name, self.suffix, "")
            return {'FINISHED'}

    class ClearSimplifiedEmpty(bpy.types.Operator):
        bl_idname = OPS.clear_se
        bl_label = "Clear Empty Binding"
        bl_options = {'INTERNAL'}
        character_id: StringProperty()
        suffix: StringProperty()

        def execute(self, context):
            exp.set_empty_binding(context.scene, self.character_id, self.suffix, "")
            return {'FINISHED'}

    class CopyGroupBindings(bpy.types.Operator):
        bl_idname = OPS.copy_group_bindings
        bl_label = "Copy Group Bindings"
        bl_options = {'INTERNAL'}
        character_id: StringProperty()
        group_name: StringProperty()

        @classmethod
        def description(cls, context, properties):
            return T("core.scheme_batch_export.copy_bindings_desc")

        def execute(self, context):
            global _group_clipboard
            scene = context.scene
            clip = {}
            for slot in spec.slots:
                cur = exp.get_group_binding(scene, self.character_id, self.group_name, slot)
                if cur:
                    clip[slot] = cur
            _group_clipboard = clip
            if clip:
                self.report({'INFO'}, T("core.scheme_batch_export.copy_done").format(
                    n=len(clip), group=self.group_name))
            else:
                self.report({'WARNING'}, T("core.scheme_batch_export.copy_nothing").format(
                    group=self.group_name))
            return {'FINISHED'}

    class PasteGroupBindings(bpy.types.Operator):
        bl_idname = OPS.paste_group_bindings
        bl_label = "Paste Group Bindings"
        bl_options = {'INTERNAL', 'UNDO'}
        character_id: StringProperty()
        group_name: StringProperty()

        @classmethod
        def description(cls, context, properties):
            return T("core.scheme_batch_export.paste_bindings_desc")

        @classmethod
        def poll(cls, context):
            return poll_msg.require(cls, _group_clipboard, "core.poll.need_copied_bindings")

        def execute(self, context):
            scene = context.scene
            settings = scene.mhw_suite_settings
            scheme = exp.load_scheme(getattr(settings, spec.scheme_setting))
            supported = group_supported_slots(scheme, self.group_name)

            applied = 0
            for slot, value in _group_clipboard.items():
                if not supported.get(slot):
                    continue
                exp.set_group_binding(scene, self.character_id, self.group_name, slot, value)
                applied += 1

            if applied:
                self.report({'INFO'}, T("core.scheme_batch_export.paste_done").format(
                    n=applied, group=self.group_name))
            else:
                self.report({'WARNING'}, T("core.scheme_batch_export.paste_nothing").format(
                    group=self.group_name))
            return {'FINISHED'}

    class ClearNormalBinding(bpy.types.Operator):
        bl_idname = OPS.clear_normal_binding
        bl_label = "Clear"
        bl_options = {'INTERNAL'}
        character_id: StringProperty()
        entry_id: StringProperty()
        suffix: StringProperty()

        def execute(self, context):
            exp.set_binding(context.scene, self.character_id, self.entry_id, self.suffix, "")
            return {'FINISHED'}

    class ClearAllBindings(bpy.types.Operator):
        bl_idname = OPS.clear_all_bindings
        bl_label = "Clear All Currently Selected"
        bl_description = "Clear all mesh/mdf/sfur/chain2 bindings for this scheme"
        bl_options = {'REGISTER', 'UNDO'}
        scheme_file: StringProperty()

        def execute(self, context):
            scheme = exp.load_scheme(self.scheme_file)
            if not scheme:
                return {'CANCELLED'}
            char_id = scheme["character_id"]
            scene = context.scene
            exp.set_binding(scene, char_id, "_fbxskel", "fbxskel", "")
            for group in scheme["groups"]:
                for sfx in spec.slots:
                    exp.set_group_binding(scene, char_id, group["name"], sfx, "")
                for entry in group["entries"]:
                    for sfx in spec.slots:
                        exp.set_binding(scene, char_id, entry["id"], sfx, "")
                    if entry.get("fbxskel"):
                        exp.set_binding(scene, char_id, entry["id"], "fbxskel", "")
                    for sfx, _path in optional_editors.entry_slots(spec.scheme_dir, entry.get("mesh"),
                                                                   list(optional_editors.EDITORS)):
                        exp.set_binding(scene, char_id, entry["id"], sfx, "")
                    for sfx in spec.unlock_exts:
                        exp.set_binding(scene, char_id, entry["id"], sfx, "")
            for sfx in spec.slots:
                exp.set_empty_binding(scene, char_id, sfx, "")
            self.report({'INFO'}, "All bindings for this scheme cleared")
            return {'FINISHED'}

    # ── Group list -- left column of the master-detail layout ──────────────
    # Only the selected group's detail is drawn, so the popup's height is
    # bounded by its biggest single group instead of the whole scheme.

    class GroupListItem(bpy.types.PropertyGroup):
        group_name: StringProperty()
        entry_count: IntProperty()
        #: Set from the aggregated pre-export check right before this list draws,
        #: so a group with a problem is visible without opening the report.
        has_issues: BoolProperty()

    class UL_Groups(bpy.types.UIList):
        bl_idname = f"{P}_UL_Groups"

        def draw_item(self, context, layout, data, item, icon,
                      active_data, active_propname, index):
            layout.label(text=f"{item.group_name} ({item.entry_count})",
                         icon='ERROR' if item.has_issues else 'FILE_FOLDER')

    class BatchExportDialog(bpy.types.Operator):
        bl_idname = OPS.batch_export_dialog
        bl_label = spec.title
        bl_options = {'REGISTER'}

        groups: CollectionProperty(type=GroupListItem)
        group_index: IntProperty()
        export_anyway: BoolProperty(default=False, options={'SKIP_SAVE'})

        def invoke(self, context, event):
            self._ui_scale = ui_text_wrap.ui_scale(context)
            self._metrics = None   # measured on the first draw that wraps a note
            return context.window_manager.invoke_props_dialog(self, width=EXPORTER_WINDOW_WIDTH)

        def _note_metrics(self, context):
            if getattr(self, "_metrics", None) is None:
                self._metrics = ui_text_wrap.measure(context, getattr(self, "_ui_scale", 1.0))
            return self._metrics

        def _sync_groups(self, scheme, scheme_file):
            """Repopulate the group list only when the selected character scheme
            actually changed since the last draw -- rebuilding it every redraw
            would reset ``group_index`` on every unrelated property change."""
            if getattr(self, '_groups_scheme_file', None) == scheme_file:
                return
            self._groups_scheme_file = scheme_file
            self.groups.clear()
            for group in scheme["groups"]:
                item = self.groups.add()
                item.group_name = group["name"]
                item.entry_count = len(group["entries"])
            self.group_index = 0

        def draw(self, context):
            from . import export_autofix
            from . import pre_export_check_ops as pec
            layout = self.layout
            scene = context.scene
            settings = scene.mhw_suite_settings

            layout.prop(settings, spec.scheme_setting, text="Character")

            # Natives root
            natives_root = mod_root.read(scene, spec.natives_root_key)
            row = layout.row(align=True)
            row.operator(OPS.set_natives_root, text="Natives Root", icon='FILE_FOLDER')
            if natives_root:
                parts = natives_root.replace("\\", "/").rstrip("/").split("/")
                short = "/".join(parts[-3:]) if len(parts) > 3 else natives_root
                row.label(text=f".../{short}")
            else:
                row.label(text="Not set", icon='ERROR')

            scheme_file = getattr(settings, spec.scheme_setting)
            if not scheme_file or scheme_file == 'NONE':
                layout.label(text="Select a character scheme", icon='INFO')
                return
            scheme = exp.load_scheme(scheme_file)
            if not scheme:
                layout.label(text="Failed to load scheme", icon='ERROR')
                return

            draw_options = getattr(exp, "draw_scheme_options", None)
            if draw_options:
                draw_options(layout, scene, scheme)

            character_id = scheme["character_id"]
            use_simplified = exp.use_simplified(scene)
            self._sync_groups(scheme, scheme_file)

            # Simplified toggle
            if spec.has_simplified:
                layout.separator()
                row = layout.row()
                simp_icon = 'CHECKBOX_HLT' if use_simplified else 'CHECKBOX_DEHLT'
                row.operator(OPS.toggle_simplified, text="", icon=simp_icon, emboss=False)
                row.label(text="Use Simplified Export", icon='SORTBYEXT')

            exp.draw_scheme_fbxskel(layout, scene, settings, scheme, character_id)

            layout.separator()
            row = layout.row()
            op_c = row.operator(OPS.clear_all_bindings, text="Clear All Selected", icon='TRASH')
            op_c.scheme_file = scheme_file

            layout.prop(settings, spec.blank_setting, text=T("ui.prop.use_blank_export"), icon='FILE_BLANK')
            if spec.unlock_setting and not use_simplified:
                # Per-entry slots: simplified mode binds whole groups.
                layout.prop(settings, spec.unlock_setting, text=T("ui.prop.ignore_slot_limits"), icon='UNLOCKED')
            if spec.autofix_game is not None:
                export_autofix.draw_toggle(layout, settings, spec.autofix_game)
            if spec.triangulate_setting:
                layout.prop(settings, spec.triangulate_setting,
                            text=T("core.export_autofix.item_triangulate"))
            if spec.code in shapekey_export.GAMES:
                shapekey_export.draw(layout, scene, spec.code,
                                     [m for _p, _d, m in exp.bound_pairs(scene, scheme, use_simplified) if m is not None], natives_root)

            # Run the check before the list draws, so each row can carry its own
            # issue icon; the summary line at the bottom reuses the same result.
            if spec.check_game is not None:
                pairs = exp.gather_check_pairs(scene, character_id, scheme, use_simplified)
                entries = pec.ensure_checked(self, context, spec.check_game, pairs, natives_root,
                                             autofix_pairs=exp.bound_pairs(scene, scheme, use_simplified))
                _mark_group_issues(self.groups, entries)

            layout.separator()
            split = layout.split(factor=0.35)
            col1, col2 = split.column(), split.column()
            col1.template_list(UL_Groups.bl_idname, "", self, "groups", self, "group_index",
                               rows=max(4, min(len(self.groups), 10)))

            selected_group = None
            if self.groups and 0 <= self.group_index < len(self.groups):
                item = self.groups[self.group_index]
                selected_group = next((g for g in scheme["groups"] if g["name"] == item.group_name), None)

            # Below the list rather than inside the detail box, so it does not
            # read as one more slot. Simplified-mode only -- normal mode's
            # bindings are per-entry, there is nothing group-level to copy.
            if use_simplified and selected_group is not None:
                user_entries = [e for e in selected_group["entries"] if e.get("simplified") == "user"]
                if user_entries:
                    row = col1.row(align=True)
                    op_copy = row.operator(OPS.copy_group_bindings,
                                           text=T("core.scheme_batch_export.copy_bindings"), icon='COPYDOWN')
                    op_copy.character_id = character_id; op_copy.group_name = selected_group["name"]
                    op_paste = row.operator(OPS.paste_group_bindings,
                                            text=T("core.scheme_batch_export.paste_bindings"), icon='PASTEDOWN')
                    op_paste.character_id = character_id; op_paste.group_name = selected_group["name"]

            if selected_group is not None:
                box = col2.box()
                if use_simplified:
                    self._draw_group_detail_simplified(box, scene, character_id, selected_group)
                else:
                    self._draw_group_detail_normal(box, context, scene, character_id, selected_group)

            if spec.check_game is not None:
                pec.draw_summary_row(self, layout)
                pec.draw_error_gate(self, layout)

        def _draw_group_detail_simplified(self, layout, scene, character_id, group):
            group_name = group["name"]
            user_entries = [e for e in group["entries"] if e.get("simplified") == "user"]
            empty_count = sum(1 for e in group["entries"] if e.get("simplified") == "empty")
            skip_count = sum(1 for e in group["entries"] if e.get("simplified") == "skip")

            layout.label(text=group_name, icon='FILE_FOLDER')

            if not user_entries:
                info = []
                if empty_count: info.append(f"{empty_count} empty")
                if skip_count: info.append(f"{skip_count} skip")
                layout.label(text=f"({', '.join(info)})" if info else "—")
                return

            # Label above the picker, not beside it: this box is only 35% of the
            # dialog's width, and a long collection name in a sibling row gets
            # silently ellipsis-clipped by the button widget.
            def slot_row(slot, label, icon):
                layout.label(text=label, icon=icon)
                row = layout.row(align=True)
                cur = exp.get_group_binding(scene, character_id, group_name, slot)
                op = row.operator(OPS.pick_binding, text=cur if cur else "Select...", icon='DOWNARROW_HLT')
                op.scope = "GROUP"
                op.slot = slot
                op.character_id = character_id; op.group_name = group_name
                if cur:
                    op_c = row.operator(OPS.clear_sg, text="", icon='X')
                    op_c.character_id = character_id; op_c.group_name = group_name; op_c.suffix = slot

            supported = group_supported_slots({"groups": [group]}, group_name)
            slot_row("mesh", "MESH:", 'OUTLINER_OB_MESH')
            slot_row("mdf2", "MDF2:", 'MATERIAL')
            if supported.get("sfur"):
                slot_row("sfur", "SFUR:", 'OUTLINER_OB_CURVES')
            if supported.get("chain2"):
                slot_row("chain2", "CHAIN2:", 'PHYSICS')
            if supported.get("clsp"):
                slot_row("clsp", "CLSP:", 'PHYSICS')
            if supported.get("chain"):
                slot_row("chain", "CHAIN:", 'PHYSICS')

            info = [f"{len(user_entries)} user"]
            if empty_count: info.append(f"{empty_count} empty")
            if skip_count: info.append(f"{skip_count} skip")
            layout.separator()
            layout.label(text=f"Entries: {', '.join(info)}")

        def _draw_group_detail_normal(self, layout, context, scene, character_id, group):
            layout.label(text=group["name"], icon='FILE_FOLDER')
            for entry in group["entries"]:
                entry_id = entry["id"]
                en_default = entry_default_enabled(group, entry)
                note = entry.get("note", "")
                entry_box = layout.box()
                if note and spec.wrap_notes:
                    # A label never wraps and the popup never widens, so the
                    # note is broken into labels by its measured width.
                    for line in ui_text_wrap.note_lines(entry_id, note, self._note_metrics(context),
                                                        getattr(self, "_ui_scale", 1.0)):
                        entry_box.label(text=line)
                else:
                    entry_box.label(text=f"{entry_id}  [{note}]" if note else entry_id)

                n_chain = len(_as_list(entry.get("chain") or []))
                # Label on its own row, picker+clear on the next: a long
                # collection name sharing a row with the label gets clipped.
                for slot, label, base_icon in (
                        ("mesh", "MESH", 'OUTLINER_OB_MESH'),
                        ("mdf2", f"MDF2 x{len(entry.get('mdf2') or [])}", 'MATERIAL'),
                        ("sfur", "SFUR", 'OUTLINER_OB_CURVES'),
                        ("chain2", "CHAIN2", 'PHYSICS'),
                        ("clsp", "CLSP", 'PHYSICS'),
                        ("chain", f"CHAIN x{n_chain}" if n_chain > 1 else "CHAIN", 'CONSTRAINT_BONE')):
                    if not entry.get(slot):
                        continue
                    cur = exp.get_binding(scene, character_id, entry_id, slot)
                    ic = base_icon
                    if cur and cur in bpy.data.collections:
                        ct = bpy.data.collections[cur].color_tag
                        if ct != "NONE":
                            ic = f"COLLECTION_{ct}"
                    en = exp.get_enabled(scene, character_id, entry_id, slot, en_default)
                    # A game without toggles still draws one on a slot that is off --
                    # the batch import disables the parts a mod does not ship, and a
                    # slot switched off with no checkbox could never be turned back on.
                    if spec.entry_toggles or not en:
                        head = entry_box.row(align=True)
                        op_t = head.operator(OPS.toggle_entry, text="",
                                             icon='CHECKBOX_HLT' if en else 'CHECKBOX_DEHLT', emboss=False)
                        op_t.character_id = character_id; op_t.entry_id = entry_id; op_t.suffix = slot
                        op_t.default_enabled = en_default
                        head.label(text=label, icon=ic)
                    else:
                        entry_box.label(text=label, icon=ic)
                    row = entry_box.row(align=True)
                    op_p = row.operator(OPS.pick_binding,
                                        text=cur if cur else "Select...", icon='DOWNARROW_HLT')
                    op_p.scope = "ENTRY"
                    op_p.slot = slot
                    op_p.character_id = character_id; op_p.entry_id = entry_id
                    if cur:
                        op_c = row.operator(OPS.clear_normal_binding, text="", icon='X')
                        op_c.character_id = character_id; op_c.entry_id = entry_id; op_c.suffix = slot
                optional = list(dict.fromkeys(
                    slot for slot, _p in optional_editors.entry_slots(spec.scheme_dir, entry.get("mesh"))))
                extra = ([slot for slot, _r in unlocked_slots(spec.scheme_dir, entry, spec.unlock_exts)]
                         if exp.unlocked(scene) else [])
                for slot in optional + extra:
                    cur = exp.get_binding(scene, character_id, entry_id, slot)
                    entry_box.label(text=optional_editors.slot_label(slot),
                                    icon={"gpuc": 'MOD_CLOTH', "chain2": 'PHYSICS',
                                          "clsp": 'PHYSICS'}.get(slot, 'CONSTRAINT_BONE'))
                    row = entry_box.row(align=True)
                    # An unbound vanilla gpuc still goes out blank with the mesh.
                    unbound = ("GPUC: " + T("core.scheme_batch_export.gpuc_blank")
                               if slot == "gpuc" and entry.get("gpuc") and slot not in extra else "Select...")
                    op_p = row.operator(OPS.pick_binding, text=cur if cur else unbound, icon='DOWNARROW_HLT')
                    op_p.scope = "ENTRY"
                    op_p.slot = slot
                    op_p.character_id = character_id; op_p.entry_id = entry_id
                    if cur:
                        op_c = row.operator(OPS.clear_normal_binding, text="", icon='X')
                        op_c.character_id = character_id; op_c.entry_id = entry_id; op_c.suffix = slot
                if entry.get("gpuc") and "gpuc" not in optional:
                    entry_box.label(text="GPUC: " + T("core.scheme_batch_export.gpuc_blank"),
                                    icon='FILE_BLANK')
                if entry.get("fbxskel"):
                    cur = exp.get_binding(scene, character_id, entry_id, "fbxskel")
                    entry_box.label(text="FBXSKEL", icon='ARMATURE_DATA')
                    row = entry_box.row(align=True)
                    op_p = row.operator(OPS.pick_armature, text=cur if cur else "Select armature...",
                                        icon='DOWNARROW_HLT')
                    op_p.character_id = character_id; op_p.entry_id = entry_id
                    if cur:
                        op_c = row.operator(OPS.clear_normal_binding, text="", icon='X')
                        op_c.character_id = character_id; op_c.entry_id = entry_id; op_c.suffix = "fbxskel"

        def execute(self, context):
            from . import pre_export_check_ops as pec
            if spec.check_game is not None and pec.gate_blocks(self):
                return {'CANCELLED'}
            category, name = OPS.batch_export.split(".")
            getattr(getattr(bpy.ops, category), name)(from_dialog=True)
            return {'FINISHED'}

    classes = [GroupListItem, UL_Groups, PickBinding, ToggleEntry, ToggleSimplified,
               PickArmature, BatchExportDialog, ClearSimplifiedGroup, ClearSimplifiedEmpty,
               CopyGroupBindings, PasteGroupBindings, ClearNormalBinding, ClearAllBindings,
               BatchExport]
    # Distinct Python names per game: Blender keys PropertyGroups and UILists by
    # class name, and two games' identically named classes would collide.
    for cls in classes:
        kind = ("_UL_" if issubclass(cls, bpy.types.UIList)
                else "_PG_" if issubclass(cls, bpy.types.PropertyGroup) else "_OT_")
        cls.__name__ = cls.__qualname__ = P + kind + cls.__name__.replace("UL_", "")
    return classes
