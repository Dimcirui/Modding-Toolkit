"""Strings for the cross-game port's bone mapping and its lossy-step approval
(core/port_mapping.py, core/mesh_port_ops.py).

Kept in a file of its own and merged into the table by core/i18n.py, so the other
string modules stay untouched while the fork that edits them is open.
"""

STRINGS = {
    "core.port_mapping.stat_mapping": {
        "EN": "Bones: {role} by body part, {preset} by preset, {other} by name or position, "
              "{merged} merged, {added} kept as the model's own",
        "ZH": "骨骼：按身体部位 {role} 根，按预设 {preset} 根，按名称或位置 {other} 根，"
              "合并 {merged} 根，作为模型自带骨保留 {added} 根"},
    "core.port_mapping.families": {
        "EN": "Body parts: {src} onto {dst}",
        "ZH": "身体部位：{src} 对应到 {dst}"},
    "core.port_mapping.no_roles": {
        "EN": "Body parts not recognised on one side; mapped by preset, name and position only",
        "ZH": "有一侧识别不出身体部位，只按预设、名称与位置对应"},
    "core.port_mapping.conflict": {
        "EN": "{n} preset entries overruled by body part: {names}",
        "ZH": "{n} 条预设对应与身体部位不符，按身体部位处理：{names}"},
    "core.port_mapping.loss_header": {
        "EN": "Steps that lose deformation data:",
        "ZH": "以下步骤会丢失形变数据："},
    "core.port_mapping.loss_merge": {
        "EN": "Merge {sources} into {target} ({n} vertices)",
        "ZH": "合并 {sources} 到 {target}（{n} 个顶点）"},
    "core.port_mapping.loss_drop": {
        "EN": "Drop {source} and its weights ({n} vertices)",
        "ZH": "删除 {source} 及其权重（{n} 个顶点）"},
    "core.port_mapping.loss_more": {
        "EN": "... and {n} more (full list in the system console)",
        "ZH": "……另有 {n} 项（完整列表见系统控制台）"},
    "core.port_mapping.loss_influences": {
        "EN": "{n} vertices have more than {limit} weights (up to {worst}): the weakest are "
              "cut and the rest renormalised",
        "ZH": "{n} 个顶点的权重超过 {limit} 个（最多 {worst} 个）：去掉最小的，其余重新归一化"},
    "core.port_mapping.palette": {
        "EN": "{mesh}: {n} weighted bones, more than the {limit} a {game} mesh can index; "
              "split the mesh before export",
        "ZH": "{mesh}：有权重的骨骼 {n} 根，超过 {game} 单个网格可索引的 {limit} 根；"
              "导出前须拆分网格"},
    "core.port_mapping.no_losses": {
        "EN": "No step loses deformation data",
        "ZH": "没有会丢失形变数据的步骤"},
    "core.port_mapping.accept": {
        "EN": "Accept the steps listed above",
        "ZH": "接受上面列出的步骤"},
    "core.port_mapping.accept_desc": {
        "EN": "The port runs only after you accept the merges and weight cuts it lists",
        "ZH": "确认上面列出的合并与权重裁剪后才会执行移植"},
    "core.port_mapping.need_accept": {
        "EN": "This port merges or cuts weights: tick \"Accept the steps listed above\" "
              "in the dialog to run it",
        "ZH": "此次移植会合并或裁剪权重：在对话框中勾选“接受上面列出的步骤”后再执行"},
    "core.port_mapping.loss_changed": {
        "EN": "With the reference skeleton loaded, the port found steps the dialog did not "
              "list: {names}. Open the dialog again to review them",
        "ZH": "载入参考骨架后发现了对话框里没有列出的步骤：{names}。请重新打开对话框确认"},
    "core.port_mapping.unchecked": {
        "EN": "This reference skeleton has no bone table; the run will stop if it finds "
              "steps not listed here",
        "ZH": "该参考骨架没有骨骼表；执行时若发现此处未列出的步骤会停止"},
}
