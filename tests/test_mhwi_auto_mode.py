"""MHWI's MRL3 processor honours AUTO.

MHWI shares MdfTexSlotItem with the MDF games, so when AUTO became that enum's
default it reached the MHWI dialog too -- while MHWI's export still branched on
slot.mode directly and read AUTO as "DIRECT, no file": skipped. Output did not
change, but filling PBR inputs under AUTO composed nothing, the exact trap AUTO
exists to remove. Pins that MHWI resolves the mode the same way.
"""

import os
import re
import sys

import _harness


def run():
    _harness.setup(version=(4, 3, 0))
    for m in ("slot_resolver", "re_normal_pack", "mdf_tex_slot_status", "slot_defaults",
              "mdf_tex_processor_base"):
        _harness.load(f"mtk.core.{m}", f"core/{m}.py", "mtk.core")
    st = sys.modules["mtk.core.mdf_tex_slot_status"]
    base = sys.modules["mtk.core.mdf_tex_processor_base"]

    # MHWI's own tables, read from its module without importing its bpy-heavy side.
    maps = _harness.read_literal("games/mhwi/mrl3_tex_processor.py", "MHWI_SLOT_CHANNEL_MAPS")
    nulls = _harness.read_literal("games/mhwi/mrl3_tex_processor.py", "MHWI_NULL_TEX")
    is_null = base.make_null_checker(nulls)
    files = {"/t/albedo.png"}

    def res(slot, mode, orig, pbr=None, direct=""):
        return st.resolve_slot(slot, mode, direct, orig, pbr or {}, maps, nulls, is_null,
                               exists=files.__contains__).mode

    assert res("AlbedoMap", "AUTO", "pl/x/tex/a_BML", {"color": "/t/albedo.png"}) == "COMPOSE"
    assert res("AlbedoMap", "AUTO", "pl/x/tex/a_BML") == "SKIP"
    assert res("NormalMap", "AUTO", "Assets\\default_tex\\null_NM") == "DEFAULT"
    # RMT.B is translucency now -- an input there alone composes the slot.
    files.add("/t/tr.png")
    assert res("RMTMap", "AUTO", "pl/x/tex/a_RMT", {"translucency": "/t/tr.png"}) == "COMPOSE"
    print("  MHWI AUTO                    OK -> compose / null / unchanged, as the MDF games")

    # The export loop must branch on the resolved mode, never on slot.mode.
    src = open(os.path.join(_harness.ROOT, "games/mhwi/mrl3_tex_processor.py"),
               encoding="utf-8").read()
    loop = src[src.index("for slot in mat_item.slots:"):]
    assert "resolve_slot(" in loop.split("\n                    if mode == 'SKIP'")[0]
    assert not re.search(r"\bslot\.mode\s*==", loop), "MHWI export compares slot.mode again"
    print("  MHWI export                  OK -> resolves the mode before branching")


if __name__ == "__main__":
    run()
    print("PASS")
