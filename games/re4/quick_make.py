"""快速制作（RE4）：MMD / VRChat / 终末地模型转 RE4 角色（Leon / Ashley / Ada）替换。

共用步骤在 ``core/quick_make.py``；这里是 RE4 的 profile 和与荒野不同的几步
（docs/re4_quick_make_plan.md §8，P0 实测）：

- 参考骨架按工作区选的角色导入；删掉从 10 号头部件并进来的 ``FacialDef_Face`` /
  ``FacialDef_Neck`` 两棵子树（三个角色的骨架文件都没有面部骨，表情走 SKS 形态键）。
  武器挂点骨（``Wep_chain_01``、``KnifeSheath_chain_00``、``R_Thigh_Twist_s``、
  ``Wep_Hip_s``）留着。
- 对齐后：Shin 放进髋踝竖直面（RE4 没有 Knee 骨，前向偏移不截）；落在肢体轴上的辅助骨
  （扭转骨、``Help_Elbow_s``、``Help_Knee_s``）按参考骨架上量出的比例 t 重新摆。
  t 在导入时从参考骨架现量，三个角色各用各的。
- 锁骨：静置斜度对齐所选角色原版（Leon −13.7°，Ashley −5.3°，Ada −10.0°）。终末地
  套这条正好等于荒野的"抬 12°"。
- 权重：肢体骨的权重按顶点在该段上的位置分给扭转链（jcns 驱动它们，原版身体 jcns 按
  骨名生效，所以骨名保留、不写 jcns）。来源自己带扭转权重的段不动。
- 身体高度齐肩不动：游戏按骨架文件的腿长放大 Hip（§8.7）。
"""

import json
import math

import bpy

from ...core.i18n import T
from ...core.stable_enum import stable_enum
from ...core import quick_make as qm
from ...core.liltoon.ops import LilToonSource, source_paths
from ...core.unity.import_ops import UnityMeshToggle
from ...core import twist_chain

#: 参考骨架上要整棵删掉的子树根（面部骨，来自头部件）
_STRIP_SUBTREES = ("FacialDef_Face", "FacialDef_Neck")
#: 导入时量下的数据（参考骨架上）
_KEY_HELPERS = "mt_quick_re4_helpers"
_KEY_CLAVICLE = "mt_quick_re4_clavicle"
#: 参考骨架是哪个角色的：导出按它选方案，转换后再改工作区里的角色不影响
_KEY_CHARACTER = "mt_quick_re4_character"

_CHARACTERS = (("leon", "Leon", ""), ("ashley", "Ashley", ""), ("ada", "Ada", ""))

#: 来源预设 -> 跨游戏移植的源游戏代码（网格本身是对的，只换骨骼约定）
_PORT_SOURCES = {"mhws.json": "MHWS", "re9.json": "RE9", "oni.json": "ONI",
                 "dmc5.json": "DMC5", "mhwr.json": "MHRS"}
_RE4_SOURCE = "re4.json"

#: 锁骨斜度差小于这个值（度）就不动
_CLAVICLE_TOL = 0.5


def routed_message(preset):
    if preset in _PORT_SOURCES:
        return T("mhws.quick.route_port").format(
            game=_PORT_SOURCES[preset], button=T("ui.main_panel.btn_port_mesh_cross_game"))
    if preset == _RE4_SOURCE:
        return T("re4.quick.route_re4")
    return None


def _character(context):
    ws = getattr(context.scene, "re4_quick_ws", None)
    return getattr(ws, "character", "leon") or "leon"


def _ref_skeleton(context):
    return 're4', f"{_character(context)}.fbx"


def _target_preset(ref=None):
    return qm.detect_target_preset('RE4', ref)


def _mapper():
    from ...core.bone_mapper import BoneMapManager
    m = BoneMapManager()
    y = _target_preset()
    return m if y and m.load_preset(y, is_import_x=False) else None


def _main(mapper, key):
    mains = ((mapper.mapping_data or {}).get(key) or {}).get("main") or ()
    return mains[0] if mains else None


def _rig(arm):
    mw = arm.matrix_world
    return {"positions": {b.name: tuple(mw @ b.head_local) for b in arm.data.bones},
            "parents": {b.name: (b.parent.name if b.parent else None) for b in arm.data.bones}}


def _segments(mapper):
    """[(段标签, 段首骨, 段尾骨, role)]，端点骨名取自 re4 预设。"""
    out = []
    for seg, head_key, tail_key in twist_chain.SEGMENTS:
        for s in ("L", "R"):
            h, t = _main(mapper, head_key.format(s=s)), _main(mapper, tail_key.format(s=s))
            if h and t:
                out.append((f"{seg}_{s}", h, t, twist_chain.SEGMENT_ROLE[seg]))
    return out


def _clavicle_slope(arm, mapper):
    """锁骨头 -> 上臂头 相对水平面的斜度（度，向上为正），两侧平均；量不出时 None。"""
    mw = arm.matrix_world
    vals = []
    for s in ("L", "R"):
        c, u = _main(mapper, f"clavicle_{s}"), _main(mapper, f"upperarm_{s}")
        bc, bu = arm.data.bones.get(c or ""), arm.data.bones.get(u or "")
        if bc is None or bu is None:
            continue
        d = (mw @ bu.head_local) - (mw @ bc.head_local)
        vals.append(math.degrees(math.atan2(d.z, math.hypot(d.x, d.y))))
    return sum(vals) / len(vals) if vals else None


def _strip_ref(arm):
    """删面部子树；量下辅助骨在肢体轴上的比例与锁骨斜度，存在骨架上。返回删掉的骨数。"""
    ctx = bpy.context
    qm.select_only(ctx, (arm,), arm)
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = arm.data.edit_bones
    kill = []
    for root in _STRIP_SUBTREES:
        eb = ebs.get(root)
        if eb is not None:
            kill.append(eb.name)
            kill.extend(c.name for c in eb.children_recursive)
    for n in kill:
        ebs.remove(ebs[n])
    bpy.ops.object.mode_set(mode='OBJECT')
    arm[_KEY_CHARACTER] = _character(ctx)

    mapper = _mapper()
    if mapper is not None:
        rig = _rig(arm)
        helpers = {}
        for _label, h, t, _role in _segments(mapper):
            for name, frac in twist_chain.chain_for_segment(
                    rig["positions"], rig["parents"], h, t, name_filter=None):
                helpers.setdefault(name, [h, t, round(frac, 4)])
        arm[_KEY_HELPERS] = json.dumps(helpers, sort_keys=True)
        slope = _clavicle_slope(arm, mapper)
        if slope is not None:
            arm[_KEY_CLAVICLE] = slope
    return len(kill)


# ── 对齐后：膝与辅助骨 ─────────────────────────────────────────────────────────

def _move_head_keep_direction(eb, new_head):
    length = (eb.tail - eb.head).length
    if length == 0:
        eb.head = new_head
        return
    direction = (eb.tail - eb.head).normalized()
    eb.head = new_head
    eb.tail = eb.head + direction * length


def _move_with_descendants(eb, new_head):
    delta = new_head - eb.head
    for b in [eb] + list(eb.children_recursive):
        b.head = b.head + delta
        b.tail = b.tail + delta


def place_knees(ebs, mapper):
    """Shin 头去掉相对髋踝连线的侧向分量（伸直时侧向偏移变成膝内曲）。返回移动的 {骨: 毫米}。"""
    from mathutils import Vector
    moved = {}
    for s in ("L", "R"):
        thigh = ebs.get(_main(mapper, f"thigh_{s}") or "")
        shin = ebs.get(_main(mapper, f"shin_{s}") or "")
        foot = ebs.get(_main(mapper, f"foot_{s}") or "")
        if None in (thigh, shin, foot):
            continue
        axis = (foot.head - thigh.head).cross(Vector((0.0, -1.0, 0.0)))
        if axis.length < 1e-6:
            continue
        lateral = axis.normalized()
        off = (shin.head - thigh.head).dot(lateral)
        if abs(off) < 1e-5:
            continue
        _move_head_keep_direction(shin, shin.head - lateral * off)
        moved[shin.name] = off * 1000.0
    return moved


def place_helpers(ebs, helpers):
    """落在肢体轴上的辅助骨按导入时量下的比例放回段上。返回放了的骨数。"""
    n = 0
    for name, (h, t, frac) in sorted(helpers.items()):
        eb, bh, bt = ebs.get(name), ebs.get(h), ebs.get(t)
        if None in (eb, bh, bt):
            continue
        _move_with_descendants(eb, bh.head + (bt.head - bh.head) * frac)
        n += 1
    return n


def _post_align(context, ref):
    mapper = _mapper()
    if mapper is None:
        return
    try:
        helpers = json.loads(ref.get(_KEY_HELPERS, "{}"))
    except (TypeError, ValueError):
        helpers = {}
    qm.select_only(context, (ref,), ref)
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = ref.data.edit_bones
    place_knees(ebs, mapper)
    place_helpers(ebs, helpers)
    bpy.ops.object.mode_set(mode='OBJECT')


# ── 锁骨 ──────────────────────────────────────────────────────────────────────

def _clavicle_raise(preset, context, src, ref):
    target = ref.get(_KEY_CLAVICLE)
    mapper = _mapper()
    if target is None or mapper is None:
        return None
    current = _clavicle_slope(ref, mapper)
    if current is None:
        return None
    deg = float(target) - current
    return round(deg, 2) if abs(deg) >= _CLAVICLE_TOL else None


# ── 扭转骨权重 ────────────────────────────────────────────────────────────────

def _chain_with_endpoint(chain, seg_bone, role):
    """段骨自己承担的端点补进链：inherit 在 t=0（前臂 / 小腿不自转），cancel 在 t=1
    （上臂 / 大腿全滚）。子关节骨不作端点：它还会弯，权重给它会让段跟着踝 / 腕弯。"""
    pts = list(chain)
    t_end = 0.0 if role == "inherit" else 1.0
    if not any(abs(t - t_end) < twist_chain.SAME_T for _n, t in pts):
        pts.append((seg_bone, t_end))
    pts.sort(key=lambda r: r[1])
    return pts


def _split(pts, t):
    """t 处的权重怎么分：[(骨, 系数)]，系数和为 1。链外钳到端点。"""
    if t <= pts[0][1]:
        return [(pts[0][0], 1.0)]
    if t >= pts[-1][1]:
        return [(pts[-1][0], 1.0)]
    for (na, ta), (nb, tb) in zip(pts, pts[1:]):
        if ta <= t <= tb:
            a = (t - ta) / (tb - ta) if tb > ta else 0.0
            return [(na, 1.0 - a), (nb, a)]
    return [(pts[-1][0], 1.0)]


def distribute_twist_weights(ref, meshes):
    """肢体骨的权重按顶点在段上的位置分给扭转链。返回 {段: 改动的顶点数}。

    分配是"区间 + 线性"：扭转骨的滚转系数是 t 的线性函数（twist_chain 模块文档），
    所以顶点落在哪两根之间就按距离分给这两根。网格里该段已有扭转权重（来源自带）的
    不动，免得加倍。"""
    mapper = _mapper()
    if mapper is None:
        return {}
    rig = _rig(ref)
    pos = rig["positions"]
    report = {}
    for label, h, t, role in _segments(mapper):
        chain = twist_chain.chain_for_segment(pos, rig["parents"], h, t)
        if not chain:
            continue
        pts = _chain_with_endpoint(chain, h, role)
        names = {n for n, _t in pts} - {h}
        ph, pt = pos[h], pos[t]
        cache = {}
        changed = 0
        for m in meshes:
            vg_seg = m.vertex_groups.get(h)
            if vg_seg is None:
                continue
            existing = {m.vertex_groups[n].index for n in names if n in m.vertex_groups}
            idx = vg_seg.index
            if existing and any(g.group in existing and g.weight > 0
                                for v in m.data.vertices for g in v.groups):
                continue
            groups = {}

            def group(n, m=m, groups=groups):
                if n not in groups:
                    groups[n] = m.vertex_groups.get(n) or m.vertex_groups.new(name=n)
                return groups[n]
            mw = m.matrix_world
            for v in m.data.vertices:
                w = next((g.weight for g in v.groups if g.group == idx), 0.0)
                if w <= 0.0:
                    continue
                tv, _perp = twist_chain.normalized_position(tuple(mw @ v.co), ph, pt)
                key = round(min(1.0, max(0.0, tv)), 2)
                rows = cache.get(key)
                if rows is None:
                    rows = cache[key] = _split(pts, key)
                own = 0.0
                for bone, f in rows:
                    if bone == h:
                        own += f
                    elif f > 0.0:
                        group(bone).add([v.index], w * f, 'ADD')
                if own > 0.0:
                    vg_seg.add([v.index], w * own, 'REPLACE')
                else:
                    vg_seg.remove([v.index])
                changed += 1
        if changed:
            report[label] = changed
    return report


def _aux(context, ref):
    from ...core import pose_bake
    distribute_twist_weights(ref, pose_bake.attached_meshes(ref))


PROFILE = qm.QuickProfile(
    game_code='RE4',
    ws_attr="re4_quick_ws",
    ref_skeleton=_ref_skeleton,
    ref_arm_bones=("L_UpperArm", "R_UpperArm", "L_Forearm", "R_Forearm", "L_Hand", "R_Hand"),
    strip_ref=_strip_ref,
    target_preset=_target_preset,
    route=routed_message,
    post_align=_post_align,
    aux=_aux,
    clavicle_raise=_clavicle_raise,
    material_dir="re4",
    generic_preset="standard",
    # RE4 没有 skin 预制材质：皮肤落到 standard
    material_keywords=(
        ("hair", ("hair", "髪", "髮", "头发", "頭髪", "bang", "ahoge", "ponytail")),
    ),
    gen_settings_attr="re4_mdf_generator",
    zip_prefix="RE4R",
    keys={
        "mhws.operators.no_wilds_preset_detected": "re4.quick.no_preset_detected",
        "mhws.quick.convert_done": "re4.quick.convert_done",
        "mhws.quick.convert_first": "re4.quick.convert_first",
        "mhws.quick.no_pair": "re4.quick.no_pair",
        "mhws.quick.unit_mesh": "re4.quick.unit_mesh",
        "mhws.quick.unit_chain": "re4.quick.unit_chain",
        "mhws.quick.opt_optimize": "re4.quick.opt_optimize",
        "mhws.quick.opt_rebind": "re4.quick.opt_rebind",
        "mhws.quick.ref_pending": "re4.quick.ref_pending",
        "mhws.quick.unmatched_groups": "re4.quick.unmatched_groups",
        "mhws.quick.ws_root_unset": "re4.quick.ws_root_unset",
        "mhws.quick.material_mode_hint_auto": "re4.quick.material_mode_hint_auto",
    },
)


# ── Mod 工作区 ────────────────────────────────────────────────────────────────
# 与荒野相同：一次填好，存在场景里，设定时同时写进批量导出 / 生成器各自的设置。
# 没有装备与部位：整个模型放进所选角色方案的身体组（不拆头，表情走 SKS）。

#: 角色 -> 导出方案（assets/export_schemes/re4/）
_SCHEMES = {"leon": "re4_leon.json", "ashley": "re4_ashley.json", "ada": "re4_ada.json"}
#: 假头法附加子 mod 的文件夹 / name 后缀
FAKEBONE_SUFFIX = " - FakeBone"


class RE4QuickWorkspace(bpy.types.PropertyGroup):
    #: MMD and VRChat fast paths not opened for RE4 yet: greyed out, like RE6 in the game picker
    LOCKED_KINDS = frozenset({'MMD', 'VRCHAT'})
    source_kind: bpy.props.EnumProperty(items=qm.SOURCE_KINDS, default='OTHER', update=qm.source_kind_changed)
    source_preset: stable_enum("source_preset", qm.source_items)
    character: bpy.props.EnumProperty(items=_CHARACTERS, default="leon")
    mods_dir: bpy.props.StringProperty(subtype='DIR_PATH', update=qm.mods_dir_changed)
    mod_name: bpy.props.StringProperty()
    author: bpy.props.StringProperty()
    version: bpy.props.StringProperty(default="v1.0.0")
    description: bpy.props.StringProperty()
    material_mode: bpy.props.EnumProperty(
        items=(('STANDARD', "Generic", ""), ('AUTO', "By Name", ""), ('LILTOON', "lilToon", "")),
        default='STANDARD')
    liltoon_sources: bpy.props.CollectionProperty(type=LilToonSource)
    liltoon_prefab: bpy.props.StringProperty(subtype='FILE_PATH')
    mmd_pmx: bpy.props.StringProperty(subtype='FILE_PATH')
    unity_outfits: bpy.props.CollectionProperty(type=LilToonSource)
    unity_meshes: bpy.props.CollectionProperty(type=UnityMeshToggle)
    unity_cull_chains: bpy.props.BoolProperty(default=True)
    toon: bpy.props.BoolProperty(default=False)
    bind_physics: bpy.props.BoolProperty(default=True)
    use_blank: bpy.props.BoolProperty(default=True)
    fakebone_addon: bpy.props.BoolProperty(default=False)
    write_modinfo: bpy.props.BoolProperty(default=True)
    make_zip: bpy.props.BoolProperty(default=False)


mod_folder = qm.mod_folder
texture_base = qm.texture_base


def ref_character(context, ref=None):
    """转换时用的角色（参考骨架上记着）；还没转换时取工作区里选的。"""
    if ref is not None and ref.get(_KEY_CHARACTER) in _SCHEMES:
        return ref[_KEY_CHARACTER]
    return _character(context)


def scheme_file(context, ref=None):
    return _SCHEMES[ref_character(context, ref)]


def fakebone_folder(ws):
    root = mod_folder(ws)
    return root + FAKEBONE_SUFFIX if root else ""


def fakebone_name(ws):
    return ws.mod_name.strip() + FAKEBONE_SUFFIX


def _draw_character(layout, context):
    ws = context.scene.re4_quick_ws
    row = layout.row(align=True)
    row.label(text=T("re4.quick.character"))
    for cid, label, _d in _CHARACTERS:
        row.prop_enum(ws, "character", cid, text=label)


def workspace_missing(context):
    """没填的必填项的文案键；全齐时空列表。"""
    ws = context.scene.re4_quick_ws
    out = []
    if not ws.mods_dir.strip():
        out.append("mhws.quick.ws_need_mods_dir")
    if not ws.mod_name.strip():
        out.append("mhws.quick.ws_need_name")
    return out


def apply_workspace(context):
    """把工作区写进批量导出与生成器的设置；建好 mod 文件夹。返回 Mod Root。"""
    import os
    from .profile import PROFILE as GAME
    from ...core import mod_root
    scene = context.scene
    ws = scene.re4_quick_ws
    root = mod_folder(ws)
    if not root:
        return ""
    os.makedirs(root, exist_ok=True)
    mod_root.clear_cache()
    scene[GAME.natives.root_key] = root
    scene.re4_mdf_generator.texture_base_path = texture_base(ws)
    scene.mhw_suite_settings.re4_use_blank_export = ws.use_blank
    return root


def draw_workspace(layout, context, make_mod=False):
    ws = context.scene.re4_quick_ws
    src, ref = qm.find_pair(context)
    qm.draw_source_box(layout, context, ws, PROFILE, make_mod)
    # 角色决定参考骨架与导出方案：转换之后以参考骨架上记的为准
    box = layout.box()
    col = box.column()
    converted = ref is not None and ref.get(_KEY_CHARACTER) in _SCHEMES
    col.enabled = not converted
    _draw_character(col, context)
    if converted:
        hint = box.row()
        hint.active = False
        hint.label(text=T("re4.quick.character_locked"))
    qm.draw_mod_box(layout, ws, PROFILE)

    box = layout.box()
    box.label(text=T("mhws.quick.section_export"), icon='EXPORT')
    col = box.column(align=True)
    col.prop(ws, "bind_physics", text=T("re4.quick.opt_bind_physics"))
    col.prop(ws, "use_blank", text=T("ui.prop.use_blank_export"))
    col.prop(ws, "fakebone_addon", text=T("re4.quick.opt_fakebone_addon"))
    col.prop(ws, "write_modinfo", text=T("mhws.quick.ws_write_modinfo"))
    col.prop(ws, "make_zip", text=T("mhws.quick.ws_make_zip"))

    box = qm.draw_material_box(layout, ws, PROFILE, "re4_quick_ws")
    hint = box.row()
    hint.active = False
    hint.label(text=T("re4.quick.ws_derived").format(
        tex=texture_base(ws), scheme=scheme_file(context, ref)))


# ── 操作符 ────────────────────────────────────────────────────────────────────

class RE4_OT_QuickTpose(bpy.types.Operator):
    bl_idname = "re4.quick_tpose"
    bl_label = "Convert to T-Pose"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("re4.quick.tpose_desc")

    @classmethod
    def poll(cls, context):
        return qm.tpose_poll(cls, context)

    def execute(self, context):
        return qm.run_tpose(self, context, PROFILE)


class RE4_OT_QuickConvert(bpy.types.Operator):
    bl_idname = "re4.quick_convert"
    bl_label = "One-Click Convert RE4 Model"
    bl_options = {'REGISTER', 'UNDO'}

    ground_to_mesh: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    keep_twist: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    optimize_skeleton: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    merge_selected: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    graft: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    drop_helpers: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    add_end: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    resolve_forks: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    decimate: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    merge_orphans: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    rebind: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    fix_roots: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    optimize_aux: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    hide_source: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    pose_check: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T("re4.quick.convert_desc")

    @classmethod
    def poll(cls, context):
        return qm.tpose_poll(cls, context)

    def invoke(self, context, event):
        return qm.invoke_convert(self, context, PROFILE, "re4.quick.convert_title")

    def draw(self, context):
        src = qm.source_of(context)
        # 角色决定导入哪具参考骨架：导入之后再改没有意义
        col = self.layout.column()
        col.enabled = src is not None and not src.get(qm.KEY_ALIGNED)
        _draw_character(col, context)
        qm.draw_convert(self, context, PROFILE)

    def execute(self, context):
        return qm.run_convert(self, context, PROFILE)


class RE4_OT_QuickWorkspace(bpy.types.Operator):
    bl_idname = "re4.quick_workspace"
    bl_label = "Set Up Mod Workspace"
    bl_options = {'REGISTER', 'UNDO'}

    #: 从「生成材质」「导出」跳过来时：填齐后接着做那一步
    then_export: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    then_materials: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T("re4.quick.ws_desc")

    def invoke(self, context, event):
        ws = context.scene.re4_quick_ws
        if not ws.mod_name.strip():
            ws.mod_name = qm.guess_mod_name(context)
        return context.window_manager.invoke_props_dialog(
            self, width=480, title=T("mhws.quick.ws_title"))

    def draw(self, context):
        draw_workspace(self.layout, context)

    def execute(self, context):
        missing = workspace_missing(context)
        root = apply_workspace(context)
        if missing:
            for key in missing:
                self.report({'WARNING'}, T(key))
            return {'FINISHED'} if root else {'CANCELLED'}
        self.report({'INFO'}, T("mhws.quick.ws_done").format(path=root))
        if self.then_materials:
            return bpy.ops.re4.quick_materials('EXEC_DEFAULT')
        if self.then_export:
            return bpy.ops.re4.quick_export('EXEC_DEFAULT')
        return {'FINISHED'}


def _pair_poll(cls, context):
    src, _ref = qm.find_pair(context)
    if src is None:
        cls.poll_message_set(T("re4.quick.no_pair"))
        return False
    return True


class RE4_OT_QuickMaterials(bpy.types.Operator):
    bl_idname = "re4.quick_materials"
    bl_label = "Generate Materials"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhws.quick.materials_desc")

    @classmethod
    def poll(cls, context):
        return _pair_poll(cls, context)

    def invoke(self, context, event):
        # 贴图路径与 Mod Root 来自工作区：没填齐先打开它
        if workspace_missing(context):
            return bpy.ops.re4.quick_workspace('INVOKE_DEFAULT', then_materials=True)
        # 材质都已生成：打开生成器弹窗调整细节，确定后按调整重新生成（同名材质替换）
        _src, ref = qm.find_pair(context)
        mesh_col = qm.mesh_collection_of(ref) if ref is not None and ref.get(qm.KEY_DONE) else None
        if (mesh_col is not None and getattr(context.scene, "re4_quick_ws").material_mode != 'LILTOON'
                and not qm.missing_materials(context, PROFILE, mesh_col)):
            ws = context.scene.re4_quick_ws
            apply_workspace(context)
            qm.restore_rest(ref)
            qm.seed_generator(context, PROFILE, mesh_col, ws.material_mode, ws.toon)
            return bpy.ops.re4.mdf_generator_dialog('INVOKE_DEFAULT')
        return self.execute(context)

    def execute(self, context):
        from .profile import PROFILE as GAME
        from ...core import mod_root
        from ...core.re_mesh_compat import re_mesh_op_available

        scene = context.scene
        ws = scene.re4_quick_ws
        if not re_mesh_op_available('exportfile'):
            self.report({'ERROR'}, T("ui.main_panel.label_need_re_mesh_editor"))
            return {'CANCELLED'}
        src, ref, mesh_col = qm.converted_pair(self, context, PROFILE)
        if src is None:
            return {'CANCELLED'}
        missing = workspace_missing(context)
        if missing:
            for key in missing:
                self.report({'WARNING'}, T(key))
            return {'CANCELLED'}
        apply_workspace(context)
        natives_root = mod_root.read(scene, GAME.natives.root_key)
        qm.restore_rest(ref)
        _mdf_col, ok, failed, unresolved = qm.generate_quick_materials(
            context, PROFILE, mesh_col, texture_base(ws), natives_root, ws.material_mode, ws.toon,
            liltoon_sources=source_paths(ws),
            liltoon_prefab=[ws.liltoon_prefab] + [o.path for o in ws.unity_outfits], op=self,
            unity_ref=ref if qm.is_vrchat(ws) and src.get("mtk_unity_source") else None)
        qm.report_materials(self, ok, failed, unresolved)
        self.report({'INFO'}, T("mhws.quick.materials_done").format(n=ok))
        return {'FINISHED'} if not failed else {'CANCELLED'}


def single_chain_collection():
    """场景里唯一的 .chain 集合（.chain2 不算：RE4 方案的槽位是 .chain）；否则 None。"""
    from ...core.chain_convert import CHAIN_COLLECTION_TYPE, _split_dup_suffix
    cols = [c for c in bpy.data.collections
            if c.get("~TYPE") == CHAIN_COLLECTION_TYPE
            and _split_dup_suffix(c.name)[0].endswith(".chain")]
    return cols[0] if len(cols) == 1 else None


def bind_scheme(scene, scheme, mesh_col, mdf_col, chain_col):
    """简化模式：整模绑定到方案的身体组，其余组清空（未绑定的项导出时写空模）。
    返回身体组名列表。"""
    from .batch_export import EXPORTER
    cid = scheme["character_id"]
    body = list(scheme.get("body_groups_for_fbxskel") or ())
    scene[EXPORTER.simplified_key] = True
    for group in scheme.get("groups", []):
        name = group["name"]
        mine = name in body
        EXPORTER.set_group_binding(scene, cid, name, "mesh", mesh_col.name if mine else "")
        EXPORTER.set_group_binding(scene, cid, name, "mdf2", mdf_col.name if mine else "")
        EXPORTER.set_group_binding(scene, cid, name, "chain",
                                   chain_col.name if mine and chain_col is not None else "")
    EXPORTER.set_enabled(scene, cid, "_fbxskel", "fbxskel", True)
    return body


class _SkeletonRun:
    """export_scheme_fbxskel 写骨架用的最小 run：只记成败。"""

    def __init__(self):
        self.written, self.failed = [], 0

    def try_export(self, func, filepath, target, label):
        import os
        try:
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            print(f"[RE4] {label}: {target} -> {os.path.basename(filepath)}")
            func(filepath, target)
            self.written.append(filepath)
        except Exception as err:
            print(f"[RE4] FAILED {label}: {err}")
            self.failed += 1

    def count(self, kind):
        if kind == "fail":
            self.failed += 1


def export_fakebone_addon(op, context, scheme):
    """假头法骨架单独写进附加子 mod（与主体同级的文件夹，只含骨架文件）。
    返回该文件夹，没写出时 None。"""
    import os
    from .batch_export import EXPORTER
    scene = context.scene
    settings = scene.mhw_suite_settings
    ws = scene.re4_quick_ws
    folder = fakebone_folder(ws)
    os.makedirs(folder, exist_ok=True)
    run = _SkeletonRun()
    prev = settings.re4_use_fakebone
    settings.re4_use_fakebone = True
    try:
        EXPORTER.export_scheme_fbxskel(op, context, scene, settings, folder, scheme, run)
    finally:
        settings.re4_use_fakebone = prev
    if run.failed or not run.written:
        return None
    if ws.write_modinfo:
        qm.write_modinfo(ws, folder, name=fakebone_name(ws), addon_for=ws.mod_name.strip())
    return folder


class RE4_OT_QuickExport(bpy.types.Operator):
    bl_idname = "re4.quick_export"
    bl_label = "Export"
    bl_options = {'REGISTER', 'UNDO'}
    # Which file types this export writes; the rest are left as they are.
    # Not remembered: each export starts as a full one.
    export_mesh: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    export_mdf2: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    export_chain: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})

    UNITS = ("mesh", "mdf2", "chain")

    @classmethod
    def description(cls, context, properties):
        return T("re4.quick.export_desc")

    @classmethod
    def poll(cls, context):
        return _pair_poll(cls, context)

    def invoke(self, context, event):
        # 工作区没填齐就先打开它；填齐了直接导出，不再问任何东西
        if workspace_missing(context):
            return bpy.ops.re4.quick_workspace('INVOKE_DEFAULT', then_export=True)
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        qm.draw_export_units(self, self.layout, PROFILE, self.UNITS)

    def execute(self, context):
        from .profile import PROFILE as GAME
        from .batch_export import EXPORTER
        from ...core import mod_root
        from ...core.re_mesh_compat import re_mesh_op_available

        scene = context.scene
        settings = scene.mhw_suite_settings
        ws = scene.re4_quick_ws
        if not re_mesh_op_available('exportfile'):
            self.report({'ERROR'}, T("ui.main_panel.label_need_re_mesh_editor"))
            return {'CANCELLED'}
        src, ref, mesh_col = qm.converted_pair(self, context, PROFILE)
        if src is None:
            return {'CANCELLED'}
        missing = workspace_missing(context)
        if missing:
            for key in missing:
                self.report({'WARNING'}, T(key))
            return {'CANCELLED'}
        units = qm.picked_units(self, self.UNITS)
        if units == []:
            self.report({'ERROR'}, T("mhws.quick.export_units_none"))
            return {'CANCELLED'}
        # 材质由「生成材质」那一步做（最费时，单独一步）；还有没生成的就不导出
        # （只导出物理时不需要材质）
        if (units is None or {"mesh", "mdf2"} & set(units)) and qm.report_missing_materials(
                self, qm.missing_materials(context, PROFILE, mesh_col)):
            return {'CANCELLED'}
        mdf_col = qm.find_mdf_collection(context, PROFILE, mesh_col)
        sfile = scheme_file(context, ref)
        scheme = EXPORTER.load_scheme(sfile)
        if not scheme or not scheme.get("body_groups_for_fbxskel"):
            self.report({'WARNING'}, T("re4.quick.no_body_groups").format(scheme=sfile))
            return {'CANCELLED'}
        apply_workspace(context)
        natives_root = mod_root.read(scene, GAME.natives.root_key)
        qm.restore_rest(ref)

        # 1. 绑定：整模进身体组；骨架文件一律由原生骨架对齐到模型得出（物理骨不能进
        #    .skeleton.5，df9851d），主体不带假骨
        settings.re4_export_scheme = sfile
        chain_col = None
        if ws.bind_physics:
            if src.get("mtk_unity_source"):
                from ...core.quick_chain_ops import _own_collection
                try:
                    chain_col = _own_collection(ref, "chain", scene=scene)
                except ValueError as e:
                    self.report({'ERROR'}, str(e))
                    return {'CANCELLED'}
            else:
                chain_col = single_chain_collection()
        bind_scheme(scene, scheme, mesh_col, mdf_col, chain_col)
        settings.re4_use_body_arm = True
        settings.re4_use_fakebone = False

        # 2. 导出（批量导出自己在脚本调用时跑导出前检查与自动修正）、附加包、modinfo、zip
        qm.select_only(context, (ref,), ref)
        from ...core import export_filter
        from ...core.unity.workspace import preserve_mdf_labels
        with export_filter.only(units), preserve_mdf_labels(ref):
            result = bpy.ops.re4.batch_export('EXEC_DEFAULT')
        if 'FINISHED' not in result:
            return result
        extra = []
        if ws.fakebone_addon and (units is None or "mesh" in units):
            folder = export_fakebone_addon(self, context, scheme)
            if folder:
                extra.append(folder)
                self.report({'INFO'}, T("re4.quick.fakebone_done").format(path=folder))
            else:
                self.report({'WARNING'}, T("re4.quick.fakebone_failed"))
        if ws.write_modinfo:
            qm.write_modinfo(ws, natives_root)
        self.report({'INFO'}, T("mhws.quick.export_done").format(root=natives_root))
        if ws.make_zip:
            self.report({'INFO'}, T("mhws.quick.zip_done").format(
                path=qm.make_zip(ws, natives_root, PROFILE.zip_prefix, extra)))
        return result


classes = [RE4QuickWorkspace, RE4_OT_QuickWorkspace, RE4_OT_QuickTpose, RE4_OT_QuickConvert,
           RE4_OT_QuickMaterials, RE4_OT_QuickExport]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.re4_quick_ws = bpy.props.PointerProperty(type=RE4QuickWorkspace)


def unregister():
    del bpy.types.Scene.re4_quick_ws
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
