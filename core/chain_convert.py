"""Cross-game chain/chain2 conversion, scene-side: re-attach colliders.

Why this works on bone *names* and not hashes: RE-Chain-Editor computes a
collider's ``jointNameHash`` at export time from the object's bone constraint --
``hash_wide(obj.constraints["BoneName"].subtarget)``
(``re_chain_propertyGroups.py``) -- and on import it *skips* any collider whose
hash resolves to no bone on the armature (``blender_re_chain.py``, which also
raises a warning).  So a collider that exists in the scene is always bound to a
real bone by name, and converting it means rewriting that name.  ``core/re_hash.py``
is not on this path; it is for offline file inspection and tests.

Scope is deliberately narrow.  Chain physics itself never attaches to base
skeleton bones -- only colliders do.  Node-side references (``jointHash``,
``constraintJntNameHash``, ``terminateNodeNameHash``) point at per-asset
hair/cloth bones that travel with the model, so their names, and therefore their
hashes, are already identical in the target game.  Measured on shipped files:
24/24 collider attach points resolve to standard skeleton bones, while 0/196
terminate-node hashes resolve against 5272 pooled bones from 21 armatures.

**A collider's offset and rotation are re-expressed in the target bone's frame; every
other parameter is inherited verbatim.**  RE-Chain-Editor stores the file's pos /
rotOffset (a capsule end's position, a plane's normal, a box's axes) as the object's own
transform in its bone's space, so they mean the same place only while the bone has the
same head and axes.  A port changes both: frames through the cross-convention C (RE9)
and the target reference's own frames on the bones it holds at a tilt
(``core.port_frames``: thumbs, clavicles, spine, neck, head); heads where several
source bones collapse onto one target bone (MHWilds' Spine_0..2 onto MHRS / DMC5's two
spine bones, 120-160 mm apart; RE4's Hip_HJ_00 onto Hip, 17 mm).  So
``remap_collider_attachments`` keeps each collider where it was on the body, in the rig
pose the port left.  Within one convention family on a bone of the same name, head and
frame it is an identity.  (Until 2026-12 this docstring argued colliders were placed
from joint positions only, and the offset was copied as authored; that holds for a zero
offset on an unchanged bone and nothing else -- Karin's Neck_0 shoulder capsules moved
about 1 cm when only the frames changed.)

**That argument covers colliders and nothing else, and reading it as a rule about the
whole file was a bug** (found 2026-08-16).  A node's *angle limit* is a rotation stored
**relative to its bone**, so bone orientation is the only thing that decides where it
ends up pointing.  The mesh port re-expresses base bones in the target convention and
``mesh_port_ops.sync_child_orientation`` propagates that to every physics bone hanging
off them -- measured MHWS -> RE9 on the three-game dataset: all 293 chain bones rotate
by exactly 90 degrees.  Carried verbatim, every angle limit in the file was 90 degrees
out, in a way nothing static could catch.  ``relocalise_node_frames`` below fixes it,
and within one convention family it is arithmetically an identity.

Validated against hand-made ground truth (one model shipped as MHWS, RE4R and
RE9 mods, authored independently per game): mapping the 18 MHWS collider attach
points gives, at bone-slot level, **no destination the author did not also use**
in either target -- every difference is a collider they chose to add or drop.
"""

import re

import bpy

from .bone_correction import mat3_mul, relocalise_frame

#: Collider object markers RE-Chain-Editor puts in ``obj["TYPE"]``.  Planes and
#: boxes are their own markers in RE-Chain-Editor-DimFork (``re_chain_shapes.py``);
#: like a sphere they are one object parented to the chain header, with an
#: optional ``BoneName`` constraint.  ``.chain`` reads shape 4 (plane), and RE4's
#: vanilla body chains use planes, so leaving them out dropped them from a port.
COLLIDER_TYPES = frozenset({
    "RE_CHAIN_COLLISION_SINGLE",
    "RE_CHAIN_COLLISION_CAPSULE_ROOT",
    "RE_CHAIN_COLLISION_PLANE",
    "RE_CHAIN_COLLISION_BOX",
})

#: Every object that makes up a collision shape, not just the two that carry a bone
#: binding: a capsule is a ROOT plus its two endpoint children, and moving the set
#: between containers has to move all three.  ``RE_CHAIN_LINK_COLLISION`` is
#: deliberately absent -- despite the name it belongs to a chain *link*, lives in
#: ``Chain Links - ...``, and is not a collision shape.
COLLISION_OBJECT_TYPES = COLLIDER_TYPES | frozenset({
    "RE_CHAIN_COLLISION_CAPSULE_START",
    "RE_CHAIN_COLLISION_CAPSULE_END",
})

#: The bone constraint RE-Chain-Editor binds every collider through.
BONE_CONSTRAINT = "BoneName"

#: Profile ``chain_format`` -> the extension of the file this module writes.
#: ``.chain`` and ``.chain2`` are two different container formats, not two
#: spellings of one -- a ``.chain2`` handed to RE4R is simply the wrong file.
_EXT_BY_CHAIN_FORMAT = {"chain": ".chain", "chain2+clsp": ".chain2"}


def chain_ext(game_code):
    """``.chain`` or ``.chain2``: the physics container *game_code* loads, from
    its profile (``chain_format``).  KeyError for a game without a profile,
    ValueError for MHWI, whose .ctc nothing here writes."""
    from . import game_profile
    fmt = game_profile.get(game_code).chain_format
    try:
        return _EXT_BY_CHAIN_FORMAT[fmt]
    except KeyError:
        raise ValueError(f"{game_code}'s physics is {fmt}, not an RE chain container") from None


def chain_version(game_code):
    """The .chain / .chain2 file version *game_code*'s exporter writes, from its
    profile (``file_versions``).  These are the numbers the *game* validates
    against ``supportedVersionSet``, so they are not cosmetic; RE-Chain-Editor's
    export dropdowns (``ExportREChain(2).filename_ext``) offer them.

    ONI's 17 is only in the RidogFork of RE-Chain-Editor (its header is 112 bytes:
    the collisionAttr/extraData offsets are gone).  Upstream and the MHWilds fork
    cannot write it.  DMC5's 21 is what its export schemes name
    (assets/export_schemes/dmc5/)."""
    from . import game_profile
    return game_profile.get(game_code).file_versions[chain_ext(game_code).lstrip(".")]

def _same_filter_folder(a, b):
    """True when two collider filter paths sit in the same folder (both non-empty)."""
    return bool(a) and bool(b) and a.rpartition("/")[0].lower() == b.rpartition("/")[0].lower()


def collider_filter(game_code):
    """The ``colliderFilterInfoPath`` a port to *game_code* writes, from its
    profile.  It is a **path into the game's own files**, so it can only ever be
    correct for the game it names: MHWilds and DMC5 use one each, every other
    game must have it empty, and a path that does not resolve in the target game
    stops the model loading correctly.  The profile field is required, so a game
    added later says "" itself rather than inheriting another game's path because
    nobody updated a table."""
    from . import game_profile
    return game_profile.get(game_code).collider_filter

def chain2_header(game_code):
    """The chain2 header fields *game_code* needs set to its own values, by field
    name on RE-Chain-Editor's ``re_chain_header`` property group: its profile's
    ``chain2_header``, as a new dict.  ``{}`` for a game with no recommended
    header (every .chain game, and RE9 until one is confirmed in game).

    This is the one table: the one-click builder, the MHWI ctc port, the
    cross-game port and the pre-export check all read it, the writers through
    :func:`apply_header_values`."""
    from . import game_profile
    return dict(game_profile.get(game_code).chain2_header or {})

#: The profiles' header tables use upstream RE-Chain-Editor's field names.  The DimFork
#: renamed two of them after what they hold (its ``RENAMED_FIELDS``): the +0x72
#: ushort upstream calls ``highFPSCalculateMode`` is ``restartDampingHoldIterations``
#: there, and the +0x74 byte upstream calls ``wilds_unkn1`` is the enum
#: ``highFpsCalculateMode``.  Same bytes, same values; :func:`header_field` picks
#: whichever name the installed editor has.
HEADER_FIELD_ALIASES = {
    "highFPSCalculateMode": "restartDampingHoldIterations",
    "wilds_unkn1": "highFpsCalculateMode",
}


def header_field(header_pg, field):
    """The name *field* goes by on *header_pg*: itself, or its DimFork name when
    only that one exists (:data:`HEADER_FIELD_ALIASES`)."""
    try:
        props = header_pg.bl_rna.properties
    except AttributeError:
        return field
    if field in props:
        return field
    alias = HEADER_FIELD_ALIASES.get(field)
    return alias if alias is not None and alias in props else field

#: chain2 games whose vanilla settings carry *no* subdata, so the MHWilds-style
#: backfill below must not run for them.  Both vanilla ONI files have
#: ``subDataCount`` 0 on every settings entry.
CHAIN2_NO_SUBDATA_GAMES = frozenset({"ONI"})

#: What RE-Chain-Editor writes into an empty chain2 ``subDataList`` (see
#: ``blender_re_chain.py::exportChainFile``).  Its own fix-up only fires when the
#: export version is **12** -- the MHWilds *beta* number -- so a released MHWilds
#: file (13/14) with an empty list gets no subdata at all.  A chain ported *from*
#: a ``.chain`` game has no subdata to carry over, which is exactly that case.
CHAIN2_SUBDATA_DEFAULT = ((0, 1, 0, 0, 0, 0, 0), (0, 1, 0, 0, 77, 0, 0))

#: The group attribute-flag vocabularies, copied from RE-Chain-Editor's
#: ``re_chain_operators.chainGroupAttrFlags`` (:1712) and ``chain2GroupAttrFlags``
#: (:1737).  **The two are not the same numbering**, and this is the one place in
#: a chain port where a value survives unchanged and still means something else:
#:
#: ==================  =========  =======
#: meaning             ``.chain``  ``.chain2``
#: ==================  =========  =======
#: ExtraNode                    4   131072
#: ScaleAnimation           65536        4
#: CollisionCharacter      131072    65536
#: ==================  =========  =======
#:
#: Every other bit matches.  RE-Chain-Editor does **not** translate: import and
#: export copy the integer verbatim (``re_chain_propertyGroups.py:1768`` and
#: ``:1796``, neither guarded by ``isChain2``).  Its two tables exist only so the
#: *checkbox dialog* labels the bits right for whichever ``chainFileType`` the
#: scene last set (``re_chain_operators.py:2123-2127``, ``:2155-2159``).
#:
#: So a raw carry costs the most-used bit there is: 65536 is ``CollisionCharacter``
#: in chain2 and every ``groupDefaultAttr`` in assets/presets/physics/physics_presets.json
#: carries it.  Ported to RE4R verbatim it reads as ``ScaleAnimation`` -- the chain
#: stops colliding with the body, the file still loads, and nothing warns.
#:
#: Keyed by name, not by bit, because the fix is a *type* conversion: decode to
#: meanings in the source vocabulary, re-encode in the target's.
GROUP_ATTR_FLAGS_CHAIN = {
    "RootRotation": 1, "AngleLimit": 2, "ExtraNode": 4,
    "CollisionDefault": 8, "CollisionSelf": 16, "CollisionModel": 32,
    "CollisionVGround": 64, "CollisionCollider": 128, "CollisionGroup": 256,
    "EnablePartBlend": 512, "WindDefault": 1024, "TransAnimation": 2048,
    "AngleLimitRestitution": 4096, "StretchBoth": 8192,
    "EndRotConstraint": 16384, "EnableEnvWind": 32768,
    "ScaleAnimation": 65536, "CollisionCharacter": 131072,
}
GROUP_ATTR_FLAGS_CHAIN2 = {
    "RootRotation": 1, "AngleLimit": 2, "ScaleAnimation": 4,
    "CollisionDefault": 8, "CollisionSelf": 16, "CollisionModel": 32,
    "CollisionVGround": 64, "CollisionCollider": 128, "CollisionGroup": 256,
    "EnablePartBlend": 512, "WindDefault": 1024, "TransAnimation": 2048,
    "AngleLimitRestitution": 4096, "StretchBoth": 8192,
    "EndRotConstraint": 16384, "EnableEnvWind": 32768,
    "CollisionCharacter": 65536, "ExtraNode": 131072,
    "UseBitFlag": 262144, "StretchBothAutoScale": 524288,
}

#: The two fields that speak the vocabulary above.  ``groupDefaultAttr`` lives on
#: the *settings* and seeds new groups; ``attrFlags`` is the group's own copy.
#: Both must be translated -- doing only one leaves the pair disagreeing.
GROUP_ATTR_FIELDS = (
    ("RE_CHAIN_CHAINSETTINGS", "re_chain_chainsettings", "groupDefaultAttr"),
    ("RE_CHAIN_CHAINGROUP", "re_chain_chaingroup", "attrFlags"),
)

#: Only the *group* vocabulary is format-dependent.  RE-Chain-Editor defines a
#: ``chain2`` variant for exactly one flag class (``chain2GroupAttrFlags``); node,
#: settings and jiggle flags each have a single shared table, so they cross
#: formats unchanged and are deliberately left alone here.


def translate_group_attr(value, src_chain2, dst_chain2):
    """Re-encode a group attribute mask from one container's vocabulary to the other.

    Returns ``(new_value, dropped)`` where *dropped* names the meanings the target
    format has no bit for -- chain2's ``UseBitFlag`` and ``StretchBothAutoScale``
    going to ``.chain``.  They are dropped rather than mapped: inventing a bit the
    format does not define would be a corrupt file, and silently keeping the raw
    value would put those bits on top of nothing.

    Bits outside both vocabularies are passed through untouched.  We do not know
    what they mean in *either* format, so neither dropping them nor moving them is
    defensible; carrying them is the only choice that adds no new claim.  Same
    container in and out is an identity, including for those unknown bits.
    """
    value = int(value)
    if src_chain2 == dst_chain2:
        return value, []
    src = GROUP_ATTR_FLAGS_CHAIN2 if src_chain2 else GROUP_ATTR_FLAGS_CHAIN
    dst = GROUP_ATTR_FLAGS_CHAIN2 if dst_chain2 else GROUP_ATTR_FLAGS_CHAIN

    known = 0
    for bit in src.values():
        known |= bit
    out = value & ~known          # unknown bits ride along unchanged
    dropped = []
    for name, bit in src.items():
        if not value & bit:
            continue
        target_bit = dst.get(name)
        if target_bit is None:
            dropped.append(name)
        else:
            out |= target_bit
    return out, dropped


def apply_header_values(header_pg, values):
    """Write *values* onto a chain header's property group.

    Returns ``(changed, failed)``; *failed* names the fields that could not be
    written, so a caller can report them instead of leaving the source values in
    place unnoticed.  Enum fields take their identifier string ("3"), so ints are
    converted -- ``setattr(pg, "calculateMode", 3)`` raises TypeError.  A field
    that is an enum in one editor and an int in the other (DimFork's
    ``restartDampingHoldIterations``) is converted the other way.
    """
    changed, failed = 0, []
    for name, value in (values or {}).items():
        field = header_field(header_pg, name)
        try:
            ptype = header_pg.bl_rna.properties[field].type
            if ptype == 'ENUM':
                value = str(value)
            elif ptype == 'INT' and isinstance(value, str):
                value = int(value)
        except (AttributeError, KeyError, TypeError, ValueError):
            pass
        try:
            if getattr(header_pg, field) != value:
                setattr(header_pg, field, value)
                changed += 1
        except (AttributeError, TypeError, ValueError):
            failed.append(name)
    return changed, failed


def owns_colliders(game_code):
    """True when *game_code*'s chain carries the body colliders itself.

    Decided by the container alone: every supported ``.chain`` game (RE4, MHRS,
    DMC5) has no ``.clsp`` to read, and every ``.chain2`` game reads one.  The
    bit rule below is RE4's, measured there
    (hub re4-skill 01 section 4): every collider holds one
    bit in ``collisionFilterFlags``, nodes hold the mask of the colliders they hit,
    groups hold -1; a group that collides has CollisionModel (32) and no
    CollisionCharacter (131072).  A Wilds port carries the same information as the
    collider's clsp slot bit (``clspBitFlag0``) and the group's CLSP Flags A
    (``clspFlags0``), so it moves across rather than being guessed.
    """
    return not is_chain2(game_code)


def _source_owns_colliders(game_code):
    """owns_colliders() for a port's source, False for a game with no RE chain."""
    try:
        return owns_colliders(game_code)
    except (KeyError, ValueError):
        return False


_CHAIN_CHARACTER = GROUP_ATTR_FLAGS_CHAIN["CollisionCharacter"]     # 131072
_CHAIN_MODEL = GROUP_ATTR_FLAGS_CHAIN["CollisionModel"]             # 32


def own_collider_group_attr(attr, mask):
    """A ``.chain`` group's attrFlags for a game that owns_colliders().

    CollisionCharacter goes; CollisionModel is set when the group's mask names
    colliders and cleared when it is 0 or -1 (no per-part selection to carry).
    """
    attr = int(attr) & ~_CHAIN_CHARACTER
    if int(mask) in (0, -1):
        return attr & ~_CHAIN_MODEL
    return attr | _CHAIN_MODEL


def own_collider_settings_attr(attr):
    """A ``.chain`` settings' groupDefaultAttr: CollisionCharacter becomes
    CollisionModel."""
    attr = int(attr)
    if attr & _CHAIN_CHARACTER:
        return (attr & ~_CHAIN_CHARACTER) | _CHAIN_MODEL
    return attr


_CHAIN2_CHARACTER = GROUP_ATTR_FLAGS_CHAIN2["CollisionCharacter"]   # 65536
_CHAIN2_MODEL = GROUP_ATTR_FLAGS_CHAIN2["CollisionModel"]           # 32


def restore_clsp_collision(collection):
    """Undo :func:`apply_own_collider_filters` for a port back to a ``.clsp`` game.

    The forward step keeps each group's CLSP Flags A (``clspFlags0``) and turns
    CollisionCharacter into CollisionModel; the way back has to turn it round again,
    or a Wilds -> RE4 -> Wilds model's hair stops colliding with the body's clsp.
    The nodes it gave their group's mask go back to -1, what a chain2 node holds.
    Runs on chain2-vocabulary values, after :func:`translate_group_attr`.  A group
    whose mask is 0 or -1 has no clsp selection to restore and is left as is.

    Returns the number of groups changed.
    """
    changed = 0
    for obj in collection.all_objects:
        pg = getattr(obj, "re_chain_chaingroup", None)
        if obj.get("TYPE") != "RE_CHAIN_CHAINGROUP" or pg is None:
            continue
        if not hasattr(pg, "clspFlags0") or not hasattr(pg, "attrFlags"):
            continue
        attr = int(pg.attrFlags)
        mask = int(pg.clspFlags0)
        if mask in (0, -1) or not attr & _CHAIN2_MODEL:
            continue
        pg.attrFlags = (attr & ~_CHAIN2_MODEL) | _CHAIN2_CHARACTER
        for node in _chain_nodes(obj):
            npg = getattr(node, "re_chain_chainnode", None)
            if npg is not None and int(npg.collisionFilterFlags) == mask:
                npg.collisionFilterFlags = -1
        changed += 1
    for obj in collection.all_objects:
        pg = getattr(obj, "re_chain_chainsettings", None)
        if obj.get("TYPE") == _SETTINGS_TYPE and hasattr(pg, "groupDefaultAttr"):
            attr = int(pg.groupDefaultAttr)
            if attr & _CHAIN2_MODEL:
                pg.groupDefaultAttr = (attr & ~_CHAIN2_MODEL) | _CHAIN2_CHARACTER
    return changed


def _chain_nodes(group_obj):
    out, stack = [], list(group_obj.children)
    while stack:
        obj = stack.pop()
        if obj.get("TYPE") == NODE_TYPE:
            out.append(obj)
            stack.extend(obj.children)
    return out


def apply_own_collider_filters(collection):
    """Collision filter bits for a ``.chain`` that carries its own colliders.

    Colliders: ``collisionFilterFlags`` = their clsp slot bit.  Groups: -1, and
    attrFlags per :func:`own_collider_group_attr`.  Nodes: their group's CLSP
    Flags A.  Settings: groupDefaultAttr per :func:`own_collider_settings_attr`.

    Returns ``{'colliders', 'groups', 'nodes', 'no_mask': [group],
    'bits_without_collider': {group: bits}}``.  *no_mask* are groups whose mask is
    0 or -1 -- they lose collision in this format and are worth a look.
    """
    colliders = [o for o in collection.all_objects if o.get("TYPE") in COLLIDER_TYPES]
    bits = 0
    for obj in colliders:
        pg = getattr(obj, "re_chain_chaincollision", None)
        if pg is None:
            continue
        pg.collisionFilterFlags = int(pg.clspBitFlag0)
        if int(pg.clspBitFlag0) != -1:
            bits |= int(pg.clspBitFlag0)
    out = {"colliders": len(colliders), "groups": 0, "nodes": 0, "no_mask": [],
           "bits_without_collider": {}}
    for obj in collection.all_objects:
        pg = getattr(obj, "re_chain_chaingroup", None)
        if obj.get("TYPE") != "RE_CHAIN_CHAINGROUP" or pg is None:
            continue
        if not hasattr(pg, "clspFlags0") or not hasattr(pg, "attrFlags"):
            continue
        mask = int(pg.clspFlags0)
        pg.attrFlags = own_collider_group_attr(pg.attrFlags, mask)
        pg.collisionFilterFlags = -1
        out["groups"] += 1
        for node in _chain_nodes(obj):
            npg = getattr(node, "re_chain_chainnode", None)
            if npg is not None:
                npg.collisionFilterFlags = mask
                out["nodes"] += 1
        if mask in (0, -1):
            out["no_mask"].append(obj.name)
        elif mask & ~bits:
            out["bits_without_collider"][obj.name] = mask & ~bits
    for obj in collection.all_objects:
        pg = getattr(obj, "re_chain_chainsettings", None)
        if obj.get("TYPE") == _SETTINGS_TYPE and hasattr(pg, "groupDefaultAttr"):
            pg.groupDefaultAttr = own_collider_settings_attr(pg.groupDefaultAttr)
    return out


def weighted_bones(mesh_objects):
    """Names of the vertex groups that carry weight on any of *mesh_objects*."""
    names = set()
    for obj in mesh_objects:
        used = set()
        for v in obj.data.vertices:
            for g in v.groups:
                if g.weight > 0.0:
                    used.add(g.group)
        names |= {vg.name for vg in obj.vertex_groups if vg.index in used}
    return names


def _node_bone(node):
    con = node.constraints.get(NODE_CONSTRAINTS[0])
    return getattr(con, "subtarget", "") if con is not None else ""


def prune_groups_by_weights(collection, keep_bones):
    """Remove the chain groups none of whose node bones are in *keep_bones*.

    A body chain2 covers every part; a port to a game that splits the character
    into several meshes (RE4: body, hair) needs one chain per part, and a group
    whose bones carry no weight on that part's mesh moves nothing in it.  Takes
    the group's nodes, their capsule drawings, the links naming the group, link
    collisions left without a link, and settings this emptied -- not settings
    that had no group to begin with, and none while links remain, since the
    header picks the links' settings by position.

    Removes nothing when no group would be left: that is a wrong mesh, not a
    part with no physics, and it is reported as ``'skipped_all'``.

    Returns ``{'groups_removed', 'links_removed', 'settings_removed', 'groups_left',
    'skipped_all'}``.
    """
    groups = [o for o in collection.all_objects if o.get("TYPE") == "RE_CHAIN_CHAINGROUP"]
    doomed = [g for g in groups
              if not any(_node_bone(n) in keep_bones for n in _chain_nodes(g))]
    if groups and len(doomed) == len(groups):
        return {"groups_removed": 0, "links_removed": 0, "settings_removed": 0,
                "groups_left": len(groups), "skipped_all": True}
    emptied = {g.parent.name for g in doomed if g.parent is not None
               and g.parent.get("TYPE") == _SETTINGS_TYPE}
    remove, groups_removed = set(), 0
    for obj in doomed:
        groups_removed += 1
        stack = [obj]
        while stack:
            x = stack.pop()
            remove.add(x.name)
            stack.extend(x.children)
    group_names = remove
    extra = []
    for obj in collection.all_objects:
        kind = obj.get("TYPE")
        if kind == "RE_CHAIN_NODE_CAPSULE":
            node = obj.get("chainNode")
            if node is not None and getattr(node, "name", None) in group_names:
                extra.append(obj.name)
        elif kind == "RE_CHAIN_LINK":
            pg = getattr(obj, "re_chain_chainlink", None)
            if pg is not None and any(getattr(pg, a, "") in group_names
                                      for a in LINK_GROUP_REFS):
                extra.append(obj.name)
    links_removed = sum(1 for n in extra
                        if bpy.data.objects[n].get("TYPE") == "RE_CHAIN_LINK")
    for name in list(remove) + extra:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
    if not any(o.get("TYPE") == "RE_CHAIN_LINK" for o in collection.all_objects):
        for obj in [o for o in collection.all_objects
                    if o.get("TYPE") == "RE_CHAIN_LINK_COLLISION"]:
            bpy.data.objects.remove(obj, do_unlink=True)
    links_left = any(o.get("TYPE") == "RE_CHAIN_LINK" for o in collection.all_objects)
    empty = [] if links_left else [
        o for o in collection.all_objects if o.get("TYPE") == _SETTINGS_TYPE
        and o.name in emptied
        and not any(c.get("TYPE") == "RE_CHAIN_CHAINGROUP" for c in o.children)]
    for obj in empty:
        bpy.data.objects.remove(obj, do_unlink=True)
    left = sum(1 for o in collection.all_objects if o.get("TYPE") == "RE_CHAIN_CHAINGROUP")
    return {"groups_removed": groups_removed, "links_removed": links_removed,
            "settings_removed": len(empty), "groups_left": left, "skipped_all": False}


def is_chain2(game_code):
    """True when *game_code*'s physics file is a ``.chain2`` container."""
    return chain_ext(game_code) == ".chain2"


def export_operator_for(game_code):
    """``(idname, version)`` the user must export a port with.

    The two containers are *separate operators* -- ``re_chain.exportfile`` and
    ``re_chain2.exportfile`` -- and which one is called is the only thing that
    decides the output format.  Nothing about the objects in the scene selects
    it, which is why this has to be reported rather than inferred.
    """
    chain2 = is_chain2(game_code)
    return ("re_chain2.exportfile" if chain2 else "re_chain.exportfile",
            chain_version(game_code))

#: Extensions a chain-side collection name can carry, longest first so ``.chain2``
#: is never mistaken for ``.chain`` + a stray ``2``.
_CHAIN_EXTS = (".chain2", ".chain", ".clsp")
#: Blender's duplicate-name suffix (".001").
_DUP_SUFFIX = re.compile(r"\.\d{3,}$")

#: What RE-Chain-Editor's own createChainCollection stamps on a chain collection
#: (blender_re_chain.py:88-89); blender_re_clsp.py:361-362 uses the same colour with
#: ``RE_CLSP_COLLECTION``.  Both matter: re_chain_propertyGroups.py's collection poll
#: requires the ``~TYPE`` *and* a ``.chain``/``.clsp`` in the name, so a copy missing
#: either is invisible to every RE-Chain-Editor tool.
CHAIN_COLOR_TAG = "COLOR_02"
CHAIN_COLLECTION_TYPE = "RE_CHAIN_COLLECTION"
CLSP_COLLECTION_TYPE = "RE_CLSP_COLLECTION"

#: What the two sub-collections carry (blender_re_chain.py:813 and :943).  Note the
#: key is plain ``TYPE``, *not* the ``~TYPE`` the chain/clsp collections themselves
#: use -- checking only ``~TYPE`` makes these look like untagged plain collections.
CHAIN_COLLISION_COLLECTION_TYPE = "RE_CHAIN_COLLISION_COLLECTION"
CHAIN_LINK_COLLECTION_TYPE = "RE_CHAIN_LINK_COLLECTION"

#: Deliberately not carried onto a port.  RE-Chain-Editor uses ``~ASSETPATH`` to
#: decide where a collection exports to *automatically* (blender_re_chain.py:495,
#: blender_re_clsp.py:367).  A port's real destination is another game's directory
#: convention and is not knowable here -- and for a same-format port (MHWS -> RE9,
#: both ``.chain2``) an inherited path points at the *source file itself*, where an
#: automatic export would overwrite the original.  Better absent than plausibly wrong.
PORT_DROPPED_COLLECTION_PROPS = ("~ASSETPATH",)


def _copy_collection_props(src, dst):
    """Carry a collection's own custom properties onto its copy, minus the ones a
    port must not inherit.  Copies by key rather than a fixed list so a property
    RE-Chain-Editor adds later still survives a port."""
    for key in src.keys():
        if key in PORT_DROPPED_COLLECTION_PROPS:
            continue
        dst[key] = src[key]


def exe_order(pg):
    """``pg.rotationOrder`` as an int (0 when unreadable).  In a chain2 this field
    is the Exe Order; the DimFork declares it an IntProperty, upstream RE Chain
    Editor and MHWilds Chain Editor an EnumProperty of "0".."5"."""
    try:
        return int(getattr(pg, "rotationOrder", 0))
    except (TypeError, ValueError):
        return 0


def set_exe_order(pg, value):
    """Write *value* to ``pg.rotationOrder`` in whichever type the installed
    chain editor declares.  An enum only holds 0..5: a value outside it is not
    written and False is returned."""
    prop = pg.bl_rna.properties.get("rotationOrder")
    if prop is None:
        return False
    if prop.type == 'ENUM':
        key = str(int(value))
        if key not in {i.identifier for i in prop.enum_items}:
            return False
        pg.rotationOrder = key
    else:
        pg.rotationOrder = int(value)
    return True


def chain_file_type_for(collection_name):
    """RE-Chain-Editor's ``chainFileType`` value for a chain collection's name.

    ``None`` means "do not touch it".  That covers ``.clsp``, which is not a
    container of its own -- a ``.clsp`` sits *beside* a chain of either format,
    so selecting one says nothing about which vocabulary to edit in.  Upstream's
    createChainCollection makes the same exception (blender_re_chain.py:96).

    Mirrors upstream's rule exactly, including that anything not ``.chain2`` is
    treated as ``.chain``: matching its behaviour matters more than being
    stricter, since the whole point is to agree with what an import would set.
    """
    # Judged on the name without Blender's ".001": a second import of the same
    # file is "X.chain2.001", and reading that as not-.chain2 switched RE Chain
    # Editor to the v1 flag vocabulary on the first click inside it -- the very
    # mismatch this function exists to prevent.  Upstream decides from the
    # *requested* name, which never carries the suffix.
    base = _split_dup_suffix(collection_name or "")[0]
    if not base or base.endswith(".clsp"):
        return None
    if ".chain" not in base:
        return None
    return "chain2" if base.endswith(".chain2") else "chain"


def _split_dup_suffix(name):
    """``('char.chain2', '.001')`` from ``'char.chain2.001'``; ``(name, '')`` otherwise."""
    m = _DUP_SUFFIX.search(name)
    return (name[:m.start()], m.group()) if m else (name, "")


def chain_stem(name):
    """``'char'`` from ``'char.chain'`` / ``'char.chain2'`` / ``'char.clsp'``,
    and from the same with Blender's ``.001`` duplicate suffix after it."""
    base = _split_dup_suffix(name)[0]
    for ext in _CHAIN_EXTS:
        if base.endswith(ext):
            return base[:-len(ext)]
    return base


def ported_chain_collection_name(source_name, target_game):
    """Name for *source_name*'s port to *target_game*.

    ``<stem>_<GAME><target's own extension>`` -- the extension comes from the
    **target** game, never from the source, so an MHWilds ``.chain2`` ported to
    RE4R comes out as ``.chain``.  Stem-then-suffix matches what
    mesh_port_ops.duplicate_mesh_collection does for ``.mesh``.
    """
    ext = chain_ext(target_game)
    return f"{chain_stem(source_name)}_{target_game}{ext}"


#: RE-Chain-Editor's own type marker for a ChainSettings object.  Note the key is
#: ``TYPE``, not ``~TYPE`` -- the tilde form tags *collections*; objects carry the
#: bare name (``blender_re_chain.py::exportChainFile`` reads ``obj.get("TYPE")``).
_SETTINGS_TYPE = "RE_CHAIN_CHAINSETTINGS"
_HEADER_TYPE = "RE_CHAIN_HEADER"


def apply_target_game_settings(collection, target_game, source_game=None):
    """Make a ported collection say what the *target* game needs, not the source's.

    Three things do not survive a port on their own, and none is visible in the
    outliner -- the first two surface only when the game refuses to load the
    model, and the third does not surface at all:

    ``colliderFilterInfoPath``
        A path into the source game's files.  Carried across verbatim it names an
        asset the target game does not have.  See collider_filter().

        The two directions are **not** symmetric.  Porting to a game that uses no
        filter clears every entry, unconditionally -- any value at all is wrong
        there.  Porting to a game that does use one keeps an entry already in that
        game's filter folder and replaces every other, because the game's own
        assets do not all share one path: a real MHWilds chain uses
        ``Character_Chain.cfil`` for most settings and ``Character_Chain_Player.cfil``
        for others, and overwriting would flatten a distinction the author made.
        A path in another folder is another game's (MHWilds' and DMC5's share
        none) and is replaced.
    chain2 ``subDataList``
        Only exists in the ``.chain2`` container, so a port from a ``.chain`` game
        has none -- and RE-Chain-Editor's own backfill only runs at version 12.

    group ``attrFlags`` / settings ``groupDefaultAttr``
        The one field whose *value* means something different in the two
        containers.  Only translated when the port actually crosses containers;
        MHWS -> RE9 is chain2 on both sides and leaves it alone.  See
        GROUP_ATTR_FLAGS_CHAIN for why a raw carry is worse than it looks.
        Needs *source_game*; without it the translation is skipped, since
        guessing the source vocabulary would be the same bug in a new place.

    chain2 header fields
        Same container, different header values: Onimusha reads ``.chain2`` like
        MHWilds but wants its own calculate modes.  See chain2_header().

    Returns ``{'filter_set': n, 'subdata_added': n, 'filter_path': str,
    'attr_translated': n, 'attr_dropped': [name, ...], 'header_set': n}``.

    Note there is deliberately no "convert the objects to chain2 types" step: there
    are no such types.  Every object carries a format-neutral ``RE_CHAIN_*`` marker
    and both containers read the same property groups; ``isChain2`` only selects
    which *subset of fields* the exporter reads.  So the container is chosen by
    which export operator runs, not by anything stored here.
    """
    path = collider_filter(target_game)
    want_subdata = is_chain2(target_game) and target_game not in CHAIN2_NO_SUBDATA_GAMES

    # None means "source unknown" -- distinct from "same container", so the two
    # cannot collapse into a silent no-op that looks like a handled port.
    crossing = (source_game is not None
                and is_chain2(source_game) != is_chain2(target_game))
    attr_translated = 0
    attr_dropped = []
    if crossing:
        src_chain2, dst_chain2 = is_chain2(source_game), is_chain2(target_game)
        for type_marker, pg_name, field in GROUP_ATTR_FIELDS:
            for obj in collection.all_objects:
                if obj.get("TYPE") != type_marker:
                    continue
                pg = getattr(obj, pg_name, None)
                if pg is None:
                    continue
                try:
                    new, dropped = translate_group_attr(
                        getattr(pg, field), src_chain2, dst_chain2)
                except (AttributeError, TypeError, ValueError):
                    continue
                for name in dropped:
                    if name not in attr_dropped:
                        attr_dropped.append(name)
                if new != getattr(pg, field):
                    try:
                        setattr(pg, field, new)
                        attr_translated += 1
                    except (AttributeError, TypeError, ValueError):
                        pass

    filter_set = subdata_added = 0
    for obj in collection.all_objects:
        if obj.get("TYPE") != _SETTINGS_TYPE:
            continue
        pg = getattr(obj, "re_chain_chainsettings", None)
        if pg is None:
            continue
        current = getattr(pg, "colliderFilterInfoPath", "") or ""
        # Clearing is unconditional; filling keeps the target's own -- see the docstring.
        if not path or not _same_filter_folder(current, path):
            try:
                if current != path:
                    pg.colliderFilterInfoPath = path
                    filter_set += 1
            except (AttributeError, TypeError, ValueError):
                pass

        if not want_subdata:
            continue
        items = getattr(pg, "subDataList_items", None)
        if items is None or len(items):
            continue
        try:
            for values in CHAIN2_SUBDATA_DEFAULT:
                items.add().values = values
            subdata_added += 1
        except (AttributeError, TypeError, ValueError):
            pass

    header_set = 0
    header_failed = []
    header_values = chain2_header(target_game)
    if header_values:
        for obj in collection.all_objects:
            if obj.get("TYPE") != _HEADER_TYPE:
                continue
            pg = getattr(obj, "re_chain_header", None)
            if pg is None:
                continue
            n, failed = apply_header_values(pg, header_values)
            header_set += n
            header_failed += [f for f in failed if f not in header_failed]

    own = None
    restored = None
    if owns_colliders(target_game):
        own = apply_own_collider_filters(collection)
    elif source_game and _source_owns_colliders(source_game):
        restored = restore_clsp_collision(collection)

    return {'filter_set': filter_set, 'subdata_added': subdata_added,
            'filter_path': path, 'attr_translated': attr_translated,
            'attr_dropped': attr_dropped, 'header_set': header_set,
            'header_failed': header_failed, 'own_colliders': own,
            'clsp_restored': restored}


class RemapReport:
    """What a re-attach pass did, or would do in a dry run.

    remapped        : [(obj_name, old_bone, new_bone)] -- bone actually changed
    unchanged       : count of bindings whose bone name is the same in both games
    unmapped        : [(obj_name, bone)] -- no cross-game mapping for this bone.
                      **This is the case to surface to the user**: exporting it
                      would hash a name the target skeleton does not have, and
                      the game would get a collider bound to nothing.  Node-side
                      pass-through is fine, collider-side is not.
    missing_in_target: [(obj_name, new_bone)] -- mapped, but the target armature
                      has no such bone (stale preset, or wrong armature passed)
    rerouted        : [(obj_name, preset_bone, used_bone)] -- the presets' bone is
                      not on the target rig; bound instead to the bone the mesh port
                      gave the same body part
    collapsed       : {new_bone: [old_bone, ...]} -- several distinct attach
                      points merged onto one target bone.  Their offsets are
                      re-expressed so they keep their place at rest, but they
                      now all move with the one bone in animation.
    """

    def __init__(self):
        self.remapped = []
        self.unchanged = 0
        self.unmapped = []
        self.missing_in_target = []
        self.rerouted = []
        self.collapsed = {}
        #: [(obj_name, new_bone)] whose transform was re-expressed in the new frame
        self.relocalised = []

    @property
    def ok(self):
        """True when every collider binding landed on a bone the target has."""
        return not self.unmapped and not self.missing_in_target

    def summary(self):
        parts = [f"{len(self.remapped)} re-attached", f"{self.unchanged} unchanged"]
        if self.unmapped:
            parts.append(f"{len(self.unmapped)} UNMAPPED")
        if self.missing_in_target:
            parts.append(f"{len(self.missing_in_target)} MISSING IN TARGET")
        if self.rerouted:
            parts.append(f"{len(self.rerouted)} rerouted by body part")
        if self.collapsed:
            parts.append(f"{len(self.collapsed)} merged target bone(s)")
        return ", ".join(parts)


def _sibling_clsp_collection(collection):
    """The .clsp collection sharing *collection*'s own parent, if any.

    RE-Chain-Editor's own chain and CLSP importers each derive their collection
    name from their own source file's stem and independently look up the same
    parent collection (the armature's own mesh collection's parent) -- so two
    files sharing a stem land as siblings under it purely by naming coincidence,
    with no explicit link between them (confirmed against
    RE-Chain-Editor/blender_re_chain.py and blender_re_clsp.py's own import
    code). Some characters keep their actual collision shapes
    (RE_CHAIN_COLLISION_CAPSULE_*) in this separate .clsp collection instead of
    embedding them directly in the chain collection -- confirmed 2026-08-14
    against a real character whose .chain2 collection has zero collider objects
    of its own. Identified by ``~TYPE == "RE_CLSP_COLLECTION"``, the same tag
    RE-Chain-Editor itself stamps on import.
    """
    name = getattr(collection, "name", None)
    collections = getattr(getattr(bpy, "data", None), "collections", None)
    if name is None or collections is None:
        return None
    # A scene's own root ("Scene Collection" in the outliner) is a real
    # candidate parent too, but is not itself a member of bpy.data.collections
    # -- confirmed the hard way: duplicate_chain_collection links a fresh pair
    # of chain/.clsp copies there whenever its own caller passes no explicit
    # link_into, and without this, the lookup would find the sibling for an
    # *original* character (parented under a regular named collection) but
    # silently miss it for every *port* of one -- exactly the case this exists
    # to serve.
    scene_root = getattr(getattr(getattr(bpy, "context", None), "scene", None), "collection", None)
    candidates = list(collections) + ([scene_root] if scene_root is not None else [])
    parents = [c for c in candidates if name in {ch.name for ch in c.children}]
    # Stem must match, not merely "is a .clsp under the same parent": porting
    # links the copy in beside the original, so a parent can hold both
    # ``char.clsp`` and ``char_RE4.clsp`` -- taking whichever came first would
    # hand the port the *original's* colliders and silently remap those.
    # The duplicate suffix has to agree too: a second import makes "char.chain2.001"
    # and "char.clsp.001" side by side with the first pair, and the stem alone
    # cannot tell which .clsp belongs to which chain.
    stem, dup = chain_stem(name), _split_dup_suffix(name)[1]
    for parent in parents:
        for sib in parent.children:
            if (sib.get("~TYPE") == CLSP_COLLECTION_TYPE and chain_stem(sib.name) == stem
                    and _split_dup_suffix(sib.name)[1] == dup):
                return sib
    return None


def _collision_objects(collection):
    """Every collision-shape object anywhere under *collection* (ROOT plus the
    capsule endpoints), in a stable order."""
    return [o for o in collection.all_objects
            if o.get("TYPE") in COLLISION_OBJECT_TYPES]


def iter_collider_bindings(collection):
    """Yield ``(obj, constraint)`` for every collider bone binding in a collection.

    Capsule colliders keep their two endpoints as child objects, each with its own
    ``BoneName`` constraint, so children are walked too -- a capsule spans two
    bones and both ends need converting.

    Also checks a sibling .clsp collection (see _sibling_clsp_collection) --
    without it, a character whose collision shapes live there instead of in
    *collection* itself would silently report zero bindings, not an error.
    """
    collections = [collection]
    clsp = _sibling_clsp_collection(collection)
    if clsp is not None:
        collections.append(clsp)
    for col in collections:
        for obj in col.all_objects:
            if obj.get("TYPE") not in COLLIDER_TYPES:
                continue
            for candidate in (obj, *obj.children):
                con = candidate.constraints.get(BONE_CONSTRAINT)
                if con is not None and getattr(con, "subtarget", ""):
                    yield candidate, con


def remap_collider_attachments(collection, cross_map, target_armature=None,
                               dry_run=False):
    """Re-attach every collider in *collection* from the source game's bones to
    the target game's, using a ``CrossGameBoneMap`` from
    ``core.bone_mapper.build_cross_game_map``.

    *target_armature* is optional but strongly recommended: without it a mapping
    onto a bone the target rig lacks cannot be detected here, and the failure
    surfaces only in-game -- where, per the MHWmodfixer findings, broken chain
    physics fails *at boot only* and no static check catches it.

    The bone binding is rewritten, and the collider's own transform (its offset and
    rotation in the bone's space) is re-expressed so it stays put in the world when the
    target bone's frame differs from the source bone's -- see the module docstring.
    Radii and every other parameter stay as authored.

    With ``dry_run=True`` nothing is written; the report says what would happen.
    Use that to inspect a conversion before touching the scene.
    """
    report = RemapReport()
    role_cache = {}
    target_bones = None
    if target_armature is not None and target_armature.type == 'ARMATURE':
        target_bones = set(target_armature.data.bones.keys())

    for obj, con in iter_collider_bindings(collection):
        old = con.subtarget
        new = cross_map.get(old)

        if new is None:
            # A bone no preset knows is the model's own (Butt_L, a skirt root) and
            # travels with the ported rig under the same name, so if the target rig
            # has it the binding is already right -- same as a node's pass-through.
            # Blocking it stopped MHWS -> ONI on two butt colliders that had a bone
            # to bind to.  Without a target rig there is no way to know, so it stays
            # an error.
            if target_bones is not None and old in target_bones:
                new = old
            else:
                report.unmapped.append((obj.name, old))
                continue

        if target_bones is not None and new not in target_bones:
            # The presets name a bone the ported rig does not have; the mesh port
            # decided by body part instead (core.port_mapping), so ask the same
            # question it did.  RE9 / MHRS -> MHWilds: the presets put the toe on
            # L_Toe, which only a rig with a toe-end joint gets; the mesh port put the
            # toe's weights on L_Instep (toe -> ball).
            alt = _role_counterpart(getattr(con, "target", None), old, target_armature,
                                    role_cache)
            if alt is None or alt not in target_bones:
                report.missing_in_target.append((obj.name, new))
                continue
            report.rerouted.append((obj.name, new, alt))
            new = alt

        if new == old:
            report.unchanged += 1
        else:
            report.remapped.append((obj.name, old, new))
            if not dry_run:
                con.subtarget = new

        # Retargeting is outside the branch on purpose.  It used to sit inside it, so
        # a collider whose bone is called the same in both games -- ``Hip``, most of
        # the spine -- kept pointing at the *source* rig: the export is unaffected
        # (only the name is hashed) but the shape follows the wrong armature in the
        # viewport and breaks outright if that rig is later deleted.
        if not dry_run and target_armature is not None:
            if _relocalise_collider(obj, getattr(con, "target", None), old,
                                    target_armature, new):
                report.relocalised.append((obj.name, new))
            con.target = target_armature

        report.collapsed.setdefault(new, [])
        if old not in report.collapsed[new]:
            report.collapsed[new].append(old)

    report.collapsed = {new: sorted(olds)
                        for new, olds in report.collapsed.items() if len(olds) > 1}
    _sync_capsule_offsets(report.relocalised)
    return report


class _RoleBone:
    __slots__ = ("name", "parent", "head")

    def __init__(self, name, parent, head):
        self.name, self.parent, self.head = name, parent, head


def _roles(arm_obj):
    from . import skeleton_roles
    mw = arm_obj.matrix_world
    return skeleton_roles.resolve([
        _RoleBone(b.name, b.parent.name if b.parent else "", tuple(mw @ b.head_local))
        for b in arm_obj.data.bones])


def _role_counterpart(src_arm, bone, dst_arm, cache):
    """The bone of *dst_arm* that has *bone*'s body part on *src_arm*, by the role
    pairs the mesh port maps with (a missing part falls back: toe -> ball -> ankle);
    None when either rig does not resolve or the bone has no role."""
    from . import skeleton_roles
    if (src_arm is None or dst_arm is None or getattr(src_arm, "type", "") != 'ARMATURE'
            or dst_arm.type != 'ARMATURE'):
        return None
    key = (src_arm.name, dst_arm.name)
    if key not in cache:
        a, b = _roles(src_arm), _roles(dst_arm)
        cache[key] = dict(skeleton_roles.role_pairs(a, b)) if a and b else {}
    return cache[key].get(bone)


def _bone_frame(arm_obj, bone_name):
    """*bone_name*'s posed frame as a 4x4 Matrix in the armature's space, turned by the
    object's rotation but not moved by its location; None without a posable bone.

    The location is left out on purpose: a port moves the whole rig by object
    location (``mesh_port_ops._translate_rig``), and a collider must travel with the
    body, not stay where the source rig stood.
    """
    if arm_obj is None or getattr(arm_obj, "pose", None) is None:
        return None
    pb = arm_obj.pose.bones.get(bone_name)
    if pb is None:
        return None
    rot = arm_obj.matrix_world.to_3x3().normalized().to_4x4()
    return rot @ pb.matrix


def _relocalise_collider(obj, src_arm, src_bone, dst_arm, dst_bone, eps=1e-6):
    """Turn *obj*'s transform from *src_bone*'s frame into *dst_bone*'s; True if changed.

    ``T' = M_dst^-1 @ M_src @ T`` keeps the collider where it was on the body, in
    rotation and in position: the bones' orientations may differ (another game's
    rig, a re-oriented bone), and so may their heads (several source bones collapsed
    onto one target bone -- MHWilds' Spine_0..2 onto DMC5's Stomach / Chest, 120-160
    mm apart).  Nothing happens without both bones or when the frames agree.
    """
    src = _bone_frame(src_arm, src_bone)
    dst = _bone_frame(dst_arm, dst_bone)
    if src is None or dst is None:
        return False
    d = dst.inverted_safe() @ src
    if all(abs(d[r][c] - (1.0 if r == c else 0.0)) < eps for r in range(4) for c in range(4)):
        return False
    obj.matrix_basis = d @ obj.matrix_basis
    return True


def _sync_capsule_offsets(relocalised):
    """Keep a capsule root's offset properties equal to its ends' positions.

    RE-Chain-Editor's export copies them from the ends anyway (syncCollisionOffsets);
    this keeps the scene consistent for anything that reads the properties.
    """
    for name, _bone in relocalised:
        obj = bpy.data.objects.get(name)
        if obj is None:
            continue
        kind = obj.get("TYPE")
        if kind == "RE_CHAIN_COLLISION_SINGLE":
            pg = getattr(obj, "re_chain_chaincollision", None)
            if pg is not None:
                pg.collisionOffset = obj.location
            continue
        root = obj.parent
        pg = getattr(root, "re_chain_chaincollision", None) if root is not None else None
        if pg is None:
            continue
        if kind == "RE_CHAIN_COLLISION_CAPSULE_START":
            pg.collisionOffset = obj.location
        elif kind == "RE_CHAIN_COLLISION_CAPSULE_END":
            pg.endCollisionOffset = obj.location


#: Chain properties that hold an *object name* and therefore need remapping when a
#: chain collection is duplicated.  Audited against RE-Chain-Editor's property groups:
#: these two are the only object references in the whole chain data model.  Everything
#: else that is a string there is a bone name (``constraintJntName``, ``jointHash``),
#: a file path (``colliderFilterInfoPath``), a UI label or a type marker -- bone names
#: must follow the new armature, so they are deliberately left alone.
LINK_GROUP_REFS = ("chainGroupAObject", "chainGroupBObject")


def _remap_internal_refs(obj, mapping):
    """Point *obj*'s modifier and constraint object references at the copies.

    ``Object.copy()`` keeps every such pointer on the original.  Parents are
    rewired by hand above, but nothing touched the rest: a copied capsule root's
    REChainGeometryNodes inputs (Socket_0 / Socket_1) still named the *source's*
    start/end empties, and hooks and constraints pointing inside the collection
    likewise -- so the ported capsules were drawn on the source rig, nudging an
    endpoint did not move the visible capsule, and they vanished if the source
    was deleted.  Export read the BoneName properties and was unaffected.

    Only references to objects of the copied set move; one to anything outside it
    (the armature) is left alone, which relocalise_node_frames deals with.
    Duck-typed like the rest of this file.
    """
    def swap(value):
        name = getattr(value, "name", None)
        return mapping.get(name) if isinstance(name, str) else None

    for mod in getattr(obj, "modifiers", ()):
        rna = getattr(mod, "bl_rna", None)
        for prop in (getattr(rna, "properties", ()) if rna is not None else ()):
            if (getattr(prop, "type", "") == 'POINTER' and not getattr(prop, "is_readonly", True)
                    and getattr(getattr(prop, "fixed_type", None), "identifier", "") == "Object"):
                new = swap(getattr(mod, prop.identifier, None))
                if new is not None:
                    setattr(mod, prop.identifier, new)
        # Geometry-nodes inputs are ID properties on the modifier itself.
        if getattr(mod, "type", "") == 'NODES' and hasattr(mod, "keys"):
            for key in list(mod.keys()):
                new = swap(mod[key])
                if new is not None:
                    mod[key] = new
    for con in getattr(obj, "constraints", ()):
        new = swap(getattr(con, "target", None))
        if new is not None:
            con.target = new


def duplicate_chain_collection(collection, name, link_into=None):
    """Deep-copy a chain collection and return ``(new_collection, {old: new})``.

    Blender's own duplicate is not enough on its own: it remaps *pointer* references
    (constraint targets, parents) but cannot touch ``chainGroupAObject`` /
    ``chainGroupBObject``, which are object **names** in a StringProperty. It has no
    way to know those strings denote objects, so a naive duplicate silently leaves the
    copy's links bound to the *original* collection's groups.

    Objects are copied by hand rather than through ``bpy.ops.object.duplicate()`` so
    the old->new mapping is exact; the operator version only leaves ``.001`` suffixes
    to guess from.

    The copy is a *real* chain collection, not a bag of objects: it carries
    RE-Chain-Editor's own ``~TYPE``/colour tags (without both, its collection poll
    in re_chain_propertyGroups.py rejects it and every chain tool goes blind to it),
    and the ``Chain Links - ...`` / ``Chain Collisions - ...`` sub-collections are
    recreated as sub-collections rather than flattened into one level.

    The collision shapes are treated as **one** set, gathered from wherever the
    source keeps them -- its sibling .clsp when it has one, else inside the chain
    collection itself.  Never both: a .chain2 may carry internal collisions *and*
    have a .clsp, but the two are unrelated (shapes are authored inside the .chain2
    and exported as a .clsp, which is why they look alike), and copying both would
    double every capsule.

    They always land *inside* this copy, in its own ``Chain Collisions - ...``,
    parented to its chain header -- for both target formats.  A standalone .clsp
    collection is what *import* produces, not something to build: RE-Chain-Editor
    exports a .clsp from a collection carrying a chain header, and its own
    clspErrorCheck rejects a header-less one outright ("No Chain Header object in
    collection") -- confirmed against a natively imported .clsp, which fails it
    too.  So a .chain2 target gets its colliders inline exactly like .chain does,
    which is also how RE9's own shipped .chain2 holds them, and the .clsp is
    exported from there.
    """
    parent = link_into
    if parent is None:
        parents = [c for c in bpy.data.collections
                   if collection.name in {ch.name for ch in c.children}]
        parent = parents[0] if parents else bpy.context.scene.collection

    new_col = bpy.data.collections.new(name)
    _copy_collection_props(collection, new_col)
    new_col.color_tag = CHAIN_COLOR_TAG
    new_col["~TYPE"] = CHAIN_COLLECTION_TYPE
    parent.children.link(new_col)

    mapping = {}
    originals = []

    def copy_objects(src_objs, dst_col):
        for obj in src_objs:
            copy = obj.copy()
            if obj.data is not None:
                copy.data = obj.data.copy()
            mapping[obj.name] = copy
            dst_col.objects.link(copy)
            originals.append(obj)

    def rename_child(child_name):
        # RE-Chain-Editor names these "Chain Links - <chain collection>", so the
        # copy's children have to follow the copy, not keep pointing at the original.
        return child_name.replace(collection.name, name) if collection.name in child_name \
            else f"{child_name} - {name}"

    def copy_tree(src_col, dst_col):
        # Collision shapes are placed by format below, not copied in place.
        copy_objects([o for o in src_col.objects
                      if o.get("TYPE") not in COLLISION_OBJECT_TYPES], dst_col)
        for child in src_col.children:
            if _collision_objects(child):
                continue
            new_child = bpy.data.collections.new(rename_child(child.name))
            new_child.color_tag = child.color_tag
            _copy_collection_props(child, new_child)
            dst_col.children.link(new_child)
            copy_tree(child, new_child)

    copy_tree(collection, new_col)

    clsp = _sibling_clsp_collection(collection)
    colliders = _collision_objects(clsp if clsp is not None else collection)
    if colliders:
        container = bpy.data.collections.new(f"Chain Collisions - {name}")
        container["TYPE"] = CHAIN_COLLISION_COLLECTION_TYPE
        new_col.children.link(container)
        copy_objects(colliders, container)

    # parents second: the whole set has to exist before it can be rewired, and a
    # parent outside the collection (the armature) is left pointing where it was
    for obj in originals:
        copy = mapping[obj.name]
        if obj.parent is not None:
            copy.parent = mapping.get(obj.parent.name, obj.parent)
            copy.matrix_parent_inverse = obj.matrix_parent_inverse.copy()
        _remap_internal_refs(copy, mapping)

    # Collision roots hang off the chain header, and that is not inherited: a
    # .chain/.chain2 creates them parented to it (blender_re_chain.py:830,866)
    # while a .clsp creates them parentless (blender_re_clsp.py:400,434).  Carrying
    # the source's own answer across is what made every capsule of a .clsp-sourced
    # port fail RE-Chain-Editor's export check with "object must be parented to a
    # chain header object".  Only the roots move; the capsule endpoints stay
    # parented to their own root either way.
    header = next((mapping[o.name] for o in originals
                   if o.get("TYPE") == "RE_CHAIN_HEADER"), None)
    if header is not None:
        for src in colliders:
            if src.get("TYPE") not in COLLIDER_TYPES:
                continue
            copy = mapping[src.name]
            copy.parent = header
            copy.matrix_parent_inverse.identity()

    # The header is named after its own collection on import, so a copy that keeps
    # the source's name reads as the wrong format ("CHAIN_HEADER foo.chain2" sitting
    # in a .chain).  Nothing resolves it by name, so this is purely legibility.
    if header is not None:
        header.name = f"CHAIN_HEADER {name}"

    remap_link_group_refs(new_col, {k: v.name for k, v in mapping.items()})
    return new_col, mapping


def remap_link_group_refs(collection, name_map):
    """Point every chain link in *collection* at the copied groups, not the originals.

    Returns the number of properties rewritten.  Values that are not object names are
    left alone: RE-Chain-Editor falls back to storing a raw hash as a digit string
    when it cannot find the group object, and that must survive untouched.
    """
    fixed = 0
    for obj in collection.all_objects:
        if obj.get("TYPE") != "RE_CHAIN_LINK":
            continue
        pg = getattr(obj, "re_chain_chainlink", None)
        if pg is None:
            continue
        for attr in LINK_GROUP_REFS:
            old = getattr(pg, attr, "")
            if old and old in name_map:
                setattr(pg, attr, name_map[old])
                fixed += 1
    return fixed


#: RE-Chain-Editor's own tags for a chain node and the angle-limit frame under it.
NODE_TYPE = "RE_CHAIN_NODE"
NODE_FRAME_TYPE = "RE_CHAIN_NODE_FRAME"

#: The node's two bone constraints.  ``BoneName`` is a COPY_LOCATION and
#: ``BoneRotation`` a COPY_ROTATION, both onto the same bone.
NODE_CONSTRAINTS = ("BoneName", "BoneRotation")


def _rot3(matrix):
    """A mathutils matrix's rotation as a row-major nested tuple, scale removed."""
    m = matrix.to_3x3()
    m.normalize()
    return tuple(tuple(m[r][c] for c in range(3)) for r in range(3))


def _bone_rot(arm_obj, bone_name):
    """A bone's world rotation, or None if the rig has no such bone.

    Read off the *pose* bone, since COPY_ROTATION copies the pose -- which for a rig
    at rest is the rest matrix, and for one that is not is still the right answer.
    """
    if arm_obj is None or arm_obj.type != 'ARMATURE':
        return None
    pb = arm_obj.pose.bones.get(bone_name)
    return None if pb is None else _rot3(arm_obj.matrix_world @ pb.matrix)


def relocalise_node_frames(collection, target_armature, dry_run=False):
    """Re-express every node's angle-limit direction against the target rig's bones.

    Returns ``{'relocalised', 'unchanged', 'missing', 'no_source'}`` -- ``missing``
    lists ``(node, bone)`` the target rig does not have, ``no_source`` the nodes whose
    constraint names no armature to measure the old orientation on.

    The port carries a frame's rotation as the **local** value RE-Chain-Editor exports,
    and that value only means the same direction while the bone underneath it means the
    same axes.  So the direction is re-derived rather than copied::

        frame_local_new = target_bone_rot^-1 @ source_bone_rot @ frame_local_old

    which is ``bone_correction.relocalise_frame`` applied to the frame's world
    rotation.  Within one convention family the two bone rotations are equal and the
    product collapses to the original -- that is why this can run unconditionally
    instead of being gated on a family check that would then have to be kept in step
    with ``mesh_port_ops.in_family_a``.

    **The source rotation comes from the constraint's own target**, not from a
    parameter: after a port the copied nodes are still constrained to the rig they came
    from, which is exactly the "before" this needs, and reading it from there means a
    collection assembled some other way still measures against whatever actually drives
    it.  The constraints are then repointed at *target_armature*, so what the viewport
    shows is what will be exported -- leaving them on the old rig would make the scene
    disagree with the file by the very angle this corrects.
    """
    # Imported here rather than at module scope: everything else in this file is
    # duck-typed, which is what lets tests/test_chain_convert.py cover it with plain
    # stubs.  Only this one function needs a real rotation type.
    from mathutils import Matrix

    relocalised = unchanged = same_rig = 0
    missing, no_source = [], []

    for obj in list(collection.all_objects):
        if obj.get("TYPE") != NODE_TYPE:
            continue
        con = obj.constraints.get(NODE_CONSTRAINTS[0])
        bone = getattr(con, "subtarget", "") if con is not None else ""
        if not bone:
            continue

        src_arm = getattr(con, "target", None)
        if src_arm is not None and src_arm == target_armature:
            # Already on the target rig -- an in-place mesh port got there first.
            # Then "before" and "after" are the same bone and nothing can be
            # re-expressed; the caller warns when that matters.
            same_rig += 1
        src_rot = _bone_rot(src_arm, bone)
        dst_rot = _bone_rot(target_armature, bone)
        if dst_rot is None:
            missing.append((obj.name, bone))
            continue
        if src_rot is None:
            no_source.append((obj.name, bone))
            continue

        frame = next((c for c in obj.children
                      if c.get("TYPE") == NODE_FRAME_TYPE), None)
        if src_rot == dst_rot:
            unchanged += 1
        elif frame is not None:
            relocalised += 1
            if not dry_run:
                world = mat3_mul(src_rot, _rot3(frame.matrix_local))
                local = relocalise_frame(dst_rot, world)
                saved = frame.rotation_mode
                frame.rotation_mode = 'QUATERNION'
                frame.rotation_quaternion = Matrix(local).to_quaternion()
                frame.rotation_mode = saved

        if not dry_run:
            for name in NODE_CONSTRAINTS:
                c = obj.constraints.get(name)
                if c is not None and getattr(c, "subtarget", ""):
                    c.target = target_armature

    return {'relocalised': relocalised, 'unchanged': unchanged,
            'missing': missing, 'no_source': no_source, 'same_rig': same_rig}


def collider_attach_bones(collection):
    """The distinct bone names every collider in *collection* is bound to.

    Handy for auditing an asset before conversion, and for comparing a converted
    result against a hand-made one.
    """
    return sorted({con.subtarget for _obj, con in iter_collider_bindings(collection)})
