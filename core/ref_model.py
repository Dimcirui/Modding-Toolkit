"""Reference-model import: which model each game has, and what "merge" means on it.

A reference model is a vanilla body straight from the game -- the thing you rig
against, measure against, and port onto.  Every game ships one somewhere different,
so the table below is the single place that knows where:

===== ====================================== ===========================================
game  source                                 how it is read
===== ====================================== ===========================================
MHWI  assets/mhwi/body/                      MHW Model Editor's MOD3 importer
MHWS  assets/reference_skeletons/mhws/       Blender's FBX importer
MHRS  assets/mhrs/shadow/                    RE Mesh Editor's mesh importer
RE4   assets/reference_skeletons/re4/        Blender's FBX importer
RE9   assets/reference_skeletons/re9/        Blender's FBX importer
DMC5  assets/reference_skeletons/dmc5/       Blender's FBX importer
===== ====================================== ===========================================

Only MHWS/RE4/RE9/DMC5 are FBX.  MHWI and MHRS are the games' own native model files,
bundled as-is and read by the addon that understands them, because FBX cannot carry
them intact: Blender's FBX exporter serialises an *array* custom property to a
string, and MOD3 keeps one (``Mod3_Mesh_Unkn``, an int array).  Measured on the
bundled body -- the three scalar ``Mod3_Mesh_*`` properties and both per-bone
properties survive a round trip, but that one comes back as ``"[0, 0, 0, 48]"``, and
MHW Model Editor's exporter then dies writing it (``struct.error: required argument
is not an integer``).  Bone lengths are lost too, which does *not* matter: MOD3
export never reads them, and the importer synthesises the tail from the head.

So the dependency for these two is on the *importer*, never on another addon for
the model itself.  MHWI users already need MHW Model Editor to export their mods,
so this costs them nothing and drops the previous dependency on Modder Batch Tool.

DMC5 was the other native-file case: its player bodies are ``.mesh`` and RE Mesh
Editor reads the whole thing -- mesh, armature and all.  Those were shipped as the
game's own files, byte-identical to the unpacked originals.  It is FBX now, for
size rather than capability: four vanilla bodies are 35 MB, and a reference model
only has to carry the skeleton plus a recognisable silhouette.  Decimating every
mesh at 0.5 brings them to 38k-48k triangles each (22.7 MB total) with the bones
untouched -- the rig is the part that matters for aligning, and it is unchanged.

The facial merge does not apply to DMC5: its facial rig is a *separate head
skeleton*, not a subtree of the body, so there is nothing on this rig for it to
collapse (``has_facial_rig``).  The auxiliary merge does apply, and DMC5 is the one
game here where it is genuinely destructive: its ``fbxskel`` carries the joint
skeleton only (64 bones on pl0100, against MHWilds' close-to-full-body 224), so on
an imported vanilla body every cloth, hair and physics bone counts as auxiliary.
``assets/native_skeletons/base_bones.json`` carries that warning on the entry
itself, and the option stays off by default.  The T-pose switch is live too:
``core/pose_ops.py`` already carries a DMC5 bone list, so this costs nothing here.

MHWI and MHRS get no post-import options: their bodies have no facial rig and no
auxiliary bones, and both ship in T-pose, so every switch below would be a no-op.

**The two merges.**  Both answer "collapse these bones into the nearest bone that
survives, taking their weights with them", which is the algorithm MBT uses on MHWilds
facial bones and which ``games/mhws/operators.py`` already carries.  They differ only
in which bones are doomed:

* **facial** -- everything under the game's facial root.  MHWilds is listed explicitly
  instead (``_MHWS_FACIAL_MERGE_BONES``, ported from MBT) because its facial rig is
  not one clean subtree.
* **auxiliary** -- every bone the game's *native* skeleton does not have.  The base
  sets are read from the real skeleton files shipped in ``assets/`` and baked into
  ``assets/native_skeletons/base_bones.json`` (MHWS 224 bones, RE4 137, RE9 85), so
  the rule needs no hand-maintained list of helpers.

Auxiliary merging deliberately **excludes the facial subtree**, even though those
bones are absent from the base skeletons too (measured: MHWilds' bonesystem skeleton
has no ``HeadAll_SCL``, no ``fcParam_*``, no ``*_LOD0*``).  Without that exclusion,
ticking only "merge auxiliary" would silently take the whole face with it, and the two
checkboxes would not be independent.

MHWS needs one extra source.  Its native ``bonesystem`` skeleton *contains* the 137
``_HJ_`` helpers (measured: 224 bones, ``Hip_HJ_00`` and friends among them), so "not
in the native skeleton" finds only 5 bones on the reference body and the option would
be a no-op.  What "auxiliary" means for MHWilds is precisely what its bone preset
already registers under ``aux``, so that list is added for MHWS -- and only for MHWS,
because elsewhere ``aux`` holds genuine native joints (RE9's ``L_Leg_Foot`` and
``L_Hand_Palm`` are real bones; merging them would break the rig).

MHRS and MHWI have no native skeleton file here either, which is consistent with them
having no auxiliary bones to merge in the first place.

This module holds no ``bpy`` so the merge planning is unit-testable offline.
"""

import json
import os
import re

#: ``(identifier, label_key, kind, payload)`` per game, in dropdown order.
#:
#: kind ``fbx``    -- payload is ``(reference_skeletons subdir, filename)``
#: kind ``remesh`` -- payload is a repo-relative path, imported through RE Mesh Editor
#: kind ``mod3``   -- payload is a repo-relative path, imported through MHW Model Editor
#: kind ``mbt``    -- payload is a Modder Batch Tool operator id.  Unused since MHWI's
#:                    bodies were bundled; kept because it is the only way to reach a
#:                    model this repo cannot ship.
MODELS = {
    "MHWI": [
        ("female", "core.ref_model.female", "mod3", "assets/mhwi/body/f_mesh.mod3"),
        ("male", "core.ref_model.male", "mod3", "assets/mhwi/body/m_mesh.mod3"),
    ],
    "MHWS": [
        ("female", "core.ref_model.female", "fbx", ("mhws", "MHWilds_Female.fbx")),
    ],
    # FBX rather than the .mesh these were converted from: the mesh route needs RE
    # Mesh Editor installed and the FBX route needs nothing, and the same file then
    # doubles as the cross-game port's reference skeleton
    # (assets/reference_skeletons/mhrs/).  Verified round-trip against the .mesh --
    # bone heads and orientations are bit-identical, only bone *lengths* shorten,
    # which is what every shipped .fbx reference already does (MHWilds_Female.fbx
    # has the same signature) and what every consumer is insensitive to: they take
    # the tail as a direction and normalise it.
    "MHRS": [
        ("female", "core.ref_model.female", "fbx", ("mhrs", "f_shadow.fbx")),
        ("male", "core.ref_model.male", "fbx", ("mhrs", "m_shadow.fbx")),
    ],
    "RE4": [
        ("leon", None, "fbx", ("re4", "leon.fbx")),
        ("ada", None, "fbx", ("re4", "ada.fbx")),
        ("ashley", None, "fbx", ("re4", "ashley.fbx")),
    ],
    "RE9": [
        ("leon", None, "fbx", ("re9", "leon.fbx")),
        ("grace", None, "fbx", ("re9", "grace.fbx")),
    ],
    # The four playable characters.  No label keys: these are character names and
    # ``ident.capitalize()`` already spells them ("Dante", "Nero", "V", "Vergil"),
    # so nothing needs translating.
    #
    # Single versions only, unlike the rest of the games here -- these are the
    # bodies the game ships, there is no second spelling to choose between.
    #
    # FBX since the reference models stopped shipping as the game's own .mesh:
    # every mesh decimated at 0.5, bones untouched (see the module docstring).
    "DMC5": [
        ("dante", None, "fbx", ("dmc5", "dante.fbx")),
        ("nero", None, "fbx", ("dmc5", "nero.fbx")),
        ("v", None, "fbx", ("dmc5", "v.fbx")),
        ("vergil", None, "fbx", ("dmc5", "vergil.fbx")),
    ],

    # The vanilla ch001_00_00 body the cross-game port measures against, doubling as
    # the reference model the way MHRS's shadow FBXs do.
    "ONI": [
        ("musashi", None, "fbx", ("oni", "musashi.fbx")),
    ],
}

#: Root of the facial rig per game.  Everything **below** it merges into it.
#: MHWS is absent on purpose: its list is explicit, see the module docstring.
FACIAL_ROOTS = {
    "RE4": "FacialDef_Face",
    "RE9": "FacialJnt_Face",
}


def has_facial_rig(game_code):
    """Whether the facial merge means anything for this game's reference body.

    MHWilds is listed by name because its facial bones are an explicit list rather
    than one clean subtree (see the module docstring), and the rest answer through
    ``FACIAL_ROOTS``.  A game with neither -- DMC5, whose face is a separate head
    skeleton -- would otherwise get a checkbox that runs, finds nothing and reports
    success, which is the thing this module refuses to do.
    """
    return game_code == "MHWS" or game_code in FACIAL_ROOTS

#: Games whose reference model needs no post-import options at all, so the dialog
#: shows none.  Neither body carries a facial rig, and both are authored in T-pose
#: already (MHRS shares MHWI's rest frame exactly -- measured 2026-08-16), so the
#: facial and T-pose switches are no-ops for both.
#:
#: The auxiliary switch is a no-op for MHWI, which ships no native skeleton.  It is
#: **not** obviously one for MHRS: its 79 base bones do include ``_W`` helpers and
#: ``_T`` twists.  MHRS stays here anyway, deliberately -- offering the merge on a
#: 79-bone rig is a product decision nobody has made, and the reference body is
#: imported to be measured against, not to be edited down.  Revisit on purpose,
#: not as a side effect of the native skeleton landing.
#:
#: ONI joins for the same reasons as MHWI: no native bone table to define
#: "auxiliary" against, and its reference body (ch001_00_00) carries no facial rig
#: -- the head is a separate part.
OPTIONLESS_GAMES = frozenset({"MHWI", "MHRS", "ONI"})


def _assets_dir():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "assets")


def load_base_bones(game_code):
    """The game's native bone names, or None when no native skeleton is shipped.

    Built by reading the real skeleton files (``.fbxskel`` / ``.skeleton`` /
    ``.refskel``, all readable through RE Mesh Editor's fbxskel importer) and pooling
    every bone they declare -- see the JSON's own ``sources`` entry for which files
    and how many bones each contributed.
    """
    path = os.path.join(_assets_dir(), "native_skeletons", "base_bones.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return None
    entry = data.get(game_code)
    if not entry:
        return None
    return set(entry.get("bones", ()))


def descendants(parents, root):
    """Every bone under *root* in a ``{bone: parent_or_None}`` map, root excluded."""
    children = {}
    for name, parent in parents.items():
        if parent is not None:
            children.setdefault(parent, []).append(name)
    out, stack = set(), list(children.get(root, ()))
    while stack:
        name = stack.pop()
        if name in out:
            continue
        out.add(name)
        stack.extend(children.get(name, ()))
    return out


def plan_merges(parents, doomed):
    """``[(keep, delete), ...]`` -- each doomed bone merges into its nearest surviving
    ancestor.

    Walking up rather than deleting outright is what keeps the weights: a doomed bone
    hands its vertex groups to the bone that stays, which for a facial or helper bone
    is the joint that actually moves that flesh.  A doomed bone whose ancestors are
    all doomed too resolves to the first survivor above them, and one with no
    surviving ancestor at all is left alone -- deleting it would drop weights on the
    floor.
    """
    pairs = []
    for name in sorted(doomed):
        if name not in parents:
            continue
        keep = parents.get(name)
        while keep is not None and keep in doomed:
            keep = parents.get(keep)
        if keep is None:
            continue
        pairs.append((keep, name))
    return pairs


def facial_doomed(game_code, parents, mhws_list=()):
    """Bones the facial merge should collapse, for *game_code*."""
    if game_code == "MHWS":
        return {n for n in mhws_list if n in parents}
    root = FACIAL_ROOTS.get(game_code)
    if not root or root not in parents:
        return set()
    return descendants(parents, root)


#: 辅助骨槽位键的形状。权威定义在 ``core.skeleton_spec.AUX_PARTS``（bone_mapper 转引）；这里重写一遍
#: 是因为 bone_mapper 顶层 import bpy，而本模块要能脱离 Blender 加载。
#: ``tests/test_ref_model.py`` 有一条断言盯着两者一致，改了哪边都会被拦下。
#: 槽位键的 main 也算辅助骨——迁移之前 L_Palm、扭转骨这些就写在父段的 aux 里，
#: 搬进槽位后如果只读 aux，"合并辅助骨"会静默漏掉它们。
_AUX_SLOT_KEY = re.compile(
    r'^(?:upperarm|forearm|thigh|shin)_twist_\d\d_[LR]$'
    r'|^(?:palm|elbow|knee|instep|toe_end)_[LR]$')


def preset_aux_bones(game_code):
    """The bone preset's ``aux`` names for *game_code*, or an empty set.

    Only consulted for MHWS -- see the module docstring for why the same list would
    be actively wrong for the other games.
    """
    if game_code != "MHWS":
        return set()
    from . import skeleton_spec
    resolved = skeleton_spec.target_mappings("mhws.json")
    if resolved is not None:
        data = resolved[1]
    else:
        path = os.path.join(_assets_dir(), "presets", "bone", "mhws.json")
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f).get("mappings", {})
        except Exception:
            return set()
    return {n for k, entry in data.items()
            for n in (list(entry.get("aux", ()))
                      + (list(entry.get("main", ())) if _AUX_SLOT_KEY.match(k) else []))}


def aux_doomed(game_code, parents, mhws_list=()):
    """Bones the auxiliary merge should collapse: everything the native skeleton does
    not have (plus MHWilds' preset helpers), minus the facial rig, which the other
    option owns."""
    base = load_base_bones(game_code)
    if base is None:
        return None                      # no native skeleton shipped for this game
    facial = facial_doomed(game_code, parents, mhws_list)
    facial_root = FACIAL_ROOTS.get(game_code)
    keep_out = set(facial) | ({facial_root} if facial_root else set())
    if game_code == "MHWS":
        keep_out |= {n for n in mhws_list}
    helpers = preset_aux_bones(game_code)
    return {n for n in parents
            if (n not in base or n in helpers) and n not in keep_out}
