"""core/skeleton_roles.py — which bone is which body part, by naming family.

Ported from REasy (seifhassine/REasy, MIT, ``file_handlers/mesh/blender/skeleton_roles.py``
and ``resources/data/skeletons/roles.json``).  REasy runs on Python 3.15 ``lazy import``
and cannot be imported inside Blender, so the logic is restated here without numpy and
the table ships as ``assets/skeleton_roles.json``.  The algorithm is unchanged; the
additions to the table are marked in that file's ``toolkit_notes``.

Why body parts come before names
--------------------------------
A bone name is only meaningful inside its naming family.  SF6's ``L_Knee`` is the
shin; ``L_Toe`` is the ball of the foot in RE4 but the toe tip in MHWilds, where the
ball is ``L_Instep``.  Matching names first maps those to the wrong part.  So each
skeleton is first *resolved*: every family's regex patterns are tried, the family that
claims the most roles wins, and its role table says which bone is the hips, the
spine chain, the left shin, and so on.  Only then are two skeletons paired, role by
role.

Chains
------
``spine``, ``neck`` and the fingers are chains: several bones per role, ordered
proximal first by hierarchy depth inside the chain, then pattern rank, then distance
from the anchor role (hips for the spine, the hand for fingers).  Spine and neck are
*proportional*: a 3-bone spine paired with a 2-bone spine maps by
``found[round(i * scale)]``, so the ends stay the ends (a bone exactly half-way goes
to the lower one).  Fingers are aligned from the tip (a rig without metacarpals drops
the first bone, not the last).
"""

import json
import math
import os
import re
from dataclasses import dataclass

#: The fewest roles a family must claim before a skeleton counts as resolved.
#: Below this a match is a coincidence (``Head`` alone, or a prop rig).
MINIMUM_ROLES = 6

_TABLE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "assets", "skeleton_roles.json")


@dataclass(frozen=True)
class Family:
    name: str
    label: str
    roles: tuple          # ((role key, (compiled pattern, ...)), ...) in claiming order
    normalized: bool


@dataclass(frozen=True)
class RoleTable:
    families: tuple
    chains: frozenset
    proportional: frozenset
    anchors: dict
    fallbacks: dict
    leg: tuple


@dataclass(frozen=True)
class Resolution:
    family: Family
    roles: dict           # role key -> bone names, proximal first

    def bones(self, key):
        return self.roles.get(key, [])

    def role_of(self, name):
        """The role key *name* was claimed for, or ``""``."""
        for key, names in self.roles.items():
            if name in names:
                return key
        return ""


def role_key(role, side=""):
    return f"{role}.{side}" if side else role


def split_key(key):
    role, _, side = key.partition(".")
    return role, side


def _family(data):
    roles = []
    for role, patterns in data["roles"].items():
        sided = any("{side}" in p for p in patterns)
        for side, token in (data["sides"].items() if sided else (("", ""),)):
            compiled = tuple(re.compile(p.replace("{side}", re.escape(token))) for p in patterns)
            roles.append((role_key(role, side), compiled))
    return Family(data["name"], data.get("label", data["name"]), tuple(roles),
                  bool(data.get("normalized")))


def table_from_dict(data):
    return RoleTable(tuple(_family(f) for f in data["families"]), frozenset(data["chains"]),
                     frozenset(data["proportional"]), dict(data.get("anchors", {})),
                     dict(data.get("fallbacks", {})), tuple(data["leg"]))


_TABLE = None


def role_table():
    global _TABLE
    if _TABLE is None:
        with open(_TABLE_FILE, encoding="utf-8") as stream:
            _TABLE = table_from_dict(json.load(stream))
    return _TABLE


def bare_name(name):
    return re.split(r"[:|]", name)[-1]


_RIG_TOKENS = {"def", "deform", "bip", "bip01", "bip001", "valvebiped", "jnt", "joint", "bn"}
_SIDES = {"l": "l", "left": "l", "r": "r", "right": "r"}
_SYNONYMS = {
    "hips": "hip", "pelvis": "hip",
    "upleg": "thigh", "upperleg": "thigh",
    "leg": "shin", "lowerleg": "shin", "calf": "shin", "knee": "shin",
    "arm": "upperarm",
    "lowerarm": "forearm", "elbow": "forearm",
    "clavicle": "shoulder", "collar": "shoulder",
    "toebase": "toe", "toes": "toe",
}


def normalized_name(name):
    """``"<side>|<word>"``: rig prefixes gone, side folded to l/r, synonyms applied.

    ``mixamorig:LeftUpLeg`` and ``Thigh_L`` both become ``l|thigh``.  ``knee`` folds
    to ``shin`` on purpose -- on a generic rig the bone called knee is the lower leg.
    That is exactly why this layer runs *after* the role layer: on RE rigs that also
    have a real ``L_Knee`` joint (MHWilds) the roles have already claimed both.
    """
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", re.split(r"[:|]", name)[-1])
    tokens = [t for t in re.split(r"[^A-Za-z0-9]+", name.lower()) if t and t not in _RIG_TOKENS]
    side = next((t for t in tokens if t in _SIDES), None) if len(tokens) > 1 else None
    if side is not None:
        tokens.remove(side)
    word = "".join(tokens)
    return f"{_SIDES.get(side, '')}|{_SYNONYMS.get(word, word)}"


def _natural(name):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", name)]


def _rank(patterns, form):
    return next((i for i, pattern in enumerate(patterns) if pattern.fullmatch(form)), None)


def resolve(bones, weighted=None, table=None):
    """A :class:`Resolution` for *bones* (objects with ``name``, ``parent``, ``head``), or None.

    Several families may contribute -- some RE4 characters mix RE2 limbs with RE4
    spine and head names -- but only the best-scoring family claims single roles
    first; the others can only extend a chain along the hierarchy it already has.
    *weighted* (name -> vertex count) prefers weighted bones where several match.
    """
    table = table or role_table()
    forms = {False: [(b.name, bare_name(b.name)) for b in bones],
             True: [(b.name, normalized_name(b.name)) for b in bones]}
    scored = []
    for family in table.families:
        matches = {}
        for key, patterns in family.roles:
            found = []
            for name, form in forms[family.normalized]:
                rank = _rank(patterns, form)
                if rank is not None:
                    found.append((rank, name))
            matches[key] = found
        matched = [key for key, found in matches.items() if found]
        scored.append((len(matched), sum(bool(split_key(key)[1]) for key in matched),
                       family, matches))
    scored.sort(key=lambda item: -item[0])
    score, limbs, primary, _matches = scored[0]
    if score < MINIMUM_ROLES or not limbs:
        return None
    return Resolution(primary, _claim([item[3] for item in scored], bones, weighted or {}, table))


def _claim(families, bones, weighted, table):
    by_name = {b.name: b for b in bones}

    def ancestors(name):
        seen, parent = {name}, by_name[name].parent
        while parent in by_name and parent not in seen:
            seen.add(parent)
            yield parent
            parent = by_name[parent].parent

    depth = {name: sum(1 for _ in ancestors(name)) for name in by_name}
    taken, roles, ranks = set(), {}, {}
    for position, matches in enumerate(families):
        for key, candidates in matches.items():
            role, side = split_key(key)
            found = [((position, rank), name) for rank, name in candidates if name not in taken]
            if not found or (key in roles and role not in table.chains):
                continue
            if role in table.chains:
                if key in roles:
                    lineage = set(roles[key])
                    found = [(rank, name) for rank, name in found
                             if lineage & set(ancestors(name))
                             or any(name in set(ancestors(m)) for m in lineage)]
                    if not found:
                        continue
                ranks.update((name, rank) for rank, name in found)
                roles[key] = _chain(roles.get(key, []) + [name for _rank, name in found], ranks,
                                    by_name, ancestors,
                                    _anchor(roles, table.anchors.get(role, ""), side, by_name))
                taken.update(roles[key])
            else:
                best = min(rank for rank, _name in found)
                first = [name for rank, name in found if rank == best]
                roles[key] = [min(first, key=lambda n: (weighted.get(n, 0) <= 0, depth[n],
                                                        _natural(n)))]
                taken.add(roles[key][0])
    return roles


def _anchor(roles, anchor, side, by_name):
    found = roles.get(role_key(anchor, side)) or roles.get(anchor)
    return by_name[found[-1]].head if found else None


def _chain(members, ranks, by_name, ancestors, origin):
    inside = set(members)

    def order(name):
        head = by_name[name].head
        reach = (math.dist(head, origin)
                 if head is not None and origin is not None else 0.0)
        return sum(1 for a in ancestors(name) if a in inside), ranks[name], reach, _natural(name)

    return sorted(members, key=order)


def role_pairs(source, target, table=None):
    """``[(source bone, target bone)]`` for two resolutions (REasy's signature).

    Several sources may share a target -- a knee helper and the shin on a rig with no
    knee joint both land on the shin.  A role the target lacks uses its fallback's
    last bone (toe -> ball -> ankle).
    """
    return [(bone, joint) for bone, joint, _direct in role_pairs_tagged(source, target, table)]


def role_pairs_tagged(source, target, table=None):
    """:func:`role_pairs` with a third field: True when both rigs have the role, False
    when the pair comes from a fallback.  The port trusts the two differently -- a
    fallback means "the target has no such part", which a hand-made preset may know
    better (MHWilds' ``L_Knee`` onto RE4's knee helper rather than its shin)."""
    table = table or role_table()
    pairs = []
    for key, bones in source.roles.items():
        role, side = split_key(key)
        found = target.bones(key)
        if found and role in table.chains:
            if role in table.proportional:
                scale = (len(found) - 1) / (len(bones) - 1) if len(bones) > 1 else 0.0
                pairs.extend((bone, found[_round_half_down(i * scale)], True)
                             for i, bone in enumerate(bones))
                continue
            offset = len(found) - len(bones)
            for i, bone in enumerate(bones):
                if i + offset >= 0:
                    pairs.append((bone, found[i + offset], True))
                else:
                    fallback = _fallback(role, side, target, table)
                    if fallback:
                        pairs.append((bone, fallback, False))
        elif found:
            pairs.append((bones[0], found[0], True))
        else:
            fallback = _fallback(role, side, target, table)
            if fallback:
                pairs.extend((bone, fallback, False) for bone in bones)
    return pairs


def _round_half_down(x):
    """Round to the nearest index, a tie going to the lower bone.

    A tie is a source bone exactly half-way between two target bones: a 3-bone spine
    onto 2 puts ``Spine_1`` at 0.5, and it goes down to the lower spine bone
    (author's decision, 2026-12-04).  Not Python's ``round``, which REasy uses:
    banker's rounding agrees at 0.5 but sends 1.5 *up* to 2 (5 bones onto 3), so the
    rule would depend on where in the chain the tie falls.  *x* is never negative."""
    return math.ceil(x - 0.5)


def _fallback(role, side, target, table):
    for other in table.fallbacks.get(role, ()):
        found = target.bones(role_key(other, side)) or target.bones(other)
        if found:
            return found[-1]
    return ""


__all__ = ["Family", "MINIMUM_ROLES", "Resolution", "RoleTable", "bare_name",
           "normalized_name", "resolve", "role_key", "role_pairs", "role_pairs_tagged", "role_table",
           "split_key",
           "table_from_dict"]
