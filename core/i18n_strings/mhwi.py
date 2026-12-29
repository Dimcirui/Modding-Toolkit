"""
core/i18n_strings/mhwi.py — bilingual STRINGS table for games/mhwi/*.py.

Key naming convention: "mhwi.<module_name_without_.py>.<short_purpose>".
"""

STRINGS = {
    # ── MHWI_OT_EndfieldFaceRename ──────────────────────────────────────────
    "mhwi.operators.endfield_face_rename_desc": {
        "EN": "Batch-convert Endfield facial vertex group names to MHWorld format",
        "ZH": "将 Endfield 面部顶点组名称批量转换为 MHWorld 格式"},
    "mhwi.operators.endfield_face_rename_label": {
        "EN": "Endfield Face Rename", "ZH": "Endfield 面部改名"},
    "mhwi.operators.endfield_processed": {
        "EN": "Renamed / merged {n} vertex group(s)",
        "ZH": "已改名 / 合并 {n} 个顶点组"},
    "mhwi.operators.endfield_map_missing": {
        "EN": "assets/facial_maps/endfield_to_mhwi.json is missing or unreadable",
        "ZH": "读不到 assets/facial_maps/endfield_to_mhwi.json"},

    # ── games/mhwi/endfield_tex_ui.py ───────────────────────────────────────
    "mhwi.endfield_tex_ui.label": {
        "EN": "Endfield Materials",
        "ZH": "终末地材质处理"},
    "mhwi.endfield_tex_ui.desc": {
        "EN": "Turn an Endfield character's material folder into MHWorld textures and an MRL3 collection already filled in. Shadow colour, hair highlight and iris reflection are baked into the textures",
        "ZH": "把终末地角色的材质文件夹转成 MHWI 贴图，并生成填好的 MRL3 集合。影色、头发高光和虹膜反光会烘进贴图"},
    "mhwi.endfield_tex_ui.source_dir": {
        "EN": "Material Folder",
        "ZH": "材质文件夹"},
    "mhwi.endfield_tex_ui.output_dir": {
        "EN": "Output Folder",
        "ZH": "输出文件夹"},
    "mhwi.endfield_tex_ui.options": {
        "EN": "Options",
        "ZH": "选项"},
    "mhwi.endfield_tex_ui.prefix": {
        "EN": "File Name Prefix",
        "ZH": "文件名前缀"},
    "mhwi.endfield_tex_ui.shadow": {
        "EN": "Shadow Colour",
        "ZH": "影色强度"},
    "mhwi.endfield_tex_ui.hair_highlight": {
        "EN": "Hair Highlight",
        "ZH": "头发高光强度"},
    "mhwi.endfield_tex_ui.overwrite": {
        "EN": "Overwrite Existing Textures",
        "ZH": "覆盖已有贴图"},
    "mhwi.endfield_tex_ui.exists": {
        "EN": "{n} texture(s) already exist and will be kept",
        "ZH": "已有 {n} 张同名贴图，将保留不重做"},
    "mhwi.endfield_tex_ui.guessed": {
        "EN": "No material JSON: paired by file name, default parameters used",
        "ZH": "没有材质 JSON：按文件名配对，参数用默认值"},
    "mhwi.endfield_tex_ui.nothing_found": {
        "EN": "No Endfield textures found in this folder",
        "ZH": "这个文件夹里没有找到终末地贴图"},
    "mhwi.endfield_tex_ui.preset_only": {
        "EN": "(preset only, no texture)",
        "ZH": "（只用预设，无贴图）"},
    "mhwi.endfield_tex_ui.missing": {
        "EN": "Not in the folder, default used: {names}",
        "ZH": "文件夹里缺少，已用默认值：{names}"},
    "mhwi.endfield_tex_ui.skipped_missing": {
        "EN": "{n} material(s) skipped: base texture missing or JSON unreadable (names in the console)",
        "ZH": "{n} 个材质已跳过：缺底色贴图或 JSON 读不出（执行后控制台列出名称）"},
    "mhwi.endfield_tex_ui.skipped_other": {
        "EN": "{n} material(s) not handled (effects, fur)",
        "ZH": "{n} 个材质不处理（特效、毛皮）"},
    "mhwi.endfield_tex_ui.no_source": {
        "EN": "Pick a material folder first",
        "ZH": "请先选择材质文件夹"},
    "mhwi.endfield_tex_ui.bad_output": {
        "EN": "Pick an output folder inside nativePC, e.g. MyMod/nativePC/pl/my_name/chen",
        "ZH": "输出文件夹要选在 nativePC 里面，例如 我的Mod/nativePC/pl/作者名/chen"},
    "mhwi.endfield_tex_ui.nothing_selected": {
        "EN": "No materials to make",
        "ZH": "没有可生成的材质"},
    "mhwi.endfield_tex_ui.done": {
        "EN": "{n} texture(s) written, {kept} kept; {mats} material(s) in \"{col}\"",
        "ZH": "已写出 {n} 张贴图，保留 {kept} 张；{mats} 个材质在“{col}”中"},
    "mhwi.endfield_tex_ui.partial": {
        "EN": "{n} texture(s) written, materials in \"{col}\". Failed: {failed}. See the console",
        "ZH": "已写出 {n} 张贴图，材质在“{col}”中。失败：{failed}，详见控制台"},


    # ══════════════════════════════════════════════════════════════════════
    # games/mhwi/operators.py
    # ══════════════════════════════════════════════════════════════════════

    # ── MHWI_OT_AlignNonPhysics ─────────────────────────────────────────────
    "mhwi.operators.align_non_physics_desc": {
        "EN": "Align MHWI bones (skip physics IDs)",
        "ZH": "对齐 MHWI 骨骼（跳过物理骨）"},
    "mhwi.operators.select_two_armatures": {
        "EN": "Please select two armatures (source -> target)",
        "ZH": "请选择两个骨架 (源 -> 目标)"},
    "mhwi.operators.align_done": {
        "EN": "Aligned: {aligned}, skipped physics bones: {skip}",
        "ZH": "对齐: {aligned}, 跳过物理骨: {skip}"},

    # ── MHWI_OT_PreprocessModel ──────────────────────────────────────────────
    "mhwi.operators.preprocess_model_desc": {
        "EN": "Auto-detect MMD/VRChat -> pose correction -> import the MHWI reference body -> lift it so its "
              "soles stand on the ground -> arm-height scale and Y-offset calibration -> skeleton alignment "
              "-> lower both back together.\n"
              "The reference ends up reshaped to the model's proportions. Requires the MHW Model Editor add-on.",
        "ZH": "自动检测 MMD/VRChat → 姿态修正 → 导入猎人参考身体 → 把它抬到脚底着地 → 按手臂高度缩放、"
              "校准 Y 偏移 → 骨架对齐 → 两边一起放回原位。\n"
              "对齐后参考骨架会被吸附成这具模型的比例。需要 MHW Model Editor 插件。"},
    "mhwi.operators.no_mhwi_preset_detected": {
        "EN": "Could not auto-detect an MHWI bone preset; please manually select the target preset in the panel "
              "and retry",
        "ZH": "未能自动检测到猎人骨骼预设，请在面板中手动选择目标预设后重试"},

    # ── MHWI_OT_AutoCreateChains ─────────────────────────────────────────────
    "mhwi.operators.auto_create_chains_desc": {
        "EN": "In Pose Mode, automatically create CTC Chains from the chain_role property of "
              "physics bones.\n"
              "A CTC chain must be linear, so forks are split: a branch marked as the main-chain "
              "continuation (or picked by Graft) carries on through the fork, every other branch "
              "becomes its own chain. Only one level of branches is built; sub-branches tagged "
              "no_chain are left without a chain and reported.\n"
              "Requires the MHW Model Editor add-on.",
        "ZH": "在姿态模式下，根据物理骨骼的 chain_role 属性自动创建 CTC Chain。\n"
              "CTC 的一条链必须是线性的，所以分叉会被拆开：标为主链延伸（或移植时自动选定）的一支"
              "穿过分叉继续，其余分支各自另起一条链。只生成单层分支；标为 no_chain 的子分支"
              "不生成链，并会在结果里报告。\n"
              "需要 MHW Model Editor 插件。"},
    "mhwi.operators.auto_refresh_name": {
        "EN": "Create Directly (auto-refresh bone colors)", "ZH": "直接创建（自动刷新骨骼颜色）"},
    "mhwi.operators.ctc_collection_desc": {
        "EN": "Select the CTC Collection to write into", "ZH": "选择要写入的 CTC Collection"},
    "mhwi.operators.auto_create_collection_name": {
        "EN": "Auto-create Collection", "ZH": "自动创建集合"},
    "mhwi.operators.straighten_orientation_name": {
        "EN": "Bone Orientation Preprocessing", "ZH": "骨骼方向预处理"},
    "mhwi.operators.no_markers_warning": {
        "EN": "This armature has no markers yet!", "ZH": "当前骨架没有任何标记！"},
    "mhwi.operators.no_markers_hint": {
        "EN": "It's recommended to mark chains manually with the physics chain tools first.",
        "ZH": "建议先使用物理链工具手动标记后再使用此功能。"},
    "mhwi.operators.auto_create_ctc_failed": {
        "EN": "Failed to auto-create CTC Collection", "ZH": "自动创建 CTC Collection 失败"},
    "mhwi.operators.collection_not_found": {
        "EN": "Collection not found: {name}", "ZH": "找不到集合: {name}"},
    "mhwi.operators.ctc_toolpanel_missing": {
        "EN": "MHW CTC scene properties not found; please confirm MHW Model Editor is loaded correctly",
        "ZH": "未找到 MHW CTC 场景属性，请确认 MHW Model Editor 已正确加载"},
    "mhwi.operators.no_chain_heads": {
        "EN": "No chain head bones found (chain_role=head/branch_head); please refresh bone colors first",
        "ZH": "未找到链首骨骼（chain_role=head/branch_head），请先刷新骨骼颜色"},
    "mhwi.operators.chains_created": {
        "EN": "{n} chain(s) created", "ZH": "已创建 {n} 条链"},
    "mhwi.operators.chains_skipped_existing": {
        "EN": "{n} already existed, skipped", "ZH": "已存在跳过 {n} 条"},
    "mhwi.operators.chains_failed": {
        "EN": "{n} failed to create: {names}", "ZH": "创建失败 {n} 条: {names}"},
    "mhwi.operators.chains_too_short": {
        "EN": "{n} too short (a chain needs at least 2 bones): {names}",
        "ZH": "太短跳过 {n} 条（一条链至少 2 根骨）: {names}"},
    "mhwi.operators.chains_no_chain": {
        "EN": "{n} sub-branch(es) got no chain (bones and weights kept, physics-free): {names}",
        "ZH": "{n} 处子分支不生成链（骨骼与权重保留，无物理）: {names}"},
    "mhwi.operators.list_sep": {"EN": ", ", "ZH": "，"},

    # ── MHWI_OT_SplitPhysicsBones ────────────────────────────────────────────
    "mhwi.operators.split_physics_bones_desc": {
        "EN": "Number each part separately from 150, skipping reserved IDs. The maximum CTC ID is 511. "
              "Preserve valid numbers when editing an existing part. Unlock for more than 50 active IDs on normal ARM/WST/LEG.",
        "ZH": "新分件各自从 150 开始，避开保留号，CTC 编号最高 511。已有部位手动增量处理时保留有效编号。"
              "普通手臂、腰、腿各能用 50 个有效物理号，更多需要部位解锁。"},
    "mhwi.operators.target_body": {"EN": "Body", "ZH": "body"},
    "mhwi.operators.target_body_desc": {
        "EN": "Start at 150 for each part, using 300–511 after 199. Split if over 255 bones.",
        "ZH": "每部位从 150 开始，非末端编号用完 199 后从 300 继续。总骨数超过 255 时拆分。"},
    "mhwi.operators.target_part": {"EN": "Other part (arm / wst / leg)", "ZH": "其他部位（arm / wst / leg）"},
    "mhwi.operators.target_part_desc": {
        "EN": "Active IDs 150–199 (50 bones), tips prefer 300 and above",
        "ZH": "普通小部位非末端可用 150–199（50 根），末端优先从 300 起"},
    "mhwi.operators.processed_header": {
        "EN": "Already processed ({state}), but renumbering by its current IDs does not fit:",
        "ZH": "这副骨架已处理过（{state}），但按现有编号直接重命名装不下："},
    "mhwi.operators.outcome_rename": {
        "EN": "Fits: renamed by {rule} rules, no split",
        "ZH": "装得下：按{rule}规则直接重命名，不拆分"},
    "mhwi.operators.outcome_split": {
        "EN": "Over 255 bones in total: split into parts, then rename",
        "ZH": "总骨数超过 255：拆分到多个部位后重命名"},
    "mhwi.operators.overflow_resplit": {
        "EN": "This already-processed armature is split as a whole set: it becomes body",
        "ZH": "这副已处理过的骨架会被当作整套拆分：它自己变成 body"},
    "mhwi.operators.outcome_block": {
        "EN": "Does not fit a range-limited part:", "ZH": "做成有范围限制的部位装不下："},
    "mhwi.operators.block_option_body": {
        "EN": "- make it body instead (it can be split there)", "ZH": "· 改为做成 body（那边可以拆分）"},
    "mhwi.operators.block_option_plugin": {
        "EN": "- or use the \"Remove Physics Limit\" plugin (tick it above)", "ZH": "· 或者使用「解除物理上限」插件（勾选上方选项）"},
    "mhwi.operators.block_option_simplify": {
        "EN": "- or simplify the physics bones yourself", "ZH": "· 或者自行简化物理骨"},
    "mhwi.operators.block_noop": {
        "EN": "OK does nothing in this state -- change the choice above or cancel",
        "ZH": "这种情况下点确定不会执行任何操作，请调整上方选项或取消"},
    "mhwi.operators.renumber_only": {
        "EN": "{name}: renamed by {rule} rules without splitting ({changed} renamed, {kept} kept, {fail} failed)",
        "ZH": "{name}：按{rule}规则重命名，未拆分（改名 {changed} 根，保留 {kept} 根，失败 {fail} 根）"},
    "mhwi.operators.renumber_many_done": {
        "EN": "Renumbered {n} armature(s): {changed} renamed, {kept} kept, {fail} failed",
        "ZH": "重新编号 {n} 副骨架：改名 {changed} 根，保留 {kept} 根，失败 {fail} 根"},
    "mhwi.operators.renumber_need_split": {
        "EN": "Not touched, these need splitting -- select each on its own: {names}",
        "ZH": "以下骨架需要拆分，未处理，请逐个单独选中：{names}"},
    "mhwi.operators.rule_body": {"EN": "no-range-limit", "ZH": "无范围限制"},
    "mhwi.operators.rule_extended": {"EN": "extended bones", "ZH": "扩骨"},
    "mhwi.operators.rule_slot": {"EN": "range-limited", "ZH": "有范围限制"},
    "mhwi.operators.state_partial": {"EN": "partly renamed", "ZH": "部分已重命名"},
    "mhwi.operators.state_normalized": {"EN": "fully renamed", "ZH": "已全部重命名"},
    "mhwi.operators.overflow_physics": {"EN": "Physics bones {n}/{cap}", "ZH": "物理骨 {n}/{cap}"},
    "mhwi.operators.overflow_tail": {"EN": "Tail bones {n}/{cap}", "ZH": "末端骨 {n}/{cap}"},
    "mhwi.operators.overflow_total": {"EN": "Total bones {n}/{cap}", "ZH": "总骨数 {n}/{cap}"},
    "mhwi.operators.region_head": {"EN": "Head", "ZH": "头部"},
    "mhwi.operators.region_upper": {"EN": "Upper Body", "ZH": "上半身"},
    "mhwi.operators.region_lower": {"EN": "Lower Body", "ZH": "下半身"},
    "mhwi.operators.col_region": {"EN": "Region", "ZH": "区域"},
    "mhwi.operators.col_bone_count": {"EN": "Physics Bones", "ZH": "物理骨数"},
    "mhwi.operators.col_target_slot": {"EN": "Target Slot", "ZH": "目标部位"},
    "mhwi.operators.cannot_load_world_preset": {
        "EN": "Cannot load the Monster Hunter World preset", "ZH": "无法加载怪猎世界预设"},
    "mhwi.operators.no_physics_bones_found": {
        "EN": "No physics bones found to process", "ZH": "未找到需要处理的物理骨骼"},
    "mhwi.operators.confirm_region_targets": {
        "EN": "Please confirm the target slot for each region:", "ZH": "请确认各区域的目标部位："},
    "mhwi.operators.rename_done": {
        "EN": "Rename complete: {success} succeeded, {fail} failed",
        "ZH": "重命名完成：成功 {success} 根，失败 {fail} 根"},
    "mhwi.operators.split_overflow": {
        "EN": "{n} bone(s) fit in no part (largest: {names}); open Rename Physics Bones for the options",
        "ZH": "还有 {n} 根骨放不下（最大的几组：{names}）；可选的办法见「重命名物理骨」的弹窗"},
    "mhwi.operators.split_spare_note": {
        "EN": "What does not fit its region's part goes to {slot}, then to any part with room",
        "ZH": "放不进本区域部位的先进 {slot}，再进任何还有空的部位"},
    "mhwi.operators.split_auto_pack": {
        "EN": "Without the plugin, groups are packed by size: arm / wst / leg first, the rest into body",
        "ZH": "未装插件：按大小自动装箱，arm / wst / leg 优先，放不下的进 body"},
    "mhwi.operators.split_mesh_summary": {
        "EN": "Meshes: {moved} moved whole, {split} split by face; {verts} vertex(es) had another part's physics weight moved to its anchor bone",
        "ZH": "网格：整块移走 {moved} 个，按面拆开 {split} 个；{verts} 个顶点上别的部位的物理权重改挂到锚点骨"},
    "mhwi.operators.split_no_mod3": {
        "EN": "The armature is not inside a .mod3 collection; each new part was put in a plain collection — move it into its own .mod3 collection before exporting",
        "ZH": "骨架不在 .mod3 集合里，新部位放进了普通集合；导出前请各自放进单独的 .mod3 集合"},
    "mhwi.operators.split_done": {
        "EN": "Split complete: {n} armature(s) generated ({names})",
        "ZH": "拆分完成：已生成 {n} 个骨架（{names}）"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhwi/batch_import.py
    # ══════════════════════════════════════════════════════════════════════

    "mhwi.batch_import.part_arm":  {"EN": "Arms", "ZH": "手臂"},
    "mhwi.batch_import.part_leg":  {"EN": "Legs", "ZH": "腿部"},
    "mhwi.batch_import.part_body": {"EN": "Chest", "ZH": "身体"},
    "mhwi.batch_import.part_helm": {"EN": "Head", "ZH": "头盔"},
    "mhwi.batch_import.part_wst":  {"EN": "Waist", "ZH": "腰部"},
    "mhwi.batch_import.gender_f":  {"EN": "Female", "ZH": "女"},
    "mhwi.batch_import.gender_m":  {"EN": "Male", "ZH": "男"},

    "mhwi.batch_import.scan_desc": {
        "EN": "Scan the current Mod Root folder and list importable equipment files",
        "ZH": "扫描当前 Mod Root 目录，列出可导入的装备文件"},
    "mhwi.batch_import.set_mod_root_first": {
        "EN": "Please set the Mod Root folder first (the parent folder of nativePC)",
        "ZH": "请先设置 Mod Root 目录（nativePC 的上级文件夹）"},
    "mhwi.batch_import.no_files_found": {
        "EN": "No importable equipment files found; please confirm the folder structure is correct",
        "ZH": "未找到任何可导入的装备文件，请确认目录结构正确"},
    "mhwi.batch_import.scan_done": {
        "EN": "Scan complete, found {n} file(s)", "ZH": "解析完成，找到 {n} 个文件"},
    "mhwi.batch_import.toggle_group_desc": {
        "EN": "Expand/collapse one equipment set", "ZH": "展开/折叠一套装备"},
    "mhwi.batch_import.select_group_desc": {
        "EN": "Batch select/deselect all files in one equipment set", "ZH": "批量选中/取消选中一套装备的所有文件"},
    "mhwi.batch_import.select_all_desc": {
        "EN": "Select/deselect all pending import files", "ZH": "全选/全不选所有待导入文件"},
    "mhwi.batch_import.batch_import_desc": {
        "EN": "MHWI equipment batch import", "ZH": "MHWI 装备批量导入"},
    "mhwi.batch_import.model_editor_missing": {
        "EN": "MHW Model Editor is not installed", "ZH": "MHW Model Editor 未安装"},
    "mhwi.batch_import.no_items_selected": {
        "EN": "No items selected", "ZH": "没有选中任何项目"},
    "mhwi.batch_import.import_done_with_fail": {
        "EN": "Done: imported {ok}, failed {fail}", "ZH": "完成: 导入 {ok}, 失败 {fail}"},
    "mhwi.batch_import.import_done": {
        "EN": "Done: imported {ok} file(s)", "ZH": "完成: 导入 {ok} 个文件"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhwi/batch_import_ui.py
    # ══════════════════════════════════════════════════════════════════════

    "mhwi.batch_import_ui.dialog_desc": {
        "EN": "MHWI equipment batch import dialog", "ZH": "MHWI 装备批量导入对话框"},
    "mhwi.batch_import_ui.not_set": {"EN": "Not set", "ZH": "未设置"},
    "mhwi.batch_import_ui.scan_btn": {"EN": "Scan", "ZH": "解析"},
    "mhwi.batch_import_ui.click_scan_hint": {
        "EN": "Click \"Scan\" to scan for equipment files", "ZH": "点击「解析」扫描装备文件"},
    "mhwi.batch_import_ui.set_mod_root_hint": {
        "EN": "Please set Mod Root first", "ZH": "请先设置 Mod Root"},
    "mhwi.batch_import_ui.deselect_all": {"EN": "Deselect All", "ZH": "全不选"},
    "mhwi.batch_import_ui.selected_count": {
        "EN": "{enabled} / {total} selected", "ZH": "{enabled} / {total} 已选"},
    "mhwi.batch_import_ui.main_model": {"EN": "Main Model", "ZH": "主模型"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhwi/weapon_data.py
    # ══════════════════════════════════════════════════════════════════════
    # (weapon type display names in WEAPON_TYPES are static English fallbacks
    # since that list is a module-level constant evaluated once at import time,
    # before the addon's language preference is loaded; only the secondary-part
    # labels below are re-looked-up dynamically via get_weapon_parts())

    "mhwi.weapon_data.type_two":  {"EN": "Greatsword",     "ZH": "大剑"},
    "mhwi.weapon_data.type_one":  {"EN": "Sword & Shield", "ZH": "片手剑"},
    "mhwi.weapon_data.type_sou":  {"EN": "Dual Blades",    "ZH": "双剑"},
    "mhwi.weapon_data.type_swo":  {"EN": "Long Sword",     "ZH": "太刀"},
    "mhwi.weapon_data.type_ham":  {"EN": "Hammer",         "ZH": "大锤"},
    "mhwi.weapon_data.type_hue":  {"EN": "Hunting Horn",   "ZH": "狩猎笛"},
    "mhwi.weapon_data.type_lan":  {"EN": "Lance",          "ZH": "长枪"},
    "mhwi.weapon_data.type_gun":  {"EN": "Gunlance",       "ZH": "铳枪"},
    "mhwi.weapon_data.type_saxe": {"EN": "Switch Axe",     "ZH": "斩斧"},
    "mhwi.weapon_data.type_caxe": {"EN": "Charge Blade",   "ZH": "盾斧"},
    "mhwi.weapon_data.type_rod":  {"EN": "Insect Glaive",  "ZH": "操虫棍"},
    "mhwi.weapon_data.type_bow":  {"EN": "Bow",            "ZH": "弓"},
    "mhwi.weapon_data.type_hbg":  {"EN": "Heavy Bowgun",   "ZH": "重弩炮"},
    "mhwi.weapon_data.type_lbg":  {"EN": "Light Bowgun",   "ZH": "轻弩炮"},

    "mhwi.weapon_data.part_main":   {"EN": "Main Model", "ZH": "主模型"},
    "mhwi.weapon_data.part_sld":    {"EN": "Shield", "ZH": "盾"},
    "mhwi.weapon_data.part_saya":   {"EN": "Sheath", "ZH": "刀鞘"},
    "mhwi.weapon_data.part_sou_r":  {"EN": "Right Blade", "ZH": "右手剑"},
    "mhwi.weapon_data.part_saya_r": {"EN": "Right Sheath", "ZH": "右手鞘"},
    "mhwi.weapon_data.no_weapon_sets": {"EN": "No weapon preset groups", "ZH": "无武器预设组"},
    "mhwi.weapon_data.no_weapons":     {"EN": "No weapons", "ZH": "无武器"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhwi/batch_export.py
    # ══════════════════════════════════════════════════════════════════════

    "mhwi.batch_export.no_armor_sets": {"EN": "No armor preset packs", "ZH": "无装备包"},
    "mhwi.batch_export.batch_export_desc": {"EN": "MHWI equipment batch export", "ZH": "MHWI 装备批量导出"},
    "mhwi.batch_export.select_weapon_first": {"EN": "Please select a weapon first", "ZH": "请先选择一件武器"},
    "mhwi.batch_export.weapon_not_found": {
        "EN": "Not found in weapon preset group: {id}", "ZH": "武器预设组中未找到: {id}"},
    "mhwi.batch_export.armor_not_found": {
        "EN": "Not found in armor pack: {id}", "ZH": "装备包中未找到: {id}"},
    "mhwi.batch_export.set_natives_root_desc": {
        "EN": "Select the MHWI Mod root folder (the parent folder of nativePC)",
        "ZH": "选择 MHWI Mod 根目录（nativePC 的上级文件夹）"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhwi/batch_export_ui.py
    # ══════════════════════════════════════════════════════════════════════

    "mhwi.batch_export_ui.no_matching_collections": {"EN": "No matching collections", "ZH": "无匹配集合"},
    "mhwi.batch_export_ui.toggle_blank_desc": {
        "EN": "Toggle whether this part uses a blank model", "ZH": "切换该部位是否使用空模"},
    "mhwi.batch_export_ui.toggle_ccl_desc": {
        "EN": "Toggle whether this part's CTC also exports CCL", "ZH": "切换该部位 CTC 是否顺带导出 CCL"},
    "mhwi.batch_export_ui.pick_armor_desc": {
        "EN": "Search and select an armor set (avoids overflowing the screen when there are too many)",
        "ZH": "搜索并选择装备（避免装备过多时下拉表溢出屏幕）"},
    "mhwi.batch_export_ui.pick_weapon_desc": {
        "EN": "Search and select a weapon (avoids overflowing the screen when there are too many)",
        "ZH": "搜索并选择武器（避免武器过多时下拉表溢出屏幕）"},
    "mhwi.batch_export_ui.dialog_desc": {
        "EN": "MHWI equipment batch export dialog", "ZH": "MHWI 装备批量导出对话框"},
    "mhwi.batch_export_ui.watermark_toggle_desc": {
        "EN": "Anti-reselling: adds a watermark effect that is almost only visible when changing equipment",
        "ZH": "防倒狗用，添加一个几乎只在换装时可见的水印"},
    "mhwi.batch_export_ui.watermark_dialog_body": {
        "EN": "This feature is intended only for freely distributed mods.\n"
              "When enabled, wearing this outfit will display:\n"
              "\"This is a free mod — refuse resellers, beware scams!\"\n"
              "If your mod has no free distribution channel,\n"
              "it's best not to use this feature!",
        "ZH": "此功能仅为免费公开MOD使用，\n"
              "选中后会在穿着此套服装时显示：\n"
              "「此为免费MOD，拒绝倒狗 谨防受骗！」\n"
              "如果你的mod不设任何免费获取渠道，\n"
              "最好不要使用此功能！"},
    "mhwi.batch_export_ui.preset_group": {"EN": "Preset Group", "ZH": "预设组"},
    "mhwi.batch_export_ui.weapon_type": {"EN": "Weapon Type", "ZH": "武器类型"},
    "mhwi.batch_export_ui.select_armor_hint": {
        "EN": "Please select an armor set to configure bindings", "ZH": "请选择装备以配置绑定"},
    "mhwi.batch_export_ui.armor_not_in_pack": {
        "EN": "This armor was not found in the pack", "ZH": "装备包中未找到该装备"},
    "mhwi.batch_export_ui.pick_weapon_placeholder": {"EN": "Select weapon...", "ZH": "选择武器..."},
    "mhwi.batch_export_ui.select_weapon_hint": {
        "EN": "Please select a weapon to configure bindings", "ZH": "请选择武器以配置绑定"},
    "mhwi.batch_export_ui.patch_model_warning": {
        "EN": "This weapon has a patch model — replacing it is not recommended!",
        "ZH": "该武器拥有贴片模型，不建议替换！"},
    "mhwi.batch_export_ui.blank_model": {"EN": "Blank", "ZH": "空模"},
    "mhwi.batch_export_ui.blank_model_evhl": {"EN": "Blank+evhl", "ZH": "空模+evhl"},
    "mhwi.batch_export_ui.physics_not_supported": {"EN": "Physics Not Supported", "ZH": "不支持物理"},
    "mhwi.batch_export_ui.standalone_face": {"EN": "Standalone Face", "ZH": "独立头部"},
    "mhwi.batch_export_ui.face_label": {"EN": "Face", "ZH": "头部"},
    "mhwi.batch_export_ui.standalone_hair": {"EN": "Standalone Hair", "ZH": "独立头发"},
    "mhwi.batch_export_ui.hair_label": {"EN": "Hair", "ZH": "头发"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhwi/mrl3_generator.py
    # ══════════════════════════════════════════════════════════════════════

    "mhwi.mrl3_generator.refresh_desc": {"EN": "Refresh the material list", "ZH": "刷新材质列表"},
    "mhwi.mrl3_generator.process_desc": {
        "EN": "Generate MRL3 + textures from Blender materials", "ZH": "从 Blender 材质生成 MRL3 + 贴图"},
    "mhwi.mrl3_generator.set_mod_root_first": {"EN": "Please set the Mod Root folder first", "ZH": "请先设置 Mod Root 目录"},
    "mhwi.mrl3_generator.select_mod3_collection_first": {
        "EN": "Please select a MOD3 collection first", "ZH": "请先选择 MOD3 集合"},
    "mhwi.mrl3_generator.fill_base_path": {
        "EN": "Please fill in the Base Path (texture directory under nativePC/)",
        "ZH": "请填写 Base Path（nativePC/ 下的贴图目录）"},
    "mhwi.mrl3_generator.click_refresh_first": {
        "EN": "Please click Refresh to load materials first", "ZH": "请先点击 Refresh 加载材质"},
    "mhwi.mrl3_generator.cannot_load_tex_convert": {
        "EN": "Cannot load the MHW Model Editor texture conversion function; "
              "please confirm it's installed and enabled",
        "ZH": "无法加载 MHW Model Editor 贴图转换函数，请确认已安装并启用"},
    "mhwi.mrl3_generator.cannot_load_tex_utils": {
        "EN": "Cannot load the RE Mesh Editor texture tools; please confirm it's installed and enabled",
        "ZH": "无法加载 RE Mesh Editor 贴图工具，请确认已安装并启用"},
    "mhwi.mrl3_generator.process_done_with_fail": {
        "EN": "Done: {success} succeeded, {fail} failed", "ZH": "完成: 成功 {success}, 失败 {fail}"},
    "mhwi.mrl3_generator.process_done": {
        "EN": "Done: successfully generated MRL3 + textures for {n} material(s)",
        "ZH": "完成: 成功生成 {n} 个材质的 MRL3 + 贴图"},
    "mhwi.mrl3_generator.select_same_material_desc": {
        "EN": "Select all mesh objects in the MOD3 collection using the current material (stage 2: smart filter)",
        "ZH": "选中 MOD3 集合中所有使用当前材质的网格物体（阶段二：智能筛选）"},
    "mhwi.mrl3_generator.selected_matching_meshes": {
        "EN": "Selected {n} mesh(es) using '{name}' (including self, {total} total)",
        "ZH": "已选中 {n} 个使用 '{name}' 的网格（含自身共 {total} 个）"},

    "mhwi.mrl3_generator.use_toon_name": {"EN": "Toon Shading", "ZH": "使用三渲二"},
    "mhwi.mrl3_generator.skip_textures_name": {"EN": "Materials Only", "ZH": "仅生成材质"},
    "mhwi.mrl3_generator.ao_strength_name": {
        "EN": "AO Strength", "ZH": "AO 强度"},
    "mhwi.mrl3_generator.hide_snow_overlay_name": {
        "EN": "Hide Snow Overlay (fixes black legs in snow)", "ZH": "隐藏覆雪效果（解决雪地腿部发黑）"},
    "mhwi.mrl3_generator.flip_normal_g_name": {"EN": "Normal Map OpenGL -> DirectX", "ZH": "法线 OpenGL → DirectX"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhwi/mrl3_generator_ui.py
    # ══════════════════════════════════════════════════════════════════════

    "mhwi.mrl3_generator_ui.dialog_desc": {
        "EN": "MRL3 Generator - create MRL3 + textures from Blender mesh materials. "
              "Requires an existing MOD3 collection with a Principled BSDF wired up in the material",
        "ZH": "MRL3 Generator — 从 Blender 网格材质创建 MRL3 + 贴图。需要有现成的 MOD3 集合，并在材质里连好 Principled BSDF"},
    "mhwi.mrl3_generator_ui.auto_prefix": {"EN": "Auto", "ZH": "自动"},
    "mhwi.mrl3_generator_ui.preset_dir_not_found": {
        "EN": "MHW Model Editor MaterialPresets folder not found", "ZH": "未找到 MHW Model Editor MaterialPresets 目录"},
    "mhwi.mrl3_generator_ui.select_mod3_then_refresh": {
        "EN": "Select a MOD3 collection, then click Refresh", "ZH": "选择 MOD3 集合后点击刷新"},
    "mhwi.mrl3_generator_ui.node_tree_analysis": {
        "EN": "Node Tree Analysis (texture source strategy)", "ZH": "节点树分析 (贴图来源策略)"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhwi/mrl3_tex_processor.py
    # ══════════════════════════════════════════════════════════════════════

    "mhwi.mrl3_tex_processor.select_mrl3_collection_first": {
        "EN": "Please select an MRL3 collection first", "ZH": "请先选择 MRL3 集合"},
    "mhwi.mrl3_tex_processor.materials_loaded": {
        "EN": "Loaded {n} material(s)", "ZH": "已加载 {n} 个材质"},
    "mhwi.mrl3_tex_processor.process_desc": {
        "EN": "Compose PBR texture channels, convert DDS to TEX, and update MRL3 binding paths",
        "ZH": "合成 PBR 贴图通道、转换 DDS→TEX 并更新 MRL3 绑定路径"},
    "mhwi.mrl3_tex_processor.process_done_with_fail": {
        "EN": "Done: generated {n}, failed {fail}, skipped {skip}",
        "ZH": "完成: 生成 {n}, 失败 {fail}, 跳过 {skip}"},
    "mhwi.mrl3_tex_processor.process_done": {
        "EN": "Done: generated {n}, skipped {skip}", "ZH": "完成: 生成 {n}, 跳过 {skip}"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhwi/mrl3_tex_processor_ui.py
    # ══════════════════════════════════════════════════════════════════════

    "mhwi.mrl3_tex_processor_ui.dialog_desc": {
        "EN": "MHWI MRL3 + Tex Processor", "ZH": "MHWI MRL3 + Tex 处理器"},
    "mhwi.mrl3_tex_processor_ui.mrl3_collection_label": {"EN": "MRL3 Collection", "ZH": "MRL3 集合"},
    "mhwi.mrl3_tex_processor_ui.base_path_example": {
        "EN": "e.g. pl/f_equip/pl042_0500/helm/tex", "ZH": "例：pl/f_equip/pl042_0500/helm/tex"},
    "mhwi.mrl3_tex_processor_ui.select_mrl3_then_refresh": {
        "EN": "Select an MRL3 collection and click Refresh", "ZH": "选择 MRL3 集合并点击 Refresh"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhwi/shader_defs.py — packed shader sockets
    #
    # These become node group socket descriptions (tooltips), which are baked
    # into the datablock when the group is first built. Switching language
    # therefore does not retranslate an already-built group; it only affects
    # groups created afterwards.
    # ══════════════════════════════════════════════════════════════════════

    "mhwi.shader_defs.albedo": {
        "EN": "AlbedoMap — RGB base colour, A alpha",
        "ZH": "AlbedoMap — RGB 基础色, A 透明度"},
    "mhwi.shader_defs.normal": {
        "EN": "NormalMap — RG tangent normal (B unused, BC5)",
        "ZH": "NormalMap — RG 切线法线 (B 未使用, BC5)"},
    "mhwi.shader_defs.rmt": {
        "EN": "RMTMap — R roughness, G metallic, B translucency",
        "ZH": "RMTMap — R 粗糙度, G 金属度, B 透光"},
    "mhwi.shader_defs.colormask": {
        "EN": "ColorMaskMap — colour-change mask. Carried for export; not previewed",
        "ZH": "ColorMaskMap — 换色遮罩。仅用于导出, 不参与预览"},
    "mhwi.shader_defs.fx": {
        "EN": "FxMap — carried for export; not previewed",
        "ZH": "FxMap — 仅用于导出, 不参与预览"},
    "mhwi.shader_defs.furvelocity": {
        "EN": "FurVelocityMap — carried for export; not previewed",
        "ZH": "FurVelocityMap — 仅用于导出, 不参与预览"},

    "mhwi.shader_defs.pbr_base_color": {
        "EN": "Base colour. Multiplied with AlbedoMap",
        "ZH": "基础色。与 AlbedoMap 相乘"},
    "mhwi.shader_defs.pbr_alpha": {
        "EN": "Alpha. Multiplied with AlbedoMap's alpha",
        "ZH": "透明度。与 AlbedoMap 的 Alpha 相乘"},
    "mhwi.shader_defs.pbr_roughness": {
        "EN": "Roughness. Multiplied with RMTMap.R, as MRL3 does with fRoughness",
        "ZH": "粗糙度。与 RMTMap.R 相乘 (与 MRL3 的 fRoughness 一致)"},
    "mhwi.shader_defs.pbr_metallic": {
        "EN": "Metallic. Added to RMTMap.G",
        "ZH": "金属度。与 RMTMap.G 相加"},
    "mhwi.shader_defs.pbr_ao": {
        "EN": "Ambient occlusion, multiplied into base colour. MHWI has no AO slot, "
              "so this gets baked into AlbedoMap on export instead of its own texture",
        "ZH": "环境光遮蔽，正片叠底到基础色上。MHWI 没有独立的 AO 槽位，导出时会直接烤进 AlbedoMap，而不是单独出图"},
    "mhwi.shader_defs.pbr_emission": {
        "EN": "Emission colour. Added to EmissiveMap",
        "ZH": "自发光颜色。与 EmissiveMap 相加"},
    "mhwi.shader_defs.pbr_normal": {
        "EN": "Normal map texture — plug the image in directly, no Normal Map "
              "node needed. Its deviation from flat is added to NormalMap's",
        "ZH": "法线贴图 —— 直接连图片即可，不需要 Normal Map 节点。"
              "其相对平面的偏移量与 NormalMap 相加"},

    # ── MHWI_OT_SetMeshDisplayCondition ──────────────────────────────────
    "mhwi.operators.btn_set_display_condition": {"EN": "Set Mesh Display Condition", "ZH": "设置网格显示条件"},
    "mhwi.operators.set_display_condition_desc": {
        "EN": "Set when the selected meshes are visible in game. mod3 encodes this in the Group_<N> part of the object name, so this is a rename. Meshes not already in mod3 naming format are renamed first",
        "ZH": "设置选中网格在游戏里的显示时机。mod3 把它编码在物体名的 Group_<N> 里，所以本质是改名。名字不符合 mod3 格式的网格会先被重命名"},
    "mhwi.operators.disp_field_preset":   {"EN": "Preset",   "ZH": "预设"},
    "mhwi.operators.disp_field_group_id": {"EN": "Group ID", "ZH": "Group ID"},
    "mhwi.operators.disp_cond_0":  {"EN": "0 - Always visible",                      "ZH": "0 - 始终显示"},
    "mhwi.operators.disp_cond_1":  {"EN": "1 - Weapon drawn (weapons only)",         "ZH": "1 - 持刀显示（仅武器）"},
    "mhwi.operators.disp_cond_2":  {"EN": "2 - Weapon sheathed (weapons only)",      "ZH": "2 - 收刀显示（仅武器）"},
    "mhwi.operators.disp_cond_30": {"EN": "30 - Sheathed (needs transform plugin)",  "ZH": "30 - 收刀显示（需要变身插件）"},
    "mhwi.operators.disp_cond_31": {"EN": "31 - Drawn (needs transform plugin)",     "ZH": "31 - 拔刀显示（需要变身插件）"},
    "mhwi.operators.disp_cond_32": {"EN": "32 - Glaive no light / Long Sword no aura (needs transform plugin)",
                                     "ZH": "32 - 虫棍无灯 / 太刀无刃显示（需要变身插件）"},
    "mhwi.operators.disp_cond_33": {"EN": "33 - Glaive 1 light / Long Sword white (needs transform plugin)",
                                     "ZH": "33 - 虫棍一灯 / 太刀白刃显示（需要变身插件）"},
    "mhwi.operators.disp_cond_34": {"EN": "34 - Glaive 2 lights / Long Sword yellow (needs transform plugin)",
                                     "ZH": "34 - 虫棍二灯 / 太刀黄刃显示（需要变身插件）"},
    "mhwi.operators.disp_cond_35": {"EN": "35 - Glaive 3 lights / Long Sword red (needs transform plugin)",
                                     "ZH": "35 - 虫棍三灯 / 太刀红刃显示（需要变身插件）"},
    "mhwi.operators.disp_cond_custom": {"EN": "Other - enter an ID manually", "ZH": "其他 - 手动填写 ID"},
    "mhwi.operators.disp_no_mesh": {"EN": "No mesh objects selected", "ZH": "没有选中任何网格物体"},
    "mhwi.operators.disp_done": {"EN": "Set display condition {gid} on {n} mesh(es)",
                                  "ZH": "已将 {n} 个网格的显示条件设为 {gid}"},
    "mhwi.operators.disp_renamed_suffix": {"EN": "; {n} renamed to mod3 format first",
                                            "ZH": "；其中 {n} 个先重命名为 mod3 格式"},
    "mhwi.operators.add_facial_bones_desc": {
        "EN": "Graft the facial bones from the native character skeleton onto the current skeleton",
        "ZH": "将原生角色骨架的表情骨骼移植到当前骨架"},
    "mhwi.operators.facial_bones_warning": {
        "EN": "Using this feature will clear any existing facial bones!", "ZH": "使用该功能将清除原本存在的表情骨！"},
    # The face motions set every facial bone's local position outright, so a bone moved (or the face scaled)
    # relative to its parent gets pulled back in game and the mesh deforms; moving / rotating the whole face
    # together with the head bone 004 is fine.
    "mhwi.operators.facial_bones_keep_positions": {
        "EN": "Avoid moving or scaling facial bones (moving / rotating them together with 004 is fine) unless the face actually deforms in game",
        "ZH": "尽量不要调整表情骨位置或整体缩放（可连同 004 一起平移、旋转），除非实际游戏内出现变形"},
    "mhwi.operators.facial_target_armature": {"EN": "Skeleton", "ZH": "骨架"},
    "mhwi.operators.facial_no_reference": {
        "EN": "Select a reference character (add the file to assets/reference_skeletons/mhwi/)",
        "ZH": "请选择参考角色（添加文件到 assets/reference_skeletons/mhwi/）"},
    "mhwi.operators.facial_no_head_bone": {
        "EN": "Head bone {bone} not found on the target skeleton; facial bones attach to it",
        "ZH": "目标骨架中未找到头骨 {bone}，表情骨需要挂在它下面"},
    "mhwi.operators.facial_ref_import_failed": {
        "EN": "Failed to import reference skeleton: {name}", "ZH": "参考骨架导入失败: {name}"},
    "mhwi.operators.facial_ref_empty": {
        "EN": "No facial bones found under {bone} on the reference skeleton",
        "ZH": "参考骨架中 {bone} 之下没有表情骨"},
    "mhwi.operators.facial_ref_female": {"EN": "Female", "ZH": "女性"},
    "mhwi.operators.facial_ref_male": {"EN": "Male", "ZH": "男性"},
    "mhwi.quick.route_mhwi": {
        "EN": "This skeleton already is a World skeleton: export it from Batch Export",
        "ZH": "这具骨架本来就是世界骨架：请直接用「批量导出」"},
    "mhwi.quick.convert_title": {"EN": "One-Click Convert World Model", "ZH": "一键转换世界模型"},
    "mhwi.quick.convert_desc": {
        "EN": "Import the hunter skeleton, ground, scale and align the model, graft physics bones, bind the "
              "meshes to the hunter skeleton and give the physics bones game IDs, with each step optional",
        "ZH": "导入猎人骨架，将模型落地、缩放并对齐，再移植物理骨、改绑网格、把物理骨改成游戏编号，每一步都可勾选"},
    "mhwi.quick.convert_done": {"EN": "Converted to a World model", "ZH": "已转为世界模型"},
    "mhwi.quick.convert_first": {
        "EN": "Run One-Click Convert World Model first", "ZH": "请先运行「一键转换世界模型」"},
    "mhwi.quick.no_pair": {
        "EN": "Select the source or hunter skeleton from One-Click Convert World Model",
        "ZH": "请选中「一键转换世界模型」用过的源骨架或猎人骨架"},
    "mhwi.quick.opt_rebind": {
        "EN": "Bind meshes to the hunter skeleton and move them into its mod3 collection",
        "ZH": "网格改绑到猎人骨架并移入其 mod3 集合"},
    "mhwi.quick.ref_pending": {
        "EN": "(hunter skeleton imported on run)", "ZH": "（运行时导入猎人骨架）"},
    "mhwi.quick.unmatched_groups": {
        "EN": "{n} vertex groups have no bone of the same name on the hunter skeleton: {names}",
        "ZH": "{n} 个顶点组在猎人骨架上没有同名骨骼：{names}"},
    "mhwi.quick.renumbered": {
        "EN": "{n} physics bones given game IDs", "ZH": "已将 {n} 根物理骨改成游戏编号"},
    "mhwi.quick.needs_split": {
        "EN": "{total} bones, over the limit of {limit} per part: generate materials, then run {button}",
        "ZH": "共 {total} 根骨骼，超过单个部位的上限 {limit}：请先生成材质，再运行「{button}」"},
    "mhwi.quick.split_first": {
        "EN": "{n} bones require an ID in 000–511. Run {button} first.",
        "ZH": "有 {n} 根骨骼未编号或超过 511，请先运行「{button}」"},
    "mhwi.quick.physics_desc": {
        "EN": "Create CTC chains and CCL colliders from the avatar's PhysBones, one collection per part",
        "ZH": "按模型的 PhysBone 创建 CTC 物理链和 CCL 碰撞体，每个部位各一个集合"},
    "mhwi.quick.make_desc": {
        "EN": "Fill in the mod's details, then import the VRChat avatar, convert it, generate materials, build "
              "physics and export with no further questions. Steps already done are skipped",
        "ZH": "填好 Mod 基础信息后，一次完成 VRChat 模型的导入、转换、材质生成、物理和导出，中间不再询问。已经做过的步骤会跳过"},
    "mhwi.quick.make_vrchat_only": {"EN": "Make Mod only supports VRChat sources here. Set the source type to VRChat.",
                                    "ZH": "世界的直出只支持 VRChat 来源，请把来源类型改为 VRChat。"},
    "mhwi.readback.btn": {"EN": "View Exported Files", "ZH": "查看导出结果"},
    "mhwi.readback.btn_back": {"EN": "Back to Project", "ZH": "返回工程场景"},
    "mhwi.readback.desc": {
        "EN": "Read the exported files back into a separate scene and compare them with the project part by part. "
              "Use it again in that scene to go back",
        "ZH": "把导出的文件读回一个单独的场景，并与工程逐部位核对。在该场景中再次点击即可返回"},
    "mhwi.readback.scene": {"EN": "{name} Exported", "ZH": "{name} 导出结果"},
    "mhwi.readback.nothing": {"EN": "No exported files found for this armor. Export first.",
                              "ZH": "没有找到这套装备的导出文件，请先导出。"},
    "mhwi.readback.no_source": {"EN": "The project scene no longer exists.", "ZH": "原来的工程场景已不存在。"},
    "mhwi.readback.part_missing": {"EN": "{part}: no exported file", "ZH": "{part}：没有导出文件"},
    "mhwi.readback.failed": {"EN": "{part}: the exported file cannot be read", "ZH": "{part}：导出的文件无法读取"},
    "mhwi.readback.differs": {"EN": "{part}: {what} {got}, project has {want}", "ZH": "{part}：{what}为 {got}，工程中为 {want}"},
    "mhwi.readback.materials": {"EN": "{part}: no material in the MRL3 for {names}", "ZH": "{part}：MRL3 缺少材质 {names}"},
    "mhwi.readback.ok": {"EN": "{n} parts match the project", "ZH": "{n} 个部位均与工程一致"},
    "mhwi.readback.bones": {"EN": "bones", "ZH": "骨骼数"},
    "mhwi.readback.tris": {"EN": "triangles", "ZH": "三角面数"},
    "mhwi.readback.chains": {"EN": "chains", "ZH": "物理链数"},
    "mhwi.readback.nodes": {"EN": "chain nodes", "ZH": "物理节点数"},
    "mhwi.readback.colliders": {"EN": "colliders", "ZH": "碰撞体数"},
    "mhwi.quick.no_plan": {
        "EN": "The converted model carries no PhysBones: import it from the Unity sources, then convert it",
        "ZH": "转换后的模型没有 PhysBone 数据：请从 Unity 素材导入模型，再转换"},
    "mhwi.quick.physics_exists": {
        "EN": "Already has CTC chains, delete them to rebuild: {names}",
        "ZH": "已经有 CTC 物理链，要重建请先删除：{names}"},
    "mhwi.quick.physics_missing": {
        "EN": "{n} chains have bones missing from the skeleton: {names}",
        "ZH": "{n} 条链的骨骼在骨架上找不到：{names}"},
    "mhwi.quick.physics_planes": {
        "EN": "Skipped {n} plane colliders, which CCL does not have: {names}",
        "ZH": "跳过 {n} 个平面碰撞体（CCL 没有平面）：{names}"},
    "mhwi.quick.physics_cleared": {
        "EN": "Colliders are shared by the whole part: {shrunk} nodes made smaller, {freed} left without collision",
        "ZH": "同一部位共用碰撞体：缩小了 {shrunk} 个节点的半径，{freed} 个节点不参与碰撞"},
    "mhwi.quick.physics_done": {
        "EN": "{chains} chains, {nodes} nodes, {colliders} colliders, {limits} angle limits: {cols}",
        "ZH": "已创建 {chains} 条链、{nodes} 个节点、{colliders} 个碰撞体、{limits} 个角度限制：{cols}"},
    "mhwi.matcap.title": {"EN": "Generate Dual MatCap Materials", "ZH": "生成双 MatCap 材质"},
    "mhwi.matcap.mode_hint": {
        "EN": "lilToon materials become dual MatCap materials (by Anforthy)",
        "ZH": "lilToon 材质转为双 MatCap 材质（Anforthy 制作）"},
    "mhwi.matcap.needs_shader": {
        "EN": "Players need the MatCap shader, which replaces ShaderPackage.sdf",
        "ZH": "玩家需安装 MatCap 着色器，它会替换 ShaderPackage.sdf"},
    "mhwi.matcap.get_shader": {"EN": "Get the Shader", "ZH": "下载着色器"},
    "mhwi.matcap.kinds": {"EN": "Material type", "ZH": "材质类别"},
    "mhwi.matcap.cloth": {"EN": "Cloth", "ZH": "衣服"},
    "mhwi.matcap.skin": {"EN": "Skin", "ZH": "皮肤"},
    "mhwi.matcap.hair": {"EN": "Hair", "ZH": "头发"},
    "mhwi.matcap.no_pairs": {
        "EN": "no lilToon material matches the model",
        "ZH": "没有与模型对应的 lilToon 材质"},
    "mhwi.matcap.unpaired": {
        "EN": "{n} materials have no lilToon source, make them in the MRL3 generator: {names}",
        "ZH": "{n} 个材质没有对应的 lilToon 材质，请用 MRL3 生成器制作：{names}"},
    "mhwi.matcap.failed": {
        "EN": "{n} materials failed, see the console: {names}",
        "ZH": "{n} 个材质生成失败，详见控制台：{names}"},
    "mhwi.matcap.done": {
        "EN": "{n} materials and {tex} textures: {col}",
        "ZH": "已生成 {n} 个材质、{tex} 张贴图：{col}"},
    "mhwi.quick.armor_lacks_part": {
        "EN": "The chosen armor has no {parts}: pick another one", "ZH": "所选装备没有{parts}部位，请换一套装备"},
    "mhwi.quick.no_mrl3": {
        "EN": "No mrl3 collection: materials are not exported", "ZH": "没有 mrl3 集合，本次不导出材质"},
    "mhwi.quick.opt_bind_physics": {
        "EN": "Export the CTC chains too", "ZH": "同时导出 CTC 物理链"},
    "mhwi.quick.ws_derived": {
        "EN": "Textures: nativePC/{tex}", "ZH": "贴图：nativePC/{tex}"},
    "mhwi.quick.materials_desc": {
        "EN": "Open the MRL3 generator with the converted model and the texture path filled in",
        "ZH": "打开 MRL3 生成器，并自动填好转换后的模型和贴图路径"},
    "mhwi.quick.export_desc": {
        "EN": "Put the model into the chosen armor's body slot and any split parts into their own slots, "
              "blank the rest, then batch export",
        "ZH": "将模型放入所选装备的身体部位，拆分出的部位各归其位，其余部位用空模，然后批量导出"},

    # 扩骨（MHWI-ExtendedBones）
    "mhwi.extended.choose": {"EN": "Some physics bones fit in no part. Choose one:", "ZH": "有物理骨放不下，任选一种办法："},
    "mhwi.extended.choice_reduce": {
        "EN": "Fewer physics bones (Decimate when grafting): players install nothing",
        "ZH": "减少物理骨（移植时勾选抽稀）：玩家不用装插件"},
    "mhwi.extended.choice_unlock": {
        "EN": "Tick \"Remove Physics Limit\" above: players need that plugin",
        "ZH": "勾选上面的「解除物理上限」：玩家需要安装该插件"},
    "mhwi.extended.choice_extended": {"EN": "Extended bones: keep the rest in body", "ZH": "扩骨：放不下的留在 body"},
    "mhwi.extended.get_runtime": {"EN": "Get MHWI-ExtendedBones", "ZH": "获取 MHWI-ExtendedBones"},
    "mhwi.extended.note_needs_plugin": {
        "EN": "Players need the MHWI-ExtendedBones 0.27.1 plugin (test version, DX12 only)",
        "ZH": "玩家需要安装 MHWI-ExtendedBones 0.27.1（测试版，仅支持 DX12）"},
    "mhwi.extended.note_one_mod": {
        "EN": "One gender per mod, and only one mod with an extended body installed at a time",
        "ZH": "每个 mod 只能做一种性别；玩家同时只能装一个 body 用扩骨的 mod"},
    "mhwi.extended.note_stream": {
        "EN": "The body exports with one UV map and no vertex colors",
        "ZH": "body 导出时只保留一套 UV，不带顶点色"},
    "mhwi.extended.done": {
        "EN": "extended bones, {core} in the model and {extra} more; players need MHWI-ExtendedBones 0.27.1",
        "ZH": "使用扩骨，模型内 {core} 根，另加 {extra} 根；玩家需要安装 MHWI-ExtendedBones 0.27.1"},
    "mhwi.extended.one_uv": {
        "EN": "{n} mesh(es) exported with the first UV map only and no vertex colors",
        "ZH": "{n} 个网格只导出了第一套 UV，不带顶点色"},
    "mhwi.extended.no_ground": {
        "EN": "{n} chain(s) lost ground collision, which extended bones do not support",
        "ZH": "扩骨不支持地面碰撞，{n} 条链去掉了该项"},
    "mhwi.extended.colliders": {
        "EN": "{n} far collider(s) left out of some chains (limit {cap} per group)",
        "ZH": "每组链最多 {cap} 个碰撞体，{n} 个较远的没有用于部分链"},
    "mhwi.extended.failed": {"EN": "{part} not exported: {err}", "ZH": "{part} 未导出：{err}"},
    "mhwi.extended.err_internal": {
        "EN": "the extended bones data failed a check ({what})", "ZH": "扩骨数据没有通过检查（{what}）"},
    "mhwi.extended.err_joints": {"EN": "{n} bones, the limit is {cap}", "ZH": "共 {n} 根骨骼，上限为 {cap}"},
    "mhwi.extended.err_chains": {"EN": "{n} physics chains, the limit is {cap}", "ZH": "共 {n} 条物理链，上限为 {cap}"},
    "mhwi.extended.err_nodes": {"EN": "{n} chain nodes, the limit is {cap}", "ZH": "共 {n} 个链节点，上限为 {cap}"},
    "mhwi.extended.err_chain_nodes": {
        "EN": "the chain from MhBone_{name} has {n} nodes, the limit is 2 to {cap}",
        "ZH": "从 MhBone_{name} 开始的链有 {n} 个节点，允许 2 至 {cap} 个"},
    "mhwi.extended.err_chain_bone": {
        "EN": "MhBone_{name} is missing from the armature or used by two chains",
        "ZH": "MhBone_{name} 不在骨架中，或被两条链使用"},
    "mhwi.extended.err_fixed_bones": {
        "EN": "{n} bones belong to no chain or carry a collider, the limit is {cap}; delete bones that are not needed",
        "ZH": "不属于任何链或挂有碰撞体的骨骼有 {n} 根，上限为 {cap}；请删去不需要的骨骼"},
    "mhwi.extended.err_no_domain": {
        "EN": "no chain fits in the model itself; reduce the bones that belong to no chain",
        "ZH": "模型内放不下任何一条链；请减少不属于链的骨骼"},
    "mhwi.extended.err_window": {
        "EN": "a chain with the bones it depends on exceeds 255 bones",
        "ZH": "有一条链连同它依赖的骨骼超过 255 根"},
    "mhwi.extended.err_bone_name": {"EN": "{name} must be MhBone_000 to MhBone_511", "ZH": "{name} 必须符合 MhBone_000 至 MhBone_511 的编号格式"},
    "mhwi.extended.err_ctc_objects": {
        "EN": "the CTC collection has errors: {what}", "ZH": "CTC 集合有错误：{what}"},
    "mhwi.extended.err_no_ctc": {
        "EN": "extended bones need physics chains; generate them first", "ZH": "扩骨需要物理链，请先生成物理"},
    "mhwi.extended.err_no_mrl3": {"EN": "no MRL3 is bound", "ZH": "没有绑定 MRL3"},
    "mhwi.extended.err_path": {"EN": "the armor ID does not fit extended bones", "ZH": "此装备编号不能使用扩骨"},
    "mhwi.extended.err_both_genders": {
        "EN": "extended bones work for one gender per mod; export one gender",
        "ZH": "扩骨在一个 mod 中只能用于一种性别，请只导出一种性别"},
    "mhwi.extended.err_file_size": {"EN": "the model file is over 128 MB", "ZH": "模型文件超过 128 MB"},
    "mhwi.extended.err_file_missing": {"EN": "the .{kind} file was not written", "ZH": "没有写出 .{kind} 文件"},
    "mhwi.quick.ground_hint": {"ZH": "扩骨部位不保留虚拟地面碰撞", "EN": "Extended parts lose virtual ground collision"},
    "mhwi.quick.unsafe_native_ctc": {"ZH": "{slot} 有 {n} 节，普通 CTC 预算为 100 节。请关闭固定 BODY / ARM 分配后从源模型重试。", "EN": "{slot} needs {n} nodes, above the 100-node native CTC budget. Disable fixed BODY / ARM allocation and reconvert."},
    "mhwi.quick.remove_clothes": {"ZH": "去除原服装", "EN": "Remove Base Outfit"},
    "mhwi.quick.remove_hair": {"ZH": "去除原发型", "EN": "Remove Base Hair"},
    "mhwi.quick.remove_clothes_tip": {"ZH": "按网格名取消勾选素体自带的衣服、鞋袜等。保留追加预制件，可手动勾回单件", "EN": "Untick original clothes and shoes by name. Added prefabs stay unchanged. You can reselect individual meshes."},
    "mhwi.quick.remove_hair_tip": {"ZH": "按网格名取消勾选素体自带的头发。保留追加发型和独立发饰，可手动勾回发束", "EN": "Untick original hair by name. Added hair and separate hair accessories stay unchanged. You can reselect strands."},
    "mhwi.quick.folder": {"ZH": "打开 MOD 文件夹", "EN": "Open Mod Folder"},
    "mhwi.quick.folder_tip": {"ZH": "打开当前工程上次成功导出的 ZIP 压缩包所在目录", "EN": "Open the folder containing the ZIP exported for this project."},
    "mhwi.quick.folder_pending": {"ZH": "请勾选“导出后打包 zip”，成功导出当前 MOD 并保留压缩包", "EN": "Enable ZIP packaging and export this mod. Keep the ZIP in its original location."},
    "mhwi.quick.folder_error": {"ZH": "无法打开 MOD 文件夹。{err}", "EN": "Could not open the mod folder. {err}"},
    "mhwi.quick.filter_locked": {"ZH": "素体已导入，请在新场景中重新筛选", "EN": "Avatar already imported. Filter in a new scene."},
    "mhwi.quick.filter_select": {"ZH": "请先选择素体预制件", "EN": "Select the avatar prefab first."},
    "mhwi.quick.filter_done": {"ZH": "已取消勾选 {n} 个素体网格，可手动调整", "EN": "Unchecked {n} avatar meshes. Adjust individual selections as needed."},
    "mhwi.quick.filter_shared": {"ZH": "。另保留 {n} 个与追加包共用的网格", "EN": " Kept {n} meshes shared with added prefabs."},
    "mhwi.quick.tail_result": {"ZH": "已检查 {n} 条物理链，补齐 {added} 根无权重尾骨", "EN": "Checked {n} chains. Added {added} unweighted tails."},
    "mhwi.quick.tail_length": {"ZH": "{name} 的链内关节全部重合，无法确定尾骨方向。请检查原始骨架。", "EN": "No nonzero segment at {name}. Check the source skeleton."},
    "mhwi.quick.tail_object": {"ZH": "补尾骨前请切换到物体模式", "EN": "Switch to Object Mode before repairing tips."},
    "mhwi.quick.tail_name": {"ZH": "无法为 {name} 创建独立尾骨，已撤回本次补骨", "EN": "Cannot create a separate tip for {name}. Changes reverted."},
    "mhwi.quick.tail_stale": {"ZH": "{n} 条链的尾骨仍有权重（{names}）。请从源模型重新转换，保留已有手工 CTC。", "EN": "{n} weighted CTC tails remain ({names}). Reconvert from source. Existing CTCs are preserved."},
    "mhwi.quick.part_label": {"ZH": "部位解锁 · 手臂/腰/腿增加可用编号", "EN": "Part unlock · extra ARM/WST/LEG IDs"},
    "mhwi.quick.ext_label": {"ZH": "扩骨 · 单部位超过 255 骨时允许", "EN": "Extended bones · over 255 per part"},
    "mhwi.quick.choice_help": {"ZH": "这两项怎么选？", "EN": "Which options do I need?"},
    "mhwi.quick.choice_default": {"ZH": "先都关，能正常分配就保持关闭。", "EN": "Try both off first."},
    "mhwi.quick.choice_part": {"ZH": "普通手臂、腰、腿各有 50 个物理号。", "EN": "Normal ARM/WST/LEG have 50 IDs each."},
    "mhwi.quick.choice_extended": {"ZH": "普通部位编号不够时，选部位解锁。", "EN": "Unlock for more non-BODY IDs."},
    "mhwi.quick.choice_both": {"ZH": "单部位总骨数超 255 才需要扩骨。", "EN": "Extend only for more than 255 bones."},
    "mhwi.quick.choice_old": {"ZH": "改分配后请从源模型重新生成。", "EN": "Rebuild from source after changes."},
    "mhwi.quick.choice_mix": {"ZH": "两项可并用，扩骨不替代部位解锁。", "EN": "You may need both for different parts."},
    "mhwi.quick.part_needed": {"ZH": "解锁需另装 MHWI-PartPhysics", "EN": "Unlock requires MHWI-PartPhysics"},
    "mhwi.quick.ext_needed": {"ZH": "扩骨需 MHWI-ExtendedBones + DX12", "EN": "ExtendedBones + DX12 required"},
    "mhwi.quick.restart_hint": {"ZH": "更换扩骨模型或 JSON 后重启游戏", "EN": "Restart after model or JSON changes"},
    "mhwi.quick.manual_install": {"ZH": "勾选不会安装游戏插件。", "EN": "Install game plugins separately."},
    "mhwi.quick.note_title": {"ZH": "冰原 MOD 物理依赖（按实际导出文件判定）", "EN": "MHWI physics requirements from exported files"},
    "mhwi.quick.note_part": {"ZH": "{slots} 使用了超出原生范围的普通物理编号。请另装 MHWI-PartPhysics（Remove Physics Limit）。缺少它时，这些部位的物理链可能不动。", "EN": "{slots} use ordinary physics IDs beyond the native range. Install MHWI-PartPhysics (Remove Physics Limit). Without it these chains may remain rigid."},
    "mhwi.quick.note_extended": {"ZH": "{slots} 已扩骨。启用 DX12，另装 MHWI-ExtendedBones 0.27.1。保留运行库的 DLL 和 core.bin，使用本包对应部位的 JSON、MOD3、MRL3、CTC 和 CCL。", "EN": "{slots} use MHWI-ExtendedBones 0.27.1 and DX12. Install the runtime DLL and core.bin. Keep each JSON with its matching MOD3, MRL3, CTC and CCL."},
    "mhwi.quick.note_restart": {"ZH": "先完全退出游戏再安装。更换扩骨模型或 JSON 后重新启动游戏，换装不会重读配置。", "EN": "Exit the game before installation. Restart after replacing the extended model or JSON. Changing equipment does not reload the configuration."},
    "mhwi.quick.note_both": {"ZH": "此包不同部位分别需要上述两个插件，只装扩骨运行库无法解锁其他普通部位。", "EN": "This package needs both plugins for different parts. ExtendedBones does not unlock the other ordinary parts."},
    "mhwi.quick.note_written": {"ZH": "物理依赖和安装步骤已写入 MOD 根目录的 MHWI-Physics.txt", "EN": "See MHWI-Physics.txt in the mod root for physics requirements."},
    "mhwi.quick.fixed_part_short": {"ZH": "ARM 有 {n} 根非末端骨，超过原生 50 个编号。选择部位解锁并安装 MHWI-PartPhysics，或关闭固定分件从源模型重试。仅扩骨不能解锁普通 ARM。", "EN": "ARM needs {n} non-terminal IDs, above 50. Enable part unlock and install MHWI-PartPhysics or rebuild with automatic allocation."},
    "mhwi.quick.fixed_wide_short": {"ZH": "{slot} 共 {n} 骨，超过单部位 255 骨。请开启扩骨并安装 MHWI-ExtendedBones，或关闭固定分件重试。部位解锁不提高总骨数。", "EN": "{slot} needs {n} bones, above 255. Enable ExtendedBones or rebuild with automatic allocation. Part unlock does not raise the total."},
    "mhwi.quick.align_ctc_limits": {"ZH": "新建 CTC 时校准角度限制方向", "EN": "Align angle limits on CTC creation"},
    "mhwi.quick.align_ctc_tip": {
        "ZH": "按静止姿态朝向下一节点。关闭可沿用源方向。保留角度大小和已有手调。",
        "EN": "Aim at the next node in the rest pose. Disable to keep source directions. "
              "Limit angles and existing chains are preserved."},
    "mhwi.quick.keep_source_limits": {"ZH": "保留 Unity 限制类型", "EN": "Keep Unity limit types"},
    "mhwi.quick.keep_source_tip": {
        "ZH": "新建 CTC 时保留 Unity 的圆锥、铰链和椭圆限制。默认将受限节点设为圆锥，自由节点保持自由。",
        "EN": "Keep Unity cone, hinge and polar (oval) limits on new CTC chains. "
              "By default, limited nodes use cones. Free nodes stay free."},
    "mhwi.quick.ext_tip": {
        "ZH": "仅在单个部位总骨数超过 255 时允许扩骨。需要 DX12 和 MHWI-ExtendedBones。其他部位仍需单独解锁。",
        "EN": "Extend parts over 255 bones using DX12 and MHWI-ExtendedBones. "
              "This does not unlock ordinary physics IDs on other parts."},
    "mhwi.quick.body_arm": {"ZH": "身体、脸和衣服放 BODY，头发放 ARM", "EN": "Body, face and clothes in BODY, hair in ARM"},
    "mhwi.quick.allow_extended": {"ZH": "超限时允许扩骨", "EN": "Allow Extended Bones on overflow"},
    "mhwi.quick.runtime": {"ZH": "需 MHWI-ExtendedBones 和 DX12", "EN": "Requires MHWI-ExtendedBones and DX12"},
    "mhwi.quick.reconvert": {"ZH": "当前模型已拆分或已有物理绑定。更换分配方式前，请从源模型重新转换。", "EN": "This model has already been split or has physics. Reconvert from source to change the allocation."},
    "mhwi.quick.ctc_missing": {"ZH": "下列部位缺少计划中的 CTC，请先生成物理链。{names}", "EN": "Build the missing CTC chains first. Affected parts {names}"},
    "mhwi.quick.wide_settings": {"ZH": "此模型已扩骨。请选择单一性别，启用物理和允许扩骨。", "EN": "For this extended model select one gender and enable both physics and Extended Bones."},
    "mhwi.quick.require_materials": {"ZH": "缺少对应的 MRL3，请先生成或关联材质。", "EN": "Generate or link the matching MRL3 before exporting."},
    "mhwi.quick.custom_tex": {"ZH": "缺少自动贴图清单，仅收录此目录下的 TEX。请核对自定义贴图。{path}", "EN": "No texture manifest. Check custom textures. Only TEX in this directory will be included. {path}"},
    "mhwi.quick.publish_error": {"ZH": "导出未完成。{err}", "EN": "Export did not finish. {err}"},
    "mhwi.quick.requirements": {"ZH": "此包需要 {names}", "EN": "This mod requires {names}"},
    "mhwi.quick.path": {"ZH": "请检查输出清单和路径 {path}", "EN": "Check the export manifest and path {path}"},
    "mhwi.quick.incomplete": {"ZH": "文件缺失、为空或内容不符。{path}", "EN": "Missing, empty or mismatched file {path}"},
    "mhwi.quick.edited": {"ZH": "已保留手工改动。请备份后移开该文件或另选输出目录。{path}", "EN": "Local changes were preserved. Back up and move this file or use another output folder. {path}"},
    "mhwi.quick.cloth_names": {"ZH": "Unity Cloth 未转换。请手动检查 {names}", "EN": "Unity Cloth was not converted. Check {names} manually."},
    "mhwi.quick.cloth_strip": {"ZH": "{name} 已拟合为 {n} 节 CTC 链，{count} 个顶点，{fixed} 个固定点。", "EN": "{name} fitted to a {n}-node CTC strip with {count} vertices and {fixed} pins."},
    "mhwi.quick.cloth_order": {"ZH": "{name} 顶点顺序与 Cloth 约束不一致，已按高度重建上缘固定的权重。", "EN": "{name} Cloth order differs. Reconstructed top-pinned weights by height."},
    "mhwi.matcap.solid_fallback": {"EN": "Main texture missing, used the material's solid color for {n} materials: {names}", "ZH": "有 {n} 个材质的主贴图缺失，已使用材质调色板中的纯色。请核对 {names}"},
    "mhwi.matcap.required": {"EN": "Missing or conflicting active texture references ({n}): {names}", "ZH": "有 {n} 个启用的贴图槽引用缺失或冲突，请检查 {names}"},
    "mhwi.matcap.overwrite_note": {"EN": "Confirm to replace matching MRL3 entries and TEX files.", "ZH": "确认后将替换同名 MRL3 条目和贴图，请先保存手调结果。"},
    "mhwi.matcap.refresh_required": {"EN": "Existing materials could not be verified. Save your edits, then use Generate Materials to refresh, or export manually to keep the edits.", "ZH": "现有材质与来源或输出不一致。请备份手调结果后点“生成材质”确认重做，保留手调可改用手动导出。"},
    "mhwi.matcap.incomplete": {"EN": "Missing or duplicate MRL3 entries. Check the material list and source packages before exporting.", "ZH": "材质生成不完整或有重名，已停止直出。请核对材质列表与配套包后重新生成。"},
    "mhwi.quick.ctc_conflict": {"EN": "{name} has multiple CTC collections or shares a CTC with another armature. Keep one collection per part and retry.", "ZH": "{name} 绑定了多个 CTC，或与其他骨架共用同一 CTC。请整理为每个部位独立一份后重试。"},
    "mhwi.quick.split_conflict": {"EN": "The same physics group affects both hair and body. Check object and material names or use automatic packing. Groups {names}", "ZH": "头发和身体共用了物理组，继续分件会破坏权重。请核对物体名和材质名，或改用自动分配。涉及 {names}"},
    "mhwi.quick.split_no_body": {"EN": "No BODY faces found. Check object and material names or use automatic packing.", "ZH": "未找到归属 BODY 的面，请核对物体名和材质名或改用自动分配。"},
    "mhwi.quick.id_budget": {"EN": "{slot} needs {n} IDs. At most {cap} are available in 150–511. Split or reduce the part.", "ZH": "{slot} 需要 {n} 个编号。150–511 内避开保留段后最多 {cap} 个，请重新分件或减少该部位的骨骼。"},
    "mhwi.quick.invalid_ctc_id": {"EN": "{slot} CTC ID {n} is reserved, repeated or out of range. Reconvert from source.", "ZH": "{slot} 的 CTC 编号 {n} 越界、重复或占用了保留段。请从源模型重新分件。"},
    "mhwi.quick.wrong_ctc_target": {"EN": "{name} has no valid target on {arm}. Check part bindings.", "ZH": "{name} 没有绑定到本部位的 {arm}，请检查链和碰撞体的目标骨架。"},
    "mhwi.quick.split_ids": {"EN": "{slot} ran out of free IDs within 150–511. Check reserved IDs and split again.", "ZH": "{slot} 在 150–511 内可用的编号不足，请检查保留骨并重新分件。"},
    "mhwi.extended.err_profile_mismatch": {"EN": "{part}.json is missing or does not match the four exported files. Export the part again.", "ZH": "{part}.json 缺失或与扩骨四件套不匹配，请重新导出该部位。"},
    "mhwi.extended.err_rollback": {"EN": "Could not fully restore the previous export. Recovery files are in {folder}", "ZH": "未能完整还原上一次导出。请保留恢复目录 {folder}"},
    "mhwi.readback.native_ccl": {"EN": "{part} native colliders imported {got}, expected {want}", "ZH": "{part} 原生碰撞体导入 {got} 个，文件中有 {want} 个"},
    "mhwi.readback.profile_failed": {"EN": "{part} extended model could not be verified. {err}", "ZH": "{part} 扩骨回读未通过。{err}"},
    "mhwi.readback.domain_ccl": {"EN": "{part} colliders per domain {counts}, combined coverage {coverage}, source {want}. Each domain keeps up to 24.", "ZH": "{part} 每域碰撞体数量 {counts}，合并覆盖 {coverage} 个，源工程 {want} 个。每域最多保留 24 个。"},
}
