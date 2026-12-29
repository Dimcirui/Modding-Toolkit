import bpy
import os
import shutil
import traceback

from .profile import PROFILE
from ...core.i18n import T
from ...core.compat import op_available
from ...core.re_mesh_compat import call_re_mesh_op, re_mesh_op_available
from ...core import console_export
from ...core import export_autofix
from ...core import export_filter
from ...core import shapekey_export
from ...core.export_verify import checked
from .weapon_data import (
    WEAPON_FILE_TYPES,
    get_weapon_parts,
    _load_weapon_sets as _load_weapon_sets_json,
    get_weapon_entry,
    make_weapon_filepath, get_weapon_binding,
    get_selected_weapon,
)
from ...core import json_cache
from . import extended_export
from . import matcap_editor


# 部位定义：(代码, 显示名 i18n key, mask索引)  mask顺序：手腿铠头腰
MHWI_PARTS = [
    ("arm",  "mhwi.batch_import.part_arm",  0),
    ("leg",  "mhwi.batch_import.part_leg",  1),
    ("body", "mhwi.batch_import.part_body", 2),
    ("helm", "mhwi.batch_import.part_helm", 3),
    ("wst",  "mhwi.batch_import.part_wst",  4),
]

# 头盔部位代码（特殊处理：无 ctc/ccl，可选 evhl）
HELM_PART = "helm"

# 常规部位的文件类型槽位
REGULAR_FILE_TYPES = ["mod3", "mrl3", "ctc"]

# 头盔的文件类型槽位（无物理）
HELM_FILE_TYPES = ["mod3", "mrl3"]

# SP 独立头部/头发的文件类型槽位（仅模型和材质）
SP_FACE_FILE_TYPES = ["mod3", "mrl3"]
SP_HAIR_FILE_TYPES = ["mod3", "mrl3", "ctc"]

# 导出时写入 MOD3 的默认参数
MOD3_EXPORT_SETTINGS = {
    "autoSolveRepeatedUVs":    True,
    "preserveSharpEdges":      True,
    "useBlenderMaterialName":  False,
    "invisibleMantlesModFix":  True,
    "exportAllLODs":           False,
}


# ── 资源目录 ──────────────────────────────────────────────────────

def _addon_dir():
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def _get_armor_sets_dir():
    d = os.path.join(_addon_dir(), "assets", "mhwi", "armor_sets")
    os.makedirs(d, exist_ok=True)
    return d

def _get_blank_path(filename):
    return os.path.join(_addon_dir(), "assets", "blank_files", "mhwi", filename)

def _get_confuse_path(filename):
    return os.path.join(_addon_dir(), "assets", "mhwi", "confuse", filename)

def _get_watermark_path(filename):
    return os.path.join(_addon_dir(), "assets", "mhwi", "watermark", filename)


# ── 防石化辅助 ────────────────────────────────────────────────────

def _find_func_in_modules(func_name):
    """在已加载的所有 Python 模块中按名称动态查找函数。"""
    import sys
    for mod in sys.modules.values():
        func = getattr(mod, func_name, None)
        if func is not None and callable(func):
            return func
    return None


def _cleanup_confuse(injected, temp_collections):
    """导出完成后，将注入的混淆对象从目标集合移除，并删除临时导入集合。"""
    for obj, col in injected:
        try:
            col.objects.unlink(obj)
        except Exception:
            pass
        try:
            bpy.data.objects.remove(obj, do_unlink=True)
        except Exception:
            pass
    for col in temp_collections:
        for obj in list(col.all_objects):
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except Exception:
                pass
        try:
            bpy.data.collections.remove(col, do_unlink=True)
        except Exception:
            pass


# ── JSON 加载 ─────────────────────────────────────────────────────

_armor_sets_cache = []

def get_mhwi_armor_sets_callback(self, context):
    global _armor_sets_cache
    _armor_sets_cache = []
    d = _get_armor_sets_dir()
    for f in sorted(os.listdir(d)):
        if f.endswith('.json'):
            name = os.path.splitext(f)[0]
            _armor_sets_cache.append((f, name, ""))
    if not _armor_sets_cache:
        _armor_sets_cache.append(('NONE', T("mhwi.batch_export.no_armor_sets"), ""))
    return _armor_sets_cache


def _load_armor_sets(filename):
    if not filename or filename == 'NONE':
        return None
    return json_cache.load(os.path.join(_get_armor_sets_dir(), filename))


_hr_armor_cache = []
_mr_armor_cache = []
_sp_armor_cache = []

def get_mhwi_hr_armor_callback(self, context):
    global _hr_armor_cache
    _hr_armor_cache = []
    data = _load_armor_sets(context.scene.mhw_suite_settings.mhwi_armor_sets_file)
    if data:
        for armor in data.get("armor_sets", []):
            if armor.get("rank", "HR") == "HR":
                _hr_armor_cache.append(_armor_enum_item(armor, len(_hr_armor_cache)))
    if not _hr_armor_cache:
        _hr_armor_cache.append(('NONE', T("core.export_prep.no_armor"), "", 0))
    return _hr_armor_cache

def get_mhwi_mr_armor_callback(self, context):
    global _mr_armor_cache
    _mr_armor_cache = []
    data = _load_armor_sets(context.scene.mhw_suite_settings.mhwi_armor_sets_file)
    if data:
        for armor in data.get("armor_sets", []):
            if armor.get("rank", "HR") == "MR":
                _mr_armor_cache.append(_armor_enum_item(armor, len(_mr_armor_cache)))
    if not _mr_armor_cache:
        _mr_armor_cache.append(('NONE', T("core.export_prep.no_armor"), "", 0))
    return _mr_armor_cache

def get_mhwi_sp_armor_callback(self, context):
    global _sp_armor_cache
    _sp_armor_cache = []
    data = _load_armor_sets(context.scene.mhw_suite_settings.mhwi_armor_sets_file)
    if data:
        for armor in data.get("armor_sets", []):
            if armor.get("rank") == "SP":
                _sp_armor_cache.append(_armor_enum_item(armor, len(_sp_armor_cache)))
    if not _sp_armor_cache:
        _sp_armor_cache.append(('NONE', T("core.export_prep.no_armor"), "", 0))
    return _sp_armor_cache

def _armor_enum_item(armor, idx):
    model_id  = armor["id"]
    name      = armor.get("name", model_id)
    variant   = armor.get("variant_label", "")
    label     = f"{name} {variant}  ({model_id})" if variant else f"{name}  ({model_id})"
    return (model_id, label, "", idx)


def get_armor_entry(data, model_id):
    if not data:
        return None
    return next((a for a in data.get("armor_sets", []) if a["id"] == model_id), None)


# ── Binding 存取 ──────────────────────────────────────────────────
# Key 格式：mhwi_{model_id}_{part}_{filetype}
# 空模标志：mhwi_blank_{model_id}_{part}
# ctc 导出 ccl：mhwi_ccl_{model_id}_{part}

def _bkey(model_id, part, filetype):
    return f"mhwi_{model_id}_{part}_{filetype}".replace(" ", "_")

def _blank_key(model_id, part):
    return f"mhwi_blank_{model_id}_{part}".replace(" ", "_")

def _ccl_key(model_id, part):
    return f"mhwi_ccl_{model_id}_{part}".replace(" ", "_")


def get_binding(scene, model_id, part, filetype):
    return scene.get(_bkey(model_id, part, filetype), "")

def set_binding(scene, model_id, part, filetype, value):
    scene[_bkey(model_id, part, filetype)] = value

def get_blank(scene, model_id, part):
    return bool(scene.get(_blank_key(model_id, part), False))

def set_blank(scene, model_id, part, value):
    scene[_blank_key(model_id, part)] = value

def get_export_ccl(scene, model_id, part):
    return bool(scene.get(_ccl_key(model_id, part), True))

def set_export_ccl(scene, model_id, part, value):
    scene[_ccl_key(model_id, part)] = value


# ── 路径构造 ──────────────────────────────────────────────────────

def _make_filepath(natives_root, model_id, gender, part, ext):
    """
    nativePC/pl/{gender}_equip/{model_id}/{part}/mod/{gender}_{part}{numeric}.{ext}
    例: nativePC/pl/f_equip/pl042_0500/arm/mod/f_arm042_0500.mod3
    """
    numeric = model_id[2:]          # "042_0500"
    rel = os.path.join(
        "nativePC", "pl",
        f"{gender}_equip",
        model_id,
        part, "mod",
        f"{gender}_{part}{numeric}.{ext}",
    )
    return os.path.join(natives_root, rel)


def _get_sp_gender(model_id):
    """从 SP model_id 的首字符提取性别，如 f_pl119_0000 -> 'f'"""
    return model_id[0]


def _make_sp_armor_filepath(natives_root, model_id, part, ext):
    """
    SP 幻化装备路径，model_id 自带性别前缀
    nativePC/pl/{g}_equip/{dir_id}/{part}/mod/{g}_{part}{numeric}.{ext}
    例: f_pl119_0000 -> nativePC/pl/f_equip/pl119_0000/arm/mod/f_arm119_0000.mod3
    """
    gender  = _get_sp_gender(model_id)   # "f"
    dir_id  = model_id[2:]               # "pl119_0000"（去掉 "f_"）
    numeric = model_id[4:]               # "119_0000"（去掉 "f_pl"）
    rel = os.path.join(
        "nativePC", "pl",
        f"{gender}_equip",
        dir_id,
        part, "mod",
        f"{gender}_{part}{numeric}.{ext}",
    )
    return os.path.join(natives_root, rel)


def _make_sp_face_filepath(natives_root, face_id, ext):
    """
    SP 独立头部路径
    nativePC/pl/{g}_face/{face_num}/mod/{face_id}.{ext}
    例: nativePC/pl/f_face/face003/mod/f_face003.mod3
    """
    gender   = face_id[0]    # "f"
    face_num = face_id[2:]   # "face003"
    rel = os.path.join(
        "nativePC", "pl",
        f"{gender}_face",
        face_num, "mod",
        f"{face_id}.{ext}",
    )
    return os.path.join(natives_root, rel)


def _make_sp_hair_filepath(natives_root, hair_id, ext):
    """
    SP 独立头发路径（不区分性别）
    nativePC/pl/hair/{hair_id}/mod/{hair_id}.{ext}
    例: nativePC/pl/hair/hair404/mod/hair404.mod3
    """
    rel = os.path.join(
        "nativePC", "pl",
        "hair",
        hair_id, "mod",
        f"{hair_id}.{ext}",
    )
    return os.path.join(natives_root, rel)


# ── 底层导出函数 ──────────────────────────────────────────────────

def _do_export_mod3(filepath, collection_name):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    col = bpy.data.collections.get(collection_name)
    bpy.context.scene.mhw_mod3_toolpanel.exportMod3Collection = col
    # Shape-key mode and key filter of the batch export running, if any.
    with shapekey_export.filtered(collection_name):
        checked(filepath, lambda: bpy.ops.mhw_mod3.export_mhw_mod3(
            filepath=filepath,
            **MOD3_EXPORT_SETTINGS,
            **shapekey_export.export_kwargs(),
        ))

def _do_export_mrl3(filepath, collection_name):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    col = bpy.data.collections.get(collection_name)
    bpy.context.scene.mhw_mrl3_toolpanel.exportMrl3Collection = col
    matcap_editor.ensure()
    checked(filepath, lambda: bpy.ops.mhw_mrl3.export_mhw_mrl3(
        filepath=filepath,
    ))

def _do_export_ctc(filepath, collection_name, export_ccl):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    col = bpy.data.collections.get(collection_name)
    bpy.context.scene.mhw_ctc_toolpanel.exportCTCCollection = col
    checked(filepath, lambda: bpy.ops.mhw_ctc.export_mhw_ctc(
        filepath=filepath,
        exportCCL=export_ccl,
    ))


_EXPORT_FUNCS = {
    "mod3": _do_export_mod3,
    "mrl3": _do_export_mrl3,
}


# ── 核心导出逻辑 ──────────────────────────────────────────────────

def export_mod3_collections(scene, armor_entry):
    """本次装备导出会写出的 mod3 集合（去重，不含空模部位），供形态键设置使用。"""
    model_id = armor_entry["id"]
    mask = [c == '1' for c in armor_entry.get("mask", "11111").ljust(5, '0')]
    slots = [(model_id, part) for part, _name, i in MHWI_PARTS
             if mask[i] and not get_blank(scene, model_id, part)]
    slots += [(armor_entry[key], part) for key, part in (("face_id", "face"), ("hair_id", "hair"))
              if armor_entry.get(key)]
    out = []
    for owner, part in slots:
        col = bpy.data.collections.get(get_binding(scene, owner, part, "mod3") or "")
        if col is not None and col not in out:
            out.append(col)
    return out


def _export_extended(context, natives_root, model_id, part_code, filepath):
    """扩骨部位：四个文件和配置一起写，返回 (成功数, 失败数)；普通部位返回 None。"""
    scene = context.scene
    mod3 = get_binding(scene, model_id, part_code, "mod3")
    if not extended_export.is_extended(bpy.data.collections.get(mod3)):
        return None
    print(f"[MHWI] {part_code} (extended bones): {mod3} -> {os.path.basename(filepath)}")
    try:
        extended_export.export_part(context, natives_root, filepath, part_code, mod3,
                                    get_binding(scene, model_id, part_code, "mrl3"),
                                    get_binding(scene, model_id, part_code, "ctc"), _do_export_mrl3)
    except Exception as err:
        if not isinstance(err, ValueError):
            traceback.print_exc()
        text = extended_export.message(err)
        print(f"[MHWI] FAILED {part_code} (extended bones): {text}")
        extended_export.notes.append(T("mhwi.extended.failed").format(part=part_code, err=text))
        return 0, 1
    return len(REGULAR_FILE_TYPES), 0


def _export_gender(context, settings, armor_entry, gender, natives_root):
    """为单个性别执行导出，返回 (export_count, fail_count, skip_count)"""
    scene     = context.scene
    model_id  = armor_entry["id"]
    mask_str  = armor_entry.get("mask", "11111")
    mask      = [c == '1' for c in mask_str.ljust(5, '0')]

    export_count = fail_count = skip_count = 0

    for part_code, part_name, mask_idx in MHWI_PARTS:
        if not mask[mask_idx]:
            continue

        if part_code == "body" and settings.mhwi_watermark_before_export:
            _write_watermark(natives_root, model_id, gender)

        # 使用空模标志
        if get_blank(scene, model_id, part_code):
            _write_blank_part(natives_root, model_id, gender, part_code)
            extended_export.forget(natives_root, _make_filepath(natives_root, model_id, gender, part_code, "mod3"), part_code)
            export_count += 1
            continue

        done = _export_extended(context, natives_root, model_id, part_code, 
                                _make_filepath(natives_root, model_id, gender, part_code, "mod3"))
        if done is not None:
            export_count += done[0]
            fail_count += done[1]
            continue

        is_helm = (part_code == HELM_PART)
        file_types = HELM_FILE_TYPES if is_helm else REGULAR_FILE_TYPES

        before, wrote_model = fail_count, False
        for ft in file_types:
            col = get_binding(scene, model_id, part_code, ft)
            label = f"{gender}/{T(part_name)}/{ft.upper()}"

            if not col:
                skip_count += 1
                continue
            if col not in bpy.data.collections:
                print(f"[MHWI] SKIP {label}: collection '{col}' not found")
                skip_count += 1
                continue

            filepath = _make_filepath(natives_root, model_id, gender, part_code, ft)
            try:
                print(f"[MHWI] {label}: {col} -> {os.path.basename(filepath)}")
                if ft == "ctc":
                    export_ccl = get_export_ccl(scene, model_id, part_code)
                    _do_export_ctc(filepath, col, export_ccl)
                else:
                    _EXPORT_FUNCS[ft](filepath, col)
                wrote_model |= ft == "mod3"
                export_count += 1
            except Exception as err:
                print(f"[MHWI] FAILED {label}: {err}")
                fail_count += 1
        if wrote_model and before == fail_count:
            extended_export.forget(natives_root, _make_filepath(natives_root, model_id, gender, part_code, "mod3"), part_code)

    return export_count, fail_count, skip_count


def _write_blank_part(natives_root, model_id, gender, part_code):
    """写出空模：blank.mod3（头盔额外写 blank.evhl）"""
    filepath_mod3 = _make_filepath(natives_root, model_id, gender, part_code, "mod3")
    os.makedirs(os.path.dirname(filepath_mod3), exist_ok=True)
    blank_mod3 = _get_blank_path("blank.mod3")
    if os.path.isfile(blank_mod3):
        shutil.copy2(blank_mod3, filepath_mod3)
        print(f"[MHWI] BLANK mod3 -> {os.path.basename(filepath_mod3)}")
    else:
        raise FileNotFoundError(blank_mod3)

    if part_code == HELM_PART:
        numeric  = model_id[2:]
        evhl_name = f"{gender}_{part_code}{numeric}.evhl"
        filepath_evhl = os.path.join(os.path.dirname(filepath_mod3), evhl_name)
        blank_evhl = _get_blank_path("blank.evhl")
        if os.path.isfile(blank_evhl):
            shutil.copy2(blank_evhl, filepath_evhl)
            print(f"[MHWI] BLANK evhl -> {evhl_name}")
        else:
            raise FileNotFoundError(blank_evhl)


def _write_watermark(natives_root, dir_id, gender):
    """写入免费MOD水印特效：共享的 hikari.efx/hikari1.uvs/hikari2.tex（固定放在 f_equip 下，
    因特效内部以该相对路径引用贴图/UV），以及按装备ID重命名的 body epv3 绑定文件。
    例: pl042_0500 -> f_equip/pl042_0500/body/epv/{gender}_body042.epv3
    """
    shared_dir = os.path.join(natives_root, "nativePC", "pl", "f_equip")
    os.makedirs(shared_dir, exist_ok=True)
    for fname in ("hikari.efx", "hikari1.uvs", "hikari2.tex"):
        src = _get_watermark_path(fname)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(shared_dir, fname))
        else:
            print(f"[MHWI] WARNING: watermark asset not found: {src}")

    set_num = dir_id[2:].split('_')[0]   # "pl042_0500" -> "042"
    epv3_dir = os.path.join(natives_root, "nativePC", "pl", f"{gender}_equip", dir_id, "body", "epv")
    src_epv3 = _get_watermark_path("hikari.epv3")
    if os.path.isfile(src_epv3):
        os.makedirs(epv3_dir, exist_ok=True)
        dst_epv3 = os.path.join(epv3_dir, f"{gender}_body{set_num}.epv3")
        shutil.copy2(src_epv3, dst_epv3)
        print(f"[MHWI] WATERMARK epv3 -> {os.path.basename(dst_epv3)}")
    else:
        print(f"[MHWI] WARNING: hikari.epv3 not found at {src_epv3}")


def _write_blank_sp_part(natives_root, model_id, part_code):
    """SP 空模：仅写 blank.mod3，头盔不写 evhl"""
    filepath_mod3 = _make_sp_armor_filepath(natives_root, model_id, part_code, "mod3")
    os.makedirs(os.path.dirname(filepath_mod3), exist_ok=True)
    blank_mod3 = _get_blank_path("blank.mod3")
    if os.path.isfile(blank_mod3):
        shutil.copy2(blank_mod3, filepath_mod3)
        print(f"[MHWI] BLANK mod3 -> {os.path.basename(filepath_mod3)}")
    else:
        raise FileNotFoundError(blank_mod3)


def _export_sp(context, armor_entry, natives_root):
    """SP 整套幻化导出（固定性别，含独立头部和头发），返回 (export_count, fail_count, skip_count)"""
    scene     = context.scene
    settings  = scene.mhw_suite_settings
    model_id  = armor_entry["id"]
    face_id   = armor_entry["face_id"]
    hair_id   = armor_entry["hair_id"]
    mask_str  = armor_entry.get("mask", "11111")
    mask      = [c == '1' for c in mask_str.ljust(5, '0')]

    export_count = fail_count = skip_count = 0

    # ── 五件护甲部位 ──
    for part_code, part_name, mask_idx in MHWI_PARTS:
        if not mask[mask_idx]:
            continue

        if part_code == "body" and settings.mhwi_watermark_before_export:
            _write_watermark(natives_root, model_id[2:], _get_sp_gender(model_id))

        if get_blank(scene, model_id, part_code):
            _write_blank_sp_part(natives_root, model_id, part_code)
            extended_export.forget(natives_root, _make_sp_armor_filepath(natives_root, model_id, part_code, "mod3"), part_code)
            export_count += 1
            continue

        done = _export_extended(context, natives_root, model_id, part_code, 
                                _make_sp_armor_filepath(natives_root, model_id, part_code, "mod3"))
        if done is not None:
            export_count += done[0]
            fail_count += done[1]
            continue

        is_helm    = (part_code == HELM_PART)
        file_types = HELM_FILE_TYPES if is_helm else REGULAR_FILE_TYPES

        before, wrote_model = fail_count, False
        for ft in file_types:
            col   = get_binding(scene, model_id, part_code, ft)
            label = f"SP/{T(part_name)}/{ft.upper()}"

            if not col:
                skip_count += 1
                continue
            if col not in bpy.data.collections:
                print(f"[MHWI] SKIP {label}: collection '{col}' not found")
                skip_count += 1
                continue

            filepath = _make_sp_armor_filepath(natives_root, model_id, part_code, ft)
            try:
                print(f"[MHWI] {label}: {col} -> {os.path.basename(filepath)}")
                if ft == "ctc":
                    _do_export_ctc(filepath, col, get_export_ccl(scene, model_id, part_code))
                else:
                    _EXPORT_FUNCS[ft](filepath, col)
                wrote_model |= ft == "mod3"
                export_count += 1
            except Exception as err:
                print(f"[MHWI] FAILED {label}: {err}")
                fail_count += 1
        if wrote_model and before == fail_count:
            extended_export.forget(natives_root, _make_sp_armor_filepath(natives_root, model_id, part_code, "mod3"), part_code)

    # ── 独立头部 ──
    for ft in SP_FACE_FILE_TYPES:
        col   = get_binding(scene, face_id, "face", ft)
        label = f"SP/头部/{ft.upper()}"

        if not col:
            skip_count += 1
            continue
        if col not in bpy.data.collections:
            print(f"[MHWI] SKIP {label}: collection '{col}' not found")
            skip_count += 1
            continue

        filepath = _make_sp_face_filepath(natives_root, face_id, ft)
        try:
            print(f"[MHWI] {label}: {col} -> {os.path.basename(filepath)}")
            _EXPORT_FUNCS[ft](filepath, col)
            export_count += 1
        except Exception as err:
            print(f"[MHWI] FAILED {label}: {err}")
            fail_count += 1

    # ── 独立头发 ──
    for ft in SP_HAIR_FILE_TYPES:
        col   = get_binding(scene, hair_id, "hair", ft)
        label = f"SP/头发/{ft.upper()}"

        if not col:
            skip_count += 1
            continue
        if col not in bpy.data.collections:
            print(f"[MHWI] SKIP {label}: collection '{col}' not found")
            skip_count += 1
            continue

        filepath = _make_sp_hair_filepath(natives_root, hair_id, ft)
        try:
            print(f"[MHWI] {label}: {col} -> {os.path.basename(filepath)}")
            if ft == "ctc":
                _do_export_ctc(filepath, col, get_export_ccl(scene, hair_id, "hair"))
            else:
                _EXPORT_FUNCS[ft](filepath, col)
            export_count += 1
        except Exception as err:
            print(f"[MHWI] FAILED {label}: {err}")
            fail_count += 1

    return export_count, fail_count, skip_count


def _export_weapon(context, weapon_type, entry, natives_root):
    """导出单件武器（主模型 + 副部位，如盾/刀鞘/右手剑），返回 (export_count, fail_count, skip_count)"""
    scene      = context.scene
    main_code  = entry["id"]

    export_count = fail_count = skip_count = 0

    for part_code, part_name, model_code in get_weapon_parts(weapon_type, entry):
        for ft in WEAPON_FILE_TYPES:
            col   = get_weapon_binding(scene, weapon_type, main_code, part_code, ft)
            label = f"武器/{part_name}/{ft.upper()}"

            if not col:
                skip_count += 1
                continue
            if col not in bpy.data.collections:
                print(f"[MHWI] SKIP {label}: collection '{col}' not found")
                skip_count += 1
                continue

            filepath = make_weapon_filepath(natives_root, weapon_type, main_code, model_code, ft)
            try:
                print(f"[MHWI] {label}: {col} -> {os.path.basename(filepath)}")
                _EXPORT_FUNCS[ft](filepath, col)
                export_count += 1
            except Exception as err:
                print(f"[MHWI] FAILED {label}: {err}")
                fail_count += 1

    return export_count, fail_count, skip_count


# ── Operator ──────────────────────────────────────────────────────

class MHWI_OT_BatchExport(bpy.types.Operator):
    bl_idname = "mhwi.batch_export"
    bl_label  = "MHWI Batch Export"
    bl_options = {'REGISTER'}

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.batch_export.batch_export_desc")

    def _cleanup_mesh_collections(self, context, scene, settings):
        """Run RE Mesh cleanup on all bound mod3 collections; silently skip if RE Mesh Editor unavailable."""
        if not re_mesh_op_available('delete_loose'):
            return

        rank = settings.mhwi_rank_tab
        if rank == 'HR':
            model_id = settings.mhwi_selected_hr_armor
        elif rank == 'MR':
            model_id = settings.mhwi_selected_mr_armor
        else:
            model_id = settings.mhwi_selected_sp_armor

        if not model_id or model_id == 'NONE':
            return

        seen = set()
        mesh_collections = []
        for part_code, _, _ in MHWI_PARTS:
            col_name = get_binding(scene, model_id, part_code, "mod3")
            if col_name and col_name not in seen:
                col = bpy.data.collections.get(col_name)
                if col:
                    mesh_collections.append(col)
                    seen.add(col_name)

        if not mesh_collections:
            return

        # MHW Model Editor refuses a mod3 with more than 8 influences per vertex
        # (blender_mod3.MAX_WEIGHTS_PER_VERT).  This used to trim to 12 -- the
        # MHWS number -- so vertices with 9-12 survived the cleanup and the whole
        # file was refused at export.  One source for the limit: export_autofix.
        limit = export_autofix.max_influences('MHWI')

        if context.view_layer.objects.active is not None and context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        prev_active = context.view_layer.objects.active
        prev_selected = list(context.selected_objects)
        in_layer = context.view_layer.objects
        bpy.ops.object.select_all(action='DESELECT')
        try:
            for col in mesh_collections:
                # An object in a collection excluded from the view layer cannot
                # be made active; assigning it raised and aborted the export.
                for obj in [o for o in col.objects if o.type == 'MESH' and o.name in in_layer]:
                    in_layer.active = obj
                    obj.select_set(True)
                    try: call_re_mesh_op('delete_loose')
                    except Exception: pass
                    try: call_re_mesh_op('solve_repeated_uvs')
                    except Exception: pass
                    try: call_re_mesh_op('remove_zero_weight_vertex_groups')
                    except Exception: pass
                    try:
                        call_re_mesh_op('limit_total_normalize', maxWeights=str(limit))
                    except Exception:
                        try:
                            bpy.ops.object.vertex_group_limit_total(limit=limit)
                            bpy.ops.object.vertex_group_normalize_all(lock_active=False)
                        except Exception:
                            pass
                    obj.select_set(False)
        finally:
            for o in prev_selected:
                try:
                    o.select_set(True)
                except (ReferenceError, RuntimeError):
                    pass
            try:
                in_layer.active = prev_active
            except (ReferenceError, RuntimeError):
                pass

    def _collect_target_cols(self, scene, model_id, rank, settings):
        """收集所有已绑定的唯一 mod3 和 mrl3 集合，供防石化注入使用。"""
        seen_mod3, seen_mrl3 = set(), set()
        mod3_cols, mrl3_cols = [], []

        for part_code, _, _ in MHWI_PARTS:
            for ft, seen, col_list in (
                ("mod3", seen_mod3, mod3_cols),
                ("mrl3", seen_mrl3, mrl3_cols),
            ):
                name = get_binding(scene, model_id, part_code, ft)
                if name and name not in seen:
                    col = bpy.data.collections.get(name)
                    if col:
                        col_list.append(col)
                        seen.add(name)

        if rank == 'SP':
            data = _load_armor_sets(settings.mhwi_armor_sets_file)
            armor_entry = get_armor_entry(data, model_id) if data else None
            if armor_entry:
                for extra_id, part in (
                    (armor_entry.get("face_id"), "face"),
                    (armor_entry.get("hair_id"), "hair"),
                ):
                    if not extra_id:
                        continue
                    for ft, seen, col_list in (
                        ("mod3", seen_mod3, mod3_cols),
                        ("mrl3", seen_mrl3, mrl3_cols),
                    ):
                        name = get_binding(scene, extra_id, part, ft)
                        if name and name not in seen:
                            col = bpy.data.collections.get(name)
                            if col:
                                col_list.append(col)
                                seen.add(name)

        return mod3_cols, mrl3_cols

    def _inject_confuse(self, context, scene, settings):
        """导出前将混淆网格（mod3）和混淆材质（mrl3）注入所有绑定集合。
        返回 (injected, temp_collections)，供导出后通过 _cleanup_confuse 清理。
        """
        confuse_mod3 = _get_confuse_path("confuse.mod3")
        confuse_mrl3 = _get_confuse_path("confuse.mrl3")
        if not os.path.isfile(confuse_mod3) or not os.path.isfile(confuse_mrl3):
            print("[MHWI] 防石化: 混淆文件缺失，跳过")
            return [], []

        rank = settings.mhwi_rank_tab
        if rank == 'HR':
            model_id = settings.mhwi_selected_hr_armor
        elif rank == 'MR':
            model_id = settings.mhwi_selected_mr_armor
        else:
            model_id = settings.mhwi_selected_sp_armor

        if not model_id or model_id == 'NONE':
            return [], []

        mod3_cols, mrl3_cols = self._collect_target_cols(scene, model_id, rank, settings)
        injected = []
        temp_collections = []

        # ── mod3 注入 ──
        if mod3_cols:
            importMHWMod3File = _find_func_in_modules("importMHWMod3File")
            if importMHWMod3File:
                options = {
                    "clearScene": False, "loadMaterials": False, "loadMrl3Data": False,
                    "loadUnusedTextures": False, "loadUnusedProps": False,
                    "useBackfaceCulling": False, "reloadCachedTextures": False,
                    "mrl3Path": "", "ArmatureDisplayType": "OCTAHEDRAL", "BonesDisplaySize": 5,
                    "createCollections": True, "importArmatureOnly": False,
                    "importAllLODs": False, "importBoundingBoxes": False,
                    "loadPhysics": False, "addNestedCollections": False,
                }
                try:
                    before = set(bpy.data.collections.keys())
                    ok = importMHWMod3File(confuse_mod3, options)
                    created = set(bpy.data.collections.keys()) - before
                    # Only a collection this import created.  importMHWMod3File
                    # returns False without raising when readMod3File fails, and
                    # then never updates lastImportCollection -- whose stale value
                    # is usually the armour the user imported to edit, i.e. a bound
                    # target.  Its meshes were copied into every target (doubled
                    # geometry in the export) and _cleanup_confuse then deleted the
                    # user's own collection and everything in it.
                    src_col_name = context.scene.mhw_mod3_toolpanel.lastImportCollection
                    src_col = (bpy.data.collections.get(src_col_name)
                               if ok is not False and src_col_name in created else None)
                    if src_col is None and created:
                        # Still clean up whatever a partial import left behind.
                        temp_collections.extend(bpy.data.collections[n] for n in created)
                    if src_col:
                        temp_collections.append(src_col)
                        confuse_meshes = [o for o in src_col.all_objects if o.type == 'MESH']
                        for target_col in mod3_cols:
                            arm = next((o for o in target_col.objects if o.type == 'ARMATURE'), None)
                            for src in confuse_meshes:
                                new_obj = src.copy()
                                target_col.objects.link(new_obj)
                                new_obj.parent = arm
                                if arm:
                                    for mod in new_obj.modifiers:
                                        if mod.type == 'ARMATURE':
                                            mod.object = arm
                                injected.append((new_obj, target_col))
                except Exception as e:
                    print(f"[MHWI] 防石化 mod3 注入失败: {e}")

        # ── mrl3 注入 ──
        if mrl3_cols:
            importMHWMrl3File = _find_func_in_modules("importMHWMrl3File")
            if importMHWMrl3File:
                temp_mrl3_col = bpy.data.collections.new("__mhwi_cfz_mrl3__")
                bpy.context.scene.collection.children.link(temp_mrl3_col)
                temp_collections.append(temp_mrl3_col)
                try:
                    importMHWMrl3File(confuse_mrl3, {
                        "parentCollection": temp_mrl3_col,
                        "mod3MatHashDict": {},
                    })
                    confuse_mats = [
                        o for o in temp_mrl3_col.all_objects
                        if o.type == 'EMPTY' and o.get("~TYPE") == "MHW_MRL3_MATERIAL"
                    ]
                    for target_col in mrl3_cols:
                        for src in confuse_mats:
                            new_obj = src.copy()
                            target_col.objects.link(new_obj)
                            injected.append((new_obj, target_col))
                except Exception as e:
                    print(f"[MHWI] 防石化 mrl3 注入失败: {e}")

        return injected, temp_collections

    def _execute_weapon(self, context, scene, settings, natives_root):
        weapon_type = settings.mhwi_weapon_type_tab
        weapon_id   = get_selected_weapon(scene, weapon_type)

        if not weapon_id or weapon_id == 'NONE':
            self.report({'ERROR'}, T("mhwi.batch_export.select_weapon_first"))
            return {'CANCELLED'}

        data  = _load_weapon_sets_json(settings.mhwi_weapon_sets_file)
        entry = get_weapon_entry(data, weapon_type, weapon_id)
        if not entry:
            self.report({'ERROR'}, T("mhwi.batch_export.weapon_not_found").format(id=weapon_id))
            return {'CANCELLED'}

        total_export, total_fail, total_skip = _export_weapon(context, weapon_type, entry, natives_root)

        if total_fail > 0:
            self.report({'WARNING'},
                T("core.export_prep.export_done_with_fail").format(
                    export=total_export, fail=total_fail, skip=total_skip))
        else:
            self.report({'INFO'},
                T("core.export_prep.export_done").format(export=total_export, skip=total_skip))
        return {'FINISHED'}

    def execute(self, context):
        show_console = console_export.get_preferences(context).show_console_on_batch_export
        with console_export.kept_open_for_export(show_console):
            return self._execute(context)

    def _execute(self, context):
        scene    = context.scene
        settings = scene.mhw_suite_settings

        if not op_available('mhw_mod3', 'export_mhw_mod3'):
            self.report({'ERROR'}, T("mhwi.batch_import.model_editor_missing"))
            return {'CANCELLED'}

        natives_root = scene.get(PROFILE.natives.root_key, "")
        if not natives_root or not os.path.isdir(natives_root):
            self.report({'ERROR'}, T("mhwi.batch_import.set_mod_root_first"))
            return {'CANCELLED'}

        if settings.mhwi_export_mode == 'WEAPON':
            return self._execute_weapon(context, scene, settings, natives_root)

        rank = settings.mhwi_rank_tab
        if rank == 'HR':
            model_id = settings.mhwi_selected_hr_armor
        elif rank == 'MR':
            model_id = settings.mhwi_selected_mr_armor
        else:
            model_id = settings.mhwi_selected_sp_armor

        if not model_id or model_id == 'NONE':
            self.report({'ERROR'}, T("core.export_prep.select_armor_first"))
            return {'CANCELLED'}

        data        = _load_armor_sets(settings.mhwi_armor_sets_file)
        armor_entry = get_armor_entry(data, model_id)
        if not armor_entry:
            self.report({'ERROR'}, T("mhwi.batch_export.armor_not_found").format(id=model_id))
            return {'CANCELLED'}

        if settings.mhwi_cleanup_before_export:
            self._cleanup_mesh_collections(context, scene, settings)

        injected = []
        temp_collections = []
        if settings.mhwi_confuse_before_export:
            injected, temp_collections = self._inject_confuse(context, scene, settings)

        extended_export.begin()
        try:
            total_export = total_fail = total_skip = 0
            with shapekey_export.session(context, 'MHWI', export_mod3_collections(scene, armor_entry)):
                if rank == 'SP':
                    total_export, total_fail, total_skip = _export_sp(context, armor_entry, natives_root)
                else:
                    genders = _resolve_genders(settings.mhwi_gender)
                    for gender in genders:
                        e, f, s = _export_gender(context, settings, armor_entry, gender, natives_root)
                        total_export += e
                        total_fail   += f
                        total_skip   += s
        finally:
            if injected or temp_collections:
                _cleanup_confuse(injected, temp_collections)

        export_filter.note_failures(total_fail)
        for line in extended_export.notes:
            self.report({'WARNING'} if total_fail else {'INFO'}, line)
        if total_fail > 0:
            self.report({'WARNING'},
                T("core.export_prep.export_done_with_fail").format(
                    export=total_export, fail=total_fail, skip=total_skip))
        else:
            self.report({'INFO'},
                T("core.export_prep.export_done").format(export=total_export, skip=total_skip))
        return {'CANCELLED'} if total_fail else {'FINISHED'}


def _resolve_genders(gender_setting):
    if gender_setting == 'F':
        return ['f']
    if gender_setting == 'M':
        return ['m']
    return ['f', 'm']  # 'BOTH'


def _mhwi_mod_root(picked):
    """The folder that *contains* ``nativePC``, from whatever folder was picked.

    Every MHWI path is built as ``<root>/nativePC/pl/...``.  Only a pick of
    ``nativePC`` itself used to be stepped up from; picking ``nativePC/pl`` (or
    deeper) stored that, and every export then wrote a doubled
    ``.../nativePC/pl/nativePC/pl/...`` tree the game never reads.  The RE games'
    core/mod_root.py applies the same walk-up for ``natives``.
    """
    path = os.path.abspath(picked).rstrip("/\\")
    cur = path
    for _ in range(5):
        if os.path.basename(cur).lower() == "nativepc":
            return os.path.dirname(cur)
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return path


class MHWI_OT_SetNativesRoot(bpy.types.Operator):
    bl_idname = "mhwi.set_natives_root"
    bl_label  = "Set Mod Root"
    bl_options = {'REGISTER'}

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.batch_export.set_natives_root_desc")

    directory: bpy.props.StringProperty(subtype='DIR_PATH')

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        context.scene[PROFILE.natives.root_key] = _mhwi_mod_root(self.directory)
        path = context.scene[PROFILE.natives.root_key]
        self.report({'INFO'}, f"MHWI Mod root: {path}")
        return {'FINISHED'}


classes = [
    MHWI_OT_BatchExport,
    MHWI_OT_SetNativesRoot,
]

def register():
    for cls in classes:
        bpy.utils.register_class(cls)

def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
