"""Strings for games/oni/.

Covers: games/oni/operators.py, mdf_tex_processor_ui.py, mdf_generator.py,
mdf_generator_ui.py, mdf_material_convert.py, shader_defs.py.

Key naming convention: "oni.<file_without_.py>.<short_purpose>".
"""

STRINGS = {
    "oni.operators.add_facial_bones_desc": {
        "EN": "Graft the facial bones from the vanilla head skeleton onto the current skeleton",
        "ZH": "将原版头部骨架的表情骨移植到当前骨架"},
    "oni.operators.facial_bones_warning": {
        "EN": "Using this feature will clear any existing facial bones!", "ZH": "使用该功能将清除原本存在的表情骨！"},
    "oni.operators.facial_target_armature": {"EN": "Skeleton", "ZH": "骨架"},
    "oni.operators.facial_no_reference": {
        "EN": "Select a reference character (add the file to assets/reference_skeletons/oni_face/)",
        "ZH": "请选择参考角色（添加文件到 assets/reference_skeletons/oni_face/）"},
    "oni.operators.facial_no_head_bone": {
        "EN": "Head bone {bone} not found on the target skeleton; facial bones attach to it",
        "ZH": "目标骨架中未找到头骨 {bone}，表情骨需要挂在它下面"},
    "oni.operators.facial_ref_import_failed": {
        "EN": "Failed to import reference skeleton: {name}", "ZH": "参考骨架导入失败: {name}"},
    "oni.operators.facial_ref_empty": {
        "EN": "No facial bones found under {bone} on the reference skeleton",
        "ZH": "参考骨架中 {bone} 之下没有表情骨"},
    "oni.operators.set_natives_root_desc": {
        "EN": "Select the Onimusha mod root folder (the parent of natives). If the selected "
              "folder is itself named natives, its parent is used automatically",
        "ZH": "选择鬼武者 Mod 根目录（natives 的上级）。若选中的文件夹本身名为 natives，自动取其上级"},

    # games/oni/mdf_tex_processor_ui.py
    "oni.mdf_tex_processor_ui.dialog_desc": {
        "EN": "MDF2 + Tex Processor — process textures on top of an existing MDF2 material. "
              "Requires an existing, already-named MDF2 collection",
        "ZH": "MDF2 处理器 — 在已有 MDF2 材质的基础上处理贴图。需要有现成的已起好名字的 MDF2 集合"},

    # games/oni/mdf_generator.py
    "oni.mdf_generator.select_same_material_desc": {
        "EN": "Select all mesh objects in the Mesh Collection that use the current material (stage 2: smart filtering)",
        "ZH": "选中 Mesh Collection 中所有使用当前材质的网格物体（阶段二：智能筛选）"},
    "oni.mdf_generator.select_mesh_collection_first": {
        "EN": "Please select a Mesh Collection first", "ZH": "请先选择 Mesh Collection"},
    "oni.mdf_generator.active_object_no_material": {
        "EN": "The active object has no material", "ZH": "激活物体没有材质"},
    "oni.mdf_generator.selected_same_material_done": {
        "EN": "Selected {n} mesh(es) using '{name}' ({total} total including itself)",
        "ZH": "已选中 {n} 个使用 '{name}' 的网格（含自身共 {total} 个）"},

    # games/oni/mdf_generator_ui.py
    "oni.mdf_generator_ui.dialog_desc": {
        "EN": "Onimusha MDF2 Generator — create MDF2 + textures from a Blender mesh's materials. "
              "Requires an existing mesh collection with a Principled BSDF wired up in the materials",
        "ZH": "鬼武者 MDF2 生成器 — 从 Blender 网格材质创建 MDF2 + 贴图。需要有现成的 mesh 集合，并在材质里连好 Principled BSDF"},
    "oni.mdf_generator_ui.preset_dir_not_found": {
        "EN": "Onimusha preset directory not found", "ZH": "未找到鬼武者预设目录"},
    "oni.mdf_generator_ui.select_mesh_then_refresh": {
        "EN": "Select a mesh collection, then click refresh", "ZH": "选择网格集合后点击刷新"},

    # games/oni/mdf_material_convert.py
    "oni.mdf_material_convert.dialog_desc": {
        "EN": "Convert the selected MDF material object(s) to a different preset material, "
              "migrating custom texture paths (and optionally params)",
        "ZH": "将选中的 MDF 材质物体转换为另一个预设材质，迁移自定义贴图路径 (可选连带参数)"},

    # games/oni/shader_defs.py — packed shader sockets (tooltips, baked into
    # the node group when it is first built)
    "oni.shader_defs.panel_slots_weapon": {
        "EN": "Game Slots (packed) — Weapon", "ZH": "游戏槽位 (打包) — 武器"},
    "oni.shader_defs.nrro": {
        "EN": "NormalRoughnessOcclusionMap — R roughness, G/A hemi-octahedral normal, B AO",
        "ZH": "NormalRoughnessOcclusionMap — R 粗糙度, G/A 半八面体编码法线, B 环境光遮蔽"},
    "oni.shader_defs.alpha": {
        "EN": "AlphaMap — opacity, read from R",
        "ZH": "AlphaMap — 不透明度，读 R 通道"},
    "oni.shader_defs.stcm": {
        "EN": "SSSTranslucentCavityDetailMaskMap — R SSS, G translucency, B cavity, "
              "A detail mask (written 0). Cavity darkens the preview; SSS and "
              "translucency are export-only",
        "ZH": "SSSTranslucentCavityDetailMaskMap — R 次表面, G 透光, B 缝隙遮蔽, "
              "A 细节遮罩（写 0）。缝隙遮蔽参与预览；次表面和透光只用于导出"},
    "oni.shader_defs.inert": {
        "EN": "A slot of the vanilla material; carried for export, not used by the preview",
        "ZH": "原版材质的槽位；仅为导出保留，预览不使用"},
    "oni.shader_defs.pbr_base_color": {
        "EN": "Base colour. Multiplied with BaseDielectricMap",
        "ZH": "基础色。与 BaseDielectricMap 相乘"},
    "oni.shader_defs.pbr_alpha": {
        "EN": "Alpha. Multiplied with AlphaMap.R where the material has one",
        "ZH": "透明度。材质有 AlphaMap 时与 AlphaMap.R 相乘"},
    "oni.shader_defs.pbr_roughness": {
        "EN": "Roughness. Multiplied with NormalRoughnessOcclusionMap.R",
        "ZH": "粗糙度。与 NormalRoughnessOcclusionMap.R 相乘"},
    "oni.shader_defs.pbr_metallic": {
        "EN": "Metallic. Added to BaseDielectricMap's inverted alpha (1 - alpha)",
        "ZH": "金属度。与 BaseDielectricMap 反转后的 Alpha (1 - alpha) 相加"},
    "oni.shader_defs.pbr_ao": {
        "EN": "Ambient occlusion. Multiplied with NormalRoughnessOcclusionMap.B",
        "ZH": "环境光遮蔽。与 NormalRoughnessOcclusionMap.B 相乘"},
    "oni.shader_defs.pbr_cavity": {
        "EN": "Cavity. Multiplied with SSSTranslucentCavityDetailMaskMap.B where the "
              "material has one",
        "ZH": "缝隙遮蔽。材质有 SSSTranslucentCavityDetailMaskMap 时与其 B 通道相乘"},
    "oni.shader_defs.pbr_emission": {
        "EN": "Emission colour. Added to EmissiveMap where the material has one",
        "ZH": "自发光颜色。材质有 EmissiveMap 时与其相加"},
    "oni.shader_defs.pbr_normal": {
        "EN": "Normal map texture — plug the image in directly, no Normal Map node "
              "needed. Its deviation from flat is added to NormalRoughnessOcclusionMap's",
        "ZH": "法线贴图 — 直接接图片，不需要 Normal Map 节点。它相对平面的偏移会叠加到 "
              "NormalRoughnessOcclusionMap 的法线上"},
    "oni.shader_defs.pbr_translucency": {
        "EN": "Translucency. Written to SSSTranslucentCavityDetailMaskMap.G; the preview "
              "does not show it",
        "ZH": "透光。写入 SSSTranslucentCavityDetailMaskMap.G；预览不显示"},
}
