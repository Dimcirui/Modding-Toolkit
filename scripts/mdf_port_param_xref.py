"""Generate docs/mdf_port_param_xref.md -- the Property List cross-reference for
every RE Mdf port pair.

Ground truth is the bundled prefabs under ``assets/mdf_presets/<game>/``: those are
the exact materials the port builds, so a name that is not in the target prefab
cannot be migrated no matter how sensible it looks.

Matching here is deliberately dumb -- exact name, exact Data Type -- because that is
what ``core.mdf_material_convert_base.migrate_property_value`` will accept. Anything
beyond that (MHWS's whole different vocabulary) needs a hand-written alias table,
which this script only *proposes* under "候选别名"; it never decides.

Run:  python scripts/mdf_port_param_xref.py
"""
import itertools
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core import mdf_port  # noqa: E402
from core import mdf_port_params as mpp  # noqa: E402

OUT = os.path.join(ROOT, "docs", "mdf_port_param_xref.md")
GAMES = mdf_port.PORTABLE_GAMES

#: The shipped table, reshaped for the doc. Imported rather than copied -- a second
#: copy here would drift, and this file's whole job is to describe the first one.
CANON = [(label, "HIGH", per_game.get("MHWS", []), per_game.get("RE4", []),
          per_game.get("RE9", []))
         for label, per_game in mpp.CANON]

#: Considered and rejected (user's decision, 2026-08-15): each maps by name while
#: differing in meaning. Kept here, not in core, because the doc is where the
#: reader asks "why isn't X migrated?" -- see mdf_port_params' own docstring.
CANON += [
    ("SSS Amount",   "REVIEW", ["SSSParam"],     ["SSSChannel", "SSS_Channel"], ["SSS_BlendRate"]),
    ("Cavity",       "REVIEW", ["AO_to_Cavity"], ["Cavity"],                    ["Cavity"]),
    ("Sheen / Fuzz", "REVIEW", ["Fuzz_Blend"],   ["Sheen"],                     []),
]


def props(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {p["Property Name"]: p["Data Type"] for p in data.get("Property List") or []}


def norm(name):
    return name.lower().replace("_", "")


def main():
    prefabs = {g: mdf_port.load_prefabs(g) for g in GAMES}
    table = {(g, a): props(i["path"]) for g in GAMES for a, i in prefabs[g].items()}

    L = []
    add = L.append
    add("# RE Mdf 移植 — 参数对照表\n")
    add("由 `scripts/mdf_port_param_xref.py` 从 `assets/mdf_presets/` 的 prefab 生成。\n")
    add("匹配规则：**参数名完全一致 + Data Type 一致**。类型不一致的不算匹配，因为")
    add("`migrate_property_value` 会拒写（读错字段等于抄了个默认值）。\n")
    add("移植弹窗的两档对应关系：\n")
    add("- **迁移基础属性**（默认）= 「语义对照表」全部 + 下方字面匹配中未标 ⛔ 的")
    add("- **迁移全部属性** = 上面这些 + 所有 ⛔ 项\n")
    add("⛔ = shader 内部常量或游戏运行时状态（`core/mdf_port_params.py` 的")
    add("`BASIC_EXCLUDE_*`），不是作者调出来的外观。⚠️ = 名字对得上但语义存疑，两档都不迁。\n")

    add("## 各游戏 prefab 参数量\n")
    add("| 游戏 | prefab | 参数数 |")
    add("|---|---|---|")
    for g in GAMES:
        for a in sorted(prefabs[g]):
            add(f"| {g} | {a} | {len(table[(g, a)])} |")
    add("")

    add("## 各移植对可对齐的参数\n")
    for src, dst in itertools.permutations(GAMES, 2):
        add(f"### {src} → {dst}\n")
        for src_a in sorted(prefabs[src]):
            dst_a = (mdf_port._ARCHETYPE_MAP[dst].get(src_a)
                     or mdf_port.FALLBACK_ARCHETYPE[dst])
            sp, dp = table[(src, src_a)], table[(dst, dst_a)]
            same = sorted(n for n in sp if n in dp and sp[n] == dp[n])
            clash = sorted(n for n in sp if n in dp and sp[n] != dp[n])
            add(f"**{src_a} → {dst_a}** — 源 {len(sp)} / 目标 {len(dp)} / "
                f"可对齐 **{len(same)}**" + (f" / 同名异类型 {len(clash)}" if clash else ""))
            add("")
            if not same and not clash:
                add("_无可自动对齐的参数。_\n")
                continue
            for n in same:
                mark = " ⛔ 仅「移植全部属性」" if mpp._is_excluded(n) else ""
                add(f"- `{n}` — {sp[n]}{mark}")
            for n in clash:
                add(f"- ~~`{n}`~~ — 类型冲突 {sp[n]} → {dp[n]}，不可迁移")
            add("")

    add("## 语义对照表（跨命名，基础属性候选）\n")
    add("MHWS 用的是另一套命名（`ColorParam` / `RoughnessParam` / `MetalParam`），")
    add("靠名字自动匹配几乎全灭。这张表按**概念**对齐，逐格标注该 prefab 里是否真的存在。\n")
    add("`-` = 该 prefab 没有这个参数（不是漏写，是 shader 真的没有）。\n")
    idx = {"MHWS": 2, "RE4": 3, "RE9": 4}
    for g in GAMES:
        add(f"### {g}\n")
        arch = sorted(prefabs[g])
        add("| 概念 | 置信 | 参数名 | " + " | ".join(arch) + " |")
        add("|---|---|---|" + "---|" * len(arch))
        for row in CANON:
            cands = row[idx[g]]
            cells, shown = [], "-"
            for a in arch:
                d = table[(g, a)]
                hit = next((c for c in cands if c in d), None)
                cells.append(f"`{hit}`" if hit else "-")
                if hit and shown == "-":
                    shown = f"`{hit}`"
            if any(c != "-" for c in cells):
                # collapse the per-archetype columns when they all agree
                same_all = len({c for c in cells if c != "-"}) == 1
                cells = ["✓" if c != "-" else "-" for c in cells] if same_all else cells
                add(f"| {row[0]} | {row[1]} | {shown} | " + " | ".join(cells) + " |")
        add("")

    add("### 逐对可迁移的概念\n")
    for src, dst in itertools.permutations(GAMES, 2):
        for src_a in sorted(prefabs[src]):
            dst_a = (mdf_port._ARCHETYPE_MAP[dst].get(src_a)
                     or mdf_port.FALLBACK_ARCHETYPE[dst])
            sp, dp = table[(src, src_a)], table[(dst, dst_a)]
            rows = []
            for row in CANON:
                s = next((c for c in row[idx[src]] if c in sp), None)
                d = next((c for c in row[idx[dst]] if c in dp), None)
                if s and d and sp[s] == dp[d]:
                    rows.append((row[0], row[1], s, d, sp[s]))
            if not rows:
                continue
            add(f"**{src} {src_a} → {dst} {dst_a}** — {len(rows)} 项\n")
            for name, tier, s, d, t in rows:
                mark = " ⚠️ 已否决，不迁移" if tier == "REVIEW" else ""
                add(f"- {name}: `{s}` → `{d}` — {t}{mark}")
            add("")

    add("## 拼写差异候选（自动扫出，非语义判断）\n")
    add("MHWS 的 shader 用的是另一套命名（`ColorParam` / `RoughnessParam` / "
        "`MetalParam`），所以自动匹配几乎为零。下面是脚本按**去下划线后小写同名**")
    add("找出的候选，语义未经验证，采纳与否由人决定。\n")
    for other in ("RE4", "RE9"):
        for a in sorted(set(prefabs["MHWS"]) & set(prefabs[other])):
            sp, dp = table[("MHWS", a)], table[(other, a)]
            nd = {norm(k): k for k in dp}
            rows = [(k, nd[norm(k)]) for k in sp
                    if norm(k) in nd and nd[norm(k)] != k and sp[k] == dp[nd[norm(k)]]]
            if rows:
                add(f"**MHWS {a} ↔ {other} {a}**\n")
                for a_name, b_name in rows:
                    add(f"- [ ] MHWS `{a_name}` ↔ {other} `{b_name}` — {sp[a_name]}")
                add("")

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
