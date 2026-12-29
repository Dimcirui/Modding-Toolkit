import sys
import time
import bpy
import re
from ...core.i18n import T
from ...core import mesh_utils
from ...core import poll_msg
from ...core import (bone_utils, facial_bones, facial_maps, fork_resolver, preprocess_align,
                     ref_model_ops, ref_skeleton, weight_utils)
from ...core.bone_mapper import BoneMapManager, auto_detect_preset, resolve_preset
from ...core.mhwi_port import SOLE_OFFSET_Z
from ...core.standard_ops import (_build_fuzzy_preset_bones, _run_bone_color_refresh, _slot_text,
                                 mhwi_physics_unlocked, mhwi_unlock_prefs)
from ...core import mhwi_extended, mhwi_physics_budget
from . import extended_export, physics_split
from ...core.re_chain_utils import (_patch_chain_cleanup, _restore_chain_cleanup,
                                    _chain_cleanup_host, _straighten_chain_orientations)


def _is_mhwi_physics(name):
    """MHWI 物理骨判断：物理编号范围内的 MhBone_ / bonefunction_ 骨骼"""
    if not (name.startswith("MhBone_") or name.startswith("bonefunction_")):
        return False
    try:
        return _in_ranges(int(name.split("_")[-1]), mhwi_physics_budget.EXTENDED_IDS)
    except (ValueError, IndexError):
        return False


# ==========================================
# 1. 对齐 MHWI 非物理骨骼
# ==========================================
class MHWI_OT_AlignNonPhysics(bpy.types.Operator):
    bl_idname = "mhwi.align_non_physics"
    bl_label = "Align Non-Physics Bones"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.operators.align_non_physics_desc")

    def execute(self, context):
        selected_objects = [obj for obj in context.selected_objects if obj.type == 'ARMATURE']
        if len(selected_objects) != 2 or not context.active_object:
            self.report({'ERROR'}, T("mhwi.operators.select_two_armatures"))
            return {'CANCELLED'}
        target_armature = context.active_object
        source_armature = [obj for obj in selected_objects if obj != target_armature][0]
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        aligned = bone_utils.align_armatures_by_name(
            source_armature, target_armature, skip_fn=_is_mhwi_physics)
        skip = sum(1 for b in target_armature.data.bones if _is_mhwi_physics(b.name))
        self.report({'INFO'}, T("mhwi.operators.align_done").format(aligned=aligned, skip=skip))
        return {'FINISHED'}


# ==========================================
# 1.5 一键导入并对齐 MHWI 模型
# ==========================================
class MHWI_OT_PreprocessModel(bpy.types.Operator):
    """The MHWS one-click flow, with the reference first moved onto the ground.

    ``mhws.preprocess_model`` scales the source by the ratio of the two rigs' arm heights
    in *world Z*.  That only means something when both stand on z=0, and MHWI's reference
    does not: its origin is the pelvis, 1.0468 m above the sole (``SOLE_OFFSET_Z`` -- the
    same constant the MHWI -> MHWS port lifts its models by).  So the reference goes up by
    that much, the Wilds steps run unchanged, and both rigs come back down together.
    """
    bl_idname = "mhwi.preprocess_model"
    bl_label = "One-Click Import & Align MHWI Model"
    bl_options = {'REGISTER', 'UNDO'}

    male: bpy.props.BoolProperty(
        name="Male Reference",
        description="Align to the male hunter body instead of the female one",
        default=False,
    )

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.operators.preprocess_model_desc")

    @classmethod
    def poll(cls, context):
        return poll_msg.active_armature(cls, context)

    @staticmethod
    def _select(context, *objs):
        bpy.ops.object.select_all(action='DESELECT')
        for o in objs:
            o.select_set(True)
        context.view_layer.objects.active = objs[-1]

    def execute(self, context):
        settings = context.scene.mhw_suite_settings
        source = context.active_object
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        # 1. which preset is the source (MMD / VRChat only)
        detected = preprocess_align.detect_source_preset(source)
        if detected is None:
            self.report({'WARNING'}, T("mhws.operators.mmd_vrchat_only"))
            return {'CANCELLED'}
        settings.import_preset_enum = detected
        settings.pose_import_preset_enum = detected

        # 2. MMD stands in A-pose; the reference is a T-pose rig
        if detected == "MMD.json":
            self._select(context, source)
            bpy.ops.modder.mmd_a_to_tpose()

        # 3. import the reference (MHWI's is natively T-pose, and has no facial bones to
        #    merge), then put its soles on z=0 so the world-Z comparison below is fair
        model = "male" if self.male else "female"
        ok, reason = ref_model_ops.model_available("MHWI", model)
        if not ok:
            self.report({'ERROR'}, T(reason))
            return {'CANCELLED'}
        ref = ref_model_ops.import_model("MHWI", model)
        if ref is None:
            self.report({'ERROR'}, T("core.ref_model_ops.import_failed"))
            return {'CANCELLED'}
        ref_z0 = ref.location.z
        ref.location.z = ref_z0 + SOLE_OFFSET_Z
        context.view_layer.update()

        y_preset = auto_detect_preset(ref, False, prefer_game="MHWI")
        if y_preset is None:
            self.report({'WARNING'}, T("mhwi.operators.no_mhwi_preset_detected"))
            ref.location.z = ref_z0
            return {'CANCELLED'}
        settings.target_preset_enum = y_preset

        # 4. scale so the arms stand at the same height.  Setting the object scale is what
        #    ``transform.resize`` does to a lone selected object, without needing a 3D
        #    view to run in.  Applying it afterwards is what the Wilds flow does -- note
        #    that ``transform_apply`` also bakes location and rotation by default.
        scale = preprocess_align.arm_scale(source, ref, detected, y_preset)
        self._select(context, source)
        source.scale = tuple(c * scale for c in source.scale)
        bpy.ops.object.transform_apply(scale=True)

        # 5. Y offset
        context.view_layer.update()
        dy = preprocess_align.arm_offset_y(source, ref, detected, y_preset)
        if abs(dy) > 1e-4:
            source.location.y += dy
            self._select(context, *[c for c in source.children if c.type == 'MESH'], source)
            bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)

        # 6. skeleton alignment: source selected, reference active
        self._select(context, source, ref)
        bpy.ops.modder.universal_snap()

        # 7. both back down.  The reference returns to exactly where it was imported; the
        #    source follows by the same amount so the two stay aligned.
        ref.location.z = ref_z0
        source.location.z -= SOLE_OFFSET_Z
        self._select(context, *[c for c in source.children if c.type == 'MESH'], source)
        bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
        self._select(context, source, ref)

        self.report({'INFO'}, T("mhws.operators.preprocess_done"))
        return {'FINISHED'}


# ==========================================
# 2. 一键创建 CTC Chain
# ==========================================

# 供 EnumProperty 回调使用的全局缓存
_ctc_col_items = []


def _get_ctc_col_items(self, _context):
    return _ctc_col_items


def _is_valid_ctc_collection(col):
    """检测 MHW Model Editor 的有效 CTC Collection（含 CTC_HEADER 空物体）"""
    return any(
        obj.get("~TYPE") == "MHW_CTC_HEADER" or obj.get("TYPE") == "MHW_CTC_HEADER"
        for obj in col.all_objects
    )


def _get_existing_chain_heads(col):
    """扫描集合中已存在的 CTC chain，返回已绑定链头骨骼名的集合（用于幂等性检查）。
    每条 CTC chain 曲线的第一个 Hook modifier 对应链头骨骼。"""
    heads = set()
    for obj in col.all_objects:
        if obj.get("~TYPE") != "MHW_CTC_CHAIN":
            continue
        # CTC chain 名称格式: "CTC_CHAIN_xx - HeadBone > TailBone"
        # 从 COPY_LOCATION 约束的 subtarget 无法直接得到链头，改从名称解析
        m = re.search(r' - (.+?) >', obj.name)
        if m:
            heads.add(m.group(1))
    return heads


def _detach_bones(armature, names):
    """进编辑模式，把 names 里的骨骼临时摘成无父骨，返回 {名: (父名, 是否相连)} 供接回。
    结束时停在姿态模式。

    摘的是父子关系，不是位置：编辑骨的头尾存的是骨架空间坐标，断开相连之后再改父级
    不会移动骨骼。"""
    saved = {}
    bpy.ops.object.mode_set(mode='EDIT')
    edit_bones = armature.data.edit_bones
    for name in names:
        eb = edit_bones.get(name)
        if eb is None:
            continue
        saved[name] = (eb.parent.name if eb.parent else None, eb.use_connect)
        eb.use_connect = False
        eb.parent = None
    bpy.ops.object.mode_set(mode='POSE')
    return saved


def _reattach_bones(armature, saved):
    """_detach_bones 的逆操作。先挂父级、再恢复相连（相连会把头吸到父骨尾部，而原本
    就是相连的，位置本来就在那里）。结束时停在姿态模式。"""
    bpy.ops.object.mode_set(mode='EDIT')
    edit_bones = armature.data.edit_bones
    for name, (parent_name, connected) in saved.items():
        eb = edit_bones.get(name)
        parent = edit_bones.get(parent_name) if parent_name else None
        if eb is None or parent is None:
            continue
        eb.parent = parent
        eb.use_connect = connected
    bpy.ops.object.mode_set(mode='POSE')


class MHWI_OT_AutoCreateChains(bpy.types.Operator):
    bl_idname = "mhwi.auto_create_chains"
    bl_label = "Auto-Create CTC Chains"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.operators.auto_create_chains_desc")

    has_no_markers: bpy.props.BoolProperty(default=False, options={'HIDDEN'})
    auto_refresh: bpy.props.BoolProperty(
        name="Create Directly (auto-refresh bone colors)",
        description="Automatically run bone color refresh first, then attempt to create",
        default=False,
    )

    ctc_collection: bpy.props.EnumProperty(
        name="CTC Collection",
        description="Select the CTC Collection to write into",
        items=_get_ctc_col_items,
    )
    auto_create_collection: bpy.props.BoolProperty(
        name="Auto-create Collection",
        description="When checked, automatically create the CTC Collection and Header — no manual preparation needed",
        default=False,
    )
    collection_name: bpy.props.StringProperty(
        name="Collection Name",
        description="Name of the newly created CTC Collection (without extension)",
        default="",
    )
    straighten_orientation: bpy.props.BoolProperty(
        name="Bone Orientation Preprocessing",
        description="Before creating, adjust all physics bones to point straight up with roll reset to zero",
        default=False,
    )

    @classmethod
    def poll(cls, context):
        return (poll_msg.pose_mode_armature(cls, context)
                and poll_msg.addon(cls, 'mhw_ctc', 'create_chain_from_bone', "MHW Model Editor"))

    def invoke(self, context, _event):
        arm = context.active_object
        self.has_no_markers = not any(
            pb.get("chain_role") in ("head", "branch_head")
            for pb in (arm.pose.bones if arm and arm.type == 'ARMATURE' else [])
        )

        global _ctc_col_items
        _ctc_col_items = [
            (col.name, col.name, "")
            for col in bpy.data.collections
            if _is_valid_ctc_collection(col)
        ]

        if not self.collection_name:
            toolpanel = getattr(context.scene, 'mhw_mod3_toolpanel', None)
            mod3_col = toolpanel.get("lastImportCollection") if toolpanel else None
            if mod3_col and ".mod3" in mod3_col:
                self.collection_name = mod3_col.split(".mod3")[0]

        return context.window_manager.invoke_props_dialog(self, width=320)

    def draw(self, _context):
        layout = self.layout
        if self.has_no_markers:
            box = layout.box()
            box.alert = True
            col = box.column(align=True)
            col.label(text=T("mhwi.operators.no_markers_warning"), icon='ERROR')
            col.label(text=T("mhwi.operators.no_markers_hint"))
            layout.prop(self, "auto_refresh", text=T("mhwi.operators.auto_refresh_name"))
            if not self.auto_refresh:
                return
            layout.separator()
        row = layout.row()
        row.prop(self, "auto_create_collection", text=T("mhwi.operators.auto_create_collection_name"))
        if self.auto_create_collection:
            layout.prop(self, "collection_name", text=T("core.re_chain_utils.collection"))
        else:
            layout.prop(self, "ctc_collection")
        layout.prop(self, "straighten_orientation", text=T("mhwi.operators.straighten_orientation_name"))

    def execute(self, context):
        t_total = time.perf_counter()

        # 在任何可能改变激活对象的操作之前先保存骨架引用
        armature = context.active_object
        if not armature or armature.type != 'ARMATURE':
            self.report({'ERROR'}, T("core.standard_ops.select_armature_first"))
            return {'CANCELLED'}

        if self.has_no_markers:
            if not self.auto_refresh:
                return {'CANCELLED'}
            ok, msg = _run_bone_color_refresh(context, armature)
            if not ok:
                self.report({'ERROR'}, msg)
                return {'CANCELLED'}

        if self.auto_create_collection:
            result = bpy.ops.mhw_ctc.create_ctc_collection(collectionName=self.collection_name)
            if result != {'FINISHED'}:
                self.report({'ERROR'}, T("mhwi.operators.auto_create_ctc_failed"))
                return {'CANCELLED'}
            # create_ctc_collection 可能改变了激活对象和模式，恢复骨架并进入姿态模式
            context.view_layer.objects.active = armature
            armature.select_set(True)
            if context.mode != 'POSE':
                bpy.ops.object.mode_set(mode='POSE')
        else:
            col = bpy.data.collections.get(self.ctc_collection)
            if col is None:
                self.report({'ERROR'}, T("mhwi.operators.collection_not_found").format(name=self.ctc_collection))
                return {'CANCELLED'}
            toolpanel = getattr(context.scene, 'mhw_ctc_toolpanel', None)
            if toolpanel is None:
                self.report({'ERROR'}, T("mhwi.operators.ctc_toolpanel_missing"))
                return {'CANCELLED'}
            toolpanel.ctcCollection = col

        settings = context.scene.mhw_suite_settings
        mapper = BoneMapManager()
        _x, _unused = resolve_preset(settings.import_preset_enum, armature, True)
        if _x and mapper.load_preset(_x, is_import_x=True):
            preset_bones = _build_fuzzy_preset_bones(mapper, armature)
        else:
            preset_bones = set()
        physics_bones = {b.name for b in armature.data.bones if b.name not in preset_bones}

        if self.straighten_orientation:
            _straighten_chain_orientations(armature, physics_bones)
            context.view_layer.objects.active = armature
            armature.select_set(True)
            if context.mode != 'POSE':
                bpy.ops.object.mode_set(mode='POSE')

        col = context.scene.mhw_ctc_toolpanel.ctcCollection
        existing_heads = _get_existing_chain_heads(col)

        pose_bones = armature.pose.bones
        if not any(pb.get("chain_role") in ("head", "branch_head") for pb in pose_bones):
            self.report({'WARNING'}, T("mhwi.operators.no_chain_heads"))
            return {'CANCELLED'}

        # CTC 一条链必须是线性的，所以分叉在这里拆成若干线性链：主链延续穿过分叉，
        # 其余分支另起一条链（单层）；no_chain 的子树不生成。见 core/fork_resolver。
        #
        # 参与规划的只取带链首标记的骨及其全部后代，不用上面的 physics_bones：重命名成
        # MhBone_xxx 之后，导入预设未必还认得出基础骨，那个集合可能把整副身体都算进去。
        plan_set, stack = set(), [b for b in armature.data.bones
                                  if pose_bones[b.name].get("chain_role") in ("head", "branch_head")]
        while stack:
            b = stack.pop()
            if b.name not in plan_set:
                plan_set.add(b.name)
                stack.extend(b.children)
        mw = armature.matrix_world
        plan = fork_resolver.plan_ctc_chains(
            armature.data.bones, plan_set,
            role_of=lambda n: pose_bones[n].get("chain_role"),
            head_of=lambda n: tuple(mw @ pose_bones[n].head))
        to_create = [c for c in plan.chains if c[0] not in existing_heads]
        skipped_existing = len(plan.chains) - len(to_create)

        print(f"[ChainGen CTC] {len(plan.chains)} chains planned "
              f"({len(to_create)} to create), {len(plan.too_short)} too short, "
              f"{len(plan.no_chain_roots) + len(plan.skipped)} subtree(s) without chain",
              file=sys.stderr)

        # create_chain_from_bone 取起始骨的全部后代，并拒绝多子骨的节点：把每条链上
        # 不属于该链的子骨临时摘走，建完再接回，它看到的后代就恰好是链本身。
        detach = fork_resolver.children_to_detach(armature.data.bones, to_create)
        saved_parents = {}

        _patches = _patch_chain_cleanup()

        created = 0
        failed = []

        t_loop = time.perf_counter()
        try:
            if detach:
                saved_parents = _detach_bones(armature, detach)
            for idx, names in enumerate(to_create, 1):
                head_pb = pose_bones.get(names[0])
                if head_pb is None:
                    failed.append(names[0])
                    continue

                bpy.ops.pose.select_all(action='DESELECT')
                # Blender 4.x: selection lives on Bone data; 5.x: moved to PoseBone
                if hasattr(head_pb, 'select'):
                    head_pb.select = True
                else:
                    head_pb.bone.select = True
                armature.data.bones.active = head_pb.bone

                t0 = time.perf_counter()
                result = bpy.ops.mhw_ctc.create_chain_from_bone()
                t_chain = time.perf_counter() - t0

                if result == {'FINISHED'}:
                    created += 1
                else:
                    failed.append(names[0])

                print(f"[ChainGen CTC] Chain {idx:3d}/{len(to_create)}  "
                      f"create={t_chain:.4f}s  bones={len(names)}  head={names[0]}",
                      file=sys.stderr)
        finally:
            if saved_parents:
                _reattach_bones(armature, saved_parents)
            _restore_chain_cleanup(_patches)
            host = _chain_cleanup_host(_patches, 'mhw_ctc', 'create_chain_from_bone')
            if host and created > 0:
                mod, _align, _color = host
                _align()
                _color(armature)

        t_loop = time.perf_counter() - t_loop
        t_total = time.perf_counter() - t_total
        print(f"[ChainGen CTC] --- loop: {t_loop:.4f}s  total: {t_total:.4f}s  "
              f"created={created}  skipped_existing={skipped_existing}  failed={len(failed)} ---",
              file=sys.stderr)

        def _names(items):
            return ", ".join(items[:5]) + ("…" if len(items) > 5 else "")

        msg_parts = [T("mhwi.operators.chains_created").format(n=created)]
        if skipped_existing:
            msg_parts.append(T("mhwi.operators.chains_skipped_existing").format(n=skipped_existing))
        if failed:
            msg_parts.append(T("mhwi.operators.chains_failed").format(
                n=len(failed), names=_names(failed)))
        if plan.too_short:
            msg_parts.append(T("mhwi.operators.chains_too_short").format(
                n=len(plan.too_short), names=_names(plan.too_short)))
        self.report({'INFO'}, T("mhwi.operators.list_sep").join(msg_parts))
        no_chain = plan.no_chain_roots + plan.skipped
        if no_chain:
            self.report({'WARNING'}, T("mhwi.operators.chains_no_chain").format(
                n=len(no_chain), names=_names(no_chain)))
        return {'FINISHED'}


# ==========================================
# 3. 物理骨骼规范化（拆分 + 重命名）
# ==========================================
# 3. 物理骨骼规范化（拆分 + 重命名）
# ==========================================

def _collect_physics_bones(armature, preset_bones):
    """收集物理骨骼（非基础骨），按层级顺序（父在前子在后）排列。"""
    physics = []
    def walk(bone):
        if bone.name not in preset_bones and _mhbone_id(bone.name) not in range(247, 255):
            physics.append(bone.name)
        for child in bone.children:
            walk(child)
    for bone in armature.data.bones:
        if bone.parent is None:
            walk(bone)
    return physics


# 部位分配选项
_SLOT_ITEMS = [
    ('body', "body", ""),
    ('arm',  "arm",  ""),
    ('wst',  "wst",  ""),
    ('leg',  "leg",  ""),
]

_MHBONE_RE = re.compile(r"^MhBone_(\d+)$")

#: 骨架的处理状态（只认 MhBone_；bonefunction_ 是旧工具的命名，在对骨 / 重命名顶点组
#: 那几步由用户自己统一掉，不归这里管）
STATE_FRESH = 'FRESH'            # 物理骨全不是 MhBone_：没处理过，完整拆分 + 重命名
STATE_PARTIAL = 'PARTIAL'        # 部分是：处理过又加了骨
STATE_NORMALIZED = 'NORMALIZED'  # 全是：处理过


def _is_tail_bone(bone, physics_bones_set):
    """尾骨骼：在物理骨集合中没有物理子骨的骨骼（即链末端）。"""
    return not any(c.name in physics_bones_set for c in bone.children)


def _mhbone_id(name):
    m = _MHBONE_RE.match(name)
    return int(m.group(1)) if m else None


def _in_ranges(idx, ranges):
    return any(a <= idx <= b for a, b in ranges)


def _armature_state(physics):
    named = sum(1 for n in physics if _mhbone_id(n) is not None)
    if named == 0:
        return STATE_FRESH
    return STATE_NORMALIZED if named == len(physics) else STATE_PARTIAL


def _rename_batches(armature, physics, rule):
    """Order chain drivers before auxiliary bones. Reserve tips separately."""
    budget = mhwi_physics_budget
    ps = set(physics)
    bones = armature.data.bones
    drivers, aux, tips = [], [], []
    # A supplementary bone can be the first child of a native anchor.
    # Give actual CTC non-terminals priority over helpers for IDs 150..199.
    from ...core.unity import physics as unity, physics_ctc
    plan = armature.get(unity.KEY_PLAN)
    nodes = {n for p in unity.Plan.load(plan).paths for n in p.targets[:-1]} if plan else set()
    for name in physics:
        bone = bones[name]
        if bone.get(physics_ctc.KEY_BONE, name) in nodes:
            drivers.append(name)
        elif _is_tail_bone(bone, ps):
            tips.append(name)
        else:
            aux.append(name)
    ranges = {'SLOT': budget.SLOT_PHYSICS_IDS, 'BODY': budget.BODY_IDS,
              'EXTENDED': budget.EXTENDED_IDS}[rule]
    return [(drivers + aux, ranges), (tips, budget.SLOT_TAIL_IDS)]


def _plan_renumber(armature, batches, *, excluded=(), fresh=False):
    """**增量**编号：返回 [(旧名, 新名或 None), ...]，旧名 == 新名的表示原样保留。

    编号已经落在自己这一批范围里的骨保持不动——这副骨架可能来自现成的 mod，原来的
    .ctc 引用的就是这些编号；而且同一副骨架连按两次结果不变。只给新骨、以及角色变了
    的骨（比如链尾后面又接了几节，原来的末端骨变成了非末端，200+ 的编号就得挪进
    150–199）分配编号。

    占用的编号 = 不参与这次改名的 MhBone（本体骨）+ 保留下来的。要改的骨不管现在叫
    什么都会让出编号，所以某根骨此刻恰好叫 MhBone_150 也不会挡住别人。"""
    renaming = {n for names, _r in batches for n in names}
    used = {i for i in (_mhbone_id(b.name) for b in armature.data.bones
                        if b.name not in renaming and b.name not in excluded) if i is not None}
    # A fresh conversion (or a split) must not inherit any numbering
    # from the combined skeleton. Keep incremental names on manual edits.
    keep = {}
    for names, ranges in (() if fresh else batches):
        for n in names:
            i = _mhbone_id(n)
            if i is not None and _in_ranges(i, ranges) and i not in used:
                keep[n] = i
                used.add(i)
    out = []
    for names, ranges in batches:
        free = (i for a, b in ranges for i in range(a, b + 1) if i not in used)
        for n in names:
            if n in keep:
                out.append((n, n))
                continue
            new_id = next(free, None)
            if new_id is None:
                out.append((n, None))
            else:
                used.add(new_id)
                out.append((n, f"MhBone_{new_id:03d}"))
    return out


def _count_rename_failures(armature, batches):
    """预检：(成功数, 失败数)，不改名。"""
    plan = _plan_renumber(armature, batches)
    fail = sum(1 for _o, new in plan if new is None)
    return len(plan) - fail, fail


def _child_meshes(armature):
    """返回骨架的所有子级网格对象（递归，不要求已绑定为姿态修改器）。"""
    return [obj for obj in armature.children_recursive if obj.type == 'MESH']


def _rename_physics_bones(armature, batches, *, fresh=False):
    """按 *batches*（见 _rename_batches）把物理骨重命名为 MhBone_xxx。

    返回 (改了名的数, 原样保留的数, 失败数)。

    采用两步改名（临时名 → 正式名）避免同序列内的命名冲突：
    若直接逐一改名，前面的骨骼抢占了后面骨骼的当前名称对应的 ID，
    Blender 会自动给被顶替的骨骼追加 .001 后缀，导致后续查找失败。

    骨架子级网格若已绑定姿态（Armature）修改器指向本骨架，Blender 会在改名时
    自动同步其顶点组名；未绑定的子级网格不会被自动处理，因此这里对所有子级
    网格额外做一次同名顶点组的手动改名（已被自动同步的网格此时对应顶点组已
    不存在，手动步骤会直接跳过，不会重复处理或产生冲突）。
    """
    assignments = _plan_renumber(armature, batches, fresh=fresh)
    missing = sum(new is None for _, new in assignments)
    if missing:
        return 0, 0, missing
    kept = sum(1 for old, new in assignments if old == new)
    assignments = [(old, new) for old, new in assignments if old != new]
    child_meshes = _child_meshes(armature)

    success = 0
    fail = 0
    bpy.ops.object.mode_set(mode='EDIT')
    edit_bones = armature.data.edit_bones

    # 第一步：全部改成临时名，消除新旧名称之间的冲突
    temp_to_final = {}
    for i, (old_name, new_name) in enumerate(assignments):
        if new_name is None:
            fail += 1
            continue
        eb = edit_bones.get(old_name)
        if eb is None:
            fail += 1
            continue
        tmp = f"__tmp_phys_{i}__"
        eb.name = tmp
        for mesh_obj in child_meshes:
            vg = mesh_obj.vertex_groups.get(old_name)
            if vg is not None:
                vg.name = tmp
        temp_to_final[tmp] = new_name

    # 第二步：从临时名改为正式名
    for tmp, final in temp_to_final.items():
        eb = edit_bones.get(tmp)
        if eb is not None:
            eb.name = final
            success += 1
        else:
            fail += 1
        for mesh_obj in child_meshes:
            vg = mesh_obj.vertex_groups.get(tmp)
            if vg is not None:
                vg.name = final

    bpy.ops.object.mode_set(mode='OBJECT')
    return success, kept, fail


def _slot_suffix(name):
    base = name[:-5] if name.endswith('.mod3') else name
    for slot in mhwi_physics_budget.SLOTS:
        if base.endswith('_' + slot):
            return slot
    return None


def _strip_slot_suffix(name):
    """去掉部位后缀（保留 .mod3）：``Foo_arm.mod3`` -> ``Foo.mod3``。"""
    slot = _slot_suffix(name)
    if slot is None:
        return name
    ext = '.mod3' if name.endswith('.mod3') else ''
    base = name[:-len(ext)] if ext else name
    return base[:-(len(slot) + 1)] + ext


def _rename_rule(armature, physics, unlocked):
    """Infer the incremental rule without moving existing manual CTC links."""
    if armature.get(extended_export.KEY):
        return 'EXTENDED'
    if unlocked or _slot_suffix(armature.name) == "body":
        return 'BODY'
    ps = set(physics)
    bones = armature.data.bones
    ids = [i for i in (_mhbone_id(n) for n in physics if not _is_tail_bone(bones[n], ps))
           if i is not None]
    if not ids:
        ids = [i for i in (_mhbone_id(n) for n in physics) if i is not None]
    return 'BODY' if any(i >= 300 for i in ids) else 'SLOT'


def _renumber_report(armature, physics, rule):
    """直接重命名能不能装下，以及装不下时给弹窗看的明细。

    返回 dict(fits, rule, non_tail, tail, total, cap_non_tail, cap_tail, cap_total, fail)。"""
    budget = mhwi_physics_budget
    batches = _rename_batches(armature, physics, rule)
    _ok, fail = _count_rename_failures(armature, batches)
    total = len(armature.data.bones)
    cap_total = budget.BONE_LIMIT
    if rule == 'EXTENDED':
        cap_total = total - len(physics) + budget.EXTENDED_BONES
    info = dict(rule=rule, total=total, cap_total=cap_total, fail=fail)
    if rule == 'SLOT':
        info.update(non_tail=len(batches[0][0]), tail=len(batches[1][0]),
                    cap_non_tail=budget.SLOT_NON_TAIL, cap_tail=budget.SLOT_TAIL)
    else:
        n = len(physics)
        info.update(non_tail=n, tail=0, cap_non_tail=sum(b - a + 1 for a, b in budget.BODY_IDS),
                    cap_tail=None)
    info["fits"] = fail == 0 and total <= cap_total
    return info


def _make_slot_name(original_name, slot):
    """生成带槽位后缀的骨架名，若含 .mod3 后缀则插在其前面。"""
    suffix = f"_{slot}"
    if original_name.endswith('.mod3'):
        return f"{original_name[:-5]}{suffix}.mod3"
    return f"{original_name}{suffix}"


def _duplicate_armature(source, new_name, collection):
    """复制骨架对象并重命名，放进 *collection*，返回新对象。

    不能和原骨架放在同一个集合：MHW Model Editor 按 .mod3 集合导出，集合里有两个骨架
    会报 MoreThanOneArmature。"""
    new_data = source.data.copy()
    new_obj = source.copy()
    new_obj.data = new_data
    new_obj.name = new_name
    new_data.name = new_name
    collection.objects.link(new_obj)
    return new_obj


def _delete_bones(context, armature, bone_names):
    """从骨架中删除指定骨骼（通过编辑模式操作）。"""
    if not bone_names:
        return
    context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode='EDIT')
    edit_bones = armature.data.edit_bones
    for name in bone_names:
        eb = edit_bones.get(name)
        if eb:
            edit_bones.remove(eb)
    bpy.ops.object.mode_set(mode='OBJECT')


# 装了解锁插件时各区域（head / upper / lower）的去向，场景属性，供弹窗读写
class MHWI_RegionAssignment(bpy.types.PropertyGroup):
    region: bpy.props.StringProperty()
    bone_count: bpy.props.IntProperty()
    slot: bpy.props.EnumProperty(
        name="Target Slot",
        items=_SLOT_ITEMS,
        default='body',
    )


#: invoke 算好的数据，给弹窗 draw 用（draw 每帧都会调，不能重算权重）。
#: 骨架名 -> dict(plan=SplitPlan, state=骨架状态, body=按无限制重命名的明细, part=按有限制的)
_SPLIT_PREVIEW = {}

_REGION_LABEL = {
    "head": "mhwi.operators.region_head",
    "upper": "mhwi.operators.region_upper",
    "lower": "mhwi.operators.region_lower",
}
_RULE_LABEL = {'BODY': "mhwi.operators.rule_body", 'SLOT': "mhwi.operators.rule_slot",
               'EXTENDED': "mhwi.operators.rule_extended"}
_STATE_LABEL = {STATE_PARTIAL: "mhwi.operators.state_partial",
                STATE_NORMALIZED: "mhwi.operators.state_normalized"}

OUTCOME_RENAME = 'RENAME'   # 装得下：按某套规则直接重命名，不拆
OUTCOME_SPLIT = 'SPLIT'     # 无范围限制但总数超 255：拆分 + 重命名
OUTCOME_BLOCK = 'BLOCK'     # 要做成有范围限制的部位却装不下：只能取消


def _split_outcome(unlocked, target, rep_body, rep_part):
    """(结果, 规则)。

    - 要求装插件：一律按无范围限制；装得下直接重命名，超 255 才拆。
    - 不要求、目标是 body：同上。
    - 不要求、目标是其他部位：装得下按有范围限制重命名；装不下就拦下来——要么改做 body、
      要么要求装插件、要么自己简化。不替用户把一个部位拆成好几个：自动拆分只是编号和
      数量两重约束下的妥协，装得下时用户完全可以按自己的想法拆。"""
    if unlocked or target == 'BODY':
        return (OUTCOME_RENAME if rep_body["fits"] else OUTCOME_SPLIT), 'BODY'
    return (OUTCOME_RENAME if rep_part["fits"] else OUTCOME_BLOCK), 'SLOT'


def _split_target_items(self, context):
    return [
        ('BODY', T("mhwi.operators.target_body"), T("mhwi.operators.target_body_desc")),
        ('PART', T("mhwi.operators.target_part"), T("mhwi.operators.target_part_desc")),
    ]


def _draw_split_packing(layout, plan, packing):
    box = layout.box()
    box.label(text=T("core.standard_ops.graft_budget_header").format(base=plan.base_bones))
    for slot in mhwi_physics_budget.SLOTS:
        nt, t = packing.used[slot]
        if not nt and not t and slot != "body":
            continue
        box.label(text=_slot_text(packing, slot), icon='CHECKMARK')
    if packing.overflow:
        names = T("mhwi.operators.list_sep").join(i.root for i in packing.overflow[:4])
        box.label(text=T("mhwi.operators.split_overflow").format(
            n=packing.overflow_bones, names=names), icon='ERROR')


def _draw_overflow_choices(layout, op, unlocked):
    """拆不下时能选的办法，各自写明玩家要不要装东西。"""
    box = layout.box()
    box.label(text=T("mhwi.extended.choose"), icon='QUESTION')
    box.label(text=T("mhwi.extended.choice_reduce"), icon='DOT')
    if not unlocked:
        box.label(text=T("mhwi.extended.choice_unlock"), icon='DOT')
    row = box.row()
    row.prop(op, "extended", text=T("mhwi.extended.choice_extended"))
    row.operator("wm.url_open", text=T("mhwi.extended.get_runtime"), icon='URL').url = mhwi_extended.URL
    if op.extended:
        col = box.column(align=True)
        for key in ("mhwi.extended.note_needs_plugin", "mhwi.extended.note_one_mod",
                    "mhwi.extended.note_stream"):
            col.label(text=T(key), icon='INFO')


def _draw_counts(layout, report):
    """物理骨 / 末端骨 / 总骨数各用了多少，超的标红。"""
    def line(key, n, cap):
        layout.label(text=T(key).format(n=n, cap=cap),
                     icon='ERROR' if n > cap else 'CHECKMARK')
    line("mhwi.operators.overflow_physics", report["non_tail"], report["cap_non_tail"])
    if report["cap_tail"] is not None:
        line("mhwi.operators.overflow_tail", report["tail"], report["cap_tail"])
    line("mhwi.operators.overflow_total", report["total"], report["cap_total"])


class MHWI_OT_SplitPhysicsBones(bpy.types.Operator):
    bl_idname = "mhwi.split_physics_bones"
    bl_label = "Split Physics Bones"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.operators.split_physics_bones_desc")

    #: 不要求装插件时，这副骨架要做成 body（无范围限制）还是其他部位（有限制）
    target: bpy.props.EnumProperty(name="Target Part", items=_split_target_items)
    #: FRESH：没处理过；OVERFLOW：处理过、但按现有编号直接重命名装不下
    mode: bpy.props.StringProperty(default='FRESH', options={'HIDDEN'})
    #: 拆不下时才给用户看的选项；每次都要重新勾，不当默认
    prefer_body_arm: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})
    extended: bpy.props.BoolProperty(name="Extended Bones", default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return poll_msg.active_armature(cls, context)

    def _physics(self, armature):
        mapper = BoneMapManager()
        if not mapper.load_preset("mhwi_world.json", is_import_x=True):
            self.report({'ERROR'}, T("mhwi.operators.cannot_load_world_preset"))
            return None, None
        preset_bones = _build_fuzzy_preset_bones(mapper, armature)
        return mapper, _collect_physics_bones(armature, preset_bones)

    @staticmethod
    def _region_slot(context):
        return {item.region: item.slot for item in context.scene.mhwi_region_assignments}

    @staticmethod
    def _unlocked(context):
        return mhwi_physics_unlocked(context)

    def _renumber_one(self, context, armature, physics, rule):
        context.view_layer.objects.active = armature
        s, k, f = _rename_physics_bones(armature, _rename_batches(armature, physics, rule))
        self.report({'WARNING'} if f else {'INFO'}, T("mhwi.operators.renumber_only").format(
            name=armature.name, rule=T(_RULE_LABEL[rule]), changed=s, kept=k, fail=f))
        return {'FINISHED'}

    def _renumber_many(self, context, armatures):
        """选中了多副骨架：已处理过、装得下的逐个增量重命名；要拆分或要用户拿主意的不碰，
        用 warning 列出来，让用户逐个处理。"""
        active = context.active_object
        done = changed = kept = fail = 0
        need_split = []
        for arm in armatures:
            mapper, physics = self._physics(arm)
            if mapper is None:
                return {'CANCELLED'}
            if not physics:
                continue
            if _armature_state(physics) == STATE_FRESH:
                need_split.append(arm.name)
                continue
            rule = _rename_rule(arm, physics, self._unlocked(context))
            if not _renumber_report(arm, physics, rule)["fits"]:
                need_split.append(arm.name)
                continue
            context.view_layer.objects.active = arm
            s, k, f = _rename_physics_bones(arm, _rename_batches(arm, physics, rule))
            done += 1
            changed += s
            kept += k
            fail += f
        context.view_layer.objects.active = active
        self.report({'WARNING'} if fail else {'INFO'}, T("mhwi.operators.renumber_many_done").format(
            n=done, changed=changed, kept=kept, fail=fail))
        if need_split:
            self.report({'WARNING'}, T("mhwi.operators.renumber_need_split").format(
                names=T("mhwi.operators.list_sep").join(need_split)))
        return {'FINISHED'}

    def invoke(self, context, _event):
        armatures = [o for o in context.selected_objects if o.type == 'ARMATURE']
        if len(armatures) > 1:
            return self._renumber_many(context, armatures)
        armature = context.active_object
        mapper, physics = self._physics(armature)
        if mapper is None:
            return {'CANCELLED'}
        if not physics:
            self.report({'INFO'}, T("mhwi.operators.no_physics_bones_found"))
            return {'CANCELLED'}

        # 已经处理过、按现有编号装得下：直接增量重命名，不打扰用户。其余情况（没处理过 /
        # 处理过但装不下）都可能要拆分，进弹窗问清楚要做成什么。
        state = _armature_state(physics)
        self.mode = 'FRESH'
        self.target = 'BODY'      # 没处理过的通常是整个模型
        if state != STATE_FRESH:
            rule = _rename_rule(armature, physics, self._unlocked(context))
            if _renumber_report(armature, physics, rule)["fits"]:
                return self._renumber_one(context, armature, physics, rule)
            self.mode = 'OVERFLOW'
            self.target = 'BODY' if rule == 'BODY' else 'PART'

        plan = physics_split.plan_split(armature, mapper, physics)
        _SPLIT_PREVIEW.clear()
        _SPLIT_PREVIEW[armature.name] = dict(
            plan=plan, state=state,
            body=_renumber_report(armature, physics, 'BODY'),
            part=_renumber_report(armature, physics, 'SLOT'))

        assignments = context.scene.mhwi_region_assignments
        previous = {item.region: item.slot for item in assignments}
        assignments.clear()
        for region in physics_split.REGIONS:
            item = assignments.add()
            item.region = region
            item.bone_count = plan.region_totals[region]
            item.slot = previous.get(region, physics_split.DEFAULT_REGION_SLOT[region])
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=T("ui.main_panel.btn_split_physics_bones"))

    def draw(self, context):
        layout = self.layout
        cached = _SPLIT_PREVIEW.get(context.active_object.name)
        if cached is None:
            return
        if self.mode == 'OVERFLOW':
            layout.label(text=T("mhwi.operators.processed_header").format(
                state=T(_STATE_LABEL.get(cached["state"], cached["state"]))), icon='INFO')

        layout.prop(mhwi_unlock_prefs(context), "mhwi_physics_unlocked",
                    text=T("core.standard_ops.graft_unlocked_plugin"))
        unlocked = self._unlocked(context)
        if not unlocked:
            layout.prop(self, "target", expand=True)

        outcome, rule = _split_outcome(unlocked, self.target, cached["body"], cached["part"])
        report = cached["body"] if rule == 'BODY' else cached["part"]

        if outcome == OUTCOME_RENAME:
            box = layout.box()
            box.label(text=T("mhwi.operators.outcome_rename").format(rule=T(_RULE_LABEL[rule])),
                      icon='CHECKMARK')
            _draw_counts(box, report)
            return

        if outcome == OUTCOME_BLOCK:
            box = layout.box()
            box.label(text=T("mhwi.operators.outcome_block"), icon='ERROR')
            _draw_counts(box, report)
            col = layout.column(align=True)
            col.label(text=T("mhwi.operators.block_option_body"))
            col.label(text=T("mhwi.operators.block_option_plugin"))
            col.label(text=T("mhwi.operators.block_option_simplify"))
            layout.label(text=T("mhwi.operators.block_noop"), icon='CANCEL')
            return

        # 拆分：总骨数超 255
        layout.label(text=T("mhwi.operators.outcome_split"), icon='MOD_EXPLODE')
        if self.mode == 'OVERFLOW':
            layout.label(text=T("mhwi.operators.overflow_resplit"), icon='INFO')
        plan = cached["plan"]
        if unlocked:
            layout.label(text=T("mhwi.operators.confirm_region_targets"))
            box = layout.box()
            row = box.row()
            row.label(text=T("mhwi.operators.col_region"))
            row.label(text=T("mhwi.operators.col_bone_count"))
            row.label(text=T("mhwi.operators.col_target_slot"))
            for item in context.scene.mhwi_region_assignments:
                row = box.row()
                row.label(text=T(_REGION_LABEL.get(item.region, item.region)))
                row.label(text=str(item.bone_count))
                row.prop(item, "slot", text="")
            layout.label(text=T("mhwi.operators.split_spare_note").format(
                slot=physics_split.SPARE_SLOT))
        else:
            layout.label(text=T("mhwi.operators.split_auto_pack"))
        packing = physics_split.pack(plan, unlocked, self._region_slot(context))
        if packing.overflow and self.extended:
            packing = physics_split.pack(plan, unlocked, self._region_slot(context), extended=True)
        _draw_split_packing(layout, plan, packing)
        if packing.overflow or packing.extended:
            _draw_overflow_choices(layout, self, unlocked)

    def execute(self, context):
        armature = context.active_object
        mapper, physics = self._physics(armature)
        if mapper is None:
            return {'CANCELLED'}
        if self.prefer_body_arm or (physics and physics_split.has_large_plan(armature)
                                    and _armature_state(physics) == STATE_FRESH):
            return self._do_split(context, armature, mapper, physics)
        if not physics:
            self.report({'INFO'}, T("mhwi.operators.no_physics_bones_found"))
            return {'CANCELLED'}

        unlocked = self._unlocked(context)
        outcome, rule = _split_outcome(unlocked, self.target,
                                       _renumber_report(armature, physics, 'BODY'),
                                       _renumber_report(armature, physics, 'SLOT'))
        if outcome == OUTCOME_BLOCK:
            # 弹窗的确定按钮没法禁用，所以在这里拦：什么都不改
            self.report({'ERROR'}, T("mhwi.operators.block_noop"))
            return {'CANCELLED'}
        if outcome == OUTCOME_RENAME:
            return self._renumber_one(context, armature, physics, rule)
        return self._do_split(context, armature, mapper, physics)

    def _do_split(self, context, armature, mapper, physics):
        plan = physics_split.plan_split(armature, mapper, physics)
        unlocked = self._unlocked(context)
        packing = physics_split.pack(plan, unlocked, self._region_slot(context), self.extended,
                                     prefer_body_arm=self.prefer_body_arm)
        if packing.overflow and not packing.conflicts:
            for slot, (total, _active) in getattr(packing, "fixed_counts", {}).items():
                need = total - plan.base_bones
                if need > mhwi_physics_budget.EXTENDED_BONES:
                    self.report({'ERROR'}, T("mhwi.quick.id_budget").format(
                        slot=slot.upper(), n=need, cap=mhwi_physics_budget.EXTENDED_BONES))
                    return {'CANCELLED'}
            for slot, (total, active) in getattr(packing, "fixed_counts", {}).items():
                if not self.extended and total > mhwi_physics_budget.BONE_LIMIT:
                    self.report({'ERROR'}, T("mhwi.quick.fixed_wide_short").format(slot=slot.upper(), n=total))
                    return {'CANCELLED'}
                if (slot == "arm" and not unlocked and slot not in packing.extended_slots
                        and active > mhwi_physics_budget.SLOT_NON_TAIL and slot not in packing.native_overflow):
                    self.report({'ERROR'}, T("mhwi.quick.fixed_part_short").format(n=active))
                    return {'CANCELLED'}
        if getattr(packing, "native_overflow", None):
            slot, count = next(iter(packing.native_overflow.items()))
            self.report({'ERROR'}, T("mhwi.quick.unsafe_native_ctc").format(slot=slot.upper(), n=count))
            return {'CANCELLED'}
        if packing.conflicts:
            self.report({'ERROR'}, T("mhwi.quick.split_conflict").format(
                names=T("mhwi.operators.list_sep").join(packing.conflicts[:4])))
            return {'CANCELLED'}
        if packing.overflow:
            names = T("mhwi.operators.list_sep").join(i.root for i in packing.overflow[:4])
            self.report({'ERROR'}, T("mhwi.operators.split_overflow").format(
                n=packing.overflow_bones, names=names))
            return {'CANCELLED'}
        slot_of_bone = physics_split.slot_of_bones(plan, packing)
        slots = mhwi_physics_budget.SLOTS

        meshes = physics_split.child_meshes(armature)
        # 面的归属要在动骨架之前、按原始权重算
        face_slot = {m: physics_split.face_slots(m, slot_of_bone, self.prefer_body_arm)
                     for m in meshes}
        mesh_slots = {s for fs in face_slot.values() for s in fs}
        if self.prefer_body_arm and "body" not in mesh_slots:
            self.report({'ERROR'}, T("mhwi.quick.split_no_body"))
            return {'CANCELLED'}
        used = sorted(set(slot_of_bone.values()) | mesh_slots | {"body"}, key=slots.index)
        # Check actual available IDs before creating collections or deleting bones.
        batches = {}
        for slot in used:
            names = [n for n in physics if slot_of_bone[n] == slot]
            rule = 'BODY' if unlocked or slot == 'body' else 'SLOT'
            if slot in packing.extended_slots:
                rule = 'EXTENDED'
            batches[slot] = _rename_batches(armature, names, rule)
            removed = set(physics).difference(names)
            if any(new is None for _, new in _plan_renumber(
                    armature, batches[slot], excluded=removed, fresh=True)):
                self.report({'ERROR'}, T("mhwi.quick.split_ids").format(slot=slot.upper()))
                return {'CANCELLED'}

        # 拆过的部位被再拆（溢出时用户确认的）：原骨架变成 body，旧后缀得去掉，否则下次
        # 按 _arm 后缀又会被当成小部位收回 150–199
        base_name = _strip_slot_suffix(armature.name)
        if extended_export.KEY in armature:         # 别让拆出去的骨架也带上
            del armature[extended_export.KEY]
        slot_arms, slot_cols, found_mod3 = {"body": armature}, {}, True
        for slot in used[1:]:
            cols, parent_of, ok = physics_split.make_slot_collections(context, armature, slot)
            found_mod3 = found_mod3 and ok
            slot_cols[slot] = (cols, parent_of)
            slot_arms[slot] = _duplicate_armature(
                armature, _make_slot_name(base_name, slot), cols.target_for(armature, parent_of))
        for slot, arm_obj in slot_arms.items():
            _delete_bones(context, arm_obj, [n for n in physics if slot_of_bone[n] != slot])

        moved = split = touched = 0
        for obj in meshes:
            fs = face_slot[obj]
            present = sorted(set(fs) or {"body"}, key=slots.index)
            keeper = "body" if "body" in present else present[0]
            for slot in present:
                if slot == keeper:
                    continue
                cols, parent_of = slot_cols[slot]
                copy = obj.copy()
                copy.data = obj.data.copy()
                cols.target_for(obj, parent_of).objects.link(copy)
                physics_split.retarget_mesh(copy, slot_arms[slot])
                physics_split.keep_faces(copy, [s == slot for s in fs])
                touched += physics_split.fold_foreign_weights(copy, slot, plan, slot_of_bone)
            if len(present) > 1:
                physics_split.keep_faces(obj, [s == keeper for s in fs])
                split += 1
            if keeper != "body":
                cols, parent_of = slot_cols[keeper]
                target = cols.target_for(obj, parent_of)
                for col in list(obj.users_collection):
                    col.objects.unlink(obj)
                target.objects.link(obj)
                physics_split.retarget_mesh(obj, slot_arms[keeper])
                moved += 1
            touched += physics_split.fold_foreign_weights(obj, keeper, plan, slot_of_bone)

        for slot in packing.extended_slots:
            slot_arms[slot][extended_export.KEY] = True
        armature.name = _make_slot_name(base_name, 'body')
        armature.data.name = armature.name

        # 拆完直接重命名：每根骨属于哪个部位、用哪套编号，拆分自己最清楚，不用再从骨架名
        # 反推。容量检查已经保证编号够用。
        renamed = rename_fail = 0
        for slot, arm_obj in slot_arms.items():
            if not any(names for names, _ in batches[slot]):
                continue
            context.view_layer.objects.active = arm_obj
            s, k, f = _rename_physics_bones(arm_obj, batches[slot], fresh=True)
            renamed += s + k
            rename_fail += f
        context.view_layer.objects.active = armature

        self.report({'INFO'}, T("mhwi.operators.split_done").format(
            n=len(slot_arms), names=T("mhwi.operators.list_sep").join(slot_arms)))
        self.report({'WARNING'} if rename_fail else {'INFO'},
                    T("mhwi.operators.rename_done").format(success=renamed, fail=rename_fail))
        self.report({'INFO'}, T("mhwi.operators.split_mesh_summary").format(
            moved=moved, split=split, verts=touched))
        if not found_mod3:
            self.report({'WARNING'}, T("mhwi.operators.split_no_mod3"))
        return {'FINISHED'}


# ── 网格显示条件 ────────────────────────────────────────────────────────────
# mod3 把"这个网格什么时候显示"编码在物体名的 Group_<N> 里，没有自定义属性；
# 导入器回读时用的是同一个正则。所以设置显示条件本质就是改名。
_MOD3_NAME_RE = re.compile(r"^Group_\d+_Sub_\d+__.+$")
_MOD3_GROUP_RE = re.compile(r"(Group_)(\d+)(.*)")


def _mhwi_display_condition_items(self, context):
    return [(str(v), T(k), "") for v, k in (
        (0,  "mhwi.operators.disp_cond_0"),
        (1,  "mhwi.operators.disp_cond_1"),
        (2,  "mhwi.operators.disp_cond_2"),
        (30, "mhwi.operators.disp_cond_30"),
        (31, "mhwi.operators.disp_cond_31"),
        (32, "mhwi.operators.disp_cond_32"),
        (33, "mhwi.operators.disp_cond_33"),
        (34, "mhwi.operators.disp_cond_34"),
        (35, "mhwi.operators.disp_cond_35"),
        (-1, "mhwi.operators.disp_cond_custom"),
    )]


def _rename_to_mod3_format(mesh_objs):
    """照搬 MHW Model Editor 的 Rename Meshes：Group_<g>_Sub_<n>__<材质名>。
    保留已能解析出的 group id，解析不到按 0 处理。"""
    group_index = {}
    for obj in mesh_objs:
        m = re.search(r"Group_(\d+)", obj.name)
        group_id = int(m.group(1)) if m else 0
        group_index.setdefault(group_id, 0)
        if obj.data.materials and obj.data.materials[0]:
            mat = obj.data.materials[0].name.split(".", 1)[0].strip()
        else:
            mat = "NO_MATERIAL"
        obj.name = f"Group_{group_id}_Sub_{group_index[group_id]}__{mat}"
        group_index[group_id] += 1


class MHWI_OT_SetMeshDisplayCondition(bpy.types.Operator):
    """设置选中网格的显示条件（写入物体名的 Group ID）"""
    bl_idname = "mhwi.set_mesh_display_condition"
    bl_label = "Set Mesh Display Condition"
    bl_options = {'REGISTER', 'UNDO'}

    preset: bpy.props.EnumProperty(
        name="Preset",
        items=_mhwi_display_condition_items,
        default=0,
    )
    group_id: bpy.props.IntProperty(
        name="Group ID", default=0, min=0, max=65535,
        description="Written into the Group_<N> part of the object name",
    )

    @classmethod
    def poll(cls, context):
        return poll_msg.selected_mesh(cls, context)

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.operators.set_display_condition_desc")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=320)

    def draw(self, context):
        col = self.layout.column()
        col.prop(self, "preset", text=T("mhwi.operators.disp_field_preset"))
        # Only surfaced under "Other" — showing a free number next to the preset
        # list reads as "any value works", but the game only honours these IDs
        if self.preset == "-1":
            col.prop(self, "group_id", text=T("mhwi.operators.disp_field_group_id"))

    def execute(self, context):
        # Selecting a preset syncs the number; CUSTOM (-1) leaves it alone
        if self.preset != "-1":
            self.group_id = int(self.preset)

        mesh_objs = [o for o in context.selected_objects if o.type == 'MESH']
        if not mesh_objs:
            self.report({'ERROR'}, T("mhwi.operators.disp_no_mesh"))
            return {'CANCELLED'}

        # ".001" duplicate suffixes need no special case: the trailing .+ of the
        # format regex covers them, and the group regex keeps everything after
        # the number untouched
        needs_rename = [o for o in mesh_objs if not _MOD3_NAME_RE.match(o.name)]
        renamed = 0
        if needs_rename:
            _rename_to_mod3_format(needs_rename)
            renamed = len(needs_rename)

        for obj in mesh_objs:
            obj.name = _MOD3_GROUP_RE.sub(
                lambda m: f"{m.group(1)}{self.group_id}{m.group(3)}", obj.name, count=1)

        msg = T("mhwi.operators.disp_done").format(n=len(mesh_objs), gid=self.group_id)
        if renamed:
            msg += T("mhwi.operators.disp_renamed_suffix").format(n=renamed)
        self.report({'INFO'}, msg)
        return {'FINISHED'}


# ==========================================
# 终末地面部顶点组改名 (Endfield -> MHWorld)
# ==========================================
# 对应表在 assets/facial_maps/endfield_to_mhwi.json，是作者手工标注的，与荒野那份
# (endfield_to_mhws.json) 各自独立 —— 两家的面部骨集合不同，实测也没有 1:1 的自动
# 对应，所以不能由一份推出另一份。见 core/facial_maps.py。
class MHWI_OT_EndfieldFaceRename(bpy.types.Operator):
    bl_idname = "mhwi.endfield_face_rename"
    bl_label = "Endfield Face Rename"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.operators.endfield_face_rename_desc")

    @classmethod
    def poll(cls, context):
        return poll_msg.selected_mesh(cls, context)

    def execute(self, context):
        with mesh_utils.object_mode(context):
            return self._execute(context)

    def _execute(self, context):
        pairs = facial_maps.load("endfield_to_mhwi")
        if not pairs:
            self.report({'ERROR'}, T("mhwi.operators.endfield_map_missing"))
            return {'CANCELLED'}
        total = 0
        for obj in context.selected_objects:
            if obj.type != 'MESH':
                continue
            for old_name, new_name in pairs:
                if weight_utils.rename_or_merge_vgroup(obj, old_name, new_name):
                    total += 1
        self.report({'INFO'}, T("mhwi.operators.endfield_processed").format(n=total))
        return {'FINISHED'}


# ==========================================
# 一键添加表情骨 (从原生角色骨架移植表情骨到目标骨架)
# ==========================================
# MHWI 的面部没有统一的根：头骨下直接并列挂着一百多根表情骨（眉、眼睑、嘴唇、
# 舌、牙……），所以把头骨的每个子级都当作一个移植根。不提供假头法——MHWI 骨名是
# 纯编号，没有哪根是"上眼睑"的名字信号，也没有实测过它的睑缘支点位置。
_MHWI_HEAD_BONE_ID = "004"


def _mhwi_bone_prefix(arm_obj):
    """目标骨架用的是 MhBone_ 还是 bonefunction_（mod3 导入有两种命名）。"""
    names = [b.name for b in arm_obj.data.bones]
    if any(n.startswith("MhBone_") for n in names):
        return "MhBone_"
    if any(n.startswith("bonefunction_") for n in names):
        return "bonefunction_"
    return None


class MHWI_OT_AddFacialBones(bpy.types.Operator):
    bl_idname = "mhwi.add_facial_bones"
    bl_label = "Add Facial Bones"
    bl_options = {'REGISTER', 'UNDO'}

    target_armature: bpy.props.EnumProperty(
        name="Skeleton",
        description="Select the skeleton to add facial bones to",
        items=bone_utils.get_armature_enum_items,
    )
    reference_character: bpy.props.EnumProperty(
        name="Reference Character",
        description="Select the reference character skeleton to source facial bones from",
        items=lambda self, ctx: ref_skeleton.get_reference_skeleton_items('mhwi', {
            "f_face000.fbx": T("mhwi.operators.facial_ref_female"),
            "m_face000.fbx": T("mhwi.operators.facial_ref_male"),
        }),
    )

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.operators.add_facial_bones_desc")

    @classmethod
    def poll(cls, context):
        return poll_msg.armature_in_scene(cls, context)

    def invoke(self, context, event):
        active = context.active_object
        if active and active.type == 'ARMATURE':
            self.target_armature = active.name
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        layout = self.layout
        note = layout.row()
        note.active = False
        note.label(text=T("mhwi.operators.facial_bones_warning"))
        keep = layout.row()
        keep.alert = True
        keep.label(text=T("mhwi.operators.facial_bones_keep_positions"), icon='ERROR')
        layout.separator()
        layout.prop(self, "target_armature", text=T("mhwi.operators.facial_target_armature"))
        layout.prop(self, "reference_character", text=T("core.re_chain_utils.reference_character"))

    def execute(self, context):
        target_arm = bpy.data.objects.get(self.target_armature)
        if target_arm is None or target_arm.type != 'ARMATURE':
            self.report({'WARNING'}, T("core.re_chain_utils.select_valid_armature"))
            return {'CANCELLED'}

        if not self.reference_character or self.reference_character == 'NONE':
            self.report({'ERROR'}, T("mhwi.operators.facial_no_reference"))
            return {'CANCELLED'}

        prefix = _mhwi_bone_prefix(target_arm)
        head_name = f"{prefix}{_MHWI_HEAD_BONE_ID}" if prefix else None
        if head_name is None or head_name not in target_arm.data.bones:
            self.report({'ERROR'}, T("mhwi.operators.facial_no_head_bone").format(
                bone=f"MhBone_{_MHWI_HEAD_BONE_ID}"))
            return {'CANCELLED'}

        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        ref_arm_obj = ref_skeleton.import_reference_armature('mhwi', self.reference_character)
        if ref_arm_obj is None:
            self.report({'ERROR'}, T("mhwi.operators.facial_ref_import_failed").format(
                name=self.reference_character))
            return {'CANCELLED'}

        try:
            # 参考骨架一律是 MhBone_ 命名；目标若是 bonefunction_，先对齐命名，
            # 否则按名字对齐和父级挂接都找不到对应骨骼
            if prefix != "MhBone_":
                for b in ref_arm_obj.data.bones:
                    if b.name.startswith("MhBone_"):
                        b.name = prefix + b.name[len("MhBone_"):]

            # 只让头骨及以上的骨骼参与对齐。表情骨本身要整体照搬参考的坐标，
            # 目标上同名的旧表情骨马上就会被清掉，不该反过来拉动参考
            bone_utils.align_armatures_by_name(
                target_arm, ref_arm_obj, mode='POS_ONLY',
                skip_fn=lambda n: n != head_name and not _is_head_ancestor(target_arm, n, head_name))

            ref_head = ref_arm_obj.data.bones.get(head_name)
            roots = [] if ref_head is None else [
                c.name for c in ref_head.children if not c.name.lower().endswith("_end")]
            created = facial_bones.graft_facial_bones(ref_arm_obj, target_arm, roots)
            if created == 0:
                self.report({'WARNING'}, T("mhwi.operators.facial_ref_empty").format(bone=head_name))
                return {'CANCELLED'}
        finally:
            # 参考骨架只用来取移植数据，用完即清除
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            ref_data = ref_arm_obj.data
            if ref_arm_obj.name in bpy.data.objects:
                bpy.data.objects.remove(ref_arm_obj, do_unlink=True)
            if ref_data.users == 0:
                bpy.data.armatures.remove(ref_data)

        bpy.context.view_layer.objects.active = target_arm
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        target_arm.select_set(True)

        self.report({'INFO'}, T("core.facial_bones.facial_bones_added").format(n=created))
        return {'FINISHED'}


def _is_head_ancestor(arm_obj, bone_name, head_name):
    """bone_name 是否在 head_name 的祖先链上（只对齐 脊柱→头 这一段，不碰面部）。"""
    head = arm_obj.data.bones.get(head_name)
    p = head.parent if head else None
    while p is not None:
        if p.name == bone_name:
            return True
        p = p.parent
    return False


# 注册所有类
classes = [
    MHWI_OT_AddFacialBones,
    MHWI_OT_AlignNonPhysics,
    MHWI_OT_PreprocessModel,
    MHWI_OT_AutoCreateChains,
    MHWI_RegionAssignment,
    MHWI_OT_SplitPhysicsBones,
    MHWI_OT_SetMeshDisplayCondition,
    MHWI_OT_EndfieldFaceRename,
]

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.mhwi_region_assignments = bpy.props.CollectionProperty(
        type=MHWI_RegionAssignment
    )
    # 是否要求玩家装解锁插件不在这里：它是插件偏好（__init__.MT_Preferences），永久保存

def unregister():
    del bpy.types.Scene.mhwi_region_assignments
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
