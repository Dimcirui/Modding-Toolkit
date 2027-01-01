"""
core/i18n_strings/core.py — bilingual STRINGS table for core/*.py.

Covers: core/standard_ops.py, core/pose_ops.py, core/editor_ops.py,
core/editor_props.py, core/mdf_tex_processor_base.py, core/mdf_generator_base.py,
core/mdf_material_convert_base.py.

Key naming convention: "core.<module_name_without_.py>.<short_purpose>".
Keys are namespaced per source module even where wording is repeated, so this
table stays a straightforward 1:1 mirror of "where does this string live".
"""

STRINGS = {

    # ══════════════════════════════════════════════════════════════════════
    # core/standard_ops.py
    # ══════════════════════════════════════════════════════════════════════

    # ── Operator bl_description (dynamic tooltip via description()) ────────
    "core.standard_ops.apply_standard_x_desc": {
        "EN": "Execute Standard X: merge weights and rename to base names",
        "ZH": "执行标准化 X：合并权重并重命名为基础名"},
    "core.standard_ops.apply_standard_y_desc": {
        "EN": "Execute Standard Y: convert base names to target game names",
        "ZH": "执行标准化 Y：将基础名转为目标游戏名"},
    "core.standard_ops.direct_convert_desc": {
        "EN": "Convert vertex groups of selected meshes to the target game format",
        "ZH": "将选中网格的顶点组转换成目标游戏的格式"},
    "core.standard_ops.universal_snap_desc": {
        "EN": "Align the body bones of the target game armature to the source preset bones (select target armature last)",
        "ZH": "将目标游戏骨架的身体骨骼对齐来源预设骨骼（后选要修改的目标骨架）"},
    "core.standard_ops.smart_graft_desc": {
        "EN": "Graft the source armature's physics bones onto the target.\n"
              "A dialog picks the clean-ups: drop helper bones, halve chains, resolve branches, "
              "add tail (_End) bones; for MHWI also the skirt's front chain and the slot estimate.\n"
              "Grafted bones are disconnected and point straight up (Z+).",
        "ZH": "把来源骨架的物理骨移植到目标骨架。\n"
              "弹窗里选择要用的优化：剔除辅助骨、简化物理链（折半）、处理支链、添加尾骨骼；"
              "MHWI 另有拆除裙子正前物理链和名额估算。\n"
              "移植的骨骼断开连接，统一竖直向上 (Z+)。"},
    "core.standard_ops.merge_physics_weights_desc": {
        "EN": "Merge physics bone vertex group weights into their nearest base bone (determined by X preset).\n"
              "For downgrade scenarios where physics is unsupported or unneeded",
        "ZH": "将物理骨骼的顶点组权重合并到其最近的基础骨骼上 (通过 X 预设判断)。\n用于不需要物理效果或目标游戏不支持物理的降级场景"},
    "core.standard_ops.rename_bones_desc": {
        "EN": "Rename base bones on the armature from source name (X) to target game name (Y).\n"
              "For manual alignment workflows: renamed bones match the target game for easier alignment and data transfer",
        "ZH": "将骨架上的基础骨骼名从来源名 (X) 改为目标游戏名 (Y)。\n用于手动对齐工作流: 改名后骨骼名与目标游戏一致, 方便手动对齐和数据传递"},
    "core.standard_ops.remove_non_base_desc": {
        "EN": "Delete all non-base bones in the armature (determined by X preset).\n"
              "Recommended to run Downgrade Physics Weights first",
        "ZH": "删除骨架中所有非基础骨骼 (通过 X 预设判断)。\n建议先执行物理权重降级再使用此功能"},
    "core.standard_ops.set_bone_visibility_desc": {
        "EN": "Control bone visibility by mode (All / Base Only / Physics Only); the latter two require loading the X preset",
        "ZH": "按模式控制骨骼可见性（全显 / 仅基础骨 / 仅物理骨），后两者需加载 X 预设"},
    "core.standard_ops.refresh_colors_desc": {
        "EN": "Refresh physics bone color marks based on the bone's chain_role custom property",
        "ZH": "根据骨骼的 chain_role 自定义属性刷新物理骨骼的颜色标记"},
    "core.standard_ops.mark_main_continue_desc": {
        "EN": "Mark selected bones as main chain continue (chain_role = main_continue) and color them amber gold.\n"
              "At forks, mark which child bone continues the main chain; unmarked children will be treated as branch heads",
        "ZH": "将选中骨骼标记为主链延伸 (chain_role = main_continue)，并染为琥珀金色。\n在分叉处标记哪个子骨是主链方向，未标记的子骨将被视为支链头"},
    "core.standard_ops.clear_chain_role_desc": {
        "EN": "Clear the chain_role mark on selected bones, reverting them to regular body bones (deep blue)",
        "ZH": "清除选中骨骼的 chain_role 标记，恢复为普通体骨（深蓝色）"},
    "core.standard_ops.merge_into_parent_desc": {
        "EN": "Merge into the parent: the bone's vertex weights go to its parent bone and the bone is deleted.\n"
              "Armature in Pose/Edit Mode: works on the selected bones.\n"
              "Mesh active: works on its active vertex group -- the bone of that name in the armature the mesh is\n"
              "parented to, or else the one its Armature modifier uses.\n"
              "For cleaning up functional root bones (connector bones without physics simulation, such as hair_root)",
        "ZH": "合并到父级：把骨骼的顶点权重并进它的父骨，并删除这根骨骼。\n"
              "骨架在姿态/编辑模式：处理选中的骨骼。\n"
              "活动物体是网格：处理它的活动顶点组——在网格的父级骨架（没有就用姿态修改器绑的骨架）里找同名骨骼。\n"
              "用于清理功能性根骨（如 hair_root 等无物理模拟的连接器骨骼）"},
    "core.standard_ops.merge_no_active_vgroup": {
        "EN": "This mesh has no active vertex group", "ZH": "这个网格没有活动顶点组"},
    "core.standard_ops.merge_mesh_needs_armature": {
        "EN": "Bind the mesh to an armature first!", "ZH": "请先给网格绑定一个骨架！"},
    "core.standard_ops.merge_vgroup_no_bone": {
        "EN": "Armature {armature} has no bone named {group}",
        "ZH": "骨架 {armature} 里没有名为 {group} 的骨骼"},
    "core.standard_ops.merge_armature_hidden": {
        "EN": "Armature {armature} is hidden; unhide it first",
        "ZH": "骨架 {armature} 被隐藏了，请先取消隐藏"},

    # ── Shared error / status fragments ─────────────────────────────────────
    "core.standard_ops.correctives_merged": {
        "EN": "{n} pose-driven corrective bone(s) merged into their parents. Rest pose "
              "and rigid following are unchanged (exactly, not approximately), but the "
              "corrective motion itself needs the source game's driver data and does "
              "not transfer",
        "ZH": "{n} 根姿态驱动修正骨已并入父骨。静止姿态与刚性跟随**完全不变**"
              "（是恒等，不是近似），但修正运动本身需要源游戏的驱动数据，不会跟过来"},
    "core.standard_ops.correctives_heavy": {
        "EN": "{n} of them carry an unusually large share of the weight, so they may "
              "not be correctives at all despite the name; merging them is still exact, "
              "but worth a look: {names}",
        "ZH": "其中 {n} 根的权重占比异常大，可能名字撞上了、实际担着主要形变；"
              "并入父骨仍然是精确的，但值得看一眼：{names}"},
    "core.standard_ops.correctives_suspect": {
        "EN": "{n} bone(s) look like correctives by name but not by structure (they "
              "have children, an unmapped parent, or too much weight), so they were "
              "left alone: {names}",
        "ZH": "{n} 根骨名字像修正骨但结构不像（有子骨、父骨未映射、或权重足迹过大），"
              "已原样保留，未按修正骨处置：{names}"},
    "core.standard_ops.normalize_weights_desc": {
        "EN": "Normalize bone-deform vertex weights to 1 per vertex. Run this before "
              "any weight painting: a vertex whose weights do not sum to 1 looks fine "
              "(Blender and the exporters both divide by the sum), but painting on it "
              "makes Auto Normalize scale the leftovers up, turning invisible residue "
              "into visible influences",
        "ZH": "把骨骼形变权重逐顶点归一化到 1。请在任何刷权重动作之前执行："
              "总和不为 1 的顶点看不出异常（Blender 与导出器都会先除以总和），但一旦"
              "在上面刷一笔，Auto Normalize 会把残留按比例放大，幽灵权重就从看不见"
              "变成看得见的错误影响"},
    "core.standard_ops.normalize_weights_done": {
        "EN": "Normalized {fixed} of {verts} vertices across {meshes} mesh(es); "
              "worst sum before was {worst} on {name}",
        "ZH": "已归一化 {meshes} 个网格中 {verts} 个顶点里的 {fixed} 个；"
              "归一化前偏差最大的是 {name} 上的 {worst}"},
    "core.standard_ops.normalize_weights_clean": {
        "EN": "All {verts} vertices across {meshes} mesh(es) already sum to 1",
        "ZH": "{meshes} 个网格共 {verts} 个顶点，权重总和本来就是 1"},
    "core.standard_ops.normalize_weights_unweighted": {
        "EN": "{n} vertex(es) have no deform weight at all and cannot be normalized "
              "-- they will stay at rest",
        "ZH": "另有 {n} 个顶点完全没有形变权重，归一化救不了（0/0），它们会留在原地"},
    "core.standard_ops.normalize_weights_no_mesh": {
        "EN": "No mesh is attached to this armature",
        "ZH": "该骨架下没有网格"},
    "core.standard_ops.normalize_weights_mmd_junk": {
        "EN": "Removed {n} mmd_edge_scale/mmd_vertex_order group(s) "
              "that do not belong to any bone",
        "ZH": "另外删除了 {n} 个不属于任何骨骼的 mmd_edge_scale/mmd_vertex_order 顶点组"},
    "core.standard_ops.preset_load_failed": {"EN": "Preset load failed", "ZH": "预设加载失败"},
    "core.standard_ops.cannot_load_y_preset": {"EN": "Cannot load Y preset", "ZH": "无法加载 Y 预设"},
    "core.standard_ops.cannot_load_x_preset": {"EN": "Cannot load X preset", "ZH": "无法加载 X 预设"},
    "core.standard_ops.select_at_least_one_mesh_paren": {
        "EN": "Please select at least one mesh", "ZH": "请至少选中一个网格 (Mesh)"},
    "core.standard_ops.select_at_least_one_mesh": {
        "EN": "Please select at least one mesh", "ZH": "请至少选中一个网格"},
    "core.standard_ops.direct_convert_auto_conflict": {
        "EN": "Cannot auto-detect both presets for Rename Vertex Groups (X+Y): the operation targets meshes, "
              "which have no independent target armature to identify the Y preset. Please select one of the presets manually",
        "ZH": "重命名顶点组 (X+Y) 无法同时自动识别两个预设，因为操作对象为网格，没有独立的目标骨架来识别 Y 预设。请手动选择其中一个预设"},
    "core.standard_ops.source_preset_x_prefix": {"EN": "Source Preset (X): ", "ZH": "来源预设 (X): "},
    "core.standard_ops.target_preset_y_prefix": {"EN": "Target Preset (Y): ", "ZH": "目标预设 (Y): "},
    "core.standard_ops.no_common_mapping": {
        "EN": "No common bone mappings between X and Y presets", "ZH": "X与Y预设之间没有共同的骨骼映射"},
    "core.standard_ops.snap_selection_error": {
        "EN": "Operation error: please select source armature (X) first, then Ctrl-select target armature (Y)",
        "ZH": "操作对象错误: 请先选中源骨架(X)，再按住Ctrl选中目标骨架(Y)"},
    "core.standard_ops.graft_no_target_arm": {
        "EN": "Operation failed: please select the In armature first, then Ctrl-select the Out armature (Out must be the active yellow object)",
        "ZH": "操作失败：请先选择 In 骨架，再 Ctrl 加选 Out 骨架(Out需为黄色激活状态)"},
    "core.standard_ops.graft_no_source_arm": {
        "EN": "Operation failed: source (In) armature not found", "ZH": "操作失败：未找到来源(In)骨架"},
    "core.standard_ops.cannot_load_source_in": {"EN": "Cannot load source preset (In)", "ZH": "无法加载源预设 (In)"},
    "core.standard_ops.cannot_load_target_out": {"EN": "Cannot load target preset (Out)", "ZH": "无法加载目标预设 (Out)"},
    "core.standard_ops.no_physics_bones_detected": {"EN": "No physics bones detected", "ZH": "未检测到物理骨骼"},
    "core.standard_ops.select_armature_first": {"EN": "Please select an armature first", "ZH": "请先选中一个骨架"},
    "core.standard_ops.mesh_no_armature": {
        "EN": "Selected meshes have no bound armature", "ZH": "选中的网格没有绑定骨架"},
    "core.standard_ops.no_physics_vgroups": {
        "EN": "No physics bone vertex groups detected", "ZH": "未检测到物理骨骼的顶点组"},
    "core.standard_ops.rename_bones_auto_conflict": {
        "EN": "Cannot auto-detect both presets for Rename Base Bones (X+Y): the operation targets a single armature, "
              "so X and Y cannot be distinguished. Please select one of the presets manually",
        "ZH": "基础骨骼改名 (X+Y) 无法同时自动识别两个预设，因为操作对象为单一骨架，无法区分 X 和 Y。请手动选择其中一个预设"},
    "core.standard_ops.no_bones_need_rename": {
        "EN": "No bones need renaming (source and target names already match)",
        "ZH": "没有需要改名的骨骼 (来源和目标名称已一致)"},
    "core.standard_ops.no_bones_to_remove": {"EN": "No bones to remove", "ZH": "没有需要剔除的骨骼"},
    "core.standard_ops.cannot_recognize_base_bones": {
        "EN": "Cannot recognize base bones, please select a preset manually",
        "ZH": "无法识别基础骨骼，请手动选择预设"},
    "core.standard_ops.cannot_load_auto_detected": {
        "EN": "Cannot load the auto-detected preset", "ZH": "无法加载自动识别的预设"},
    "core.standard_ops.auto_detect_failed_x": {
        "EN": "Could not auto-detect a preset; please select the X preset manually",
        "ZH": "未能自动识别预设，请手动选择 X 预设"},
    "core.standard_ops.colors_refreshed": {"EN": "Bone colors refreshed", "ZH": "骨骼颜色已刷新"},
    "core.standard_ops.select_bones_in_pose_mode": {
        "EN": "Please select bones in Pose Mode", "ZH": "请在姿态模式下选中骨骼"},
    "core.standard_ops.pose_or_edit_mode_required": {
        "EN": "Please operate in Pose Mode or Edit Mode", "ZH": "请在姿态模式或编辑模式下操作"},
    "core.standard_ops.no_valid_parent_bone": {
        "EN": "Selected bones have no valid parent bone", "ZH": "选中的骨骼没有可用的父骨骼"},

    # ── Template report messages ────────────────────────────────────────────
    "core.standard_ops.standardize_done": {
        "EN": "Standardization complete: renamed {rename} bone(s), cleaned {clean} auxiliary bone(s)",
        "ZH": "标准化完成: 重命名 {rename} 根, 清理 {clean} 根辅助骨"},
    "core.standard_ops.direct_convert_done": {
        "EN": "Done: updated vertex groups in {n} mesh(es)", "ZH": "处理完成: 已更新 {n} 个网格的顶点组"},
    "core.standard_ops.trunk_by_position": {
        "EN": "Torso weights were assigned by position along the spine and neck: {rows}",
        "ZH": "躯干权重按在脊椎与颈上的位置分配: {rows}"},
    "core.standard_ops.twist_resampled": {
        "EN": "{n} twist bone(s) the target cannot name were distributed over the surviving chain by position",
        "ZH": "{n} 根目标叫不出名字的扭转骨已按位置分配给同段留下的骨骼"},
    "core.standard_ops.twist_clamped": {
        "EN": "{n} twist bone(s) fell outside the target chain and were clamped; residual roll: {names}",
        "ZH": "{n} 根扭转骨落在目标链之外, 已钳到最近端, 残余滚转: {names}"},
    "core.standard_ops.twist_no_target": {
        "EN": "{n} segment(s) have no twist bone the target can name; those bones merge into the segment bone as before: {names}",
        "ZH": "{n} 个骨段在目标里一根扭转骨都叫不出名字, 这些骨仍按旧行为并入段骨: {names}"},
    "core.standard_ops.aux_no_target": {
        "EN": "{n} auxiliary slot(s) have no bone in the target preset and keep their standard name: {names}",
        "ZH": "{n} 个辅助骨槽位在目标预设里没有对应骨骼, 仍保持标准名: {names}"},
    "core.standard_ops.aux_folded_back": {
        "EN": "{n} auxiliary slot(s) missing in the target game were merged into their parent bone: {names}",
        "ZH": "{n} 个辅助骨槽位目标游戏没有, 已并入其父骨段: {names}"},
    "core.standard_ops.snap_done": {
        "EN": "Armature snap complete: {n} bone(s)", "ZH": "骨架对齐完成: {n} 根骨骼"},
    "core.standard_ops.graft_done": {
        "EN": "Graft complete: processed {n} bone(s) (including auto-generated end bones)",
        "ZH": "移植完成: 处理 {n} 根骨骼 (含自动生成的末端骨)"},
    "core.standard_ops.graft_excluded_merged": {
        "EN": "{n} excluded control bone(s) carried weights; merged into the nearest mapped parent instead of grafting: {names}",
        "ZH": "{n} 根被排除的控制骨带有权重，未移植，权重已并入最近的映射父骨: {names}"},
    "core.standard_ops.graft_fork_summary": {
        "EN": "MHWI fork handling: dropped {stubs} empty chain root(s) / light trunk(s), picked {auto_continue} continuation(s), kept {branch_forks} fork(s) as branch chains",
        "ZH": "MHWI 分叉处理: 删除 {stubs} 个空链首/很轻的主干，自动选定 {auto_continue} 处主链延续，{branch_forks} 处分叉保留为分支链"},
    "core.standard_ops.graft_unlocked_plugin": {
        "EN": "Use the \"Remove Physics Limit\" plugin (arm / wst / leg same as body)",
        "ZH": "使用「解除物理上限」插件（arm / wst / leg 与 body 等同）"},
    "core.standard_ops.graft_dissolve_centre": {
        "EN": "Remove the skirt's front chain (weights to the chains beside it)",
        "ZH": "拆除裙子正前物理链（权重分给左右两条链）"},
    "core.standard_ops.graft_dissolve_centre_named": {
        "EN": "Remove the skirt's front chain: {names}",
        "ZH": "拆除裙子正前物理链: {names}"},
    "core.standard_ops.graft_decimate": {
        "EN": "Simplify chains (halve: keep ends, drop every other bone)",
        "ZH": "简化物理链（折半：保留首尾，隔一根删一根）"},
    "core.standard_ops.graft_drop_helpers": {
        "EN": "Drop helper bones (no weight anywhere in their subtree)",
        "ZH": "剔除辅助骨（整条都没有权重的骨骼）"},
    "core.standard_ops.graft_resolve_forks": {
        "EN": "Resolve branches (drop empty roots, continue the main branch)",
        "ZH": "处理支链（删掉空的根骨，识别主链延续）"},
    "core.standard_ops.graft_add_end": {
        "EN": "Add tail bones (_End)", "ZH": "添加尾骨骼（_End）"},
    "core.standard_ops.graft_count": {
        "EN": "{n} physics bones will be grafted ({e} of them tail bones)",
        "ZH": "将移植 {n} 根物理骨骼（其中尾骨骼 {e} 根）"},
    "core.standard_ops.graft_budget_header": {
        "EN": "Estimated MHWI slots (base skeleton {base} bones):",
        "ZH": "MHWI 名额估算（本体 {base} 根骨）："},
    "core.standard_ops.graft_slot_physics": {
        "EN": "(physics {n}/{cap}, tail {t}/{cap_t})",
        "ZH": "(物理 {n}/{cap}，末端 {t}/{cap_t})"},
    "core.standard_ops.graft_budget_line": {
        "EN": "Estimated slots: {slots}",
        "ZH": "名额估算: {slots}"},
    "core.standard_ops.graft_budget_over": {
        "EN": "{n} bone(s) fit in no slot",
        "ZH": "还有 {n} 根骨放不下"},
    "core.standard_ops.graft_budget_fits": {
        "EN": "Everything fits",
        "ZH": "全部放得下"},
    "core.standard_ops.graft_helpers_note": {
        "EN": "{n} helper bone(s) without any weight will not be grafted",
        "ZH": "{n} 根整条都没权重的辅助骨不移植"},
    "core.standard_ops.graft_simplify_summary": {
        "EN": "Simplify: {helpers} helper bone(s) not grafted, {centre} centre chain(s) dissolved, {decimated} bone(s) decimated",
        "ZH": "精简: {helpers} 根辅助骨不移植，拆掉 {centre} 条中央链，抽稀删掉 {decimated} 根"},
    "core.standard_ops.graft_fork_skipped": {
        "EN": "{n} second-level branch(es) get no chain (bones and weights kept, physics-free): {names}",
        "ZH": "{n} 处第二层分支不生成链（骨骼与权重保留，无物理）: {names}"},
    "core.standard_ops.merge_physics_done": {
        "EN": "Physics weight downgrade complete: merged {groups} physics vertex group(s) across {meshes} mesh(es)",
        "ZH": "物理权重降级完成: 在 {meshes} 个网格上合并了 {groups} 个物理顶点组"},
    "core.standard_ops.renamed_to_target_done": {
        "EN": "Renamed {n} bone(s) to target game names", "ZH": "已将 {n} 根骨骼改名为目标游戏名"},
    "core.standard_ops.removed_non_base_bones": {
        "EN": "Removed {n} non-base bone(s)", "ZH": "已剔除 {n} 根非基础骨骼"},
    "core.standard_ops.bone_display_status": {
        "EN": "Bone display: {mode}", "ZH": "骨骼显示: {mode}"},
    "core.standard_ops.auto_detect_fallback": {
        "EN": "Could not auto-detect the target game preset; falling back to source preset [{name}] — consider switching manually",
        "ZH": "未能自动识别目标游戏预设，回退至来源预设 [{name}]，建议手动切换"},
    "core.standard_ops.refreshed_n_bones": {"EN": "Refreshed {n} bone(s)", "ZH": "已刷新 {n} 根骨骼"},
    "core.standard_ops.auto_detected_suffix": {
        "EN": " (auto-detected preset: {name})", "ZH": "（自动识别预设：{name}）"},
    "core.standard_ops.marked_main_continue": {
        "EN": "Marked {n} bone(s) as main continue", "ZH": "已标记 {n} 根骨骼为主链延伸"},
    "core.standard_ops.cleared_chain_role": {
        "EN": "Cleared chain role mark from {n} bone(s)", "ZH": "已清除 {n} 根骨骼的链角色标记"},
    "core.standard_ops.merged_into_parent": {
        "EN": "Merged {n} bone(s) into parent", "ZH": "已合并 {n} 根骨骼到父骨"},

    # ── bone_view_mode EnumProperty items (get_bone_view_mode_items callback) ─
    "core.standard_ops.mode_all": {"EN": "Show All", "ZH": "全显"},
    "core.standard_ops.mode_all_desc": {"EN": "Show all bones", "ZH": "显示所有骨骼"},
    "core.standard_ops.mode_base": {"EN": "Base Bones Only", "ZH": "仅基础骨"},
    "core.standard_ops.mode_base_desc": {
        "EN": "Hide physics bones, show only preset base bones", "ZH": "隐藏物理骨，只显示预设基础骨"},
    "core.standard_ops.mode_physics": {"EN": "Physics Bones Only", "ZH": "仅物理骨"},
    "core.standard_ops.mode_physics_desc": {
        "EN": "Hide base bones, show only physics bones", "ZH": "隐藏基础骨，只显示物理骨"},

    # ══════════════════════════════════════════════════════════════════════
    # core/pose_ops.py
    # ══════════════════════════════════════════════════════════════════════

    "core.pose_ops.no_record": {"EN": "No records", "ZH": "无记录"},

    "core.pose_ops.mmd_a_to_tpose_desc": {
        "EN": "Non-RE sources (MMD, VRChat, Endfield ...): turn the upper arm, forearm and hand "
              "each onto horizontal, measured on this armature. Bones are found with the Skeleton "
              "Converter's source preset (on Auto: detected, else MMD)",
        "ZH": "非 RE 来源（MMD、VRChat、终末地等）：按当前骨架实测，把上臂、前臂、手逐段转到水平。"
              "按骨架转换的来源预设找骨（自动时先识别，识别不出按 MMD）"},
    "core.pose_ops.ree_to_tpose_desc": {
        "EN": "RE Engine only: reset limb bone rotation matrices to T-Pose. Auto-detects the game from a private, "
              "built-in bone list (Wilds / RE4R / RE9 / SF6 / MHRS / DMC5) -- no preset selection needed",
        "ZH": "RE Engine 专用: 重置肢体骨骼旋转矩阵为 T-Pose。从内置的私有骨架名单里自动识别游戏"
              "（支持荒野/生化4重制/生化9/街霸6/崛起/鬼泣5），不需要选择预设"},
    "core.pose_ops.record_transform_desc": {
        "EN": "Record relative transform: select A-pose armature first, then Ctrl-select B-pose armature, "
              "compute and save A->B transform",
        "ZH": "录制相对变换: 先选 A 姿态骨架，再 Ctrl 选 B 姿态骨架，计算并保存 A->B 的变换"},
    "core.pose_ops.apply_forward_desc": {
        "EN": "Apply transform forward (A->B): convert selected armature from A-pose to B-pose",
        "ZH": "正向应用变换 (A->B): 将选中骨架从 A 姿态转换为 B 姿态"},
    "core.pose_ops.apply_inverse_desc": {
        "EN": "Apply transform inverse (B->A): convert selected armature from B-pose back to A-pose",
        "ZH": "逆向应用变换 (B->A): 将选中骨架从 B 姿态转换回 A 姿态"},
    "core.pose_ops.delete_preset_desc": {
        "EN": "Delete the selected transform record", "ZH": "删除选中的变换记录"},

    "core.pose_ops.select_armature_first": {"EN": "Please select an armature first", "ZH": "请先选中一个骨架"},
    "core.pose_ops.cannot_load_armature_preset": {
        "EN": "Cannot load armature preset", "ZH": "无法加载骨架预设"},
    "core.pose_ops.upperarm_not_found": {"EN": "Upper arm bones not found", "ZH": "未找到上臂骨骼"},
    "core.pose_ops.ree_game_not_recognized": {
        "EN": "Could not recognize a supported RE Engine game from this armature's bone names "
              "(supports Wilds / RE4R / RE9 / SF6 / MHRS / DMC5)",
        "ZH": "未能从骨骼名识别出受支持的 RE Engine 游戏（支持荒野/生化4重制/生化9/街霸6/崛起/鬼泣5）"},
    "core.pose_ops.ree_to_tpose_nothing": {
        "EN": "This is a partial RE Engine skeleton (face / hair / accessory) with none of the limb "
              "bones the T-pose conversion adjusts - nothing to convert, left unchanged",
        "ZH": "这是残缺的 RE Engine 部件骨架（脸/头发/饰品），不含任何需要转 T-pose 的四肢骨，"
              "无需转换，已保持原样"},
    "core.pose_ops.record_name_label": {"EN": "Name", "ZH": "名称"},
    "core.pose_ops.record_name_desc": {
        "EN": "Filename for the saved transform record (e.g. MMD A-Pose to T-Pose)",
        "ZH": "保存的变换记录文件名 (例: MMD A-Pose到T-Pose)"},
    "core.pose_ops.record_transform_hint": {
        "EN": "Select the A-pose armature first, then Ctrl-select the B-pose armature",
        "ZH": "先选 A 姿态骨架, 再 Ctrl 选 B 姿态骨架"},
    "core.pose_ops.select_two_armatures": {
        "EN": "Please select two armatures: A-pose first, then Ctrl-select B-pose",
        "ZH": "请选中两个骨架: 先选 A 姿态, 再 Ctrl 选 B 姿态"},
    "core.pose_ops.name_cannot_be_empty": {"EN": "Name cannot be empty", "ZH": "名称不能为空"},
    "core.pose_ops.ensure_two_armatures": {
        "EN": "Please make sure two armature objects are selected", "ZH": "请确保选中了两个骨架对象"},
    "core.pose_ops.no_common_bones": {
        "EN": "The two armatures have no bones with the same name", "ZH": "两个骨架没有同名骨骼"},
    "core.pose_ops.poses_nearly_identical": {
        "EN": "The two armatures have nearly identical poses; no significant transform to record",
        "ZH": "两个骨架的姿态几乎相同, 没有显著变换可记录"},
    "core.pose_ops.no_transform_selected": {"EN": "No transform record selected", "ZH": "未选择变换记录"},
    "core.pose_ops.file_not_found": {"EN": "File does not exist: {name}", "ZH": "文件不存在: {name}"},
    "core.pose_ops.read_failed": {"EN": "Read failed: {err}", "ZH": "读取失败: {err}"},
    "core.pose_ops.no_transform_data": {"EN": "No transform data in record file", "ZH": "记录文件中没有变换数据"},
    "core.pose_ops.no_matching_bones": {
        "EN": "No matching bones found between armature and transform record (check armature preset)",
        "ZH": "骨架与变换记录之间找不到对应的骨骼 (请检查骨架预设)"},
    "core.pose_ops.save_failed": {"EN": "Save failed: {err}", "ZH": "保存失败: {err}"},
    "core.pose_ops.deleted": {"EN": "Deleted: {name}", "ZH": "已删除: {name}"},
    "core.pose_ops.delete_failed": {"EN": "Delete failed: {err}", "ZH": "删除失败: {err}"},

    "core.pose_ops.mmd_a_to_tpose_done": {
        "EN": "A to T-Pose complete ({preset}): {bones} arm segment(s), {meshes} mesh(es)",
        "ZH": "A转Tpose完成（{preset}）：{bones} 段手臂，{meshes} 个网格"},
    "core.pose_ops.a_to_t_ree_source": {
        "EN": "The source is an RE Engine skeleton: use REE to T-Pose",
        "ZH": "来源是 RE Engine 骨架，请用 REE转Tpose"},
    "core.pose_ops.ree_to_tpose_done": {
        "EN": "REE to T-Pose complete ({game}): {bones} bone(s), {meshes} mesh(es)",
        "ZH": "REE转Tpose完成 ({game}): {bones} 根骨骼, {meshes} 个网格"},
    "core.pose_ops.recorded_transform": {
        "EN": "Recorded transforms for {n} bone(s) -> {filename}", "ZH": "已录制 {n} 根骨骼的变换 -> {filename}"},
    "core.pose_ops.level_no_inverse": {
        "EN": "This preset levels the arms by measuring the model; it has no reverse. Use Undo instead",
        "ZH": "这个预设按模型实测把手臂转平，没有逆向；要恢复请撤销"},
    "core.pose_ops.transform_done": {
        "EN": "Transform complete ({direction}): {bones} bone(s), {meshes} mesh(es)",
        "ZH": "变换完成 ({direction}): {bones} 根骨骼, {meshes} 个网格"},

    # ══════════════════════════════════════════════════════════════════════
    # core/editor_ops.py
    # ══════════════════════════════════════════════════════════════════════

    "core.editor_ops.init_editor_desc": {
        "EN": "Initialize the preset editor list", "ZH": "初始化预设编辑器列表"},
    "core.editor_ops.pick_bone_desc": {
        "EN": "Fill the specified slot with the currently selected bone "
              "(or the bone matching the active vertex group)",
        "ZH": "将当前选中的骨骼（或激活顶点组对应的骨骼）填入指定槽位"},
    "core.editor_ops.clear_slot_desc": {"EN": "Clear slot contents", "ZH": "清除槽位内容"},
    "core.editor_ops.mirror_mapping_desc": {
        "EN": "Mirror left-side mapping rules to the right side", "ZH": "将左侧映射规则镜像到右侧"},
    "core.editor_ops.save_preset_desc": {
        "EN": "Save preset JSON (saves as X or Y preset depending on edit mode)",
        "ZH": "保存预设 JSON（根据编辑模式保存为 X 或 Y 预设）"},
    "core.editor_ops.load_preset_desc": {
        "EN": "Load the selected preset into the editor for modification", "ZH": "读取选中的预设到编辑器中进行修改"},
    "core.editor_ops.delete_preset_desc": {
        "EN": "Delete the currently selected preset file", "ZH": "删除当前选中的预设文件"},
    "core.editor_ops.open_folder_desc": {
        "EN": "Open the folder containing the current preset in the file manager",
        "ZH": "在文件管理器中打开当前预设所在的文件夹"},
    "core.editor_ops.convert_preset_desc": {
        "EN": "Copy the current preset to the other type's directory (X→Y or Y→X), appending a conversion marker to the filename",
        "ZH": "复制当前预设到另一类型目录（X→Y 或 Y→X），文件名加转换标记"},

    "core.editor_ops.editor_reset": {"EN": "Editor has been reset", "ZH": "编辑器已重置"},
    "core.editor_ops.no_active_vgroup": {"EN": "No active vertex group", "ZH": "没有激活的顶点组"},
    "core.editor_ops.no_bound_armature": {
        "EN": "Cannot find a bound armature; make sure the mesh has an Armature modifier",
        "ZH": "找不到绑定骨架，请确认网格有 Armature 修改器"},
    "core.editor_ops.vgroup_no_matching_bone": {
        "EN": "Vertex group '{name}' has no matching bone in the armature, skipped",
        "ZH": "顶点组 '{name}' 在骨架中没有同名骨骼，跳过"},
    "core.editor_ops.enter_pose_or_edit_mode": {
        "EN": "Please enter Pose/Edit mode to select bones, or activate a vertex group in Weight Paint mode",
        "ZH": "请进入 Pose / Edit 模式选择骨骼，或在权重绘制模式下激活顶点组"},
    "core.editor_ops.no_bones_selected": {"EN": "No bones selected", "ZH": "没有选中任何骨骼"},
    "core.editor_ops.batch_added_aux_bones": {
        "EN": "Batch added {n} auxiliary bone(s)", "ZH": "已批量添加 {n} 个辅助骨"},
    "core.editor_ops.no_new_bones_added": {
        "EN": "No new bones added (possibly duplicates or the main bone was reselected)",
        "ZH": "未添加任何新骨骼 (可能是重复或选重了主骨)"},
    "core.editor_ops.cannot_determine_active_bone": {
        "EN": "Cannot determine active bone, please click a specific bone", "ZH": "无法确定活动骨骼，请点击具体的一根骨骼"},
    "core.editor_ops.mirror_done": {
        "EN": "Smart mirror complete: updated {n} item(s)", "ZH": "智能镜像完成: 更新 {n} 项"},
    "core.editor_ops.list_empty_not_saved": {"EN": "List is empty, nothing saved", "ZH": "列表为空，未保存"},
    "core.editor_ops.preset_saved": {
        "EN": "{kind} preset saved: {filename}", "ZH": "{kind} 预设已保存: {filename}"},
    "core.editor_ops.save_failed": {"EN": "Save failed: {err}", "ZH": "保存失败: {err}"},
    "core.editor_ops.no_preset_selected": {"EN": "No preset selected", "ZH": "未选择任何预设"},
    "core.editor_ops.cannot_load_file": {"EN": "Cannot load file: {name}", "ZH": "无法加载文件: {name}"},
    "core.editor_ops.preset_loaded": {
        "EN": "Successfully loaded {kind} preset: {name} ({n} mapping(s))",
        "ZH": "成功加载{kind}预设: {name} ({n} 个映射)"},
    "core.mhwi_batch_port.step_raised": {
        "EN": "A step of this part failed with an error; see the system console",
        "ZH": "这个部位有一步出错了，详情见系统控制台"},
    # ── core/bone_utils.py: the skeleton preset dropdowns ──
    "core.bone_utils.auto_detect": {"EN": "Auto Detect", "ZH": "自动识别"},
    "core.bone_utils.auto_detect_desc": {
        "EN": "Pick the preset that covers the most of this armature's bones",
        "ZH": "根据骨架骨骼覆盖率自动选择最匹配的预设"},
    "core.bone_utils.cat_monster_hunter": {"EN": "Monster Hunter", "ZH": "怪猎系"},
    "core.bone_utils.cat_re_engine": {"EN": "Capcom RE Engine", "ZH": "Capcom RE引擎"},
    "core.bone_utils.cat_generic": {"EN": "Generic Platforms", "ZH": "通用平台"},
    "core.bone_utils.cat_other": {"EN": "Other Games", "ZH": "其他游戏"},
    "core.bone_utils.load_preset": {"EN": "Load the {name} preset", "ZH": "加载 {name} 预设"},
    "core.bone_utils.no_presets": {"EN": "No preset files", "ZH": "无预设文件"},
    "core.bone_utils.no_folder": {"EN": "Preset folder not found", "ZH": "未找到文件夹"},
    "core.bone_utils.no_folder_desc": {"EN": "Check the addon's assets folder", "ZH": "请检查 assets 目录"},
    "core.bone_utils.no_armature": {"EN": "No armature available", "ZH": "无可用骨架"},
    "core.re_chain_utils.stale_heads": {
        "EN": "{n} marked chain heads are not physics bones under the import preset, no chain made: {bones}",
        "ZH": "{n} 根标记为链首的骨在当前导入预设下不是物理骨，未创建链：{bones}"},
    "core.re_chain_utils.static_hubs": {
        "EN": "{n} bones shared by several chains stay static, each chain starts below them: {bones}",
        "ZH": "{n} 根多条链共同的父骨保持静止，各链从其子骨开始：{bones}"},
    "core.re_chain_utils.too_many_chains": {
        "EN": "{n} chains ({existing} already in the collection) -- a .chain/.chain2 holds at "
              "most {limit}. Mark fewer chain heads",
        "ZH": "共 {n} 条链（集合里已有 {existing} 条）——.chain/.chain2 最多只能放 {limit} 条。"
              "请少标一些链头"},
    # RE4 / RE9 / Onimusha batch export summary
    "core.export.done_with_fail": {
        "EN": "Done: {exported} exported, {failed} failed, {skipped} skipped (see the console)",
        "ZH": "完成: 导出 {exported}, 失败 {failed}, 跳过 {skipped}（详见控制台）"},
    "core.export.done": {
        "EN": "Done: {exported} exported, {skipped} skipped",
        "ZH": "完成: 导出 {exported}, 跳过 {skipped}"},
    "core.chain_convert_ops.frames_same_rig": {
        "EN": "{n} chain node(s) were already constrained to the target rig (the mesh was "
              "ported in place first), so their angle limits keep the source convention. "
              "Port the chain before the mesh, or port the mesh to a copy",
        "ZH": "有 {n} 个链节点的约束已经指向目标骨架（网格先做了原地移植），它们的角度限制"
              "仍是源游戏的朝向约定。请先移植链再移植网格，或把网格移植成副本"},
    "core.editor_ops.deleted": {"EN": "Deleted: {name}", "ZH": "已删除: {name}"},
    "core.editor_ops.delete_confirm": {
        "EN": "Delete the preset file {name}? This cannot be undone.",
        "ZH": "删除预设文件 {name}？此操作无法撤销。"},
    "core.editor_ops.delete_failed": {"EN": "Delete failed: {err}", "ZH": "删除失败: {err}"},
    "core.editor_ops.file_not_exist": {"EN": "File does not exist", "ZH": "文件不存在"},
    "core.editor_ops.folder_not_exist": {"EN": "Folder does not exist: {path}", "ZH": "文件夹不存在: {path}"},
    "core.editor_ops.source_file_not_exist": {
        "EN": "Source file does not exist: {name}", "ZH": "源文件不存在: {name}"},
    "core.editor_ops.target_file_exists": {
        "EN": "Target file already exists: {name}, skipped overwrite", "ZH": "目标文件已存在: {name}，已跳过覆盖"},
    "core.editor_ops.copied": {"EN": "Copied ({direction}): {filename}", "ZH": "已复制 ({direction}): {filename}"},
    "core.editor_ops.convert_failed": {"EN": "Conversion failed: {err}", "ZH": "转换失败: {err}"},

    # ══════════════════════════════════════════════════════════════════════
    # core/editor_props.py
    # ══════════════════════════════════════════════════════════════════════

    "core.editor_props.source_bone_desc": {
        "EN": "The corresponding main bone name", "ZH": "对应的主骨骼名称"},
    "core.editor_props.new_preset_name_label": {"EN": "Preset Name", "ZH": "预设名称"},
    "core.editor_props.search_label": {"EN": "Search", "ZH": "搜索"},
    "core.editor_props.search_desc": {"EN": "Filter bone names", "ZH": "过滤骨骼名称"},
    "core.editor_props.edit_mode_label": {"EN": "Edit Mode", "ZH": "编辑模式"},
    "core.editor_props.edit_mode_x": {"EN": "X Preset (Source)", "ZH": "X 预设 (来源)"},
    "core.editor_props.edit_mode_x_desc": {
        "EN": "Edit the bone mapping preset for the source game", "ZH": "编辑来源游戏的骨骼映射预设"},
    "core.editor_props.edit_mode_y": {"EN": "Y Preset (Target)", "ZH": "Y 预设 (目标)"},
    "core.editor_props.edit_mode_y_desc": {
        "EN": "Edit the bone mapping preset for the target game", "ZH": "编辑目标游戏的骨骼映射预设"},

    # ══════════════════════════════════════════════════════════════════════
    # core/mdf_tex_processor_base.py
    # ══════════════════════════════════════════════════════════════════════

    "core.mdf_tex_processor_base.pbr_color": {"EN": "Base Color (Albedo)", "ZH": "基础色 (Albedo)"},
    "core.mdf_tex_processor_base.pbr_alpha": {"EN": "Alpha Mask", "ZH": "Alpha 遮罩 (透明遮罩)"},
    "core.mdf_tex_processor_base.pbr_emissive": {"EN": "Emissive", "ZH": "自发光 (Emissive)"},
    "core.mdf_tex_processor_base.pbr_normal": {"EN": "Normal", "ZH": "法线 (Normal)"},
    "core.mdf_tex_processor_base.pbr_roughness": {"EN": "Roughness", "ZH": "粗糙度 (Roughness)"},
    "core.mdf_tex_processor_base.pbr_metallic": {"EN": "Metallic", "ZH": "金属度 (Metallic)"},
    "core.mdf_tex_processor_base.pbr_ao": {"EN": "AO", "ZH": "AO"},
    "core.mdf_tex_processor_base.pbr_cavity": {"EN": "Cavity", "ZH": "Cavity (缝隙遮蔽)"},
    "core.mdf_tex_processor_base.pbr_translucency": {"EN": "Translucency", "ZH": "Translucency (透光)"},
    "core.mdf_tex_processor_base.pbr_sss": {"EN": "SSS", "ZH": "SSS (次表面散射)"},
    "core.mdf_tex_processor_base.pbr_emissive_mask": {"EN": "Emissive Mask", "ZH": "自发光遮罩"},

    "core.mdf_tex_processor_base.prop_invert": {"EN": "Invert", "ZH": "反相"},
    "core.mdf_tex_processor_base.normal_flip_g_desc": {
        "EN": "Flip the normal map's G channel when composing (OpenGL to DirectX)",
        "ZH": "合成时翻转法线G通道 (OpenGL转DirectX)"},

    "core.mdf_tex_processor_base.slot_mode_label": {"EN": "Mode", "ZH": "模式"},
    "core.mdf_tex_processor_base.mode_compose": {"EN": "PBR Compose", "ZH": "PBR转换"},
    "core.mdf_tex_processor_base.mode_compose_desc": {
        "EN": "Compose channels from the PBR inputs above and convert", "ZH": "从上方 PBR 输入合成通道并转换"},
    "core.mdf_tex_processor_base.mode_direct": {"EN": "Direct Select", "ZH": "直接选择"},
    "core.mdf_tex_processor_base.mode_direct_desc": {
        "EN": "Directly select an already-packed image/DDS/TEX file", "ZH": "直接选择已打包好的图片/DDS/TEX文件"},
    "core.mdf_tex_processor_base.mode_default": {"EN": "Default Null Texture", "ZH": "默认空贴图"},
    "core.mdf_tex_processor_base.mode_default_desc": {
        "EN": "Write this slot's corresponding in-game null texture path", "ZH": "写入该槽位对应的游戏内空贴图路径"},
    "core.mdf_tex_processor_base.mode_skip": {"EN": "No Change", "ZH": "不修改"},
    "core.mdf_tex_processor_base.mode_skip_desc": {
        "EN": "Keep the existing path unchanged", "ZH": "保持现有路径不变"},
    "core.mdf_tex_processor_base.mode_auto": {"EN": "Auto", "ZH": "自动"},
    "core.mdf_tex_processor_base.mode_auto_desc": {
        "EN": "Use the direct image if one is set, otherwise compose from the inputs this slot reads, "
              "otherwise leave the slot as it is (or keep its null texture)",
        "ZH": "设了直接图片就用它，否则用本槽位读取的输入合成，都没有就保持原样（原本是空贴图的写入空贴图）"},
    # Processor dialog (core/mdf_tex_processor_ui_base.py).
    "core.mdf_tex_processor_ui_base.not_set": {"EN": "Not set", "ZH": "未设置"},
    "core.mdf_tex_processor_ui_base.select_and_refresh": {
        "EN": "Select an MDF collection and click refresh", "ZH": "选择 MDF 集合后点击刷新"},
    "core.mdf_tex_processor_ui_base.common_textures": {"EN": "Common textures", "ZH": "常用贴图"},
    "core.mdf_tex_processor_ui_base.other_textures": {"EN": "Other textures ({n})", "ZH": "其他贴图（{n}）"},
    "core.mdf_tex_processor_ui_base.inputs": {"EN": "Inputs ({n}/{total} set)", "ZH": "输入（已设 {n}/{total}）"},
    "core.mdf_tex_processor_ui_base.inputs_unread": {
        "EN": "Not read by this material's slots: {names}", "ZH": "本材质的槽位不读取：{names}"},
    "core.mdf_tex_processor_ui_base.fixed": {"EN": "fixed {v}", "ZH": "固定 {v}"},
    "core.mdf_tex_processor_ui_base.normal_z": {"EN": "Normal Z", "ZH": "法线 Z"},
    "core.mdf_tex_processor_ui_base.normal_z_rebuilt": {
        "EN": "rebuilt from R/G (this game reads Z)",
        "ZH": "由 R/G 重建（该游戏会用到 Z）"},
    "core.mdf_tex_processor_ui_base.neutral": {"EN": "no input, neutral {v}", "ZH": "无输入，中性值 {v}"},
    "core.mdf_tex_processor_ui_base.no_input": {"EN": "no input", "ZH": "无输入"},
    "core.mdf_tex_processor_ui_base.inverted_rule": {"EN": "(inverted by the slot)", "ZH": "（槽位规则反相）"},
    "core.mdf_tex_processor_ui_base.untouched": {"EN": "untouched", "ZH": "未配置"},
    # The tool window (core/tex_window.py)
    "core.tex_window.window_open": {
        "EN": "The texture window is already open", "ZH": "贴图窗口已经打开"},
    # Feature-mask channels shared across games (core/mdf_tex_processor_base.py)
    "core.feature.film": {"EN": "Film (thin-film sheen)", "ZH": "薄膜 (Film 彩虹膜)"},
    "core.feature.wave_emit": {"EN": "Wave emit", "ZH": "波纹发光 (WaveEmit)"},
    "core.feature.fuzz": {"EN": "Fuzz", "ZH": "绒毛散射 (Fuzz)"},
    "core.feature.unknown": {"EN": "unknown", "ZH": "未知"},
    "core.feature.unused": {"EN": "unused", "ZH": "未使用"},
    "core.feature.flip_y": {"EN": "Flip Y", "ZH": "翻转 Y"},
    "core.feature.cmm_r": {
        "EN": "Recolour area R (alpha armour: recolourable; beta: fixed colour)",
        "ZH": "变色区域 R（α 装备可变色 / β 装备固定色）"},
    "core.feature.cmm_g": {
        "EN": "Recolour area G (beta armour: recolourable; alpha: fixed colour)",
        "ZH": "变色区域 G（β 装备可变色 / α 装备固定色）"},
    "core.feature.cmm_alpha": {
        "EN": "Transparency / glow strength (weapons)",
        "ZH": "透明度 / 发光强度（武器）"},
    # Slot status badges -- what processing will actually do to the slot.
    "core.mdf_tex_slot_status.compose": {"EN": "Compose", "ZH": "合成"},
    "core.mdf_tex_slot_status.direct": {"EN": "Direct", "ZH": "直接"},
    "core.mdf_tex_slot_status.default": {"EN": "Null", "ZH": "空贴图"},
    "core.mdf_tex_slot_status.skip": {"EN": "Unchanged", "ZH": "不变"},
    "core.mdf_tex_slot_status.placeholder": {"EN": "Placeholder", "ZH": "占位贴图"},
    "core.gen_slot_plan.compose": {"EN": "Compose", "ZH": "合成"},
    "core.gen_slot_plan.solid": {"EN": "Solid", "ZH": "纯色"},
    "core.gen_slot_plan.direct": {"EN": "Direct", "ZH": "直连"},
    "core.gen_slot_plan.toon": {"EN": "Toon (= albedo)", "ZH": "三渲二（同反照率）"},
    "core.gen_slot_plan.placeholder": {"EN": "Placeholder", "ZH": "占位贴图"},
    "core.gen_slot_plan.null": {"EN": "Null", "ZH": "空贴图"},
    "core.gen_slot_plan.keep": {"EN": "As preset", "ZH": "保持预设"},
    "core.gen_slot_plan.path": {"EN": "Path only", "ZH": "仅写路径"},
    "core.mdf_generator_ui_base.no_preset": {"EN": "No preset", "ZH": "未选预设"},
    "core.mdf_generator_ui_base.tag_slots": {"EN": "Game slots", "ZH": "游戏槽位"},
    "core.mdf_generator_ui_base.tag_direct": {"EN": "Direct {n}", "ZH": "直连 {n}"},
    "core.mdf_generator_ui_base.tag_bake": {"EN": "Bake {n}", "ZH": "烘焙 {n}"},
    "core.mdf_generator_ui_base.tag_toon": {"EN": "Toon", "ZH": "三渲二"},
    "core.mdf_generator_ui_base.tag_path_only": {"EN": "Material only", "ZH": "仅材质"},
    "core.mdf_generator_ui_base.options": {"EN": "Export options", "ZH": "导出选项"},
    "core.mdf_generator_ui_base.opt_defaults": {"EN": "defaults", "ZH": "默认"},
    "core.mdf_generator_ui_base.opt_octahedral": {"EN": "Plain normals", "ZH": "法线不编码"},
    "core.mdf_generator_ui_base.opt_no_mip": {"EN": "No mipmaps", "ZH": "不生成 mip"},
    "core.mdf_generator_ui_base.opt_toon": {"EN": "Toon for all", "ZH": "全部三渲二"},
    "core.mdf_generator_ui_base.mip_quality": {"EN": "Mipmaps", "ZH": "Mip 生成方式"},
    "core.mdf_generator_ui_base.flip_g": {"EN": "Normal OpenGL -> DirectX", "ZH": "法线 OpenGL → DirectX"},
    "core.mdf_generator_ui_base.meshes": {"EN": "{n} mesh(es)", "ZH": "{n} 个网格"},
    "core.mdf_generator_ui_base.read": {"EN": "Read", "ZH": "读取"},
    "core.mdf_generator_ui_base.skip": {"EN": "Material only", "ZH": "仅生成材质"},
    "core.mdf_generator_ui_base.toon": {"EN": "Toon", "ZH": "三渲二"},
    "core.mdf_generator_ui_base.ao_strength": {"EN": "Strength", "ZH": "强度"},
    "core.mdf_generator_ui_base.bake": {"EN": "Bake", "ZH": "烘焙"},
    "core.mdf_generator_ui_base.bake_no_mesh": {
        "EN": "Needs a bake, but no mesh in the collection uses this material",
        "ZH": "需要烘焙，但集合里没有网格使用这个材质"},
    "core.mdf_generator_ui_base.slots": {"EN": "Slot results", "ZH": "槽位结果"},
    "core.mdf_generator_ui_base.ticked": {"EN": "Generate {n} / {total}", "ZH": "生成 {n} / {total}"},
    "core.mdf_generator_ui_base.tick_all": {"EN": "All", "ZH": "全选"},
    "core.mdf_generator_ui_base.tick_none": {"EN": "None", "ZH": "全不选"},
    "core.mdf_generator_ui_base.tick_invert": {"EN": "Invert", "ZH": "反选"},
    "core.mdf_generator_ui_base.tick_all_desc": {
        "EN": "Tick every material: all are generated", "ZH": "勾选全部材质：全部生成"},
    "core.mdf_generator_ui_base.tick_none_desc": {
        "EN": "Untick every material", "ZH": "取消勾选全部材质"},
    "core.mdf_generator_ui_base.tick_invert_desc": {
        "EN": "Swap ticked and unticked materials", "ZH": "勾选与未勾选的材质互换"},
    "core.mdf_generator_base.none_ticked": {
        "EN": "No material is ticked: tick the ones to generate", "ZH": "没有勾选材质：请勾选要生成的材质"},
    "core.mdf_generator_ui_base.copy_desc": {
        "EN": "Copy this material's settings (preset, toggles, AO)",
        "ZH": "复制这个材质的设置（预设、开关、AO）"},
    "core.mdf_generator_ui_base.paste_desc": {
        "EN": "Paste copied settings onto this material. A locked prefab keeps its preset",
        "ZH": "把复制的设置粘贴到这个材质；锁定的预制材质保留自己的预设"},
    "core.mdf_tex_slot_status.missing_file": {"EN": "file not found", "ZH": "文件不存在"},
    "core.mdf_tex_slot_status.no_inputs": {"EN": "no inputs, writes null", "ZH": "无输入，将写入空贴图"},
    "core.mdf_tex_slot_status.no_recipe": {"EN": "cannot be composed", "ZH": "该槽位无法合成"},
    "core.mdf_tex_slot_status.no_null": {"EN": "no null texture, unchanged", "ZH": "无对应空贴图，保持不变"},
    "core.mdf_tex_slot_status.summary": {
        "EN": "{compose} compose · {direct} direct · {default} null · {skip} unchanged",
        "ZH": "合成 {compose} · 直接 {direct} · 空贴图 {default} · 不变 {skip}"},

    # Only shown for the modes that actually write a texture (PBR Compose /
    # Direct); Default/No Change never convert anything, so an sRGB flag there
    # would be a prompt that cannot do anything.
    "core.mdf_tex_processor_base.slot_format_label": {"EN": "Format", "ZH": "格式"},
    "core.mdf_tex_processor_base.format_auto": {"EN": "Auto", "ZH": "自动"},
    "core.mdf_tex_processor_base.format_auto_desc": {
        "EN": "Decide from the slot type: colour slots (albedo, emissive) are written as "
              "BC7_UNORM_SRGB, every other slot as BC7_UNORM. Pick an explicit value only for "
              "slots whose name says nothing about their content.",
        "ZH": "按槽位类型决定: 彩色槽位 (反照率/自发光) 写成 BC7_UNORM_SRGB, 其余槽位写 BC7_UNORM。"
              "只有当槽位名看不出内容时才需要手动指定。"},
    "core.mdf_tex_processor_base.format_linear": {"EN": "BC7_UNORM", "ZH": "BC7_UNORM"},
    "core.mdf_tex_processor_base.format_linear_desc": {
        "EN": "Force BC7_UNORM, i.e. the texture is not sRGB-tagged -- what packed data "
              "(normals, masks, curve tables) wants. Choosing it where the game expects sRGB "
              "makes those textures render too bright / washed out.",
        "ZH": "强制 BC7_UNORM, 即贴图不带 sRGB 标记——打包数据 (法线/遮罩/曲线表) 该用这个。"
              "游戏期望 sRGB 的地方选它, 贴图会发白/过亮。"},
    "core.mdf_tex_processor_base.format_srgb": {"EN": "BC7_UNORM_SRGB", "ZH": "BC7_UNORM_SRGB"},
    "core.mdf_tex_processor_base.format_srgb_desc": {
        "EN": "Force BC7_UNORM_SRGB, i.e. the texture is sRGB-tagged -- what colour data "
              "wants. Choosing it where the game expects linear data makes those textures "
              "render too dark. The pixel bytes are never gamma-converted either way; this is "
              "only the tag the shader reads.",
        "ZH": "强制 BC7_UNORM_SRGB, 即贴图带 sRGB 标记——彩色数据该用这个。"
              "游戏期望线性数据的地方选它, 贴图会发黑。两种情况下像素字节都不会被 gamma "
              "转换, 改变的只是着色器读到的标记。"},

    "core.mdf_tex_processor_base.generate_mipmaps_label": {"EN": "Generate MipMaps", "ZH": "生成 MipMaps"},
    "core.mdf_generator_base.tex_name_collision": {
        "EN": "{n} name(s) are shared by more than one material once Blender's .001 suffix "
              "is dropped, so they write the same texture files and MDF material name "
              "(the later one wins). Fine for import duplicates; otherwise rename one: {names}",
        "ZH": "有 {n} 个名字在去掉 Blender 的 .001 后缀后被多个材质共用，它们会写同一组贴图文件、"
              "同一个 MDF 材质名（后处理的覆盖先处理的）。导入产生的副本无妨；否则请改名其中一个: {names}"},
    "core.mdf_generator_base.unresolved_channels": {
        "EN": "{n} PBR channel(s) had no usable source and fell back to a null texture. "
              "Their node chain is too complex to read and the bake did not run: {names}",
        "ZH": "{n} 个 PBR 通道找不到可用的源, 已退回空贴图。它们的节点链读不出来, 烘培也没跑: {names}"},
    "core.color_grade.label": {"EN": "Colour Grade", "ZH": "色彩处理"},
    "core.color_grade.none": {"EN": "None", "ZH": "无"},
    "core.color_grade.none_desc": {
        "EN": "Copy colour textures through unchanged. Colorimetrically the correct "
              "option -- this game's own albedo textures are sRGB-tagged and sRGB-encoded, "
              "exactly like a normal source PNG",
        "ZH": "颜色贴图原样搬运。这是色彩学上正确的一档——本作原版反照率贴图就是 sRGB "
              "标记 + sRGB 编码, 和普通源图一致"},
    "core.color_grade.srgb": {"EN": "sRGB -> Linear", "ZH": "sRGB 处理"},
    "core.color_grade.srgb_desc": {
        "EN": "One sRGB-to-linear pass over every colour texture, which darkens it. "
              "A power curve: crushes midtones and shadows, leaves white untouched "
              "(255 stays 255). Only for sources that look washed out in game",
        "ZH": "对颜色贴图做一次 sRGB→线性, 会变暗。幂曲线: 压中间调和暗部, 白点不动 "
              "(255 仍是 255)。只在源图进游戏后明显发白时用"},
    "core.color_grade.exposure": {"EN": "Exposure Down", "ZH": "降曝处理"},
    "core.color_grade.exposure_desc": {
        "EN": "Exposure -1.5EV, brightness -30, vibrance +30. A multiply plus an offset: "
              "pulls the whole range down including white (255 becomes 130). Not the same "
              "curve as the sRGB option -- max difference 125/255",
        "ZH": "曝光 -1.5EV + 亮度 -30 + 自然饱和度 +30。乘法加平移: 整条线一起压, 白点也被"
              "拉下来 (255 变 130)。和 sRGB 档不是同一条曲线, 最大差 125/255"},
    "core.mip_strategy.label": {"EN": "Mipmap Strategy", "ZH": "Mipmap 策略"},
    "core.mip_strategy.fast": {"EN": "Fast", "ZH": "快速"},
    "core.mip_strategy.fast_desc": {
        "EN": "One recursive CUBIC pass (texconv default). Good for smooth textures; "
              "fine repeating detail (weave, quilting) can alias into visible noise at distance.",
        "ZH": "递归 CUBIC 一次生成（texconv 默认）。平滑贴图没问题；精细的重复纹理"
              "（布纹、菱格纹等）在远处 mip 可能走样出噪点。"},
    "core.mip_strategy.quality": {"EN": "High Quality (Anti-Alias)", "ZH": "高质量（抗走样）"},
    "core.mip_strategy.quality_desc": {
        "EN": "Box-average every mip level directly from the full-resolution source instead of "
              "recursively re-filtering the previous level. Cleanly removes fine repeating/high-contrast "
              "detail that would otherwise alias at distance (measured 40x-2700x less residual aliasing "
              "energy on a baked-in fabric weave). Only helps textures with that kind of detail; costs "
              "one texconv encode per mip level instead of one call total. Requires power-of-two "
              "dimensions -- falls back to Fast automatically otherwise.",
        "ZH": "每一级 mip 都直接从原图重新取平均，而不是在上一级基础上递归滤波。"
              "能干净地压掉那种远处会走样的精细重复/高对比图案（实测在一张烘焙布纹法线上"
              "残留走样能量降低了 40~2700 倍）。只对带这类细节的贴图有用；比默认方式慢，"
              "因为每一级 mip 都要单独编码一次。需要尺寸是二次幂，否则会自动回退到快速模式。"},
    "core.mip_strategy.pot_fallback": {
        "EN": "{name}: High Quality mip needs power-of-two size ({w}x{h} is not) — used Fast instead",
        "ZH": "{name}：高质量 mip 需要二次幂尺寸（{w}x{h} 不是），已自动回退到快速模式"},
    "core.mdf_tex_processor_base.skip_textures_label": {"EN": "Material Only", "ZH": "仅生成材质"},
    "core.mdf_tex_processor_base.skip_textures_desc": {
        "EN": "Skip texture composition/conversion; only update texture paths in the material definition",
        "ZH": "跳过贴图合成与转换，仅更新材质定义中的贴图路径"},

    "core.mdf_tex_processor_base.select_mdf_collection": {
        "EN": "Please select an MDF collection first", "ZH": "请先选择 MDF 集合"},
    "core.mdf_tex_processor_base.loaded_materials": {
        "EN": "Loaded {n} material(s)", "ZH": "已加载 {n} 个材质"},
    "core.mdf_tex_processor_base.copied_material": {"EN": "Copied {name}", "ZH": "已复制 {name}"},
    "core.mdf_tex_processor_base.clipboard_empty": {"EN": "Clipboard is empty", "ZH": "剪贴板为空"},
    "core.mdf_tex_processor_base.pasted_to_material": {"EN": "Pasted to {name}", "ZH": "已粘贴到 {name}"},
    "core.mdf_tex_processor_base.set_natives_root": {
        "EN": "Please set the Natives Root directory first (the parent folder of natives)",
        "ZH": "请先设置 Natives Root 目录（natives 的上级文件夹）"},
    "core.mdf_tex_processor_base.fill_base_path": {
        "EN": "Please fill in the Base Path", "ZH": "请填写 Base Path"},
    "core.mdf_tex_processor_base.click_refresh_first": {
        "EN": "Please click Refresh to load materials first", "ZH": "请先点击 Refresh 加载材质"},
    "core.mdf_tex_processor_base.process_done_with_fail": {
        "EN": "Done: generated {export}, failed {fail}, skipped {skip}",
        "ZH": "完成: 生成 {export}, 失败 {fail}, 跳过 {skip}"},
    "core.mdf_tex_processor_base.process_done": {
        "EN": "Done: generated {export}, skipped {skip}", "ZH": "完成: 生成 {export}, 跳过 {skip}"},

    # ══════════════════════════════════════════════════════════════════════
    # core/mdf_generator_base.py
    # ══════════════════════════════════════════════════════════════════════

    "core.mdf_generator_base.set_channel_size_desc": {
        "EN": "Adjust this channel's output resolution (limited to powers of 2 ≤ native size, minimum 256)",
        "ZH": "调整该通道的输出分辨率（仅限 ≤ 原生尺寸的 2 的幂次方，最小 256）"},
    "core.mdf_generator_base.set_channel_size_label": {"EN": "Set Output Size", "ZH": "调整输出尺寸"},
    "core.mdf_generator_base.output_size_label": {"EN": "Output Size", "ZH": "输出尺寸"},
    "core.mdf_generator_base.output_size_desc": {
        "EN": "Final output resolution for the baked/direct channel (square side length)",
        "ZH": "烘焙 / 直接通道的最终输出分辨率（边长，正方形）"},
    "core.mdf_generator_base.native_size_label": {
        "EN": "Native size: {size}×{size}", "ZH": "原生尺寸: {size}×{size}"},

    "core.mdf_generator_base.select_mesh_collection": {
        "EN": "Please select a mesh collection first", "ZH": "请先选择网格集合"},
    "core.mdf_generator_base.no_materials_in_collection": {
        "EN": "No materials found in the collection", "ZH": "集合中没有找到材质"},
    "core.mdf_generator_base.scanned_materials": {
        "EN": "Scanned {n} material(s)", "ZH": "已扫描 {n} 个材质"},
    "core.mdf_generator_base.set_natives_root": {
        "EN": "Please set the Natives Root directory first (the parent folder of natives)",
        "ZH": "请先设置 Natives Root 目录（natives 的上级文件夹）"},
    "core.mdf_generator_base.fill_base_path": {
        "EN": "Please fill in the Base Path", "ZH": "请填写 Base Path"},
    "core.mdf_generator_base.click_refresh_first": {
        "EN": "Please click Refresh to load materials first", "ZH": "请先点击 Refresh 加载材质"},
    "core.mdf_generator_base.cannot_load_preset_tool": {
        "EN": "Cannot load the RE Mesh Editor preset tool", "ZH": "无法加载 RE Mesh Editor Preset 工具"},
    "core.mdf_generator_base.process_done_with_fail": {
        "EN": "Done: {export} succeeded, {fail} failed", "ZH": "完成: 成功 {export}, 失败 {fail}"},
    "core.mdf_generator_base.process_done": {
        "EN": "Done: generated MDF2 + textures for {n} material(s)", "ZH": "完成: 成功生成 {n} 个材质的 MDF2 + 贴图"},

    # ══════════════════════════════════════════════════════════════════════
    # core/mdf_material_convert_base.py
    # ══════════════════════════════════════════════════════════════════════

    # ── migrate_mode EnumProperty items (_migrate_mode_items callback) ─────
    "core.mdf_material_convert_base.mode_custom_tex": {
        "EN": "Custom Textures Only", "ZH": "仅迁移自定义贴图路径"},
    "core.mdf_material_convert_base.mode_custom_tex_desc": {
        "EN": "Only migrate texture paths that are not part of the vanilla game assets",
        "ZH": "仅迁移不属于原版游戏资产的自定义贴图路径"},
    "core.mdf_material_convert_base.mode_all_tex": {
        "EN": "All Textures", "ZH": "迁移全部贴图路径"},
    "core.mdf_material_convert_base.mode_all_tex_desc": {
        "EN": "Migrate every texture binding path, vanilla or custom",
        "ZH": "迁移全部贴图绑定路径，无论是否为原版"},
    "core.mdf_material_convert_base.mode_all_tex_params": {
        "EN": "Textures + All Params", "ZH": "迁移贴图路径与全部参数"},
    "core.mdf_material_convert_base.mode_all_tex_params_desc": {
        "EN": "Migrate every texture binding path and every shader param that exists on the target preset",
        "ZH": "迁移全部贴图绑定路径，以及目标预设中存在同名项的全部参数"},

    "core.mdf_material_convert_base.preset_choice_label": {"EN": "Target Preset", "ZH": "目标预设材质"},
    "core.mdf_material_convert_base.delete_original_label": {"EN": "Delete Original Material", "ZH": "删除原材质"},

    "core.mdf_material_convert_base.no_preset_selected": {
        "EN": "Please select a target preset material", "ZH": "请选择目标预设材质"},
    "core.mdf_material_convert_base.no_targets": {
        "EN": "Select one or more MDF material objects first", "ZH": "请先选中一个或多个 MDF 材质物体"},
    "core.mdf_material_convert_base.cannot_load_preset_tool": {
        "EN": "Cannot load the RE Mesh Editor preset tool", "ZH": "无法加载 RE Mesh Editor Preset 工具"},
    "core.mdf_material_convert_base.done": {
        "EN": "Converted {done} material(s): {tex} texture(s) migrated (vanilla skipped {vskip}, no matching slot {noslot})",
        "ZH": "已转换 {done} 个材质: 迁移贴图 {tex} 处 (原版跳过 {vskip}, 无对应槛位跳过 {noslot})"},
    "core.mdf_material_convert_base.done_with_params": {
        "EN": "Converted {done} material(s): {tex} texture(s) migrated (vanilla skipped {vskip}, no matching slot {noslot}); "
              "{pmig} param(s) migrated ({pskip} skipped)",
        "ZH": "已转换 {done} 个材质: 迁移贴图 {tex} 处 (原版跳过 {vskip}, 无对应槛位跳过 {noslot}); 参数迁移 {pmig} 处 (跳过 {pskip})"},
    "core.mdf_material_convert_base.done_with_fail": {
        "EN": "Done: {done} succeeded, {failed} failed (see console)", "ZH": "完成: 成功 {done}, 失败 {failed} (详见控制台)"},

    # ══════════════════════════════════════════════════════════════════════
    # core/mdf_port_ops.py
    # ══════════════════════════════════════════════════════════════════════

    "core.mdf_port_ops.desc": {
        "EN": "Port this MDF material (and its custom textures) to a different RE Engine game, "
              "rebuilding it from that game's nearest equivalent prefab material",
        "ZH": "将该 MDF 材质 (及其自定义贴图) 移植到另一款 RE Engine 游戏, 基于该游戏最接近的预设材质重建"},

    "core.mdf_port_ops.source_collection_label": {"EN": "MDF Collection", "ZH": "MDF 集合"},
    "core.mdf_port_ops.source_game_label": {"EN": "Source Game: {game}", "ZH": "源游戏: {game}"},
    "core.mdf_port_ops.target_game_label": {"EN": "Target Game", "ZH": "目标游戏"},
    "core.mdf_port_ops.target_game_label_plain": {"EN": "Target Game: {game}", "ZH": "目标游戏: {game}"},
    "core.mdf_port_ops.convert_textures_label": {"EN": "Convert Textures", "ZH": "贴图转换"},
    "core.mdf_port_ops.mod_root_label": {"EN": "Mod Root", "ZH": "Mod 根目录"},
    "core.mdf_port_ops.dest_base_path_label": {"EN": "Destination Base Path", "ZH": "目标路径"},
    "core.mdf_port_ops.delete_original_label": {"EN": "Delete Original Material", "ZH": "删除原材质"},

    # ── migrate_params EnumProperty items (_migrate_params_items callback) ──
    "core.mdf_port_ops.migrate_params_label": {"EN": "Migrate Params", "ZH": "参数迁移"},
    "core.mdf_port_ops.params_basic": {
        "EN": "Basic Params", "ZH": "迁移基础属性"},
    "core.mdf_port_ops.params_basic_desc": {
        "EN": "Migrate the material's authored look: base color, roughness, metallic, "
              "translucency and the like, matched across the two games' different names",
        "ZH": "迁移材质的外观参数：基础色、粗糙度、金属度、透光等，已跨两个游戏的不同命名对齐"},
    "core.mdf_port_ops.params_all": {
        "EN": "All Params", "ZH": "迁移全部属性"},
    "core.mdf_port_ops.params_all_desc": {
        "EN": "Also migrate every remaining param the two shaders happen to share by name, "
              "including shader-internal and runtime gameplay values",
        "ZH": "额外迁移两个 shader 中所有同名同类型的参数，包括 shader 内部常量与游戏运行时状态值"},
    "core.octahedral_normals.label": {
        "EN": "Hemi-Octahedral Normals", "ZH": "法线使用半八面体编码"},
    "core.mdf_port_ops.migrate_flags_label": {"EN": "Migrate Flags", "ZH": "迁移 Flags"},
    "core.mdf_port_ops.done_params": {
        "EN": ", params {migrated} migrated / {skipped} skipped",
        "ZH": "，参数 {migrated} 项已迁移 / {skipped} 项跳过"},

    "core.mdf_port_ops.no_mdf_collection": {
        "EN": "No MDF collection found in this file", "ZH": "文件中没有找到 MDF 集合"},
    "core.mdf_port_ops.source_root_missing_warning": {
        "EN": "Please set the source mod root, or the source textures cannot be found!",
        "ZH": "请设置来源 Mod 根目录，否则无法寻找贴图！"},
    "core.mdf_port_ops.dest_root_missing_warning": {
        "EN": "Please set the destination mod root, or the textures cannot be written!",
        "ZH": "请设置目标 Mod 根目录，否则无法放置贴图！"},
    "core.mdf_port_ops.no_source_tex_found_error": {
        "EN": "No source textures found at all -- check the mod root is correct and not still packed as .pak",
        "ZH": "找不到来源贴图，请确认目录选择正确，且不是 .pak 打包格式！"},
    "core.mdf_port_ops.partial_missing_tex_warning": {
        "EN": "Texture(s) not found, fell back to the destination default -- please check and fill in yourself: {paths}",
        "ZH": "未找到贴图，回退默认路径，请自行检查并补充：{paths}"},
    "core.mdf_port_ops.and_n_more": {"EN": " (+{n} more)", "ZH": "（及其他 {n} 个）"},
    "core.mdf_port_ops.routed_emissive": {
        "EN": "{n} material(s) are opaque with a custom emissive texture, so they use the "
              "target's emissive shader: {names}",
        "ZH": "{n} 个材质 alpha 纯白且带自定义自发光贴图，已改用目标游戏的自发光 shader：{names}"},
    "core.mdf_port_ops.alpha_unknown": {
        "EN": "Could not read the alpha of {n} emissive material(s), so they keep the shader "
              "that keeps the alpha and lose their glow. Set the source Mod Root to decide: {names}",
        "ZH": "{n} 个带自发光的材质读不到 alpha，按保留透明的 shader 处理，自发光会丢失。"
              "设置源游戏 Mod 根目录后可正确判断：{names}"},
    "core.mdf_port_ops.emissive_dropped": {
        "EN": "{n} material(s) have a custom emissive texture the target shader has no slot "
              "for, so it was not carried over: {names}",
        "ZH": "{n} 个材质的自定义自发光贴图在目标 shader 上没有对应槽位，未移植：{names}"},
    "core.mdf_port_ops.null_fallback_warning": {
        "EN": "{n} slot(s) with no vanilla default fell back to a null texture (skin will look "
              "pallid). Set the destination Mod Root and enable texture conversion to write the "
              "real placeholder instead",
        "ZH": "{n} 个无原版默认贴图的槽位已回退为空贴图（皮肤会显得惨白）。"
              "设置目标 Mod 根目录并开启「贴图转换」即可改为写出真正的占位贴图"},
    "core.mdf_port_ops.no_target_selected": {
        "EN": "No target game selected", "ZH": "未选择目标游戏"},
    "core.mdf_port_ops.missing_tex_config": {
        "EN": "Missing texture pipeline config for the source or target game",
        "ZH": "源游戏或目标游戏缺少贴图处理配置"},
    "core.mdf_port_ops.no_targets": {
        "EN": "Select one or more MDF material objects first", "ZH": "请先选中一个或多个 MDF 材质物体"},
    "core.mdf_port_ops.cannot_load_preset_tool": {
        "EN": "Cannot load the RE Mesh Editor preset tool", "ZH": "无法加载 RE Mesh Editor Preset 工具"},
    "core.mdf_port_ops.done_with_fail": {
        "EN": "Ported {done} material(s), {failed} failed (see console)",
        "ZH": "已移植 {done} 个材质, 失败 {failed} 个 (详见控制台)"},
    "core.mdf_port_ops.done": {
        "EN": "Ported {done} material(s) ({unsupported} unsupported shader fallback); "
              "textures: {tex} written, {placeholder} placeholder (no vanilla default exists), "
              "{pending} pending (no destination mod root set), "
              "{vskip} vanilla skipped, {noslot} no matching destination slot, {nosrc} source texture not found",
        "ZH": "已移植 {done} 个材质 (其中 {unsupported} 个材质着色器未识别, 已回退); "
              "贴图: 已写出 {tex}, 占位 {placeholder} 张 (无原版默认可用), "
              "待写出 {pending} (未设置目标 Mod 根目录), "
              "原版跳过 {vskip}, 无对应槛位跳过 {noslot}, 未找到源贴图 {nosrc}"},

    # ══════════════════════════════════════════════════════════════════════
    # core/tex_convert_base.py
    # ══════════════════════════════════════════════════════════════════════

    # ── source-image select EnumProperty items (get_src_items callback) ────
    "core.tex_convert_base.src_image_a": {"EN": "Image A", "ZH": "图 A"},
    "core.tex_convert_base.src_image_b": {"EN": "Image B", "ZH": "图 B"},
    "core.tex_convert_base.src_const0":  {"EN": "Constant 0", "ZH": "常量 0"},
    "core.tex_convert_base.src_const1":  {"EN": "Constant 1", "ZH": "常量 1"},

    # ── format EnumProperty items (get_format_items callback; only the two
    #    pinned entries have translatable labels, the rest are format codes) ─
    "core.tex_convert_base.format_bc7_srgb": {"EN": "BC7_sRGB (Color Map)", "ZH": "BC7_sRGB (色彩贴图)"},
    "core.tex_convert_base.format_bc7_linear": {"EN": "BC7_Linear (Non-Color / Normal Map)", "ZH": "BC7_Linear (非色彩/法线贴图)"},

    # ── preset EnumProperty items (get_preset_items callback) ──────────────
    "core.tex_convert_base.preset_name": {"EN": "Preset", "ZH": "预设"},
    "core.tex_convert_base.preset_color": {"EN": "Color Map", "ZH": "色彩贴图"},
    "core.tex_convert_base.preset_color_desc": {
        "EN": "BC7_sRGB with mipmaps. Albedo, BML, EMI, and other color data",
        "ZH": "BC7_sRGB + 生成 mipmap。Albedo、BML、EMI 等色彩数据",
    },
    "core.tex_convert_base.preset_noncolor": {"EN": "Non-Color / Normal Map", "ZH": "非色彩/法线贴图"},
    "core.tex_convert_base.preset_noncolor_desc": {
        "EN": "BC7_Linear with mipmaps. Normal maps, Alpha, RMT, CMM, XM, FM, and every other mask",
        "ZH": "BC7_Linear + 生成 mipmap。法线图、Alpha、RMT、CMM、XM、FM 等所有遮罩",
    },
    # Shown instead of preset_noncolor for any target whose normal-roughness
    # slots use the hemi-octahedral G/A packing (MHWS/RE4/RE9, and DDS
    # since the encoding depends on the shader, not the .tex container) --
    # "Normal Map" alone would be ambiguous once NRRO/NRRC exists as a
    # separate choice right next to it.
    "core.tex_convert_base.preset_noncolor_nrmr": {"EN": "Non-Color / NRMR", "ZH": "非色彩/NRMR"},
    "core.tex_convert_base.preset_noncolor_nrmr_desc": {
        "EN": "BC7_Linear with mipmaps. Plain (unpacked) normal maps, Alpha, and every other mask -- "
              "not NRRO/NRRC, which packs a normal into G/A instead (see that preset)",
        "ZH": "BC7_Linear + 生成 mipmap。普通（未打包）法线图、Alpha 及其他遮罩 —— 不适用于把法线打包"
              "进 G/A 的 NRRO/NRRC（见下面的预设）",
    },
    "core.tex_convert_base.preset_nrro": {"EN": "NRRO / NRRC", "ZH": "NRRO/NRRC"},
    "core.tex_convert_base.preset_nrro_desc": {
        "EN": "BC7_Linear with mipmaps. G/A are run through the hemi-octahedral encode RE Engine expects "
              "there instead of a plain normal -- always applied, since there is no reliable way to tell "
              "an already-packed source from a plain one. Everything else composes as usual",
        "ZH": "BC7_Linear + 生成 mipmap。G/A 会被转换成 RE Engine 需要的半八面体编码，而不是普通法线——"
              "始终会转换，因为没有可靠的办法从像素本身判断源图是否已经打包过。其余槛位照常合成",
    },
    "core.tex_convert_base.preset_ui": {"EN": "UI / Decals", "ZH": "UI、贴纸等"},
    "core.tex_convert_base.preset_ui_desc": {
        "EN": "BC7_sRGB, no mipmaps. UI art and decals are drawn at a fixed size, so mips would only blur them",
        "ZH": "BC7_sRGB + 不生成 mipmap。UI 与贴纸按固定尺寸绘制，mipmap 只会让它变模糊",
    },
    "core.tex_convert_base.preset_custom": {"EN": "Custom", "ZH": "自定义"},
    "core.tex_convert_base.preset_custom_desc": {
        "EN": "Format and mipmap setting picked by hand",
        "ZH": "手动指定格式与 mipmap 设置",
    },

    # ── channel_mode EnumProperty items (get_channel_mode_items callback) ──
    "core.tex_convert_base.mode_single":      {"EN": "Single Image", "ZH": "单图"},
    "core.tex_convert_base.mode_single_desc": {"EN": "One image provides the full RGBA source", "ZH": "一张图片作为完整 RGBA 来源"},
    "core.tex_convert_base.mode_rgb_a":        {"EN": "RGB+A", "ZH": "RGB+A"},
    "core.tex_convert_base.mode_rgb_a_desc":   {"EN": "One image provides RGB, another provides Alpha", "ZH": "一张图片提供 RGB，另一张提供 Alpha"},
    "core.tex_convert_base.mode_rgba":         {"EN": "R·G·B·A", "ZH": "R·G·B·A"},
    "core.tex_convert_base.mode_rgba_desc":    {"EN": "Pick a source image/constant and invert flag per channel", "ZH": "逐通道指定来源图片/常量与是否翻转"},

    # ── TexConvertSettings PropertyGroup name= (English fallback only; the
    #    switchable label lives at each layout.prop() draw-site override) ───
    "core.tex_convert_base.channel_mode_name":  {"EN": "Channel Source", "ZH": "通道来源"},
    "core.tex_convert_base.src_a_name":         {"EN": "Source Image", "ZH": "源图片"},
    "core.tex_convert_base.invert_name":        {"EN": "Invert", "ZH": "翻转"},
    "core.tex_convert_base.src_b_name":         {"EN": "Alpha Source", "ZH": "Alpha 来源"},
    "core.tex_convert_base.format_name":        {"EN": "DXGI Format", "ZH": "DXGI 格式"},
    "core.tex_convert_base.generate_mipmaps_name": {"EN": "Generate Mipmaps", "ZH": "生成 Mipmaps"},
    "core.tex_convert_base.output_path_name":   {"EN": "Output Path", "ZH": "输出贴图位置"},

    # ── MT_OT_TexConvertGuessFormat ─────────────────────────────────────────
    "core.tex_convert_base.guess_format_desc": {
        "EN": "Re-guess the DXGI format from the source image's filename", "ZH": "根据源图片文件名重新猜测 DXGI 格式"},
    "core.tex_convert_base.select_src_image_first": {"EN": "Please select a source image first", "ZH": "请先选择源图片"},
    "core.tex_convert_base.guessed_format": {"EN": "Guessed {fmt} from filename", "ZH": "已按文件名猜测为 {fmt}"},
    "core.tex_convert_base.guess_failed": {
        "EN": "Could not recognize the texture type from the filename, please pick a format manually",
        "ZH": "未能从文件名识别贴图类型，请手动选择格式"},

    # ── MT_OT_TexConvertDialog ───────────────────────────────────────────────
    "core.tex_convert_base.dialog_title": {"EN": "Texture Conversion", "ZH": "贴图处理"},
    "core.tex_convert_base.preview_show": {"EN": "Show", "ZH": "显示"},
    "core.tex_convert_base.preview_output": {"EN": "Result", "ZH": "结果"},
    "core.tex_convert_base.preview_hint": {
        "EN": "Result preview at {size}px; updates as you change settings",
        "ZH": "结果按 {size}px 预览，改设置会自动更新"},
    "core.tex_convert_base.convert": {"EN": "Convert", "ZH": "转换"},
    "core.tex_convert_base.dialog_desc": {
        "EN": "Convert a single image directly to the target game's .tex texture: manually pick the format "
              "(with filename pre-guessing), single/RGB+A/per-channel modes for channel filtering and inversion",
        "ZH": "将单张图片直接转换为目标游戏的 .tex 贴图：手动指定格式（带文件名预猜测），"
              "支持单图/RGB+A/逐通道三种模式做通道过滤与翻转"},
    "core.tex_convert_base.guess_fallback_warning": {
        "EN": "Unrecognized filename, fell back to the current format — please confirm manually", "ZH": "未识别命名，已回退当前格式，请手动确认"},
    "core.tex_convert_base.rgb_source_label": {"EN": "RGB Source", "ZH": "RGB 来源"},
    "core.tex_convert_base.alpha_fill_black_name": {"EN": "Fill Alpha with Black", "ZH": "使用黑色填充 Alpha 通道"},
    "core.tex_convert_base.adjust_header": {"EN": "Adjust", "ZH": "调整"},
    "core.tex_convert_base.invert_rgb_name": {"EN": "Invert RGB", "ZH": "RGB 翻转"},
    "core.tex_convert_base.invert_alpha_name": {"EN": "Invert Alpha", "ZH": "Alpha 翻转"},
    "core.tex_convert_base.invert_a_label": {"EN": "Invert Image A", "ZH": "图 A 翻转"},
    "core.tex_convert_base.invert_b_label": {"EN": "Invert Image B", "ZH": "图 B 翻转"},
    "core.tex_convert_base.output_empty_hint": {
        "EN": "Leave empty, or point at a folder, to name the file after the source image",
        "ZH": "留空或只填文件夹路径时，会自动用来源图片的文件名"},
    "core.tex_convert_base.channel_compose_failed": {
        "EN": "Channel composition failed, please check the source image(s)", "ZH": "通道合成失败，请检查源图片"},
    "core.tex_convert_base.mhwtex_convert_unavailable": {
        "EN": "Could not load the MHW Model Editor texture conversion function, please make sure it is installed and enabled",
        "ZH": "无法加载 MHW Model Editor 贴图转换函数，请确认已安装并启用"},
    "core.tex_convert_base.generated": {"EN": "Generated: {name}", "ZH": "已生成: {name}"},
    "core.tex_convert_base.convert_failed": {"EN": "Conversion failed: {err}", "ZH": "转换失败: {err}"},

    # ── Detail normal map overlay (SINGLE mode only) ───────────────────────
    "core.tex_convert_base.detail_enabled_name": {"EN": "Overlay Detail Normal Map", "ZH": "叠加细节法线图"},
    "core.tex_convert_base.detail_map_name": {"EN": "Detail Map", "ZH": "细节图"},
    "core.tex_convert_base.detail_tiling_x_name": {"EN": "Tiling X", "ZH": "Tiling X"},
    "core.tex_convert_base.detail_tiling_y_name": {"EN": "Tiling Y", "ZH": "Tiling Y"},
    "core.tex_convert_base.detail_mask_enabled_name": {"EN": "Use Mask", "ZH": "使用遮罩"},
    "core.tex_convert_base.detail_mask_path_name": {"EN": "Mask Image", "ZH": "遮罩图"},
    "core.tex_convert_base.detail_mask_channel_name": {"EN": "Channel", "ZH": "通道"},
    "core.tex_convert_base.detail_mask_invert_name": {"EN": "Invert Mask", "ZH": "反转遮罩"},
    "core.tex_convert_base.detail_mask_hint": {
        "EN": "White = full detail, black = source kept as-is", "ZH": "白色=完整叠加细节，黑色=保持原图不变"},
    "core.tex_convert_base.detail_mask_missing": {
        "EN": "Mask image not found, please check the mask path", "ZH": "找不到遮罩图，请检查遮罩路径"},
    "core.tex_convert_base.detail_blend_failed": {
        "EN": "Detail map blend failed, please check the detail image", "ZH": "细节图混合失败，请检查细节图片"},

    # ── Color adjust (COLOR/CUSTOM preset only) ─────────────────────────────
    "core.tex_convert_base.color_adjust_enabled_name": {"EN": "Color Adjust", "ZH": "色彩调整"},
    "core.tex_convert_base.adjust_exposure_name": {"EN": "Exposure", "ZH": "曝光度"},
    "core.tex_convert_base.adjust_saturation_name": {"EN": "Saturation", "ZH": "饱和度"},
    "core.tex_convert_base.adjust_vibrance_name": {"EN": "Vibrance", "ZH": "自然饱和度"},

    # ── generator: which packed-shader panel to export from ────────────────
    "core.mdf_generator_base.shader_source_pbr": {
        "EN": "Use PBR Inputs", "ZH": "使用PBR槽位组"},
    "core.mdf_generator_base.shader_source_pbr_desc": {
        "EN": "Compose each texture from the packed shader's PBR inputs",
        "ZH": "从打包着色器的 PBR 输入合成每张贴图"},
    "core.mdf_generator_base.shader_source_slot": {
        "EN": "Use Game Slots", "ZH": "使用游戏槽位组"},
    "core.mdf_generator_base.shader_source_slot_desc": {
        "EN": "Take each texture straight from the packed shader's game slot sockets",
        "ZH": "直接取打包着色器游戏槽位上的贴图"},
    "core.mdf_generator_base.global_disable_mipmaps": {
        "EN": "Disable MipMaps (Global)",
        "ZH": "全局禁用 MipMaps"},
    "core.mdf_generator_base.global_disable_mipmaps_desc": {
        "EN": "Overrides every material's own Generate MipMaps checkbox below and skips "
              "mipmap generation for all of them",
        "ZH": "覆盖下面每个材质自己的生成 MipMaps 选项，对全部材质都不生成 MipMaps"},
    "core.mdf_generator_base.global_use_toon": {
        "EN": "Use Toon Shading (Global, Emissive = Base Color Texture)",
        "ZH": "全局启用三渲二（自发光使用基础色贴图）"},
    "core.mdf_generator_base.global_use_toon_desc": {
        "EN": "Overrides every material's own Use Toon Shading checkbox below and forces "
              "it on for all of them",
        "ZH": "覆盖下面每个材质自己的三渲二选项，对全部材质都强制启用"},

    # ══════════════════════════════════════════════════════════════════════
    # core/shader_ops.py — packed shader operators and panel
    # ══════════════════════════════════════════════════════════════════════

    "core.shader_ops.add_desc": {
        "EN": "Add a packed shader whose inputs are the game's own texture slots",
        "ZH": "添加打包着色器，其输入端就是游戏自身的贴图槽位"},
    "core.shader_ops.convert_desc": {
        "EN": "Rebuild materials on the packed shader. The previous nodes are "
              "disconnected, not deleted",
        "ZH": "用打包着色器重建材质。原有节点只断开连接，不会删除"},
    "core.shader_ops.convert_active": {
        "EN": "Convert this material", "ZH": "转换当前材质"},
    "core.shader_ops.no_materials": {
        "EN": "No materials found on the selection",
        "ZH": "所选对象上没有找到材质"},
    "core.shader_ops.converted": {
        "EN": "Converted {done} material(s)", "ZH": "已转换 {done} 个材质"},
    "core.shader_ops.converted_with_warnings": {
        "EN": "Converted {done} material(s); {warned} had warnings (see the node "
              "sidebar or the system console)",
        "ZH": "已转换 {done} 个材质；{warned} 个有警告（见节点侧边栏或系统控制台）"},
    "core.shader_ops.converted_with_fail": {
        "EN": "Converted {done}, failed {failed} (see the system console)",
        "ZH": "已转换 {done} 个，失败 {failed} 个（见系统控制台）"},
    "core.shader_ops.all_already_converted": {
        "EN": "Nothing to do: {skipped} material(s) already use the packed shader",
        "ZH": "无需转换：{skipped} 个材质已经在使用打包着色器"},
    "core.shader_ops.converted_some_skipped": {
        "EN": "Converted {done}; skipped {skipped} already using it",
        "ZH": "已转换 {done} 个；跳过 {skipped} 个已在使用的"},
    "core.shader_ops.warnings_title": {
        "EN": "{n} thing(s) could not be carried over",
        "ZH": "有 {n} 项无法完整转换"},
    "core.shader_ops.add_shader_named": {
        "EN": "Add {name} Shader", "ZH": "添加 {name} 着色器"},
    "core.shader_ops.preview_only": {
        "EN": "Preview only — not a match for the in-game look",
        "ZH": "仅供预览，不保证还原游戏内画面"},
    "core.shader_ops.use_prefab": {
        "EN": "Use Plugin Prefab Material",
        "ZH": "使用插件预制材质"},
    "core.shader_ops.prefab_standard": {
        "EN": "Standard (cloth, most armour and parts)",
        "ZH": "标准（布料、大部分护甲和部件）"},
    "core.shader_ops.prefab_standard_desc": {
        "EN": "BaseDielectricMap / NormalRoughnessOcclusionMap / EmissiveMap / "
              "AlphaTranslucentOcclusionSSSMap, plus detail maps and colour-layer "
              "mask. Bundled from RE Mesh Editor's own cloth.json preset, unmodified",
        "ZH": "BaseDielectricMap / NormalRoughnessOcclusionMap / EmissiveMap / "
              "AlphaTranslucentOcclusionSSSMap，以及细节贴图和颜色层遮罩。"
              "内置自 RE Mesh Editor 自身的 cloth.json 预设，未作修改"},
    "core.shader_ops.prefab_weapon": {
        "EN": "Weapon",
        "ZH": "武器"},
    "core.shader_ops.prefab_weapon_desc": {
        "EN": "Same core slots as Standard but its own Master Material Path, plus "
              "wind and VFX slots instead of Standard's detail-multiblend/ripple. "
              "Bundled from RE Mesh Editor's own weapon.json preset, unmodified",
        "ZH": "核心槽位与标准相同，但主材质不同，且带有风力和 VFX 槽位（标准则是细节"
              "多重混合/波纹）。内置自 RE Mesh Editor 自身的 weapon.json 预设，未作修改"},
    "core.shader_ops.prefab_skin": {
        "EN": "Skin",
        "ZH": "皮肤"},
    "core.shader_ops.prefab_skin_desc": {
        "EN": "Adds SkinMap / BlendNormalMap, which have no PBR recipe and no "
              "vanilla null texture -- left at their bundled placeholder unless "
              "overridden. Bundled from RE Mesh Editor's own skin.json preset, "
              "unmodified",
        "ZH": "增加 SkinMap / BlendNormalMap，这两个槽位没有 PBR 合成方案也没有"
              "官方空白贴图，除非手动覆盖，否则使用插件内置的占位贴图。"
              "内置自 RE Mesh Editor 自身的 skin.json 预设，未作修改"},
    "core.shader_ops.prefab_hair": {
        "EN": "Hair",
        "ZH": "毛发"},
    "core.shader_ops.prefab_hair_desc": {
        "EN": "BaseAlphaMap instead of BaseDielectricMap (not metallic, real "
              "opacity), plus hair flow/shift/overlay slots. Bundled from RE "
              "Mesh Editor's own hair.json preset, unmodified",
        "ZH": "使用 BaseAlphaMap 而非 BaseDielectricMap（非金属，含真实透明度），"
              "以及毛发流向/偏移/叠加槽位。内置自 RE Mesh Editor 自身的 "
              "hair.json 预设，未作修改"},
    "core.shader_ops.prefab_basic": {
        "EN": "Basic (general-purpose)",
        "ZH": "通用（不确定用哪个就用这个）"},
    "core.shader_ops.prefab_basic_desc": {
        "EN": "Same core slots as Standard, plus wind/VFX/hair-overlay/"
              "multi-blend slots -- MHWILDS's own general-purpose fallback "
              "material (Base_Equip.mmtr). Bundled from RE Mesh Editor's own "
              "Character.json preset, unmodified",
        "ZH": "核心槽位与标准相同，额外带风力/VFX/毛发叠加/多重混合槽位——"
              "是荒野本身的通用兜底材质（Base_Equip.mmtr）。内置自 RE Mesh "
              "Editor 自身的 Character.json 预设，未作修改"},
    "core.shader_ops.prefab_re4_standard": {
        "EN": "Standard (body/cloth)",
        "ZH": "标准（身体/布料）"},
    "core.shader_ops.prefab_re4_standard_desc": {
        "EN": "BaseDielectricMap / NormalRoughnessMap (plain normal decode) / "
              "AlphaTranslucentOcclusionCavityMap, plus detail/record-system/"
              "rain slots. Sanitized from RE Mesh Editor's real pbr_cloth.json "
              "preset -- texture paths replaced with vanilla Null placeholders, "
              "everything else unmodified",
        "ZH": "BaseDielectricMap / NormalRoughnessMap（普通法线解码）/ "
              "AlphaTranslucentOcclusionCavityMap，以及细节/记录系统/雨水槽位。"
              "脱敏自 RE Mesh Editor 真实的 pbr_cloth.json 预设——贴图路径换成了"
              "官方空白占位贴图，其余未作修改"},
    "core.shader_ops.prefab_re4_hair": {
        "EN": "Hair",
        "ZH": "毛发"},
    "core.shader_ops.prefab_re4_hair_desc": {
        "EN": "BaseShiftMap instead of BaseDielectricMap (no metallic-alpha "
              "convention), plus secondary-albedo/rim-light slots. Sanitized "
              "from RE Mesh Editor's real pbr_hair.json preset",
        "ZH": "使用 BaseShiftMap 而非 BaseDielectricMap（没有反转 Alpha 表示"
              "金属度的约定），以及第二颜色/边缘光槽位。脱敏自 RE Mesh Editor "
              "真实的 pbr_hair.json 预设"},
    "core.shader_ops.prefab_re4_emissive": {
        "EN": "Emissive (general-purpose)",
        "ZH": "自发光（通用）"},
    "core.shader_ops.prefab_re4_emissive_desc": {
        "EN": "NormalRoughnessCavityMap (hemi-octahedral normal decode) / "
              "OcclusionMap / AlphaTranslucentOcclusionSSSMap / a real "
              "EmissiveMap slot -- a genuinely general-purpose emissive "
              "master material, not eye-specific. Sanitized from RE Mesh "
              "Editor's real Eye_EMI.json preset",
        "ZH": "NormalRoughnessCavityMap（半八面体法线解码）/ OcclusionMap / "
              "AlphaTranslucentOcclusionSSSMap / 真正的 EmissiveMap 槽位——是"
              "通用自发光主材质，不是眼睛专用。脱敏自 RE Mesh Editor 真实的 "
              "Eye_EMI.json 预设"},
    "core.shader_ops.prefab_re9_standard": {
        "EN": "Standard (body/cloth)",
        "ZH": "标准（身体/布料）"},
    "core.shader_ops.prefab_re9_standard_desc": {
        "EN": "BaseDielectricMap / NormalRoughnessMap / "
              "AlphaCavityOcclusionTranslucentMap, plus the Record-system "
              "damage/wet/rain slots. Sanitized from RE Mesh Editor's real "
              "PBR_Cloth.json preset",
        "ZH": "BaseDielectricMap / NormalRoughnessMap / "
              "AlphaCavityOcclusionTranslucentMap，以及 Record 系统的损伤/"
              "潮湿/雨水槽位。脱敏自 RE Mesh Editor 真实的 PBR_Cloth.json 预设"},
    "core.shader_ops.prefab_re9_skin": {
        "EN": "Skin",
        "ZH": "皮肤"},
    "core.shader_ops.prefab_re9_skin_desc": {
        "EN": "SSSCavityOcclusionTranslucentMap instead of "
              "AlphaCavityOcclusionTranslucentMap -- its R is a fixed "
              "constant (no real opacity data), only AO. Sanitized from RE "
              "Mesh Editor's real PBR_Skin.json preset",
        "ZH": "使用 SSSCavityOcclusionTranslucentMap 而非 "
              "AlphaCavityOcclusionTranslucentMap——它的 R 是固定常量（没有"
              "真实透明度数据），只有 AO。脱敏自 RE Mesh Editor 真实的 "
              "PBR_Skin.json 预设"},
    "core.shader_ops.prefab_re9_hair": {
        "EN": "Hair",
        "ZH": "毛发"},
    "core.shader_ops.prefab_re9_hair_desc": {
        "EN": "BaseShiftMap instead of BaseDielectricMap (no metallic-alpha "
              "convention), plus secondary-albedo/specular-flow/rim-light "
              "slots. Sanitized from RE Mesh Editor's real PBR_Hair.json preset",
        "ZH": "使用 BaseShiftMap 而非 BaseDielectricMap（没有反转 Alpha 表示"
              "金属度的约定），以及第二颜色/高光流向/边缘光槽位。脱敏自 RE "
              "Mesh Editor 真实的 PBR_Hair.json 预设"},
    "core.shader_ops.prefab_re9_emissive": {
        "EN": "Emissive (general-purpose)",
        "ZH": "自发光（通用）"},
    "core.shader_ops.prefab_re9_emissive_desc": {
        "EN": "NormalRoughnessCavityMap (hemi-octahedral normal decode) / "
              "OcclusionMap / AlphaTranslucentOcclusionSSSMap / a real "
              "EmissiveMap slot -- confirmed general-purpose (cloth/body/hair "
              "all use the identical Env_Default_Emissive.mmtr). Sanitized "
              "from RE Mesh Editor's real EMI_Body.json preset",
        "ZH": "NormalRoughnessCavityMap（半八面体法线解码）/ OcclusionMap / "
              "AlphaTranslucentOcclusionSSSMap / 真正的 EmissiveMap 槽位——"
              "确认是通用材质（布料/身体/毛发用的都是同一个 "
              "Env_Default_Emissive.mmtr）。脱敏自 RE Mesh Editor 真实的 "
              "EMI_Body.json 预设"},
    "core.shader_ops.prefab_oni_standard": {"EN": "Standard (cloth)", "ZH": "标准（布料）"},
    "core.shader_ops.prefab_oni_standard_desc": {
        "EN": "BaseDielectricMap / NormalRoughnessOcclusionMap / "
              "SSSTranslucentCavityDetailMaskMap / AlphaMap. From a vanilla "
              "V_Chara_PL_Cloth_ALP material",
        "ZH": "BaseDielectricMap / NormalRoughnessOcclusionMap / "
              "SSSTranslucentCavityDetailMaskMap / AlphaMap。取自原版 "
              "V_Chara_PL_Cloth_ALP 材质"},
    "core.shader_ops.prefab_oni_hair": {"EN": "Hair", "ZH": "毛发"},
    "core.shader_ops.prefab_oni_hair_desc": {
        "EN": "BaseDielectricMap / NormalRoughnessOcclusionMap / AlphaMap, plus "
              "the hair flow and shift slots. From a vanilla V_Chara_PL_Hair material",
        "ZH": "BaseDielectricMap / NormalRoughnessOcclusionMap / AlphaMap，以及头发"
              "流向和偏移槽位。取自原版 V_Chara_PL_Hair 材质"},
    "core.shader_ops.prefab_oni_skin": {"EN": "Skin", "ZH": "皮肤"},
    "core.shader_ops.prefab_oni_skin_desc": {
        "EN": "BaseDielectricMap / NormalRoughnessOcclusionMap / "
              "SSSTranslucentCavityDetailMaskMap, no alpha. From a vanilla "
              "V_Chara_PL_Skin material",
        "ZH": "BaseDielectricMap / NormalRoughnessOcclusionMap / "
              "SSSTranslucentCavityDetailMaskMap，无透明。取自原版 V_Chara_PL_Skin 材质"},
    "core.shader_ops.prefab_oni_emissive": {"EN": "Emissive", "ZH": "自发光"},
    "core.shader_ops.prefab_oni_emissive_desc": {
        "EN": "Standard's slots without AlphaMap, plus EmissiveMap. From a "
              "vanilla V_Chara_EM_Bone material",
        "ZH": "标准的槽位去掉 AlphaMap，加上 EmissiveMap。取自原版 V_Chara_EM_Bone 材质"},
    "core.shader_ops.prefab_oni_weapon": {"EN": "Weapon", "ZH": "武器"},
    "core.shader_ops.prefab_oni_weapon_desc": {
        "EN": "BaseDielectricMap / NormalRoughnessOcclusionMap / AlphaMap / "
              "EmissiveMap. From a vanilla V_Chara_WEP_EM_Alpha_3 material",
        "ZH": "BaseDielectricMap / NormalRoughnessOcclusionMap / AlphaMap / "
              "EmissiveMap。取自原版 V_Chara_WEP_EM_Alpha_3 材质"},
    "core.shader_ops.no_preset_selected": {
        "EN": "Pick a prefab or an external preset before converting",
        "ZH": "转换前请先选择一个预制材质或外部预设"},

    # ── core/shapekey_utils.py ───────────────────────────────────────────
    "core.shapekey_utils.err_no_shape_keys": {
        "EN": "This mesh has no shape keys beyond the basis",
        "ZH": "这个网格除了基型没有其它形态键"},
    "core.shapekey_utils.err_no_modifiers": {
        "EN": "No viewport-enabled modifiers to apply",
        "ZH": "没有在视图中启用的修改器可应用"},
    "core.shapekey_utils.err_unstable_modifier": {
        "EN": "These modifiers change topology per shape key, so the keys cannot survive: {names}",
        "ZH": "这些修改器在不同形态键下会改变拓扑，形态键无法保留：{names}"},
    "core.shapekey_utils.err_bone_envelopes": {
        "EN": "The armature modifier uses bone envelopes, whose weights depend on the rest position and therefore differ per shape key",
        "ZH": "骨架修改器启用了骨骼包络，其权重依赖静置位置，在不同形态键下并不相同"},
    "core.shapekey_utils.err_vertex_count": {
        "EN": "Vertex count differs between shape keys ({a} vs {b}); a modifier is welding geometry",
        "ZH": "不同形态键下的点数不一致（{a} vs {b}），有修改器在焊接几何"},

    "core.tex_convert_base.target_name": {"EN": "Output Format", "ZH": "目标输出格式"},
    "core.tex_convert_base.target_dds":  {"EN": "DDS (native)", "ZH": "DDS (原生)"},
    "core.tex_convert_base.target_dds_desc": {
        "EN": "Stop at the DDS the pipeline already produces, without wrapping it in any game's .tex container",
        "ZH": "停在流程本来就会产出的 DDS，不再套任何游戏的 .tex 封装"},

    "core.tex_convert_base.drop_desc": {
        "EN": "Convert the dropped images to DDS. Names that don't match a known slot fall back to BC7 sRGB",
        "ZH": "把拖入的图片转换为 DDS。名字识别不出用途的默认按 BC7 sRGB 处理"},
    "core.tex_convert_base.drop_count":   {"EN": "{n} file(s)", "ZH": "共 {n} 个文件"},
    "core.tex_convert_base.drop_no_files":{"EN": "No files to convert", "ZH": "没有可转换的文件"},
    "core.tex_convert_base.drop_done":    {"EN": "Converted {n} file(s) to DDS", "ZH": "已转换 {n} 个文件为 DDS"},
    "core.tex_convert_base.drop_partial": {"EN": "Converted {n} file(s); failed: {failed}",
                                            "ZH": "已转换 {n} 个；失败：{failed}"},

    "core.tex_convert_base.drop_png_desc": {
        "EN": "Decode the dropped DDS to PNG. Stored bytes only, no gamma conversion — "
              "safe to feed back into PBR compose without shifting the colour curve",
        "ZH": "把拖入的 DDS 解码为 PNG。只还原存储字节，不做任何 gamma 变换——"
              "可以放心喂回 PBR 合成，不会偏移色彩曲线"},
    "core.tex_convert_base.drop_png_done": {"EN": "Decoded {n} file(s) to PNG", "ZH": "已解码 {n} 个文件为 PNG"},
    "core.tex_convert_base.drop_png_partial": {"EN": "Decoded {n} file(s); failed: {failed}",
                                                "ZH": "已解码 {n} 个；失败：{failed}"},

    "core.tex_convert_base.output_size_label":   {"EN": "Output size: {w} x {h}", "ZH": "输出尺寸：{w} x {h}"},
    "core.tex_convert_base.output_size_unknown": {"EN": "Output size: pick a source image to see it",
                                                   "ZH": "输出尺寸：选择来源图片后显示"},
    "core.tex_convert_base.npot_warning": {
        "EN": "Not a power of two, or under 8 px — this can crash the game!",
        "ZH": "尺寸不为 2 的 n 次幂或小于 8，可能会导致游戏崩溃！"},
    "core.tex_convert_base.resize_name": {"EN": "Resize Output", "ZH": "调整输出尺寸"},
    "core.tex_convert_base.width_name":  {"EN": "Width",  "ZH": "宽"},
    "core.tex_convert_base.height_name": {"EN": "Height", "ZH": "高"},
    "core.tex_convert_base.snap_size_desc": {
        "EN": "Fill in the recommended size: snap to the nearest power of two when it is within 15%, otherwise round up to the next one",
        "ZH": "填入推荐尺寸：与最近的 2 的 n 次幂相差 15% 以内时贴到该值，超过 15% 则向上取下一个 2 的 n 次幂"},

    # ── Shared across games ─────────────────────────────────────────────────
    # Collapsed from per-game copies of one identical string; see the D entry
    # in the refactor notes. Reuse these rather than adding a sixth copy.
    "core.export_prep.armor_pack": {"EN": "Armor Pack", "ZH": "装备包"},
    "core.export_prep.export_done": {"EN": "Done: exported {export}, skipped {skip}", "ZH": "完成: 导出 {export}, 跳过 {skip}"},
    "core.export_prep.export_done_with_fail": {"EN": "Done: exported {export}, failed {fail}, skipped {skip}", "ZH": "完成: 导出 {export}, 失败 {fail}, 跳过 {skip}"},
    "core.export_prep.no_armor": {"EN": "No armor", "ZH": "无装备"},
    "core.export_prep.no_armor_pack": {"EN": "No armor pack", "ZH": "无装备包"},
    "core.export_prep.not_set": {"EN": "Not set", "ZH": "未设置"},
    "core.export_prep.pick_armor_placeholder": {"EN": "Select armor...", "ZH": "选择装备..."},
    "core.export_prep.select_all": {"EN": "Select All", "ZH": "全选"},
    "core.export_prep.select_armor_first": {"EN": "Please select an armor set first", "ZH": "请先选择一套装备"},
    "core.export_prep.set_mod_root_first": {"EN": "Please set the Mod Root directory first (the parent folder of natives)", "ZH": "请先设置 Mod Root 目录（natives 的上级文件夹）"},
    "core.facial_bones.facial_bones_added": {"EN": "Added {n} facial bone(s)", "ZH": "已添加 {n} 根表情骨"},
    "core.facial_bones.blink_radius_mult": {
        "EN": "Blink Amplitude", "ZH": "眨眼幅度倍率"},
    "core.mdf_generator_base.active_obj_no_material": {"EN": "The active object has no material", "ZH": "激活物体没有材质"},
    "core.mdf_generator_base.auto": {"EN": "Auto: {name}", "ZH": "自动: {name}"},
    "core.mdf_generator_base.strat_alpha": {"EN": "Alpha", "ZH": "Alpha"},
    "core.mdf_generator_base.strat_color": {"EN": "Base Color", "ZH": "基础色"},
    "core.mdf_generator_base.strat_emissive": {"EN": "Emissive", "ZH": "自发光"},
    "core.mdf_generator_base.strat_metallic": {"EN": "Metallic", "ZH": "金属度"},
    "core.mdf_generator_base.strat_normal": {"EN": "Normal", "ZH": "法线"},
    "core.mdf_generator_base.strat_roughness": {"EN": "Roughness", "ZH": "粗糙度"},
    "core.re_chain_auto.desc": {
        "EN": "One-click create an RE Chain in this game's own format ({ext})",
        "ZH": "一键创建 RE Chain（本游戏的 {ext} 格式）"},
    "core.re_chain_auto.separate_desc": {
        "EN": "Each chain gets its own independent Chain Settings",
        "ZH": "每条链拥有独立的 Chain Settings"},
    "core.re_chain_auto.guess": {"EN": "Guess Groups", "ZH": "猜测分组"},
    "core.re_chain_auto.guess_desc": {
        "EN": "Auto-classify by bone name; same-type chains share one Chain Settings group with "
              "guessed physics parameters written in; unrecognized chains fall into the first group",
        "ZH": "根据骨骼名自动分类，同类型共享一组 Chain Settings 并写入推测物理参数；无法识别的归入第一组"},
    "core.re_chain_auto.auto_create_collection": {"EN": "Auto Create Collection", "ZH": "自动创建集合"},
    "core.re_chain_auto.straighten": {"EN": "Straighten Bone Orientation", "ZH": "骨骼方向预处理"},
    "core.re_chain_auto.auto_refresh": {"EN": "Auto Create (Refresh Bone Colors)",
                                        "ZH": "直接创建（自动刷新骨骼颜色）"},
    "core.re_chain_auto.apply_angle_ramp": {"EN": "Auto Apply Angle Ramp", "ZH": "自动应用角度坡度"},
    "core.re_chain_auto.no_markers_warning": {
        "EN": "The current armature has no markers!", "ZH": "当前骨架没有任何标记！"},
    "core.re_chain_auto.no_markers_suggestion": {
        "EN": "It's recommended to manually mark chains with the physics chain tool before using this feature.",
        "ZH": "建议先使用物理链工具手动标记后再使用此功能。"},
    "core.re_chain_auto.chain_collection": {"EN": "Chain Collection", "ZH": "物理链集合"},
    "core.re_chain_auto.done": {"EN": "RE Chain created", "ZH": "RE Chain 创建完成"},
    "core.re_chain_utils.chain_format": {"EN": "Chain Format", "ZH": "Chain 格式"},
    "core.re_chain_utils.chain_format_chain2_desc": {"EN": "New format, used by MHWilds / RE9", "ZH": "新格式，用于 MHWilds / RE9"},
    "core.re_chain_utils.collection": {"EN": "Collection Name", "ZH": "集合名称"},
    "core.re_chain_utils.create_chain_failed": {"EN": "Failed to create RE Chain", "ZH": "创建 RE Chain 失败"},
    "core.re_chain_utils.reference_character": {"EN": "Reference Character", "ZH": "参考角色"},
    "core.re_chain_utils.select_valid_armature": {"EN": "Please select a valid armature", "ZH": "请选择一个有效的骨架"},
    "core.re_chain_utils.settings_mode": {"EN": "Settings Mode", "ZH": "Settings 模式"},
    "core.re_chain_utils.settings_mode_separate": {"EN": "Separate", "ZH": "各自独立"},
    "core.re_chain_utils.settings_mode_shared": {"EN": "Shared", "ZH": "共享同一"},
    "core.re_chain_utils.settings_mode_shared_desc": {"EN": "All chains share the same Chain Settings", "ZH": "所有链共用同一个 Chain Settings"},
    "core.shader_pack.albd": {"EN": "BaseDielectricMap — RGB base colour, A inverted metallic (not opacity)", "ZH": "BaseDielectricMap — RGB 基础色, A 反转金属度 (不是透明度)"},
    "core.shader_pack.atosss": {"EN": "AlphaTranslucentOcclusionSSSMap — R alpha (real opacity), B AO", "ZH": "AlphaTranslucentOcclusionSSSMap — R 透明度 (真正的不透明度), B 环境光遮蔽"},
    "core.shader_pack.baseshift": {"EN": "BaseShiftMap — RGB base colour. Hair's equivalent of BaseDielectricMap (hair has no metallic-alpha convention)", "ZH": "BaseShiftMap — RGB 基础色。是毛发用来代替 BaseDielectricMap 的槽位（毛发没有反转 Alpha 表示金属度的约定）"},
    "core.shader_pack.emissive": {"EN": "EmissiveMap — emissive colour", "ZH": "EmissiveMap — 自发光颜色"},
    "core.shader_pack.nrm": {"EN": "NormalRoughnessMap — R/G plain tangent-space normal, B unused, A roughness", "ZH": "NormalRoughnessMap — R/G 普通切线空间法线, B 未使用, A 粗糙度"},
    "core.shader_pack.occ": {"EN": "OcclusionMap — a second, plain-greyscale AO source (R=G=B)", "ZH": "OcclusionMap — 第二个环境光遮蔽来源 (纯灰度, R=G=B)"},
    "core.shader_pack.panel_pbr": {"EN": "PBR Inputs", "ZH": "PBR 输入"},
    "core.shader_pack.panel_slots": {"EN": "Game Slots (packed)", "ZH": "游戏槽位 (打包)"},
    "core.shader_pack.panel_slots_emissive": {"EN": "Game Slots (packed) — Emissive", "ZH": "游戏槽位 (打包) — 自发光"},
    "core.shader_pack.panel_slots_hair": {"EN": "Game Slots (packed) — Hair", "ZH": "游戏槽位 (打包) — 毛发"},
    "core.shader_pack.panel_slots_skin": {"EN": "Game Slots (packed) — Skin", "ZH": "游戏槽位 (打包) — 皮肤"},
    "core.shader_pack.panel_slots_standard": {"EN": "Game Slots (packed) — Standard", "ZH": "游戏槽位 (打包) — 标准"},
    "core.shader_pack.pbr_ao_strength": {"EN": "AO strength: 0 = off, 1 = the full map", "ZH": "AO 强度：0 为关闭，1 为完整应用"},
    "core.shader_pack.pbr_emission_strength": {"EN": "Emission strength", "ZH": "自发光强度"},

    # --- chain_convert_ops: cross-game chain port -------------------------------
    "core.chain_convert_ops.desc": {
        "EN": "Re-bind an imported chain collection's colliders to another game's "
              "skeleton, in place. Only the bone each collider hangs off changes; "
              "offsets, radii and the chain nodes themselves are kept as authored. "
              "The target should be a skeleton produced by the RE Mesh port. Merging "
              "two source bones onto one target bone is lossy and cannot be undone "
              "by converting back",
        "ZH": "把已导入的物理链集合的碰撞体改绑到另一个游戏的骨架上，就地修改。"
              "只改碰撞体挂的骨骼，偏移、半径与链节点本身原样保留。目标骨架应当是"
              "「RE Mesh 移植」产出的那一份。两根源骨合并到同一根目标骨是有损的，"
              "反向转换无法还原"},
    "core.chain_convert_ops.source_collection": {
        "EN": "Chain Collection", "ZH": "物理链集合"},
    "core.chain_convert_ops.target_game": {"EN": "Target Game", "ZH": "目标游戏"},
    "core.chain_convert_ops.target_mesh_collection": {
        "EN": "Target Mesh Collection", "ZH": "目标 Mesh 集合"},
    "core.chain_convert_ops.target_no_armature": {
        "EN": "That mesh collection has no armature", "ZH": "该 Mesh 集合没有骨架"},
    "core.chain_convert_ops.target_many_armatures": {
        "EN": "That mesh collection holds {n} armatures ({names}), expected exactly one",
        "ZH": "该 Mesh 集合里有 {n} 个骨架 ({names})，应该只有一个"},
    # Shared by both cross-game ports (chain and mesh): off by default, so the
    # destructive choice is the one that needs an explicit tick.
    "core.port.replace_original": {
        "EN": "Replace the Original", "ZH": "替换原目标"},
    "core.port.replace_original_desc": {
        "EN": "Convert the original in place instead of converting a copy",
        "ZH": "就地转换原对象，而不是转换一份副本"},
    "core.chain_convert_ops.no_chain_collection": {
        "EN": "No chain collection found. Import a .chain/.chain2 first",
        "ZH": "未找到物理链集合，请先导入 .chain/.chain2"},
    "core.chain_convert_ops.pick_target": {
        "EN": "Pick a target mesh collection to check the result",
        "ZH": "选择目标 Mesh 集合后即可查看预检结果"},
    "core.chain_convert_ops.wrong_source_game": {
        "EN": "This collection's armature looks like {found}, not {expected}. "
              "Use the {found} section instead",
        "ZH": "该集合的骨架看起来是 {found}，不是 {expected}。请改用 {found} 板块"},
    "core.chain_convert_ops.stat_bindings": {
        "EN": "{total} collider binding(s): {remapped} re-bound, {kept} unchanged",
        "ZH": "{total} 个碰撞体绑定：{remapped} 个重绑，{kept} 个保持"},
    "core.chain_convert_ops.all_resolved": {
        "EN": "All land on bones the target armature has",
        "ZH": "全部落在目标骨架真实存在的骨骼上"},
    "core.chain_convert_ops.unmapped": {
        "EN": "{n} bone(s) have no mapping: {names}",
        "ZH": "{n} 根骨骼没有映射：{names}"},
    "core.chain_convert_ops.missing": {
        "EN": "{n} bone(s) absent from this armature: {names}. Wrong body part?",
        "ZH": "{n} 根骨骼在此骨架上不存在：{names}。是否选错了部位？"},
    "core.chain_convert_ops.rerouted": {
        "EN": "{n} collider(s) bound by body part where the target rig lacks the preset's bone, e.g. {example}",
        "ZH": "{n} 个碰撞体的预设骨在目标骨架上不存在，已按身体部位改挂，例如 {example}"},
    "core.chain_convert_ops.merged": {
        "EN": "{n} target bone(s) merged, e.g. {example} — lossy, not reversible",
        "ZH": "{n} 根目标骨发生合并，例如 {example} —— 有损，不可逆"},
    "core.chain_convert_ops.done": {
        "EN": "Chain ported to {game}: {remapped} collider(s) re-bound, {kept} unchanged",
        "ZH": "物理链已移植到 {game}：{remapped} 个碰撞体重绑，{kept} 个保持"},
    "core.chain_convert_ops.frames_relocalised": {
        "EN": "{n} angle limit direction(s) re-derived for the target rig's bone "
              "orientation, {kept} needed none",
        "ZH": "{n} 个角度限制朝向已按目标骨架的骨骼朝向重新推算，{kept} 个无需改动"},
    "core.chain_convert_ops.frames_skipped": {
        "EN": "{n} node(s) kept their angle limit as-is: the bone is missing from the "
              "target rig, or the source rig it was measured on is gone",
        "ZH": "{n} 个节点的角度限制保持原样：目标骨架上没有对应骨骼，"
              "或用于测量原朝向的源骨架已不存在"},
    "core.chain_convert_ops.filter_applied": {
        "EN": "Collider Filter Info set on {n} chain setting(s): {path}",
        "ZH": "已为 {n} 个 Chain Settings 设定 Collider Filter Info：{path}"},
    "core.chain_convert_ops.filter_empty": {
        "EN": "(empty, as this game requires)", "ZH": "（按本游戏要求留空）"},
    "core.chain_convert_ops.subdata_added": {
        "EN": "Added the missing chain2 subdata to {n} chain setting(s)",
        "ZH": "已为 {n} 个 Chain Settings 补上缺失的 chain2 subdata"},
    "core.chain_convert_ops.attr_translated": {
        "EN": "Re-encoded the attribute flags on {n} group/setting(s): .chain and "
              ".chain2 number these bits differently, so the value changes but the "
              "meaning is kept",
        "ZH": "已重新编码 {n} 个 Group/Settings 的属性标记：.chain 与 .chain2 的位定义"
              "不同，数值会变但含义保持不变"},
    "core.chain_convert_ops.attr_dropped": {
        "EN": "Attribute flag(s) the target format has no equivalent for were "
              "dropped: {names}",
        "ZH": "目标格式没有对应位的属性标记已被丢弃：{names}"},
    "core.chain_convert_ops.export_with": {
        "EN": "Export with {op}, version {version}",
        "ZH": "请用 {op} 导出，版本 {version}"},
    "core.chain_convert_ops.only_weighted_groups": {
        "EN": "Only Groups Weighted on the Target Mesh", "ZH": "只保留在目标网格上有权重的组"},
    "core.chain_convert_ops.prune_skipped_all": {
        "EN": "None of the {n} group(s) has weight on \"{mesh}\", so none was removed: is it the right mesh?",
        "ZH": "{n} 个组在「{mesh}」上都没有权重，因此一个都没删：目标网格是否选对？"},
    "core.chain_convert_ops.groups_pruned": {
        "EN": "Removed {n} group(s) with no weight on the target mesh ({left} left)",
        "ZH": "移除了 {n} 个在目标网格上没有权重的组（剩 {left} 个）"},
    "core.chain_convert_ops.own_filters": {
        "EN": "Collision filters set the {game} way: {colliders} collider(s), "
              "{groups} group(s), {nodes} node(s)",
        "ZH": "已按 {game} 的方式设置碰撞过滤位：{colliders} 个碰撞体、{groups} 个组、{nodes} 个节点"},
    "core.chain_convert_ops.clsp_restored": {
        "EN": "{n} group(s) collide with {game}'s .clsp colliders again",
        "ZH": "{n} 个组恢复为与 {game} 的 .clsp 碰撞体碰撞"},
    "core.chain_convert_ops.own_no_mask": {
        "EN": "{n} group(s) have CLSP Flags A 0 or -1 and will not collide in {game}: {names}",
        "ZH": "{n} 个组的 CLSP Flags A 为 0 或 -1，在 {game} 中不会碰撞：{names}"},
    "core.chain_convert_ops.header_failed": {
        "EN": "Could not set chain header field(s): {names}",
        "ZH": "无法设置 chain Header 字段：{names}"},
    "core.ctc_port_ops.collider_bit_overflow": {
        "EN": "{n} collider(s) past the 31 clsp slot bits got no bit and collide with nothing",
        "ZH": "{n} 个碰撞体超出 31 个 clsp 槽位，没有分到位，不参与碰撞"},
    "core.chain_convert_ops.header_set": {
        "EN": "Set {n} chain2 header field(s) to {game}'s values",
        "ZH": "已把 {n} 个 chain2 Header 字段改成 {game} 的取值"},
    "core.chain_convert_ops.version_unsupported": {
        "EN": "The enabled chain editor cannot export version {version}, which {game} "
              "needs -- enable the RE-Chain-Editor fork that offers it",
        "ZH": "当前启用的 Chain 编辑器导不出 {game} 需要的 {version} 版本——请改用提供该版本的 RE-Chain-Editor 分支"},
    "core.chain_convert_ops.blocked": {
        "EN": "Cannot convert: some colliders would end up bound to nothing",
        "ZH": "无法转换：部分碰撞体会绑到不存在的骨骼上"},

    # --- scheme_batch_export: RE9 / ONI batch export dialog ---------------------

    "core.scheme_batch_export.will_align_native_skeleton": {
        "EN": "Will align to native skeleton: {name}", "ZH": "将对齐原生骨架: {name}"},
    "core.scheme_batch_export.port_armature_default": {
        "EN": "None picked: the ported body's armature {name} is used",
        "ZH": "未选择：使用移植产出的骨架 {name}"},
    "core.scheme_batch_export.native_skeleton_not_found": {
        "EN": "Native skeleton file not found; the selected armature will be exported directly",
        "ZH": "未找到原生骨架文件，将直接导出选中骨架"},
    "core.scheme_batch_export.copy_bindings": {"EN": "Copy", "ZH": "复制"},
    "core.scheme_batch_export.copy_bindings_desc": {
        "EN": "Copy this group's bound collections (Mesh/MDF2/SFUR/CHAIN2/CLSP), so they "
              "can be pasted onto another group",
        "ZH": "复制这个部位当前绑定的集合（Mesh/MDF2/SFUR/CHAIN2/CLSP），供粘贴到别的部位",
    },
    "core.scheme_batch_export.paste_bindings": {"EN": "Paste", "ZH": "粘贴"},
    "core.scheme_batch_export.paste_bindings_desc": {
        "EN": "Apply the copied bindings to this group -- only for the slots this group "
              "actually has; anything else is skipped",
        "ZH": "把复制的绑定应用到这个部位——只应用这个部位实际存在的槽位，其余的跳过",
    },
    "core.scheme_batch_export.copy_done": {
        "EN": "Copied {n} binding(s) from {group}", "ZH": "已从 {group} 复制 {n} 项绑定"},
    "core.scheme_batch_export.copy_nothing": {
        "EN": "Nothing bound in {group} to copy", "ZH": "{group} 没有已绑定的内容可复制"},
    "core.scheme_batch_export.paste_done": {
        "EN": "Pasted {n} binding(s) onto {group}", "ZH": "已向 {group} 粘贴 {n} 项绑定"},
    "core.scheme_batch_export.paste_nothing": {
        "EN": "Nothing on the clipboard matches a slot {group} has",
        "ZH": "剪贴板里的内容没有一项对得上 {group} 现有的槽位"},
    "core.scheme_batch_export.gpuc_blank": {
        "EN": "blank, written whenever this part's mesh is replaced",
        "ZH": "空文件，替换本部位 mesh 时一并写出"},

    # --- mesh_port_ops: cross-game rig port -------------------------------------
    "core.mesh_port_ops.desc": {
        "EN": "Port a model to another RE Engine game by converting its skeleton: "
              "rename the bones, merge the ones the target game does not have "
              "(moving their weights), add the ones it needs, and re-express bone "
              "axes in the target's convention. Always works on a copy of the "
              "armature and its meshes. Port the skeleton first, then its chain",
        "ZH": "把模型移植到另一个 RE Engine 游戏 —— 转换它的骨架：重命名骨骼、"
              "合并目标游戏没有的骨（连同权重）、补上它需要的骨、并把骨骼轴向"
              "改写成目标游戏的约定。始终在骨架与其网格的副本上操作。"
              "先移植骨架，再移植物理链"},
    "core.mesh_port_ops.skeleton_only": {
        "EN": "Skeleton Only", "ZH": "仅转换骨架"},
    "core.mesh_port_ops.source_collection": {
        "EN": "Mesh Collection", "ZH": "网格集合"},
    "core.mesh_port_ops.no_mesh_collection": {
        "EN": "No .mesh collection in the scene", "ZH": "场景里没有 .mesh 集合"},
    "core.mesh_port_ops.pick_collection": {
        "EN": "Pick the .mesh collection to port", "ZH": "请选择要移植的 .mesh 集合"},
    "core.mesh_port_ops.collection_no_armature": {
        "EN": "This collection holds no armature",
        "ZH": "该集合里没有骨架"},
    "core.mesh_port_ops.collection_many_armatures": {
        "EN": "This collection holds {n} armatures ({names}) -- a .mesh collection "
              "should hold exactly one, so the port would have to guess",
        "ZH": "该集合里有 {n} 个骨架（{names}）—— 正常的 .mesh 集合只应有一个，"
              "否则移植只能靠猜"},
    "core.mesh_port_ops.source_armature": {
        "EN": "Source Armature", "ZH": "源骨架"},
    "core.mesh_port_ops.target_game": {"EN": "Target Game", "ZH": "目标游戏"},
    "core.mesh_port_ops.reference_skeleton": {
        "EN": "Reference Skeleton", "ZH": "参考骨架"},
    "core.mesh_port_ops.pick_target": {
        "EN": "Pick a source armature and target game",
        "ZH": "请选择源骨架与目标游戏"},
    "core.mesh_port_ops.wrong_source_game": {
        "EN": "This armature looks like {found}, not {expected}. "
              "Use the {found} section instead",
        "ZH": "该骨架看起来是 {found}，不是 {expected}。请改用 {found} 板块"},
    "core.mesh_port_ops.stat_plan": {
        "EN": "{renamed} renamed, {merged} merged, {inserted} inserted, {kept} kept",
        "ZH": "{renamed} 根重命名，{merged} 根合并，{inserted} 根新增，{kept} 根保持"},
    "core.mesh_port_ops.name_clash": {
        "EN": "{n} bone(s) collide with a renamed bone and are merged into it, "
              "weights included: {names}",
        "ZH": "{n} 根骨骼与重命名后的骨撞名，已连同权重合并进去：{names}"},
    "core.mesh_port_ops.unplaceable": {
        "EN": "{n} bone(s) the target game needs have no placement rule: {names}",
        "ZH": "{n} 根目标游戏需要的骨骼没有放置规则：{names}"},
    "core.mesh_port_ops.all_resolved": {
        "EN": "Every bone has a destination", "ZH": "每根骨骼都有去处"},
    "core.mesh_port_ops.need_reference": {
        "EN": "This direction needs a reference skeleton to derive the axis "
              "correction from",
        "ZH": "该方向需要参考骨架来推导轴向修正矩阵"},
    "core.mesh_port_ops.pose_mismatch": {
        "EN": "{rejected} bones failed the axis check — the two rigs are not in the "
              "same pose. Run REE to T-Pose on both, then retry",
        "ZH": "{rejected} 根骨骼未通过轴向检验 —— 两套骨架姿态不一致。"
              "请对两者各跑一次「REE 转 T-Pose」后重试"},
    "core.mesh_port_ops.copy_failed": {
        "EN": "Could not copy the armature", "ZH": "复制骨架失败"},
    "core.mesh_port_ops.blocked": {
        "EN": "Cannot port: {detail}", "ZH": "无法移植：{detail}"},
    "core.mesh_port_ops.done": {
        "EN": "Ported to {game} as {name}: {renamed} renamed, {merged} merged, "
              "{inserted} inserted, {corrected} re-oriented, {reparented} re-parented, "
              "{synced} synced to parent",
        "ZH": "已移植到 {game}，产出 {name}：{renamed} 根重命名，{merged} 根合并，"
              "{inserted} 根新增，{corrected} 根改轴，{reparented} 根改挂父骨，"
              "{synced} 根同步父骨朝向"},
    "core.mesh_port_ops.twist_split": {
        "EN": "{n} twist bone(s) had their weights redistributed along the target's "
              "own twist chain",
        "ZH": "{n} 根扭转骨的权重已沿目标游戏自己的扭转链重新分配"},
    "core.mesh_port_ops.twist_clamped": {
        "EN": "{n} twist bone(s) had no counterpart position in the target chain and "
              "were clamped to its nearest end; worst residual roll {residual} of the "
              "driving joint's rotation: {names}",
        "ZH": "{n} 根扭转骨在目标链上没有对应位置，已钳到最近端；"
              "最大残余滚转为驱动关节转动量的 {residual}：{names}"},
    "core.mesh_port_ops.split_unbacked": {
        "EN": "{n} twist weight target(s) are not built by this port, so their weights "
              "would drive nothing: {names}",
        "ZH": "{n} 个扭转权重目标不会被本次移植创建，权重会落到没有骨骼驱动的顶点组上："
              "{names}"},
    "core.mesh_port_ops.rejected": {
        "EN": "{n} bone(s) kept the source convention (no trustworthy correction): "
              "{names}",
        "ZH": "{n} 根骨骼保留了源约定（没有可信的修正矩阵）：{names}"},
    "core.mesh_port_ops.reframed": {
        "EN": "{n} bone(s) took the reference skeleton's orientation: {names}",
        "ZH": "{n} 根骨骼的朝向改为参考骨架的朝向：{names}"},
    "core.mesh_port_ops.reframed_jcns": {
        "EN": "jcns naming re-oriented bones, check them in the target game: {names}",
        "ZH": "以下 jcns 用到了改过朝向的骨骼，请在目标游戏中检查：{names}"},

    # --- mhwi_port_ops: MHWI -> MHWS rebuild --------------------------------------
    "core.mhwi_port_ops.desc": {
        "EN": "Convert a .mod3 collection into a .mesh collection",
        "ZH": "将 mod3 集合转换为 mesh 集合"},
    "core.mhwi_port_ops.rebuild_note": {
        "EN": "Wilds' reference model is imported automatically (T-posed, facial "
              "bones merged) and becomes the output skeleton",
        "ZH": "会自动导入荒野参考模型（转 T-Pose、合并面部骨），并以它作为产出骨架"},
    # MHWI's importer produces .mod3 collections, not the .mesh ones every RE-side
    # tool talks about; saying ".mesh" here sent users looking for the wrong thing.
    "core.mhwi_port_ops.no_mod3_collection": {
        "EN": "No .mod3 collection in the scene", "ZH": "场景中没有 .mod3 集合"},
    "core.mhwi_port_ops.source_collection": {
        "EN": "Source Collection", "ZH": "源集合"},
    "core.mhwi_port_ops.reference_skeleton": {
        "EN": "Wilds Reference", "ZH": "荒野参考骨架"},
    "core.mhwi_port_ops.tpose_note": {
        "EN": "The reference is T-posed automatically: MHWI's bind pose is already an "
              "exact T-pose, while Wilds ships in an A-pose 42 degrees away",
        "ZH": "参考骨架会自动转 T-Pose：世界的绑定姿势本身就是精确 T-Pose，"
              "而荒野原生是相差 42° 的 A-Pose"},
    "core.mhwi_port_ops.pick_collection": {
        "EN": "Pick a .mod3 collection holding exactly one armature",
        "ZH": "请选择一个恰好含一具骨架的 .mod3 集合"},
    "core.mhwi_port_ops.not_mhwi": {
        "EN": "That rig is not from MHW Model Editor (its bones are not MhBone_NNN)",
        "ZH": "该骨架不是 MHW Model Editor 导入的（骨骼名不是 MhBone_NNN）"},
    "core.mhwi_port_ops.need_reference": {
        "EN": "A Wilds reference skeleton is required: MHWI stores no bone "
              "orientation at all, so it can only come from the reference",
        "ZH": "必须提供荒野参考骨架：世界的骨架完全不存骨骼朝向，只能取自参考"},
    "core.mhwi_port_ops.preset_load_failed": {
        "EN": "Could not load the MHWI/Wilds bone presets",
        "ZH": "加载世界／荒野骨骼预设失败"},
    "core.mhwi_port_ops.stat": {
        "EN": "Rebuilt as {name}: {bones} bones, {meshes} mesh(es), "
              "{thumbs} thumb joint(s) swung, {grafted} physics bone(s) grafted",
        "ZH": "已重建为 {name}：{bones} 根骨骼，{meshes} 个网格，"
              "{thumbs} 节拇指旋转，{grafted} 根物理骨嫁接"},
    "core.mhwi_port_ops.physics_orphans": {
        "EN": "{n} physics bone(s) hang off a bone the new rig has no counterpart "
              "for and were not grafted: {names}",
        "ZH": "{n} 根物理骨挂在新骨架没有对应物的骨上，未嫁接：{names}"},
    "core.mhwi_port_ops.physics_rehomed": {
        "EN": "{n} physics bone(s) attached further up, their own parent having no "
              "MHWilds counterpart: {pairs}. They will follow more of that limb's "
              "motion than they did in World",
        "ZH": "{n} 根物理骨改挂到了更上一级，因为它们原本的父骨在荒野没有对应：{pairs}。"
              "它们会比在世界里跟随更多该肢体的运动"},
    "core.mhwi_port_ops.unknown_ids": {
        "EN": "{n} bone id(s) are neither base skeleton nor a physics id, and were "
              "kept as-is: {names}",
        "ZH": "{n} 根骨骼的 ID 既不属于基础骨架也不在物理骨范围内，已原样保留：{names}"},
    "core.mhwi_port_ops.ref_missing": {
        "EN": "{n} target bone(s) are absent from the chosen reference and were not "
              "aligned: {names}",
        "ZH": "{n} 根目标骨骼在所选参考骨架中不存在，未参与对齐：{names}"},

    # --- ctc_port_ops: MHWI physics -> MHWilds physics ---------------------------
    "core.ctc_port_ops.desc": {
        "EN": "Convert a .ctc collection into a .chain2 collection. Collision shapes imported from a .ccl come across into the same collection; that collection can then be exported as a .clsp",
        "ZH": "将 ctc 集合转换为 chain2 集合。如果 ctc 集合内包含了通过 ccl 导入的碰撞体，也会一并转换到 chain2 集合内，导出时可将包含碰撞体的 chain2 导出为 clsp"},
    "core.ctc_port_ops.no_ctc_collection": {
        "EN": "No .ctc collection in the scene", "ZH": "场景中没有 .ctc 集合"},
    "core.ctc_port_ops.no_armature": {
        "EN": "No armature in the scene", "ZH": "场景中没有骨架"},
    "core.ctc_port_ops.source_collection": {
        "EN": "Source .ctc", "ZH": "源 .ctc 集合"},
    "core.ctc_port_ops.target_armature": {
        "EN": "Target Armature", "ZH": "目标骨架"},
    "core.ctc_port_ops.migrate_flags": {
        "EN": "Migrate Flags", "ZH": "迁移标志位"},
    "core.ctc_port_ops.flags_basic": {"EN": "Basic", "ZH": "基础"},
    "core.ctc_port_ops.flags_basic_desc": {
        "EN": "Angle limit only -- the one flag measured to behave the same in both "
              "games. The rest keep MHWilds' own defaults rather than MHWI's values",
        "ZH": "只迁移角度限制 —— 实测中唯一在两个游戏里行为一致的标志位。"
              "其余保留荒野自己的默认值，而不是照搬 MHWI 的取值"},
    "core.ctc_port_ops.flags_all": {"EN": "All", "ZH": "全部"},
    "core.ctc_port_ops.flags_all_desc": {
        "EN": "Every flag with a same-named counterpart. Reproduces the source "
              "exactly, but the names match where the behaviour does not -- expect "
              "to adjust",
        "ZH": "迁移所有同名对应的标志位。能精确复现源文件，"
              "但这些标志位名字相同而行为并不相同，预计需要手动调整"},
    "core.ctc_port_ops.deferred_flags": {
        "EN": "{n} flag(s) left at MHWilds' defaults (Basic mode)",
        "ZH": "{n} 个标志位保留荒野默认值（基础模式）"},
    "core.ctc_port_ops.rebuild_note": {
        "EN": "Pick the ported rig, not the MHWI one. Physics bones keep their "
              "names; base bones are remapped with the same table the model port used",
        "ZH": "请选移植后的骨架，而不是 MHWI 的。物理骨保持原名，"
              "基础骨用与模型移植同一张映射表改名"},
    "core.ctc_port_ops.game_mhwi": {"EN": "MHWI", "ZH": "怪猎世界"},
    "core.ctc_port_ops.detect_ok": {
        "EN": "Target armature reads as {game} -- matches the chosen target",
        "ZH": "目标骨架识别为{game}，与所选目标游戏一致"},
    "core.ctc_port_ops.detect_mismatch": {
        "EN": "Target armature reads as {found}, but the target game is {chosen}. "
              "Base bones would be renamed to {chosen}'s names on a rig that is not "
              "one",
        "ZH": "目标骨架识别为{found}，但目标游戏选的是{chosen}。"
              "基础骨会按{chosen}的命名改名，而这根骨架并不是{chosen}的"},
    "core.ctc_port_ops.detect_is_source": {
        "EN": "That is the MHWI rig the .ctc came off, not a ported one -- pick the "
              "output of the model port instead",
        "ZH": "这是 .ctc 所属的 MHWI 源骨架，不是移植后的骨架——请改选模型移植的产出"},
    "core.ctc_port_ops.detect_unknown": {
        "EN": "Could not tell which game this armature is from. Pick the ported rig, "
              "not the MHWI one -- base bones are remapped, physics bones keep their "
              "names",
        "ZH": "无法识别这根骨架属于哪个游戏。请选移植后的骨架而不是 MHWI 的——"
              "基础骨会改名，物理骨保持原名"},
    "core.ctc_port_ops.pick_inputs": {
        "EN": "Pick a .ctc collection and a target armature",
        "ZH": "请选择一个 .ctc 集合和目标骨架"},
    "core.ctc_port_ops.need_chain_editor": {
        "EN": "RE Chain Editor is not enabled -- this port is built through its own "
              "operators",
        "ZH": "未启用 RE Chain Editor —— 本移植通过它自己的算子构建"},
    "core.ctc_port_ops.preset_load_failed": {
        "EN": "Could not load the MHWI/MHWilds bone presets",
        "ZH": "无法加载 MHWI／荒野骨骼预设"},
    "core.ctc_port_ops.nothing_to_port": {
        "EN": "That collection has no chains and no collision shapes",
        "ZH": "该集合里既没有链条也没有碰撞体"},
    "core.ctc_port_ops.build_failed": {
        "EN": "Could not create the chain2 collection",
        "ZH": "无法创建 chain2 集合"},
    "core.ctc_port_ops.stat": {
        "EN": "Built {name}: {settings} settings, {groups} groups, {nodes} nodes, "
              "{colliders} colliders, {frames} angle limits",
        "ZH": "已生成 {name}：{settings} 组参数、{groups} 条链、{nodes} 个节点、"
              "{colliders} 个碰撞体、{frames} 个角度限制朝向"},
    "core.ctc_port_ops.unresolved_bones": {
        "EN": "{n} binding(s) landed on no bone of the target rig and will do "
              "nothing in game: {names}",
        "ZH": "{n} 处绑定在目标骨架上找不到对应骨骼，进游戏后不会起作用：{names}"},
    "core.ctc_port_ops.chains_failed": {
        "EN": "{n} chain(s) could not be built", "ZH": "{n} 条链未能建立"},
    "core.ctc_port_ops.colliders_failed": {
        "EN": "{n} collision shape(s) could not be built",
        "ZH": "{n} 个碰撞体未能建立"},
    "core.ctc_port_ops.node_mismatch": {
        "EN": "{n} chain(s) came out with their nodes in an unexpected order -- "
              "their parameters were left alone rather than written to the wrong node",
        "ZH": "{n} 条链的节点顺序与源文件不符 —— 其参数已跳过写入，"
              "以免写到错误的节点上"},
    "core.ctc_port_ops.unmapped_enums": {
        "EN": "{n} node(s) use a mode with no MHWilds equivalent and kept the default",
        "ZH": "{n} 个节点使用了荒野没有对应值的模式，已保留默认值"},
    "core.ctc_port_ops.dropped": {
        "EN": "Not carried over (no MHWilds counterpart): {names}",
        "ZH": "未搬运（荒野无对应）：{names}"},

    # --- mrl3_port_ops: MHWI material -> MHWilds material -------------------------
    "core.mrl3_port_ops.desc": {
        "EN": "Convert a .mrl3 collection into a .mdf2 collection. Every material uses the Base_Equip material; to switch one, use \"Convert to another MDF material\" in the MHWS section",
        "ZH": "将 mrl3 集合转换为 mdf2 集合。所有材质将使用 Base_Equip 材质，如有需求请使用 MHWS 板块的「转换为其他 MDF 材质」来换用其他材质"},
    "core.mrl3_port_ops.no_mrl3_collection": {
        "EN": "No .mrl3 collection in the scene", "ZH": "场景中没有 .mrl3 集合"},
    "core.mrl3_port_ops.source_collection": {
        "EN": "Source Collection", "ZH": "源集合"},
    "core.mrl3_port_ops.dest_base_path": {
        "EN": "Texture Base Path", "ZH": "贴图基础路径"},
    # An example rather than a description: the field wants the segment between the
    # game's texture root and the file name, and showing one is shorter than saying it.
    "core.mrl3_port_ops.base_path_example": {
        "EN": "Example: Author/Name", "ZH": "路径示例：Author/Name"},
    "core.mrl3_port_ops.export_root_hint": {
        "EN": "Where the converted textures are written",
        "ZH": "导出目录"},
    "core.mrl3_port_ops.migrate_params": {
        "EN": "Migrate Params", "ZH": "迁移参数"},
    # ── MHWI -> MHRS batch port ────────────────────────────────────────────────
    # Part names, gender labels and the texture-path pair are deliberately absent:
    # this dialog reuses mhrs.batch_export.part_* / gender_* and
    # core.mrl3_port_ops.dest_base_path, because they are the same words about the
    # same things and a second copy would be a second thing to keep in step.
    "core.mhwi_batch_port_ops.desc": {
        "EN": "Port a whole MHWI armor set to MH Rise in one pass: model, materials "
              "and physics for every part, then export",
        "ZH": "一次性将整套 MHWI 装备移植到怪猎崛起：逐部位的模型、材质、物理，并导出"},
    "core.mhwi_batch_port_ops.scan": {"EN": "Scan", "ZH": "解析"},
    "core.mhwi_batch_port_ops.source_root_missing": {
        "EN": "Set the MHWI mod root first", "ZH": "请先设置 MHWI Mod 根目录"},
    "core.mhwi_batch_port_ops.not_scanned": {
        "EN": "Not scanned yet", "ZH": "尚未解析"},
    "core.mhwi_batch_port_ops.scan_stale": {
        "EN": "This list was scanned from a different MHWI root - it will be "
              "re-scanned before porting",
        "ZH": "这个列表来自另一个 MHWI 根目录 —— 移植前会自动重新解析"},
    "core.mhwi_batch_port_ops.rescanned": {
        "EN": "MHWI root changed - re-scanned before porting",
        "ZH": "MHWI 根目录已变更 —— 移植前已重新解析"},
    "core.mhwi_batch_port_ops.set_gone": {
        "EN": "That set is not in the new MHWI root - pick one again",
        "ZH": "新的 MHWI 根目录里没有这套装备，请重新选择"},
    "core.mhwi_batch_port_ops.nothing_found": {
        "EN": "No armor found under nativePC/pl/{f,m}_equip",
        "ZH": "在 nativePC/pl/{f,m}_equip 下没有找到装备"},
    "core.mhwi_batch_port_ops.source_group": {
        "EN": "Source Set", "ZH": "来源装备"},
    "core.mhwi_batch_port_ops.skip_no_mod3": {
        "EN": "no .mod3 - skipped", "ZH": "缺 mod3，跳过"},
    "core.mhwi_batch_port_ops.skip_no_mrl3": {
        "EN": "no .mrl3 - skipped", "ZH": "缺 mrl3，跳过"},
    "core.mhwi_batch_port_ops.no_physics": {
        "EN": "no physics - inherits the body's",
        "ZH": "无物理，继承躯干"},
    "core.mhwi_batch_port_ops.no_physics_alone": {
        "EN": "no physics", "ZH": "无物理"},
    "core.mhwi_batch_port_ops.full": {
        "EN": "model + materials + physics", "ZH": "模型 + 材质 + 物理"},
    "core.mhwi_batch_port_ops.target_hint": {
        "EN": "Which vanilla armor slot the ported set replaces",
        "ZH": "移植后的装备覆盖哪一套原版装备"},
    "core.mhwi_batch_port_ops.target_armor": {
        "EN": "Target Armor", "ZH": "目标装备"},
    "core.mhwi_batch_port_ops.skip_textures": {
        "EN": "Skip Textures", "ZH": "不处理贴图"},
    # No key for the checkbox's own tooltip: Blender reads a property's
    # ``description`` once at registration, so a T() there would freeze whichever
    # language was active at import.  The caveat is drawn as a label instead, which
    # is re-translated every redraw.
    "core.mhwi_batch_port_ops.skip_textures_hint": {
        "EN": "Paths are filled, but the .tex must already be on disk from an "
              "earlier full port",
        "ZH": "路径照常填写，但 .tex 须已由此前的完整移植写入磁盘"},
    "core.mhwi_batch_port_ops.import_failed": {
        "EN": "Import failed - is MHW Model Editor enabled?",
        "ZH": "导入失败 —— 是否已启用 MHW Model Editor？"},
    "core.mhwi_batch_port_ops.no_portable_part": {
        "EN": "No part has both a .mod3 and a .mrl3",
        "ZH": "没有任何部位同时具备 mod3 和 mrl3"},
    # No file count.  The obvious one to reach for is the number of bindings, and
    # it is wrong by a wide margin: the blank files, the ``user.2``, the shadow mesh
    # and every ``.tex`` are all written without one.  Naming the destination is
    # both true and the thing the user actually needs next.
    "core.mhwi_batch_port_ops.stat": {
        "EN": "Batch port done: {ported} part(s) ported, {skipped} skipped -> {armor}",
        "ZH": "批量移植完成：移植 {ported} 个部位，跳过 {skipped} 个 → {armor}"},

    # ── MHWS -> MHRS batch ──
    # Per-step failures, recorded on the part rather than raised: one part failing
    # does not stop the set.  Each is reported when the step's own output
    # collection is not there afterwards, which is the only reliable signal --
    # the operators return FINISHED whether or not their dynamic enum inputs
    # resolved.  The traceback, when there is one, goes to the console.
    "core.mhws_batch_port.mesh_failed": {
        "EN": "Model port produced nothing", "ZH": "模型移植没有产出"},
    "core.mhws_batch_port.mdf_failed": {
        "EN": "Material port produced nothing", "ZH": "材质移植没有产出"},
    "core.mhws_batch_port.chain_failed": {
        "EN": "Physics port produced nothing", "ZH": "物理移植没有产出"},
    "core.mhws_batch_port.skip_no_mesh": {
        "EN": "no .mesh - skipped", "ZH": "缺 mesh，跳过"},
    "core.mhws_batch_port.skip_no_mdf2": {
        "EN": "no .mdf2 - skipped", "ZH": "缺 mdf2，跳过"},
    "core.ctc_port_ops.target_label": {"EN": "Target Game", "ZH": "目标游戏"},
    "core.ctc_port_ops.target_mhws": {"EN": "MHWS", "ZH": "怪猎荒野"},
    "core.ctc_port_ops.target_mhws_desc": {
        "EN": "Build a MHWilds .chain2", "ZH": "生成怪猎荒野的 .chain2"},
    "core.ctc_port_ops.target_mhrs": {"EN": "MHRS", "ZH": "怪猎崛起"},
    "core.ctc_port_ops.target_mhrs_desc": {
        "EN": "Build a MH Rise .chain (v48). The scene objects are the same either "
              "way -- only the export format and the group attribute bits differ, "
              "and those are re-encoded rather than carried",
        "ZH": "生成怪猎崛起的 .chain（v48）。两者的场景对象完全相同——"
              "只有导出格式和 Group 属性位不同，而后者会被重新编码而非照搬"},
    "core.mhwi_port_ops.target_label": {"EN": "Target Game", "ZH": "目标游戏"},
    "core.mhwi_port_ops.target_mhws": {"EN": "MHWS", "ZH": "怪猎荒野"},
    "core.mhwi_port_ops.target_mhws_desc": {
        "EN": "Rebuild onto MHWilds' skeleton: lift to its ground origin, swing the "
              "thumbs 29 degrees onto its splay, then run its two skeleton passes",
        "ZH": "重建到怪猎荒野骨架：抬升到其地面原点、把拇指旋转 29 度对上其外张角度，"
              "再跑荒野的两个骨架优化"},
    "core.mhwi_port_ops.target_mhrs": {"EN": "MHRS", "ZH": "怪猎崛起"},
    "core.mhwi_port_ops.target_mhrs_desc": {
        "EN": "Rebuild onto MH Rise's skeleton. Measured to share MHWI's rest frame "
              "exactly, so there is no lift and no thumb swing -- this is a rename "
              "and a rig swap, nothing is moved",
        "ZH": "重建到怪猎崛起骨架。实测与 MHWI 处于同一静止姿态坐标系，"
              "所以既不抬升也不旋转拇指——只是重命名加换骨架，不移动任何东西"},
    "core.mrl3_port_ops.target_label": {"EN": "Target Game", "ZH": "目标游戏"},
    "core.mrl3_port_ops.target_mhws": {"EN": "MHWS", "ZH": "怪猎荒野"},
    "core.mrl3_port_ops.target_mhws_desc": {
        "EN": "Build MHWilds materials from the MRL3 -- the direct conversion",
        "ZH": "从 MRL3 直接生成怪猎荒野材质"},
    "core.mrl3_port_ops.target_mhrs": {"EN": "MHRS", "ZH": "怪猎崛起"},
    "core.mrl3_port_ops.target_mhrs_desc": {
        "EN": "Build MHWilds materials, then port those to MHRS in the same click. "
              "MHRS has one shader with far fewer knobs, so most parameters have "
              "nowhere to land -- 6 of 23 survive, and a direct conversion could "
              "only manage 8",
        "ZH": "先生成怪猎荒野材质，再在同一次操作里转到怪猎崛起。崛起只有一个着色器、"
              "旋钮少得多，所以多数参数无处可去——23 个里只有 6 个能保留，"
              "即使做直连转换也只能到 8 个"},
    "core.mrl3_port_ops.relayed": {
        "EN": "Then ported to MHRS: {name}, {n} material(s), {tex} texture "
              "binding(s) carried. The MHWilds intermediate was removed",
        "ZH": "已继续转到怪猎崛起：{name}，{n} 个材质，带过 {tex} 条贴图绑定。"
              "中间的荒野集合已删除"},
    "core.mrl3_port_ops.relay_failed": {
        "EN": "The MHWilds materials were built, but the MHRS step failed ({err}). "
              "The MHWilds collection was kept",
        "ZH": "荒野材质已生成，但转崛起这一步失败（{err}），荒野集合已保留"},
    "core.mrl3_port_ops.relay_no_result": {
        "EN": "The MHRS step reported success but produced no collection; the "
              "MHWilds collection was kept",
        "ZH": "转崛起这一步报告成功却没有产出集合，荒野集合已保留"},
    "core.mrl3_port_ops.params_basic": {"EN": "Basic", "ZH": "基础"},
    "core.mrl3_port_ops.params_basic_desc": {
        "EN": "Metallic, roughness and translucency only -- the three whose meaning "
              "and 0..1 scale are the same in both engines",
        "ZH": "只迁移金属度、粗糙度、透光 —— 这三个在两个引擎里含义与 0..1 "
              "量纲都相同"},
    "core.mrl3_port_ops.params_all": {"EN": "All", "ZH": "全部"},
    "core.mrl3_port_ops.params_all_desc": {
        "EN": "Everything that has a counterpart, including base colour and the "
              "emissive factor split into colour and power. Their scales are not "
              "calibrated between the engines, so expect to adjust them",
        "ZH": "迁移所有能对应的参数，包括基础色，以及拆成颜色与强度两项的自发光因子。"
              "这些量纲在两个引擎间未经标定，预计需要手动调整"},
    "core.mrl3_port_ops.convert_textures": {
        "EN": "Convert Textures", "ZH": "转换贴图"},
    "core.mrl3_port_ops.cull_unused": {
        "EN": "Cull Unused Materials", "ZH": "剔除未使用材质"},
    "core.mrl3_port_ops.mod3_collection": {
        "EN": "Reference .mod3", "ZH": "参考 mod3 集合"},
    "core.mrl3_port_ops.no_mod3_collection": {
        "EN": "No .mod3 collection in the scene", "ZH": "场景中没有 .mod3 集合"},
    "core.mrl3_port_ops.pick_mod3": {
        "EN": "Pick the .mod3 collection these materials belong to",
        "ZH": "请选择这些材质所属的 .mod3 集合"},
    "core.mrl3_port_ops.all_culled": {
        "EN": "No material matches a mesh in that .mod3 collection -- wrong "
              "collection picked?",
        "ZH": "没有任何材质匹配该 .mod3 集合中的网格 —— 是不是选错集合了？"},
    # Says which collection decides, and nothing else.  The reason the default is on
    # -- MHWilds refuses to load a model whose .mdf2 carries an unused material, where
    # MHWI merely ignores it -- lives on the ``cull_unused`` property in
    # mrl3_port_ops.py; it is a maintainer's fact, not something to re-read on every
    # run (user, 2026-08-16).
    "core.mrl3_port_ops.cull_note": {
        "EN": "Drops materials no mesh in this .mod3 collection uses",
        "ZH": "剔除 mod3 集合中没有使用到的材质"},
    "core.mrl3_port_ops.culled": {
        "EN": "{n} material(s) had no mesh and were dropped: {names}",
        "ZH": "{n} 个材质没有对应网格，已丢弃：{names}"},
    "core.mrl3_port_ops.no_targets": {
        "EN": "That collection holds no mrl3 materials",
        "ZH": "该集合中没有 mrl3 材质"},
    "core.mrl3_port_ops.no_prefab": {
        "EN": "The bundled MHWilds Base_Equip prefab is missing",
        "ZH": "缺少内置的荒野 Base_Equip 预制材质"},
    "core.mrl3_port_ops.source_root_missing": {
        "EN": "MHWI mod root is not set, so no texture could be read; materials were "
              "built without them",
        "ZH": "未设置 MHWI 的 Mod 根目录，无法读取任何贴图；材质已建立但不含贴图"},
    "core.mrl3_port_ops.stat": {
        "EN": "Built {name}: {built} material(s), {textures} texture(s) written, "
              "{migrated} param(s) migrated, {skipped} skipped",
        "ZH": "已生成 {name}：{built} 个材质，写出 {textures} 张贴图，"
              "迁移 {migrated} 个参数，跳过 {skipped} 个"},
    "core.mrl3_port_ops.failed": {
        "EN": "{n} material(s) could not be built", "ZH": "{n} 个材质建立失败"},
    "core.mrl3_port_ops.missing_tex": {
        "EN": "{n} source texture(s) could not be read: {names}",
        "ZH": "{n} 张源贴图无法读取：{names}"},
    "core.mrl3_port_ops.unportable": {
        "EN": "Dropped, MHWilds has no counterpart slot: {names}",
        "ZH": "已丢弃，荒野没有对应的贴图槽：{names}"},
    "core.mrl3_port_ops.rescaled": {
        "EN": "{n} texture(s) were rescaled to match the material's largest: {names}",
        "ZH": "{n} 张贴图被缩放到该材质的最大尺寸：{names}"},

    # --- ref_model / ref_model_ops: import a vanilla reference body ---------------
    "core.ref_model.female": {"EN": "Female", "ZH": "女性"},
    "core.ref_model.male": {"EN": "Male", "ZH": "男性"},
    "core.ref_model_ops.desc": {
        "EN": "Import the game's vanilla reference body. Optionally simplify it "
              "first: merge the facial rig and the auxiliary bones into the bones "
              "that carry them, then convert to T-pose",
        "ZH": "导入本游戏的原版参考模型。可选先做简化："
              "把脸部骨骼与辅助骨骼连同权重合并到承载它们的骨上，再转成 T-Pose"},
    "core.ref_model_ops.model": {"EN": "Model", "ZH": "模型"},
    "core.ref_model_ops.to_tpose": {"EN": "Convert to T-Pose", "ZH": "转 T-Pose"},
    "core.ref_model_ops.merge_facial": {
        "EN": "Merge Facial Bones", "ZH": "合并面部骨骼"},
    "core.ref_model_ops.merge_aux": {
        "EN": "Merge Auxiliary Bones", "ZH": "合并辅助骨骼"},
    "core.ref_model_ops.no_native_skeleton": {
        "EN": "No native skeleton is bundled for this game, so auxiliary bones "
              "cannot be told apart from base ones",
        "ZH": "本游戏未内置原生骨架，无法区分辅助骨与基础骨"},
    "core.ref_model_ops.no_facial_rig": {
        "EN": "This game's facial rig is a separate head skeleton, so the "
              "reference body carries no facial bones to merge",
        "ZH": "本游戏的表情骨架是独立的头部骨架，参考模型的身体骨架上没有可合并的表情骨"},
    "core.ref_model_ops.no_model": {
        "EN": "No reference model registered for this game",
        "ZH": "本游戏未登记参考模型"},
    "core.ref_model_ops.file_missing": {
        "EN": "The bundled model file is missing", "ZH": "内置模型文件缺失"},
    "core.ref_model_ops.shared_mesh": {
        "EN": "Full reference model pack not installed, using the generic model instead",
        "ZH": "未安装完整参考模型包，使用通用模型替代"},
    "core.reference_pack.desc": {
        "EN": "Install the reference model pack (the vanilla body FBX of every character), "
              "downloaded separately from the release page. Without it, reference models "
              "use the Wilds female mesh on each character's own skeleton",
        "ZH": "安装参考模型包（各角色原版身体 FBX），在发布页单独下载。不装时，参考模型用荒野女体网格配各角色原版骨架"},
    "core.reference_pack.button": {
        "EN": "Install Reference Model Pack", "ZH": "安装参考模型包"},
    "core.reference_pack.status": {
        "EN": "Reference model pack: {n} models installed",
        "ZH": "参考模型包：已装 {n} 个模型"},
    "core.reference_pack.none": {
        "EN": "Reference model pack not installed (optional)",
        "ZH": "未装参考模型包（可选）"},
    "core.reference_pack.done": {
        "EN": "Installed {n} reference models", "ZH": "已装入 {n} 个参考模型"},
    "core.reference_pack.empty": {
        "EN": "No reference model found in this zip", "ZH": "这个 zip 里没有参考模型"},
    "core.reference_pack.failed": {
        "EN": "Could not install the pack: {err}", "ZH": "安装失败：{err}"},
    "core.ref_model_ops.need_mbt": {
        "EN": "Needs Modder Batch Tool (and MHW Model Editor) installed and enabled",
        "ZH": "需要安装并启用 Modder Batch Tool（以及 MHW Model Editor）"},
    "core.ref_model_ops.import_failed": {
        "EN": "Import produced no armature", "ZH": "导入后未得到骨架"},
    "core.ref_model_ops.posed": {"EN": "T-posed", "ZH": "已转 T-Pose"},
    "core.ref_model_ops.mesh_collection": {
        "EN": "Create Mesh Collection", "ZH": "创建 Mesh 集合"},
    "core.ref_model_ops.mesh_collection_skipped": {
        "EN": "RE Mesh Editor not found, so no mesh collection was created",
        "ZH": "未找到 RE Mesh Editor，未创建 Mesh 集合"},
    "core.ref_model_ops.done": {
        "EN": "Imported {name}: {facial} facial bone(s) merged, {aux} auxiliary, {pose}",
        "ZH": "已导入 {name}：合并面部骨 {facial} 根，辅助骨 {aux} 根，{pose}"},

    # ══════════════════════════════════════════════════════════════════════
    # core/export_autofix.py -- 「导出前自动修正」 and its gear dropdown
    # ══════════════════════════════════════════════════════════════════════
    "core.export_autofix.toggle": {
        "EN": "Auto-fix Before Export", "ZH": "导出前自动修正"},
    "core.export_autofix.toggle_tip": {
        "EN": "Before export, fix the problems that need no decision: face triangulation, "
              "weight cleanup, mirrored transforms, texture path spelling, empty texture "
              "paths, missing vertex colours, non-English material names, physics constraint "
              "targets (vertex colours and physics targets: MH Wilds only). The gear chooses which",
        "ZH": "导出前自动修掉不需要判断的问题：面部三角化、权重清理、镜像变换、贴图路径写法、"
              "空贴图路径、顶点色补齐、材质名转英文、物理约束目标补齐（顶点色与物理两项仅荒野）。齿轮里可以选修哪些"},
    "core.export_autofix.item_triangulate": {"EN": "Triangulate Face", "ZH": "面部三角化"},
    "core.export_autofix.tip_triangulate": {
        "EN": "Temporarily triangulate meshes weighted to the head bone; removed after export",
        "ZH": "导出时临时三角化挂在头骨上的网格，导出后移除"},
    "core.export_autofix.item_weights": {"EN": "Weight Cleanup", "ZH": "权重清理"},
    "core.export_autofix.tip_weights": {
        "EN": "Remove loose geometry and empty vertex groups, drop deform weights under 0.002, "
              "keep at most as many per vertex as the game takes (12 in MH Wilds, 8 elsewhere), "
              "normalise. Deform groups only",
        "ZH": "删孤立点与空顶点组，清掉低于 0.002 的形变权重，每顶点最多保留游戏允许的个数"
              "（荒野 12 个，其他 8 个），再归一化。只动形变组"},
    "core.export_autofix.item_mirror": {"EN": "Mirrored Transforms", "ZH": "镜像变换"},
    "core.export_autofix.tip_mirror": {
        "EN": "Apply a mirrored object transform with its split normals kept",
        "ZH": "应用镜像的物体变换，同时保住自定义法向"},
    "core.export_autofix.item_tex_paths": {"EN": "Texture Path Spelling", "ZH": "贴图路径写法"},
    "core.export_autofix.tip_tex_paths": {
        "EN": "Backslashes, a natives/ prefix and a .tex.<version> suffix in texture paths",
        "ZH": "贴图路径里的反斜杠、natives/ 前缀与 .tex.版本号 后缀"},
    "core.export_autofix.item_tex_empty": {"EN": "Empty Texture Paths", "ZH": "空贴图路径"},
    "core.export_autofix.tip_tex_empty": {
        "EN": "Fill empty texture slots with the game's null texture",
        "ZH": "给空的贴图槽位填上游戏的 null 贴图"},
    "core.export_autofix.item_vcolor": {"EN": "Fill Vertex Colours", "ZH": "顶点色补齐"},
    "core.export_autofix.tip_vcolor": {
        "EN": "When some submeshes of a .mesh have vertex colours, temporarily give the rest "
              "normal-encoded ones instead of RE Mesh's near-black fill; removed after export",
        "ZH": "同一 .mesh 里有的子网格带顶点色时，导出期间给其余子网格临时写入法向顶点色，"
              "代替 RE Mesh 补的近黑色；导出后移除"},
    "core.export_autofix.item_mat_names": {"EN": "Material Names to English", "ZH": "材质名转英文"},
    "core.export_autofix.tip_mat_names": {
        "EN": "Rename material names outside A-Z, 0-9 and _ (Chinese as pinyin, kana as romaji), "
              "on the mdf material, its meshes and the Blender material together",
        "ZH": "把含 A-Z、0-9、_ 以外字符的材质名改成英文（中文转拼音、假名转罗马音），"
              "mdf 材质、对应网格与 Blender 材质三处一起改"},
    "core.export_autofix.item_phys_target": {
        "EN": "Physics Constraint Targets", "ZH": "物理约束目标补齐"},
    "core.export_autofix.tip_phys_target": {
        "EN": "Give chain and clsp bone constraints that name a bone but no armature the "
              "armature that has that bone; RE Chain Editor refuses to export them otherwise",
        "ZH": "给写了骨骼、却没设目标骨架的 chain / clsp 骨骼约束补上含这根骨的骨架；"
              "否则 RE Chain Editor 拒绝导出"},
    "core.export_autofix.item_phys_exe": {
        "EN": "chain2 Last Exe Order", "ZH": "chain2 Last Exe Order 补齐"},
    "core.export_autofix.tip_phys_exe": {
        "EN": "Raise a chain2 header's Last Exe Order to the highest group Exe Order; "
              "a group above it never moves in game",
        "ZH": "把 chain2 Header 的 Last Exe Order 提到各组 Exe Order 的最大值；"
              "Exe Order 比它大的组在游戏里不动"},
    "core.export_autofix.item_sk_seams": {
        "EN": "Shape Key Seam Vertices", "ZH": "形态键接缝顶点"},
    "core.export_autofix.tip_sk_seams": {
        "EN": "Vertices at the same rest position that move differently in a shape key (lip "
              "and finger seams) swap displacements on export, splitting the lip or spiking the "
              "fingertips; stagger all but one by 0.01 mm, in every key alike",
        "ZH": "静置时位置重合、在形态键中移动不同的顶点（唇缝、指缝）导出后会互换位移，"
              "下唇裂开、指尖出刺；把除第一个外的顶点错开 0.01 mm，各键同步移动"},
    "core.export_autofix.item_legacy": {"EN": "Compat: Legacy Cleanup", "ZH": "兼容：旧版清理"},
    "core.export_autofix.tip_legacy": {
        "EN": "Make Weight Cleanup run RE Mesh Editor's own four cleanup operators instead, "
              "exactly as the old Clean Mesh Before Export did",
        "ZH": "让「权重清理」改为直接调用 RE Mesh Editor 的四个清理操作符，即旧版「导出前清理」的行为"},
    "core.mod_root.ambiguous": {
        "EN": "This folder holds several natives folders; pick the specific mod folder instead",
        "ZH": "这个目录下有多个 natives，请选到具体的 mod 目录"},
    "core.export_autofix.n_meshes": {"EN": "{n} mesh(es)", "ZH": "{n} 个网格"},
    "core.export_autofix.n_paths": {"EN": "{n} path(s)", "ZH": "{n} 条路径"},
    "core.export_autofix.n_slots": {"EN": "{n} slot(s)", "ZH": "{n} 个槽位"},
    "core.export_autofix.n_names": {"EN": "{n} name(s)", "ZH": "{n} 处名字"},
    "core.export_autofix.n_constraints": {"EN": "{n} constraint(s)", "ZH": "{n} 个约束"},
    "core.export_autofix.n_groups": {"EN": "{n} group(s)", "ZH": "{n} 个组"},

    # ══════════════════════════════════════════════════════════════════════
    # core/pre_export_physics.py -- the report's physics lines
    # ══════════════════════════════════════════════════════════════════════
    "core.pre_export_physics.st_no_header": {"EN": "no Header", "ZH": "没有 Header"},
    "core.pre_export_physics.st_many_headers": {
        "EN": "{n} Headers; only one is allowed", "ZH": "有 {n} 个 Header，只能有一个"},
    "core.pre_export_physics.st_header_parented": {
        "EN": "the Header cannot have a parent", "ZH": "Header 不能挂在别的对象下"},
    "core.pre_export_physics.st_node_no_frame": {"EN": "node has no Frame", "ZH": "节点没有 Frame"},
    "core.pre_export_physics.st_node_many_frames": {
        "EN": "node has more than one Frame", "ZH": "节点挂了多个 Frame"},
    "core.pre_export_physics.st_parent": {
        "EN": "in the wrong place; it belongs under {want}", "ZH": "挂错了层级，应挂在 {want} 下"},
    "core.pre_export_physics.st_no_constraint": {
        "EN": "no bone constraint", "ZH": "缺少骨骼约束"},
    "core.pre_export_physics.st_constraint_no_bone": {
        "EN": "its bone constraint names no bone", "ZH": "骨骼约束没填骨骼"},
    "core.pre_export_physics.st_constraint_no_target": {
        "EN": "its bone constraint has no armature", "ZH": "骨骼约束没有目标骨架"},
    "core.pre_export_physics.st_group_empty": {"EN": "group has no node", "ZH": "Group 里没有节点"},
    "core.pre_export_physics.st_capsule_single": {
        "EN": "shape is Capsule but it has only one end", "ZH": "形状设成胶囊，但只有一端"},
    "core.pre_export_physics.st_capsule_no_start": {
        "EN": "capsule has no start point", "ZH": "胶囊缺起点"},
    "core.pre_export_physics.st_capsule_no_end": {
        "EN": "capsule has no end point", "ZH": "胶囊缺终点"},
    "core.pre_export_physics.st_capsule_many_start": {
        "EN": "capsule has more than one start point", "ZH": "胶囊有多个起点"},
    "core.pre_export_physics.st_capsule_many_end": {
        "EN": "capsule has more than one end point", "ZH": "胶囊有多个终点"},
    "core.pre_export_physics.st_link_not_group": {
        "EN": "an end of the link is not a Group", "ZH": "Link 的端点不是 Group"},
    "core.pre_export_physics.want_group": {"EN": "a Group or a node", "ZH": "Group 或节点"},
    "core.pre_export_physics.want_settings": {"EN": "a Settings", "ZH": "Settings"},
    "core.pre_export_physics.want_header": {"EN": "the Header", "ZH": "Header"},
    "core.pre_export_physics.want_header_or_wind": {
        "EN": "the Header or a Wind", "ZH": "Header 或 Wind"},
    "core.pre_export_physics.item_many_chains": {
        "EN": "{ftype} · {n} chains point at bones that are not on the armature: {names}, ... "
              "(is the right mesh bound?)",
        "ZH": "{ftype} · 共 {n} 条链的骨骼不在骨架里：{names} 等（是不是绑错了 mesh？）"},
    "core.pre_export_physics.names_many": {
        "EN": "{names}, ... ({n} in total)",
        "ZH": "{names} 等 {n} 个"},
    "core.pre_export_physics.val_header": {
        "EN": "Header \"{obj}\" — differs from the recommended values: {fields}",
        "ZH": "Header「{obj}」— 与推荐值不同：{fields}"},
    "core.pre_export_physics.val_spring_cone": {
        "EN": "Settings \"{obj}\" uses Spring Limit Rate {v}. Check the parent angle limit or use 0 for normal spring action.",
        "ZH": "设置「{obj}」的 Spring Limit Rate 为 {v}。请检查父节点角度限制，使用普通弹簧时设为 0。"},
    "core.pre_export_physics.val_spring_invalid": {
        "EN": "Settings \"{obj}\" has an invalid Spring Limit Rate of {v}. Use a finite, nonnegative value.",
        "ZH": "设置「{obj}」的 Spring Limit Rate 为 {v}。请填写大于或等于 0 的有限数值。"},
    "core.pre_export_physics.val_spring_limit": {
        "EN": "Settings \"{obj}\" — Spring Limit Rate {v}, must be 0",
        "ZH": "Settings「{obj}」— Spring Limit Rate 为 {v}，须为 0"},
    "core.pre_export_physics.val_spring_calc": {
        "EN": "Settings \"{obj}\" — Spring Calculation Type {v} turns the spring off in chain2",
        "ZH": "Settings「{obj}」— Spring Calculation Type 为 {v}，chain2 中弹簧不生效"},
    "core.pre_export_physics.val_guess_leftover": {
        "EN": "Settings \"{obj}\" — left over from GUESS mode: {fields}; clear unless set on purpose",
        "ZH": "Settings「{obj}」— GUESS 模式遗留：{fields}；不是有意设定就清零"},
    "core.pre_export_physics.val_exe_order": {
        "EN": "Group \"{obj}\" — Exe Order {v} is above the header's Last Exe Order {last}; never computed",
        "ZH": "Group「{obj}」— Exe Order {v} 大于 Header 的 Last Exe Order {last}，不会参与计算"},
    "core.pre_export_physics.val_clsp_b": {
        "EN": "Group \"{obj}\" — CLSP Flags B {v} selects extra collider slots; set it to 0 unless that is intended",
        "ZH": "Group「{obj}」— CLSP Flags B 为 {v}，会额外选中高位槽位的碰撞体；不是有意设定就改为 0"},
    "core.pre_export_physics.val_clsp_a_all": {
        "EN": "Group \"{obj}\" — CLSP Flags A -1 hits every collider; loose cloth jitters. Pick colliders per part",
        "ZH": "Group「{obj}」— CLSP Flags A 为 -1，与所有碰撞体碰撞，松散布料会抖动；按部位选择碰撞体"},
    "core.pre_export_physics.val_one_click_nodes": {
        "EN": "Group \"{obj}\" — every node is still the one-click Sphere r 0.03; check that it fits the mesh",
        "ZH": "Group「{obj}」— 全部节点仍是一键创建的 Sphere、半径 0.03；检查是否符合模型粗细"},
    "core.pre_export_physics.val_root_node": {
        "EN": "Group \"{obj}\" — root node is not None with radius 0.001 (r {r})",
        "ZH": "Group「{obj}」— 根节点不是 None、半径 0.001（半径 {r}）"},
    "core.pre_export_physics.val_none_radius": {
        "EN": "Group \"{obj}\" — None nodes with a radius other than 0.001",
        "ZH": "Group「{obj}」— 有形状为 None 但半径不是 0.001 的节点"},
    "core.pre_export_physics.val_last_capsule": {
        "EN": "Group \"{obj}\" — last node is a Capsule, which does not collide; use a Sphere",
        "ZH": "Group「{obj}」— 末节为 Capsule，不参与碰撞；改为 Sphere"},
    "core.pre_export_physics.val_zero_segment": {
        "EN": "Group \"{obj}\" — node sits on the next node's bone (zero-length segment), which stiffens the chain: {nodes}",
        "ZH": "Group「{obj}」— 节点与下一节点的骨骼重合（节段长度为零），链会发僵：{nodes}"},
    "core.pre_export_physics.val_branch_exe": {
        "EN": "Group \"{obj}\" — branches off \"{host}\" but its Exe Order {v} is not after it (use {want})",
        "ZH": "Group「{obj}」— 挂在「{host}」下的支链，Exe Order {v} 没有排在它之后（应为 {want}）"},
    "core.pre_export_physics.val_no_collision": {
        "EN": "Group \"{obj}\" — no collision at all (CLSP Flags A 0, every node None); only ears and accessories go without",
        "ZH": "Group「{obj}」— 完全没有碰撞（CLSP Flags A 为 0，节点全为 None）；只有耳朵、挂饰可以不碰撞"},
    "core.pre_export_physics.val_link_collision_off": {
        "EN": "{n} links have link collision, but the default setting \"{setting}\" switches no collision target on in its Group Default Attribute, so none of it collides",
        "ZH": "{n} 条 link 带 link collision，但默认设置「{setting}」的 Group Default Attribute 没有开任何碰撞对象，link collision 不生效"},
    "core.pre_export_physics.item_many_colliders": {
        "EN": "{ftype} · {n} colliders point at bones that do not exist: {names}, ...",
        "ZH": "{ftype} · 共 {n} 个碰撞体的骨骼找不到：{names} 等"},
    "core.pre_export_physics.item_single_node": {
        "EN": "Group \"{grp}\" — only 1 node", "ZH": "Group「{grp}」— 只有 1 个节点"},
    "core.pre_export_physics.item_terminal_missing": {
        "EN": "Group \"{grp}\" — its last bone {bones} is not on the armature; the whole chain does nothing",
        "ZH": "Group「{grp}」— 末端骨骼 {bones} 不在骨架里，整条链不生效"},
    "core.pre_export_physics.item_terminal_empty": {
        "EN": "Group \"{grp}\" — its last node names no bone; the whole chain does nothing",
        "ZH": "Group「{grp}」— 末端节点没有指定骨骼，整条链不生效"},
    "core.pre_export_physics.item_node_missing": {
        "EN": "Group \"{grp}\" — not on the armature: {bones}",
        "ZH": "Group「{grp}」— 骨架里没有 {bones}"},
    "core.pre_export_physics.item_path": {
        "EN": "Group \"{grp}\" — the nodes don't follow the bone hierarchy; in game it drives "
              "{first} … {last} ({n} bones)",
        "ZH": "Group「{grp}」— 节点与骨骼层级对不上，游戏里实际驱动 {first} … {last}（共 {n} 根）"},
    "core.pre_export_physics.item_path_short": {
        "EN": "Group \"{grp}\" — {n} nodes, more than there are bones above its last one",
        "ZH": "Group「{grp}」— {n} 个节点，比末端骨骼往上的骨骼还多"},
    "core.pre_export_physics.item_no_weight": {
        "EN": "Group \"{grp}\" — none of its bones carries mesh weights; physics moves nothing",
        "ZH": "Group「{grp}」— 这些骨骼都没带网格权重，物理带不动模型"},
    "core.pre_export_physics.item_duplicate": {
        "EN": "\"{b}\" duplicates \"{a}\"", "ZH": "「{b}」重复「{a}」"},
    "core.pre_export_physics.item_contained": {
        "EN": "\"{a}\" lies inside \"{b}\"; those bones are driven twice",
        "ZH": "「{a}」在「{b}」里面，同一段骨骼被驱动两次"},
    "core.pre_export_physics.item_crossing": {
        "EN": "\"{a}\" and \"{b}\" share {n} bone(s)", "ZH": "「{a}」与「{b}」共用 {n} 根骨骼"},
    "core.pre_export_physics.item_collider_bone": {
        "EN": "collider \"{obj}\" → \"{bone}\" — no such bone",
        "ZH": "碰撞体「{obj}」→「{bone}」— 找不到这根骨骼"},
    "core.pre_export_physics.item_link_dangling": {
        "EN": "Link \"{link}\" — its end \"{grp}\" is not a group of this chain2; the link is ignored",
        "ZH": "Link「{link}」— 端点「{grp}」不在这个 chain2 里，连接会被忽略"},
    "core.pre_export_physics.item_clsp_unbound": {
        "EN": "chain2 has {n} collider(s) but no clsp is bound; by default they have no effect",
        "ZH": "chain2 里有 {n} 个碰撞体，但没绑定 clsp，默认不生效"},

    # ══════════════════════════════════════════════════════════════════════
    # core/pre_export_fix_ops.py -- the pre-export report's fix buttons
    # ══════════════════════════════════════════════════════════════════════
    "core.pre_export_fix_ops.align_desc": {
        "EN": "Rename each mesh to the mdf material name it was paired with",
        "ZH": "把网格名 __ 后面的部分改成与之配对的 mdf 材质名"},
    "core.pre_export_fix_ops.align_done": {"EN": "Aligned {n} name(s)", "ZH": "已对齐 {n} 处名字"},
    "core.pre_export_fix_ops.separate_desc": {
        "EN": "Split these meshes per material, name the pieces, and check again",
        "ZH": "把这些网格按材质分离、给碎片命名，然后重新检查"},
    "core.pre_export_fix_ops.separate_done": {
        "EN": "Separated into {n} new mesh(es)", "ZH": "已分离出 {n} 个新网格"},
    "core.pre_export_fix_ops.unused_blender_desc": {
        "EN": "Use the mesh whose Blender material carries the unused mdf material's name: "
              "separate it if it has several materials, otherwise rename it",
        "ZH": "用 Blender 材质与多余材质同名的网格来接上它：多材质的分离，单材质的改名"},
    "core.pre_export_fix_ops.unused_blender_done": {
        "EN": "Fixed {n} mesh(es)", "ZH": "已修复 {n} 个网格"},
    "core.pre_export_fix_ops.delete_unused_desc": {
        "EN": "Delete the mdf materials no mesh uses, then renumber the rest",
        "ZH": "删掉没有网格使用的 mdf 材质，再给其余材质重新编号"},
    "core.pre_export_fix_ops.delete_unused_done": {
        "EN": "Deleted {n} material(s)", "ZH": "已删除 {n} 个材质"},
    "core.pre_export_fix_ops.outdated_desc": {
        "EN": "Bring each material to its shader's vanilla layout from the bundled snapshot: "
              "padding fixed, new properties and slots added with vanilla defaults, retired ones "
              "removed, properties reordered. Values you set are kept",
        "ZH": "按内置的原版快照把材质对齐到它所用着色器的原版布局：修正 padding，"
              "补上新增的属性与贴图槽（用原版默认值），删掉已移除的，按原版顺序重排。你设的值保留"},
    "core.pre_export_fix_ops.outdated_done": {
        "EN": "Updated {n} material(s) against {snap}", "ZH": "已按 {snap} 更新 {n} 个材质"},
    "core.pre_export_fix_ops.outdated_mmtrs": {
        "EN": "These materials carry mmtrs index data, which a reorder does not update: {names}",
        "ZH": "这些材质带有 mmtrs 索引数据，重排属性不会同步更新它：{names}"},
    "core.pre_export_fix_ops.fix_textures_desc": {
        "EN": "Rewrite the texture files that are built wrong, in place: another game's version "
              "(container only, pixels untouched), sides that are not powers of two or under 8 px, "
              "R8G8B8A8, mips past 8 px, and DDS or image files renamed to .tex",
        "ZH": "原地重写做错了的贴图文件：别的游戏的版本（只换容器，像素不动）、边长不是 2 的幂或小于 8、"
              "R8G8B8A8、mip 超过 8 像素一级、改了后缀的 DDS 或图片"},
    "core.pre_export_fix_ops.fix_textures_no_root": {
        "EN": "Set the Mod Root first", "ZH": "请先设置 Mod 根目录"},
    "core.pre_export_fix_ops.fix_textures_done": {"EN": "Fixed {n} texture(s)", "ZH": "已修复 {n} 张贴图"},
    "core.pre_export_fix_ops.fix_textures_failed": {
        "EN": "{n} texture(s) could not be fixed; see the system console",
        "ZH": "{n} 张贴图修复失败，详见系统控制台"},
    "core.pre_export_fix_ops.ascii_desc": {
        "EN": "Rename non-English bones to pinyin/romaji in every armature involved, and update "
              "vertex groups, chain constraints and chain joint fields to match",
        "ZH": "把所有相关骨架里的非英文骨骼名转成拼音/罗马音，并同步顶点组、chain 约束与 chain 关节字段"},
    "core.pre_export_fix_ops.ascii_done": {"EN": "Renamed {n} bone name(s)", "ZH": "已改名 {n} 个骨骼名"},
    "core.pre_export_fix_ops.ascii_reexport": {
        "EN": "Re-export the whole armor set: files exported before still carry the old names",
        "ZH": "请整套重新导出：之前导出的文件里还是旧名字"},
    "core.pre_export_fix_ops.select_unweighted_desc": {
        "EN": "Select the vertices with no usable weight in Edit Mode, ready to paint",
        "ZH": "在编辑模式下选中没有有效权重的顶点，方便补权重"},
    "core.pre_export_fix_ops.select_unweighted_done": {
        "EN": "Selected {n} vertex(es) on {objs} mesh(es)", "ZH": "已在 {objs} 个网格上选中 {n} 个顶点"},
    "core.pre_export_fix_ops.select_unweighted_none": {
        "EN": "No unweighted vertices left", "ZH": "已经没有无权重的顶点了"},
    "core.pre_export_fix_ops.quick_desc": {
        "EN": "Generate the materials the mdf lacks from the meshes' Blender materials; "
              "only the preset is chosen, everything else uses the generator's defaults",
        "ZH": "用网格的 Blender 材质当场生成 mdf 里缺的材质；只选预设，其余全按生成器默认值"},
    "core.pre_export_fix_ops.quick_title": {
        "EN": "Quick Generate With the Generator", "ZH": "使用生成器快捷生成"},
    "core.pre_export_fix_ops.quick_confirm": {"EN": "Generate", "ZH": "生成"},
    "core.pre_export_fix_ops.quick_no_generator": {
        "EN": "No material generator is available for this game",
        "ZH": "这个游戏没有可用的材质生成器"},
    "core.pre_export_fix_ops.quick_row": {
        "EN": "{mdf}  ← Blender material \"{mat}\"", "ZH": "{mdf}  ← Blender 材质「{mat}」"},
    "core.pre_export_fix_ops.quick_no_material": {
        "EN": "no Blender material to generate from", "ZH": "没有 Blender 材质，无法生成"},
    "core.pre_export_fix_ops.quick_base_path": {
        "EN": "Texture Path (under Art/)", "ZH": "贴图路径（Art/ 之下）"},
    "core.pre_export_fix_ops.quick_need_base": {
        "EN": "Fill in the texture path first", "ZH": "请先填写贴图路径"},
    "core.pre_export_fix_ops.quick_failed": {
        "EN": "{n} material(s) failed to generate; see the system console",
        "ZH": "{n} 个材质生成失败，详见系统控制台"},
    "core.pre_export_fix_ops.quick_done": {
        "EN": "Generated {n} material(s)", "ZH": "已生成 {n} 个材质"},
    "core.pre_export_fix_ops.phys_reparent_desc": {
        "EN": "Move chain objects hung in the wrong place under their first valid parent, "
              "keeping where they are: a group under the first Settings; Settings, Wind, "
              "colliders and links under the Header",
        "ZH": "把挂错层级的 chain 对象挂到首个合法父级下，位置不变：Group 挂到第一个 Settings 下；"
              "Settings、Wind、碰撞体与 Link 挂到 Header 下"},
    "core.pre_export_fix_ops.phys_reparent_done": {
        "EN": "Moved {n} object(s)", "ZH": "已移动 {n} 个对象"},
    "core.pre_export_fix_ops.phys_retarget_desc": {
        "EN": "Point nodes and colliders at the bone whose name differs only in capitals",
        "ZH": "把节点与碰撞体改指向只差大小写的那根骨骼"},
    "core.pre_export_fix_ops.phys_retarget_done": {
        "EN": "Retargeted {n} reference(s)", "ZH": "已改指向 {n} 处"},
    "core.pre_export_fix_ops.phys_dedupe_desc": {
        "EN": "Delete chains that drive the same bones as another (the first by name stays) "
              "and chains that lie inside another",
        "ZH": "删掉与另一条驱动同一段骨骼的链（保留名字最前的一条），以及被另一条包含的链"},
    "core.pre_export_fix_ops.phys_single_desc": {
        "EN": "Delete chain groups with a single node, which simulate nothing",
        "ZH": "删掉只有 1 个节点的 Group，它们什么也不模拟"},
    "core.pre_export_fix_ops.phys_removed": {
        "EN": "Removed {n} chain(s)", "ZH": "已删除 {n} 条链"},
    "core.pre_export_fix_ops.phys_select_desc": {
        "EN": "Select the chain groups that share bones, to decide which one keeps them",
        "ZH": "选中共用骨骼的 Group，由你决定骨骼归哪条链"},
    "core.pre_export_fix_ops.phys_select_done": {
        "EN": "Selected {n} chain(s)", "ZH": "已选中 {n} 条链"},
    "core.pre_export_fix_ops.phys_bind_desc": {
        "EN": "Bind each part's clsp slot to its chain2 collection, so the colliders in it "
              "are exported as the clsp",
        "ZH": "把各部位的 clsp 槽位绑定到它的 chain2 集合，让里面的碰撞体作为 clsp 导出"},
    "core.pre_export_fix_ops.phys_bind_done": {
        "EN": "Bound clsp on {n} part(s)", "ZH": "已为 {n} 个部位绑定 clsp"},
    "core.pre_export_fix_ops.phys_bind_unavailable": {
        "EN": "Binding clsp works from the batch export dialog",
        "ZH": "请从批量导出对话框里使用「绑定 clsp」"},

    # ══════════════════════════════════════════════════════════════════════
    # core/pre_export_check_ops.py
    # ══════════════════════════════════════════════════════════════════════

    # ── Dialog headings. Passed as invoke_props_dialog(title=...) rather than
    #    left to bl_label, which is static English and resolved before the
    #    language is known (Blender 4.1+; older builds keep the bl_label).
    "core.pre_export_check_ops.title": {
        "EN": "Matching Check", "ZH": "匹配检查"},
    "core.pre_export_check_ops.confirm_run": {
        "EN": "Run Check", "ZH": "开始检查"},
    "core.pre_export_check_ops.report_title": {
        "EN": "Pre-export Check Result", "ZH": "导出前检查结果"},
    "core.pre_export_check_ops.confirm_done": {
        "EN": "Done", "ZH": "完成"},

    # ── Input dialog ───────────────────────────────────────────────────────
    "core.pre_export_check_ops.desc": {
        "EN": "Check whether one mesh/mdf pair's meshes, materials, and textures line up: "
              "missing textures, dangling materials, illegal names, duplicate materials. "
              "Batch export already runs this automatically over every pair it will "
              "actually export -- use this to check one pair on its own, e.g. before it is "
              "even wired into a batch export job.",
        "ZH": "检查一对 mesh/mdf 集合的模型、材质、贴图是否匹配：贴图缺失、悬空材质、"
              "命名不合法、材质重复。批量导出内部已经会自动检查这次要导出的全部 mesh/mdf 对，"
              "这里可以单独挑一对来查——比如资产还没配进批量导出流程时就想先自查一下。"},
    "core.pre_export_check_ops.label_mdf_collection": {
        "EN": "MDF Collection", "ZH": "MDF 集合"},
    "core.pre_export_check_ops.label_mesh_collection": {
        "EN": "Mesh Collection", "ZH": "Mesh 集合"},
    "core.pre_export_check_ops.mesh_collection_none": {
        "EN": "— skip material matching —", "ZH": "— 跳过材质匹配 —"},
    "core.pre_export_check_ops.no_mdf_collection": {
        "EN": "No .mdf2 collection found", "ZH": "未找到 .mdf2 集合"},

    # ── "what this run will do", recomputed live as the inputs change ──────
    "core.pre_export_check_ops.will_run": {
        "EN": "This run will:", "ZH": "本次将执行："},
    "core.pre_export_check_ops.run_tex": {
        "EN": "Check for missing textures, and the size of the ones that are there",
        "ZH": "检查贴图缺失，以及已有贴图的边长"},
    "core.pre_export_check_ops.run_match": {
        "EN": "Check that meshes and materials match", "ZH": "检查网格与材质是否匹配"},
    "core.pre_export_check_ops.run_names": {
        "EN": "Check naming and duplicate materials", "ZH": "检查命名与重复材质"},
    "core.pre_export_check_ops.skip_tex_no_root": {
        "EN": "Skip the texture check — Mod Root is not set",
        "ZH": "跳过贴图检查 —— 未设置 Mod 根目录"},
    "core.pre_export_check_ops.skip_tex_no_config": {
        "EN": "Skip the texture check — no vanilla texture list is bundled for {game}",
        "ZH": "跳过贴图检查 —— {game} 未内置原版贴图清单"},
    "core.pre_export_check_ops.skip_match_no_mesh": {
        "EN": "Skip material matching — no Mesh collection chosen",
        "ZH": "跳过材质匹配 —— 未选择 Mesh 集合"},

    # ── Categories (the scrollable left column). At most four: grouping the
    #    old flat list of thirteen is the point -- see docs/pre_export_check_plan.md
    "core.pre_export_check_ops.cat_tex": {"EN": "Textures", "ZH": "贴图"},
    "core.pre_export_check_ops.cat_mat": {"EN": "Materials", "ZH": "材质"},
    "core.pre_export_check_ops.cat_bone": {"EN": "Bones & Weights", "ZH": "骨骼与权重"},
    "core.pre_export_check_ops.cat_phys": {"EN": "Physics", "ZH": "物理"},
    "core.pre_export_check_ops.cat_autofix": {"EN": "Auto-fixable", "ZH": "可自动修复"},

    # ── Each category's two header lines: what happens, then what to do ────
    "core.pre_export_check_ops.effect_tex": {
        "EN": "The game will load forever (stuck on a black screen) or even crash.",
        "ZH": "进游戏会无限加载（卡黑屏），甚至崩溃。"},
    "core.pre_export_check_ops.action_tex": {
        "EN": "Build the missing textures under the Mod Root, or correct the paths.",
        "ZH": "把缺的贴图生成到 Mod 根目录下，或修正路径。"},
    "core.pre_export_check_ops.effect_mat": {
        "EN": "The export fails or the game hangs on loading; even if it loads, the "
              "model turns black or shows a yellow-white checkerboard.",
        "ZH": "无法正常导出或游戏卡加载；即使能进游戏，模型也会整个变黑或显示为黄白棋盘格。"},
    "core.pre_export_check_ops.action_mat": {
        "EN": "Make the part after __ in each mesh name match an mdf material name.",
        "ZH": "让网格名 __ 后面的部分与 mdf 材质名一致。"},
    "core.pre_export_check_ops.effect_bone": {
        "EN": "The export fails, physics stops working, or the model deforms badly in game.",
        "ZH": "无法正常导出，或物理失效，或进游戏后模型严重变形。"},
    "core.pre_export_check_ops.effect_phys": {
        "EN": "Physics does nothing (hair and skirts hang still or clip), or the physics file "
              "does not export.",
        "ZH": "物理不生效（头发、裙摆不动或穿模），或者物理文件导不出来。"},
    "core.pre_export_check_ops.effect_autofix": {
        "EN": "Export would fix these on its own, but the matching options are off.",
        "ZH": "这些问题导出时本可以自动处理，但对应的选项关着。"},
    "core.pre_export_check_ops.action_autofix": {
        "EN": "Click Fix Now once, or switch the items on in the gear next to Auto-fix Before Export.",
        "ZH": "点「立即修复」处理一次，或在「导出前自动修正」旁的齿轮里打开对应选项。"},
    "core.pre_export_check_ops.btn_autofix_now": {"EN": "Fix Now", "ZH": "立即修复"},
    "core.pre_export_check_ops.autofix_now_desc": {
        "EN": "Run the listed auto-fixes once, without changing the export options",
        "ZH": "把列出的自动修正执行一次，不改导出选项"},
    "core.pre_export_check_ops.autofix_temp_note": {
        "EN": "Face triangulation and vertex colour filling only exist during export, "
              "so they cannot be fixed now",
        "ZH": "面部三角化与顶点色补齐只在导出期间临时处理，无法立即修复"},
    "core.pre_export_check_ops.autofix_done": {
        "EN": "Auto-fixed {n} item(s)", "ZH": "已自动修复 {n} 项"},
    "core.pre_export_check_ops.action_by_reason": {
        "EN": "Handle each line as its reason says.",
        "ZH": "按每条后面写的原因处理。"},

    # ── Groups inside a category ───────────────────────────────────────────
    "core.pre_export_check_ops.sub_phys_structure": {"EN": "Structure Errors", "ZH": "结构错误"},
    "core.pre_export_check_ops.sub_phys_parent": {"EN": "In the Wrong Place", "ZH": "层级挂错"},
    "core.pre_export_check_ops.sub_phys_bone_retarget": {
        "EN": "Bone Name Differs Only in Case", "ZH": "骨骼名只差大小写"},
    "core.pre_export_check_ops.sub_phys_bone_missing": {
        "EN": "Node Bone Not Found", "ZH": "节点指向的骨骼不存在"},
    "core.pre_export_check_ops.sub_phys_bone_path": {
        "EN": "Nodes Don't Follow the Bones", "ZH": "节点与骨骼层级对不上"},
    "core.pre_export_check_ops.sub_phys_collider_bone": {
        "EN": "Collider Bone Not Found", "ZH": "碰撞体指向的骨骼不存在"},
    "core.pre_export_check_ops.sub_phys_no_weight": {
        "EN": "Chain Moves No Mesh", "ZH": "整条链都没有权重"},
    "core.pre_export_check_ops.sub_phys_duplicate": {"EN": "Duplicate Chains", "ZH": "重复链"},
    "core.pre_export_check_ops.sub_mesh_sk_budget": {
        "EN": "Shape Key Data Too Large (RE4)", "ZH": "形态键数据过大（RE4）"},
    "core.pre_export_check_ops.sub_skeleton_layout": {
        "EN": "Skeleton Landmarks (Leg IK)", "ZH": "骨架关键位置（腿部 IK）"},
    "core.pre_export_check_ops.item_sk_over": {
        "EN": "{col}: shape key data is at least {mib} MiB; past 64 MiB RE4 drops every key of the mesh. Move parts to another mesh or delete unneeded keys",
        "ZH": "{col}：形态键数据至少 {mib} MiB；超过 64 MiB 时 RE4 会让这个网格的形态键全部失效。把部件移到其他网格，或删去不需要的键"},
    "core.pre_export_check_ops.item_sk_maybe": {
        "EN": "{col}: shape key data is {low}–{high} MiB depending on how the keys are grouped; read the exported mesh back and check it stays under 64 MiB",
        "ZH": "{col}：形态键数据视分组在 {low}～{high} MiB 之间；导出后读回网格，确认低于 64 MiB"},
    "core.pre_export_check_ops.item_skel_hip_cog": {
        "EN": "{arm}: {bones} not on COG's head ({mm} mm off); move them onto it in Edit Mode, nothing else changes",
        "ZH": "{arm}：{bones} 的头部没有落在 COG 的头部（偏 {mm} mm）；在编辑模式下平移到 COG 头部即可，其余不用动"},
    "core.pre_export_check_ops.item_skel_cog_height": {
        "EN": "{arm}: COG at height {z}, the reference skeleton's is {want}; the leg IK bends the knees when standing. Put COG back",
        "ZH": "{arm}：COG 高 {z}，参考骨架为 {want}；腿部 IK 会让角色站立时弯腿。把 COG 放回原位"},
    "core.pre_export_check_ops.item_skel_knee_line": {
        "EN": "{arm}: {bone} is {mm} mm off the hip-ankle line; the knee bends inward when the leg straightens. Optimize Wilds Skeleton fixes it",
        "ZH": "{arm}：{bone} 偏离髋踝连线 {mm} mm；腿伸直时膝部内曲。「优化荒野骨架」可修正"},
    "core.pre_export_check_ops.item_skel_foot_offset": {
        "EN": "{arm}: {bone} is {mm} mm from the vanilla offset to Foot; the leg IK pushes the ankle forward. Optimize Wilds Skeleton fixes it",
        "ZH": "{arm}：{bone} 相对 Foot 的位置与原版差 {mm} mm；腿部 IK 会把脚踝推向前。「优化荒野骨架」可修正"},
    "core.pre_export_check_ops.item_skel_roots": {
        "EN": "{arm}: root-level bones other than root: {bones}; parent them under root",
        "ZH": "{arm}：root 以外还有根级骨：{bones}；挂到 root 下"},
    "core.pre_export_check_ops.export_anyway": {
        "EN": "Export anyway ({n} categories need fixing)", "ZH": "仍要导出（有 {n} 类需要处理）"},
    "core.pre_export_check_ops.export_blocked": {
        "EN": "The pre-export check found {n} categories to fix; fix them, or tick Export Anyway and press OK again",
        "ZH": "导出前检查有 {n} 类需要处理；处理后再导出，或勾选「仍要导出」后再点确定"},
    "core.pre_export_check_ops.script_errors": {
        "EN": "Exported without the dialog: the pre-export check found {n} categories to fix (listed in the console)",
        "ZH": "未经对话框导出：导出前检查有 {n} 类需要处理（详见控制台）"},
    "core.pre_export_check_ops.sub_phys_crossing": {"EN": "Crossing Chains", "ZH": "交叉链"},
    "core.pre_export_check_ops.sub_phys_clsp_unbound": {
        "EN": "Colliders but No clsp", "ZH": "碰撞体在 chain2 里，clsp 没绑定"},
    "core.pre_export_check_ops.sub_phys_link_dangling": {
        "EN": "Link to Nowhere", "ZH": "chainlink 端点悬空"},
    "core.pre_export_check_ops.sub_phys_single_node": {
        "EN": "Single-node Chains", "ZH": "单节点链"},
    "core.pre_export_check_ops.sub_phys_value": {
        "EN": "Values to Fix", "ZH": "需要修改的数值"},
    "core.pre_export_check_ops.sub_phys_convention": {
        "EN": "Differs from the Usual Setup", "ZH": "与常规设定不同"},
    "core.pre_export_check_ops.sub_tex_root_wrong": {
        "EN": "None Found At All", "ZH": "一张都找不到"},
    "core.pre_export_check_ops.sub_tex_missing": {"EN": "Not Found", "ZH": "找不到"},
    "core.pre_export_check_ops.sub_tex_wrong_version": {
        "EN": "Built for Another Game", "ZH": "版本不对"},
    "core.pre_export_check_ops.sub_tex_not_pow2": {
        "EN": "Size Not a Power of Two", "ZH": "边长不是 2 的幂"},
    "core.pre_export_check_ops.sub_tex_too_small": {
        "EN": "Side Under 8 px", "ZH": "边长小于 8"},
    "core.pre_export_check_ops.sub_tex_rgba8": {
        "EN": "R8G8B8A8 Format", "ZH": "R8G8B8A8 格式"},
    "core.pre_export_check_ops.sub_tex_mips": {
        "EN": "Too Many Mips", "ZH": "mip 级数过多"},
    "core.pre_export_check_ops.sub_tex_unreadable": {
        "EN": "Not a Valid .tex", "ZH": "不是有效的 .tex"},
    "core.pre_export_check_ops.sub_tex_empty": {"EN": "Empty Path", "ZH": "空路径"},
    "core.pre_export_check_ops.sub_mat_pair": {
        "EN": "Names Don't Match", "ZH": "名字对不上"},
    "core.pre_export_check_ops.sub_mesh_unmatched": {
        "EN": "Material Missing From the mdf", "ZH": "网格要的材质不存在"},
    "core.pre_export_check_ops.sub_mat_unused": {
        "EN": "Material No Mesh Uses", "ZH": "mdf 里的材质没人用"},
    "core.pre_export_check_ops.sub_mat_pair_weak": {
        "EN": "Names Don't Match (a rename, or a new material?)",
        "ZH": "名字对不上（可能是改名，也可能是新材质）"},
    "core.pre_export_check_ops.sub_mat_unused_fixable": {
        "EN": "Unused Material, Fixable From a Blender Material",
        "ZH": "mdf 里的材质没人用（可按 Blender 材质修复）"},
    "core.pre_export_check_ops.sub_mat_outdated": {
        "EN": "Outdated Material", "ZH": "材质过时"},
    "core.pre_export_check_ops.sub_mat_snapshot_stale": {
        "EN": "Material Snapshot Out of Date", "ZH": "材质快照与游戏版本不符"},
    "core.pre_export_check_ops.sub_mesh_multi_color": {
        "EN": "Several Base Colours on One Mesh", "ZH": "多种底色的网格"},
    "core.pre_export_check_ops.sub_mat_duplicate": {
        "EN": "Duplicate Names", "ZH": "重名"},
    "core.pre_export_check_ops.sub_name_illegal": {
        "EN": "Illegal Names", "ZH": "命名不合法"},
    "core.pre_export_check_ops.sub_unweighted": {
        "EN": "Vertices With No Usable Weight", "ZH": "没有有效权重的顶点"},
    "core.pre_export_check_ops.sub_mesh_structure": {
        "EN": "Collection Structure", "ZH": "集合结构不对"},
    "core.pre_export_check_ops.sub_bone_non_ascii": {
        "EN": "Bone Names Not in English", "ZH": "骨骼名不是英文"},
    "core.pre_export_check_ops.sub_vgroup_no_bone": {
        "EN": "Vertex Groups With No Bone", "ZH": "顶点组找不到对应骨骼"},
    "core.pre_export_check_ops.sub_xform_mirrored": {
        "EN": "Mirrored Transform", "ZH": "镜像变换"},
    "core.pre_export_check_ops.sub_xform_degenerate": {
        "EN": "Collapsed Transform", "ZH": "变换塌缩"},

    # ── Item lines ─────────────────────────────────────────────────────────
    "core.pre_export_check_ops.item_root_wrong": {
        "EN": "No custom texture found under the Mod Root ({n} in total): {root}",
        "ZH": "Mod 根目录下找不到任何自定义贴图（共 {n} 条）：{root}"},
    "core.pre_export_check_ops.item_wrong_version": {
        "EN": "{path} — only a .tex.{have} exists, built for another game",
        "ZH": "{path} — 只有 .tex.{have}，是给别的游戏转的"},
    "core.pre_export_check_ops.item_wrong_header": {
        "EN": "{path} — its header says version {have}", "ZH": "{path} — 文件头写的是版本 {have}"},
    "core.pre_export_check_ops.item_unreadable_kind": {
        "EN": "{path} — really a {kind} file", "ZH": "{path} — 实际是 {kind} 文件"},
    "core.pre_export_check_ops.item_unreadable": {
        "EN": "{path} — not a file format that can be recognised",
        "ZH": "{path} — 认不出是什么格式"},
    "core.pre_export_check_ops.item_tex_corrupt": {
        "EN": "{path} — the .tex file is damaged", "ZH": "{path} — .tex 文件已损坏"},
    "core.pre_export_check_ops.item_tex_mips": {
        "EN": "{path} — {have} mips, vanilla stops at {want}",
        "ZH": "{path} — {have} 级 mip，原版到 {want} 级为止"},
    "core.pre_export_check_ops.item_pair": {
        "EN": "Mesh wants \"{mesh}\", the mdf has \"{mdf}\"",
        "ZH": "网格要「{mesh}」，mdf 里是「{mdf}」"},
    "core.pre_export_check_ops.item_pair_weak": {
        "EN": "Mesh wants \"{mesh}\", the only unused mdf material is \"{mdf}\"",
        "ZH": "网格要「{mesh}」，mdf 里只剩「{mdf}」没人用"},
    "core.pre_export_check_ops.item_mesh_unmatched": {
        "EN": "{obj} — no \"{mat}\" in the mdf", "ZH": "{obj} — mdf 里没有「{mat}」"},
    "core.pre_export_check_ops.item_mat_unused": {
        "EN": "\"{mat}\" in the mdf — no mesh uses it",
        "ZH": "mdf 里的「{mat}」— 没有网格使用"},
    "core.pre_export_check_ops.hint_unused_blender": {
        "EN": " (mesh \"{obj}\" has a Blender material of that name)",
        "ZH": "（网格「{obj}」的 Blender 材质与它同名）"},
    "core.pre_export_check_ops.hint_unused_elsewhere": {
        "EN": " (may belong to the {where} mesh collection)",
        "ZH": "（可能属于「{where}」的 mesh 集合）"},
    "core.pre_export_check_ops.item_multi_color": {
        "EN": "{obj} — {n} different base colours; in game the whole mesh shows one material",
        "ZH": "{obj} — 用了 {n} 种底色，进游戏整块只显示一个材质"},
    "core.pre_export_check_ops.item_multi_color_fallback": {
        "EN": "{obj} — {n} different base colours; the material name comes from its first Blender material",
        "ZH": "{obj} — 用了 {n} 种底色，材质名取自第一个 Blender 材质"},
    "core.pre_export_check_ops.item_snapshot_stale": {
        "EN": "The bundled vanilla material snapshot ({snap}) is for a different game build than "
              "yours, so outdated materials were not checked; RE Asset Library's MDF Updater "
              "reads your game directly",
        "ZH": "内置的原版材质快照（{snap}）和你安装的游戏版本不一致，已跳过过时材质检查；"
              "RE Asset Library 的 MDF Updater 会直接读取你的游戏"},
    "core.pre_export_check_ops.btn_upstream_updater": {
        "EN": "Open RE Asset Library MDF Updater", "ZH": "打开 RE Asset Library 的 MDF Updater"},
    "core.pre_export_check_ops.outdated_padding": {"EN": "padding", "ZH": "padding 不对"},
    "core.pre_export_check_ops.outdated_props": {"EN": "properties changed", "ZH": "属性有增删"},
    "core.pre_export_check_ops.outdated_order": {"EN": "property order", "ZH": "属性顺序不对"},
    "core.pre_export_check_ops.outdated_textures": {"EN": "texture slots changed", "ZH": "贴图槽有增删"},
    "core.pre_export_check_ops.outdated_snapshot": {
        "EN": "Compared with the vanilla layout snapshot {snap}; after a game update it may be the snapshot that is old",
        "ZH": "对照的是 {snap} 的原版快照；游戏更新后也可能是快照过时了"},
    "core.pre_export_check_ops.btn_fix_textures": {"EN": "Fix Textures", "ZH": "修复贴图"},
    "core.pre_export_check_ops.btn_phys_reparent": {
        "EN": "Move Under the First Valid Parent", "ZH": "挂到首个合法父级"},
    "core.pre_export_check_ops.btn_phys_retarget": {
        "EN": "Retarget to Matching Bone", "ZH": "改指向同名骨骼"},
    "core.pre_export_check_ops.btn_phys_dedupe": {
        "EN": "Remove Duplicate Chains", "ZH": "清除重复链"},
    "core.pre_export_check_ops.btn_phys_select_crossing": {
        "EN": "Select These Chains", "ZH": "选中这些链"},
    "core.pre_export_check_ops.btn_phys_bind_clsp": {"EN": "Bind clsp", "ZH": "绑定 clsp"},
    "core.pre_export_check_ops.btn_phys_remove_single": {
        "EN": "Remove Useless Chains", "ZH": "清除无用链"},
    "core.pre_export_check_ops.btn_ascii_bones": {
        "EN": "Rename to English and Sync References", "ZH": "转成英文名并同步引用"},
    "core.pre_export_check_ops.btn_select_unweighted": {
        "EN": "Select These Vertices", "ZH": "选中这些顶点"},
    "core.pre_export_check_ops.btn_align": {"EN": "Align to mdf Names", "ZH": "按 mdf 材质名对齐"},
    "core.pre_export_check_ops.btn_unused_blender": {
        "EN": "Fix by Blender Material", "ZH": "按 Blender 材质修复"},
    "core.pre_export_check_ops.btn_delete_unused": {
        "EN": "Delete Unused Materials", "ZH": "删除多余材质"},
    "core.pre_export_check_ops.btn_quick_generate": {
        "EN": "Quick Generate With the Generator", "ZH": "使用生成器快捷生成"},
    "core.pre_export_check_ops.btn_separate": {
        "EN": "Separate and Re-check", "ZH": "分离并重新检查"},
    "core.pre_export_check_ops.btn_outdated": {
        "EN": "Update Outdated Materials", "ZH": "更新过时材质"},
    "core.pre_export_check_ops.item_mat_duplicate": {
        "EN": "\"{mat}\" appears {n} times in the mdf", "ZH": "mdf 里「{mat}」出现 {n} 次"},
    "core.pre_export_check_ops.item_unweighted": {
        "EN": "{obj} — {n} vertex(es)", "ZH": "{obj} — {n} 个顶点"},
    "core.pre_export_check_ops.item_unweighted_all": {
        "EN": "{obj} — no bone weight at all; the whole mesh follows bone 0",
        "ZH": "{obj} — 完全没有骨骼权重，整块会跟着第 0 根骨骼走"},
    "core.pre_export_check_ops.item_vgroup_no_bone": {
        "EN": "{obj} · vertex group \"{vg}\" — no bone of that name; its weights go to bone 0",
        "ZH": "{obj} · 顶点组「{vg}」— 骨架里没有这根骨骼，它的权重会算到第 0 根骨骼上"},
    "core.pre_export_check_ops.item_many_armatures": {
        "EN": "{col} — {n} armatures; RE Mesh exports only with one",
        "ZH": "{col} — 有 {n} 个骨架，RE Mesh 只接受一个"},
    "core.pre_export_check_ops.item_no_armature": {
        "EN": "{col} — meshes have vertex groups but the collection has no armature",
        "ZH": "{col} — 网格有顶点组，但集合里没有骨架"},
    "core.pre_export_check_ops.item_armature_outside": {
        "EN": "{col} — armature \"{arm}\" is not a direct member of the collection",
        "ZH": "{col} — 骨架「{arm}」不是这个集合的直接成员"},
    "core.pre_export_check_ops.item_empty_mesh": {
        "EN": "{obj} — no vertices or no faces", "ZH": "{obj} — 空网格（没有顶点或没有面）"},
    "core.pre_export_check_ops.item_too_many_bones": {
        "EN": "{col} — {n} / {limit} weighted bones", "ZH": "{col} — 带权重的骨骼 {n} / {limit} 根"},
    "core.pre_export_check_ops.item_bone_ascii_physics": {
        "EN": "{old} → {new} — used by a chain", "ZH": "{old} → {new} — 被 chain 引用"},
    "core.pre_export_check_ops.item_bone_ascii": {"EN": "{old} → {new}", "ZH": "{old} → {new}"},
    "core.pre_export_check_ops.mirror_shared": {
        "EN": "mesh data is shared by several objects", "ZH": "网格数据被共用"},
    "core.pre_export_check_ops.mirror_parent": {
        "EN": "the mirror comes from a parent (e.g. an armature scaled -1)", "ZH": "镜像来自父级（如骨架带负缩放）"},
    "core.pre_export_check_ops.mirror_normals": {
        "EN": "baking it could not keep the normals", "ZH": "应用后法向无法保持"},
    "core.pre_export_check_ops.mirror_apply": {
        "EN": "click Fix Now, or switch on the mirror fix in the gear next to Auto-fix Before Export",
        "ZH": "点「立即修复」，或在「导出前自动修正」旁的齿轮里打开镜像修正"},
    "core.pre_export_check_ops.item_degenerate": {
        "EN": "{obj} — a scale axis is 0", "ZH": "{obj} — 有一个缩放轴是 0"},
    "core.pre_export_check_ops.note_no_custom_normals": {
        "EN": "(no authored normals -- only the winding is wrong)",
        "ZH": "（无自定义法向——只有绕序是错的）"},
    # One item shared by several parts: "<text> — used by Body, Waist"
    "core.pre_export_check_ops.item_used_by": {
        "EN": " — used by {parts}", "ZH": " — {parts}在用"},
    "core.pre_export_check_ops.part_joiner": {"EN": ", ", "ZH": "、"},
    # ── Report paging (one group's PAGE_SIZE slice) ────────────────────────
    "core.pre_export_check_ops.page_range": {
        "EN": "{a}–{b} of {n}", "ZH": "第 {a}–{b} 条，共 {n} 条"},
    "core.pre_export_check_ops.page_prev_desc": {
        "EN": "Show the previous page of this group", "ZH": "显示这一组的上一页"},
    "core.pre_export_check_ops.page_next_desc": {
        "EN": "Show the next page of this group", "ZH": "显示这一组的下一页"},

    # ── Reason codes from core/pre_export_check.py ────────────────────────
    "core.pre_export_check_ops.reason_space": {
        "EN": "contains a space", "ZH": "含空格"},
    "core.pre_export_check_ops.reason_dot": {
        "EN": "contains a dot", "ZH": "含点号"},
    "core.pre_export_check_ops.reason_non_ascii": {
        "EN": "contains non-English characters", "ZH": "含中日文等非英文字符"},
    "core.pre_export_check_ops.reason_symbol": {
        "EN": "contains other symbols", "ZH": "含其他符号"},
    "core.pre_export_check_ops.reason_empty": {
        "EN": "the name is empty", "ZH": "名称为空"},
    "core.pre_export_check_ops.reason_single_underscore": {
        "EN": "the material name should be preceded by a double underscore",
        "ZH": "材质名前应为双下划线"},
    "core.pre_export_check_ops.side_mdf": {"EN": "[MDF]", "ZH": "[MDF]"},
    "core.pre_export_check_ops.side_mesh": {"EN": "[Mesh]", "ZH": "[网格]"},
    "core.pre_export_check_ops.no_name": {"EN": "(no name)", "ZH": "（无名称）"},

    # ── Report dialog ─────────────────────────────────────────────────────
    "core.pre_export_check_ops.report_desc": {
        "EN": "Result of the pre-export check", "ZH": "导出前检查的结果"},
    # Counts categories and notes, never vertices (docs/pre_export_check_plan.md §1.3)
    "core.pre_export_check_ops.sum_errors": {
        "EN": "{n} categor(ies) to fix before exporting", "ZH": "{n} 类需要在导出前处理"},
    "core.pre_export_check_ops.sum_infos": {"EN": "{n} note(s)", "ZH": "{n} 条提示"},
    "core.pre_export_check_ops.sum_autofix": {
        "EN": "{n} item(s) will be auto-fixed on export", "ZH": "导出时将自动处理 {n} 项"},
    "core.pre_export_check_ops.all_clear": {
        "EN": "No problems found", "ZH": "未发现问题"},
    "core.pre_export_check_ops.btn_fix": {
        "EN": "Fix Illegal Names", "ZH": "修复不合法命名"},
    "core.pre_export_check_ops.fix_datablock_note": {
        "EN": "A mesh with no Group_x_Sub_y__ name falls back to its Blender material, so "
              "fixing that one renames the material datablock — which can affect objects "
              "outside this check.",
        "ZH": "没有 Group_x_Sub_y__ 命名的网格会回退到 Blender 材质名，"
              "修复这类命名会改动材质数据块，可能影响本次检查范围之外的物体。"},
    "core.pre_export_check_ops.chk_select": {
        "EN": "Select all problem objects", "ZH": "选中所有有问题的对象"},
    "core.pre_export_check_ops.selected_n": {
        "EN": "Selected {n} object(s)", "ZH": "已选中 {n} 个对象"},
    "core.pre_export_check_ops.fix_desc": {
        "EN": "Correct the illegal names on the mdf materials and their meshes together, "
              "then run the check again",
        "ZH": "同时修正 mdf 材质与对应网格的不合法命名，然后重新检查"},
    "core.pre_export_check_ops.fix_done": {
        "EN": "Fixed {mat} material(s), {obj} mesh object(s), {data} material datablock(s)",
        "ZH": "已修复：材质 {mat} 个，网格物体 {obj} 个，材质数据块 {data} 个"},

    # ── Inline summary row, embedded in the batch export dialogs ───────────
    "core.pre_export_check_ops.btn_view_details": {
        "EN": "View Details", "ZH": "查看详情"},

    # ── Shared with the RE Mdf port dialog, which draws the same row ───────
    "core.mdf_port_ops.mod_root_hint": {
        "EN": "Choose the natives root directory the textures live under",
        "ZH": "选择贴图所在的 natives 根目录"},

    # ══════════════════════════════════════════════════════════════════════
    # core/stale_cleanup_ops.py
    # ══════════════════════════════════════════════════════════════════════

    "core.stale_cleanup_ops.button": {
        "EN": "Clean Up Leftover Files", "ZH": "清理残留文件"},
    "core.stale_cleanup_ops.desc": {
        "EN": "Updates only add and overwrite files, never remove them, so every file "
              "an older version shipped is still on disk. This finds them by comparing "
              "the folder against this version's own file list, and deletes them after "
              "you confirm",
        "ZH": "更新只会覆盖和新增、从不删除，所以旧版本装过的文件一直留在硬盘上。"
              "这里通过与本版本自带的文件清单比对找出它们，确认后删除"},
    "core.stale_cleanup_ops.hint": {
        "EN": "Updates never delete files, so old versions' files pile up",
        "ZH": "更新不会删除文件，旧版本的文件会一直堆积"},
    "core.stale_cleanup_ops.no_manifest": {
        "EN": "No MANIFEST.txt -- this install predates it, or is a source checkout. "
              "Reinstall from a release zip first; without the list there is nothing "
              "safe to compare against",
        "ZH": "没有 MANIFEST.txt —— 这是清单出现之前的安装，或者是源码检出。"
              "请先用发布版 zip 重装；没有清单就没有可靠的比对依据，不会删任何东西"},
    "core.stale_cleanup_ops.stale_manifest": {
        "EN": "MANIFEST.txt is for {listed}, but {installed} is installed -- the built-in "
              "updater does not refresh it. Reinstall from the release zip first; with an "
              "old list, files this version needs would be deleted",
        "ZH": "MANIFEST.txt 属于 {listed}，但当前安装的是 {installed} —— 内置更新器不会更新清单。"
              "请先用发布版 zip 重装；按旧清单比对会把本版本需要的文件当成残留删掉"},
    "core.stale_cleanup_ops.none_found": {
        "EN": "No leftover files -- the install matches this version exactly",
        "ZH": "没有残留文件 —— 安装目录与本版本完全一致"},
    "core.stale_cleanup_ops.found": {
        "EN": "{n} leftover file(s), {mb} MB, plus {pyc} __pycache__ folder(s):",
        "ZH": "残留 {n} 个文件，共 {mb} MB，另有 {pyc} 个 __pycache__ 目录："},
    "core.stale_cleanup_ops.and_more": {
        "EN": "... and {n} more", "ZH": "……另有 {n} 项"},
    "core.stale_cleanup_ops.kept_presets_title": {
        "EN": "The last update kept {n} preset(s) you had edited:",
        "ZH": "上次更新保留了 {n} 个你改过的预设："},
    "core.stale_cleanup_ops.kept_presets_hint": {
        "EN": "The new official version of each sits beside it as <name>.json.new",
        "ZH": "每个预设的官方新版放在它旁边，文件名为 <原名>.json.new"},
    "core.stale_cleanup_ops.kept_presets_dismiss": {"EN": "Got It", "ZH": "知道了"},
    "core.stale_cleanup_ops.kept_note": {
        "EN": "{n} file(s) in folders you can add to (presets, facial maps, export schemes, "
              "armour / weapon tables) are left alone -- your own files there look like "
              "leftovers too",
        "ZH": "可自行添加文件的目录（预设、面部对应表、导出方案、装备 / 武器表）下的 {n} 个文件"
              "不会动 —— 你自己放进去的文件看起来也像遗留文件"},
    "core.stale_cleanup_ops.confirm": {
        "EN": "This cannot be undone. The full list is in the system console",
        "ZH": "此操作不可撤销。完整清单已打印到系统控制台"},
    "core.stale_cleanup_ops.done": {
        "EN": "Removed {files} file(s) and {dirs} folder(s), freeing {mb} MB",
        "ZH": "已删除 {files} 个文件、{dirs} 个目录，释放约 {mb} MB"},
    "core.stale_cleanup_ops.done_with_errors": {
        "EN": "Removed {files} file(s), {n} could not be deleted (see the console)",
        "ZH": "已删除 {files} 个文件，{n} 个删不掉（详见控制台）"},

    # ── MHWI mrl3 preset dropdown (core/mdf_generator_base.py) ────────────
    "core.mdf_generator_base.mhwi_preset_bundled": {
        "EN": "Standard (bundled)", "ZH": "Standard（内置）"},
    "core.mdf_generator_base.mhwi_preset_none": {
        "EN": "No MHWI presets found", "ZH": "未找到 MHWI 材质预设"},

    # ══════════════════════════════════════════════════════════════════════
    # core/port_consent.py
    # ══════════════════════════════════════════════════════════════════════
    # Line breaks in the body are hard-coded: UILayout does not wrap, and the
    # two languages break in different places.

    "core.port_consent.title": {
        "EN": "Cross-Game Porting -- Before You Start",
        "ZH": "跨游戏移植 · 使用须知"},
    "core.port_consent.body_1": {
        "EN": "This is for porting assets you made yourself, or that you have the\n"
              "author's permission to use.",
        "ZH": "本功能用于移植你自己创作的资产，或你已获得作者授权的资产。"},
    "core.port_consent.body_2": {
        "EN": "Before porting someone else's work -- including a publicly released\n"
              "mod -- get the original author's permission first.",
        "ZH": "移植他人作品（包括已公开发布的 mod）前，请先取得原作者许可。"},
    "core.port_consent.body_3": {
        "EN": "Credit the original author and keep the source noted.\n"
              "Passing off others' work as your own, or selling it, is not what\n"
              "this tool is for.",
        "ZH": "移植后请保留出处与原作者署名。\n"
              "将他人作品据为己有或用于牟利，不属于本工具的用途。"},
    "core.port_consent.confirm": {
        "EN": "I have read this", "ZH": "我已阅读并确认"},
    "core.port_consent.btn_unlock": {
        "EN": "Read Before Using", "ZH": "使用前请阅读"},
    "core.port_consent.btn_unlock_desc": {
        "EN": "Read the cross-game porting notice. Confirming unlocks these tools "
              "for good -- it is asked once, and survives updates",
        "ZH": "阅读跨游戏移植的使用须知。确认后这组功能将永久解锁 —— 只问一次，"
              "更新后也不会重置"},
    "core.port_consent.gate_hint": {
        "EN": "The porting tools unlock once you have read this",
        "ZH": "阅读并确认后即可使用移植功能"},
    "core.port_consent.poll_blocked": {
        "EN": "Read the cross-game porting notice first -- see the Cross-Game Port "
              "group in the Modding Toolkit panel",
        "ZH": "请先阅读并确认跨游戏移植使用须知（面板中的“移植”一组）"},

    # ── core/poll_msg.py: why a button is greyed out (shown in its tooltip) ──
    "core.poll.need_active_mesh": {
        "EN": "Make a mesh the active object", "ZH": "需要以一个网格为活动物体"},
    "core.poll.need_active_armature": {
        "EN": "Make an armature the active object", "ZH": "需要以一个骨架为活动物体"},
    "core.poll.need_selected_mesh": {
        "EN": "Select at least one mesh", "ZH": "请至少选中一个网格"},
    "core.poll.need_shape_keys": {
        "EN": "The active mesh has no shape keys besides Basis",
        "ZH": "活动网格除基型外没有形态键"},
    "core.poll.need_visible_modifier": {
        "EN": "The active mesh has no modifier enabled in the viewport to apply",
        "ZH": "活动网格没有在视图中启用、可供应用的修改器"},
    "core.poll.need_armature_in_file": {
        "EN": "There is no armature in this file", "ZH": "当前文件里没有骨架"},
    "core.poll.need_pose_mode": {
        "EN": "Switch the armature to Pose Mode first", "ZH": "请先把骨架切换到姿态模式"},
    "core.poll.need_edit_mode": {
        "EN": "Switch the armature to Edit Mode first", "ZH": "请先把骨架切换到编辑模式"},
    "core.poll.need_addon": {
        "EN": "Needs {addon}, which is not installed or not enabled",
        "ZH": "需要 {addon}，但它未安装或未启用"},
    "core.poll.need_mdf_collection": {
        "EN": "There is no .mdf2 collection in this file -- import or create one first",
        "ZH": "当前文件里没有 .mdf2 集合，请先导入或新建"},
    "core.poll.need_chain_collection": {
        "EN": "There is no .chain / .chain2 collection in this file",
        "ZH": "当前文件里没有 .chain / .chain2 集合"},
    "core.poll.need_material_slot": {
        "EN": "The active mesh has no material", "ZH": "活动网格没有材质"},
    "core.poll.need_mesh_collection": {
        "EN": "Pick the Mesh Collection in the generator first",
        "ZH": "请先在生成器里选择网格集合"},
    "core.poll.need_copied_bindings": {
        "EN": "Copy a group's bindings first", "ZH": "请先复制一组的绑定"},
    # core/shapekey_export.py -- shape keys in the batch export dialogs
    "core.shapekey_export.export_toggle": {"EN": "Export Shape Keys", "ZH": "导出形态键"},
    "core.shapekey_export.mode_label": {"EN": "Normal Format", "ZH": "法线格式"},
    "core.shapekey_export.mode_mode1": {
        "EN": "Export, Recalculate Normals in Game", "ZH": "导出并实时重算法线"},
    "core.shapekey_export.mode_mode1_desc": {
        "EN": "Write the normal-recalculation tables; the game recomputes normals as keys move",
        "ZH": "写入法线重算表，由游戏随形态键实时重算法线"},
    "core.shapekey_export.mode_keepnormals_surface": {
        "EN": "Export, Keep Normals (Recommended)", "ZH": "导出并保留法线（推荐）"},
    "core.shapekey_export.mode_keepnormals_surface_desc": {
        "EN": "Store each key's normals, turned only with the surface (RE Mesh Editor's default)",
        "ZH": "保存每个形态键的法线，只随表面转动（RE Mesh Editor 默认）"},
    "core.shapekey_export.need_fork": {
        "EN": "Needs RE-Mesh-Editor-BlendShape", "ZH": "需要 RE-Mesh-Editor-BlendShape"},
    "core.shapekey_export.need_mod3_fork": {
        "EN": "Needs MHW Model Editor - ShapeKeys", "ZH": "需要 MHW Model Editor 形态键版"},
    "core.shapekey_export.mod3_needs_plugin": {
        "EN": "The game needs ShapeKeySystem-World", "ZH": "游戏中需装形态键系统世界版"},
    "core.shapekey_export.mod3_use_sks": {
        "EN": "Sort Keys by Expression Profile", "ZH": "按表情方案区分形态键"},
    "core.shapekey_export.mod3_mode1": {
        "EN": "Export, Blender's Normals", "ZH": "导出并使用 Blender 法线"},
    "core.shapekey_export.mod3_mode1_desc": {
        "EN": "Store the normals Blender shows with each key applied",
        "ZH": "保存每个形态键在 Blender 中显示的法线"},
    "core.shapekey_export.mod3_keepnormals_surface_desc": {
        "EN": "Store each key's normals, turned only with the surface",
        "ZH": "保存每个形态键的法线，只随表面转动"},
    "core.shapekey_export.mod3_resting": {
        "EN": "{n} expression keys are not at 0 and stay on the face: {names}",
        "ZH": "有 {n} 个表情键的数值不为 0，会一直留在脸上：{names}"},
    "core.shapekey_export.mode_unsupported": {
        "EN": "The installed RE Mesh Editor lacks this mode; its own default is used",
        "ZH": "当前 RE Mesh Editor 不支持这个模式，导出时用它自己的默认值"},
    "core.shapekey_export.use_sks": {
        "EN": "Use ShapeKeySystem", "ZH": "使用形态键系统 ShapeKeySystem"},
    "core.shapekey_export.filter_label": {"EN": "Keys to Export", "ZH": "导出范围"},
    "core.shapekey_export.only_expression_meshes": {
        "EN": "Only Meshes with Expression Keys", "ZH": "只处理含表情键的网格"},
    "core.shapekey_export.filter_follow": {"EN": "As Ticked / Locked", "ZH": "按勾选和锁定"},
    "core.shapekey_export.filter_follow_desc": {
        "EN": "Export exactly what the shape key list says: ticked keys go out, unticked ones don't, "
              "locked ones are baked into the mesh",
        "ZH": "完全按形态键列表的设置：打勾的导出，不打勾的不导出，上锁的烘焙进网格"},
    "core.shapekey_export.filter_expr_sculpt": {
        "EN": "Expression + Sculpt Keys", "ZH": "导出表情、捏脸形态键"},
    "core.shapekey_export.filter_expr_sculpt_desc": {
        "EN": "Every expression key (even unticked or locked), plus the ticked, unlocked sculpt keys "
              "whose value is not 0",
        "ZH": "全部表情形态键（无视打勾和上锁），以及打勾、未上锁且数值不为 0 的捏脸形态键"},
    "core.shapekey_export.filter_expression": {
        "EN": "Expression Keys Only", "ZH": "仅导出表情形态键"},
    "core.shapekey_export.filter_expression_desc": {
        "EN": "Every expression key, even unticked or locked ones; no sculpt keys",
        "ZH": "只导出表情形态键（无视打勾和上锁），不导出捏脸形态键"},
    "core.shapekey_export.filter_sculpt": {"EN": "Sculpt Keys Only", "ZH": "仅导出捏脸形态键"},
    "core.shapekey_export.filter_sculpt_desc": {
        "EN": "Only the ticked, unlocked sculpt keys whose value is not 0; no expression keys",
        "ZH": "只导出打勾、未上锁且数值不为 0 的捏脸形态键，不导出表情形态键"},
    "core.shapekey_export.sculpt_only_hint": {
        "EN": "No expression keys are exported with this option",
        "ZH": "此选项不会导出任何表情形态键"},
    "core.shapekey_export.inactive_expr": {
        "EN": "{n} expression keys are unticked or locked and won't be exported",
        "ZH": "有 {n} 个表情形态键未打勾或已上锁，不会导出"},
    "core.shapekey_export.inactive_details": {"EN": "Details", "ZH": "查看详情"},
    "core.shapekey_export.inactive_details_desc": {
        "EN": "List the unticked / locked expression keys, and activate them all",
        "ZH": "列出未打勾或已上锁的表情形态键，并可一键全部激活"},
    "core.shapekey_export.inactive_title": {
        "EN": "Unticked / Locked Expression Keys", "ZH": "未打勾或已上锁的表情形态键"},
    "core.shapekey_export.inactive_row": {"EN": "{obj}: {key}", "ZH": "{obj}：{key}"},
    "core.shapekey_export.state_muted": {"EN": "Unticked", "ZH": "未打勾"},
    "core.shapekey_export.state_locked": {"EN": "Locked", "ZH": "已上锁"},
    "core.shapekey_export.state_both": {"EN": "Unticked, Locked", "ZH": "未打勾、已上锁"},
    "core.shapekey_export.inactive_more": {"EN": "... and {n} more", "ZH": "……另有 {n} 个"},
    "core.shapekey_export.activate_all": {"EN": "Activate All", "ZH": "全部激活"},
    "core.shapekey_export.activated": {
        "EN": "Activated {n} expression keys", "ZH": "已激活 {n} 个表情形态键"},
    "core.shapekey_export.profile_label": {"EN": "Expression Profile", "ZH": "表情方案"},
    "core.shapekey_export.profile_entry": {
        "EN": "{name}  {hits}/{total}", "ZH": "{name}  {hits}/{total}"},
    "core.shapekey_export.profile_auto": {"EN": "Auto: {entry}", "ZH": "自动：{entry}"},
    "core.shapekey_export.profile_auto_item": {"EN": "Auto (best match)", "ZH": "自动（最佳匹配）"},
    "core.shapekey_export.profile_none": {
        "EN": "No profile matches -- all keys count as sculpt",
        "ZH": "没有匹配的方案，全部按捏脸处理"},
    "core.shapekey_export.pick_profile_desc": {
        "EN": "SKS expression profiles, best match first (matched channels / channels)",
        "ZH": "SKS 表情方案，按匹配率从高到低（匹配通道数/通道总数）"},
    "core.shapekey_export.count": {
        "EN": "{out} keys exported  (expression {expr}, sculpt used {used}, unused {unused})",
        "ZH": "导出 {out} 个形态键（表情 {expr}，已使用 {used}，未使用 {unused}）"},
    "core.shapekey_export.filter_needs_profile": {
        "EN": "No expression profile matches, so keys are exported as ticked / locked",
        "ZH": "没有匹配的表情方案，将按勾选和锁定导出"},
    "core.shapekey_export.expression_no_profile": {
        "EN": "No expression profile matches, so no shape keys are exported",
        "ZH": "没有匹配的表情方案，不导出形态键"},
    "core.shapekey_export.write_preset": {"EN": "Write SKS Preset", "ZH": "写入 SKS 预设"},
    "core.shapekey_export.empty_as_sections": {
        "EN": "Empty Keys as Section Titles", "ZH": "无效果的键写成分段标题"},
    "core.shapekey_export.static_normals": {
        "EN": "Static Normals on Expression Keys", "ZH": "表情形态键使用静态法向"},
    "core.shapekey_export.configure_static": {
        "EN": "Will flag {n} expression keys Static Normals",
        "ZH": "将给 {n} 个表情形态键打上静态法向标记"},
    "core.shapekey_export.configure_static_done": {
        "EN": "; {n} expression keys flagged Static Normals",
        "ZH": "；{n} 个表情形态键已标记静态法向"},
    "core.shapekey_export.preset_name": {"EN": "Preset Name", "ZH": "预设名称"},
    "core.shapekey_export.preset_written": {
        "EN": "SKS preset written ({n} files)", "ZH": "已写入 SKS 预设（{n} 个文件）"},
    "core.shapekey_export.preset_nothing": {
        "EN": "No shape keys were exported, so no SKS preset was written",
        "ZH": "没有导出形态键，未写入 SKS 预设"},
    "core.shapekey_export.names_written": {
        "EN": "SKS names table written ({n} files)", "ZH": "已写入 SKS 名字表（{n} 个文件）"},
    "core.shapekey_export.preset_no_model": {
        "EN": "ShapeKeySystem has no model for {who}, so no SKS preset or names table was written",
        "ZH": "ShapeKeySystem 不支持 {who}，未写入 SKS 预设和名字表"},
    "core.shapekey_export.configure_desc": {
        "EN": "Tick, untick and unlock the selected meshes' shape keys the way a batch export "
              "key option would export them; tick more by hand afterwards and export as ticked / locked",
        "ZH": "按批量导出里某个形态键导出选项，直接设置选中网格形态键的勾选和锁定；"
              "之后可再手动勾选更多，导出时选“按勾选和锁定”"},
    "core.shapekey_export.configure_title": {"EN": "Configure Selected Meshes' Shape Keys", "ZH": "配置选中网格形态键"},
    "core.shapekey_export.configure_apply": {"EN": "Apply", "ZH": "应用"},
    "core.shapekey_export.configure_none": {
        "EN": "No selected mesh has shape keys", "ZH": "选中的网格都没有形态键"},
    "core.shapekey_export.configure_no_profile": {
        "EN": "No expression profile matches, so expression keys can't be told apart",
        "ZH": "没有匹配的表情方案，无法区分表情形态键"},
    "core.shapekey_export.configure_summary": {
        "EN": "{meshes} meshes, {keys} keys (expression {expr})",
        "ZH": "{meshes} 个网格，{keys} 个形态键（表情 {expr}）"},
    "core.shapekey_export.configure_changes": {
        "EN": "Will tick / unlock {on}, untick {off}",
        "ZH": "将勾选/解锁 {on} 个，取消勾选 {off} 个"},
    "core.shapekey_export.configure_hint": {
        "EN": "Then export with \"As Ticked / Locked\"", "ZH": "之后导出时选“按勾选和锁定”"},
    "core.shapekey_export.configure_done": {
        "EN": "Ticked / unlocked {on} keys, unticked {off}",
        "ZH": "已勾选/解锁 {on} 个形态键，取消勾选 {off} 个"},
    "core.mesh_blank.blank_tag": {"EN": "Blank", "ZH": "空模"},
    "core.scheme_batch_import.dialog_desc": {
        "EN": "Read a character mod back in through its export schemes: blank parts are listed unticked, files shared between parts or skins are imported once, and the export dialog is set up to write the mod back",
        "ZH": "按导出方案读回人物 mod：空模部位列出但不勾，部位或皮肤之间相同的文件只导入一次，导入后批量导出已按原 mod 设置好"},
    "core.scheme_batch_import.scan_desc": {
        "EN": "Look up every part of every scheme in the Mod Root and tell blank meshes from real ones",
        "ZH": "在 Mod Root 中查找各方案的全部部位，并区分空模与实模"},
    "core.scheme_batch_import.import_desc": {
        "EN": "Import the ticked files and bind them for batch export",
        "ZH": "导入勾选的文件，并绑定到批量导出"},
    "core.scheme_batch_import.select_desc": {
        "EN": "Tick or untick files (blank parts and shared files keep their state)",
        "ZH": "勾选或取消勾选（空模部位与共用文件不受影响）"},
    "core.scheme_batch_import.scan_btn": {"EN": "Scan Mod Root", "ZH": "扫描 Mod Root"},
    "core.scheme_batch_import.deselect_all": {"EN": "Deselect All", "ZH": "全不选"},
    "core.scheme_batch_import.set_mod_root_first": {
        "EN": "Set the Mod Root first", "ZH": "请先设置 Mod Root"},
    "core.scheme_batch_import.set_mod_root_hint": {
        "EN": "Set the Mod Root to the mod to import", "ZH": "将 Mod Root 设为要导入的 mod"},
    "core.scheme_batch_import.click_scan_hint": {
        "EN": "Click Scan to list the mod's files", "ZH": "点击扫描以列出 mod 中的文件"},
    "core.scheme_batch_import.no_files_found": {
        "EN": "No file of any scheme was found in the Mod Root",
        "ZH": "Mod Root 中没有找到任何方案的文件"},
    "core.scheme_batch_import.scan_done": {
        "EN": "Found {n} files ({blank} blank parts)", "ZH": "找到 {n} 个文件（空模部位 {blank} 个）"},
    "core.scheme_batch_import.summary": {
        "EN": "To import {sel}/{own} · shared {dup} · blank parts {blank} · not in mod {absent}",
        "ZH": "导入 {sel}/{own} · 共用 {dup} · 空模部位 {blank} · mod 中没有 {absent}"},
    "core.scheme_batch_import.mesh_editor_missing": {
        "EN": "RE Mesh Editor's mesh importer was not found", "ZH": "未找到 RE Mesh Editor 的网格导入"},
    "core.scheme_batch_import.no_items_selected": {
        "EN": "Nothing to import: scan first", "ZH": "没有可导入的文件，请先扫描"},
    "core.scheme_batch_import.done": {
        "EN": "Imported {ok}, skipped {skip}, failed {fail}; batch export is set up",
        "ZH": "已导入 {ok} 个，跳过 {skip} 个，失败 {fail} 个；批量导出已设置好"},

    # ── core/pose_check_ops.py ────────────────────────────────────────────
    "core.pose_check_ops.desc": {
        "EN": "Pose the selected armatures (or those of the selected meshes) with one frame of the game's own motions (standing; arms raised, crouch or stride where the game has one), applied the way the game applies it, keeping the armature's own bone spacing, to judge weights and bone orientations by eye. In RE4, RE9 and Onimusha the report also lists the bones a cutscene would pull back to the vanilla spacing without fakebones. Only the pose changes; press again to put the previous pose back",
        "ZH": "用游戏自己动作的一帧（站立；游戏里有的还可选抬手、蹲下、迈步）、按游戏的方式摆出选中的骨架（或选中网格的骨架，可多选）的姿势，保留骨架自己的骨骼间距，用来目测权重和骨骼朝向。RE4、RE9、鬼武者的报告还会列出不用假头法时过场会拉回原版间距的骨骼。只改姿势；再按一次恢复原来的姿势"},
    "core.pose_check_ops.desc_cutscene": {
        "EN": "The same frame at the cutscene spacing: every bone of the vanilla skeleton file goes back to the vanilla spacing, as cutscenes do to an armature without fakebones. Only the pose changes; press again to put the previous pose back",
        "ZH": "同一帧，按过场的间距摆：原版骨架文件里的骨骼都回到原版间距，就是过场里不用假头法的骨架的样子。只改姿势；再按一次恢复原来的姿势"},
    "core.pose_check_ops.poll_armature": {"EN": "Select one or more armatures, or meshes they deform", "ZH": "请选中骨架（可多选），或它们驱动的网格"},
    "core.pose_check_ops.no_frame": {"EN": "No game pose for {game}", "ZH": "{game} 没有游戏姿势"},
    "core.pose_check_ops.no_match": {
        "EN": "None of the armature's bones are in {motion}: is this the right game?",
        "ZH": "骨架里没有 {motion} 驱动的骨骼：游戏选对了吗？"},
    "core.pose_check_ops.posed": {"EN": "Posed with {motion}, frame {frame}", "ZH": "已按 {motion} 第 {frame} 帧摆好姿势"},
    "core.pose_check_ops.posed_cutscene": {
        "EN": "Posed with {motion}, frame {frame}, at the cutscene spacing (no fakebones)",
        "ZH": "已按 {motion} 第 {frame} 帧、过场间距（不用假头法）摆好姿势"},
    "core.pose_check_ops.would_pull": {
        "EN": "Without fakebones, cutscenes pull {n} bones back to the vanilla spacing (mm): {bones}",
        "ZH": "不用假头法时，过场会把 {n} 根骨骼拉回原版间距（毫米）：{bones}"},
    "core.pose_check_ops.pulled": {
        "EN": "{n} bones moved back to the vanilla spacing (mm): {bones}",
        "ZH": "{n} 根骨骼已拉回原版间距（毫米）：{bones}"},
    "core.pose_check_ops.clean": {
        "EN": "No bone goes back to the vanilla spacing without fakebones",
        "ZH": "不用假头法时也没有骨骼会被拉回原版间距"},
    "core.pose_check_ops.has_action": {
        "EN": "The armature has an action: changing frame shows the action again",
        "ZH": "骨架带有动作：切换帧后会重新显示动作"},
    "core.pose_check_ops.pose_label": {"EN": "Pose", "ZH": "姿势"},
    "core.pose_check_ops.kind_stand": {"EN": "Standing", "ZH": "站立"},
    "core.pose_check_ops.kind_arms": {"EN": "Arms raised", "ZH": "抬手"},
    "core.pose_check_ops.kind_crouch": {"EN": "Crouch", "ZH": "蹲下"},
    "core.pose_check_ops.kind_stride": {"EN": "Stride", "ZH": "迈步"},
    "core.pose_check_ops.restored": {"EN": "Previous pose restored on {n} armature(s)", "ZH": "已恢复 {n} 个骨架原来的姿势"},

    # ── core/quick_chain_ops.py ───────────────────────────────────────────
    "core.quick_chain_ops.desc": {
        "EN": "Build the physics chains on the selected RE Engine skeleton, or on the game skeleton "
              "when the scene holds only it and its source, into a new .chain/.chain2 collection",
        "ZH": "在选中的 REE 骨架上创建物理链；场景里只有来源骨架和目标游戏骨架时不用选，直接用目标游戏骨架。"
              "链放进新建的 chain/chain2 集合"},
    "core.quick_chain_ops.poll_armature": {
        "EN": "Select the RE Engine skeleton (or keep only the source and game skeletons in the scene)",
        "ZH": "请选中 REE 骨架（或场景里只留来源骨架和目标游戏骨架）"},
    "core.quick_chain_ops.poll_chain_editor": {
        "EN": "Needs RE Chain Editor", "ZH": "需要 RE Chain Editor"},
    "core.quick_chain_ops.done": {
        "EN": "Chains built on {arm} into {col}", "ZH": "已在 {arm} 上创建物理链，放入 {col}"},
    "core.quick_chain_ops.unity_done": {
        "EN": "{groups} chain groups from {chains} PhysBones, {colliders} colliders on {slots} bits, {limits} angle limits, into {col}",
        "ZH": "按 {chains} 个 PhysBone 建了 {groups} 条链，{colliders} 个碰撞体共用 {slots} 个过滤位，{limits} 个角度限制，放入 {col}"},
    "core.quick_chain_ops.mmd_done": {
        "EN": "{groups} chain groups from the MMD physics, {limits} angle limits from its joints ({kept} locked or free joints kept the ramp), {settings} Chain Settings tuned, into {col}",
        "ZH": "按 MMD 物理建了 {groups} 条链，{limits} 个角度限制取自 joint（{kept} 个锁死或不限的 joint 沿用坡度），调整了 {settings} 个 Chain Settings，放入 {col}"},
    "core.quick_chain_ops.mmd_failed": {
        "EN": "Building chains from the MMD physics failed: {err}",
        "ZH": "按 MMD 物理建链失败：{err}"},
    "core.quick_chain_ops.mmd_none": {
        "EN": "The MMD model has no physics body on bones this skeleton still has",
        "ZH": "MMD 模型里没有落在这具骨架现有骨骼上的物理刚体"},
    "core.quick_chain_ops.mmd_links": {
        "EN": "{n} joints tie neighbouring strands together (skirt rings); they are not carried over",
        "ZH": "有 {n} 个 joint 把相邻的链横向连在一起（裙摆环），没有转过来"},
    "core.quick_chain_ops.unity_failed": {
        "EN": "Could not read the Unity physics: {err}", "ZH": "读取 Unity 物理失败：{err}"},
    "core.quick_chain_ops.unity_topology": {
        "EN": "PhysBone controls branches and protects simulated bones from simplification",
        "ZH": "按 PhysBone 拆分支链，精简时保留模拟骨骼"},
    "core.quick_chain_ops.unity_plan_notes": {
        "EN": "PhysBone conversion notes ({n}): {names}",
        "ZH": "PhysBone 转换提示（{n}）：{names}"},
    "core.quick_chain_ops.unity_existing": {
        "EN": "Using the existing Unity chains in {col}.",
        "ZH": "已复用 {col} 中现有的 Unity 物理链。"},
    "core.quick_chain_ops.unity_none": {
        "EN": "The Unity avatar has no PhysBone on bones this skeleton still has",
        "ZH": "Unity 模型里没有落在这具骨架现有骨骼上的 PhysBone"},
    "core.quick_chain_ops.unity_missing_roots": {
        "EN": "Skipped {n} PhysBones with missing or culled source roots: {names}",
        "ZH": "跳过 {n} 个缺少源根骨或根骨已被剔除的 PhysBone：{names}"},
    "core.quick_chain_ops.unity_collider_failed": {
        "EN": "{n} colliders could not be placed: {names}", "ZH": "{n} 个碰撞体没能生成：{names}"},
    "core.quick_chain_ops.unity_planes_skipped": {
        "EN": "{n} plane colliders skipped (needs RE-Chain-Editor-DimFork): {names}",
        "ZH": "跳过 {n} 个平面碰撞体（需要 RE-Chain-Editor-DimFork）：{names}"},
    "core.quick_chain_ops.unity_too_many": {
        "EN": "Skipped {n} colliders beyond the mask or file capacity: {names}",
        "ZH": "过滤位或文件容量不足，跳过 {n} 个碰撞体：{names}"},
    "core.quick_chain_ops.unity_inside": {
        "EN": "Skipped {n} inward constraints to avoid pushing bones outward: {names}",
        "ZH": "为避免反向推开骨骼，跳过 {n} 个内部约束（insideBounds）：{names}"},
    "core.quick_chain_ops.unity_body": {
        "EN": "Body jiggle kept collision off on {n} groups with explicit colliders: {names}",
        "ZH": "按身体抖动规则保留无碰撞设置，涉及 {n} 条指定了碰撞体的链：{names}"},
    "core.quick_chain_ops.unity_plane_sides": {
        "EN": "Rest nodes on both sides of {n} planes, kept original normals: {names}",
        "ZH": "{n} 个平面两侧都有静止节点，已保留原法线：{names}"},
    "core.quick_chain_ops.unity_flipped": {
        "EN": "Oriented {n} planes toward their nodes at rest",
        "ZH": "已将 {n} 个平面的法线转向静止节点所在侧"},
    "core.quick_chain_ops.unity_spheres": {
        "EN": "Mixed Bones As Spheres settings, used spheres for {n} groups: {names}",
        "ZH": "同一条链引用的碰撞体对节点形状要求不同，{n} 条链统一使用球形节点：{names}"},
    "core.quick_chain_ops.unity_slot_conflicts": {
        "EN": "Not enough free CLSP bits. Filters overlap {n} existing collections and may cause cross-part collisions: {names}",
        "ZH": "CLSP 空闲过滤位不足，与 {n} 个已有集合共用过滤位，可能产生跨部件碰撞：{names}"},
    "core.quick_chain_ops.unity_contacts": {
        "EN": "{n} nodes overlap colliders at rest. Original radii kept: {names}",
        "ZH": "{n} 个节点在静止时与碰撞体重叠，保留原始半径：{names}"},
    "core.quick_chain_ops.unity_skipped": {
        "EN": "{n} PhysBones skipped: their bones were not imported or were removed",
        "ZH": "跳过 {n} 个 PhysBone：它们的骨骼没有导入或已被剔除"},
    # ── core/collider_fit_ops.py ──────────────────────────────────────────
    "core.collider_fit_ops.desc": {
        "EN": "Create a full body collider set (hip, spine, arms, hands, head, legs and feet) on the armature's own bones: RE Chain Editor's full body CLSP rebuilt on this skeleton, or, with Fit to the model's shape, fitted to the ticked meshes' skin (limbs become tapered capsules). It goes into a new CLSP or an existing CLSP / chain2 collection; in RE4, MH Rise and DMC5 into an existing chain collection. Colliders the target already has on the same bones are reshaped, not doubled",
        "ZH": "在骨架自己的骨骼上生成一套全身碰撞体（胯、脊椎、手臂、手、头、腿、脚）：默认是 RE Chain Editor 的全身 CLSP 按这具骨架重建；勾选「拟合模型形状」则按勾选网格的皮肤拟合（四肢改为锥形胶囊）。放进新建的 CLSP，或已有的 CLSP / chain2 集合；RE4、崛起、DMC5 放进已有的 chain 集合。目标里已有同一对骨骼的碰撞体会重设形状，不会重复添加"},
    "core.collider_fit_ops.poll_armature": {"EN": "Select the armature first", "ZH": "请先选中骨架"},
    "core.collider_fit_ops.poll_chain_editor": {
        "EN": "Needs RE Chain Editor (Create Collision From Bone)",
        "ZH": "需要 RE Chain Editor（Create Collision From Bone）"},
    "core.collider_fit_ops.no_meshes": {
        "EN": "No mesh is deformed by this armature", "ZH": "没有网格绑定在这个骨架上"},
    "core.collider_fit_ops.target": {"EN": "Put colliders in", "ZH": "碰撞体放入"},
    "core.collider_fit_ops.new_clsp": {"EN": "New CLSP collection", "ZH": "新建 CLSP 集合"},
    "core.collider_fit_ops.target_hint": {
        "EN": "A new CLSP, or an existing CLSP / chain2 collection",
        "ZH": "新建 CLSP，或放进已有的 CLSP / chain2 集合"},
    "core.collider_fit_ops.target_hint_chain": {
        "EN": "This game keeps colliders in the .chain: pick its chain collection",
        "ZH": "这个游戏的碰撞体写在 .chain 里：请选它的 chain 集合"},
    "core.collider_fit_ops.no_chain_collection": {
        "EN": "No chain collection for this armature: import or create the .chain first",
        "ZH": "这个骨架没有 chain 集合：请先导入或新建 .chain"},
    "core.collider_fit_ops.no_body_bones": {
        "EN": "None of the body bones (hip, spine, arms, legs) found on this armature",
        "ZH": "骨架上找不到身体骨骼（胯、脊椎、手臂、腿）"},
    "core.collider_fit_ops.dropped": {
        "EN": "{n} not added, no skin of the ticked meshes around them: {names}",
        "ZH": "{n} 个没有添加，勾选的网格在那里没有皮肤：{names}"},
    "core.collider_fit_ops.create_failed": {
        "EN": "RE Chain Editor could not create a collider", "ZH": "RE Chain Editor 未能创建碰撞体"},
    "core.collider_fit_ops.fit": {"EN": "Fit to the model's shape", "ZH": "拟合模型形状"},
    "core.collider_fit_ops.preset_hint": {
        "EN": "RE Chain Editor's full body shapes, scaled to this skeleton's bones",
        "ZH": "RE Chain Editor 的全身碰撞体形状，按这具骨架的骨骼缩放"},
    "core.collider_fit_ops.placed": {"EN": "Created {n} colliders", "ZH": "已生成 {n} 个碰撞体"},
    "core.collider_fit_ops.dropped_preset": {
        "EN": "{n} not added, their bones are missing: {names}",
        "ZH": "{n} 个没有添加，缺少对应的骨骼：{names}"},
    "core.collider_fit_ops.meshes": {"EN": "Fit to these meshes:", "ZH": "按这些网格拟合："},
    "core.collider_fit_ops.meshes_hint": {
        "EN": "Body and tight layers only; untick loose outer layers (open coats, loose sleeves, boots)",
        "ZH": "只选身体和贴身层；取消宽松的外层（敞开的外套、宽松的袖子、靴子）"},
    "core.collider_fit_ops.chain_share": {"EN": "chain {p}%", "ZH": "链骨 {p}%"},
    "core.collider_fit_ops.no_ticked": {"EN": "Tick at least one mesh", "ZH": "至少勾选一个网格"},
    "core.collider_fit_ops.nothing_fitted": {
        "EN": "No collider had enough skin around it; nothing changed",
        "ZH": "没有碰撞体周围有足够的皮肤顶点，未作改动"},
    "core.collider_fit_ops.done": {"EN": "Fitted {n} colliders", "ZH": "已拟合 {n} 个碰撞体"},
    "core.collider_fit_ops.done_skipped": {
        "EN": "Fitted {n} colliders; {m} kept as they were (too little skin around them): {names}",
        "ZH": "已拟合 {n} 个碰撞体；{m} 个周围皮肤顶点太少，保持原样：{names}"},

    # ── rest clearance (core/rest_clearance.py) ───────────────────────────
    "core.re_chain_utils.fix_rest_clearance": {
        "EN": "Shrink nodes touching a collider at rest", "ZH": "缩小静止时贴住碰撞体的节点"},
    "core.re_chain_utils.clearance_shrunk": {
        "EN": "Shrank {n} node radii that touched a collider at rest",
        "ZH": "已缩小 {n} 个静止时贴住碰撞体的节点半径"},
    "core.re_chain_utils.clearance_stuck": {
        "EN": "{n} nodes sit inside a collider at rest, too deep to clear by radius (pull the collider back, or turn that node's collision off): {names}",
        "ZH": "{n} 个节点静止时在碰撞体内，缩小半径也分不开（收回碰撞体，或关闭该节点的碰撞）：{names}"},
    "core.pre_export_physics.item_rest_contact": {
        "EN": "{node} touches {col} at rest (will jitter)", "ZH": "{node} 静止时贴住 {col}（会抖动）"},
    "core.pre_export_physics.item_rest_inside": {
        "EN": "{node} is inside {col} at rest", "ZH": "{node} 静止时在 {col} 内"},
    "core.pre_export_physics.item_many_rest": {
        "EN": "{ftype} · {n} nodes touch a collider at rest: {names} …",
        "ZH": "{ftype} · {n} 个节点静止时贴住碰撞体：{names} 等"},
    "core.pre_export_check_ops.sub_phys_rest_contact": {
        "EN": "Nodes Touching Colliders at Rest", "ZH": "静止时贴住碰撞体的节点"},
    "core.pre_export_check_ops.btn_phys_shrink_nodes": {"EN": "Shrink Node Radii", "ZH": "缩小节点半径"},
    "core.pre_export_fix_ops.phys_shrink_desc": {
        "EN": "Shrink the listed nodes' collision radius until they clear the collider (not below 3 mm). Nodes inside a collider stay listed",
        "ZH": "缩小所列节点的碰撞半径，直到离开碰撞体（不低于 3 mm）。在碰撞体内的节点仍会列出"},
    "core.pre_export_fix_ops.phys_shrunk": {"EN": "Shrank {n} node radii", "ZH": "已缩小 {n} 个节点半径"},
    # ── lilToon quick make (core/liltoon/, core/quick_make.py) ──
    "core.liltoon.mode": {"EN": "lilToon", "ZH": "lilToon"},
    "core.liltoon.mode_hint": {"EN": "Parameters and textures from the model's lilToon materials (Unity sources)",
                               "ZH": "从模型的 lilToon 材质（Unity 素材）读取参数与贴图"},
    "core.liltoon.sources": {"EN": "Unity Sources", "ZH": "Unity 素材"},
    "core.liltoon.recheck": {"EN": "Recheck all Unity sources, including changes inside folders", "ZH": "重新检查全部 Unity 素材，包括文件夹内的变更"},
    "core.liltoon.checking": {"EN": "Checking material and texture references…", "ZH": "正在检查材质和贴图引用…"},
    "core.liltoon.check_material": {"EN": "Missing materials · {n}", "ZH": "缺少材质 · {n} 项"},
    "core.liltoon.check_main": {"EN": "Missing main textures · {n}", "ZH": "缺少主贴图 · {n} 张"},
    "core.liltoon.check_aux": {"EN": "Missing auxiliary textures · {n}", "ZH": "缺少辅助贴图 · {n} 张"},
    "core.liltoon.check_conflict": {"EN": "Conflicting asset GUIDs · {n}", "ZH": "资源 GUID 冲突 · {n} 项"},
    "core.liltoon.check_unreadable": {"EN": "Unreadable materials or prefabs · {n}", "ZH": "材质或预制体无法读取 · {n} 项"},
    "core.liltoon.check_incomplete": {"EN": "Partially resolved prefabs · {n}", "ZH": "预制体引用未完全解析 · {n} 项"},
    "core.liltoon.check_failed": {"EN": "Unity source check failed", "ZH": "Unity 素材检查失败"},
    "core.liltoon.add_match": {"EN": "Add {name} ({n} matches)", "ZH": "添加 {name}（匹配 {n} 项）"},
    "core.liltoon.add_material_pack": {"EN": "Add the material pack or its folder", "ZH": "请补充材质包或对应文件夹"},
    "core.liltoon.add_texture_pack": {"EN": "Add the texture pack or its folder", "ZH": "请补充贴图包或对应文件夹"},
    "core.liltoon.no_sources": {"EN": "No Unity source added", "ZH": "还没有添加 Unity 素材"},
    "core.liltoon.add_source": {"EN": "Add Source", "ZH": "添加素材"},
    "core.liltoon.add_source_desc": {
        "EN": "Add a .unitypackage or an unpacked folder. Body and outfit packages can be added together",
        "ZH": "添加 .unitypackage 或已解包的文件夹。素体包与衣服包可一起添加"},
    "core.liltoon.remove_source_desc": {"EN": "Remove this source", "ZH": "移除此素材"},
    "core.liltoon.needs_pack": {"EN": "The game needs the lilToon shader pack and its light script",
                                "ZH": "游戏中需装 lilToon 着色器包与光向脚本"},
    "core.liltoon.get_pack": {"EN": "Download", "ZH": "下载"},
    "core.liltoon.done": {"EN": "{n} lilToon materials generated", "ZH": "已生成 {n} 个 lilToon 材质"},
    "core.liltoon.missing_fallback_image": {
        "EN": "Missing image files on fallback materials. Check Unity sources and reimport before baking. {names}",
        "ZH": "以下材质未配对到 lilToon 且引用的图片不存在，已停止烘焙。请检查 Unity 素材并重新导入。{names}"},
    "core.liltoon.fallback": {"EN": "{n} materials have no lilToon .mat and use the generic preset: {names}",
                              "ZH": "{n} 个材质没有对应的 lilToon .mat，已按通用预设生成：{names}"},
    "core.liltoon.ambiguous": {"EN": "{n} materials match several .mat files of that name (set a prefab): {names}",
                               "ZH": "{n} 个材质对应多个同名 .mat（请指定 prefab）：{names}"},
    "core.liltoon.unresolved": {"EN": "{n} texture references were not found in the sources",
                                "ZH": "{n} 处贴图引用在素材中找不到"},
    "core.liltoon.not_converted": {"EN": "Features the template lacks: {names}", "ZH": "模板没有的功能：{names}"},
    "core.liltoon.failed": {"EN": "lilToon conversion failed: {msg}", "ZH": "lilToon 转换失败：{msg}"},
    # ── Unity import (core/unity/import_ops.py) ──
    "core.unity.import_desc": {
        "EN": "Import the models the avatar prefab shows from the Unity sources, binary FBX with bone axes and leaf bones kept. Meshes hidden by default are removed and the prefab's shape key values are set",
        "ZH": "从 Unity 素材导入 avatar prefab 显示的模型（二进制 FBX，保留骨骼朝向与末端骨）。删除默认隐藏的网格，按 prefab 设置形态键的值"},
    "core.unity.need_sources": {"EN": "Add the Unity sources in the mod workspace first",
                                "ZH": "请先在 Mod 工作区添加 Unity 素材"},
    "core.unity.pick_prefab": {"EN": "Found {n} avatar prefabs, set the prefab in the mod workspace: {names}",
                               "ZH": "找到 {n} 个 avatar prefab，请在 Mod 工作区指定 prefab：{names}"},
    "core.unity.no_prefab": {"EN": "Prefab not found: {path}", "ZH": "找不到 prefab：{path}"},
    "core.unity.no_models": {"EN": "The prefab shows no model", "ZH": "该 prefab 没有显示任何模型"},
    "core.unity.fbx_failed": {"EN": "FBX import failed: {path}", "ZH": "FBX 导入失败：{path}"},
    "core.unity.ascii_fbx": {"EN": "ASCII FBX cannot be imported, re-export as binary: {names}",
                             "ZH": "ASCII FBX 无法导入，请另存为二进制：{names}"},
    "core.unity.ambiguous": {"EN": "Several FBX nodes share these names, default state not applied: {names}",
                             "ZH": "以下名称对应多个 FBX 节点，未应用默认状态：{names}"},
    "core.unity.multi_armature": {"EN": "{n} armatures imported. Merging them is not supported yet",
                                  "ZH": "导入了 {n} 个骨架，暂不支持合并"},
    "core.unity.constraints_shared": {
        "EN": "{n} constrained bones share their weight with the bones they follow: {names}",
        "ZH": "{n} 根受约束的骨骼已把权重分给所跟随的骨骼：{names}"},
    "core.unity.constraints_lost": {
        "EN": "Constraints on {n} bones cannot be converted. They follow their parent: {names}",
        "ZH": "{n} 根骨骼的约束无法转换，将跟随父骨：{names}"},
    "core.unity.cloth_lost": {
        "EN": "{n} Unity Cloth components are not converted. Set up physics for these parts by hand",
        "ZH": "{n} 个 Unity Cloth 布料不支持转换，请手动为这些部位设置物理"},
    "core.unity.note": {"EN": "Prefab: {msg}", "ZH": "Prefab：{msg}"},
    "core.unity.done": {"EN": "Imported {n} models from {prefab}, {keys} shape key values set",
                        "ZH": "已从 {prefab} 导入 {n} 个模型，设置了 {keys} 个形态键的值"},
    "core.unity.merged": {"EN": "Merged {name}: {merged} bones into the body's, {added} added",
                          "ZH": "已合并 {name}：{merged} 根骨并入身体骨骼，新增 {added} 根"},
    "core.unity.renamed": {"EN": "Bones renamed to avoid a clash: {names}", "ZH": "为避免重名而改名的骨骼：{names}"},
    "core.unity.avatar": {"EN": "Avatar", "ZH": "Avatar"},
    "core.unity.avatar_auto": {"EN": "Find automatically", "ZH": "自动查找"},
    "core.unity.pick_avatar_desc": {"EN": "Pick the avatar prefab among the sources' prefabs that carry a VRC Avatar Descriptor",
                                    "ZH": "从素材中带 VRC Avatar Descriptor 的 prefab 里选择 avatar prefab"},
    "core.unity.clear_avatar_desc": {"EN": "Find the avatar prefab automatically again", "ZH": "改回自动查找 avatar prefab"},
    "core.unity.outfits": {"EN": "Outfits", "ZH": "衣服"},
    "core.unity.add_outfit": {"EN": "Add Outfit", "ZH": "添加衣服"},
    "core.unity.add_outfit_desc": {
        "EN": "Add an outfit prefab (one with Modular Avatar Merge Armature) from the sources. It is imported with the avatar and its armature merged into the body's",
        "ZH": "从素材中添加衣服 prefab（带 Modular Avatar Merge Armature 的）。与 avatar 一起导入，骨架并入身体骨架"},
    "core.unity.remove_outfit_desc": {"EN": "Remove this outfit", "ZH": "移除此衣服"},
    "core.unity.unticked": {"EN": "Not ticked, not imported: {names}", "ZH": "未勾选，未导入：{names}"},
    "core.unity.meshes": {"EN": "Import Selected Meshes", "ZH": "导入选中的网格"},
    "core.unity.meshes_hint": {"EN": "Ticked: shown by default. Under an outfit, untick the avatar's own clothes",
                               "ZH": "默认显示的已勾选。穿衣服时取消勾选 avatar 自带的衣服"},
    "core.unity.meshes_empty": {"EN": "Refresh to list the avatar's and outfits' meshes (unlisted: the defaults)",
                                "ZH": "点刷新列出 avatar 与衣服的网格（不列出时按默认显示导入）"},
    "core.unity.list_meshes_desc": {"EN": "List every mesh of the avatar and the outfits, the ones shown by default ticked. Ticks already set are kept",
                                    "ZH": "列出 avatar 与衣服的全部网格，默认显示的已勾选。已设的勾选保留"},
    "core.unity.cull_chains": {"EN": "Remove Unweighted Bone Chains", "ZH": "剔除无权重骨骼链"},
    "core.unity.culled": {"EN": "Removed {chains} physics chains no mesh is weighted to ({bones} bones)",
                          "ZH": "已剔除 {chains} 条无权重的物理骨骼链（{bones} 根骨）"},
    "core.unity.cull_kept": {"EN": "Unweighted chains kept, a collider sits on them: {names}",
                             "ZH": "以下无权重骨骼链上有碰撞体，已保留：{names}"},
    "core.quick_make.source_kind": {"EN": "Source", "ZH": "来源类型"},
    "core.quick_make.kind_mmd": {"EN": "MMD", "ZH": "MMD"},
    "core.quick_make.kind_other": {"EN": "Other", "ZH": "其他"},
    "core.quick_make.kind_vrchat": {"EN": "VRChat", "ZH": "VRChat"},
    "core.unity.preview_done": {"EN": "Preview materials from the Unity materials: {n}",
                                "ZH": "已按 Unity 材质搭好 {n} 个预览材质"},
    "core.unity.preview_untextured": {"EN": "{n} materials have no main texture: {names}",
                                      "ZH": "{n} 个材质没有主贴图：{names}"},
    "core.unity.preview_unpaired": {"EN": "{n} materials match no Unity material (they keep the FBX look): {names}",
                                    "ZH": "{n} 个材质找不到对应的 Unity 材质（保持 FBX 原样）：{names}"},
    "core.unity_flow.model_only_desc": {
        "EN": "Convert the avatar or append new outfits. Save the PhysBone mapping for later",
        "ZH": "转换素体或追加新服装，保存 PhysBone 映射，暂不建链"},
    "core.unity_flow.physics_desc": {
        "EN": "Build pending chains and collisions without retuning existing ones",
        "ZH": "按已保存的映射补建物理链和碰撞体，保留已有参数"},
    "core.unity_flow.materials_desc": {
        "EN": "Generate materials and textures for pending meshes, keeping existing MDF materials",
        "ZH": "为待处理网格生成材质和贴图，保留已有 MDF 材质"},
    "core.unity_flow.model_ready": {"EN": "Model ready", "ZH": "模型已就绪"},
    "core.unity_flow.empty_uv": {"EN": "{name} had no UVs. Added zero UVs for RE export.",
                                 "ZH": "{name} 原本没有 UV，已为 RE 导出补上全零 UV。"},
    "core.unity_flow.model_first": {"EN": "Build the model for this selection first.",
                                    "ZH": "请先点击「制作模型」，导入当前选择的素体和服装。"},
    "core.unity_flow.no_basis": {"EN": "This file lacks the original body or conversion mapping. Cannot append safely.",
                                 "ZH": "此工程缺少原始素体或转换映射，无法安全追加。"},
    "core.unity_flow.empty_outfit": {"EN": "No distinct meshes selected for {path}",
                                    "ZH": "服装未勾选独立网格，无法追加：{path}"},
    "core.unity_flow.shared_fbx": {"EN": "This FBX is already bound to another instance. Append cancelled.",
                                   "ZH": "此 FBX 已绑定到已有实例，无法重复追加。"},
    "core.unity_flow.incomplete_outfit": {"EN": "Some outfit meshes could not be bound. Append cancelled.",
                                         "ZH": "部分服装网格未能绑定，已取消追加。"},
    "core.unity_flow.bone_conflict": {"EN": "Cannot safely attach the outfit at bone {name}.",
                                     "ZH": "骨骼 {name} 的绑定存在冲突，无法安全追加服装。"},
    "core.unity_flow.appended": {"EN": "Added {n} outfits ({meshes} meshes)",
                                 "ZH": "已追加 {n} 套服装，共 {meshes} 个网格"},
    "core.unity_flow.stages": {"EN": "Last completed steps: model / materials / physics",
                               "ZH": "已完成的步骤从左到右为模型、材质、物理"},
    "core.unity_flow.append_hint": {"EN": "Choose meshes for new outfits. Existing meshes are kept.",
                                     "ZH": "保留已制作的网格，勾选新服装后点击「制作模型」追加。"},
    "core.unity_flow.model_desc": {
        "EN": "Import the avatar from the Unity sources, T-pose and convert it, and build the chains and "
              "colliders from its PhysBones. Steps already done are skipped",
        "ZH": "从 Unity 素材导入模型，转 T-pose 并转换，再按 PhysBone 建物理链和碰撞体。已经做过的步骤会跳过"},
    "core.unity_flow.make_desc": {
        "EN": "Fill in the mod's details, then import, convert, build physics, generate materials and "
              "export with no further questions. Steps already done are skipped",
        "ZH": "填好 Mod 基础信息后，一次完成导入、转换、物理、材质生成和导出，中间不再询问。已经做过的步骤会跳过"},
    "core.unity_flow.make_title": {"EN": "Make Mod", "ZH": "直出 Mod"},
    "core.unity_flow.model_done": {"EN": "Model and physics ready: check the model, then generate the materials",
                                   "ZH": "模型和物理已就绪：检查模型无误后生成材质"},
    "core.unity_flow.make_done": {"EN": "Mod made", "ZH": "Mod 已导出"},
    "core.unity_flow.export_failed": {
        "EN": "{n} files failed to export, so the mod is incomplete (the reasons are in the system console)",
        "ZH": "{n} 个文件导出失败，Mod 不完整（原因见系统控制台）"},
    "core.unity_flow.stopped": {"EN": "Stopped at {stage}. {err}", "ZH": "停在「{stage}」这一步。{err}"},
    "core.unity_flow.no_armature": {"EN": "No imported armature found", "ZH": "找不到导入的骨架"},
    "core.unity_flow.multiple_sources": {
        "EN": "Several Unity rigs match. Select the source or its game skeleton and retry.",
        "ZH": "找到多具匹配的 Unity 骨架，请选中要使用的源骨架或目标骨架再重试。"},
    "core.unity_flow.different_prefab": {
        "EN": "The avatar or outfits differ from the import. Restore the original selection or import in a new scene.",
        "ZH": "本体或服装与导入记录不同。请恢复原来的选择，或在新场景中导入。"},
    "core.unity_flow.different_game": {
        "EN": "This rig belongs to {game}. Switch back or import in a new scene.",
        "ZH": "此骨架已用于 {game}。请切回对应游戏，或在新场景中导入。"},
    "core.unity_flow.bad_source": {"EN": "Invalid Unity source record", "ZH": "Unity 导入记录损坏"},
    "core.unity_flow.bone_limit": {
        "EN": "{game} mesh has {n} weighted bones (limit {limit}). Reduce the weighted bones or split the mesh "
              "before exporting. Material generation has not started.",
        "ZH": "{game} 网格有 {n} 根带权重骨骼，上限为 {limit}。请减少带权重骨骼或拆分部件后再导出。尚未生成材质。"},
    "core.unity_flow.ambiguous_physics": {
        "EN": "Cannot pick a unique {kind} for {arm}. Check collection bindings: {names}",
        "ZH": "无法为 {arm} 唯一确定 {kind}，请检查集合绑定：{names}"},
    "core.unity_flow.bad_pair": {"EN": "Check the link between the source and game skeletons.",
                                 "ZH": "源骨架与目标骨架配对不一致，请检查骨架。"},
    "core.unity_flow.graft_failed": {"EN": "Bone graft cancelled. Conversion stopped.",
                                     "ZH": "骨骼接枝已取消，转换已停止。"},
    "core.unity_flow.no_physics": {"EN": "No active PhysBones. Skipped physics.",
                                   "ZH": "没有启用的 PhysBone，已跳过物理步骤。"},
    "core.unity_flow.shape_keys_skipped": {"EN": "Shape keys not set up: {err}", "ZH": "未设置形态键：{err}"},
    "core.unity_flow.import": {"EN": "Import", "ZH": "导入"},
    "core.unity_flow.tpose": {"EN": "T-Pose", "ZH": "转 T-pose"},
    "core.unity_flow.convert": {"EN": "Convert", "ZH": "转换"},
    "core.unity_flow.chains": {"EN": "Physics", "ZH": "物理"},
    "core.unity_flow.split": {"EN": "Split Physics Bones", "ZH": "拆分物理骨"},
    "core.unity_flow.materials": {"EN": "Materials", "ZH": "材质"},
    "core.unity_flow.export": {"EN": "Export", "ZH": "导出"},
    "core.unity_flow.colliders": {"EN": "Colliders", "ZH": "碰撞体"},
    "core.unity_flow.prepare": {"EN": "Split by Material", "ZH": "按材质分离"},
    # ── core/mmd_flow.py ──────────────────────────────────────────────────
    "core.mmd_flow.pmx": {"EN": "PMX File", "ZH": "PMX 文件"},
    "core.mmd_flow.import_desc": {
        "EN": "Import the workspace's PMX with mmd_tools, physics included",
        "ZH": "用 mmd_tools 导入工作区里的 PMX，包含物理"},
    "core.mmd_flow.model_desc": {
        "EN": "Import the PMX (mmd_tools), merge materials that share a texture and split the mesh by material, "
              "T-pose, convert, then chains from the MMD physics and body colliders. Steps already done are skipped",
        "ZH": "导入 PMX（mmd_tools），合并用同一张贴图的材质并按材质分离网格，转 T-pose、转换，"
              "再按 MMD 物理建链并加身体碰撞体。已完成的步骤会跳过"},
    "core.mmd_flow.make_desc": {
        "EN": "Fill in the workspace, then import, convert, physics, materials, shape keys and export in one go",
        "ZH": "填好工作区后，一次完成导入、转换、物理、材质、形态键和导出"},
    "core.mmd_flow.no_mmd_tools": {
        "EN": "The MMD path needs the mmd_tools add-on enabled",
        "ZH": "MMD 路径需要启用 mmd_tools 插件"},
    "core.mmd_flow.need_pmx": {
        "EN": "Pick the PMX file in the workspace first", "ZH": "先在工作区里选择 PMX 文件"},
    "core.mmd_flow.pmx_missing": {
        "EN": "Not a PMX / PMD file: {path}", "ZH": "不是 PMX / PMD 文件：{path}"},
    "core.mmd_flow.no_armature": {
        "EN": "mmd_tools imported no armature", "ZH": "mmd_tools 没有导入骨架"},
    "core.mmd_flow.imported": {"EN": "Imported {name}", "ZH": "已导入 {name}"},
    "core.mmd_flow.prepared": {
        "EN": "{folded} materials merged into one sharing their texture; {n} meshes, one per material",
        "ZH": "{folded} 个材质并入了同贴图的材质；分成 {n} 个网格，每个一个材质"},
    "core.liltoon.sources_hint": {"EN": "Uses the Unity sources of the source section",
                                  "ZH": "使用「来源」一栏的 Unity 素材"},
}
