import bpy
import copy
import json
import os
import shutil

from .profile import PROFILE
from ..re9.batch_export import _do_export_mesh, _do_export_mdf2, _do_export_chain2, _do_export_clsp
from ...core.re_mesh_compat import call_re_mesh_op, re_mesh_op_available
from ...core import console_export
from ...core import export_prep
from ...core import export_autofix
from ...core import mod_root
from ...core import export_filter
from ...core import lua_bone_system
from ...core.i18n import T
from ...core import json_cache
from ...core import shapekey_export
from ...core import optional_editors

# MHWs 游戏级文件后缀常量
MHWS_EXTS = {
    "mesh":   "mesh.241111606",
    "mdf2":   "mdf2.45",
    "chain2": "chain2.14",
    "clsp":   "clsp.3",
    "gpuc":   "gpuc.241111760",
    "jcns":   "jcns.102",
}

# 5个固定部位（内部/日志用英文名；UI 绘制处按 id 通过 _PART_LABEL_KEYS 查表动态翻译）
MHWS_PARTS = [
    ("1", "Arm"),
    ("2", "Body"),
    ("3", "Helmet"),
    ("4", "Leg"),
    ("5", "Waist"),
]

# T() key for each part id, looked up at draw time in batch_export_ui.py
_PART_LABEL_KEYS = {
    "1": "mhws.batch_export.part_arm",
    "2": "mhws.batch_export.part_body",
    "3": "mhws.batch_export.part_helmet",
    "4": "mhws.batch_export.part_leg",
    "5": "mhws.batch_export.part_waist",
}

# 4种套装变体
# NOTE: consumed by ui/main_panel.py's `mhws_armor_variant` EnumProperty with a
def get_mhws_variants(self=None, context=None):
    return [
        ("ff", T("mhws.batch_export.variant_ff"), ""),
        ("fm", T("mhws.batch_export.variant_fm"), ""),
        ("mf", T("mhws.batch_export.variant_mf"), ""),
        ("mm", T("mhws.batch_export.variant_mm"), ""),
    ]

# 默认每套装备包含的文件类型
# 未来可在 armor_set JSON 中通过 "file_types" 字段覆盖，例如:
# { "id": "...", "file_types": ["mesh", "mdf2"] }  ← 只有 mesh 和 mdf2，无物理
DEFAULT_FILE_TYPES = ["mesh", "mdf2", "chain2", "clsp"]

# 规范导出顺序，确保不管 JSON 数据怎么存都按此顺序处理
_CANONICAL_FILE_TYPE_ORDER = ["mesh", "mdf2", "chain2", "clsp", "jcns", "gpuc"]
_CANONICAL_FILE_TYPE_INDEX = {ft: i for i, ft in enumerate(_CANONICAL_FILE_TYPE_ORDER)}


def _canonical_order_file_types(fts):
    """将 file_types 列表按规范顺序排列，未知类型追加到末尾"""
    return sorted(fts, key=lambda ft: _CANONICAL_FILE_TYPE_INDEX.get(ft, len(_CANONICAL_FILE_TYPE_ORDER)))

_EXPORT_FUNCS = {
    "mesh":   _do_export_mesh,
    "mdf2":   _do_export_mdf2,
    "chain2": _do_export_chain2,
    "clsp":   _do_export_clsp,
}


def _get_mhws_schemes_dir():
    addon_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    d = os.path.join(addon_dir, "assets", "mhws", "armor_sets")
    os.makedirs(d, exist_ok=True)
    return d


_scheme_cache = []

def get_mhws_schemes_callback(self, context):
    global _scheme_cache
    _scheme_cache = []
    d = _get_mhws_schemes_dir()
    for f in sorted(os.listdir(d)):
        if f.endswith('.json'):
            name = os.path.splitext(f)[0]
            _scheme_cache.append((f, name, ""))
    if not _scheme_cache:
        _scheme_cache.append(('NONE', T("core.export_prep.no_armor_pack"), ""))
    return _scheme_cache


def _load_scheme(filename):
    if not filename or filename == 'NONE':
        return None
    return json_cache.load(os.path.join(_get_mhws_schemes_dir(), filename))


_armor_cache = []

def get_mhws_armor_callback(self, context):
    """动态回调：根据当前选中的 scheme 文件列出装备"""
    global _armor_cache
    _armor_cache = []
    scheme = _load_scheme(self.mhws_armor_scheme)
    if scheme:
        for armor in scheme.get("armor_sets", []):
            armor_id = armor["id"]
            name = armor.get("name", armor_id)
            _armor_cache.append((armor_id, f"{name}  ({armor_id})", ""))
    if not _armor_cache:
        _armor_cache.append(('NONE', T("core.export_prep.no_armor"), ""))
    return _armor_cache


# ── Binding 存储（scene 自定义属性）────────────────────────────
# Key 格式：mhws_{armor_id}_{part}_{filetype}（不含 variant，所有款式共享同一套绑定）

def _make_key(armor_id, variant, part, filetype):
    return f"mhws_{armor_id}_{part}_{filetype}".replace(" ", "_")

def get_binding(scene, armor_id, variant, part, filetype):
    return scene.get(_make_key(armor_id, variant, part, filetype), "")

def set_binding(scene, armor_id, variant, part, filetype, value):
    scene[_make_key(armor_id, variant, part, filetype)] = value


def bound_pairs(scene, armor_id, variant):
    """``[(part_id, mdf_col, mesh_col)]`` for every part with a mesh or mdf2
    bound -- what auto-fix runs over.  Either collection may be None: a part
    with only a mesh still gets its weights cleaned."""
    out = []
    parts = [part_id for part_id, _name in MHWS_PARTS]
    # The Lua Bone System's custom head is exported too (_do_lua_bone_export)
    # but is not one of MHWS_PARTS, so its face mesh got no triangulate /
    # weight / mirror fix before going out.
    settings = getattr(scene, "mhw_suite_settings", None)
    if settings is not None and getattr(settings, "mhws_use_lua_bone_system", False):
        parts.append("head")
    for part_id in parts:
        mdf = bpy.data.collections.get(get_binding(scene, armor_id, variant, part_id, "mdf2") or "")
        mesh = bpy.data.collections.get(get_binding(scene, armor_id, variant, part_id, "mesh") or "")
        if mdf is not None or mesh is not None:
            out.append((part_id, mdf, mesh))
    return out


def bound_physics(scene, armor_id, variant, armor_set=None):
    """``[PhysPart]`` for every active part with a chain2 or clsp bound -- what
    the physics check and the constraint-target auto-fix run over.  A slot the
    armor set does not export for that part counts as unbound."""
    from ...core.pre_export_physics import PhysPart
    mask = armor_set.get("parts_mask", 0b11111) if armor_set else 0b11111
    out = []
    for part_id, part_name in MHWS_PARTS:
        if not (mask & (1 << (int(part_id) - 1))):
            continue
        fts = vanilla_slots(armor_set, variant, part_id)
        if ignore_slot_limits(scene):
            fts = list(fts) + ["chain2", "clsp"]

        def col(ft):
            if ft not in fts:
                return None
            return bpy.data.collections.get(get_binding(scene, armor_id, variant, part_id, ft) or "")

        chain, clsp = col("chain2"), col("clsp")
        if chain is None and clsp is None:
            continue
        mesh = bpy.data.collections.get(get_binding(scene, armor_id, variant, part_id, "mesh") or "")
        out.append(PhysPart(T(_PART_LABEL_KEYS.get(part_id, part_name)), part_id,
                            chain, clsp, mesh, "clsp" in fts))
    return out


_base_bones = []


def base_bone_names():
    """Bone names of the vanilla player skeleton (the bundled reference
    fbxskel): the game always has these, so a collider on one of them resolves
    even when the part being exported does not carry the bone."""
    if not _base_bones:
        from .fbxskel import _parse_fbxskel
        try:
            with open(_REFERENCE_FBXSKEL, "rb") as fh:
                _base_bones.extend(b["name"] for b in _parse_fbxskel(fh.read()))
        except (OSError, RuntimeError):
            _base_bones.append("")      # read once; an empty name matches nothing
    return frozenset(n for n in _base_bones if n)


def physics_context(scene, armor_id, variant, armor_set=None):
    """What the pre-export check needs to judge this armor's physics."""
    def bind_clsp(part_id, collection_name):
        set_binding(bpy.context.scene, armor_id, variant, part_id, "clsp", collection_name)
    return {'parts': bound_physics(scene, armor_id, variant, armor_set),
            'runtime_bones': base_bone_names(),
            'bind_clsp': bind_clsp}


def _get_blank_path(filetype):
    """Return the path to the built-in blank file for the given filetype."""
    addon_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(addon_dir, "assets", "blank_files", "mhws", f"blank.{filetype}")


def _resolve_part_file_types(armor_set, part_id):
    """Resolve which file types apply to a specific part.
    Priority: armor_set.parts_file_types[part_id] >
              armor_set.file_types >
              DEFAULT_FILE_TYPES
    """
    parts_fts = armor_set.get("parts_file_types")
    if parts_fts and part_id in parts_fts:
        return parts_fts[part_id]
    return armor_set.get("file_types", DEFAULT_FILE_TYPES)


def ignore_slot_limits(scene):
    """The batch exporter's "Ignore Slot Limits" toggle: every part gets every
    slot, for a mod whose .pfb was edited to load files the vanilla part has none of."""
    settings = getattr(scene, "mhw_suite_settings", None)
    return bool(getattr(settings, "mhws_ignore_slot_limits", False))


def vanilla_slots(armor_set, variant, part_id):
    """The slots a variant's vanilla part ships, the files its prefab loads.

    The armor set's table gives mesh / mdf2.  chain2, clsp, gpuc and jcns come from
    the variant's own lists (scripts/build_vanilla_slots.py, read off the vanilla
    file list): the variants of one armor differ there -- Doshaguma alpha female
    ships no chain2 at all, its beta ships one per part.  A variant the list did
    not know keeps the table's chain2 / clsp / gpuc, and has no jcns."""
    fts = list(_resolve_part_file_types(armor_set, part_id) if armor_set else DEFAULT_FILE_TYPES)
    vd = (armor_set or {}).get("variants", {}).get(variant) or {}
    for kind in ("chain2", "clsp", "gpuc"):
        if kind in vd:
            fts = [ft for ft in fts if ft != kind] + ([kind] if part_id in vd[kind] else [])
    fts += [optional_editors.jcns_slot(s) for s in vd.get("jcns", {}).get(part_id, [])]
    return fts


def part_slots(armor_set, variant, part_id, unlocked=False, optional=None):
    """The slots a part shows and exports, in canonical order.

    Its vanilla slots, of which jcns only while its editor is there (gpuc shows
    either way: without the editor it is the blank copy).  *unlocked* adds every
    other one -- chain2, clsp, a gpuc, and a plain "jcns" under the mesh's own
    name.  *optional*: the editor slots usable, default those that can export."""
    if optional is None:
        optional = optional_editors.available_slots()
    slots = [s for s in vanilla_slots(armor_set, variant, part_id)
             if optional_editors.slot_type(s) != "jcns" or "jcns" in optional]
    if unlocked:
        slots += [ft for ft in ("chain2", "clsp") if ft not in slots]
        if "gpuc" in optional and "gpuc" not in slots:
            slots.append("gpuc")
        if "jcns" in optional and "jcns" not in slots:
            slots.append("jcns")
    return sorted(slots, key=lambda s: _CANONICAL_FILE_TYPE_INDEX.get(
        optional_editors.slot_type(s), len(_CANONICAL_FILE_TYPE_ORDER)))


def _make_filepath(natives_root, base_path, part_id, armor_id, filetype, suffix=""):
    ext = MHWS_EXTS[filetype]
    filename = f"{armor_id}{part_id}{suffix}.{ext}"
    bp = base_path.replace("/", os.sep)
    return os.path.join(natives_root, bp, part_id, filename)


# ── Bonesystem ────────────────────────────────────────────────

_REFERENCE_FBXSKEL = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    'assets', 'mhws', 'bonesystem', 'ch03_000_9000.fbxskel.7',
)

# Bones whose head position should be snapped to the named parent bone after
# pose copy. This keeps weapon attachment points and HJ helpers in sync.
_BONESYSTEM_SNAP_LIST = [
    ('L_Hand',      'L_Wep_Sub'),
    ('L_Hand',      'L_Wep'),
    ('R_Hand',      'R_Wep_Sub'),
    ('R_Hand',      'R_Wep'),
    ('R_Forearm',   'R_Shield'),
    ('L_UpperArm',  'L_UpperArm_HJ_00'),
    ('R_UpperArm',  'R_UpperArm_HJ_00'),
    ('L_UpperArm',  'L_UpperArmTwist_HJ_00'),
    ('R_UpperArm',  'R_UpperArmTwist_HJ_00'),
    ('L_UpperArm',  'L_UpperArmDouble_HJ_00'),
    ('R_UpperArm',  'R_UpperArmDouble_HJ_00'),
    ('L_Forearm',   'L_ForearmDouble_HJ_00'),
    ('R_Forearm',   'R_ForearmDouble_HJ_00'),
    ('L_Forearm',   'L_Forearm_HJ_00'),
    ('R_Forearm',   'R_Forearm_HJ_00'),
    ('L_Knee',      'L_KneeDouble_HJ_00'),
    ('R_Knee',      'R_KneeDouble_HJ_00'),
]


def _fit_rest_to(edit_bones, src_arm):
    """Give each of *edit_bones* the rest matrix of the same-named bone of
    *src_arm* (armature space); a bone *src_arm* lacks keeps its place on its
    parent.

    The rest pose, not the pose showing: the fbxskel must match the bind pose
    the meshes are exported in.  This read ``pose.bones[].matrix`` before, so an
    armature left posed or carrying an action wrote a posed skeleton.
    """
    src = {b.name: b.matrix_local.copy() for b in src_arm.data.bones}
    old = {eb.name: eb.matrix.copy() for eb in edit_bones}
    new = {}

    def place(eb):
        if eb.name in src:
            new[eb.name] = src[eb.name]
        elif eb.parent is not None:
            p = eb.parent.name
            new[eb.name] = new[p] @ old[p].inverted() @ old[eb.name]
        else:
            new[eb.name] = old[eb.name]
        for child in eb.children:
            place(child)

    for eb in edit_bones:
        if eb.parent is None:
            place(eb)
    for eb in edit_bones:
        eb.matrix = new[eb.name]


def preset_default_name(settings, variant_armor_id):
    """SKS preset name when the user left it empty: the Bonesystem FBXSkel
    name when that export is on, else the body part's export ID."""
    if settings.mhws_use_bonesystem and settings.mhws_fbxskel_name.strip():
        return settings.mhws_fbxskel_name.strip()
    return f"{variant_armor_id}2"


def _do_bonesystem_export(context, settings, variant_armor_id):
    """
    Generate reference skeleton, copy user's armature pose onto it,
    snap helper bones, then write .fbxskel.7 and BoneSystem JSON.

    fbxskel file  → {natives_root}/natives/stm/BoneSystem/{fbxskel_name}.fbxskel.7
    JSON file     → {natives_root}/reframework/data/BoneSystem/{variant_armor_id}2.json

    Returns (ok: bool, message: str).
    """
    from .fbxskel import load_reference_skeleton, export_fbxskel, write_fbxskel, editing_bones

    # Through mod_root like the mesh export: an old .blend holding ".../natives"
    # otherwise sent the fbxskel/JSON to natives/natives/stm while the meshes
    # went to the normalised root.
    natives_root  = mod_root.read(context.scene, PROFILE.natives.root_key)
    fbxskel_name  = settings.mhws_fbxskel_name.strip()
    user_arm      = settings.mhws_bs_armature

    if not fbxskel_name:
        return False, T("mhws.batch_export.bonesystem_fill_name")
    if user_arm is None or user_arm.type != 'ARMATURE':
        return False, T("mhws.batch_export.bonesystem_select_armature")
    if not os.path.isfile(_REFERENCE_FBXSKEL):
        return False, T("mhws.batch_export.bonesystem_ref_not_found").format(path=_REFERENCE_FBXSKEL)

    if context.mode != 'OBJECT':
        try:
            bpy.ops.object.mode_set(mode='OBJECT')
        except RuntimeError:
            pass

    ref_arm = None
    try:
        # 1. Load reference skeleton
        ref_arm = load_reference_skeleton(_REFERENCE_FBXSKEL)

        with editing_bones(ref_arm) as eb:
            # 2. The user's rest pose onto the reference skeleton
            _fit_rest_to(eb, user_arm)

            # 3. Snap helper bones (replaces bpy.ops.view3d.snap_selected_to_active)
            for parent_name, snap_name in _BONESYSTEM_SNAP_LIST:
                if parent_name in eb and snap_name in eb:
                    target_head = eb[parent_name].head.copy()
                    snap_bone   = eb[snap_name]
                    delta       = target_head - snap_bone.head
                    snap_bone.head  = target_head
                    snap_bone.tail += delta

        # 4. Export fbxskel binary
        bone_infos = export_fbxskel(ref_arm)
        data       = write_fbxskel(bone_infos)

        fbxskel_dir = os.path.join(natives_root, 'natives', 'stm', 'BoneSystem')
        os.makedirs(fbxskel_dir, exist_ok=True)
        fbxskel_path = os.path.join(fbxskel_dir, fbxskel_name + '.fbxskel.7')
        with open(fbxskel_path, 'wb') as f:
            f.write(data)
        print(f"[MHWs Bonesystem] fbxskel → {fbxskel_path}")

        # 5. Write JSON  (named after the body ID: variant_armor_id + part "2")
        helmet_id = f"{variant_armor_id}2"
        json_dir  = os.path.join(natives_root, 'reframework', 'data', 'BoneSystem')
        os.makedirs(json_dir, exist_ok=True)
        json_path = os.path.join(json_dir, helmet_id + '.json')
        json_data = {
            "HideFace":    settings.mhws_bs_hide_face,
            "HideHair":    settings.mhws_bs_hide_hair,
            "HideSlinger": settings.mhws_bs_hide_slinger,
            "BindFace":    settings.mhws_bs_bind_face,
            "BindPart":    int(settings.mhws_bs_bind_part),
            "FbxPath":     fbxskel_name,
        }
        with open(json_path, 'w') as f:
            json.dump(json_data, f, indent=4)
        print(f"[MHWs Bonesystem] JSON   → {json_path}")

        return True, T("mhws.batch_export.bonesystem_done").format(fbxskel=fbxskel_name, json=helmet_id)

    except Exception as e:
        import traceback
        traceback.print_exc()
        return False, T("mhws.batch_export.bonesystem_failed").format(err=e)

    finally:
        if ref_arm is not None and ref_arm.name in bpy.data.objects:
            arm_data = ref_arm.data
            bpy.data.objects.remove(ref_arm, do_unlink=True)
            if arm_data.users == 0:
                bpy.data.armatures.remove(arm_data)


# ── Lua Bone System (Wilds community script, distinct from MHRS's LuaBoneSystem) ──
# reframework/autorun/lua bone system/joints.lua's JointList, verbatim order.
_LUA_BONE_JOINTS = [
    'root', 'Hip', 'Spine_0', 'Spine_1', 'Spine_2', 'Neck_0', 'Neck_1', 'Head',
    'R_Eye', 'L_Eye', 'HeadRX_HJ_01', 'Neck_1_HJ_00', 'Neck_0_HJ_00',
    'L_Shoulder', 'L_UpperArm', 'L_Forearm', 'L_Hand', 'L_Thumb1', 'L_Thumb2',
    'L_Thumb3', 'L_Thumb_HJ_02', 'L_Thumb_HJ_01', 'L_Thumb_HJ_00', 'L_Thumb_HJ_03',
    'L_IndexF1', 'L_IndexF2', 'L_IndexF3', 'L_IndexF_HJ_03', 'L_IndexF_HJ_02',
    'L_IndexF_HJ_00', 'L_IndexF_HJ_01', 'L_IndexF_HJ_04', 'L_MiddleF1', 'L_MiddleF2',
    'L_MiddleF3', 'L_MiddleF_HJ_03', 'L_MiddleF_HJ_02', 'L_MiddleF_HJ_00',
    'L_MiddleF_HJ_01', 'L_MiddleF_HJ_04', 'L_Palm', 'L_RingF1', 'L_RingF2', 'L_RingF3',
    'L_RingF_HJ_03', 'L_RingF_HJ_02', 'L_RingF_HJ_00', 'L_RingF_HJ_01', 'L_RingF_HJ_04',
    'L_PinkyF1', 'L_PinkyF2', 'L_PinkyF3', 'L_PinkyF_HJ_03', 'L_PinkyF_HJ_02',
    'L_PinkyF_HJ_00', 'L_PinkyF_HJ_01', 'L_PinkyF_HJ_04', 'L_Hand_HJ_01',
    'L_HandRZ_HJ_00', 'L_Hand_HJ_00', 'L_ForearmTwist_HJ_02', 'L_ForearmRY_HJ_00',
    'L_ForearmRY_HJ_01', 'L_ForearmTwist_HJ_01', 'L_ForearmTwist_HJ_00',
    'L_Forearm_HJ_00', 'L_Elbow_HJ_00', 'L_UpperArmTwist_HJ_00', 'L_UpperArmTwist_HJ_01',
    'L_Triceps_HJ_00', 'L_Biceps_HJ_00', 'L_Biceps_HJ_01', 'L_UpperArmTwist_HJ_02',
    'L_ForearmDouble_HJ_00', 'L_UpperArm_HJ_00', 'L_Deltoid_HJ_00', 'L_Deltoid_HJ_01',
    'L_Deltoid_HJ_02', 'L_Shoulder_HJ_00', 'L_UpperArmDouble_HJ_00',
    'R_Shoulder', 'R_UpperArm', 'R_Forearm', 'R_Hand', 'R_Thumb1', 'R_Thumb2',
    'R_Thumb3', 'R_Thumb_HJ_02', 'R_Thumb_HJ_01', 'R_Thumb_HJ_00', 'R_Thumb_HJ_03',
    'R_IndexF1', 'R_IndexF2', 'R_IndexF3', 'R_IndexF_HJ_03', 'R_IndexF_HJ_02',
    'R_IndexF_HJ_00', 'R_IndexF_HJ_01', 'R_IndexF_HJ_04', 'R_MiddleF1', 'R_MiddleF2',
    'R_MiddleF3', 'R_MiddleF_HJ_03', 'R_MiddleF_HJ_02', 'R_MiddleF_HJ_00',
    'R_MiddleF_HJ_01', 'R_MiddleF_HJ_04', 'R_Palm', 'R_RingF1', 'R_RingF2', 'R_RingF3',
    'R_RingF_HJ_03', 'R_RingF_HJ_02', 'R_RingF_HJ_00', 'R_RingF_HJ_01', 'R_RingF_HJ_04',
    'R_PinkyF1', 'R_PinkyF2', 'R_PinkyF3', 'R_PinkyF_HJ_03', 'R_PinkyF_HJ_02',
    'R_PinkyF_HJ_00', 'R_PinkyF_HJ_01', 'R_PinkyF_HJ_04', 'R_Hand_HJ_01',
    'R_HandRZ_HJ_00', 'R_Hand_HJ_00', 'R_ForearmTwist_HJ_02', 'R_ForearmRY_HJ_00',
    'R_ForearmRY_HJ_01', 'R_ForearmTwist_HJ_01', 'R_ForearmTwist_HJ_00',
    'R_Forearm_HJ_00', 'R_Elbow_HJ_00', 'R_UpperArmTwist_HJ_00', 'R_UpperArmTwist_HJ_01',
    'R_Triceps_HJ_00', 'R_Biceps_HJ_00', 'R_Biceps_HJ_01', 'R_UpperArmTwist_HJ_02',
    'R_ForearmDouble_HJ_00', 'R_UpperArm_HJ_00', 'R_Deltoid_HJ_00', 'R_Deltoid_HJ_01',
    'R_Deltoid_HJ_02', 'R_Shoulder_HJ_00', 'R_UpperArmDouble_HJ_00',
    'L_Traps_HJ_00', 'L_Traps_HJ_01', 'L_Pec_HJ_00', 'L_Pec_HJ_01', 'L_Lats_HJ_00',
    'L_Lats_HJ_01', 'R_Traps_HJ_00', 'R_Traps_HJ_01', 'R_Pec_HJ_00', 'R_Pec_HJ_01',
    'R_Lats_HJ_00', 'R_Lats_HJ_01', 'Spine_2_HJ_00', 'R_Bust_HJ_00', 'R_Bust_HJ_01',
    'L_Bust_HJ_00', 'L_Bust_HJ_01', 'Spine_1_HJ_00', 'Spine_0_HJ_00',
    'L_Thigh', 'L_Knee', 'L_Shin', 'L_Foot', 'L_Instep', 'L_Toe', 'L_Foot_HJ_00',
    'L_Calf_HJ_00', 'L_Shin_HJ_00', 'L_Shin_HJ_01', 'L_Knee_HJ_00', 'L_KneeDouble_HJ_00',
    'L_KneeRX_HJ_00', 'L_ThighTwist_HJ_00', 'L_ThighTwist_HJ_01', 'L_ThighTwist_HJ_02',
    'R_Thigh', 'R_Knee', 'R_Shin', 'R_Foot', 'R_Instep', 'R_Toe', 'R_Foot_HJ_00',
    'R_Calf_HJ_00', 'R_Shin_HJ_00', 'R_Shin_HJ_01', 'R_KneeRX_HJ_00', 'R_Knee_HJ_00',
    'R_KneeDouble_HJ_00', 'R_ThighTwist_HJ_00', 'R_ThighTwist_HJ_01', 'R_ThighTwist_HJ_02',
    'L_ThighRZ_HJ_00', 'L_ThighRZ_HJ_01', 'R_ThighRZ_HJ_00', 'R_ThighRZ_HJ_01',
    'L_Hip_HJ_00', 'L_Hip_HJ_01', 'R_Hip_HJ_00', 'R_Hip_HJ_01',
    'L_ThighRX_HJ_00', 'L_ThighRX_HJ_01', 'R_ThighRX_HJ_00', 'R_ThighRX_HJ_01',
    'Hip_HJ_00', 'Ground_Angle',
]


def _do_lua_bone_export(context, natives_root, settings, scene, armor_id, variant, variant_armor_id):
    """Write the Wilds "lua bone system" custom json, and the matching custom
    head mesh/mdf2 if bound, for this armor set.

    Unlike MHRS's LuaBoneSystem (core/lua_bone_system.build_offsets), this
    community script for Wilds does not diff against a base/vanilla rig -- it
    captures each joint's raw LocalPosition in-game and reapplies it verbatim
    (confirmed by diffing a real shipped custom json against the same reshaped
    rig re-read in Blender; see core.lua_bone_system.absolute_positions).

    The runtime script keys its file lookup on the equipped Helmet's own model
    id (its get_HelmID() scans for that specific part), so the json -- and the
    head mesh/mdf2 below -- must be named/placed under that same id regardless
    of which part triggered the export, not one copy per part as MHRS's
    version needs.

    The head mesh/mdf2 are optional: the script falls back to the vanilla
    default head (folder "0000") when they're absent, so a missing binding is
    reported but does not fail the export.

    Returns (ok: bool, message: str).
    """
    user_arm = settings.mhws_bs_armature
    if user_arm is None or user_arm.type != 'ARMATURE':
        return False, T("mhws.batch_export.lua_bone_select_armature")

    target = lua_bone_system.local_rest_positions(user_arm)
    positions = lua_bone_system.absolute_positions(target, _LUA_BONE_JOINTS)

    helm_id = f"{variant_armor_id}3"
    out_dir = os.path.join(natives_root, "reframework", "data", "lua bone system", "custom")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"{helm_id}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(positions, f, indent=4, sort_keys=True)

    missing = sorted(set(_LUA_BONE_JOINTS) - set(target))

    # The script's own path template: Art/Model/Character/ch00/{001|000}/{HelmID}/ch00_{gender}_0000.{ext}
    gender_dir = "001" if variant.startswith("f") else "000"
    head_dir = os.path.join(natives_root, "natives", "STM", "Art", "Model", "Character",
                             "ch00", gender_dir, helm_id)
    head_written = 0
    for filetype, export_func in (("mesh", _do_export_mesh), ("mdf2", _do_export_mdf2)):
        col_name = get_binding(scene, armor_id, variant, "head", filetype)
        if not col_name or col_name not in bpy.data.collections:
            continue
        head_path = os.path.join(head_dir, f"ch00_{gender_dir}_0000.{MHWS_EXTS[filetype]}")
        try:
            export_func(head_path, col_name)
            head_written += 1
        except Exception as err:
            # Same as every other part: a failed file is logged and counted out,
            # it does not abort the whole export before the summary is reported.
            print(f"[MHWs] FAILED head {filetype}: {err}")

    return True, T("mhws.batch_export.lua_bone_export_done").format(
        name=os.path.basename(out_path), missing=len(missing), head=head_written)


# ── 导出 Operator ──────────────────────────────────────────────

class MHWS_OT_BatchExport(bpy.types.Operator):
    bl_idname = "mhws.batch_export"
    bl_label = "MHWs Batch Export"
    bl_options = {'REGISTER'}
    from_dialog: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T("mhws.batch_export.batch_export_desc")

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
            self.report({'ERROR'}, T("core.export_prep.set_mod_root_first"))
            return {'CANCELLED'}

        scheme = _load_scheme(settings.mhws_armor_scheme)
        if not scheme:
            self.report({'ERROR'}, T("mhws.batch_export.cannot_load_armor_pack"))
            return {'CANCELLED'}

        armor_id = settings.mhws_selected_armor
        if not armor_id or armor_id == 'NONE':
            self.report({'ERROR'}, T("mhws.batch_export.select_armor_set_first"))
            return {'CANCELLED'}

        # 找到对应的 armor_set 条目
        armor_set = next((a for a in scheme.get("armor_sets", []) if a["id"] == armor_id), None)
        if not armor_set:
            self.report({'ERROR'}, T("mhws.batch_export.armor_not_found_in_pack").format(id=armor_id))
            return {'CANCELLED'}

        variant = settings.mhws_armor_variant
        variant_data = armor_set.get("variants", {}).get(variant)
        if not variant_data:
            self.report({'ERROR'}, T("mhws.batch_export.armor_no_variant").format(id=armor_id, variant=variant))
            return {'CANCELLED'}

        variant_armor_id = variant_data["armor_id"]
        base_path = variant_data["base_path"].replace("\\", "/")
        parts_mask = armor_set.get("parts_mask", 0b11111)

        # Auto-fix only after every check above has passed: an export that
        # cancels must not leave its fixes behind. Persistent fixes first (one
        # undo step), then the temporary ones wrap the export itself and come
        # off again even if it raises.
        pairs = bound_pairs(scene, armor_id, variant)
        if not self.from_dialog:
            from ...core import pre_export_check_ops as pec
            pec.check_for_script(self, context, 'MHWS', pairs, natives_root,
                                 physics_context(scene, armor_id, variant, armor_set))
        ids = export_autofix.enabled_items(context, 'MHWS')
        done = export_autofix.apply(context, 'MHWS', pairs, ids,
                                    bound_physics(scene, armor_id, variant, armor_set))
        meshes = [mesh for _p, _mdf, mesh in pairs if mesh is not None]
        with export_autofix.temporary(context, 'MHWS', pairs, ids) as tmp, \
                shapekey_export.session(context, 'MHWS', meshes, natives_root) as sk:
            result = self._export(context, scene, settings, natives_root, armor_id, armor_set,
                                  variant, variant_armor_id, base_path, parts_mask)
            # SKS names the model after the armor ID and binds it through the
            # body part (slot 2); see core/sks_profiles.write_presets.
            paths, msg = shapekey_export.write_presets(
                sk, natives_root, variant_armor_id, f"{variant_armor_id}2",
                preset_default_name(settings, variant_armor_id))
            if msg:
                self.report({'INFO'}, T(msg).format(n=len(paths)))
        fixed = {k: v for k, v in list(done.items()) + list(tmp.items()) if v}
        if fixed:
            print("[MHWs] auto-fix: " + ", ".join(f"{k}={v}" for k, v in fixed.items()))
            self.report({'INFO'}, T("core.pre_export_check_ops.autofix_done").format(
                n=sum(fixed.values())))
        return result

    def _export(self, context, scene, settings, natives_root, armor_id, armor_set,
                variant, variant_armor_id, base_path, parts_mask):
        export_count = 0
        fail_count = 0
        skip_count = 0
        use_blank = settings.mhws_use_blank_export
        unlocked = ignore_slot_limits(scene)

        for part_id, part_name in MHWS_PARTS:
            if not (parts_mask & (1 << (int(part_id) - 1))):
                continue
            vanilla = vanilla_slots(armor_set, variant, part_id)
            for slot in part_slots(armor_set, variant, part_id, unlocked):
                filetype = optional_editors.slot_type(slot)
                filepath = _make_filepath(natives_root, base_path, part_id, variant_armor_id, filetype)
                label = f"{part_name} {slot.upper()}"
                if not export_filter.allowed(filetype):
                    print(f"[MHWs] {label}: not in this export, left as is")
                    continue

                # jcns / gpuc: bindable only while their editor is installed.  An
                # unbound one is not counted at all, so with nothing bound the
                # summary reads as it did before these slots existed.
                if filetype in optional_editors.EDITORS:
                    col = (get_binding(scene, armor_id, variant, part_id, slot)
                           if optional_editors.available(filetype) else "")
                    if col and col not in bpy.data.collections:
                        print(f"[MHWs] SKIP {label}: collection '{col}' not found")
                        col = ""
                    if col:
                        if filetype == "jcns":
                            # A vanilla slot replaces that vanilla file; the free one
                            # the unlock adds (no vanilla jcns of that name) takes
                            # the mesh's own name.
                            suffix = optional_editors.slot_suffix(slot)
                            filepath = _make_filepath(natives_root, base_path, part_id, variant_armor_id,
                                                      filetype, suffix)
                        try:
                            print(f"[MHWs] {label}: {col} -> {os.path.basename(filepath)}")
                            optional_editors.export(filetype, filepath, col,
                                                    int(MHWS_EXTS[filetype].rsplit(".", 1)[1]))
                            export_count += 1
                        except Exception as err:
                            print(f"[MHWs] FAILED {label}: {err}")
                            fail_count += 1
                        continue
                    if slot not in vanilla:
                        continue
                elif slot not in vanilla and not get_binding(scene, armor_id, variant, part_id, slot):
                    # A chain2 / clsp slot only the unlock opened: nothing to blank.
                    continue

                # gpuc: always copy blank, unconditionally (no collection binding)
                # gpuc files break mods when other files are edited, so must be replaced with blank
                if filetype == "gpuc":
                    blank_src = _get_blank_path("gpuc")
                    if os.path.isfile(blank_src):
                        os.makedirs(os.path.dirname(filepath), exist_ok=True)
                        shutil.copy2(blank_src, filepath)
                        print(f"[MHWs] {label}: BLANK -> {os.path.basename(filepath)}")
                        export_count += 1
                    else:
                        print(f"[MHWs] SKIP gpuc (blank not found): {blank_src}")
                        skip_count += 1
                    continue

                col = get_binding(scene, armor_id, variant, part_id, filetype)
                if not col:
                    if use_blank:
                        blank_src = _get_blank_path(filetype)
                        if os.path.isfile(blank_src):
                            os.makedirs(os.path.dirname(filepath), exist_ok=True)
                            shutil.copy2(blank_src, filepath)
                            print(f"[MHWs] {label}: BLANK -> {os.path.basename(filepath)}")
                            export_count += 1
                        else:
                            print(f"[MHWs] SKIP blank (file not found): {blank_src}")
                            skip_count += 1
                    else:
                        skip_count += 1
                    continue
                if col not in bpy.data.collections:
                    print(f"[MHWs] SKIP {label}: collection '{col}' not found")
                    skip_count += 1
                    continue
                try:
                    print(f"[MHWs] {label}: {col} -> {os.path.basename(filepath)}")
                    _EXPORT_FUNCS[filetype](filepath, col)
                    export_count += 1
                except Exception as err:
                    print(f"[MHWs] FAILED {label}: {err}")
                    fail_count += 1

        # ── Bonesystem / Lua Bone System: they follow the mesh ──
        bones_too = export_filter.allowed("mesh")
        if settings.mhws_use_bonesystem and bones_too:
            ok, msg = _do_bonesystem_export(context, settings, variant_armor_id)
            if ok:
                self.report({'INFO'}, msg)
            else:
                self.report({'WARNING'}, msg)
                fail_count += 1

        # ── Lua Bone System ──
        # Mutually exclusive with Bonesystem; the props' update callbacks enforce
        # it, but a .blend saved before that can still have both on.
        if not bones_too:
            pass
        elif settings.mhws_use_lua_bone_system and settings.mhws_use_bonesystem:
            self.report({'WARNING'}, T("mhws.batch_export.lua_bone_skipped_both"))
        elif settings.mhws_use_lua_bone_system:
            ok, msg = _do_lua_bone_export(
                context, natives_root, settings, scene, armor_id, variant, variant_armor_id)
            if ok:
                self.report({'INFO'}, msg)
            else:
                self.report({'WARNING'}, msg)
                fail_count += 1

        from ...core import export_filter
        export_filter.note_failures(fail_count)
        if fail_count > 0:
            self.report({'WARNING'}, T("mhws.batch_export.done_with_fail").format(
                export=export_count, fail=fail_count, skip=skip_count))
        else:
            self.report({'INFO'}, T("mhws.batch_export.done").format(export=export_count, skip=skip_count))
        return {'FINISHED'}


class MHWS_OT_SetNativesRoot(bpy.types.Operator):
    bl_idname = "mhws.set_natives_root"
    bl_label = "Set Mod Root"
    bl_options = {'REGISTER'}
    directory: bpy.props.StringProperty(subtype='DIR_PATH')

    @classmethod
    def description(cls, context, properties):
        return T("mhws.batch_export.set_natives_root_desc")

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
            self.report({'INFO'}, f"MHWs Mod root: {path}")
        return {'FINISHED'}


class MHWS_OT_BonesystemSettings(bpy.types.Operator):
    bl_idname = "mhws.bonesystem_settings"
    bl_label = "Bonesystem Export Settings"
    bl_options = {'REGISTER'}

    @classmethod
    def description(cls, context, properties):
        return T("mhws.batch_export.bonesystem_settings_desc")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=280)

    def draw(self, context):
        s = context.scene.mhw_suite_settings
        layout = self.layout
        row = layout.row()
        left  = row.column()
        right = row.column()

        left.label(text=T("mhws.batch_export.hide_options"))
        left.prop(s, "mhws_bs_hide_face")
        left.prop(s, "mhws_bs_hide_hair")
        left.prop(s, "mhws_bs_hide_slinger")

        right.label(text=T("mhws.batch_export.bind_options"))
        right.prop(s, "mhws_bs_bind_face")
        if s.mhws_bs_bind_face:
            right.label(text=T("mhws.batch_export.bind_part"))
            right.prop(s, "mhws_bs_bind_part", text="")

    def execute(self, context):
        return {'FINISHED'}


classes = [
    MHWS_OT_BatchExport,
    MHWS_OT_SetNativesRoot,
    MHWS_OT_BonesystemSettings,
]

def register():
    for cls in classes:
        bpy.utils.register_class(cls)

def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
