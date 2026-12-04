# 骨骼预设：`bone/` 与 `import/`

两个目录都是「标准键 → 骨名」表，格式相同，用途不同：

| 目录 | `preset_info.type` | 读取方 | 回答的问题 |
|---|---|---|---|
| `import/` | `X_PRESET` | 骨架识别、标准化（VRChat / MMD / 其他游戏 → 猎人骨架）、`exclude` 物理骨排除 | 「这具**来源**骨架里，哪根骨是标准键 X？」`main` 列表按顺序抢占，其余候选并入 |
| `bone/` | `Y_PRESET` | 标准化的目标命名、导出、`build_cross_game_map`（网格移植与物理链移植的两侧） | 「在这个**目标**游戏里，标准键 X 叫什么？」只取 `main[0]` |

`import/` 可以多列候选骨名，因为同一游戏的不同角色拼法不同（RE4 大腿扭转骨：ada / ashley 叫 `L_Thigh_Twist_s1`，leon 叫 `L_Thigh_Twist_s`）。`bone/` 只能有一个答案。

## 两边不一致的地方

`main[0]` 只在一处不同（mhws、oni 两份）：

| 标准键 | `bone/` | `import/` |
|---|---|---|
| `spine_01` | `Spine_0` | `Spine_1` |

跨游戏移植不受它影响：两个游戏原生骨架里同名的骨（`Hip`、`Spine_0..2`、`Neck_0..1` 等）由 `bone_mapper._apply_shared_native_identity` 直接映射为自己，不经过标准键。以前经标准键组合会把躯干整段错位一节（MHWS → RE4 时 `Spine_0 → Spine_1`、`Neck_0 → Neck_1`）。

## 扭转骨不按预设走

选了参考骨架的网格移植，扭转链按结构识别（`core/twist_chain.py`）：目标扭转骨的名字和位置从参考骨架量，源侧只认源游戏原生骨架或预设里有的扭转骨。预设里的 `*_twist_*` 槽用于标准化，以及没有参考骨架时的跨游戏映射。

## 改了预设之后

预设受 `PRESET_HASHES.json` 保护（更新时不覆盖用户改过的预设）。提交预设改动后运行
`python scripts/build_release.py --write-preset-hashes`，再把新的哈希表一并提交。
