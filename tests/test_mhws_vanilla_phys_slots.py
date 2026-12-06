"""MHWS chain2 / clsp slots follow the variant, not the armor set.

The armor-level table gave every part of an armor a chain2.  The prefab only loads
the files its vanilla part ships, and one armor's variants differ: Doshaguma alpha
female (ch03_003_000) ships no chain2 at all, so a mod built on it exported a body
chain2 the game never loaded and its physics stayed frozen (in game, 2026-12-05).
vanilla_slots() now takes chain2 / clsp from the variant's list, like gpuc.
"""
import ast
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "games", "mhws", "batch_export.py")
TABLE = os.path.join(ROOT, "assets", "mhws", "armor_sets", "mhws_armor_sets.json")


class _Editors:
    @staticmethod
    def jcns_slot(suffix):
        return "jcns" + (":" + suffix if suffix else "")


def _functions(*names):
    tree = ast.parse(open(SRC, encoding="utf-8").read())
    ns = {"optional_editors": _Editors}
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "DEFAULT_FILE_TYPES" for t in node.targets):
            exec(compile(ast.Module([node], []), SRC, "exec"), ns)
        if isinstance(node, ast.FunctionDef) and node.name in names:
            exec(compile(ast.Module([node], []), SRC, "exec"), ns)
    return ns


def main():
    ns = _functions("_resolve_part_file_types", "vanilla_slots")
    vanilla_slots = ns["vanilla_slots"]
    data = json.load(open(TABLE, encoding="utf-8"))
    dosha = next(a for a in data["armor_sets"] if a["id"] == "pl003")

    alpha_f = vanilla_slots(dosha, "fm", "2")
    beta_f = vanilla_slots(dosha, "ff", "2")
    assert "chain2" not in alpha_f and "clsp" in alpha_f, alpha_f
    assert "chain2" in beta_f and "clsp" in beta_f, beta_f
    assert {"mesh", "mdf2"} <= set(alpha_f), alpha_f

    # every listed variant: the slot is there exactly when the variant ships the file
    checked = 0
    for armor in data["armor_sets"]:
        for v, vd in armor.get("variants", {}).items():
            for kind in ("chain2", "clsp"):
                if kind not in vd:
                    continue
                for p in "12345":
                    assert (kind in vanilla_slots(armor, v, p)) == (p in vd[kind]), (armor["id"], v, p, kind)
                    checked += 1
    assert checked > 1000, checked

    # a variant the list does not know keeps the armor set's table
    fake = {"parts_file_types": {"2": ["chain2", "clsp", "mdf2", "mesh"]},
            "variants": {"x": {"armor_id": "ch03_999_000"}}}
    assert "chain2" in vanilla_slots(fake, "x", "2")
    print("OK test_mhws_vanilla_phys_slots")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as e:
        print("FAIL test_mhws_vanilla_phys_slots:", e)
        sys.exit(1)
