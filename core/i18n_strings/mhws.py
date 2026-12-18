"""
core/i18n_strings/mhws.py — bilingual STRINGS table for games/mhws/*.py.

Covers: games/mhws/operators.py, games/mhws/batch_export.py,
games/mhws/batch_export_ui.py, games/mhws/batch_import.py,
games/mhws/batch_import_ui.py, games/mhws/mdf_generator.py,
games/mhws/mdf_generator_ui.py, games/mhws/mdf_tex_processor_ui.py,
games/mhws/mdf_material_convert.py.
(games/mhws/fbxskel.py and games/mhws/mdf_tex_processor.py have no UI-facing
Chinese text.)

Key naming convention: "mhws.<module_without_.py>.<short_purpose>".
"""

STRINGS = {

    # ══════════════════════════════════════════════════════════════════════
    # games/mhws/operators.py
    # ══════════════════════════════════════════════════════════════════════

    # ── MHWS_OT_EndfieldFaceRename ──────────────────────────────────────────
    "mhws.operators.endfield_face_rename_desc": {
        "EN": "Batch-convert Endfield facial vertex group names to MHWilds format",
        "ZH": "将 Endfield 面部顶点组名称批量转换为 MHWilds 格式"},
    "mhws.operators.endfield_face_rename_label": {"EN": "Endfield Face Rename", "ZH": "Endfield 面部改名"},
    "mhws.operators.endfield_processed": {
        "EN": "Processed {n} facial vertex group(s)", "ZH": "已处理 {n} 个面部顶点组"},

    # ── MHWS_OT_FaceWeightSimplify ───────────────────────────────────────────
    "mhws.operators.face_weight_simplify_desc": {
        "EN": "Simplify face weights: merge MHWilds' fine facial bone weights onto the primary bones",
        "ZH": "简化面部权重: 将 MHWilds 格式的细分面部骨骼权重合并到主要骨骼上"},
    "mhws.operators.face_weight_simplify_label": {"EN": "Face Weight Simplify", "ZH": "面部权重简化"},
    "mhws.operators.face_weight_simplify_done": {
        "EN": "Face weight simplification complete", "ZH": "面部权重简化完成"},

    # ── MHWS_OT_AutoCreateChains ─────────────────────────────────────────────
    "mhws.operators.auto_create_chains_desc": {
        "EN": "One-click create RE Chain. Supports auto-creating the collection + MHWilds-tuned header.",
        "ZH": "一键创建 RE Chain。支持自动创建集合 + MHWilds 特调 Header。"},
    "mhws.operators.auto_create_chains_label": {"EN": "One-Click Create RE Chain", "ZH": "一键创建 RE Chain"},
    "mhws.operators.chain_collection_desc": {
        "EN": "Select the Chain Collection to write to", "ZH": "选择要写入的 Chain Collection"},
    "mhws.operators.settings_mode_separate_desc": {
        "EN": "Each chain has its own independent Chain Settings", "ZH": "每条链拥有独立的 Chain Settings"},
    "mhws.operators.settings_mode_guess": {"EN": "Guess Grouping", "ZH": "猜测分组"},
    "mhws.operators.settings_mode_guess_desc": {
        "EN": "Auto-classify by bone name; chains of the same type share one Chain Settings group with inferred "
              "physics parameters written in; unrecognized bones fall into the first group",
        "ZH": "根据骨骼名自动分类，同类型共享一组 Chain Settings 并写入推测物理参数；无法识别的归入第一组"},
    "mhws.operators.auto_create_collection_name": {"EN": "Auto-create Collection", "ZH": "自动创建集合"},
    "mhws.operators.auto_create_collection_desc": {
        "EN": "When checked, automatically create the Chain Collection and Header, no manual prep needed",
        "ZH": "勾选后自动创建 Chain Collection 及 Header，无需预先手动准备"},
    "mhws.operators.collection_name_desc": {
        "EN": "Name of the newly created Chain Collection (without extension)",
        "ZH": "新创建的 Chain Collection 名称（不含扩展名）"},
    "mhws.operators.chain_format_chain_desc": {
        "EN": "Old format, used by RE4 and other earlier games", "ZH": "旧格式，用于 RE4 等早期游戏"},
    "mhws.operators.apply_mhwilds_tuning_name": {"EN": "Use Wilds-Tuned Header", "ZH": "使用荒野特调Header"},
    "mhws.operators.apply_mhwilds_tuning_desc": {
        "EN": "Override Header parameters with MHWilds calibration values (calculateMode=Quality, etc.)",
        "ZH": "将 Header 参数覆盖为 MHWilds 校准值（calculateMode=Quality 等）"},
    "mhws.operators.straighten_orientation_name": {"EN": "Bone Orientation Preprocessing", "ZH": "骨骼方向预处理"},
    "mhws.operators.straighten_orientation_desc": {
        "EN": "Before creation, reset all physics bones to point straight up with zero twist",
        "ZH": "创建前将所有物理骨骼调整为竖直向上、扭转归零"},
    "mhws.operators.auto_refresh_name": {
        "EN": "Create Directly (auto-refresh bone colors)", "ZH": "直接创建（自动刷新骨骼颜色）"},
    "mhws.operators.auto_refresh_desc": {
        "EN": "Automatically run bone color refresh first, then attempt to create",
        "ZH": "先自动运行骨骼颜色刷新，再尝试创建"},
    "mhws.operators.apply_angle_ramp_name": {"EN": "Auto-apply Angle Ramp", "ZH": "自动应用角度坡度"},
    "mhws.operators.apply_angle_ramp_desc": {
        "EN": "After chain creation, automatically call apply_angle_limit_ramp (max 60°, 4-step ramp)",
        "ZH": "链创建完成后自动调用 apply_angle_limit_ramp（最大60°，4级梯度）"},
    "mhws.operators.no_markers_warning1": {
        "EN": "The current armature has no markers!", "ZH": "当前骨架没有任何标记！"},
    "mhws.operators.no_markers_warning2": {
        "EN": "It's recommended to manually mark it with the Physics Chain tool first before using this feature.",
        "ZH": "建议先使用物理链工具手动标记后再使用此功能。"},
    "mhws.operators.chain_create_failed": {"EN": "Failed to create RE Chain", "ZH": "创建 RE Chain 失败"},
    "mhws.operators.chain_create_done": {"EN": "RE Chain created successfully", "ZH": "RE Chain 创建完成"},

    # ── MHWS_OT_PreprocessModel ──────────────────────────────────────────────
    "mhws.operators.preprocess_model_desc": {
        "EN": "Detect the source bone preset -> pose correction -> import reference skeleton (merge its facial bones, "
              "convert to T-Pose) -> ground, scale and Y-offset calibration -> skeleton alignment -> skeleton "
              "optimization. Each step can be turned off in the dialog",
        "ZH": "识别来源骨骼预设 → 姿态校正 → 导入参考骨架（合并表情骨、转 T-Pose）→ 落地、缩放、Y轴偏移校准 → "
              "骨架对齐 → 骨架优化。各步可在弹窗中关闭"},
    "mhws.operators.preprocess_model_label": {
        "EN": "One-Click Import & Align Wilds Model", "ZH": "一键导入并对齐荒野模型"},
    "mhws.operators.mmd_vrchat_only": {
        "EN": "This feature currently only supports MMD and VRChat models!",
        "ZH": "目前该功能只适用于MMD和VRChat模型！"},
    "mhws.operators.ref_skeleton_import_failed": {
        "EN": "Reference skeleton import failed (please make sure assets/reference_skeletons/mhws/{name} exists)",
        "ZH": "参考骨架导入失败（请确认 assets/reference_skeletons/mhws/{name} 存在）"},
    "mhws.operators.no_wilds_preset_detected": {
        "EN": "Could not auto-detect a Wilds bone preset; please manually select the target preset in the panel "
              "and retry",
        "ZH": "未能自动检测到荒野骨骼预设，请在面板中手动选择目标预设后重试"},
    "mhws.operators.preprocess_done": {"EN": "Model preprocessing complete", "ZH": "模型预处理完成"},

    # ── 快速制作 (games/mhws/quick_make.py) ─────────────────────────────────
    "mhws.quick.opt_tpose": {"EN": "MMD: convert A-pose to T-pose", "ZH": "MMD：A-pose 转 T-pose"},
    "mhws.quick.opt_ground": {
        "EN": "Put the lowest mesh point on the ground", "ZH": "以网格最低点为地面"},
    "mhws.quick.opt_keep_twist": {
        "EN": "Keep twist bones (use auxiliary bone slots)", "ZH": "保留扭转骨（使用辅助骨槽位）"},
    "mhws.quick.opt_align": {"EN": "Align bones", "ZH": "对齐骨骼"},
    "mhws.quick.opt_optimize": {"EN": "Optimize Wilds skeleton after aligning",
                                "ZH": "对齐后优化荒野骨架"},
    "mhws.quick.align_later_note": {
        "EN": "Stops after scaling. Check the T-pose, then press Re-align Bones",
        "ZH": "缩放后停下，检查 T-pose 后再点「重新对齐骨骼」"},
    "mhws.quick.prepared_not_aligned": {
        "EN": "Reference skeleton imported and model scaled; bones not aligned yet",
        "ZH": "已导入参考骨架并缩放模型，骨骼尚未对齐"},
    "mhws.quick.no_pair": {
        "EN": "Select the source or Wilds skeleton from One-Click Convert Wilds Model, or select both "
              "with the Wilds skeleton active",
        "ZH": "选中「一键转换荒野模型」用过的源骨架或荒野骨架，或同时选中两具骨架并以荒野骨架为活动物体"},
    "mhws.quick.already_converted": {
        "EN": "This pair has already been converted", "ZH": "这对骨架已经转换过"},
    "mhws.quick.convert_desc": {
        "EN": "Import the Wilds reference skeleton, ground, scale and align the model, graft physics bones, "
              "rename vertex groups and bind the meshes to the Wilds skeleton, with each step selectable",
        "ZH": "导入荒野参考骨架，落地、缩放并对齐模型，移植物理骨、重命名顶点组并把网格绑定到荒野骨架，各步可勾选"},
    "mhws.quick.convert_title": {"EN": "One-Click Convert Wilds Model", "ZH": "一键转换荒野模型"},
    "mhws.quick.pair_label": {"EN": "{src} → {ref}", "ZH": "{src} → {ref}"},
    "mhws.quick.opt_merge_selected": {
        "EN": "Merge selected source bones into their parents ({n})",
        "ZH": "源骨架上选中的骨并入父骨（{n} 根）"},
    "mhws.quick.merge_hint": {
        "EN": "Select helper or facial bones on the source skeleton to merge them",
        "ZH": "要合并辅助骨或表情骨时，先在源骨架上选中它们"},
    "mhws.quick.opt_graft": {"EN": "Graft physics bones", "ZH": "移植物理骨骼"},
    "mhws.quick.opt_orphans": {
        "EN": "Merge vertex groups with no target bone into the nearest ancestor, drop empty ones",
        "ZH": "没有对应骨骼的顶点组并入最近的祖先骨，空组删除"},
    "mhws.quick.opt_rebind": {
        "EN": "Bind meshes to the Wilds skeleton and move them into its mesh collection",
        "ZH": "网格改绑到荒野骨架并移入其 mesh 集合"},
    "mhws.quick.opt_roots": {
        "EN": "Parent extra root bones to the nearest body bone",
        "ZH": "多余的根级骨挂到最近的身体骨下"},
    "mhws.quick.opt_optimize_aux": {
        "EN": "Optimize auxiliary bones & weights", "ZH": "优化辅助骨骼及权重"},
    "mhws.quick.opt_hide_source": {"EN": "Hide the source skeleton", "ZH": "隐藏源骨架"},
    "mhws.quick.opt_pose_check": {
        "EN": "Pose with the game's standing frame when done", "ZH": "完成后摆游戏站姿检查"},
    "mhws.quick.backup_done": {"EN": "Weight backup: {name}", "ZH": "权重备份：{name}"},
    "mhws.quick.no_meshes": {
        "EN": "No meshes are bound to the source skeleton", "ZH": "源骨架上没有绑定的网格"},
    "mhws.quick.roots_moved": {"EN": "Root bones reparented: {bones}", "ZH": "根级骨已改挂：{bones}"},
    "mhws.quick.unweighted_bound": {
        "EN": "{n} meshes with no weights bound whole to their parent bone: {names}",
        "ZH": "{n} 个没有权重的网格已整块绑到父骨：{names}"},
    "mhws.quick.unweighted_left": {
        "EN": "{n} meshes have no weights and no parent bone, so in game they follow the root: {names}. "
              "Weight them by hand",
        "ZH": "{n} 个网格没有任何权重、也没有父骨，游戏里会跟着根骨走：{names}。请手动刷权重"},
    "mhws.quick.unmatched_groups": {
        "EN": "{n} vertex groups have no bone of the same name on the Wilds skeleton: {names}",
        "ZH": "{n} 个顶点组在荒野骨架上没有同名骨骼：{names}"},
    "mhws.quick.extra_roots": {
        "EN": "Root bones other than root: {names}", "ZH": "root 以外的根级骨：{names}"},
    "mhws.quick.convert_done": {"EN": "Converted to a Wilds model", "ZH": "已转为荒野模型"},
    "mhws.quick.tpose_desc": {
        "EN": "Level the arms into the hunter's T-pose if they are not level (A-pose to T-pose, or REE to "
              "T-Pose for RE Engine skeletons), then check the upper arm, forearm and hand",
        "ZH": "手臂不水平就转成猎人的 T-pose（A 转 T，RE Engine 骨架用 REE 转 Tpose），再检查上臂、前臂、手是否水平"},
    "mhws.quick.need_source": {"EN": "Select the skeleton of the model to convert", "ZH": "选中要转换的模型骨架"},
    "mhws.quick.tpose_ok": {"EN": "T-pose OK ({preset}): the arms lie level", "ZH": "T-pose 正常（{preset}）：手臂水平"},
    "mhws.quick.tpose_tilted": {
        "EN": "Arm segments not level, fix them in pose mode before converting: {segments}",
        "ZH": "以下手臂段不水平，转换前请在姿态模式下调平：{segments}"},
    "mhws.quick.ref_pending": {"EN": "(Wilds skeleton imported on run)", "ZH": "（运行时导入荒野骨架）"},
    "mhws.quick.tpose_auto_note": {
        "EN": "Not checked with Convert to T-Pose yet; an MMD model is converted automatically",
        "ZH": "还没用「转为 T-pose」检查过；MMD 模型会自动转换"},
    "mhws.quick.source_auto": {"EN": "Auto-detect", "ZH": "自动识别"},
    "mhws.quick.source_label": {"EN": "Source preset", "ZH": "来源预设"},
    "mhws.quick.ws_section_source": {"EN": "Source", "ZH": "来源"},
    "mhws.quick.source_detected": {"EN": "Source preset: {preset}", "ZH": "来源预设：{preset}"},
    "mhws.quick.no_source_preset": {
        "EN": "No bone preset matches this skeleton: pick one under Source in the Mod workspace, or make one "
              "with the preset editor",
        "ZH": "没有骨骼预设认得这具骨架：在 Mod 工作区的「来源」里手选，或先用预设编辑器做一份"},
    "mhws.quick.route_port": {
        "EN": "This is a {game} skeleton: its mesh only needs the bone convention changed. Use {button} in "
              "the {game} section instead",
        "ZH": "这是 {game} 骨架，网格本身是对的，只需换骨骼约定：请改用 {game} 分区的「{button}」"},
    "mhws.quick.route_mhwi": {
        "EN": "This is an MHWI skeleton: use {button} in the MHWI section instead",
        "ZH": "这是猎人世界骨架：请改用猎人世界分区的「{button}」"},
    "mhws.quick.route_wilds": {
        "EN": "This is already a Wilds skeleton; there is nothing to convert",
        "ZH": "这已经是荒野骨架，不需要转换"},
    "mhws.quick.prepared": {
        "EN": "Source prepared: removed {lods} LOD/shadow meshes and {empties} empties, applied transforms, "
              "cleared the pose of {zeroed}, made the current pose the rest pose, unit scale {unit}",
        "ZH": "来源已准备：删除 {lods} 个 LOD/阴影网格与 {empties} 个空物体，应用变换，清零 {zeroed} 的姿态，"
              "当前姿态已设为静置姿态，单位缩放 {unit}"},
    "mhws.quick.clavicle_raised": {
        "EN": "Raised the clavicles' children by {deg}°: {bones}", "ZH": "锁骨子骨已上抬 {deg}°：{bones}"},
    "mhws.quick.rest_pose_unusable": {
        "EN": "This skeleton's rest pose is far from its current pose: the real skeleton is in the pose. Apply "
              "the pose as the rest pose (baking the meshes) first, or clear the pose if it is not wanted",
        "ZH": "这具骨架的静置姿态与当前姿态相差很大，真正的骨架在当前姿态里。请先把当前姿态应用为静置姿态"
              "（同时烘焙网格），或在不需要这个姿态时清空它"},
    "mhws.quick.materials_desc": {
        "EN": "Generate mdf2 materials and textures from the bundled presets for every material that has none "
              "yet. The slowest step; run it again after adding materials",
        "ZH": "用自带的预制材质，给还没有 mdf2 的每个材质生成 mdf2 与贴图。这是最费时的一步；新增材质后再运行一次"},
    "mhws.quick.materials_done": {"EN": "{n} materials generated", "ZH": "已生成 {n} 个材质"},
    "mhws.quick.materials_first": {
        "EN": "{n} materials have no mdf2 yet ({names}): run Generate Materials first",
        "ZH": "{n} 个材质还没有 mdf2（{names}）：请先运行「生成材质」"},
    "mhws.quick.export_desc": {
        "EN": "Bind the model and its generated materials to the chosen armor part and run batch export",
        "ZH": "把模型与生成好的材质绑定到所选防具部位，再批量导出"},
    "mhws.quick.section_material": {"EN": "Materials", "ZH": "材质"},
    "mhws.quick.mode_standard": {"EN": "Generic for all", "ZH": "全部用通用材质"},
    "mhws.quick.mode_auto": {"EN": "Pick by material name", "ZH": "按材质名选"},
    "mhws.quick.material_mode_hint_standard": {
        "EN": "Every material uses the bundled standard preset",
        "ZH": "所有材质都用自带的 standard 预制材质"},
    "mhws.quick.material_mode_hint_auto": {
        "EN": "Hair names use hair, skin/body/face names use skin, the rest standard",
        "ZH": "名字含头发的用 hair，含皮肤/身体/脸的用 skin，其余用 standard"},
    "mhws.quick.opt_toon": {
        "EN": "Toon shading (emissive = base colour)", "ZH": "卡通着色（自发光取颜色贴图）"},
    "mhws.quick.section_export": {"EN": "Export", "ZH": "导出"},
    "mhws.quick.opt_part": {"EN": "Part", "ZH": "部位"},
    "mhws.quick.opt_bind_physics": {
        "EN": "Bind the chain2 / clsp collection too (when there is exactly one)",
        "ZH": "同时绑定 chain2 / clsp 集合（场景里只有一个时）"},
    "mhws.quick.convert_first": {
        "EN": "Run One-Click Convert Wilds Model first", "ZH": "请先运行「一键转换荒野模型」"},
    "mhws.quick.materials_failed": {
        "EN": "{n} materials failed to generate (see the console)", "ZH": "{n} 个材质生成失败（见控制台）"},
    "mhws.quick.materials_unresolved": {
        "EN": "{n} texture channels were not found and fell back to defaults",
        "ZH": "{n} 个贴图通道没找到来源，已用默认值"},
    "mhws.quick.ws_desc": {
        "EN": "Fill in the project folder, mod name, armor slot and export choices once; the later steps and the "
              "batch export and generator panels use them without asking again",
        "ZH": "一次填好项目文件夹、Mod 名、装备槽位和导出选项；后面的步骤以及批量导出、生成器面板都直接使用，不再询问"},
    "mhws.quick.ws_title": {"EN": "Mod Workspace", "ZH": "Mod 工作区"},
    "mhws.quick.ws_section_mod": {"EN": "Mod", "ZH": "Mod"},
    "mhws.quick.ws_mods_dir": {"EN": "Project folder", "ZH": "项目文件夹"},
    "mhws.quick.ws_mod_name": {"EN": "Mod name", "ZH": "Mod 名"},
    "mhws.quick.ws_root_preview": {"EN": "Mod Root: {path}", "ZH": "Mod 根目录：{path}"},
    "mhws.quick.ws_root_unset": {
        "EN": "Pick the project location; a folder named after the mod is created in it",
        "ZH": "选择项目位置后，将会用填写的 Mod 名创建单独的文件夹"},
    "mhws.quick.ws_author": {"EN": "Author", "ZH": "作者"},
    "mhws.quick.ws_version": {"EN": "Version", "ZH": "版本"},
    "mhws.quick.ws_description": {"EN": "Description", "ZH": "说明"},
    "mhws.quick.ws_write_modinfo": {"EN": "Write modinfo.ini", "ZH": "写出 modinfo.ini"},
    "mhws.quick.ws_make_zip": {"EN": "Pack a zip after export", "ZH": "导出后打包 zip"},
    "mhws.quick.ws_derived": {
        "EN": "Textures: Art/{tex}   Skeleton: {skel}", "ZH": "贴图：Art/{tex}    骨骼方案：{skel}"},
    "mhws.quick.ws_need_mods_dir": {"EN": "Pick the project folder", "ZH": "请选择项目文件夹"},
    "mhws.quick.ws_need_name": {"EN": "Fill in the mod name", "ZH": "请填写 Mod 名"},
    "mhws.quick.ws_done": {"EN": "Mod workspace: {path}", "ZH": "Mod 工作区：{path}"},
    "mhws.quick.export_units": {"EN": "Export these files:", "ZH": "导出这些文件："},
    "mhws.quick.unit_mesh": {
        "EN": "Mesh (with the bone setup and shape key presets)",
        "ZH": "网格 mesh（连同骨骼方案与形态键预设）"},
    "mhws.quick.unit_mdf2": {"EN": "Materials (mdf2)", "ZH": "材质 mdf2"},
    "mhws.quick.unit_chain": {"EN": "Physics chains (chain2)", "ZH": "物理链 chain2"},
    "mhws.quick.unit_clsp": {"EN": "Colliders (clsp)", "ZH": "碰撞体 clsp"},
    "mhws.quick.export_units_hint": {
        "EN": "Unticked files stay as they are, not blanked; modinfo and the zip are rewritten",
        "ZH": "没勾的文件保持原样，不会被清空；modinfo 与 zip 每次重写"},
    "mhws.quick.export_units_none": {"EN": "Tick at least one file type", "ZH": "至少勾选一种文件"},
    "mhws.quick.zip_done": {"EN": "Packed: {path}", "ZH": "已打包：{path}"},
    "mhws.quick.export_done": {"EN": "Exported to {root}", "ZH": "已导出到 {root}"},

    # ── MHWS_OT_AddFacialBones ───────────────────────────────────────────────
    "mhws.operators.add_facial_bones_desc": {
        "EN": "Graft facial bones from the original Wilds armature onto the current armature; optionally use the "
              "fake-head method to adjust blink amplitude",
        "ZH": "将原版荒野骨架的表情骨骼移植到当前骨架，可选择使用假头法调整眨眼幅度"},
    "mhws.operators.add_facial_bones_label": {"EN": "One-Click Add Facial Bones", "ZH": "一键添加表情骨"},
    "mhws.operators.target_armature_name": {"EN": "Armature", "ZH": "骨架"},
    "mhws.operators.target_armature_desc": {
        "EN": "Select the armature to add facial bones to", "ZH": "选择要添加表情骨的骨架"},
    "mhws.operators.increase_blink_amplitude_name": {
        "EN": "Increase Blink Amplitude (for anime-style models)", "ZH": "增加眨眼幅度（二次元模型用）"},
    "mhws.operators.increase_blink_amplitude_desc": {
        "EN": "Apply the fake-head method to the upper eyelid bones, increasing the deformation amplitude of the "
              "eye-closing motion",
        "ZH": "对上眼皮骨骼使用假头法，增大闭眼动作的形变幅度"},
    "mhws.operators.facial_bones_note": {
        "EN": "Using this feature will clear any existing facial bones!", "ZH": "使用该功能将清除原本存在的表情骨！"},
    "mhws.operators.no_facial_root_bone": {
        "EN": "Facial bone root bone not found in the reference skeleton ({name})",
        "ZH": "参考骨架中未找到表情骨根骨骼 ({name})"},
    "mhws.operators.blink_amplitude_added": {
        "EN": "; blink amplitude increased on {n} side(s)", "ZH": "，{n} 侧已增加眨眼幅度"},

    # ── MHWS_OT_OptimizeSkeleton ─────────────────────────────────────────────
    "mhws.operators.optimize_skeleton_desc": {
        "EN": "Adjust bone positions for the in-game leg IK: Instep and Toe go to the vanilla offsets from Foot "
              "(Instep 8 cm forward and 2 cm inward, Toe 13.5 cm forward and 0.5 cm inward, both at height "
              "0.028, with the foot mesh's lowest point at Z = 0); Knee goes to the knee joint with Shin 1 cm below it, both lose any "
              "sideways offset from the Thigh–Foot line, and a forward offset over 1 cm is cut to 1 cm and "
              "reported. Also places Neck_1, Spine_1, Spine_2 and Spine_0. Not recommended for "
              "non-anime-style models",
        "ZH": "按游戏内腿部 IK 调整骨位：Instep、Toe 放在 Foot 前方的原版位置（Instep 前 8 cm、向内 2 cm，"
              "Toe 前 13.5 cm、向内 0.5 cm，高度均为 0.028，脚部网格的最低点应在 Z = 0）；Knee 放到膝关节，Shin 在其下 1 cm，"
              "两者去掉相对 Thigh–Foot 连线的侧向偏移，前向偏移超过 1 cm 时截到 1 cm 并在报告中列出。"
              "另调整 Neck_1、Spine_1、Spine_2、Spine_0 的位置。非二次元模型不建议使用"},
    "mhws.operators.optimize_skeleton_label": {"EN": "Optimize Wilds Skeleton", "ZH": "优化荒野骨架"},
    "mhws.operators.optimize_skeleton_done": {
        "EN": "Wilds skeleton optimization complete", "ZH": "荒野骨架优化完成"},
    "mhws.operators.optimize_skeleton_knee_clamped": {
        "EN": "{side} knee forward offset cut to 10 mm (was {bones})",
        "ZH": "{side} 膝前向偏移截到 10 mm（原为 {bones}）"},

    # ── MHWS_OT_OptimizeAuxBones ─────────────────────────────────────────────
    "mhws.operators.optimize_aux_bones_desc": {
        "EN": "Snap all HJ auxiliary bones to their corresponding base bone positions (twist-type bones use "
              "limb-segment midpoints), and transfer body weights to the primary auxiliary bones. This usually "
              "makes motion in these areas more natural",
        "ZH": "将全部 HJ 辅助骨吸附到对应基础骨位置（扭转类取肢段中点），并把身体权重转移至主要辅助骨。通常能让这些部位的运动更自然"},
    "mhws.operators.optimize_aux_bones_label": {
        "EN": "Optimize Auxiliary Bones & Weights", "ZH": "优化辅助骨骼及权重"},
    "mhws.operators.optimize_aux_bones_done": {
        "EN": "Done: {moved} auxiliary bone(s) snapped, {renamed} vertex group(s) had weights transferred",
        "ZH": "完成：{moved} 根辅助骨已吸附，{renamed} 个顶点组已转移权重"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhws/batch_export.py
    # ══════════════════════════════════════════════════════════════════════

    # ── MHWS_PARTS labels (draw-site lookup, keyed by part id) ─────────────
    "mhws.batch_export.part_arm":    {"EN": "Arm",    "ZH": "手臂"},
    "mhws.batch_export.part_body":   {"EN": "Body",   "ZH": "身体"},
    "mhws.batch_export.part_helmet": {"EN": "Helmet", "ZH": "头盔"},

    "mhws.batch_export.variant_ff": {"EN": "Female Hunter (Female Set)", "ZH": "女猎 (女套)"},
    "mhws.batch_export.variant_fm": {"EN": "Female Hunter (Male Set)",   "ZH": "女猎 (男套)"},
    "mhws.batch_export.variant_mf": {"EN": "Male Hunter (Female Set)",   "ZH": "男猎 (女套)"},
    "mhws.batch_export.variant_mm": {"EN": "Male Hunter (Male Set)",    "ZH": "男猎 (男套)"},
    "mhws.batch_export.part_leg":    {"EN": "Leg",    "ZH": "腿"},
    "mhws.batch_export.part_waist":  {"EN": "Waist",  "ZH": "腰"},

    # ── Dynamic EnumProperty item fallbacks (get_mhws_schemes_callback /
    #    get_mhws_armor_callback; already callbacks, just wrap literals) ────

    # ── Bonesystem export ────────────────────────────────────────────────────
    "mhws.batch_export.bonesystem_fill_name": {
        "EN": "Bonesystem: please fill in the FBXSkel definition name", "ZH": "Bonesystem: 请填写 FBXSkel 定义名"},
    "mhws.batch_export.bonesystem_select_armature": {
        "EN": "Bonesystem: please select an armature object", "ZH": "Bonesystem: 请选择一个骨架对象"},
    "mhws.batch_export.bonesystem_ref_not_found": {
        "EN": "Bonesystem: reference skeleton file not found: {path}", "ZH": "Bonesystem: 找不到参考骨架文件: {path}"},
    "mhws.batch_export.bonesystem_done": {
        "EN": "Bonesystem complete: {fbxskel}.fbxskel.7 / {json}.json",
        "ZH": "Bonesystem 完成: {fbxskel}.fbxskel.7 / {json}.json"},
    "mhws.batch_export.bonesystem_failed": {"EN": "Bonesystem failed: {err}", "ZH": "Bonesystem 失败: {err}"},

    # ── Lua Bone System export ───────────────────────────────────────────────
    "mhws.batch_export.lua_bone_select_armature": {
        "EN": "Lua Bone System: please select an armature object", "ZH": "Lua Bone System: 请选择一个骨架对象"},
    "mhws.batch_export.lua_bone_export_done": {
        "EN": "Lua Bone System complete: {name} ({missing} joint(s) not found, written as zero; "
              "{head} head file(s) written)",
        "ZH": "Lua Bone System 完成: {name} (缺失 {missing} 根骨骼, 已写为 0; 头部文件写入 {head} 个)"},

    # ── MHWS_OT_BatchExport ──────────────────────────────────────────────────
    "mhws.batch_export.batch_export_desc": {"EN": "MHWs armor batch export", "ZH": "MHWs 装备批量导出"},
    "mhws.batch_export.re_mesh_not_installed_cleanup_skip": {
        "EN": "RE Mesh Editor not installed, skipping pre-export cleanup", "ZH": "RE Mesh Editor 未安装，跳过导出前清理"},
    "mhws.batch_export.cannot_load_armor_pack": {"EN": "Could not load the armor pack", "ZH": "无法加载装备包"},
    "mhws.batch_export.select_armor_set_first": {"EN": "Please select an armor set first", "ZH": "请先选择一套装备"},
    "mhws.batch_export.armor_not_found_in_pack": {
        "EN": "Not found in armor pack: {id}", "ZH": "在装备包中未找到: {id}"},
    "mhws.batch_export.armor_no_variant": {
        "EN": "Armor {id} has no variant: {variant}", "ZH": "装备 {id} 没有变体: {variant}"},
    "mhws.batch_export.done_with_fail": {
        "EN": "Done: exported {export}, failed {fail}, skipped {skip}",
        "ZH": "完成: 导出 {export}, 失败 {fail}, 跳过 {skip}"},
    "mhws.batch_export.done": {
        "EN": "Done: exported {export}, skipped {skip}", "ZH": "完成: 导出 {export}, 跳过 {skip}"},

    # ── MHWS_OT_SetNativesRoot ───────────────────────────────────────────────
    "mhws.batch_export.set_natives_root_desc": {
        "EN": "Select the MHWs Mod root directory (parent of natives). If the selected folder is itself named "
              "natives, its parent is used automatically",
        "ZH": "选择 MHWs Mod 根目录（natives 的上级）。若选中的文件夹本身名为 natives，自动取其上级"},

    # ── MHWS_OT_BonesystemSettings ───────────────────────────────────────────
    "mhws.batch_export.bonesystem_settings_desc": {
        "EN": "Adjust Bonesystem JSON export parameters", "ZH": "调整 Bonesystem JSON 导出参数"},
    "mhws.batch_export.bonesystem_settings_label": {
        "EN": "Bonesystem Export Settings", "ZH": "Bonesystem 导出设置"},
    "mhws.batch_export.hide_options": {"EN": "Hide Options:", "ZH": "隐藏选项:"},
    "mhws.batch_export.bind_options": {"EN": "Bind Options:", "ZH": "绑定选项:"},
    "mhws.batch_export.bind_part":    {"EN": "Bind Part:", "ZH": "绑定部位:"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhws/batch_export_ui.py
    # ══════════════════════════════════════════════════════════════════════

    "mhws.batch_export_ui.pick_armor_desc": {
        "EN": "Search and select armor (avoids the dropdown overflowing the screen when there are too many armors)",
        "ZH": "搜索并选择装备（避免装备过多时下拉表溢出屏幕）"},
    "mhws.batch_export_ui.batch_export_dialog_desc": {
        "EN": "MHWs armor batch export dialog", "ZH": "MHWs 装备批量导出对话框"},
    "mhws.batch_export_ui.select_armor_to_configure": {
        "EN": "Select an armor to configure bindings", "ZH": "请选择装备以配置绑定"},
    "mhws.batch_export.lua_bone_skipped_both": {
        "EN": "Bonesystem and Lua Bone System cannot both be used; only Bonesystem was exported",
        "ZH": "Bonesystem 与 Lua Bone System 不能同时使用，本次只导出了 Bonesystem"},
    "mhws.batch_export_ui.use_bonesystem_label": {
        "EN": "Use Standalone-Skeleton Bonesystem", "ZH": "使用独立骨骼Bonesystem（踩蘑菇）"},
    "mhws.batch_export_ui.armature_label": {"EN": "Armature", "ZH": "骨架"},
    "mhws.batch_export_ui.fbxskel_name_label": {"EN": "FBXSkel Name", "ZH": "FBXSkel 名"},
    "mhws.batch_export_ui.use_lua_bone_system_label": {"EN": "Use Lua Bone System", "ZH": "使用 Lua Bone System"},
    "mhws.batch_export_ui.lua_bone_head_label": {"EN": "Head", "ZH": "头部"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhws/batch_import.py
    # ══════════════════════════════════════════════════════════════════════

    "mhws.batch_import.scan_desc": {
        "EN": "Scan the armor pack against the Mod Root and list files found on disk",
        "ZH": "按装备包在 Mod Root 中扫描，列出磁盘上实际存在的文件"},
    "mhws.batch_import.set_mod_root_first": {
        "EN": "Please set the Mod Root directory first (the parent folder of natives)",
        "ZH": "请先设置 Mod Root 目录（natives 的上级文件夹）"},
    "mhws.batch_import.no_files_found": {"EN": "No files found", "ZH": "未找到任何文件"},
    "mhws.batch_import.scan_done": {"EN": "Found {n} file(s)", "ZH": "已找到 {n} 个文件"},
    "mhws.batch_import.toggle_group_desc": {"EN": "Expand/collapse this armor set", "ZH": "展开/折叠该装备"},
    "mhws.batch_import.select_group_desc": {
        "EN": "Select/deselect all files in this armor set", "ZH": "选中/取消选中该装备的所有文件"},
    "mhws.batch_import.select_all_desc": {
        "EN": "Select/deselect all files", "ZH": "选中/取消选中全部文件"},
    "mhws.batch_import.mesh_editor_missing": {
        "EN": "RE Mesh Editor not installed, cannot import", "ZH": "未安装 RE Mesh Editor，无法导入"},
    "mhws.batch_import.no_items_selected": {"EN": "No files selected", "ZH": "未选中任何文件"},
    "mhws.batch_import.batch_import_desc": {"EN": "MHWs armor batch import", "ZH": "MHWs 装备批量导入"},
    "mhws.batch_import.done": {
        "EN": "Done: imported {ok}, skipped {skip}", "ZH": "完成: 导入 {ok}, 跳过 {skip}"},
    "mhws.batch_import.done_with_fail": {
        "EN": "Done: imported {ok}, failed {fail}, skipped {skip}",
        "ZH": "完成: 导入 {ok}, 失败 {fail}, 跳过 {skip}"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhws/batch_import_ui.py
    # ══════════════════════════════════════════════════════════════════════

    "mhws.batch_import_ui.dialog_desc": {
        "EN": "MHWs armor batch import dialog", "ZH": "MHWs 装备批量导入对话框"},
    "mhws.batch_import_ui.scan_btn": {"EN": "Scan", "ZH": "扫描"},
    "mhws.batch_import_ui.click_scan_hint": {
        "EN": "Click Scan to look for importable files", "ZH": "点击扫描以查找可导入的文件"},
    "mhws.batch_import_ui.set_mod_root_hint": {
        "EN": "Please set Mod Root first, then click Scan", "ZH": "请先设置 Mod Root，再点击扫描"},
    "mhws.batch_import_ui.deselect_all": {"EN": "Deselect All", "ZH": "取消全选"},
    "mhws.batch_import_ui.selected_count": {
        "EN": "{enabled}/{total} selected", "ZH": "已选 {enabled}/{total}"},
    # ══════════════════════════════════════════════════════════════════════
    # games/mhws/mdf_generator.py
    # ══════════════════════════════════════════════════════════════════════

    "mhws.mdf_generator.use_toon_name": {"EN": "Use Toon Shading", "ZH": "使用三渲二"},
    "mhws.mdf_generator.use_toon_desc": {
        "EN": "Skip emissive texture processing; set the emissive slot path the same as the base color slot",
        "ZH": "跳过自发光贴图处理，将自发光槽位路径设为与基础色槽位相同"},
    "mhws.mdf_generator.skip_textures_name": {"EN": "Material Only", "ZH": "仅生成材质"},
    "mhws.mdf_generator.skip_textures_desc": {
        "EN": "Skip texture composition/conversion; only create the material definition and fill in texture paths",
        "ZH": "跳过贴图合成与转换，仅创建材质定义并填入贴图路径"},
    "mhws.mdf_generator.use_ao_desc": {
        "EN": "Manually specify an AO texture (Blender has no built-in AO node)",
        "ZH": "手动指定 AO 贴图 (Blender 无内置 AO 节点)"},
    "mhws.mdf_generator.ao_image_desc": {"EN": "AO texture path", "ZH": "AO 贴图路径"},
    "mhws.mdf_generator.flip_normal_g_name": {"EN": "Normal OpenGL -> DirectX", "ZH": "法线 OpenGL → DirectX"},
    "mhws.mdf_generator.flip_normal_g_desc": {
        "EN": "When enabled, connected OpenGL normal maps are converted directly to DX format, without needing to "
              "manually flip the G channel in the shader",
        "ZH": "启用后，将连接的 OpenGL 法线贴图直接转为 DX 格式，不再需要在着色器内手动进行 G 通道反相"},
    "mhws.mdf_generator.select_same_material_desc": {
        "EN": "Select all mesh objects in the Mesh Collection using the current material (stage 2: smart filter)",
        "ZH": "选中 Mesh Collection 中所有使用当前材质的网格物体（阶段二：智能筛选）"},
    "mhws.mdf_generator.select_mesh_collection_first": {
        "EN": "Please select a Mesh Collection first", "ZH": "请先选择 Mesh Collection"},
    "mhws.mdf_generator.selected_meshes_report": {
        "EN": "{count} mesh(es) using '{mat}' selected (including itself, {total} total)",
        "ZH": "已选中 {count} 个使用 '{mat}' 的网格（含自身共 {total} 个）"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhws/mdf_generator_ui.py
    # ══════════════════════════════════════════════════════════════════════

    "mhws.mdf_generator_ui.dialog_desc": {
        "EN": "MDF2 Generator — creates MDF2 + textures from Blender mesh materials. Requires an existing mesh "
              "collection with a Principled BSDF wired up in the material",
        "ZH": "MDF2 Generator — 从 Blender 网格材质创建 MDF2 + 贴图。需要有现成的 mesh 集合，并在材质里连好 Principled BSDF"},
    "mhws.mdf_generator_ui.preset_dir_not_found": {
        "EN": "RE Mesh Editor MHWILDS preset directory not found", "ZH": "未找到 RE Mesh Editor MHWILDS 预设目录"},
    "mhws.mdf_generator_ui.select_mesh_collection_hint": {
        "EN": "Select a mesh collection, then click Refresh", "ZH": "选择网格集合后点击刷新"},
    "mhws.mdf_generator_ui.node_tree_analysis": {
        "EN": "Node Tree Analysis (texture source strategy)", "ZH": "节点树分析 (贴图来源策略)"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhws/mdf_tex_processor_ui.py
    # ══════════════════════════════════════════════════════════════════════

    "mhws.mdf_tex_processor_ui.dialog_desc": {
        "EN": "MDF2 Processor — process textures on top of existing MDF2 materials. Requires an existing, "
              "properly named MDF2 collection",
        "ZH": "MDF2 处理器 — 在已有 MDF2 材质的基础上处理贴图。需要有现成的已起好名字的 MDF2 集合"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhws/mdf_material_convert.py
    # ══════════════════════════════════════════════════════════════════════

    "mhws.mdf_material_convert.dialog_desc": {
        "EN": "Convert the selected MDF material object(s) to a different RE Mesh Editor preset material, "
              "migrating custom texture paths (and optionally params)",
        "ZH": "将选中的 MDF 材质物体转换为另一个 RE Mesh Editor 预设材质，迁移自定义贴图路径 (可选连带参数)"},

    # ══════════════════════════════════════════════════════════════════════
    # games/mhws/shader_defs.py — packed shader sockets
    #
    # These become node group socket descriptions (tooltips), which are baked
    # into the datablock when the group is first built. Switching language
    # therefore does not retranslate an already-built group; it only affects
    # groups created afterwards.
    # ══════════════════════════════════════════════════════════════════════

    "mhws.shader_defs.panel_slots_weapon": {
        "EN": "Game Slots (packed) — Weapon", "ZH": "游戏槽位 (打包) — 武器"},
    "mhws.shader_defs.panel_slots_basic": {
        "EN": "Game Slots (packed) — Basic", "ZH": "游戏槽位 (打包) — 通用"},

    "mhws.shader_defs.nrro": {
        "EN": "NormalRoughnessOcclusionMap — R roughness, G/A hemi-octahedral normal, B AO",
        "ZH": "NormalRoughnessOcclusionMap — R 粗糙度, G/A 半八面体编码法线, B 环境光遮蔽"},
    "mhws.shader_defs.atos": {
        "EN": "AlphaTranslucentOcclusionSSSMap — R alpha (real opacity), B AO",
        "ZH": "AlphaTranslucentOcclusionSSSMap — R 透明度 (真正的不透明度), B 环境光遮蔽"},
    "mhws.shader_defs.basealpha": {
        "EN": "BaseAlphaMap — RGB base colour, A real opacity. Hair's equivalent of "
              "BaseDielectricMap (hair is not metallic, so no inverted-alpha slot is needed)",
        "ZH": "BaseAlphaMap — RGB 基础色, A 为真实透明度。是毛发用来代替 BaseDielectricMap 的槽位"
              "（毛发不是金属，不需要反转 Alpha 表示金属度）"},

    # ── Secondary slots: no composition recipe, carried through untouched so
    # an existing image on the slot survives the round trip to the exporter.
    "mhws.shader_defs.mp_noise": {
        "EN": "MP_noise — a shared noise mask used by several VFX blends; carried for "
              "export, not used by the preview",
        "ZH": "MP_noise — 多个 VFX 混合共用的噪声遮罩；仅为导出保留，预览不使用"},
    "mhws.shader_defs.wind_effect_volumemap": {
        "EN": "Wind_Effect_VolumeMap — wind/cloth simulation volume texture; carried for "
              "export, not used by the preview",
        "ZH": "Wind_Effect_VolumeMap — 风力/布料模拟体积贴图；仅为导出保留，预览不使用"},
    "mhws.shader_defs.noisemap": {
        "EN": "noisemap — generic noise texture used by several effects; carried for "
              "export, not used by the preview",
        "ZH": "noisemap — 多个效果共用的通用噪声贴图；仅为导出保留，预览不使用"},
    "mhws.shader_defs.detailmaskmap": {
        "EN": "DetailMaskMap — masks in the four Detail_ALBD/NRRH layers; carried for "
              "export, not used by the preview",
        "ZH": "DetailMaskMap — 用来遮罩混合四组 Detail_ALBD/NRRH 细节层；仅为导出保留，预览不使用"},
    "mhws.shader_defs.detail_albd_r": {
        "EN": "Detail_ALBD_R — a detail-layer colour texture, masked in by "
              "DetailMaskMap.R; carried for export, not used by the preview",
        "ZH": "Detail_ALBD_R — 细节层颜色贴图，由 DetailMaskMap.R 控制遮罩；仅为导出保留，预览不使用"},
    "mhws.shader_defs.detail_albd_g": {
        "EN": "Detail_ALBD_G — a detail-layer colour texture, masked in by "
              "DetailMaskMap.G; carried for export, not used by the preview",
        "ZH": "Detail_ALBD_G — 细节层颜色贴图，由 DetailMaskMap.G 控制遮罩；仅为导出保留，预览不使用"},
    "mhws.shader_defs.detail_albd_b": {
        "EN": "Detail_ALBD_B — a detail-layer colour texture, masked in by "
              "DetailMaskMap.B; carried for export, not used by the preview",
        "ZH": "Detail_ALBD_B — 细节层颜色贴图，由 DetailMaskMap.B 控制遮罩；仅为导出保留，预览不使用"},
    "mhws.shader_defs.detail_albd_a": {
        "EN": "Detail_ALBD_A — a detail-layer colour texture, masked in by "
              "DetailMaskMap.A; carried for export, not used by the preview",
        "ZH": "Detail_ALBD_A — 细节层颜色贴图，由 DetailMaskMap.A 控制遮罩；仅为导出保留，预览不使用"},
    "mhws.shader_defs.detail_nrrh_r": {
        "EN": "Detail_NRRH_R — a detail-layer normal/roughness texture, masked in by "
              "DetailMaskMap.R; carried for export, not used by the preview",
        "ZH": "Detail_NRRH_R — 细节层法线/粗糙度贴图，由 DetailMaskMap.R 控制遮罩；仅为导出保留，预览不使用"},
    "mhws.shader_defs.detail_nrrh_g": {
        "EN": "Detail_NRRH_G — a detail-layer normal/roughness texture, masked in by "
              "DetailMaskMap.G; carried for export, not used by the preview",
        "ZH": "Detail_NRRH_G — 细节层法线/粗糙度贴图，由 DetailMaskMap.G 控制遮罩；仅为导出保留，预览不使用"},
    "mhws.shader_defs.detail_nrrh_b": {
        "EN": "Detail_NRRH_B — a detail-layer normal/roughness texture, masked in by "
              "DetailMaskMap.B; carried for export, not used by the preview",
        "ZH": "Detail_NRRH_B — 细节层法线/粗糙度贴图，由 DetailMaskMap.B 控制遮罩；仅为导出保留，预览不使用"},
    "mhws.shader_defs.detail_nrrh_a": {
        "EN": "Detail_NRRH_A — a detail-layer normal/roughness texture, masked in by "
              "DetailMaskMap.A; carried for export, not used by the preview",
        "ZH": "Detail_NRRH_A — 细节层法线/粗糙度贴图，由 DetailMaskMap.A 控制遮罩；仅为导出保留，预览不使用"},
    "mhws.shader_defs.panoramamap": {
        "EN": "PanoramaMap — reflection/environment panorama texture; carried for "
              "export, not used by the preview",
        "ZH": "PanoramaMap — 反射/环境全景贴图；仅为导出保留，预览不使用"},
    "mhws.shader_defs.vectoremitmap": {
        "EN": "VectorEmitMap — particle emission vector field; carried for export, not "
              "used by the preview",
        "ZH": "VectorEmitMap — 粒子发射矢量场贴图；仅为导出保留，预览不使用"},
    "mhws.shader_defs.colorlayer_maskmap": {
        "EN": "ColorLayer_MaskMap — colour-layer blend mask; carried for export, not "
              "used by the preview",
        "ZH": "ColorLayer_MaskMap — 颜色层混合遮罩；仅为导出保留，预览不使用"},
    "mhws.shader_defs.vfx_texture2d": {
        "EN": "VFX_Texture2D — a VFX shader's 2D texture input; carried for export, "
              "not used by the preview",
        "ZH": "VFX_Texture2D — VFX 着色器的 2D 贴图输入；仅为导出保留，预览不使用"},
    "mhws.shader_defs.vfx_texture3d": {
        "EN": "VFX_Texture3D — a VFX shader's 3D texture input; carried for export, "
              "not used by the preview",
        "ZH": "VFX_Texture3D — VFX 着色器的 3D 贴图输入；仅为导出保留，预览不使用"},
    "mhws.shader_defs.gpuwind_maskmap": {
        "EN": "GpuWind_MaskMap — GPU wind simulation mask; carried for export, not "
              "used by the preview",
        "ZH": "GpuWind_MaskMap — GPU 风力模拟遮罩；仅为导出保留，预览不使用"},
    "mhws.shader_defs.skinmap": {
        "EN": "SkinMap — a subsurface/skin-shading lookup texture. No PBR recipe and no "
              "vanilla default exists for this slot, so it is left at the plugin's own "
              "bundled placeholder unless overridden",
        "ZH": "SkinMap — 次表面/皮肤着色查找贴图。这个槽位没有 PBR 合成方案，也没有官方默认贴图，"
              "除非手动覆盖，否则使用插件内置的占位贴图"},
    "mhws.shader_defs.blendnormalmap": {
        "EN": "BlendNormalMap — a secondary blend normal map. No PBR recipe and no "
              "vanilla default exists for this slot, so it is left at the plugin's own "
              "bundled placeholder unless overridden",
        "ZH": "BlendNormalMap — 附加混合法线贴图。这个槽位没有 PBR 合成方案，也没有官方默认贴图，"
              "除非手动覆盖，否则使用插件内置的占位贴图"},
    "mhws.shader_defs.hairflowmap": {
        "EN": "HairFlowMap — hair strand flow-direction map; carried for export, not "
              "used by the preview",
        "ZH": "HairFlowMap — 毛发流向贴图；仅为导出保留，预览不使用"},
    "mhws.shader_defs.hair_height_specmask_shift_map": {
        "EN": "Hair_Height_SpecMask_Shift_Map — hair height/specular-shift mask; "
              "carried for export, not used by the preview",
        "ZH": "Hair_Height_SpecMask_Shift_Map — 毛发高度/高光偏移遮罩；仅为导出保留，预览不使用"},
    "mhws.shader_defs.hairovermap": {
        "EN": "HairOverMap — hair overlay/highlight map; carried for export, not used "
              "by the preview",
        "ZH": "HairOverMap — 毛发叠加/高光贴图；仅为导出保留，预览不使用"},
    "mhws.shader_defs.multiblend_albdmap": {
        "EN": "MultiBlend_ALBDMap — a secondary colour layer for the Basic material's "
              "own multi-blend system; carried for export, not used by the preview",
        "ZH": "MultiBlend_ALBDMap — 通用材质自带多层混合系统的第二颜色层；仅为导出保留，预览不使用"},
    "mhws.shader_defs.multiblend_nrmmap": {
        "EN": "MultiBlend_NRMMap — a secondary normal layer for the Basic material's "
              "own multi-blend system; carried for export, not used by the preview",
        "ZH": "MultiBlend_NRMMap — 通用材质自带多层混合系统的第二法线层；仅为导出保留，预览不使用"},

    "mhws.shader_defs.pbr_base_color": {
        "EN": "Base colour. Multiplied with BaseDielectricMap",
        "ZH": "基础色。与 BaseDielectricMap 相乘"},
    "mhws.shader_defs.pbr_alpha": {
        "EN": "Alpha. Multiplied with AlphaTranslucentOcclusionSSSMap.R, the slot that "
              "actually carries opacity (BaseDielectricMap's alpha is metallic, not opacity)",
        "ZH": "透明度。与 AlphaTranslucentOcclusionSSSMap.R 相乘——真正带不透明度的是这个槽位，"
              "不是 BaseDielectricMap 的 Alpha (那个是金属度)"},
    "mhws.shader_defs.pbr_roughness": {
        "EN": "Roughness. Multiplied with NormalRoughnessOcclusionMap.R",
        "ZH": "粗糙度。与 NormalRoughnessOcclusionMap.R 相乘"},
    "mhws.shader_defs.pbr_metallic": {
        "EN": "Metallic. Added to BaseDielectricMap's inverted alpha (1 - alpha)",
        "ZH": "金属度。与 BaseDielectricMap 反转后的 Alpha (1 - alpha) 相加"},
    "mhws.shader_defs.pbr_ao": {
        "EN": "Ambient occlusion, multiplied into base colour for preview. Unlike MHWI this "
              "genuinely exports: both NormalRoughnessOcclusionMap.B and "
              "AlphaTranslucentOcclusionSSSMap.B carry it",
        "ZH": "环境光遮蔽，预览时正片叠底到基础色上。和 MHWI 不同，这个是真的能导出的——"
              "NormalRoughnessOcclusionMap.B 和 AlphaTranslucentOcclusionSSSMap.B 都会带上它"},
    "mhws.shader_defs.pbr_cavity": {
        "EN": "Cavity. Multiplicative, like Roughness/AO. No MHWS slot here "
              "supplies real cavity data (RE4/RE9 do), so this is preview-only "
              "for now",
        "ZH": "Cavity。像粗糙度/AO 一样是乘法组合。MHWS 这边目前没有槎位携带真实 "
              "Cavity 数据（RE4/RE9 有），暂时只用于预览"},
    "mhws.shader_defs.pbr_emission": {
        "EN": "Emission colour. Added to EmissiveMap",
        "ZH": "自发光颜色。与 EmissiveMap 相加"},
    "mhws.shader_defs.pbr_normal": {
        "EN": "Normal map texture — plug the image in directly, no Normal Map "
              "node needed. Its deviation from flat is added to "
              "NormalRoughnessOcclusionMap's decoded normal",
        "ZH": "法线贴图 —— 直接连图片即可，不需要 Normal Map 节点。"
              "其相对平面的偏移量会和 NormalRoughnessOcclusionMap 解码出的法线相加"},
    "mhws.shader_defs.pbr_translucency": {
        "EN": "Translucency. Additive, like Metallic. AlphaTranslucentOcclusionSSSMap.G "
              "genuinely carries this, but Principled has no matching input "
              "(this is not the same as Subsurface Scattering, which needs "
              "radius data this module does not have) -- exports correctly, "
              "the preview does not attempt to show it",
        "ZH": "透光 (Translucency)。像金属度一样是加法组合。"
              "AlphaTranslucentOcclusionSSSMap.G 真的携带这个数据，但 Principled "
              "没有对应输入（这跟次表面散射不是一回事，那个需要半径数据，这里没有）——"
              "能正确导出，只是预览不会体现"},
    "mhws.shader_defs.fxmap": {
        "EN": "FxMap — secondary effect mask; carried for export, not used by the preview",
        "ZH": "FxMap — 附加特效遮罩；仅为导出保留，预览不使用"},

    # Feature-mask channels (games/mhws/mdf_tex_processor.py, MHWS_FEATURE_CHANNELS)
    "mhws.feature.color_area1": {"EN": "Colour area 1", "ZH": "着色区域 1"},
    "mhws.feature.color_area2": {"EN": "Colour area 2", "ZH": "着色区域 2"},
    "mhws.feature.color_area3": {"EN": "Colour area 3 (rarely used)", "ZH": "着色区域 3（少用）"},
    "mhws.feature.detail_r": {"EN": "Detail set R area", "ZH": "细节 R 组区域"},
    "mhws.feature.detail_g": {"EN": "Detail set G area", "ZH": "细节 G 组区域"},
    "mhws.feature.detail_b": {"EN": "Detail set B area", "ZH": "细节 B 组区域"},
    "mhws.feature.detail_a": {"EN": "Detail set A area", "ZH": "细节 A 组区域"},
    "mhws.feature.fur_dir1": {"EN": "Fur direction, layer 1", "ZH": "毛发方向（第 1 层）"},
    "mhws.feature.fur_dir2": {"EN": "Fur direction, layer 2", "ZH": "毛发方向（第 2 层）"},
    "mhws.feature.fur_presence": {"EN": "Fur presence", "ZH": "毛发分布"},
    "mhws.feature.hair_height": {"EN": "Hair height", "ZH": "毛发高度"},
    "mhws.feature.hair_spec_mask": {"EN": "Highlight mask", "ZH": "高光遮罩"},
    "mhws.feature.hair_shift": {"EN": "Highlight shift", "ZH": "高光偏移"},
    "mhws.feature.hair_flow": {"EN": "Hair direction (one RG image)", "ZH": "毛发走向（一张 RG 图）"},
    "mhws.feature.fade_alpha": {"EN": "Fade", "ZH": "渐隐"},
    "mhws.feature.top_mask": {"EN": "Top-cover mask", "ZH": "顶部覆盖遮罩"},
}
