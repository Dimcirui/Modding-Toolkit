"""Null-texture tables: every path a game may write must exist in that game.

The generator and processor write these paths into a game's MDF2 whenever a
slot has no source, so a path the game does not ship is a broken binding. The
tables used to be one MHWS-shaped dict inherited by every game, which left
RE4/RE9/MHRS pointing at ~10 MHWS-only MasterMaterial/ paths each. Checked
against assets/<game>/vanilla_tex_paths.txt (rebuilt from REasy's *_STM.list).
"""

import os

import _harness

GAMES = {   # game -> (module attr of its merged table)
    "mhws": "NULL_TEX_BY_TYPE",
    "mhrs": "MHRS_NULL_TEX_BY_TYPE",
    "re4":  "RE4_NULL_TEX_BY_TYPE",
    "re9":  "RE9_NULL_TEX_BY_TYPE",
}


def _vanilla(game):
    with open(os.path.join(_harness.ROOT, "assets", game, "vanilla_tex_paths.txt"),
              encoding="utf-8") as f:
        return {ln.strip().replace("\\", "/").lower() for ln in f if ln.strip()}


def run():
    _harness.setup(version=(4, 3, 0))
    _harness.load("mtk.core.slot_resolver", "core/slot_resolver.py", "mtk.core")
    _harness.load("mtk.core.re_normal_pack", "core/re_normal_pack.py", "mtk.core")
    mtpb = _harness.load("mtk.core.mdf_tex_processor_base",
                         "core/mdf_tex_processor_base.py", "mtk.core")
    from test_mdf_port_tex import _load_game_tex_processor

    vanilla = {g: _vanilla(g) for g in GAMES}

    # ── 1. the shared table is shared by construction ────────────────────────
    for slot, path in mtpb.SHARED_NULL_TEX_BY_TYPE.items():
        assert path.lower().startswith("systems/rendering/"), \
            f"shared entry {slot} -> {path} is not a systems/rendering null"
        for g, have in vanilla.items():
            assert path.lower() in have, f"shared {slot} -> {path} missing from {g}"
    print(f"  shared table                 OK -> {len(mtpb.SHARED_NULL_TEX_BY_TYPE)} entries, "
          f"all present in {len(GAMES)} games")

    # ── 2. every game's merged table only writes paths that game ships ───────
    for g, attr in GAMES.items():
        table = getattr(_load_game_tex_processor(g), attr)
        missing = {s: p for s, p in table.items() if p.lower() not in vanilla[g]}
        assert not missing, f"{g} writes paths it does not ship: {missing}"
        print(f"  {g:5s} table                   OK -> {len(table)} entries, all vanilla")

    # ── 3. the vanilla-matching overrides stay put ───────────────────────────
    re9 = _load_game_tex_processor("re9").RE9_NULL_TEX_BY_TYPE
    assert re9['SSSCavityOcclusionTranslucentMap'].lower() == "systems/rendering/nullwhite.tex"
    re4 = _load_game_tex_processor("re4").RE4_NULL_TEX_BY_TYPE
    assert re4['NormalRoughnessCavityMap'].lower() == "systems/rendering/nullnormalroughness.tex"
    print("  vanilla overrides            OK -> RE9 SCOT=NullWhite, RE4 NRRC=NullNormalRoughness")


if __name__ == "__main__":
    run()
    print("PASS")
