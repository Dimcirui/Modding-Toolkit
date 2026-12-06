"""Strings for games/oni/.

Covers: games/oni/operators.py, mdf_tex_processor_ui.py, mdf_generator.py,
mdf_generator_ui.py, mdf_material_convert.py.

Key naming convention: "oni.<file_without_.py>.<short_purpose>".
"""

STRINGS = {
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
}
