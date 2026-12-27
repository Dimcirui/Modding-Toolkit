"""Quick make, shared part: a non-REE model (MMD / VRChat / Endfield...) to a game's mesh.

Every game runs the same steps.  A ``QuickProfile`` holds what differs per game:
reference skeleton, target preset, the post-align / aux-bone fixups, material presets,
zip prefix.  ``games/<game>/quick_make.py`` owns the profile, the operators and the export
side (which follows the game's own batch exporter).

The source and reference armatures are paired at import-align time (ID pointers in
custom properties on both), so later buttons find one from the other without the user
selecting both in order.
"""

import fnmatch
import json
import math
import os
import re
from dataclasses import dataclass, field
from typing import Callable, Optional

import bpy
from mathutils import Matrix, Vector

from .i18n import T
from . import pose_bake, weight_utils

#: Source -> reference and reference -> source, ID pointers
KEY_REF = "mt_quick_ref"
KEY_SRC = "mt_quick_src"
#: Twist-slot choice made at import-align; align and rename must use the same one
KEY_TWIST = "mt_quick_keep_twist"
#: Conversion done (on the reference; a second copy on the source survives a lost pair)
KEY_DONE = "mt_quick_converted"
KEY_DONE_SRC = "mt_quick_converted_src"
#: Source already brought to T-pose (MMD's A -> T must not run twice)
KEY_TPOSED = "mt_quick_tposed"
#: Source already aligned to the reference
KEY_ALIGNED = "mt_quick_aligned"
#: Source-specific import preparation done
KEY_PREPARED = "mt_quick_prepared"
# A converted pair must not be resumed through another game's workspace.
KEY_GAME = "mt_quick_game"
#: On scenes and collections that only show exported files read back
KEY_PREVIEW = "mt_quick_preview"

_ADDON_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@dataclass
class QuickProfile:
    """What quick make needs to know about one target game."""
    game_code: str
    #: Scene attribute holding the game's quick-make workspace (has ``source_preset``)
    ws_attr: str
    #: Reference bones whose world heights calibrate the scale, in a fixed order
    ref_arm_bones: tuple
    #: (ref armature or None) -> target bone preset file name, or None
    target_preset: Callable
    #: (preset) -> message when this source belongs to another port, else None
    route: Callable
    #: (context) -> (reference-skeleton game dir, file name) under assets/reference_skeletons
    ref_skeleton: Optional[Callable] = None
    #: (ref armature) -> int: strip what the reference brings but the game's skeleton lacks
    strip_ref: Optional[Callable] = None
    #: (op, context) -> armature or None (reported): used instead of the two above by a
    #: game whose reference is T-posed and already in its mesh collection
    import_ref: Optional[Callable] = None
    #: How far the reference's soles are below its origin (m): both rigs are compared
    #: standing on the ground, then come down together
    ref_lift: float = 0.0
    #: (op, context, ref, meshes) -> meshes: last conversion step; None = nothing
    finish: Optional[Callable] = None
    #: The game cannot drive helper bones: what a Unity constraint did becomes weight
    share_constraints: bool = False
    #: Parentless bones the game's own skeleton has besides *root_bone*
    native_roots: tuple = ()
    #: (context, ref): fixups after the snap ("optimize skeleton"); None = nothing
    post_align: Optional[Callable] = None
    #: (context, ref): aux bones and weights once meshes are bound; None = nothing
    aux: Optional[Callable] = None
    #: (preset, context, src, ref) -> degrees to raise the clavicle children, or None
    clavicle_raise: Optional[Callable] = None
    root_bone: str = "root"
    #: assets/mdf_presets/<dir>
    material_dir: str = ""
    generic_preset: str = "standard"
    #: ((preset, (lowercase substrings...)), ...) tried in order by name
    material_keywords: tuple = ()
    #: Scene attribute of the game's MDF generator settings
    gen_settings_attr: str = ""
    #: zip file name prefix ("MHWilds")
    zip_prefix: str = ""
    #: text-key overrides {shared key: game key}, for messages that name the game
    keys: dict = field(default_factory=dict)
    extra: dict = field(default_factory=dict)
    # Source fitting that still needs the untouched native landmarks.
    pre_snap: Optional[Callable] = None


def tr(profile, key):
    """T() of *key*, or of the profile's own key for it."""
    return T(profile.keys.get(key, key) if profile is not None else key)


# ── pairing ───────────────────────────────────────────────────────────────────

def link_pair(src, ref, *, keep_twist):
    src[KEY_REF] = ref
    src[KEY_TWIST] = bool(keep_twist)
    ref[KEY_SRC] = src


def armature(obj):
    return obj if isinstance(obj, bpy.types.Object) and obj.type == 'ARMATURE' else None


def obj_prop(obj, key):
    """Object pointer in a custom property; None when missing or deleted."""
    try:
        return obj.get(key)
    except (ReferenceError, TypeError):
        return None


def find_pair(context):
    """(source, reference), or (None, None).

    The pair recorded on the active armature first; without one, the skill's selection
    convention: two armatures selected, the active one is the game skeleton."""
    active = armature(context.active_object)
    if active is None and context.active_object is not None:
        # the active object is a mesh under an armature
        active = armature(context.active_object.parent)
    if active is not None:
        ref = armature(obj_prop(active, KEY_REF))
        if ref is not None:
            return active, ref
        src = armature(obj_prop(active, KEY_SRC))
        if src is not None:
            return src, active
        # A newly imported Unity source has no reference yet. Do not borrow
        # the only other converted pair in the scene for T-pose or grafting.
        if active.get("mtk_unity_source") and active.select_get() and len(context.selected_objects) == 1:
            return None, None
    arms = [o for o in context.selected_objects if o.type == 'ARMATURE']
    if active is not None and len(arms) == 2 and active in arms:
        other = arms[0] if arms[1] == active else arms[1]
        return other, active
    return scene_pair(context)


def scene_pair(context):
    """The scene's one converted pair, when the selection does not name one.

    A quick-make scene holds the source, its game skeleton and the collections the
    game needs, so there is nothing to pick; with two or more pairs it is (None, None)
    and the caller asks for a selection."""
    pairs = []
    for o in context.scene.objects:
        if o.type != 'ARMATURE':
            continue
        ref = armature(obj_prop(o, KEY_REF))
        if ref is not None and ref.name in context.scene.objects and (o, ref) not in pairs:
            pairs.append((o, ref))
    return pairs[0] if len(pairs) == 1 else (None, None)


def source_of(context):
    """The armature to convert: the paired one, else the active armature, else the
    scene's only armature."""
    src, _ref = find_pair(context)
    if src is not None:
        return src
    active = armature(context.active_object)
    if active is None and context.active_object is not None:
        active = armature(context.active_object.parent)
    if active is not None:
        return active
    arms = [o for o in context.scene.objects if o.type == 'ARMATURE']
    return arms[0] if len(arms) == 1 else None


def keep_twist(src, settings):
    v = src.get(KEY_TWIST)
    return (not settings.ignore_aux_bones) if v is None else bool(v)


def set_presets(context, src, ref, profile):
    """Set the panel's source / target presets and twist slots to this pair's.  Returns
    an error key on failure."""
    settings = context.scene.mhw_suite_settings
    x = resolve_source_preset(context, src, profile)
    if x is None or profile.route(x):
        return "mhws.quick.no_source_preset"
    y = profile.target_preset(ref)
    if y is None:
        return profile.keys.get("mhws.operators.no_wilds_preset_detected",
                                "mhws.operators.no_wilds_preset_detected")
    settings.import_preset_enum = x
    settings.pose_import_preset_enum = x
    settings.target_preset_enum = y
    settings.ignore_aux_bones = not keep_twist(src, settings)
    return None


def detect_target_preset(game_code, ref=None):
    """The game's bone (Y) preset file: the first in assets/presets/bone whose
    ``preset_info.game_code`` matches, else coverage detection against *ref* (>= 95%)."""
    bone_dir = os.path.join(_ADDON_ROOT, "assets", "presets", "bone")
    if os.path.isdir(bone_dir):
        for fname in sorted(os.listdir(bone_dir)):
            if not fname.endswith('.json'):
                continue
            try:
                with open(os.path.join(bone_dir, fname), encoding='utf-8') as fh:
                    if json.load(fh).get('preset_info', {}).get('game_code') == game_code:
                        return fname
            except Exception:
                continue
    if ref is not None:
        from .bone_mapper import auto_detect_preset
        return auto_detect_preset(ref, is_import_x=False)
    return None


def select_only(context, objs, active):
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    context.view_layer.objects.active = active


# ── source preset ─────────────────────────────────────────────────────────────
# Any Toolkit bone preset (assets/presets/import) can drive the flow.  The exceptions
# are sources with a port of their own (profile.route).

_PREPROCESS_X_CANDIDATES = ("MMD.json", "VRChat.json")
_PREPROCESS_MIN_RATIO = 0.30
_ARM_SLOTS = ("upperarm_L", "upperarm_R", "forearm_L", "forearm_R", "hand_L", "hand_R")

_source_item_cache = []


#: The workspace's source type.  MMD and VRChat are the sources with a fast path of
#: their own (VRChat: import from the Unity sources, PhysBone physics, lilToon
#: materials, its own buttons); Other is everything else, kept to the right.
SOURCE_KINDS = (('MMD', "MMD", ""), ('VRCHAT', "VRChat", ""), ('OTHER', "Other", ""))


def locked_kinds(ws):
    """Source types this game's quick make does not offer yet (drawn greyed out);
    a workspace class lists them in ``LOCKED_KINDS``."""
    return getattr(type(ws), "LOCKED_KINDS", frozenset())


def source_kind(ws):
    """The workspace's source type, Other when the stored one is locked for this game."""
    kind = getattr(ws, "source_kind", 'OTHER')
    return 'OTHER' if kind in locked_kinds(ws) else kind


def is_vrchat(ws):
    return source_kind(ws) == 'VRCHAT'


#: The bone preset each fast-path source type starts with (still changeable after).
KIND_PRESETS = {'MMD': "MMD.json", 'VRCHAT': "VRChat.json"}


def source_kind_changed(ws, context):
    """MMD and VRChat set the source preset to their own; VRChat materials go through
    lilToon (the rest falls back to the game's presets), other sources have no lilToon
    .mat to read."""
    preset = KIND_PRESETS.get(source_kind(ws))
    if preset and any(i[0] == preset for i in source_items(ws, context)):
        ws.source_preset = preset
    if not hasattr(ws, "material_mode"):          # MHWI: one way to make materials
        return
    if is_vrchat(ws):
        ws.material_mode = 'LILTOON'
    elif ws.material_mode == 'LILTOON':
        ws.material_mode = 'STANDARD'


def source_items(self, context):
    """Workspace source preset: auto-detect, or any bone preset."""
    from .bone_mapper import _list_preset_files
    items = [('AUTO', T("mhws.quick.source_auto"), "")]
    base = os.path.join(_ADDON_ROOT, "assets", "presets", "import")
    for name in _list_preset_files(True):
        label = name[:-5]
        try:
            with open(os.path.join(base, name), encoding="utf-8") as f:
                label = json.load(f).get("preset_info", {}).get("name") or label
        except (OSError, ValueError):
            pass
        items.append((name, label, ""))
    if [i[:2] for i in items] != [i[:2] for i in _source_item_cache]:
        _source_item_cache[:] = items
    return _source_item_cache


def detect_mmd_vrchat(source_arm_obj):
    """MMD.json / VRChat.json coverage; filename or None."""
    from .bone_mapper import BoneMapManager, STANDARD_BONE_NAMES
    from .ui_config import OPTIONAL_BONES
    best_preset = None
    best_ratio = 0.0
    for filename in _PREPROCESS_X_CANDIDATES:
        mapper = BoneMapManager()
        if not mapper.load_preset(filename, is_import_x=True):
            continue
        total = matched = 0
        for std_key in STANDARD_BONE_NAMES:
            if std_key in OPTIONAL_BONES:
                continue
            total += 1
            main, _ = mapper.get_matches_for_standard(source_arm_obj, std_key)
            if main:
                matched += 1
        if total == 0:
            continue
        ratio = matched / total
        if ratio > best_ratio:
            best_ratio = ratio
            best_preset = filename
    return best_preset if best_ratio >= _PREPROCESS_MIN_RATIO else None


def resolve_source_preset(context, src, profile):
    """The source's bone preset: picked in the workspace, else auto-detected (best
    coverage of all presets, >= 95%), else the loose MMD / VRChat detection."""
    ws = getattr(context.scene, profile.ws_attr, None)
    pick = getattr(ws, "source_preset", 'AUTO') if ws is not None else 'AUTO'
    if pick and pick != 'AUTO':
        return pick
    from .bone_mapper import auto_detect_preset
    found = auto_detect_preset(src, True)
    if found:
        return found
    return detect_mmd_vrchat(src)


def check_source(op, context, src, profile):
    """The source preset; reports and returns None when unknown, routed elsewhere, or
    when the rig cannot be used as is."""
    preset = resolve_source_preset(context, src, profile)
    if preset is None:
        op.report({'WARNING'}, T("mhws.quick.no_source_preset"))
        return None
    msg = profile.route(preset)
    if msg:
        op.report({'WARNING'}, msg)
        return None
    # No dedicated preparation and rest far from the current pose: going on would
    # quietly produce a wrong skeleton
    prof = source_profile(preset)
    if not (prof and prof.get("fbx_prep")) and not src.get(KEY_TPOSED) \
            and rest_differs_from_pose(src, preset):
        op.report({'WARNING'}, T("mhws.quick.rest_pose_unusable"))
        return None
    return preset


# ── source-specific handling (REE-Modding-Skill sources/<source>/03-mesh-port.md) ──
# Only sources the generic flow cannot handle get a line here.  Keys are bone-preset
# file-name prefixes.  The entries are about the source, not the target game.

SOURCE_PROFILES = {
    # Endfield FBX: rest pose lies down (Y up), stood up by a 90° pelvis rotation in the
    # current pose, wrapped in a 0.01-scaled empty; the current pose may hold a T-pose
    # with the chained bones levelled.
    "arknights": {
        "fbx_prep": True,
        # LOD1+ and shadow proxies by mesh name; only LOD0 stays
        "drop_mesh_patterns": ("*_lod[1-9]", "*shadowproxy*"),
        # the clavicles' current-pose rotation goes: levelled clavicles shrug in game
        "zero_pose_slots": ("clavicle_L", "clavicle_R"),
        # expressions go through shape keys: the face_Head subtree merges into the head;
        # corrective and throat bones into their parents
        "merge_subtrees": ("face_Head",),
        "merge_patterns": ("*_bend_jnt", "throat_M_a_*"),
        # once on the hunter skeleton, raise the clavicle children 12° or the
        # shoulders sag (Wilds; other games decide in their profile)
        "clavicle_raise": 12.0,
    },
}


def source_profile(preset):
    if not preset:
        return None
    for prefix, prof in SOURCE_PROFILES.items():
        if preset.lower().startswith(prefix):
            return prof
    return None


def _fbx_root(obj):
    while obj.parent is not None:
        obj = obj.parent
    return obj


def _unparent_keep(obj):
    world = obj.matrix_world.copy()
    obj.parent = None
    obj.matrix_world = world


def prepare_source(context, src, preset):
    """Source-specific import preparation, once.  Returns a note of what it did, or None.

    In the skill's order: delete LOD1+ / shadow-proxy meshes and empties -> unparent the
    armature and meshes and apply all transforms (the parent's scale does not reach pose
    translations, multiply it in by hand) -> zero the listed bones' pose -> bake the
    meshes in the current pose and apply it as rest -> rotate 90° about X when the height
    is not on Z."""
    prof = source_profile(preset)
    if prof is None or not prof.get("fbx_prep") or src.get(KEY_PREPARED):
        return None
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    root = _fbx_root(src)
    meshes = pose_bake.attached_meshes(src)
    drop = [m for m in meshes
            if any(fnmatch.fnmatch(m.name.lower(), pat) for pat in prof["drop_mesh_patterns"])]
    keep = [m for m in meshes if m not in drop]
    for m in drop:
        bpy.data.objects.remove(m, do_unlink=True)

    scale = src.matrix_world.to_scale().x
    for obj in [src] + keep:
        _unparent_keep(obj)
    empties = [o for o in ([root] + list(root.children_recursive))
               if o.type == 'EMPTY'] if root is not src else []
    for o in empties:
        bpy.data.objects.remove(o, do_unlink=True)

    for m in keep:
        if m.data.users > 1:
            m.data = m.data.copy()
    select_only(context, [src] + keep, src)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if abs(scale - 1.0) > 1e-6:
        for pb in src.pose.bones:
            pb.location = pb.location * scale

    from .bone_mapper import BoneMapManager
    mapper = BoneMapManager()
    zeroed = []
    if mapper.load_preset(preset, is_import_x=True):
        for slot in prof.get("zero_pose_slots", ()):
            name, _aux = mapper.get_matches_for_standard(src, slot)
            pb = src.pose.bones.get(name or "")
            if pb is not None:
                pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
                pb.rotation_euler = (0.0, 0.0, 0.0)
                zeroed.append(pb.name)

    # the bake reads evaluated bone matrices: without a refresh it bakes the old pose
    context.view_layer.update()
    pose_bake.bake_pose_to_rest(src, context)

    # Units: an FBX with a 0.01 empty imported at global scale 1 is about 2 cm tall (the
    # skill imports these at 100).  Grounding and alignment tolerances are in metres, so
    # scale up to metres.  The pose is baked to rest already: no pose translations to scale.
    unit = 1.0
    pts = [m.matrix_world @ Vector(c) for m in keep for c in m.bound_box]
    if pts:
        height = max(max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3))
        if 0.0 < height < 0.2:
            unit = 10.0 ** round(math.log10(1.7 / height))
            for obj in [src] + keep:
                obj.matrix_world = Matrix.Scale(unit, 4) @ obj.matrix_world
            context.view_layer.update()
            select_only(context, [src] + keep, src)
            bpy.ops.object.transform_apply(location=True, rotation=False, scale=True)

    # height axis: a mesh bounding box taller in Y than Z is still Y-up
    pts = [m.matrix_world @ Vector(c) for m in keep for c in m.bound_box]
    if pts:
        span = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]
        if span[1] > span[2]:
            select_only(context, [src] + keep, src)
            src.rotation_euler.x += math.radians(90.0)
            for m in keep:
                if m.parent is None:
                    m.rotation_euler.x += math.radians(90.0)
            context.view_layer.update()
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

    # meshes back under the armature: grounding and scaling move only the armature
    # object, and a mesh that is not its child would stay behind
    context.view_layer.update()
    for m in keep:
        world = m.matrix_world.copy()
        m.parent = src
        m.matrix_parent_inverse = src.matrix_world.inverted()
        m.matrix_world = world

    src[KEY_PREPARED] = True
    select_only(context, (src,), src)
    return T("mhws.quick.prepared").format(
        lods=len(drop), empties=len(empties), zeroed=", ".join(zeroed) or "-",
        unit=f"×{unit:g}")


def rest_differs_from_pose(src, preset, tolerance=0.2):
    """True when base bones sit further apart between rest and current pose than
    *tolerance* of the model height: the real skeleton is in the current pose (Endfield
    style FBX) and rest cannot be used directly."""
    from .bone_mapper import BoneMapManager
    mapper = BoneMapManager()
    if not mapper.load_preset(preset, is_import_x=True):
        return False
    mw = src.matrix_world
    pairs = []
    for key in mapper.mapping_data:
        name, _aux = mapper.get_matches_for_standard(src, key)
        pb = src.pose.bones.get(name or "")
        if pb is not None:
            pairs.append((mw @ pb.bone.head_local, mw @ pb.head))
    if len(pairs) < 4:
        return False
    zs = [p[1].z for p in pairs]
    height = max(zs) - min(zs)
    if height <= 0:
        return False
    return max((a - b).length for a, b in pairs) > tolerance * height


def profile_merge_names(src, preset):
    """Bones the source profile merges into their parents (whole subtrees and by name)."""
    prof = source_profile(preset)
    if prof is None:
        return []
    bones = src.data.bones
    out = []
    for root_name in prof.get("merge_subtrees", ()):
        b = bones.get(root_name)
        if b is not None:
            out.append(b.name)
            out.extend(c.name for c in b.children_recursive)
    pats = prof.get("merge_patterns", ())
    out.extend(b.name for b in bones if any(fnmatch.fnmatchcase(b.name, p) for p in pats))
    seen = set()
    return [n for n in out if not (n in seen or seen.add(n))]


def raise_clavicle_children(context, ref, degrees, y_preset):
    """Raise the clavicles' direct children (upper arm and helpers on the clavicle) by
    *degrees* about the clavicle head: the clavicle's own direction and head stay, the
    children keep their direction and their subtrees translate along; the clavicle-weighted
    part of the mesh turns by the same angle, the subtree parts move with their
    translations (skill: clavicle tilt).  Returns the clavicles raised."""
    from .bone_mapper import BoneMapManager
    mapper = BoneMapManager()
    if not y_preset or not mapper.load_preset(y_preset, is_import_x=False):
        return []
    clavs = []
    for slot in ("clavicle_L", "clavicle_R"):
        mains = (mapper.mapping_data.get(slot) or {}).get("main") or []
        if mains and mains[0] in ref.data.bones and ref.data.bones[mains[0]].children:
            clavs.append(mains[0])
    if not clavs:
        return []

    bones = ref.data.bones
    # the clavicles' rest direction is put back afterwards
    saved = {n: (bones[n].head_local.copy(), bones[n].tail_local.copy()) for n in clavs}
    select_only(context, (ref,), ref)
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = ref.data.edit_bones
    rolls = {n: ebs[n].roll for n in clavs}
    for n in clavs:
        for ch in ebs[n].children:
            ch.use_connect = False
    bpy.ops.object.mode_set(mode='POSE')
    for pb in ref.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    context.view_layer.update()

    up = Vector((0.0, 0.0, 1.0))
    for n in clavs:
        pb = ref.pose.bones[n]
        head = pb.head.copy()
        child = max(pb.children, key=lambda c: len(c.children_recursive))
        h = child.head - head
        h.z = 0.0
        if h.length < 1e-6:
            continue
        axis = h.normalized().cross(up).normalized()
        rot = Matrix.Rotation(math.radians(degrees), 4, axis)
        pivot = Matrix.Translation(head) @ rot @ Matrix.Translation(-head)
        child_mats = {c.name: c.matrix.copy() for c in pb.children}
        pb.matrix = pivot @ pb.matrix
        context.view_layer.update()
        for c in pb.children:
            target = child_mats[c.name].copy()
            target.translation = pivot @ child_mats[c.name].translation
            c.matrix = target
            context.view_layer.update()

    pose_bake.bake_pose_to_rest(ref, context)

    # the clavicle's own direction back (its head never moved)
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = ref.data.edit_bones
    for n in clavs:
        head, tail = saved[n]
        eb = ebs[n]
        eb.tail = eb.head + (tail - head)
        eb.roll = rolls[n]
    bpy.ops.object.mode_set(mode='OBJECT')
    return clavs


# ── import & align ────────────────────────────────────────────────────────────

def drop_to_ground(context, arm):
    """Move the armature with its meshes so the lowest mesh point sits at Z=0.  Returns
    the distance moved (m)."""
    depsgraph = context.evaluated_depsgraph_get()
    lowest = None
    for mesh in pose_bake.attached_meshes(arm):
        ev = mesh.evaluated_get(depsgraph)
        mw = ev.matrix_world
        for corner in ev.bound_box:
            z = (mw @ Vector(corner)).z
            lowest = z if lowest is None else min(lowest, z)
    if lowest is None or abs(lowest) < 1e-6:
        return 0.0
    mw = arm.matrix_world.copy()
    mw.translation.z -= lowest
    arm.matrix_world = mw
    context.view_layer.update()
    return -lowest


def _arm_axis_means(source_arm_obj, ref_arm_obj, detected_preset, ref_bones, axis):
    from .bone_mapper import BoneMapManager
    mw_ref = ref_arm_obj.matrix_world
    ref_v = [getattr(mw_ref @ ref_arm_obj.pose.bones[n].head, axis)
             for n in ref_bones if ref_arm_obj.pose.bones.get(n)]
    mapper = BoneMapManager()
    mapper.load_preset(detected_preset, is_import_x=True)
    mw_src = source_arm_obj.matrix_world
    src_v = []
    for slot in _ARM_SLOTS:
        main_name, _ = mapper.get_matches_for_standard(source_arm_obj, slot)
        if main_name and source_arm_obj.pose.bones.get(main_name):
            src_v.append(getattr(mw_src @ source_arm_obj.pose.bones[main_name].head, axis))
    return ref_v, src_v


def calc_arm_scale(source_arm_obj, ref_arm_obj, detected_preset, ref_bones):
    """Reference / source mean world-Z of the arm bones."""
    ref_z, src_z = _arm_axis_means(source_arm_obj, ref_arm_obj, detected_preset, ref_bones, "z")
    if not ref_z or not src_z:
        return 1.0
    return (sum(ref_z) / len(ref_z)) / (sum(src_z) / len(src_z))


def calc_y_offset(source_arm_obj, ref_arm_obj, detected_preset, ref_bones):
    """mean(ref_y) - mean(src_y) of the arm bones' world Y."""
    ref_y, src_y = _arm_axis_means(source_arm_obj, ref_arm_obj, detected_preset, ref_bones, "y")
    if not ref_y or not src_y:
        return 0.0
    return (sum(ref_y) / len(ref_y)) - (sum(src_y) / len(src_y))


def align_pair(context, src, ref, profile, *, optimize=True):
    """Snap the reference's base bones onto the source, then the game's fixups."""
    if profile.pre_snap is not None:
        profile.pre_snap(context, src, ref)
    select_only(context, (src, ref), ref)
    bpy.ops.modder.universal_snap()
    src[KEY_ALIGNED] = True
    if optimize and profile.post_align is not None:
        select_only(context, (ref,), ref)
        profile.post_align(context, ref)


def preprocess(op, context, src, profile, *, tpose=True, ground_to_mesh=True,
               keep_twist=False, align_bones=True, optimize=True):
    """Import the reference skeleton, ground, scale and offset the source to it, pair
    the two, and (optionally) snap.  Returns the reference, or None after a report."""
    from . import ref_skeleton, ref_model_ops
    settings = context.scene.mhw_suite_settings

    # 1. source preset -- any bone preset; sources with a port of their own go there
    detected = check_source(op, context, src, profile)
    if detected is None:
        return None
    settings.import_preset_enum = detected
    settings.pose_import_preset_enum = detected
    # twist slots decide both alignment and renaming, so they are recorded on the pair
    settings.ignore_aux_bones = not keep_twist

    # 1.5 source-specific import preparation, once
    done = prepare_source(context, src, detected)
    if done:
        op.report({'INFO'}, done)

    # 2. T-pose when the arms are not level (once: quick make's T-pose button counts)
    if tpose:
        level_to_tpose(context, src, detected)

    # 3. reference skeleton (bundled, A-pose) -> strip -> T-pose.  The T-pose has to come
    # first: scale, offset and snap all assume a T-posed reference.
    if profile.import_ref is not None:
        ref = profile.import_ref(op, context)
        if ref is None:
            return None
    else:
        ref_dir, ref_file = profile.ref_skeleton(context)
        ref = ref_skeleton.import_reference_armature(ref_dir, ref_file)
        if ref is None:
            op.report({'ERROR'}, T("mhws.operators.ref_skeleton_import_failed").format(name=ref_file))
            return None

        profile.strip_ref(ref)

        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        ref.select_set(True)
        context.view_layer.objects.active = ref
        bpy.ops.modder.ree_to_tpose()
    lift = profile.ref_lift
    if lift:
        ref.location.z += lift
        context.view_layer.update()

    y_preset = profile.target_preset(ref)
    if y_preset is None:
        op.report({'WARNING'}, tr(profile, "mhws.operators.no_wilds_preset_detected"))
        return None
    settings.target_preset_enum = y_preset

    # Ground: for non-REE sources the lowest mesh point (the heel sole, not the foot
    # bone).  The scale compares world arm heights, so ground first, then scale about
    # the ground.
    bpy.ops.object.mode_set(mode='OBJECT')
    # A later outfit (especially shoes) must not establish a new ground
    # plane, scale or offset for a body that was already converted.
    fit = src.get("mtk_unity_fit")
    if fit is not None:
        ground_shift, scale, dy = fit
        src.location.z += ground_shift
        context.view_layer.update()
    else:
        ground_shift = drop_to_ground(context, src) if ground_to_mesh else 0.0
        scale = calc_arm_scale(src, ref, detected, profile.ref_arm_bones)
    bpy.ops.object.select_all(action='DESELECT')
    src.select_set(True)
    context.view_layer.objects.active = src
    loc = src.matrix_world.translation.copy()
    bpy.ops.transform.resize(value=(scale, scale, scale),
                             center_override=(loc.x, loc.y, 0.0))
    bpy.ops.object.transform_apply(scale=True)
    if src.get("mtk_unity_source"):
        # Absolute height also changes when grounding or culling the top bone.
        src["mtk_unity_port_scale"] = scale

    # 4. Y offset
    context.view_layer.update()
    if fit is None:
        dy = calc_y_offset(src, ref, detected, profile.ref_arm_bones)
    if src.get("mtk_unity_source"):
        src["mtk_unity_fit"] = [ground_shift, scale, dy]
        # The FBX scene origin is not a bone. Carry it through grounding,
        # scaling about (loc.x, loc.y, 0) and the applied alignment offset.
        offset = dy if abs(dy) > 1e-4 or ground_to_mesh else 0.0
        src["mtk_unity_port_origin"] = (loc.x * (1 - scale), loc.y * (1 - scale) + offset,
                                        ground_shift * scale)
    # grounding moved the armature: apply the location too, or it stays in the transform
    if abs(dy) > 1e-4 or ground_to_mesh or lift:
        src.location.y += dy
        src.location.z -= lift
        ref.location.z -= lift
        bpy.ops.object.select_all(action='DESELECT')
        src.select_set(True)
        for child in src.children:
            if child.type == 'MESH':
                child.select_set(True)
        context.view_layer.objects.active = src
        # transform_apply refuses data with more than one user, and an mmd_tools import
        # leaves the body mesh with several (references from mmd_tools' own data, which
        # isolate_users does not split).  The object gets its own copy.
        for child in context.selected_objects:
            if child.type == 'MESH' and child.data.users > 1:
                child.data = child.data.copy()
        bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)

    # The bundled FBX lands loose in the scene root; the exporter and the MDF panel look
    # for a .mesh collection (same as Import Reference Model).
    if profile.import_ref is not None:
        col = mesh_collection_of(ref)
    else:
        col = ref_model_ops.move_into_mesh_collection([ref], os.path.splitext(ref_file)[0])

    link_pair(src, ref, keep_twist=keep_twist)
    ref[KEY_GAME] = profile.game_code

    # 5 + 6. snap, then the game's fixups on the aligned rig.  The aux-bone step needs the
    # meshes bound to the reference, so it runs in convert.
    if align_bones:
        align_pair(context, src, ref, profile, optimize=optimize)
        op.report({'INFO'}, T("mhws.operators.preprocess_done"))
    else:
        op.report({'INFO'}, T("mhws.quick.prepared_not_aligned"))
    if col is None:
        op.report({'WARNING'}, T("core.ref_model_ops.mesh_collection_skipped"))
    return ref


# ── convert steps ─────────────────────────────────────────────────────────────

def selected_bone_names(arm):
    """Selected bone names (readable in object mode too).  Every bone selected is how
    the FBX importer leaves a rig, not a pick: nothing."""
    out = []
    for pb in arm.pose.bones:
        sel = getattr(pb, "select", None)     # 5.0 moved selection onto pose bones
        if sel is None:
            sel = pb.bone.select
        if sel:
            out.append(pb.name)
    return out if len(out) < len(arm.pose.bones) else []


def merge_bones_into_parent(context, arm, bone_names):
    bones = arm.data.bones
    pairs = [(bones[n].parent.name, n) for n in bone_names
             if n in bones and bones[n].parent is not None]
    if pairs:
        select_only(context, (arm,), arm)
        weight_utils.merge_weights_and_delete_bones(arm, pairs)
    return len(pairs)


def _mapped_source_bones(context, src, aux=True):
    """Source bones the source preset maps (main and aux): the ones renaming handles.
    *aux* False: the main ones only."""
    from .bone_mapper import BoneMapManager
    mapper = BoneMapManager()
    if not mapper.load_preset(context.scene.mhw_suite_settings.import_preset_enum,
                              is_import_x=True):
        return set()
    out = set()
    for key in mapper.mapping_data:
        main, helpers = mapper.get_matches_for_standard(src, key)
        if main:
            out.add(main)
        if aux:
            out.update(helpers)
    return out


def _share_constraints(op, context, src, sources, plan, *, defer_cloth=False):
    """Weight of constrained helper bones onto the bones they follow (unity/constraints)."""
    from .unity import constraint_weights
    keep = _mapped_source_bones(context, src, aux=op.keep_twist) | {n for p in plan.paths for n in p.bones}
    rep = constraint_weights.apply(src, pose_bake.attached_meshes(src), sources, keep)
    shown = lambda names: ", ".join(names[:6]) + (" …" if len(names) > 6 else "")
    if rep["shared"]:
        op.report({'INFO'}, T("core.unity.constraints_shared").format(
            n=len(rep["shared"]), names=shown(rep["shared"])))
    if rep["unsupported"]:
        op.report({'WARNING'}, T("core.unity.constraints_lost").format(
            n=len(rep["unsupported"]), names=shown(rep["unsupported"])))
    if rep["cloth"] and not (defer_cloth and any(
            ob.get("mtk_unity_cloth") for ob in pose_bake.attached_meshes(src))):
        op.report({'WARNING'}, T("core.unity.cloth_lost").format(n=rep["cloth"]))
        if rep.get("cloth_names") and hasattr(context.scene, "mhwi_quick_ws") and op.bl_idname.startswith("mhwi."):
            op.report({'WARNING'}, T("mhwi.quick.cloth_names").format(names=shown(rep["cloth_names"])))


def bind_unweighted_meshes(src):
    """Meshes of *src* with no weight at all: bound whole to their parent bone.

    A mesh parented to a bone (no Armature modifier, no groups) rides that bone in the
    source; converted as is it has nothing to rename, and exported it follows bone 0
    (root) -- a hat or a hair piece left behind when the head moves.  Bound here to the
    parent bone, it is renamed and rebound with everything else.  A mesh parented to
    the armature itself has no parent bone and stays as it is: nothing says which bone
    it belongs to.  Returns (bound names, left names)."""
    bound, left = [], []
    for obj in pose_bake.attached_meshes(src):
        if any(g.weight > 0.0 for v in obj.data.vertices for g in v.groups):
            continue
        bone = obj.parent_bone if obj.parent is src and obj.parent_type == 'BONE' else ""
        if not bone or bone not in src.data.bones:
            left.append(obj.name)
            continue
        world = obj.matrix_world.copy()
        obj.parent_type = 'OBJECT'
        obj.parent_bone = ""
        obj.matrix_world = world
        vg = obj.vertex_groups.get(bone) or obj.vertex_groups.new(name=bone)
        vg.add(range(len(obj.data.vertices)), 1.0, 'REPLACE')
        mod = next((m for m in obj.modifiers if m.type == 'ARMATURE'), None)
        if mod is None:
            mod = obj.modifiers.new("Armature", 'ARMATURE')
        mod.object = src
        bound.append(obj.name)
    return bound, left


def merge_orphan_groups(context, src, ref, meshes):
    """Before renaming: source-bone vertex groups that will not be renamed and have no
    same-named bone on the reference (not grafted) merge into the nearest ancestor that
    stays.  Returns the number of groups merged."""
    keep = _mapped_source_bones(context, src) | set(ref.data.bones.keys())
    bones = src.data.bones
    total = 0
    for mesh in meshes:
        merge = {}
        for vg in mesh.vertex_groups:
            if vg.name in keep or vg.name not in bones:
                continue
            anc = bones[vg.name].parent
            while anc is not None and anc.name not in keep:
                anc = anc.parent
            if anc is not None:
                merge[vg.name] = anc.name
        if merge:
            weight_utils.merge_vertex_groups([mesh], merge)
            total += len(merge)
    return total


def rename_vertex_groups(context, meshes):
    if not meshes:
        return
    select_only(context, meshes, meshes[0])
    bpy.ops.modder.direct_convert()


def rebind_meshes(context, meshes, ref):
    """Rebind meshes to the reference (keeping world transforms) and move them into its
    mesh collection."""
    target = ref.users_collection[0] if ref.users_collection else context.scene.collection
    for mesh in meshes:
        world = mesh.matrix_world.copy()
        mesh.parent = ref
        mesh.parent_type = 'OBJECT'
        mesh.matrix_parent_inverse = Matrix.Identity(4)
        mesh.matrix_world = world
        pose_bake.rebind(mesh, ref)
        for c in list(mesh.users_collection):
            if c != target:
                c.objects.unlink(mesh)
        if target not in mesh.users_collection:
            target.objects.link(mesh)


def _body_bones(ref):
    """Bones on the reference before the graft (smart_graft's snapshot)."""
    try:
        return set(json.loads(ref.get("transplant_protected_bones", "[]")))
    except (TypeError, ValueError):
        return set()


def fix_root_bones(context, ref, root_bone="root"):
    """After the graft the reference may have only *root_bone* at the top: strays (source
    dangles outside the body hierarchy) go under the body bone nearest their head.
    Returns [(bone, new parent)]."""
    body = _body_bones(ref) - {root_bone}
    bones = ref.data.bones
    strays = [b.name for b in bones
              if b.parent is None and b.name != root_bone and b.name not in body]
    body = [n for n in body if n in bones]
    if not strays or not body:
        return []
    moved = []
    select_only(context, (ref,), ref)
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = ref.data.edit_bones
    for name in strays:
        eb = ebs.get(name)
        if eb is None:
            continue
        nearest = min(body, key=lambda n: (ebs[n].head - eb.head).length_squared)
        eb.use_connect = False
        eb.parent = ebs[nearest]
        moved.append((name, nearest))
    bpy.ops.object.mode_set(mode='OBJECT')
    return moved


def drop_empty_unmatched(meshes, ref):
    """Delete vertex groups with no same-named bone on the reference and no non-zero
    weight (mmd_tools makes a group for every bone; the control bones' groups are empty).
    Returns the number removed."""
    bones = set(ref.data.bones.keys())
    removed = 0
    for m in meshes:
        cand = {vg.index: vg for vg in m.vertex_groups if vg.name not in bones}
        if not cand:
            continue
        used = {g.group for v in m.data.vertices for g in v.groups
                if g.weight > 0 and g.group in cand}
        for idx, vg in cand.items():
            if idx not in used:
                m.vertex_groups.remove(vg)
                removed += 1
    return removed


def unmatched_groups(meshes, ref):
    """Vertex-group names with no same-named bone on the reference."""
    bones = set(ref.data.bones.keys())
    return sorted({vg.name for m in meshes for vg in m.vertex_groups} - bones)


def extra_roots(ref, root_bone="root", native=()):
    return sorted(b.name for b in ref.data.bones
                  if b.parent is None and b.name != root_bone and b.name not in native)


def pair_or_report(op, context, profile=None):
    src, ref = find_pair(context)
    if src is None:
        op.report({'WARNING'}, tr(profile, "mhws.quick.no_pair"))
    return src, ref


#: tolerance (degrees) for upper arm -> forearm and forearm -> hand off level
_TPOSE_TOLERANCE = 2.0
_ARM_SEGMENTS = (("upperarm_L", "forearm_L"), ("forearm_L", "hand_L"),
                 ("upperarm_R", "forearm_R"), ("forearm_R", "hand_R"))


def arm_tilt(src, preset):
    """[(segment, degrees off level)]: the references' upper arm, forearm and hand are level."""
    from .bone_mapper import BoneMapManager
    mapper = BoneMapManager()
    if not mapper.load_preset(preset, is_import_x=True):
        return []
    mw = src.matrix_world
    out = []
    for a, b in _ARM_SEGMENTS:
        na, _ = mapper.get_matches_for_standard(src, a)
        nb, _ = mapper.get_matches_for_standard(src, b)
        pa, pb = src.pose.bones.get(na or ""), src.pose.bones.get(nb or "")
        if pa is None or pb is None:
            continue
        d = (mw @ pb.head) - (mw @ pa.head)
        if d.length < 1e-6:
            continue
        out.append((f"{na} → {nb}", math.degrees(math.asin(min(1.0, abs(d.z) / d.length)))))
    return out


def tilted_segments(src, preset):
    return [(seg, deg) for seg, deg in arm_tilt(src, preset) if deg > _TPOSE_TOLERANCE]


def level_to_tpose(context, src, preset):
    """T-pose when the arms are not level: REE rigs through "REE to T-pose", the rest by
    the preset's upper arm / forearm / hand slots ("A to T-pose", MMD in name, preset
    driven in fact).  Level arms are left alone: levelling applies the pose as rest.
    Returns whether it converted."""
    from .source_tools import REE_TPOSE_SOURCES
    if src.get(KEY_TPOSED) or not tilted_segments(src, preset):
        src[KEY_TPOSED] = True
        return False
    select_only(context, (src,), src)
    context.scene.mhw_suite_settings.import_preset_enum = preset
    if preset in REE_TPOSE_SOURCES:
        bpy.ops.modder.ree_to_tpose()
    else:
        bpy.ops.modder.mmd_a_to_tpose()
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    src[KEY_TPOSED] = True
    return True


# ── operator bodies ───────────────────────────────────────────────────────────
# The operators live in the game modules (their bl_idname and properties stay there);
# these are their poll / execute / draw.

def tpose_poll(cls, context):
    if source_of(context) is None:
        cls.poll_message_set(T("mhws.quick.need_source"))
        return False
    return True


def run_tpose(op, context, profile):
    src = source_of(context)
    if src is None:
        return {'CANCELLED'}
    if src.get(KEY_DONE_SRC):
        op.report({'WARNING'}, T("mhws.quick.already_converted"))
        return {'CANCELLED'}
    preset = check_source(op, context, src, profile)
    if preset is None:
        return {'CANCELLED'}
    done = prepare_source(context, src, preset)
    if done:
        op.report({'INFO'}, done)
    # only when the arms are not level (MMD's A-pose converts, VRChat is usually T)
    level_to_tpose(context, src, preset)
    select_only(context, (src,), src)

    tilts = tilted_segments(src, preset)
    if tilts:
        op.report({'WARNING'}, T("mhws.quick.tpose_tilted").format(
            segments=", ".join(f"{seg} {deg:.1f}°" for seg, deg in tilts)))
    else:
        op.report({'INFO'}, T("mhws.quick.tpose_ok").format(preset=preset))
    return {'FINISHED'}


def invoke_convert(op, context, profile, title_key):
    src = source_of(context)
    if src is not None and not src.get(KEY_DONE_SRC) \
            and check_source(op, context, src, profile) is None:
        return {'CANCELLED'}
    # selected bones mean the merge is wanted: that is what selecting them is for
    op.merge_selected = bool(src is not None and selected_bone_names(src))
    twist = src.get(KEY_TWIST) if src is not None else None
    op.keep_twist = (not context.scene.mhw_suite_settings.ignore_aux_bones
                     if twist is None else bool(twist))
    return context.window_manager.invoke_props_dialog(op, width=440, title=T(title_key))


def draw_convert(op, context, profile):
    layout = op.layout
    src = source_of(context)
    _s, ref = find_pair(context)
    if src is not None:
        row = layout.row()
        row.active = False
        row.label(text=T("mhws.quick.pair_label").format(
            src=src.name, ref=ref.name if ref else tr(profile, "mhws.quick.ref_pending")),
            icon='ARMATURE_DATA')
        preset = resolve_source_preset(context, src, profile)
        row = layout.row()
        row.active = False
        row.label(text=T("mhws.quick.source_detected").format(preset=preset or "?"))
        if not src.get(KEY_TPOSED):
            row = layout.row()
            row.active = False
            row.label(text=T("mhws.quick.tpose_auto_note"), icon='INFO')

    box = layout.box()
    col = box.column(align=True)
    # already done once the reference is imported
    col.enabled = src is not None and not src.get(KEY_ALIGNED)
    col.prop(op, "ground_to_mesh", text=T("mhws.quick.opt_ground"))
    col.prop(op, "keep_twist", text=T("mhws.quick.opt_keep_twist"))
    if profile.post_align is not None:
        col.prop(op, "optimize_skeleton", text=tr(profile, "mhws.quick.opt_optimize"))

    box = layout.box()
    col = box.column(align=True)
    n = len(selected_bone_names(src)) if src is not None else 0
    col.prop(op, "merge_selected", text=T("mhws.quick.opt_merge_selected").format(n=n))
    if n == 0:
        hint = col.row()
        hint.active = False
        hint.label(text=T("mhws.quick.merge_hint"))

    box = layout.box()
    col = box.column(align=True)
    col.prop(op, "graft", text=T("mhws.quick.opt_graft"))
    for prop, key in (("drop_helpers", "core.standard_ops.graft_drop_helpers"),
                      ("add_end", "core.standard_ops.graft_add_end"),
                      ("resolve_forks", "core.standard_ops.graft_resolve_forks"),
                      ("decimate", "core.standard_ops.graft_decimate")):
        if prop == "resolve_forks" and src is not None and src.get("mtk_unity_source"):
            col.label(text=T("core.quick_chain_ops.unity_topology"), icon='INFO')
            continue
        sub = col.row()
        sub.separator(factor=2.0)
        sub.enabled = op.graft
        sub.prop(op, prop, text=T(key))

    col = layout.column(align=True)
    col.prop(op, "merge_orphans", text=T("mhws.quick.opt_orphans"))
    col.prop(op, "rebind", text=tr(profile, "mhws.quick.opt_rebind"))
    col.prop(op, "fix_roots", text=T("mhws.quick.opt_roots"))
    if profile.aux is not None:
        col.prop(op, "optimize_aux", text=T("mhws.quick.opt_optimize_aux"))
    col.prop(op, "hide_source", text=T("mhws.quick.opt_hide_source"))
    from .pose_check import available_kinds
    if available_kinds(profile.game_code):
        col.prop(op, "pose_check", text=T("mhws.quick.opt_pose_check"))


def run_convert(op, context, profile):
    """Quick convert: import-align (if not yet), merge, graft, rename, rebind, roots,
    clavicles, aux bones, checks.  *op* carries the convert dialog's properties."""
    src = source_of(context)
    if src is None:
        op.report({'WARNING'}, T("mhws.quick.need_source"))
        return {'CANCELLED'}
    if src.get(KEY_DONE_SRC):
        op.report({'WARNING'}, T("mhws.quick.already_converted"))
        return {'CANCELLED'}
    if check_source(op, context, src, profile) is None:
        return {'CANCELLED'}
    if not src.visible_get():
        src.hide_set(False)
    # remember the bones to merge first: import-align changes the selection
    merge_names = selected_bone_names(src) if op.merge_selected else []
    preset = resolve_source_preset(context, src, profile)
    done = prepare_source(context, src, preset)
    if done:
        op.report({'INFO'}, done)
    auto = profile_merge_names(src, preset)
    merge_names += [n for n in auto if n not in merge_names]

    # 0. reference skeleton, ground, scale, align (an MMD not yet T-posed converts too)
    _s, ref = find_pair(context)
    if ref is None:
        select_only(context, (src,), src)
        ref = preprocess(op, context, src, profile, tpose=True,
                         ground_to_mesh=op.ground_to_mesh, keep_twist=op.keep_twist,
                         align_bones=True, optimize=op.optimize_skeleton)
        ref = armature(obj_prop(src, KEY_REF)) if ref is not None else None
        if ref is None:
            return {'CANCELLED'}
    elif not src.get(KEY_ALIGNED):
        err = set_presets(context, src, ref, profile)
        if err:
            op.report({'WARNING'}, T(err))
            return {'CANCELLED'}
        align_pair(context, src, ref, profile, optimize=op.optimize_skeleton)
        src[KEY_ALIGNED] = True
    err = set_presets(context, src, ref, profile)
    if err:
        op.report({'WARNING'}, T(err))
        return {'CANCELLED'}

    # 0.5 meshes with no weight at all ride their parent bone (else they follow root)
    bound, left = bind_unweighted_meshes(src)
    # weights normalized before anything merges them: a merge adds into the target group
    # and Blender clamps it at 1, so a vertex whose weights sum past 1 (common in Unity
    # models: Unity normalizes on import, the FBX keeps the raw sums) would lose its
    # proportions in steps 1 and 4, before direct_convert's own normalize ever ran
    if getattr(context.scene.mhw_suite_settings, "normalize_weights_first", True):
        from .standard_ops import _normalize_weights_for
        _normalize_weights_for(src)
    if bound:
        op.report({'INFO'}, T("mhws.quick.unweighted_bound").format(
            n=len(bound), names=", ".join(bound[:6]) + (" ..." if len(bound) > 6 else "")))
    if left:
        op.report({'WARNING'}, T("mhws.quick.unweighted_left").format(
            n=len(left), names=", ".join(left[:6]) + (" ..." if len(left) > 6 else "")))

    # Only a Unity quick conversion owns a PhysBone plan. Keep source members
    # through the automatic merges; manual grafts and MMD retain their defaults.
    unity_plan = None
    protected = set()
    if op.graft and src.get("mtk_unity_source"):
        from .unity import import_ops, physics
        from .liltoon.pipeline import LilToonError
        ws = getattr(context.scene, profile.ws_attr, None)
        try:
            unity_plan = physics.prepare_graft(src, import_ops.sources_of(ws), op.add_end,
                                               mhwi=profile.game_code == "MHWI")
        except (ValueError, OSError, LilToonError) as e:
            op.report({'ERROR'}, T("core.quick_chain_ops.unity_failed").format(err=e))
            return {'CANCELLED'}
        if unity_plan.chains:
            protected = unity_plan.protected()
            merge_names = [n for n in merge_names if n not in protected]
        if profile.share_constraints:
            _share_constraints(op, context, src, import_ops.sources_of(ws), unity_plan,
                               defer_cloth=profile.game_code == 'MHWI' and op.rebind)

    # 1. selected bones (helpers, facial) merge into parents with their weights.
    #    Expressions go through shape keys (SKS): no facial weights are kept
    if merge_names:
        merge_bones_into_parent(context, src, merge_names)

    # 2. bone colours: chain heads / bodies are marked, the graft reads them
    from .standard_ops import _run_bone_color_refresh
    select_only(context, (src,), src)
    _run_bone_color_refresh(context, src)
    bpy.ops.object.mode_set(mode='OBJECT')

    # 3. graft the physics bones
    if op.graft:
        select_only(context, (src, ref), ref)
        graft_options = dict(drop_helpers=op.drop_helpers, add_end=op.add_end,
                             resolve_forks=op.resolve_forks, decimate=op.decimate)
        if unity_plan is not None and unity_plan.chains:
            graft_options.update(add_end=False, resolve_forks=False,
                                 preserve_bones=json.dumps(sorted(protected), ensure_ascii=False))
        grafted = bpy.ops.modder.smart_graft('EXEC_DEFAULT', **graft_options)
        if unity_plan is not None and unity_plan.chains and 'FINISHED' not in grafted:
            op.report({'ERROR'}, T("core.unity_flow.graft_failed"))
            return {'CANCELLED'}
        if unity_plan is not None:
            try:
                physics.finish_graft(context, src, ref, unity_plan)
            except ValueError as e:
                op.report({'ERROR'}, T("core.quick_chain_ops.unity_failed").format(err=e))
                return {'CANCELLED'}

    meshes = pose_bake.attached_meshes(src)
    if not meshes:
        op.report({'WARNING'}, T("mhws.quick.no_meshes"))
        return {'CANCELLED'}

    # 4. groups with nowhere to go merge into ancestors, then rename by preset
    if op.merge_orphans:
        merge_orphan_groups(context, src, ref, meshes)
    rename_vertex_groups(context, meshes)
    if op.merge_orphans:
        drop_empty_unmatched(meshes, ref)

    # 5. rebind to the reference
    if op.rebind:
        rebind_meshes(context, meshes, ref)

    # 6. extra root bones
    moved = fix_root_bones(context, ref, profile.root_bone) if op.fix_roots else []
    if moved:
        op.report({'INFO'}, T("mhws.quick.roots_moved").format(
            bones=", ".join(f"{a} → {b}" for a, b in moved)))

    # 6.5 clavicle children raised (Wilds: Endfield 12°).  Before physics and colliders
    deg = profile.clavicle_raise(preset, context, src, ref) if profile.clavicle_raise else None
    if op.rebind and deg:
        raised = raise_clavicle_children(context, ref, deg, profile.target_preset(ref))
        if raised:
            op.report({'INFO'}, T("mhws.quick.clavicle_raised").format(
                deg=deg, bones=", ".join(raised)))

    # 7. aux bones and weights: only meaningful once the meshes are on the reference
    if op.optimize_aux and op.rebind and profile.aux is not None:
        select_only(context, (ref,), ref)
        profile.aux(context, ref)

    # 7.5 what the game's own mesh format asks for
    if op.rebind and profile.finish is not None:
        meshes = profile.finish(op, context, ref, meshes)

    if op.hide_source and op.rebind:
        src.hide_set(True)
    if op.rebind:
        ref[KEY_GAME] = profile.game_code
        ref[KEY_DONE] = True
        src[KEY_DONE_SRC] = True

    # 8. checks
    problems = False
    orphans = unmatched_groups(meshes, ref)
    if orphans:
        problems = True
        shown = ", ".join(orphans[:8]) + (" …" if len(orphans) > 8 else "")
        op.report({'WARNING'}, tr(profile, "mhws.quick.unmatched_groups").format(
            n=len(orphans), names=shown))
    roots = extra_roots(ref, profile.root_bone, profile.native_roots)
    if roots:
        problems = True
        op.report({'WARNING'}, T("mhws.quick.extra_roots").format(
            names=", ".join(roots[:8])))

    select_only(context, (ref,), ref)
    if op.pose_check:
        bpy.ops.modder.pose_check(game=profile.game_code)
    if not problems:
        op.report({'INFO'}, tr(profile, "mhws.quick.convert_done"))
    return {'FINISHED'}


# ── materials ─────────────────────────────────────────────────────────────────

def preset_path(profile, name):
    return os.path.join(_ADDON_ROOT, "assets", "mdf_presets", profile.material_dir, name + ".json")


def pick_preset(profile, material_name, mode):
    if mode == 'AUTO':
        low = material_name.lower()
        for preset, words in profile.material_keywords:
            if any(w in low for w in words):
                return preset_path(profile, preset)
    return preset_path(profile, profile.generic_preset)


def ascii_text(text):
    """*text* with its non-ASCII runs transliterated -- Chinese to pinyin, kana
    to romaji (the pre-export check's bone renamer) -- and its ASCII kept; ''
    when nothing transliterates."""
    from .pre_export_check import ascii_name
    return ascii_name(text or "", fallback="")


def name_hash(text):
    """A short stable tag for *text*: told apart where transliteration gives up."""
    import hashlib
    return hashlib.sha1((text or "").encode("utf-8")).hexdigest()[:6]


def ascii_slug(text, fallback, prefix="Mod"):
    """``[A-Za-z0-9_]`` for a game path (texture folder, skeleton name).

    Non-ASCII is transliterated rather than dropped: dropped, every all-Chinese
    mod name became the same *fallback* and two such mods overwrote each
    other's textures and skeleton.  A name nothing can be made of (emoji,
    symbols) becomes *prefix* and a hash of it.  Empty *text*: *fallback*."""
    text = (text or "").strip()
    if not text:
        return fallback
    slug = re.sub(r"[^A-Za-z0-9_]+", "_", ascii_text(text)).strip("_")
    if not re.search(r"[A-Za-z0-9]", slug):
        return f"{prefix}_{name_hash(text)}"
    return slug


def mesh_collection_of(ref):
    for col in ref.users_collection:
        if col.get("~TYPE") in ("RE_MESH_COLLECTION", "MHW_MOD3_COLLECTION"):
            return col
    return None


def _mdf_names(mdf_col):
    return {o.re_mdf_material.materialName for o in mdf_col.all_objects
            if o.get("~TYPE") == "RE_MDF_MATERIAL"}


def _used_materials(mesh_col):
    seen, out = set(), []
    for obj in mesh_col.all_objects:
        if obj.type != 'MESH':
            continue
        for slot in obj.material_slots:
            mat = slot.material
            if mat is not None and mat.name not in seen:
                seen.add(mat.name)
                out.append(mat)
    return out


def mdf_collection_name(context, profile, mesh_col):
    """The mdf2 collection the generator writes for *mesh_col* (same rule as
    ``MdfGenProcessBase._get_or_create_mdf_collection``)."""
    settings = getattr(context.scene, profile.gen_settings_attr)
    name = settings.mdf_collection_name.strip()
    if not name:
        name = (mesh_col.name.replace('.mesh', '.mdf2') if '.mesh' in mesh_col.name
                else mesh_col.name + ".mdf2")
    return name


def find_mdf_collection(context, profile, mesh_col):
    linked = mesh_col.get("mtk_unity_mdf")
    if linked is not None:
        return linked
    return bpy.data.collections.get(mdf_collection_name(context, profile, mesh_col))


def _re_names(mesh_col):
    """``{blender material: RE material name}`` for the collection, the names the
    generator gives (an already separated mesh's embedded name wins)."""
    from .mdf_generator_base import (
        _material_name_for, _find_meshes_by_material, collection_name_map)
    name_map = collection_name_map(mesh_col)
    return {mat.name: _material_name_for(mat.name, _find_meshes_by_material(mesh_col, mat.name),
                                         name_map)
            for mat in _used_materials(mesh_col)}


def missing_materials(context, profile, mesh_col):
    """Blender materials of *mesh_col* that have no mdf2 material yet (all of them when
    there is no mdf2 collection)."""
    mdf_col = find_mdf_collection(context, profile, mesh_col)
    have = _mdf_names(mdf_col) if mdf_col is not None else set()
    return [m for m, re_name in _re_names(mesh_col).items() if re_name not in have]


def _fixed_base(cls, base_path):
    base = base_path.strip().strip("/\\")
    if cls._path_fixed_prefix:
        base = cls._path_fixed_prefix.strip("/") + "/" + base
    return base


def _missing_image_input(tree):
    """Check connected file textures only. Packed and generated images need no disk file."""
    pending = [n for n in tree.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output]
    seen = set()
    while pending:
        node = pending.pop()
        if node in seen:
            continue
        seen.add(node)
        if node.type == 'TEX_IMAGE' and not node.mute:
            image = node.image
            if image and image.source == 'FILE' and not image.packed_file and image.filepath:
                if not os.path.isfile(bpy.path.abspath(image.filepath, library=image.library)):
                    return True
        pending.extend(link.from_node for socket in node.inputs for link in socket.links)
    return False


def _generate_liltoon(op, context, profile, mesh_col, mdf_col, base_path, natives_root, sources, prefab,
                      include=None):
    """lilToon mode: every Blender material with a lilToon .mat in *sources* is (re)made on
    the game's v2 lilToon template.  Returns the RE names made; the rest is left to the
    generic generator.  Problems are reported on *op*; a fatal one raises LilToonError."""
    from .liltoon import pipeline as lp
    from .mdf_generator_base import generator_for, import_read_preset_json
    from .mdf_tex_processor_base import _import_tex_utils
    from .slot_resolver import write_slot_tex

    def report(level, key, **kw):
        if op is not None:
            op.report({level}, T(key).format(**kw))

    def names(items):
        items = list(items)
        return ", ".join(items[:6]) + (" …" if len(items) > 6 else "")

    if include is not None and not include:
        return []
    if not sources:
        raise lp.LilToonError(T("core.liltoon.no_sources"))
    cls = generator_for(profile.game_code)
    read_preset = import_read_preset_json()
    if read_preset is None:
        raise lp.LilToonError(T("core.mdf_generator_base.cannot_load_preset_tool"))
    src = lp.open_sources(sources)
    re_names = _re_names(mesh_col)
    if include is not None:
        re_names = {k: v for k, v in re_names.items() if k in include}
    prefabs = [prefab] if isinstance(prefab, str) else list(prefab or ())
    pairs, rep = lp.pair(list(re_names), src, [bpy.path.abspath(p) for p in prefabs if p.strip()],
                         lp.slot_guids(_used_materials(mesh_col)))
    unresolved = lp.check_references(src, pairs)
    if rep["ambiguous"]:
        report('WARNING', "core.liltoon.ambiguous", n=len(rep["ambiguous"]), names=names(rep["ambiguous"]))
    # An unpaired FBX can still point at the author's machine. Baking that
    # broken image would permanently put Blender's magenta into the ALBD.
    fallback = rep["unmatched"] + rep["not_liltoon"]
    broken = []
    for name in fallback + list(rep["ambiguous"]):
        mat = bpy.data.materials.get(name)
        if mat and mat.node_tree and _missing_image_input(mat.node_tree):
            broken.append(name)
    if broken:
        raise lp.LilToonError(T("core.liltoon.missing_fallback_image").format(names=names(broken)))
    if fallback:
        report('INFO', "core.liltoon.fallback", n=len(fallback), names=names(fallback))
    if unresolved:
        report('INFO', "core.liltoon.unresolved", n=len(unresolved))
    if not pairs:
        return []
    image_to_dds, dds_to_tex = _import_tex_utils()
    result = lp.convert(profile.game_code, pairs, re_names, mdf_col, natives_root, _fixed_base(cls, base_path),
                        tex_version=cls._tex_version, use_art_prefix=cls._use_art_prefix,
                        read_preset=read_preset, image_to_dds=image_to_dds, dds_to_tex=dds_to_tex,
                        write_slot_tex=write_slot_tex)
    lacking = sorted({f for fs in result["not_converted"].values() for f in fs})
    if lacking:
        report('INFO', "core.liltoon.not_converted", names=names(lacking))
    report('INFO', "core.liltoon.done", n=len(result["materials"]))
    return result["materials"]


def generate_quick_materials(context, profile, mesh_col, base_path, natives_root, mode, toon,
                             liltoon_sources=(), liltoon_prefab="", op=None, unity_ref=None):
    """For every Blender material in the mesh collection without an mdf2 yet, generate
    the mdf2 material and textures from the bundled preset, then split meshes by material
    and give them RE names.  Returns (mdf collection, ok, failed, unresolved channels).

    In a VRChat workspace only pending instances participate. Other callers
    keep the original lilToon rebuild and generic fallback behavior."""
    from .mdf_generator_base import (
        generator_for, generate_materials, QuickEntry, MdfGenProcessBase,
        _separate_mesh_by_material)
    cls = generator_for(profile.game_code)
    gen_settings = getattr(context.scene, profile.gen_settings_attr)
    mdf_col = None
    if unity_ref:
        from .unity import workspace
        mdf_col = unity_ref.get(workspace.MDF)
    if mdf_col is None:
        mdf_col = MdfGenProcessBase._get_or_create_mdf_collection(
            None, context, mesh_col, gen_settings)
    meshes = include = None
    if unity_ref:
        meshes, include = workspace.material_inputs(unity_ref, mesh_col, mdf_col)
        if not meshes:
            return mdf_col, 0, 0, []
    lil_made = 0
    if mode == 'LILTOON':
        from .liltoon.pipeline import LilToonError
        try:
            lil_made = len(_generate_liltoon(op, context, profile, mesh_col, mdf_col, base_path, natives_root,
                                             liltoon_sources, liltoon_prefab, include))
        except LilToonError as e:
            if op is not None:
                op.report({'ERROR'}, T("core.liltoon.failed").format(msg=e))
            return mdf_col, 0, 1, []
        mode = 'STANDARD'
    have = _mdf_names(mdf_col)
    re_names = _re_names(mesh_col)
    entries = []
    for mat in _used_materials(mesh_col):
        if include is not None and mat.name not in include:
            continue
        if re_names.get(mat.name) in have:
            continue
        entry = QuickEntry(mat, pick_preset(profile, mat.name, mode))
        if not entry.preset_locked:
            # the bundled presets are outside RE Mesh Editor's Presets: override only
            entry.preset_locked = True
            entry.preset_path_override = entry.material_preset
        entry.use_toon = toon
        entries.append(entry)
    ok = failed = 0
    unresolved = []
    if entries:
        ok, failed, unresolved = generate_materials(
            context, cls, entries, gen_settings, mesh_col, mdf_col, natives_root, _fixed_base(cls, base_path))
    if entries or lil_made or meshes:
        _separate_mesh_by_material(context, mesh_col, only=meshes)
    if unity_ref and not failed:
        workspace.bind_materials(unity_ref, mesh_col, mdf_col)
    return mdf_col, ok + lil_made, failed, unresolved


def seed_generator(context, profile, mesh_col, mode, toon):
    """Fill the game's MDF2 generator with *mesh_col*'s materials as quick make
    made them -- its bundled preset per material, its toon switch -- so the
    generator dialog opens on what is there, for the details quick make does
    not ask about (AO, texture sizes, mipmaps, channel sources).  An entry
    already carrying a preset (an earlier visit, a packed-shader prefab) keeps
    it and the user's adjustments."""
    settings = getattr(context.scene, profile.gen_settings_attr)
    settings.mesh_collection = mesh_col
    getattr(bpy.ops, profile.game_code.lower()).mdf_gen_refresh()
    for entry in settings.material_list:
        if getattr(entry, "preset_locked", False):
            continue
        entry.preset_locked = True
        entry.preset_path_override = pick_preset(profile, entry.blender_material, mode)
        entry.use_toon = toon
    return settings


def restore_rest(ref):
    """Put a rig left in a pose-check pose back: materials bake and export from rest."""
    from .pose_check_ops import SAVED, _restore
    if SAVED in ref:
        _restore(ref)


def converted_pair(op, context, profile=None):
    """(source, reference, mesh collection) of a converted pair, else reports and
    returns (None, None, None)."""
    src, ref = pair_or_report(op, context, profile)
    if src is None:
        return None, None, None
    mesh_col = mesh_collection_of(ref)
    if mesh_col is None or not ref.get(KEY_DONE):
        op.report({'WARNING'}, tr(profile, "mhws.quick.convert_first"))
        return None, None, None
    return src, ref, mesh_col


def report_materials(op, ok, failed, unresolved):
    if failed:
        op.report({'WARNING'}, T("mhws.quick.materials_failed").format(n=failed))
    if unresolved:
        n = sum(len(c) for _m, c in unresolved)
        op.report({'INFO'}, T("mhws.quick.materials_unresolved").format(n=n))


def report_missing_materials(op, missing):
    """Export refuses while materials have no mdf2: report which.  Returns whether any."""
    if not missing:
        return False
    shown = ", ".join(missing[:6]) + (" …" if len(missing) > 6 else "")
    op.report({'WARNING'}, T("mhws.quick.materials_first").format(n=len(missing), names=shown))
    return True


def single_collection(type_tag):
    cols = [c for c in bpy.data.collections if c.get("~TYPE") == type_tag and not c.get(KEY_PREVIEW)]
    return cols[0] if len(cols) == 1 else None


# ── mod folder, modinfo, zip ──────────────────────────────────────────────────

#: characters Windows folder names cannot hold
BAD_DIR_CHARS = re.compile(r'[<>:"/\\|?*]')


#: Names Windows will not give a file or folder, whatever the extension.
_RESERVED_NAMES = frozenset({"CON", "PRN", "AUX", "NUL",
                             *(f"COM{i}" for i in range(1, 10)),
                             *(f"LPT{i}" for i in range(1, 10))})
#: Longest folder / zip name made from a mod name.
MAX_NAME = 64


def folder_name(text, prefix="Mod", limit=MAX_NAME):
    """An ASCII file / folder name for *text*, or '' when *text* is empty.

    Fluffy Mod Manager does not take a zip whose name has non-ASCII in it, so
    the mod folder and the zip are transliterated (ascii_text); characters
    Windows forbids become ``_``, a reserved name (``CON``) gets a ``_``, and a
    name nothing can be made of becomes *prefix* and a hash.  An ASCII name
    comes out as it went in, short of those."""
    text = (text or "").strip()
    if not text:
        return ""
    name = re.sub(r"[\x00-\x1f]", "_", BAD_DIR_CHARS.sub("_", ascii_text(text)))
    name = name[:limit].strip(" .")
    if not re.search(r"[A-Za-z0-9]", name):
        return f"{prefix}_{name_hash(text)}"
    if name.split(".")[0].strip().upper() in _RESERVED_NAMES:
        name += "_"
    return name


def mod_folder(ws):
    name = folder_name(ws.mod_name)
    if not ws.mods_dir.strip() or not name:
        return ""
    return os.path.join(bpy.path.abspath(ws.mods_dir.strip()), name)


def texture_base(ws):
    """Texture path under the game's art root: author/model, as the generator suggests."""
    mod = ascii_slug(ws.mod_name, "Mod")
    author = ascii_slug(ws.author, "", prefix="Author")
    return f"{author}/{mod}" if author else f"QuickMake/{mod}"


def modinfo_text(ws, name=None, addon_for=None):
    """*name* / *addon_for*: an add-on sub-mod's own name and the main mod it needs
    (release skill: ``Requirement`` and ``addonfor`` both name the main mod)."""
    # the description goes in exactly as the author wrote it
    lines = [f"name={name or ws.mod_name.strip()}",
             f"version={ws.version.strip() or 'v1.0.0'}",
             f"description={ws.description.strip()}"]
    if ws.author.strip():
        lines.append(f"author={ws.author.strip()}")
    lines.append("category=Apparel")
    if addon_for:
        lines += [f"Requirement={addon_for}", f"addonfor={addon_for}"]
    return "\r\n".join(lines) + "\r\n"


def write_modinfo(ws, root, name=None, addon_for=None):
    path = os.path.join(root, "modinfo.ini")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(modinfo_text(ws, name, addon_for))
    return path


# ── an existing mod in the project folder ───────────────────────────────────

#: How deep under the picked folder a modinfo.ini is looked for: the mod itself,
#: a project folder holding mods, or a project with a folder of variants.
MODINFO_DEPTH = 2
_NOT_REPLACED = (".ini", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".txt", ".md", ".zip")


def read_modinfo(path):
    """modinfo.ini's ``key=value`` lines as ``{lower-case key: value}``."""
    out = {}
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                key, sep, value = line.partition("=")
                if sep:
                    out.setdefault(key.strip().lower(), value.strip())
    except OSError:
        pass
    return out


def find_mods(root, depth=MODINFO_DEPTH):
    """``[{'folder', 'info', 'files'}]`` for every folder at most *depth* below
    *root* (itself included) holding a modinfo.ini; *files* counts the files it
    replaces (everything but the modinfo, pictures, notes and zips)."""
    found = []
    root = os.path.normpath(root)
    base = root.count(os.sep)
    for dirpath, dirs, files in os.walk(root):
        if dirpath.count(os.sep) - base >= depth:
            dirs[:] = []
        if "modinfo.ini" not in {f.lower() for f in files}:
            continue
        name = next(f for f in files if f.lower() == "modinfo.ini")
        count = 0
        for sub, _d, fs in os.walk(dirpath):
            count += sum(1 for f in fs if not f.lower().endswith(_NOT_REPLACED))
        found.append({"folder": dirpath, "info": read_modinfo(os.path.join(dirpath, name)),
                      "files": count})
        dirs[:] = []            # a mod's own folders are not mods
    return found


def _needs(info):
    names = set()
    for key in ("requirement", "addonfor"):
        names |= {n.strip() for n in info.get(key, "").split(",") if n.strip()}
    return names


def pick_mod(mods):
    """The main mod among *mods* (find_mods), or None: one another mod needs
    (an add-on names its main mod in Requirement / addonfor), else one that is
    not an add-on itself; among those, the one replacing the most files."""
    if not mods:
        return None
    needed = set().union(*(_needs(m["info"]) for m in mods))

    def names(m):
        return {m["info"].get("name", "").strip(), os.path.basename(m["folder"])}
    pool = ([m for m in mods if names(m) & needed]
            or [m for m in mods if not _needs(m["info"])] or mods)
    return max(pool, key=lambda m: (m["files"], -len(m["folder"])))


_ADOPTING = False


def adopt_existing_mod(ws):
    """When the picked project folder holds a mod (a modinfo.ini in it or a
    little below), write into that mod: the project folder becomes the mod's
    parent, the mod name its folder (its modinfo name when that is what the
    folder is called, as folder_name makes it), and author, version and description come from its
    modinfo.  Returns the mod folder taken, or None."""
    global _ADOPTING
    if _ADOPTING or not ws.mods_dir.strip():
        return None
    root = bpy.path.abspath(ws.mods_dir.strip())
    if not os.path.isdir(root):
        return None
    mod = pick_mod(find_mods(root))
    if mod is None:
        return None
    folder = mod["folder"]
    info = mod["info"]
    base = os.path.basename(folder)
    name = info.get("name", "").strip()
    _ADOPTING = True
    try:
        ws.mods_dir = os.path.dirname(folder) + os.sep
        ws.mod_name = name if name and folder_name(name) == base else base
        for key in ("author", "version", "description"):
            if info.get(key):
                setattr(ws, key, info[key])
    finally:
        _ADOPTING = False
    return folder


def mods_dir_changed(ws, _context):
    """``update`` of the workspaces' project folder."""
    adopt_existing_mod(ws)


def make_zip(ws, root, prefix, extra_roots=()):
    """<prefix> - <name> v<version>.zip beside the mod folder, holding that folder and
    *extra_roots* (add-on sub-mods, siblings of *root*) each as a top-level folder."""
    import shutil
    import zipfile
    version = ws.version.strip() or "v1.0.0"
    if not version.lower().startswith("v"):
        version = "v" + version
    stem = folder_name(f"{prefix} - {ws.mod_name.strip()} {version}", limit=2 * MAX_NAME)
    parent = os.path.dirname(root)
    base = os.path.join(parent, stem)
    if not extra_roots:
        return shutil.make_archive(base, "zip", parent, os.path.basename(root))
    path = base + ".zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for folder in (root, *extra_roots):
            for dirpath, _dirs, files in os.walk(folder):
                for fn in files:
                    full = os.path.join(dirpath, fn)
                    zf.write(full, os.path.relpath(full, parent))
    return path


# ── export: which file types ──────────────────────────────────────────────────

#: The units quick make's Export offers, in drawing order (core/export_filter.UNITS).
EXPORT_UNITS = ("mesh", "mdf2", "chain", "clsp")
_UNIT_KEYS = {"mesh": "mhws.quick.unit_mesh", "mdf2": "mhws.quick.unit_mdf2",
              "chain": "mhws.quick.unit_chain", "clsp": "mhws.quick.unit_clsp"}


def picked_units(op, units):
    """The ticked units; None when all are (an unfiltered export)."""
    got = [u for u in units if getattr(op, f"export_{u}", True)]
    return None if len(got) == len(units) else got


def draw_export_units(op, layout, profile, units):
    col = layout.column(align=True)
    col.label(text=T("mhws.quick.export_units"))
    for u in units:
        col.prop(op, f"export_{u}", text=tr(profile, _UNIT_KEYS[u]))
    layout.label(text=T("mhws.quick.export_units_hint"), icon='INFO')


def guess_mod_name(context):
    """The model's name for an empty workspace: source armature name without the
    armature suffix, or the .blend name."""
    src, _ref = find_pair(context)
    guess = re.sub(r"[_ .]*(arm|armature)$", "", src.name, flags=re.I) if src else ""
    return guess or bpy.path.display_name_from_filepath(bpy.data.filepath)


def draw_source_box(layout, context, ws, profile, make_mod=False):
    """*make_mod*: drawn in Make Mod's dialog, which only the fast-path types have."""
    box = layout.box()
    box.label(text=T("mhws.quick.ws_section_source"), icon='ARMATURE_DATA')
    ws_attr = getattr(profile, "ws_attr", "")
    if hasattr(ws, "source_kind"):
        row = box.row(align=True)
        row.label(text=T("core.quick_make.source_kind"))
        locked = locked_kinds(ws)
        for kind, key in (('MMD', "core.quick_make.kind_mmd"), ('VRCHAT', "core.quick_make.kind_vrchat"),
                          ('OTHER', "core.quick_make.kind_other")):
            cell = row.row(align=True)
            cell.enabled = kind not in locked and not (make_mod and kind == 'OTHER')
            cell.prop_enum(ws, "source_kind", kind, text=T(key))
    box.prop(ws, "source_preset", text=T("mhws.quick.source_label"))
    src = source_of(context)
    if src is not None and ws.source_preset == 'AUTO':
        hint = box.row()
        hint.active = False
        found = resolve_source_preset(context, src, profile)
        hint.label(text=T("mhws.quick.source_detected").format(preset=found) if found
                   else T("mhws.quick.no_source_preset"))
    if ws_attr and hasattr(ws, "liltoon_sources") and is_vrchat(ws):
        from .liltoon.ops import draw_sources
        draw_sources(box, ws, ws_attr)
    if hasattr(ws, "mmd_pmx") and source_kind(ws) == 'MMD':
        box.prop(ws, "mmd_pmx", text=T("core.mmd_flow.pmx"))


def draw_mod_box(layout, ws, profile=None):
    box = layout.box()
    box.label(text=T("mhws.quick.ws_section_mod"), icon='FILE_FOLDER')
    box.prop(ws, "mods_dir", text=T("mhws.quick.ws_mods_dir"))
    box.prop(ws, "mod_name", text=T("mhws.quick.ws_mod_name"))
    root = mod_folder(ws)
    hint = box.row()
    hint.active = False
    hint.label(text=T("mhws.quick.ws_root_preview").format(path=root) if root
               else tr(profile, "mhws.quick.ws_root_unset"))
    box.prop(ws, "author", text=T("mhws.quick.ws_author"))
    box.prop(ws, "version", text=T("mhws.quick.ws_version"))
    box.prop(ws, "description", text=T("mhws.quick.ws_description"))


def draw_material_box(layout, ws, profile=None, ws_attr=""):
    from .liltoon import pipeline as liltoon
    box = layout.box()
    box.label(text=T("mhws.quick.section_material"), icon='MATERIAL')
    lil = profile is not None and liltoon.supported(profile.game_code) and ws_attr
    if not (lil and is_vrchat(ws)):
        row = box.row(align=True)
        row.prop_enum(ws, "material_mode", 'STANDARD', text=T("mhws.quick.mode_standard"))
        row.prop_enum(ws, "material_mode", 'AUTO', text=T("mhws.quick.mode_auto"))
    hint = box.row()
    hint.active = False
    if lil and ws.material_mode == 'LILTOON':
        hint.label(text=T("core.liltoon.mode_hint"))
        hint = box.row()
        hint.active = False
        hint.label(text=T("core.liltoon.sources_hint"), icon='INFO')
        row = box.row()
        hint = row.row()
        hint.active = False
        hint.label(text=T("core.liltoon.needs_pack"), icon='INFO')
        link = row.row()
        link.alignment = 'RIGHT'
        link.operator("wm.url_open", text=T("core.liltoon.get_pack"),
                      icon='URL').url = liltoon.PACK_URL
        return box
    hint.label(text=tr(profile, "mhws.quick.material_mode_hint_auto" if ws.material_mode == 'AUTO'
                       else "mhws.quick.material_mode_hint_standard"))
    box.prop(ws, "toon", text=T("mhws.quick.opt_toon"))
    return box
