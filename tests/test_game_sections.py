"""ui/game_sections.py — the restructure must not lose a button.

The five per-game sections were rewritten from hand-written layout code into a
table. The one thing that must not happen is a tool quietly disappearing, so the
inventory is compared against the pre-restructure file taken straight out of git
rather than against a list typed out here.
"""

import re
import subprocess
import sys

import _harness

#: The commit that still had the hand-written sections.
BEFORE_REF = "d8275a0:ui/main_panel.py"

#: Buttons deliberately added after the restructure. The "none invented" check
#: below exists to catch typos and copy-paste slips, not to freeze the panel —
#: a genuinely new tool gets listed here.
ADDED_SINCE = {
    # add_facial_bones shipped in v2.8.1; preprocess_model is MHWI's copy of the
    # MHWS one-click import-and-align (89df396). Both landed while BEFORE_REF
    # pointed at a commit that had left the history, so the test could not run.
    "mhwi": {"mhwi.set_mesh_display_condition", "mhwi.add_facial_bones",
             "mhwi.preprocess_model"},
    "mhws": {"mhws.batch_import_dialog", "mhws.mdf_convert_material_dialog"},
    # MHRS got the same batch importer MHWS already had -- same engine, same
    # RE Mesh Editor, so the same round trip was simply missing rather than
    # deliberately absent.
    "mhrs": {"mhrs.batch_import_dialog"},
    "re4": {"re4.mdf_convert_material_dialog"},
    "re9": {"re9.mdf_convert_material_dialog"},
}

#: The cross-game chain port, offered under every RE Engine game but **not** MHWI,
#: which is not RE Engine and drives its physics through mhw_ctc. The source game is
#: fixed by the section it is clicked in; only the target is chosen in the dialog.
ADDED_REE_GAMES = ("mhws", "re4", "mhrs", "re9")
ADDED_PORT = {"modder.convert_chain_cross_game", "modder.port_mesh_cross_game"}

#: The pre-export check, under the same four RE Engine games and for the same
#: reason MHWI is left out: it reads .mdf2 material collections and RE Mesh's
#: ``Group_x_Sub_y__`` object-name convention, neither of which MHWI's mod3/mrl3
#: pipeline uses.
ADDED_PRE_EXPORT = {"modder.pre_export_check"}

#: The reference-model import, offered under every game including MHWI -- there it
#: delegates to Modder Batch Tool, whose bundled MOD3 bodies are the only MHWI
#: reference models that exist.
ADDED_ALL_GAMES_REF = {"modder.import_reference_model"}

#: Shared (``mtk.``/``mt.``-prefixed) operators that are now offered under every
#: game rather than one. Listing them per game in ADDED_SINCE would mean editing
#: five entries -- and then a sixth when a game is added -- for what is really
#: one fact: the packed-shader converter went cross-game as its prefabs were
#: bundled for MHWS/RE4/RE9/MHRS (4e370aa).
ADDED_ALL_GAMES = {"mtk.convert_to_packed_shader"}

#: Shape-key configuration: under every game the batch export's shape-key
#: filters exist for (the RE-Mesh-Editor-BlendShape games bar RE9, at the
#: user's request), last in the rig group.
ADDED_SHAPEKEY_GAMES = ("mhws", "re4", "mhrs", "oni")
ADDED_SHAPEKEY = {"mt.sks_configure_shape_keys"}

#: Buttons deliberately moved out of the per-game sections. The texture
#: converter was always one shared operator handed a game name; it now lives in
#: Basic Tools with the target picked from a dropdown, so five identical
#: entry points became one.
MOVED_OUT = {"mt.tex_convert_dialog"}

#: Buttons deliberately merged into another one. MHWI's batch rename became part
#: of "Rename Physics Bones" (mhwi.split_physics_bones), which decides per
#: armature whether to renumber or split.
MERGED_AWAY = {"mhwi.batch_rename_physics_bones"}


def _old_source():
    r = subprocess.run(["git", "show", BEFORE_REF], cwd=_harness.ROOT,
                       capture_output=True)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    return r.stdout.decode("utf-8")


def _ops_in_game_blocks(src):
    """{game: {operator id}} from the old hand-written if-blocks."""
    games = {"mhwi", "mhws", "re4", "mhrs", "re9"}
    lines = src.split("\n")
    starts = {}
    for i, l in enumerate(lines):
        m = re.match(r"\s*if settings\.show_(\w+):\s*$", l)
        # the same panel has other show_* flags gating unrelated sections
        if m and m.group(1) in games:
            starts[m.group(1)] = i
    assert set(starts) == games, sorted(starts)

    order = sorted(starts.items(), key=lambda kv: kv[1])
    out = {}
    for idx, (game, begin) in enumerate(order):
        end = order[idx + 1][1] if idx + 1 < len(order) else len(lines)
        block = "\n".join(lines[begin:end])
        out[game] = set(re.findall(r'\.operator\(\s*"([\w.]+)"', block))
    return out


def _ops_in_spec(sections):
    out = {}
    for game, spec in sections.items():
        found = set()
        for group in ("io", "rig", "material", "physics"):
            for entry in spec.get(group) or []:
                for e in (entry if isinstance(entry, list) else [entry]):
                    found.add(e['op'])
        out[game] = found
    return out


def run():
    bpy, ns = _harness.setup(version=(4, 3, 0))
    # game_sections imports core.re_mesh_compat, which only needs bpy
    _harness.load("mtk.core.re_mesh_compat", "core/re_mesh_compat.py", "mtk.core")
    sys.modules["mtk.core"].re_mesh_compat = sys.modules["mtk.core.re_mesh_compat"]

    import types
    pkg = types.ModuleType("mtk.ui")
    pkg.__path__ = [_harness.os.path.join(_harness.ROOT, "ui")]
    pkg.__package__ = "mtk.ui"
    sys.modules["mtk.ui"] = pkg

    gs = _harness.load("mtk.ui.game_sections", "ui/game_sections.py", "mtk.ui")
    print("  module loaded               OK ->", len(gs.SECTIONS), "games")

    # ── every game gets the same groups, in the same order ────────────────────
    assert gs.GROUP_ORDER == ('io', 'rig', 'material', 'physics', 'port'), gs.GROUP_ORDER
    for game, spec in gs.SECTIONS.items():
        # No per-game box title any more: one game shows at a time, under the
        # picker, so the groups are the only headings.
        unknown = set(spec) - set(gs.GROUP_ORDER)
        assert not unknown, f"{game} has unexpected keys {unknown}"
    print("  group schema                OK ->", " / ".join(gs.GROUP_ORDER))

    # ── the picker offers exactly the games the table has ────────────────────
    picked = [g.lower() for row in gs.GAME_ROWS for g in row]
    assert sorted(picked) == sorted(gs.SECTIONS), (picked, sorted(gs.SECTIONS))
    assert len(set(picked)) == len(picked), picked
    assert gs.DEFAULT_GAME.lower() in gs.SECTIONS
    items = gs.game_items(None, None)
    assert [i[0] for i in items] == [g for row in gs.GAME_ROWS for g in row]
    assert [i[3] for i in items] == list(range(len(items)))
    assert items[gs.default_game_index()][0] == gs.DEFAULT_GAME
    print("  game picker                 OK ->", " | ".join(" ".join(r) for r in gs.GAME_ROWS))

    # ── one sub-panel per group, under the given parent ──────────────────────
    panels = gs.make_group_panels("MTK_PT_root")
    assert [p.bl_idname for p in panels] == [f"MTK_PT_game_{g}" for g in gs.GROUP_ORDER]
    assert all(p.bl_parent_id == "MTK_PT_root" for p in panels)
    assert [p.bl_order for p in panels] == list(range(len(panels)))
    opened = [p.bl_idname for p in panels if 'DEFAULT_CLOSED' not in getattr(p, 'bl_options', set())]
    assert opened == ["MTK_PT_game_io"], opened
    # Each group panel shows exactly for the games that have that group.
    for g in gs.GROUP_ORDER:
        want = sorted(k for k, spec in gs.SECTIONS.items() if spec.get(g))
        got = sorted(k for k in gs.SECTIONS if gs.visible_entries(k, g))
        assert got == want, (g, got, want)
    print("  group sub-panels            OK ->", len(panels), "classes, only io open")

    # ── no button lost, none invented ─────────────────────────────────────────
    old = _ops_in_game_blocks(_old_source())
    new = _ops_in_spec(gs.SECTIONS)
    for game in sorted(old):
        missing = old[game] - new[game] - MOVED_OUT - MERGED_AWAY
        added = (new[game] - old[game]
                 - ADDED_SINCE.get(game, set()) - ADDED_ALL_GAMES
                 - ADDED_ALL_GAMES_REF
                 - (ADDED_SHAPEKEY if game in ADDED_SHAPEKEY_GAMES else set())
                 - ((ADDED_PORT | ADDED_PRE_EXPORT) if game in ADDED_REE_GAMES else set()))
        assert not missing, f"{game} lost: {sorted(missing)}"
        assert not added, f"{game} gained unexpectedly: {sorted(added)}"
    total = sum(len(v) for v in new.values())
    print(f"  inventory vs {BEFORE_REF.split(':')[0]}    OK -> {total} buttons, none lost")

    # ── io group order: reference model, then import, then export ────────────
    # The reference body is where a rig job starts, so it leads; import before
    # export mirrors the order the two are actually used in.
    for game, spec in gs.SECTIONS.items():
        io = [e['op'] for entry in spec.get('io') or []
              for e in (entry if isinstance(entry, list) else [entry])]
        assert io and io[0] == "modder.import_reference_model", (game, io)
        imp = next((i for i, o in enumerate(io) if "batch_import" in o), None)
        exp = next((i for i, o in enumerate(io) if "batch_export" in o), None)
        if imp is not None and exp is not None:
            assert imp < exp, f"{game}: import must come before export ({io})"
    print("  io group order              OK -> reference model / import / export")

    # ── guards preserved ──────────────────────────────────────────────────────
    old_src = _old_source()
    for probe in ("mhw_mod3", "mhw_ctc", "re_chain", "re_fbxskel"):
        assert probe in old_src
    gs_src = open(_harness.os.path.join(_harness.ROOT, "ui/game_sections.py"),
                  encoding="utf-8").read()
    for probe in ("mhw_mod3", "mhw_ctc", "re_chain", "re_fbxskel",
                  "re_mesh_op_available"):
        assert probe in gs_src, f"guard probe {probe} was dropped"
    # every needs= names a real guard
    for game, spec in gs.SECTIONS.items():
        for group in gs.GROUP_ORDER:
            for entry in spec.get(group) or []:
                for e in (entry if isinstance(entry, list) else [entry]):
                    if e['needs'] is not None:
                        assert e['needs'] in gs.GUARDS, \
                            f"{game}/{e['op']} needs unknown guard {e['needs']!r}"
    print("  dependency guards           OK ->", sorted(gs.GUARDS))

    # ── every label key resolves ───────────────────────────────────────────────
    strings = ns.i18n_strings.STRINGS
    keys = {k for k, _icon in gs.GROUP_LABELS.values()}
    for game, spec in gs.SECTIONS.items():
        for group in gs.GROUP_ORDER:
            for entry in spec.get(group) or []:
                for e in (entry if isinstance(entry, list) else [entry]):
                    keys.add(e['text'])
    for name, (_probe, key) in gs.GUARDS.items():
        keys.add(key)
    keys.update(gs._GAME_NAME_KEYS.values())
    missing = sorted(k for k in keys if k not in strings)
    assert not missing, f"i18n keys missing: {missing}"
    print("  i18n keys present           OK ->", len(keys), "keys")

    # ── main_panel actually delegates, and no longer hand-draws ───────────────
    mp = open(_harness.os.path.join(_harness.ROOT, "ui/main_panel.py"),
              encoding="utf-8").read()
    assert "game_sections.make_group_panels(ROOT_IDNAME)" in mp
    assert "game_sections.draw_game_picker(" in mp
    # mt.tex_convert_dialog is deliberately absent from this list: it stopped
    # being a per-game button and is now drawn once under Basic Tools
    for gone in ('"mhwi.align_non_physics"', '"re9.batch_export_dialog"'):
        assert gone not in mp, f"main_panel still hand-draws {gone}"
    print("  main_panel delegates        OK")


if __name__ == "__main__":
    run()
    print("PASS")
