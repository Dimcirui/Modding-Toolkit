"""RE Mesh port, execution layer: carry out a plan on a real rig, plus the operator.

The planning half is ``core/mesh_port.py``; everything here needs Blender.  Three
decisions shape this file:

**It always works on a copy, and copies the meshes with the armature.**  Two separate
reasons, both load-bearing: editing a rig in place drops the bindings of any RE Chain
data already attached to it, and merging bones has to move *vertex groups*, which live
on the meshes -- copy the armature alone and the weights have nowhere to go.  (The
chain port is the opposite: it edits in place, because duplicating a chain collection
would leave its links pointing at the original's groups by object name.)

**Bone orientation is changed by posing and applying, not by writing edit_bones.**
``core/pose_ops.py`` already solved this shape of problem: pose the bones, then
``_apply_and_rebind()`` bakes the pose into the rest skeleton and re-binds the meshes,
so skinning follows the change instead of tearing.  Writing rest matrices directly
would leave every mesh bound to the old rest.

**The axis correction C is derived from the two rigs at run time, never from a baked
table of constants.**  Bone *positions* differ per character by 130-160 mm between
body types while orientations do not, so anything position-shaped must be measured on
the actual asset.  C itself is gated by ``core.bone_correction``: bones whose derived C
is not a signed permutation fall back to the validated table or are reported -- never
silently replaced by identity, which would leave that bone in the source game's
convention with nothing to show for it until an animation twists it in-game.
"""

import importlib
import sys

import bpy
from mathutils import Matrix, Vector

from . import bone_utils, pose_bake, ref_model
from .bone_correction import (DEFAULT_TOLERANCE_DEG, derive_bone_correction,
                              expand_corrections, invert_correction_table,
                              same_convention_set)
from .bone_mapper import BoneMapManager, auto_detect_preset, build_port_mapping
from . import port_mapping
from . import twist_chain
from . import port_frames
from .i18n import T
from . import poll_msg
from .mesh_port import PLUMBING_BONES, build_port_plan, insert_rules_for, origin_shift
from .ref_skeleton import get_reference_skeleton_items, import_reference_armature
from . import weight_utils
from .weight_utils import merge_weights_and_delete_bones
from .port_consent import gate

#: Set on a port's output armature data to the target game code.  The scheme
#: exporters read it: a ported body has the source model's proportions, so the
#: target's vanilla skeleton file (RE9 refskel, ONI fbxskel) would put the game's
#: joints under the model's bind poses -- it has to be written along with the mesh.
PORT_TARGET_PROP = "mt_port_target"



def in_family_a(game_code):
    """True when *game_code* shares the one REE axis convention ("A") a port
    between any two members needs no C for: its profile's ``bone_axes``.  RE9 is
    the only RE Engine game outside it; MHWI's bones carry no orientation.

    *game_code* is a ``game_code`` as the presets spell it (``preset_info.
    game_code``).  MH Rise used to appear here as ``MHR``/``MHWR`` while the rest
    of the addon said ``MHRS``, which is not a cosmetic split: build_cross_game_map
    keys CrossGameBoneMap off the preset while this test and mesh_port._INSERT_RULES
    key off the other spelling, so a mismatch yields a silently *empty* mapping
    rather than an error.  A code without a profile is now a KeyError.

    ONI is measured: 172 bones shared with MHWilds by name, all 172 at 0 degrees
    rest orientation difference (vanilla ch001_00_00 vs an MHWilds body,
    2026-10-14)."""
    from . import game_profile
    return game_profile.get(game_code).bone_axes == "A"


#: Ported rigs are offered for the games with a reference skeleton to derive against.
#: MHRS joined once it had one (assets/reference_skeletons/mhrs/) and a native bone
#: table; it is the first member whose rig origin is not on the ground, which is what
#: RIG_ORIGIN and origin_shift() exist for.
#:
#: ONI and DMC5 are port *targets* only for now: no UI section offers them as a
#: source, and they have no native bone table, which the source side needs to tell
#: rig furniture from the model's own bones.
PORTABLE_GAMES = ("MHWS", "RE4", "RE9", "MHRS", "ONI", "DMC5")

#: Reference skeletons live under assets/reference_skeletons/<lowercased game_code>/.
_REF_DIRS = {"MHWS": "mhws", "RE4": "re4", "RE9": "re9", "MHRS": "mhrs", "ONI": "oni",
             "DMC5": "dmc5"}

_TEMP_PREFIX = "__port_tmp__"


def mhws_insert_rules():
    """MHWilds helper placement, borrowed rather than restated.

    ``MHWS_OT_OptimizeAuxBones`` already carries the tables for all 39 ``_HJ_`` /
    ``Palm`` helpers, including the twist bones that sit at a limb's midpoint.  A
    second copy here would drift from it silently, so it is imported -- lazily,
    because ``core`` is otherwise below ``games`` and only this one borrow crosses.
    """
    try:
        from ..games.mhws.operators import _HJ_MOVE_DIRECT, _HJ_MOVE_MIDPOINT
    except Exception:
        return {}
    rules = {hj: ("colocate", base) for hj, base in _HJ_MOVE_DIRECT.items()}
    rules.update({hj: ("midpoint", tuple(pair))
                  for hj, pair in _HJ_MOVE_MIDPOINT.items()})
    return rules


def _preset_by_game():
    """``{game_code: filename}`` for the shipped bone presets."""
    import json
    import os
    out = {}
    mgr = BoneMapManager()
    root = os.path.dirname(mgr.get_preset_path("x.json"))
    if not os.path.isdir(root):
        return out
    for fname in sorted(os.listdir(root)):
        if not fname.endswith(".json"):
            continue
        try:
            with open(os.path.join(root, fname), "r", encoding="utf-8") as f:
                info = json.load(f).get("preset_info", {})
        except Exception:
            continue
        code = info.get("game_code")
        if code and code not in out:
            out[code] = fname
    return out


# ── bone mapping inputs (core.port_mapping) ──────────────────────────────────────

def _rig_bones(arm_obj, dz=0.0):
    """``port_mapping.Bone`` list for an armature: world heads, plus *dz* in Z for a rig
    the origin shift has not moved yet (the preflight sees the rig before the run
    shifts it)."""
    mw = arm_obj.matrix_world
    out = []
    for b in arm_obj.data.bones:
        h = mw @ b.head_local
        out.append(port_mapping.Bone(b.name, b.parent.name if b.parent else "",
                                     (h.x, h.y, h.z + dz)))
    return out


def _reference_sidecar(game_code, ref_name):
    """The reference skeleton's bone table (``<stem>.bones.json`` beside the .fbx), as a
    ``port_mapping.Bone`` list, or None.  It lets the dialog compute the mapping the
    run will use without importing the reference into the user's scene."""
    import json
    import os
    from .ref_skeleton import get_reference_skeleton_dir
    if not ref_name or ref_name == "NONE":
        return None
    path = os.path.join(get_reference_skeleton_dir(_REF_DIRS.get(game_code, "")),
                        os.path.splitext(ref_name)[0] + ".bones.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return [port_mapping.Bone(n, p, tuple(h)) for n, p, h in data["bones"]]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    # no table beside it: the generated stand-in (phase 5 step 3e), what the run
    # would import in its place
    from .ref_skeleton import built_reference_bones
    built = built_reference_bones(_REF_DIRS.get(game_code, ""), ref_name)
    if built is None:
        return None
    return [port_mapping.Bone(b.name, b.parent, tuple(b.head)) for b in built]


#: ``{cache key: (counts, rows, per_mesh)}`` -- reading every vertex of a large model
#: on each redraw of the dialog is noticeable, and the dialog redraws on every click.
_WEIGHT_CACHE = {}


def _weight_data(arm_obj):
    """``(counts, rows, per_mesh)`` for the meshes bound to *arm_obj*.

    counts   ``{group: vertices with weight > 0}``
    rows     one ``{group: weight}`` per vertex, all meshes together
    per_mesh ``{mesh object name: set of weighted groups}``
    """
    meshes = [o for o in pose_bake.attached_meshes(arm_obj) if o.type == 'MESH']
    key = (arm_obj.name, tuple(sorted((o.name, o.data.name, len(o.data.vertices),
                                       len(o.vertex_groups)) for o in meshes)))
    hit = _WEIGHT_CACHE.get(key)
    if hit is not None:
        return hit
    counts, rows, per_mesh = {}, [], {}
    for obj in meshes:
        names = {g.index: g.name for g in obj.vertex_groups}
        used = per_mesh.setdefault(obj.name, set())
        for v in obj.data.vertices:
            row = {}
            for g in v.groups:
                name = names.get(g.group)
                if name is not None and g.weight > 0:
                    row[name] = g.weight
                    counts[name] = counts.get(name, 0) + 1
            used.update(row)
            rows.append(row)
    _WEIGHT_CACHE.clear()           # one model at a time; keep memory flat
    _WEIGHT_CACHE[key] = (counts, rows, per_mesh)
    return _WEIGHT_CACHE[key]


def _target_profile(game_code):
    """The target's ``GameProfile`` (games/<g>/profile.py)."""
    from . import game_profile
    return game_profile.get(game_code)


#: Lossy steps a run found that its dialog had not listed, by (armature, target,
#: reference): shown the next time the dialog opens, so the second attempt is an
#: informed one rather than the same refusal.
_UNLISTED = {}


def _preset_main_names(fname):
    mgr = BoneMapManager()
    if not mgr.load_preset(fname):
        return set()
    return {n for entry in mgr.mapping_data.values() for n in entry.get("main", ())}


def _preset_all_names(mgr):
    return {n for entry in (mgr.mapping_data or {}).values()
            for key in ("main", "aux") for n in entry.get(key, ())}


def duplicate_mesh_collection(col, arm_obj, suffix):
    """Copy a whole .mesh collection, and return the copy's armature.

    The rig and the meshes in the collection bound to it; not a mesh bound to the rig
    from outside the collection.

    A ported model is a *second model*, so it belongs in its own collection sitting
    next to the original -- that is how the importers deliver them and how the
    exporters expect to find them.  Dropping the copies into the original's
    collection instead leaves two rigs and two bodies in the one place that is
    supposed to hold exactly one of each, which the port itself then refuses to read.

    Named ``<original>_<GAME>.mesh`` so it still reads as a mesh collection, and
    linked under the same parents as the original.
    """
    stem = col.name[:-5] if col.name.endswith(".mesh") else col.name
    new_col = bpy.data.collections.new(f"{stem}_{suffix}.mesh")
    if col.get("~TYPE") is not None:
        new_col["~TYPE"] = col["~TYPE"]
    new_col.color_tag = col.color_tag

    parents = [c for c in bpy.data.collections if col.name in c.children]
    if not parents:
        parents = [bpy.context.scene.collection]
    for parent in parents:
        parent.children.link(new_col)

    # Only the meshes the collection holds: a mesh bound to the rig but kept out of
    # its .mesh collection is kept out of the export on purpose (Karin's fur shell,
    # whose material the .mdf2 does not have), and the port's copy is exported.
    new_arm = bone_utils.duplicate_armature_with_meshes(
        arm_obj, f"{arm_obj.name}_{suffix}", only=set(col.all_objects))
    # attached_meshes, not find_armature(): a mesh parented to the rig whose Armature
    # modifier has an empty target is deformed by nothing, so find_armature() does not
    # see it -- and it would be copied by the line above but never linked into the new
    # collection, i.e. dropped from the port with no warning.
    copies = [new_arm] + pose_bake.attached_meshes(new_arm)
    for obj in copies:
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        new_col.objects.link(obj)
    return new_arm


def reme_re9_axes_module():
    """RE Mesh Editor's ``re9_bone_axes`` module, or None.

    Only the Dimcirui fork has it, announced as ``REME_FEATURES["re9_bone_axes"]``.
    Upstream / older REME exports bones as they stand in Blender, so a rig marked for
    it would go out in the wrong axes -- there, ports into RE9 stay unmarked.
    """
    for name in bpy.context.preferences.addons.keys():
        feats = getattr(sys.modules.get(name), "REME_FEATURES", None)
        if not isinstance(feats, dict) or feats.get("re9_bone_axes", 0) < 1:
            continue
        try:
            mod = importlib.import_module(name + ".modules.mesh.re9_bone_axes")
        except Exception:
            return None
        return mod if hasattr(mod, "computeCorrections") else None
    return None


_ROT_NEG90_X = Matrix(((1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, -1.0, 0.0)))


def convert_to_reme_axes(arm_obj, axes_mod):
    """Turn a rig in RE9 file axes into one RE Mesh Editor shows converted.

    Does what REME's importer does to a fresh RE9 import, so the result is
    indistinguishable from one: *axes_mod*.computeCorrections picks each bone's C from
    its file rotation, the rest becomes ``file @ C^-1`` and C is stored for the
    exporter to multiply back.  The file axes therefore come out exactly as they were
    before this ran -- the port's own (validated) correction still decides them.

    File rotations are taken in REME's export space, ``Rx(-90) @ matrix_world @
    matrix_local``; C is bone-local and right-multiplied, so the rest edit itself is
    the same in Blender's armature space.  Rest-only, as in ``apply_corrections``:
    the mesh does not move.  Returns the number of bones converted.
    """
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bones = list(arm_obj.data.bones)
    index = {b.name: i for i, b in enumerate(bones)}
    world = _ROT_NEG90_X @ arm_obj.matrix_world.to_3x3().normalized()
    parents = [index[b.parent.name] if b.parent else -1 for b in bones]
    rotations = [(world @ b.matrix_local.to_3x3()).normalized() for b in bones]
    corrections = axes_mod.computeCorrections([b.name for b in bones], parents, rotations)
    return _set_reme_axes(arm_obj, {b.name: Matrix(corrections[i])
                                    for i, b in enumerate(bones)})


def _rest_times(arm_obj, mats):
    """Right-multiply each named bone's rest rotation by its matrix in *mats*.

    Heads stay put and the pose is not touched, so this is a rest-only relabel that
    moves no vertex (see ``apply_corrections``).
    """
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        eb = arm_obj.data.edit_bones
        for name, mat in mats.items():
            e = eb.get(name)
            if e is None:
                continue
            m = (e.matrix.to_3x3().normalized() @ mat).to_4x4()
            m.translation = e.head
            e.matrix = m
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')


def _set_reme_axes(arm_obj, corrections):
    """Show *arm_obj* in REME's converted axes: rest ``@ C^-1``, C stored, flag set."""
    _rest_times(arm_obj, {n: c.inverted() for n, c in corrections.items()})
    data = arm_obj.data
    for name, c in corrections.items():
        if name in data.bones:
            data.bones[name]["reAxisCorrection"] = [v for row in c for v in row]
    data["REMeshBoneAxes"] = "RE9"
    return len(corrections)


def revert_reme_axes(arm_obj):
    """Put a REME-converted RE9 rig back into RE9's file axes; returns the C removed.

    Rest becomes ``rest @ C`` -- exactly the matrices REME's exporter would write --
    and the markers go, so what is left is an ordinary unconverted RE9 rig.  The
    returned ``{bone: C}`` lets ``_set_reme_axes`` restore it as it was.
    """
    corrections = {}
    for b in arm_obj.data.bones:
        v = b.get("reAxisCorrection")
        if v is not None and len(v) == 9:
            corrections[b.name] = Matrix((v[0:3], v[3:6], v[6:9]))
    _rest_times(arm_obj, corrections)
    data = arm_obj.data
    for b in data.bones:
        if "reAxisCorrection" in b:
            del b["reAxisCorrection"]
    if "REMeshBoneAxes" in data:
        del data["REMeshBoneAxes"]
    return corrections


def file_axes_copy(arm_obj):
    """A throwaway copy of *arm_obj* in RE9's file axes, or None when it is not
    REME-converted (the rig itself already is in file axes then).

    For code that reads bone frames off a user's rig to write a file without going
    through REME's exporter, which is what multiplies C back.  The copy holds the
    armature only; remove it with ``bpy.data.objects.remove`` and its data with
    ``bpy.data.armatures.remove``.
    """
    if arm_obj.data.get("REMeshBoneAxes") != "RE9":
        return None
    copy = arm_obj.copy()
    copy.data = arm_obj.data.copy()
    copy.animation_data_clear()
    bpy.context.scene.collection.objects.link(copy)
    copy.hide_viewport = False          # revert_reme_axes enters Edit Mode on it
    copy.hide_set(False)
    revert_reme_axes(copy)
    return copy


def _fallback_table(source_game, target_game, cross):
    """The per-bone C to fall back on when the derivation rejects a bone.

    ``core.pose_ops``'s tables describe **RE9's** deviation from the family-A
    convention -- a property of RE9, not of which end of the port it is on.  Looking
    them up by target game alone therefore only worked in one direction: porting *out*
    of RE9 found nothing and left the derivation to fend for itself, which is how
    ``R_Arm_Clavicle`` came out 179.8 degrees off and the thumbs 89-106 -- the very
    numbers ``_build_re9_c_supplement`` was written to eliminate.

    So: use the target's table when there is one, otherwise invert the source's.  The
    supplement carries the bones that must not be in the T-pose zeroing list --
    clavicles and thumbs, because zeroing a thumb changes where it actually points --
    and a cross-game port needs their C all the same.
    """
    from .pose_ops import _REE_BONE_CORRECTION, _REE_C_SUPPLEMENT

    forward = {**(_REE_BONE_CORRECTION.get(target_game) or {}),
               **(_REE_C_SUPPLEMENT.get(target_game) or {})}
    if forward:
        return forward
    backward = {**(_REE_BONE_CORRECTION.get(source_game) or {}),
                **(_REE_C_SUPPLEMENT.get(source_game) or {})}
    return invert_correction_table(backward, dict(cross.mapping))


def _armature_only_copy(arm_obj):
    """A linked-into-the-scene copy of just the armature, for measuring on.

    Deliberately without the meshes: this copy gets T-posed, and T-posing rebinds
    whatever meshes it carries.  Nothing here may touch the user's mesh.
    """
    probe = arm_obj.copy()
    probe.data = arm_obj.data.copy()
    probe.name = arm_obj.name + "_probe"
    bpy.context.scene.collection.objects.link(probe)
    return probe


def _discard_copy(arm_obj, col=None):
    """Remove a refused port's copy: the armature, its meshes, their data, and *col*.

    The data blocks go too, not just the objects -- an orphaned armature or mesh
    would otherwise sit in the file until a save-and-reload purges it.  *col* is
    removed only once it is empty, so nothing else in it is lost.
    """
    objs = [arm_obj] + pose_bake.attached_meshes(arm_obj)
    datas = [o.data for o in objs]
    for obj in objs:
        bpy.data.objects.remove(obj, do_unlink=True)
    for data in datas:
        if data is None or data.users:
            continue
        if isinstance(data, bpy.types.Armature):
            bpy.data.armatures.remove(data)
        else:
            bpy.data.meshes.remove(data)
    if col is not None and not col.objects and not col.children:
        bpy.data.collections.remove(col)


def _tpose(context, arm_obj):
    """Run the rest-level T-pose conversion on one rig.

    Both rigs have to go through it, not just the reference: C is
    ``R_src^-1 . R_dst``, so any pose difference between them is absorbed into C 1:1.
    Zeroing both to the same physical pose is what makes M0 cancel and leaves the
    pure convention difference (measured on the RE4R/RE9 pair: 11 bones derived
    before, 39 after).
    """
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    arm_obj.hide_set(False)
    arm_obj.select_set(True)
    context.view_layer.objects.active = arm_obj
    bpy.ops.modder.ree_to_tpose()


# ── plan execution ──────────────────────────────────────────────────────────────

def _rename_bones(arm_obj, pairs):
    """Rename through a temporary prefix so a rename never collides with a name that
    has not been vacated yet -- Blender would answer a collision by silently appending
    ``.001``, and the export would then hash a name no rig has.

    Vertex groups follow: Blender's bone rename renames the matching groups on every
    mesh bound to the armature, which is why this does not touch them by hand.
    """
    bones = arm_obj.data.bones
    staged = []
    for src, dst in pairs:
        b = bones.get(src)
        if b is None:
            continue
        b.name = _TEMP_PREFIX + dst
        staged.append(dst)
    for dst in staged:
        b = bones.get(_TEMP_PREFIX + dst)
        if b is not None:
            b.name = dst
    return len(staged)


def _insert_bones(arm_obj, inserts, ref_arm):
    """Create the target game's missing base bones, placed by the plan's rules.

    Direction and roll are copied from the reference model's own bone; only the head
    position comes from the rules, since that is the part that has to follow *this*
    character's proportions rather than the reference character's.
    """
    if not inserts:
        return 0
    ref_bones = ref_arm.data.bones if ref_arm is not None else {}

    # Parents before children.  The plan lists inserts alphabetically, and a
    # ref_offset bone whose parent is *also* being inserted is skipped outright when
    # it comes first -- it has no parent to be offset from yet.  Measured on
    # MHWS -> ONI: Wakizashi_Saya_root sorts before its parent Wakizashi_root and
    # was silently left out.  Depth in the reference rig fixes the order for every
    # rule; the second pass below still covers bones the reference does not have.
    def _depth(name):
        ref = ref_bones.get(name) if ref_bones else None
        d = 0
        while ref is not None and ref.parent is not None:
            d += 1
            ref = ref.parent
        return d
    inserts = sorted(inserts, key=lambda r: _depth(r[0]))

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm_obj.data.edit_bones
    made = 0
    try:
        for name, rule, anchor in inserts:
            if name in eb:
                continue
            ref = ref_bones.get(name) if ref_bones else None
            if rule == "colocate":
                a = eb.get(anchor)
                if a is None:
                    continue
                head = a.head.copy()
                parent = eb.get(ref.parent.name) if (ref and ref.parent) else a
            elif rule == "midpoint":
                a, b = (eb.get(n) for n in anchor)
                if a is None or b is None:
                    continue
                head = (a.head + b.head) / 2.0
                parent = eb.get(ref.parent.name) if (ref and ref.parent) else a
            elif rule == "fraction":
                a_name, b_name, t = anchor
                a, b = eb.get(a_name), eb.get(b_name)
                if a is None or b is None:
                    continue
                head = a.head + (b.head - a.head) * t
                parent = eb.get(ref.parent.name) if (ref and ref.parent) else a
            elif rule == "drop":
                a, b = (eb.get(n) for n in anchor)
                if a is None or b is None:
                    continue
                head = Vector((a.head.x, a.head.y, b.head.z))
                parent = eb.get(ref.parent.name) if (ref and ref.parent) else a
            else:                                   # ref_offset
                if ref is None or ref.parent is None:
                    continue
                parent = eb.get(ref.parent.name)
                if parent is None:
                    continue
                head = parent.head + (ref.head_local - ref.parent.head_local)

            new = eb.new(name)
            new.head = head
            if ref is not None:
                vec = ref.tail_local - ref.head_local
                new.tail = head + vec
                new.align_roll(ref.matrix_local.to_3x3() @ Vector((0.0, 0.0, 1.0)))
            else:
                new.tail = head + Vector((0.0, 0.0, 0.01))
            new.parent = parent if parent is not None else None
            new.use_connect = False

            # A base bone inserted mid-chain has to take over its children, or it
            # ends up a dangling sibling: measured on a real MHWS -> RE4 run, the
            # inserted Neck_0 sat under Spine_2 next to Neck_1 instead of between
            # them, so RE4's Neck_0 animation channel would have driven nothing.
            # Which bones are its children is read from the reference rig, and only
            # bones currently parented to the *same* parent are moved -- so this
            # re-links the chain without re-shaping anything else.
            #
            # Compared by name, not by identity: Blender hands out a fresh Python
            # wrapper on each RNA access, so ``child.parent is parent`` is False even
            # for the same bone, which silently skipped every re-parent (that is how
            # the dangling Neck_0 survived the first attempt at this fix).
            if ref is not None and parent is not None:
                for child_ref in ref.children:
                    child = eb.get(child_ref.name)
                    if (child is not None and child.name != name
                            and child.parent is not None
                            and child.parent.name == parent.name):
                        child.parent = new
            made += 1

        # Second pass, for the parent that did not exist yet.  ``inserts`` is in
        # alphabetical order, not hierarchy order, so an inserted bone whose parent
        # is *also* being inserted can be created first and come out parentless --
        # measured on MHWI -> MHWS, where L_Biceps_HJ_00 (position 2) needs
        # L_UpperArmTwist_HJ_01 (position 47).  Left alone it becomes a second root,
        # and a bone with no parent inherits no motion at all.
        #
        # Only bones that are still parentless are touched, so nothing the first pass
        # decided is overridden.
        for name, _rule, _anchor in inserts:
            new = eb.get(name)
            ref = ref_bones.get(name) if ref_bones else None
            if new is None or new.parent is not None or ref is None or ref.parent is None:
                continue
            new.parent = eb.get(ref.parent.name)
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    return made


def sync_child_orientation(arm_obj, base_names):
    """Give every non-base bone its parent's direction and roll, recursively.

    RE9 is the reason this exists: its bones are **not** all oriented the same way --
    each region has its own default orientation, and every bone in that region, base
    or auxiliary or physics, has to share it.  That is what
    ``re9.sync_child_orientation`` is for, and a port has to do the same thing: once
    the base bones are re-expressed in the target convention, their non-base children
    are left pointing the source game's way, and so is everything below them.

    Deciding per bone whether it "rides" on its parent was the wrong model and is
    gone.  The source rig has already been put in its correct pose by ree_to_tpose --
    every bone, base, auxiliary and physics alike, is where it belongs -- so the only
    thing a port changes is the base bones, and everything hanging off them simply
    follows.  Hair and cloth included: in RE9 they must match their region too.

    Heads never move; only direction and roll change, and edit bones are absolute, so
    this is again a rest-only edit that leaves the mesh untouched.
    """
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    synced = 0
    try:
        def walk(bone):
            nonlocal synced
            parent = bone.parent
            if parent is not None and bone.name not in base_names:
                direction = (parent.tail - parent.head).normalized()
                bone.tail = bone.head + direction * bone.length
                bone.roll = parent.roll
                synced += 1
            for child in bone.children:
                walk(child)

        for root in [b for b in arm_obj.data.edit_bones if b.parent is None]:
            walk(root)
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    return synced


def apply_corrections(arm_obj, correction_set):
    """Re-express corrected bones' rest orientation in the target's convention.

    **Written on edit bones, and the mesh is never touched.**  That is not an
    optimisation, it is the only correct way: armature deformation is relative to the
    rest pose, so editing rest bones with the pose left at identity moves no vertex at
    all.  The previous version posed the rig and baked the pose in through
    ``_apply_and_rebind()``, which both deformed the mesh and ran
    ``object.convert(target='MESH')`` on it -- applying its modifiers and wrecking the
    model.  A cross-game port must change the skeleton and nothing else: the mesh is
    already correct, only the bone layout differs.

    Joint positions are held fixed (each bone keeps its head); what changes is the
    bone's axes, which is what a convention relabel *is* -- so bones do re-point, and
    that is why a ported rig matches the target game's own rig visually.

    Edit bones are stored in absolute armature space, so re-orienting a parent does
    not drag its children: every bone is written independently and bones with no
    correction simply stay as they are.
    """
    targets = {}
    for b in arm_obj.data.bones:
        c = correction_set.get(b.name) if correction_set is not None else None
        if c is None or c.is_identity:
            continue
        targets[b.name] = b.matrix_local.to_3x3() @ Matrix([list(r) for r in c.matrix])

    if not targets:
        return 0

    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    changed = 0
    try:
        for name, rot in targets.items():
            eb = arm_obj.data.edit_bones.get(name)
            if eb is None:
                continue
            m = rot.to_4x4()
            m.translation = eb.head
            eb.matrix = m          # keeps the head and the bone length, rewrites axes
            changed += 1
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    return changed


def _sync_topology(arm_obj, plan, ref_arm, native_names=()):
    """Give the bones the port produced the parent the target game's rig gives them.

    Renaming a bone carries its weights but not its place in the hierarchy, and the
    two games do not agree on it.  RE4 hangs every twist helper straight off the limb
    bone; RE9 chains them ``main -> Twist_0 -> Twist_1 -> Twist_2 -> Twist_3``.  An
    RE Engine animation is a *relative* transform against the parent, so a twist bone
    with the wrong parent accumulates the wrong rotation even though its name hash
    resolves.

    Covers the bones this port produced (renamed or inserted) and every bone that
    keeps a name the target game's native rig also has (*native_names*).  The
    second set is what the shared-native identity keeps as is, and the two rigs do
    not always hang it the same way: MHWilds puts ``L_Shin`` under ``L_Knee``, RE4
    under ``L_Thigh``.  Only when the reference gives a parent that exists here;
    the model's own hair and cloth bones are in neither set, so nothing the user
    built gets re-hung.
    """
    if ref_arm is None:
        return 0
    ref_bones = ref_arm.data.bones
    produced = {dst for _src, dst in plan.renames}
    produced |= {name for name, _r, _a in plan.inserts}
    native_names = set(native_names or ())
    produced |= {b.name for b in arm_obj.data.bones if b.name in native_names}
    if not produced:
        return 0

    def _depth(name):
        ref, d = ref_bones.get(name), 0
        while ref is not None and ref.parent is not None:
            d, ref = d + 1, ref.parent
        return d
    order = sorted(produced, key=lambda n: (_depth(n), n))

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm_obj.data.edit_bones
    changed = 0
    try:
        # A move refused as a cycle can become legal once another bone has moved.
        for _pass in range(3):
            moved = 0
            for name in order:
                bone = eb.get(name)
                ref = ref_bones.get(name)
                if bone is None or ref is None or ref.parent is None:
                    continue
                want = eb.get(ref.parent.name)
                # Compared by name: Blender hands out a fresh wrapper per RNA access,
                # so ``bone.parent is want`` is False even for the same bone.
                if want is None or want.name == name:
                    continue
                if bone.parent is not None and bone.parent.name == want.name:
                    continue
                # A cycle would be silently accepted and then corrupt the rig.
                walk = want
                while walk is not None and walk.name != name:
                    walk = walk.parent
                if walk is not None:
                    continue
                bone.parent = want
                bone.use_connect = False
                moved += 1
            changed += moved
            if not moved:
                break
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    return changed


def _drop_bones(arm_obj, names):
    """Remove *names* and their vertex groups (an explicit DROP).  Children are kept,
    re-hung on the dropped bone's parent.  Returns how many bones went."""
    names = set(names)
    for obj in pose_bake.attached_meshes(arm_obj):
        for vg in [vg for vg in obj.vertex_groups if vg.name in names]:
            obj.vertex_groups.remove(vg)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    gone = 0
    try:
        eb = arm_obj.data.edit_bones
        for name in sorted(names):
            bone = eb.get(name)
            if bone is None:
                continue
            for child in bone.children:
                child.parent = bone.parent
            eb.remove(bone)
            gone += 1
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    return gone


def _rig_data(arm_obj):
    """``{"positions": ..., "parents": ...}`` for twist_chain, in armature space.

    ``head_local`` rather than a world position on purpose: *t* is a normalised
    projection along the segment, so it is invariant under the object transform,
    and reading armature space keeps the two rigs comparable without caring that
    the reference was imported at a different scale.
    """
    bones = arm_obj.data.bones
    return {"positions": {b.name: tuple(b.head_local) for b in bones},
            "parents": {b.name: (b.parent.name if b.parent else None) for b in bones}}


def _apply_splits(arm_obj, splits):
    """Thin alias -- the implementation is shared with the standardise path.

    Both paths distribute a twist bone's weights over a resampled chain and then
    remove it; keeping two copies is how the two would drift apart, and only one of
    them would be the one the offline tests cover.
    """
    return weight_utils.distribute_and_remove(arm_obj, splits)


def execute_port(arm_obj, plan, ref_arm=None, correction_set=None, base_names=None,
                 native_names=None, reframe=None):
    """Run *plan* on *arm_obj* (already a copy).  Returns a counts dict.

    *reframe*, when given, is called with *arm_obj* once the rig has the target's names
    and hierarchy, and returns ``core.port_frames.match_reference_frames``' result;
    its report lands in ``counts["frames"]``.
    """
    counts = {"merged": 0, "renamed": 0, "inserted": 0, "corrected": 0, "synced": 0,
              "reparented": 0, "split": 0, "dropped": 0, "reframed": 0}

    if getattr(plan, "drops", None):
        counts["dropped"] = _drop_bones(arm_obj, plan.drops)

    if plan.merges:
        # (keep, delete) is the order merge_weights_and_delete_bones expects; it also
        # resolves chains of merges onto the final survivor.
        merge_weights_and_delete_bones(arm_obj, [(into, src) for src, into in plan.merges])
        counts["merged"] = len(plan.merges)

    # Corrections go on **before** the renames: a CorrectionSet is keyed by source
    # bone name, and once a bone is called L_Leg_Upper there is nothing left to match
    # L_Thigh against.  Measured before this was fixed: 72 corrections derived, 1
    # applied -- the one bone (Hip) whose name is the same in both games.
    if correction_set is not None:
        counts["corrected"] = apply_corrections(arm_obj, correction_set)

    counts["renamed"] = _rename_bones(arm_obj, plan.renames)
    # Insertion comes last because its rules are written in target-game names, and
    # the bones it copies orientation from are already in the target convention.
    counts["inserted"] = _insert_bones(arm_obj, plan.inserts, ref_arm)
    # After the insertions: a split's targets are the destination game's twist bones,
    # which is exactly what the insert rules just built.
    counts["split"] = _apply_splits(arm_obj, plan.splits)
    counts["reparented"] = _sync_topology(arm_obj, plan, ref_arm, native_names)

    # The target's own frames on the bones its reference holds at a tilt (thumbs,
    # clavicles, spine, neck, head; core/port_frames.py).  Needs the final names and
    # hierarchy, which is why it is here; before the sync below, so in RE9 the bones
    # hanging off a re-framed bone follow its new frame.
    if reframe is not None:
        _deltas, colliders, report = reframe(arm_obj)
        counts["reframed"] = len(report)
        counts["frames"] = report
        counts["frame_colliders"] = colliders

    # Last, and only when the convention actually changed: the non-base bones follow
    # the base bones they hang off.  Runs after the renames so *base_names* -- which
    # is in target-game naming -- matches what the bones are called by now.
    if correction_set is not None and base_names:
        counts["synced"] = sync_child_orientation(arm_obj, base_names)
    return counts


# ── operator ────────────────────────────────────────────────────────────────────

_enum_cache = {}


def _cached(key, items):
    cache = _enum_cache.setdefault(key, [])
    cache.clear()
    cache.extend(items)
    return cache


def _target_game_items(self, context):
    presets = _preset_by_game()
    items = [(c, c, "", i) for i, c in enumerate(
        c for c in PORTABLE_GAMES if c != self.source_game and c in presets)]
    if not items:
        items = [("NONE", "-", "", 0)]
    return _cached("target_game", items)


def is_mesh_collection(col):
    """A collection holding an imported RE mesh.

    Same test the MDF tools use (``core/mdf_generator_base.py``): the importers tag
    the collection with ``~TYPE``, and the naming convention is the fallback for
    collections made by hand.
    """
    return col.get("~TYPE") == "RE_MESH_COLLECTION" or col.name.endswith(".mesh")


def mesh_collections():
    return [c for c in bpy.data.collections if is_mesh_collection(c)]


def _translate_rig(arm_obj, dz):
    """Move the *body* by *dz* in world Z, leaving the file origin where it is.

    Object transform for the body, because it is a rigid move of the whole
    assembly and there is nothing to bake -- and it does reach the file:
    RE Mesh Editor's exporter runs ``exportArmatureData.transform(
    armatureObj.matrix_world)`` before writing, so the object's location is baked
    into the exported bone data.  Meshes parented to the armature come along on
    their own; ones merely bound by modifier do not, so they move explicitly.
    ``pose_bake.attached_meshes`` is what "travels with the rig" means everywhere
    else in this file.

    **The plumbing root is then put back.**  It is not anatomy, it is the origin
    the file is expressed around, and both conventions keep it at zero -- what
    differs is where the *body* sits relative to it.  Carried down with everything
    else, it would land a metre below the model and change every child's
    parent-relative offset by that metre, so animation driving the root would swing
    the body about a point under its feet.  This is what the MHWI pipeline already
    does, by a different route: ``root`` is in PLUMBING_BONES and no preset maps
    it, so ``snap_reference_to_model`` leaves it at the reference rig's origin
    while ``translate_rig`` lifts only the model onto it.
    """
    arm_obj.location.z += dz
    for obj in pose_bake.attached_meshes(arm_obj):
        if obj.parent is not arm_obj:
            obj.location.z += dz
    bpy.context.view_layer.update()

    prev_mode = arm_obj.mode
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        for eb in arm_obj.data.edit_bones:
            if eb.name not in PLUMBING_BONES:
                continue
            # Children that are *connected* would follow the parent's tail, which
            # would undo the move for that branch. Nothing in these rigs connects
            # to the root (MHWilds' root sits 1.02 below its own Hip), but a rig
            # that did would fail silently, so it is broken rather than trusted.
            for child in eb.children:
                child.use_connect = False
            eb.head.z -= dz
            eb.tail.z -= dz
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
        if prev_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode=prev_mode)
    bpy.context.view_layer.update()


def collection_armatures(col):
    return [o for o in col.all_objects if o.type == 'ARMATURE']


def _collection_items(self, context):
    items = [(c.name, f"{c.name}  ({len(collection_armatures(c))})", "",
              'OUTLINER_COLLECTION', i) for i, c in enumerate(mesh_collections())]
    if not items:
        items = [("NONE", T("core.mesh_port_ops.no_mesh_collection"), "", 'ERROR', 0)]
    return _cached("collection", items)


def _reference_items(self, context):
    game = _REF_DIRS.get(self.target_game, "")
    return _cached("reference", list(get_reference_skeleton_items(game)))


@gate
class MODDER_OT_PortMeshCrossGame(bpy.types.Operator):
    bl_idname = "modder.port_mesh_cross_game"
    bl_label = "Port Mesh to Another Game"
    #: No 'UNDO', which would put this in the redo panel where adjusting a property
    #: re-runs the operator.  The port is not idempotent -- a second run would port
    #: the copy it just made -- and it writes through bpy.data, so the undo stack
    #: cannot take the result back either.  It must run exactly once per click.
    bl_options = {'REGISTER'}

    source_game: bpy.props.StringProperty(options={'HIDDEN'})
    #: A name, not an EnumProperty.  A dynamic enum's stored value is an index into a
    #: list rebuilt on every access, and this operator grows the object list mid-run by
    #: importing the reference skeleton -- so the safe thing is a value that cannot be
    #: re-resolved at all.  ``prop_search`` gives the same picker in the dialog.
    source_armature: bpy.props.StringProperty(name="Source Armature")
    #: The normal way in: a .mesh collection holds exactly one rig and all the meshes
    #: bound to it, which is the unit a port actually operates on.  Picking the
    #: armature by hand means remembering which meshes belong to it.
    source_collection: bpy.props.EnumProperty(
        name="Mesh Collection", items=_collection_items)
    skeleton_only: bpy.props.BoolProperty(
        name="Skeleton Only", default=False,
        description="Convert an armature on its own, without its meshes")
    target_game: bpy.props.EnumProperty(name="Target Game", items=_target_game_items)
    reference_skeleton: bpy.props.EnumProperty(
        name="Reference Skeleton", items=_reference_items)
    replace_original: bpy.props.BoolProperty(
        name="Replace the Original", default=False,
        description="Convert the original in place instead of converting a copy")
    #: The lossy steps the dialog lists run only once this is ticked; REasy's mesh
    #: conversion asks the same way (one approval for the whole list).
    accept_losses: bpy.props.BoolProperty(name="Accept the Listed Steps", default=False)

    @classmethod
    def description(cls, context, properties):
        return T("core.mesh_port_ops.desc")

    @classmethod
    def poll(cls, context):
        return poll_msg.armature_in_scene(cls, context)

    def invoke(self, context, event):
        self._lines = []
        self._blocked = True
        self._prefill(context)
        return context.window_manager.invoke_props_dialog(self, width=480)

    def _prefill(self, context):
        """Fill in what the selection already says, so the usual case needs no picking.

        Whatever is active decides: an object inside a .mesh collection names that
        collection, and an active armature names itself for the skeleton-only path.
        """
        obj = context.active_object
        if obj is None:
            return
        for col in obj.users_collection:
            if is_mesh_collection(col):
                try:
                    self.source_collection = col.name
                except (TypeError, ValueError):
                    pass
                break
        if obj.type == 'ARMATURE':
            self.source_armature = obj.name

    def check(self, context):
        self._preflight(context)
        return True

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "skeleton_only", text=T("core.mesh_port_ops.skeleton_only"))
        if self.skeleton_only:
            layout.prop_search(self, "source_armature", bpy.data, "objects",
                               text=T("core.mesh_port_ops.source_armature"))
        else:
            layout.prop(self, "source_collection",
                        text=T("core.mesh_port_ops.source_collection"))
        layout.prop(self, "target_game", text=T("core.mesh_port_ops.target_game"))
        layout.prop(self, "reference_skeleton",
                    text=T("core.mesh_port_ops.reference_skeleton"))
        layout.prop(self, "replace_original",
                    text=T("core.port.replace_original"))
        if not getattr(self, "_lines", None):
            self._preflight(context)
        box = layout.box()
        for icon, text in self._lines:
            box.label(text=text, icon=icon)
        if getattr(self, "_loss_keys", None):
            box.prop(self, "accept_losses", text=T("core.port_mapping.accept"))

    # ── preflight ──────────────────────────────────────────────────────────────

    def _plan_for(self, arm, ref_arm, shifted=True):
        """``(plan, cross, mapping)`` for *arm*, or ``(None, None, None)``.

        *ref_arm* is the imported reference during the run; the dialog has none and
        reads the reference's bone table instead (``_reference_sidecar``), so both
        build the same mapping.  *shifted*: whether the origin shift has already
        moved *arm* (the run shifts before planning, the dialog never does).
        """
        presets = _preset_by_game()
        src, dst = presets.get(self.source_game), presets.get(self.target_game)
        if not dst:
            return None, None, None
        dz = 0.0 if shifted else origin_shift(self.source_game, self.target_game)
        if ref_arm is not None:
            # The run moved the rig by object location a moment ago, and the
            # reference was just imported: matrix_world is stale until this.
            bpy.context.view_layer.update()
            dst_bones = _rig_bones(ref_arm)
        else:
            dst_bones = _reference_sidecar(self.target_game, self.reference_skeleton) or []
        weights = ({}, [], {}) if self.skeleton_only else _weight_data(arm)
        mapping, cross = build_port_mapping(
            self.source_game, self.target_game, _rig_bones(arm, dz), dst_bones,
            weights[0], src, dst, fixed=PLUMBING_BONES)
        extra = {}
        src_native = ref_model.load_base_bones(self.source_game)

        # 扭转链需要**两具**骨架的几何：链的成员按结构找、按归一化位置 t 排序，
        # 而 t 只能从真实骨架量。对话框没有导入参考骨架，用它的骨骼表代替
        # （t 是归一化投影，与骨架所在的坐标系无关）。
        twist_transfer = None
        self._twist_reports = {}
        ref_rig = None
        if dst_bones:
            ref_rig = {"positions": {b.name: b.head for b in dst_bones if b.head is not None},
                       "parents": {b.name: (b.parent or None) for b in dst_bones}}
        if ref_rig is not None and src:
            src_m, dst_m = BoneMapManager(), BoneMapManager()
            if src_m.load_preset(src) and dst_m.load_preset(dst):
                segments = twist_chain.segments_from_presets(src_m, dst_m)
                # 源侧只认游戏自己的扭转骨（原生骨架或预设里有的）；模型自加的、
                # 名字带 twist 的骨原样保留。
                src_known = set(src_native or ()) | _preset_all_names(src_m)
                twist_transfer, self._twist_reports = twist_chain.plan_transfers(
                    _rig_data(arm), ref_rig, segments,
                    src_filter=lambda n: twist_chain.is_twist_name(n) and n in src_known)
                # 目标扭转骨源里没有时按参考骨架插入（名字和位置逐角色不同，只能
                # 从参考骨架量）。规则表里已有的（RE9 的三等分）优先。
                table = insert_rules_for(self.target_game)
                extra.update((n, r) for n, r in
                             twist_chain.reference_insert_rules(ref_rig, segments).items()
                             if n not in table)
        # 源链比目标链短（MHRise 2 节脊柱 1 节颈 → 3 + 2 节，或只有 1 节颈的非 RE 骨架）：
        # 两端对两端后，目标链中间的骨没有来源。动画照样驱动它们，子骨的动画相对父骨，
        # 缺一节头就会偏，所以按参考骨架的比例插在相邻两节之间。规则表已有的优先。
        table = insert_rules_for(self.target_game)
        extra.update((name, ("fraction", gap)) for name, gap in mapping.chain_gaps().items()
                     if name not in table and name not in extra)
        if self.target_game == "MHWS":
            extra.update(mhws_insert_rules())

        main_names = (_preset_main_names(src) if src else
                      {r.source for r in mapping.rows if r.origin == port_mapping.ROLE})
        plan = build_port_plan(
            [b.name for b in arm.data.bones], cross, dst_game=self.target_game,
            src_main_names=main_names,
            dst_bones=({b.name for b in dst_bones} if dst_bones else None),
            extra_rules=extra or None,
            src_parents={b.name: (b.parent.name if b.parent else None)
                         for b in arm.data.bones},
            twist_transfer=twist_transfer,
            merge_into=mapping.merges(), drop_bones=mapping.dropped())
        return plan, cross, mapping

    def _losses(self, arm, plan):
        """port_losses for *arm* against the target's limits."""
        prof = _target_profile(self.target_game)
        weights = ({}, [], {}) if self.skeleton_only else _weight_data(arm)
        label = next((c.name for c in arm.users_collection if is_mesh_collection(c)),
                     arm.name)
        return port_mapping.port_losses(plan, weights, prof.max_weights_per_vertex,
                           prof.max_deform_bones, mesh_label=label)

    def _unlisted_key(self, arm):
        return (arm.name, self.target_game, self.reference_skeleton)

    def _loss_lines(self, losses):
        if not losses:
            return [('INFO', T("core.port_mapping.no_losses"))]
        lines = [('ERROR', T("core.port_mapping.loss_header"))]
        prof = _target_profile(self.target_game)
        texts, hidden, merges_shown = [], 0, 0
        for _key, kind, detail in losses:
            if kind == "merge":
                srcs, dst, n = detail
                text = T("core.port_mapping.loss_merge").format(
                    sources=", ".join(srcs), target=dst, n=n)
            elif kind == "drop":
                srcs, _dst, n = detail
                text = T("core.port_mapping.loss_drop").format(source=srcs[0], n=n)
            elif kind == "influences":
                over, worst = detail
                text = T("core.port_mapping.loss_influences").format(
                    n=over, limit=prof.max_weights_per_vertex, worst=worst)
            else:
                mesh, n = detail
                text = T("core.port_mapping.palette").format(
                    mesh=mesh, n=n, limit=prof.max_deform_bones, game=self.target_game)
            texts.append(text)
            # Weight cuts, drops and palette overflows always show; merges up to a
            # screenful, the rest go to the console.
            if kind == "merge" and merges_shown >= 8:
                hidden += 1
                continue
            merges_shown += kind == "merge"
            lines.append(('DOT', text))
        if hidden:
            lines.append(('DOT', T("core.port_mapping.loss_more").format(n=hidden)))
        print("[Modding Toolkit] port losses:\n  " + "\n  ".join(texts))
        return lines

    def _source_armature(self):
        """``(armature, error_line)`` for whichever way the source was chosen.

        A .mesh collection is expected to hold exactly one rig.  Two means the
        collection is not what it claims -- several models merged into one, most
        likely -- and porting would silently pick one of them, so it is refused.
        """
        if self.skeleton_only:
            arm = bpy.data.objects.get(self.source_armature)
            if arm is None or arm.type != 'ARMATURE':
                return None, ('INFO', T("core.mesh_port_ops.pick_target"))
            return arm, None

        col = bpy.data.collections.get(self.source_collection)
        if col is None:
            return None, ('INFO', T("core.mesh_port_ops.pick_collection"))
        arms = collection_armatures(col)
        if not arms:
            return None, ('ERROR', T("core.mesh_port_ops.collection_no_armature"))
        if len(arms) > 1:
            return None, ('ERROR', T("core.mesh_port_ops.collection_many_armatures")
                          .format(n=len(arms), names=", ".join(a.name for a in arms[:3])))
        return arms[0], None

    def _preflight(self, context):
        self._lines = []
        self._blocked = True
        self._loss_keys = set()
        arm, err = self._source_armature()
        if err is not None:
            self._lines = [err]
            return

        detected = auto_detect_preset(arm, False, prefer_game=self.source_game)
        if detected:
            mgr = BoneMapManager()
            code = mgr.preset_info.get("game_code") if mgr.load_preset(detected) else None
            if code and self.source_game and code != self.source_game:
                self._lines = [('ERROR', T("core.mesh_port_ops.wrong_source_game").format(
                    found=code, expected=self.source_game))]
                return

        plan, _cross, mapping = self._plan_for(arm, None, shifted=False)
        if plan is None:
            self._lines = [('ERROR', T("core.mesh_port_ops.pick_target"))]
            return

        self._lines.append(('INFO', T("core.mesh_port_ops.stat_plan").format(
            renamed=len(plan.renames), merged=len(plan.merges),
            inserted=len(plan.inserts), kept=len(plan.passthrough))))
        if plan.clashes:
            names = ", ".join(f"{s}->{d}" for s, d in plan.clashes[:3])
            self._lines.append(('ERROR', T("core.mesh_port_ops.name_clash").format(
                n=len(plan.clashes), names=names)))
        if plan.uninsertable:
            self._lines.append(('ERROR', T("core.mesh_port_ops.unplaceable").format(
                n=len(plan.uninsertable),
                names=", ".join(plan.uninsertable[:4]))))
        # Only when it is actually missing.  The line that used to sit here was
        # unconditional, and neither half of it earned its space: the reference
        # dropdown is built by scanning the shipped assets, so there is always one
        # selected unless the install is broken, and the "run REE to T-Pose on both
        # rigs first" half stopped being true five commits after it was written --
        # the port T-poses throwaway copies itself.  Following it meant running a
        # rest-level change on your own rig for nothing.
        cross_convention = not (in_family_a(self.target_game)
                                and in_family_a(self.source_game))
        if cross_convention and (not self.reference_skeleton
                                 or self.reference_skeleton == "NONE"):
            self._lines.append(('ERROR', T("core.mesh_port_ops.need_reference")))
        counts = mapping.counts()
        self._lines.append(('INFO', T("core.port_mapping.stat_mapping").format(
            role=counts.get(port_mapping.ROLE, 0) + counts.get(port_mapping.FALLBACK, 0),
            preset=counts.get(port_mapping.PRESET, 0),
            other=sum(counts.get(k, 0) for k in (port_mapping.EXACT, port_mapping.NAME,
                                                  port_mapping.POSITION)),
            merged=counts.get(port_mapping.MERGE, 0), added=counts.get(port_mapping.ADD, 0))))
        if mapping.families:
            self._lines.append(('INFO', T("core.port_mapping.families").format(
                src=mapping.families[0], dst=mapping.families[1])))
        else:
            self._lines.append(('ERROR', T("core.port_mapping.no_roles")))
        if mapping.conflicts:
            self._lines.append(('INFO', T("core.port_mapping.conflict").format(
                n=len(mapping.conflicts),
                names=", ".join(f"{c.source}->{c.chosen}" for c in mapping.conflicts[:4]))))
        if _reference_sidecar(self.target_game, self.reference_skeleton) is None:
            self._lines.append(('INFO', T("core.port_mapping.unchecked")))
        losses = self._losses(arm, plan)
        listed = {key for key, _k, _d in losses}
        losses += [l for l in _UNLISTED.get(self._unlisted_key(arm), ())
                   if l[0] not in listed]
        self._loss_keys = {key for key, _k, _d in losses}
        self._lines.extend(self._loss_lines(losses))
        if plan.ok:
            self._lines.append(('CHECKMARK', T("core.mesh_port_ops.all_resolved")))
        self._blocked = not plan.ok

    # ── execute ────────────────────────────────────────────────────────────────

    def execute(self, context):
        arm, err = self._source_armature()
        if err is not None:
            self.report({'ERROR'}, err[1])
            return {'CANCELLED'}

        # What the dialog listed, recomputed here the same way: the approval covers
        # exactly this list.  Checked before anything is copied.
        plan, _cross, _mapping = self._plan_for(arm, None, shifted=False)
        if plan is None:
            self.report({'ERROR'}, T("core.mesh_port_ops.pick_target"))
            return {'CANCELLED'}
        self._origin_key = self._unlisted_key(arm)
        self._approved = {key for key, _k, _d in self._losses(arm, plan)}
        self._approved |= {l[0] for l in _UNLISTED.get(self._origin_key, ())}
        if self._approved and not self.accept_losses:
            self.report({'ERROR'}, T("core.port_mapping.need_accept"))
            return {'CANCELLED'}

        # Everything below either writes through bpy.data directly (new
        # collections, duplicated armatures/meshes, the probe's removal) or
        # calls sub-operators -- mode_set, modder.ree_to_tpose -- that push
        # their own undo step regardless of this operator's bl_options.  Left
        # on, a Ctrl+Z after the port lands on one of those mid-run steps: a
        # half-renamed, half-corrected rig that was never a valid standalone
        # scene state, and restoring it is what crashes Blender.  Suppressing
        # global undo for the run makes a later Ctrl+Z skip over the whole
        # port instead, matching the "runs once, not undoable" contract this
        # operator already declares by leaving 'UNDO' out of bl_options.
        prefs = context.preferences.edit
        undo_was_on = prefs.use_global_undo
        prefs.use_global_undo = False
        try:
            return self._execute_port(context, arm)
        finally:
            prefs.use_global_undo = undo_was_on

    def _execute_port(self, context, arm):
        # Copy unless told otherwise. The meshes come too: merging supernumerary
        # bones moves vertex groups, which live on the mesh, so an armature-only
        # copy would have nothing to transfer the weights on.
        if self.replace_original:
            return self._port(context, arm)
        copy_col = None
        if self.skeleton_only:
            arm = _armature_only_copy(arm)
            arm.name = f"{arm.name.replace('_probe', '')}_{self.target_game}"
            arm.data.name = arm.name
        else:
            col = bpy.data.collections.get(self.source_collection)
            if col is not None:
                arm = duplicate_mesh_collection(col, arm, self.target_game)
                copy_col = arm.users_collection[0]
            else:
                arm = bone_utils.duplicate_armature_with_meshes(
                    arm, f"{arm.name}_{self.target_game}")
        # The copy has to exist before the plan can be checked -- the plan is built
        # on it -- so every refusal in _port would otherwise leave a half-made second
        # model in the scene.  Global undo is off for the run; nothing else takes it
        # back.
        try:
            result = self._port(context, arm)
        except Exception:
            _discard_copy(arm, copy_col)
            raise
        if 'CANCELLED' in result:
            _discard_copy(arm, copy_col)
        return result

    def _port(self, context, arm):
        """_port_steps, plus taking the origin shift back if it does not finish.

        The shift is applied before any validation, so on "Replace the Original"
        every refusal below (blocked plan, missing reference, pose mismatch,
        unbacked splits) used to leave the user's own rig moved by the origin
        offset (1.0468 m for an MHRS pair) -- with global undo off for the run, so
        nothing took it back.  A copy needs no such care: it is discarded whole.

        An RE9 rig RE Mesh Editor showed in converted axes goes back to RE9's file
        axes first, so everything below sees an ordinary RE9 rig and applies RE9's C
        exactly once.  Treating it as family A instead was measured and rejected: a
        bone REME left upright (no table entry, not coaxial -- ``L_Wep`` on the RE9
        reference) has no RE9 orientation left to derive from, and came out 79.8
        degrees off the unconverted rig's port.  Undone on a refusal, like the shift.
        """
        from .pose_ops import _has_reme_re9_axes

        dz = origin_shift(self.source_game, self.target_game)
        converted = (revert_reme_axes(arm)
                     if self.source_game == "RE9" and _has_reme_re9_axes(arm) else None)
        result = {'CANCELLED'}
        try:
            result = self._port_steps(context, arm)
        finally:
            if 'CANCELLED' in result and self.replace_original:
                if dz:
                    _translate_rig(arm, -dz)
                if converted:
                    _set_reme_axes(arm, converted)
        return result

    def _port_steps(self, context, arm):
        # Into the target's rig frame before anything measures against the
        # reference, which is imported in that frame.  Nothing downstream actually
        # depends on the order -- the insert rules are origin-agnostic (colocate and
        # midpoint anchor on the *model's* own bones, ref_offset takes the
        # reference's parent-relative offset) and the correction derivation only
        # reads rotations -- but "already in the target frame" is the assumption a
        # later reader will make, so make it true as early as possible.
        dz = origin_shift(self.source_game, self.target_game)
        if dz:
            _translate_rig(arm, dz)

        ref_arm = None
        probe = None
        if self.reference_skeleton and self.reference_skeleton != "NONE":
            ref_arm = import_reference_armature(_REF_DIRS.get(self.target_game, ""),
                                                self.reference_skeleton)
        # Its rest frames as imported: the T-pose overwrites the feet and hands, and
        # the re-framing step compares those on what they were before.
        ref_rest = port_frames.rest_frames(ref_arm) if ref_arm is not None else None
        try:
            plan, cross, _mapping = self._plan_for(arm, ref_arm)
            if plan is None:
                self.report({'ERROR'}, T("core.mesh_port_ops.pick_target"))
                return {'CANCELLED'}
            if not plan.ok:
                self.report({'ERROR'}, T("core.mesh_port_ops.blocked").format(
                    detail="; ".join(plan.uninsertable)))
                return {'CANCELLED'}

            cross_convention = in_family_a(self.source_game) != in_family_a(self.target_game)
            correction_set = None
            if cross_convention:
                if ref_arm is None:
                    self.report({'ERROR'}, T("core.mesh_port_ops.need_reference"))
                    return {'CANCELLED'}
                # C is measured on throwaway copies, never on the user's rig.  The
                # derivation needs both rigs in the same physical pose, and the only
                # way to arrange that is to T-pose them -- but T-posing re-poses the
                # mesh, and a port must leave the mesh alone.  C is a local axis
                # relabel and therefore pose-independent, so measuring it on a T-posed
                # probe and applying it to the rig as it stands is exact.
                probe = _armature_only_copy(arm)
                _tpose(context, probe)
                _tpose(context, ref_arm)
                correction_set = derive_bone_correction(
                    probe, ref_arm, cross,
                    table=_fallback_table(self.source_game, self.target_game, cross),
                    tolerance_deg=DEFAULT_TOLERANCE_DEG,
                    src_game=self.source_game, dst_game=self.target_game)
                # Helpers and torso bones have no trustworthy C of their own; give
                # them their nearest corrected ancestor's, checked per bone.  Without
                # this the rig comes out half-converted: MHWilds' _HJ_ helpers keep
                # pointing the old way while the base bones they ride on re-point.
                expand_corrections(
                    correction_set,
                    {b.name: (b.parent.name if b.parent else None)
                     for b in probe.data.bones},
                    {b.name: b.matrix_local.to_3x3() for b in probe.data.bones},
                    {b.name: b.matrix_local.to_3x3() for b in ref_arm.data.bones},
                    cross)
                bpy.data.objects.remove(probe, do_unlink=True)
                probe = None
                if correction_set.pose_mismatch_suspected:
                    # Over half the bones failed the signed-permutation gate, which
                    # means the two rigs are not in the same physical pose -- the
                    # derivation's precondition.  Running modder.ree_to_tpose on both
                    # fixes it (measured: 11 derived before, 39 after).
                    self.report({'ERROR'}, T("core.mesh_port_ops.pose_mismatch").format(
                        rejected=len(correction_set.rejected)))
                    return {'CANCELLED'}

            if plan.splits_unbacked:
                # 权重会落到没有骨骼驱动的顶点组上：形变为零，而且要等到进游戏才看得
                # 出来。宁可拦下，不写这种文件。
                self.report({'ERROR'}, T("core.mesh_port_ops.split_unbacked").format(
                    n=len(plan.splits_unbacked),
                    names=", ".join(plan.splits_unbacked[:4])))
                return {'CANCELLED'}

            # Nothing lossy that the user was not shown.  The dialog read the
            # reference's bone table; the reference itself only differs from it if
            # the table is stale or missing.
            approved = getattr(self, "_approved", None)
            if approved is not None:
                new = [l for l in self._losses(arm, plan) if l[0] not in approved]
                if new:
                    _UNLISTED[getattr(self, "_origin_key", None)] = new
                    self.report({'ERROR'}, T("core.port_mapping.loss_changed").format(
                        names="; ".join(f"{l[1]} {', '.join(map(str, l[0][1:]))}"
                                        for l in new[:4])))
                    return {'CANCELLED'}

            # The rig was T-posed before the port; the reference has to be too, before
            # the inserted bones copy its directions and ref_offset offsets.  Read as
            # imported (MHWilds' reference is in A-pose), the inserted arm helpers came
            # out 42-47 deg off on a T-posed rig.  Already done when the convention
            # changed (the C derivation needs it).
            if ref_arm is not None and not cross_convention:
                _tpose(context, ref_arm)

            base_names = set(cross.mapping.values()) | {n for n, _r, _a in plan.inserts}
            reframe = None
            if ref_arm is not None:

                def reframe(rig):
                    # The target frames come from the skeleton spec.  A reference
                    # it has no entry for (one the user added) is measured on the
                    # reference, T-posed above.
                    frames = port_frames.spec_reference_frames(self.target_game,
                                                               self.reference_skeleton)
                    if frames is None:
                        frames = port_frames.ReferenceFrames(
                            port_frames.measure_reference(ref_arm, ref_rest))
                    return port_frames.match_reference_frames(context, rig, frames, _tpose)
            counts = execute_port(arm, plan, ref_arm, correction_set, base_names,
                                  ref_model.load_base_bones(self.target_game),
                                  reframe=reframe)
            arm.data[PORT_TARGET_PROP] = self.target_game
            # Merges and splits add influences per vertex; the target's export limit
            # (RE4 8, MHWS 12) is applied here, the same way the export autofix does,
            # so what the user sees after the port is what will be written.
            from . import export_autofix
            limit = _target_profile(self.target_game).max_weights_per_vertex
            for obj in pose_bake.attached_meshes(arm):
                if obj.type == 'MESH':
                    export_autofix._clean_weights(obj, limit)
            if self.target_game == "RE9":
                # The port above put the rig in RE9's file axes, as it always has.
                # Where the installed REME can convert them back on export, show it
                # the way that REME imports RE9 -- the file comes out the same.
                axes_mod = reme_re9_axes_module()
                if axes_mod is not None:
                    convert_to_reme_axes(arm, axes_mod)
        finally:
            if ref_arm is not None:
                bpy.data.objects.remove(ref_arm, do_unlink=True)
            # Only still set when _tpose or derive_bone_correction raised.
            if probe is not None:
                bpy.data.objects.remove(probe, do_unlink=True)

        msg = T("core.mesh_port_ops.done").format(
            game=self.target_game, name=arm.name, **counts)
        if counts.get("split"):
            msg += " " + T("core.mesh_port_ops.twist_split").format(n=counts["split"])
        # 降级钳位是真丢信息：目标链在源骨的位置上没有成员，最低只能到某个 t，
        # 残余滚转算得出来就该报出来，不能静默做掉。
        clamped = [(c["bone"], c["roll_residual"])
                   for rep in (self._twist_reports or {}).values()
                   for c in rep.get("clamped", ())]
        if clamped:
            worst = max(abs(r) for _b, r in clamped)
            msg += " " + T("core.mesh_port_ops.twist_clamped").format(
                n=len(clamped), residual=round(worst, 3),
                names=", ".join(b for b, _r in clamped[:3]))
        frames = counts.get("frames") or {}
        if frames:
            names = sorted(frames)
            msg += " " + T("core.mesh_port_ops.reframed").format(
                n=len(names), names=", ".join(names[:6]) + (" ..." if len(names) > 6 else ""))
            print("[Modding Toolkit] reference frames (deg): "
                  + ", ".join(f"{n} {frames[n]}" for n in names))
        jcns = port_frames.jcns_references(frames)
        if jcns:
            msg += " " + T("core.mesh_port_ops.reframed_jcns").format(
                names=", ".join(f"{b} ({', '.join(c)})" for b, c in sorted(jcns.items())[:4]))
        if clamped or jcns or (correction_set is not None and correction_set.rejected):
            if correction_set is not None and correction_set.rejected:
                msg += " " + T("core.mesh_port_ops.rejected").format(
                    n=len(correction_set.rejected),
                    names=", ".join(b for b, _t, _d in correction_set.rejected[:4]))
            self.report({'WARNING'}, msg)
        else:
            self.report({'INFO'}, msg)
        return {'FINISHED'}


classes = [MODDER_OT_PortMeshCrossGame]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
