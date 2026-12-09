"""Each RE Engine game's skeleton as a spec: part -> bone name, over one shared
part vocabulary.

Phase 5 replaces the per-game bone presets with these specs, generated on demand
from a generic skeleton (docs/phase5-design.md).  A spec's part -> bone table is
its own file, assets/skeleton_specs/<game>_mapping.json (step 4, seeded from the
bone preset by scripts/gen_spec_mappings.py): every entry's ``main`` and ``aux``,
and :attr:`SkeletonSpec.bones` is each entry's ``main[0]``.  It is what a port
targets; the game's bone preset is read only when the user has edited it, as an
override (:func:`target_mappings`).

The spec also holds what is measured rather than derived: each bundled reference
skeleton's body-bone frames (:func:`reference_frames`), which the cross-game port
gives a ported rig (core/port_frames.py).

And the structure generating a skeleton needs (:func:`structure`, step 3a): the
hierarchy, the chains between parts, the extra bones the census keeps, and where
each twist bone sits on its segment.

And the generic skeleton (:func:`generic`, step 3b): one default human by part,
the fallback proportions when a source model gives none.

The part names are the standard keys the presets already use (decision 1), so a
user's own preset needs no change:

    CORE_PARTS       the 52 keys bone recognition scores on (bone_mapper's
                     ``STANDARD_BONE_NAMES``)
    AUX_PARTS        the 50 auxiliary slots -- twist bones and joint helpers --
                     kept out of the score (bone_mapper's ``AUX_BONE_NAMES``)
    GENERATED_PARTS  parts the generic skeleton adds that no preset names yet:
                     the root, a second neck joint, and a head-top reference

This module imports nothing from Blender.
"""

import json
import os
import re
from dataclasses import dataclass
from types import MappingProxyType

from . import game_profile

#: The 52 parts recognition scores on.  Order is the traversal order (torso,
#: arms, legs, fingers), which callers rely on.
CORE_PARTS = (
    "pelvis", "spine_01", "spine_02", "spine_03", "neck", "head",
    "clavicle_L", "upperarm_L", "forearm_L", "hand_L",
    "clavicle_R", "upperarm_R", "forearm_R", "hand_R",
    "thigh_L", "shin_L", "foot_L", "toe_L",
    "thigh_R", "shin_R", "foot_R", "toe_R",
    "thumb_01_L", "thumb_02_L", "thumb_03_L",
    "index_01_L", "index_02_L", "index_03_L",
    "middle_01_L", "middle_02_L", "middle_03_L",
    "ring_01_L", "ring_02_L", "ring_03_L",
    "pinky_01_L", "pinky_02_L", "pinky_03_L",
    "thumb_01_R", "thumb_02_R", "thumb_03_R",
    "index_01_R", "index_02_R", "index_03_R",
    "middle_01_R", "middle_02_R", "middle_03_R",
    "ring_01_R", "ring_02_R", "ring_03_R",
    "pinky_01_R", "pinky_02_R", "pinky_03_R",
)


def _aux_parts():
    # Twist slots numbered proximal to distal, up to five per segment (SF6's
    # L_ForeArm_1..5 is the most measured); then the joint helpers.
    out = []
    for side in ("L", "R"):
        for seg in ("upperarm", "forearm", "thigh", "shin"):
            for i in range(1, 6):
                out.append("%s_twist_%02d_%s" % (seg, i, side))
    for side in ("L", "R"):
        for joint in ("palm", "elbow", "knee", "instep", "toe_end"):
            out.append("%s_%s" % (joint, side))
    return tuple(out)


#: The 50 auxiliary slots, outside the recognition score.
AUX_PARTS = _aux_parts()

#: The core part each auxiliary slot belongs to: a twist bone to its segment, the
#: palm to the hand, the elbow to the forearm, the knee to the shin, the instep and
#: toe end to the foot and toe -- their parents in a real skeleton.
AUX_PARENT = {}
for _k in AUX_PARTS:
    _m = re.match(r'^(upperarm|forearm|thigh|shin)_twist_\d+_([LR])$', _k)
    if _m:
        AUX_PARENT[_k] = "%s_%s" % (_m.group(1), _m.group(2))
        continue
    _j, _s = _k.rsplit("_", 1)
    AUX_PARENT[_k] = {"palm": "hand", "elbow": "forearm", "knee": "shin",
                      "instep": "foot", "toe_end": "toe"}[_j] + "_" + _s
del _k, _m, _j, _s

#: Parts the generic skeleton adds (phase 5 step 3).  No preset carries them, so
#: no derived spec does either.
GENERATED_PARTS = ("root", "neck_02", "head_top")

PARTS = CORE_PARTS + AUX_PARTS + GENERATED_PARTS


@dataclass(frozen=True, eq=False)
class SkeletonSpec:
    """One game's skeleton.

    *code*       the game code.
    *bones*      part -> bone name, read-only; only the parts the game has.
    *bone_axes*  the profile's ``bone_axes`` (``game_profile.BONE_AXES``).
    *source*     the bone preset the table was seeded from, and which a user's
                 edit of it overrides (:func:`target_mappings`).
    """
    code: str
    bones: object
    bone_axes: str
    source: str

    def __post_init__(self):
        bones = dict(self.bones)
        unknown = sorted(set(bones) - set(PARTS))
        if unknown:
            raise ValueError(f"spec {self.code!r}: parts outside the vocabulary: {unknown}")
        if not all(isinstance(v, str) and v for v in bones.values()):
            raise ValueError(f"spec {self.code!r}: every part needs a bone name")
        object.__setattr__(self, "bones", MappingProxyType(bones))

    def part_of(self, bone_name):
        """The part *bone_name* fills, or None."""
        for part, name in self.bones.items():
            if name == bone_name:
                return part
        return None


_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _preset_dir():
    return os.path.join(_ROOT, "assets", "presets", "bone")


def bones_from_preset(path):
    """part -> ``main[0]`` of every entry in the bone preset at *path*."""
    with open(path, encoding="utf-8") as f:
        mappings = json.load(f).get("mappings", {})
    return {part: entry["main"][0] for part, entry in mappings.items()
            if isinstance(entry, dict) and entry.get("main")}


# ── target mapping (phase 5 step 4) ────────────────────────────────────────────
#
# A REE game's target mapping is its spec file.  The bone preset it was seeded
# from still ships, as the file users edit; an edited copy -- one whose hash is in
# no version we shipped (core/preset_guard.py) -- overrides the spec part by part,
# and an untouched one is not read (decision 2).  A part the user deleted from the
# file stays as the spec has it.  Non-REE targets (MHWI, RE6, HD2, SF6, ...) are
# not specs and are read from their preset as before.

_MAPPING_CACHE = {}
_HASHES = []


def _mapping_path(code):
    return os.path.join(_ROOT, "assets", "skeleton_specs", code.lower() + "_mapping.json")


def mapping_file(code):
    """*code*'s spec mapping file as a dict (``preset``, ``preset_info``,
    ``mappings``), ``{}`` when the game has none."""
    if code not in _MAPPING_CACHE:
        data = {}
        try:
            with open(_mapping_path(code), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            pass
        _MAPPING_CACHE[code] = data
    return _MAPPING_CACHE[code]


def _shipped_hashes():
    if not _HASHES:
        from . import preset_guard
        _HASHES.append(preset_guard.load_hashes(_ROOT))
    return _HASHES[0]


def preset_user_modified(filename):
    """True when assets/presets/bone/*filename* exists and is not a version we
    shipped.  No hash table means nothing counts as edited."""
    from . import preset_guard
    path = os.path.join(_preset_dir(), os.path.basename(filename))
    if not os.path.isfile(path):
        return False
    return preset_guard.is_user_modified("assets/presets/bone/" + os.path.basename(filename),
                                         path, _shipped_hashes())


def spec_code_for_preset(filename):
    """The REE game whose spec was seeded from bone preset *filename*, or None.

    Answered from the mapping files' own ``preset`` field, not the game
    profiles: loading a preset must not load every profile (a test holds two
    profile registries, and the second would then find its modules taken)."""
    name = os.path.basename(filename or "")
    folder = os.path.join(_ROOT, "assets", "skeleton_specs")
    try:
        files = sorted(f for f in os.listdir(folder) if f.endswith("_mapping.json"))
    except OSError:
        return None
    for f in files:
        code = f[:-len("_mapping.json")].upper()
        data = mapping_file(code)
        if data.get("preset") == name and data.get("mappings"):
            return code
    return None


def target_mappings(filename):
    """``(preset_info, mappings)`` a target bone preset *filename* resolves to, or
    None when it is not a REE game's spec (read the file as before).

    The spec's tables, deep-copied, with an edited preset's ``preset_info`` and
    ``mappings`` laid over them key by key.  An edited file that no longer parses
    is ignored, as the loader would have failed on it."""
    code = spec_code_for_preset(filename)
    if code is None:
        return None
    data = mapping_file(code)
    info = json.loads(json.dumps(data.get("preset_info", {})))
    mappings = json.loads(json.dumps(data.get("mappings", {})))
    if preset_user_modified(filename):
        try:
            with open(os.path.join(_preset_dir(), os.path.basename(filename)),
                      encoding="utf-8") as f:
                user = json.load(f)
        except (OSError, ValueError):
            user = {}
        info.update(user.get("preset_info") or {})
        mappings.update(user.get("mappings") or {})
    return info, mappings


_CACHE = {}


def get(code):
    """*code*'s :class:`SkeletonSpec`, or None for a game without one: MT Framework
    games, and a game whose profile names no bone preset or has no mapping file.  KeyError for a code
    with no profile."""
    if code in _CACHE:
        return _CACHE[code]
    profile = game_profile.get(code)
    spec = None
    mappings = mapping_file(profile.code).get("mappings")
    if profile.engine == game_profile.RE_ENGINE and profile.bone_preset and mappings:
        bones = {part: entry["main"][0] for part, entry in mappings.items()
                 if isinstance(entry, dict) and entry.get("main")}
        spec = SkeletonSpec(code=profile.code, bones=bones,
                            bone_axes=profile.bone_axes, source=profile.bone_preset)
    _CACHE[code] = spec
    return spec


def clear_cache():
    """Forget specs and loaded tables, e.g. after a preset or spec file was edited."""
    _CACHE.clear()
    _MAPPING_CACHE.clear()
    _HASHES.clear()
    _FRAMES_CACHE.clear()
    _STRUCTURE_CACHE.clear()
    _GENERIC.clear()
    _AXES_CACHE.clear()


# ── reference frames (phase 5 step 2) ──────────────────────────────────────────
#
# The frames a port gives the bones a game holds at a tilt (thumbs, clavicles,
# spine, neck, head, and every other body bone off its basis), per bundled
# reference skeleton -- per character, never averaged: RE4's Leon, Ada and Ashley
# differ by up to 16 degrees on the same bone.  Measured by
# scripts/gen_reference_frames.py through core.port_frames.measure_reference; each
# frame is stored relative to ``_REE_ZERO_BASIS @ C``.  One file per game:
# assets/skeleton_specs/<code lower>.json, ``{"references": {file: entry}}``.

_FRAMES_CACHE = {}


def _frames_path(code):
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "assets", "skeleton_specs", code.lower() + ".json")


def reference_frames_table(code):
    """``{reference file: entry}`` for *code*, ``{}`` when the game has no table."""
    if code not in _FRAMES_CACHE:
        path = _frames_path(code)
        table = {}
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                table = json.load(f).get("references", {})
        _FRAMES_CACHE[code] = table
    return _FRAMES_CACHE[code]


def reference_frames(code, ref_file):
    """The stored frames of *code*'s reference skeleton *ref_file* (core.port_frames
    ``measure_reference``'s data), or None when there are none."""
    return reference_frames_table(code).get(ref_file)


# ── bone axes (phase 5, the RE9 C table) ─────────────────────────────────────────
#
# A game whose bone axis convention differs per bone carries a correction C for each:
# the standard T-pose of a bone is ``_REE_ZERO_BASIS @ C``.  Only RE9 has one.  File:
# assets/skeleton_specs/<code lower>_axes.json, ``{"tpose": {bone: C}, "port": {bone: C}}``
# -- ``tpose`` is the bones REE->T-Pose zeroes, ``port`` the extra C the cross-game
# port alone uses (core/pose_ops.py says why they are kept apart).  Each C is a signed
# permutation, rows as nested lists.

_AXES_CACHE = {}


def axes(code):
    """``(tpose, port)`` for *code*: two ``{bone: C}`` dicts of 3x3 row tuples, both
    empty when the game has no per-bone axis convention."""
    if code not in _AXES_CACHE:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "assets", "skeleton_specs", code.lower() + "_axes.json")
        tpose, port = {}, {}
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            def rows(table):
                out = {}
                for bone, m in table.items():
                    c = tuple(tuple(int(v) for v in row) for row in m)
                    if len(c) != 3 or any(len(r) != 3 for r in c) or any(
                            sorted(abs(v) for v in r) != [0, 0, 1] for r in c):
                        raise ValueError(f"{path}: {bone}: not a signed permutation")
                    out[bone] = c
                return out
            tpose, port = rows(data.get("tpose", {})), rows(data.get("port", {}))
        _AXES_CACHE[code] = (tpose, port)
    return _AXES_CACHE[code]


def axes_games():
    """Codes of the games with an axes file."""
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "assets", "skeleton_specs")
    return tuple(sorted(f[:-len("_axes.json")].upper() for f in os.listdir(root)
                        if f.endswith("_axes.json")))


# ── structure (phase 5 step 3a) ────────────────────────────────────────────────
#
# What generating a game's skeleton needs beyond part -> bone name, measured from
# the reference skeletons by scripts/gen_skeleton_structure.py into
# assets/skeleton_specs/<code lower>_structure.json: parents (with per-character
# variants), chains, extras, twists; the script's docstring describes each key.

_STRUCTURE_CACHE = {}


def structure(code):
    """*code*'s structure file as a dict, ``{}`` when the game has none."""
    if code not in _STRUCTURE_CACHE:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "assets", "skeleton_specs", code.lower() + "_structure.json")
        data = {}
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        _STRUCTURE_CACHE[code] = data
    return _STRUCTURE_CACHE[code]


def parents(code):
    """bone -> parent bone ('' for the root) of every bone *code*'s parts name and
    their ancestors; ``{}`` when the game has no structure file."""
    return structure(code).get("parents", {})


# ── generic skeleton (phase 5 step 3b) ─────────────────────────────────────────
#
# One default human by part, no game's bone names: RE4's Leon with the arms
# T-posed, written by scripts/gen_generic_skeleton.py to
# assets/skeleton_specs/generic.json.  Its joints are named by position in a chain
# (spine_01 = the first spine joint in every game), its chains mirror each
# structure file's, so a skeleton is generated by pairing them index by index.

_GENERIC = []


def generic():
    """The generic skeleton as a dict (``joints``, ``parents``, ``chains``,
    ``height``), ``{}`` when the file is missing."""
    if not _GENERIC:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "assets", "skeleton_specs", "generic.json")
        data = {}
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        _GENERIC.append(data)
    return _GENERIC[0]
