"""ui/game_sections.py — the restructure must not lose a button.

The five per-game sections were rewritten from hand-written layout code into a
table. The one thing that must not happen is a tool quietly disappearing, so the
current table is compared against the buttons the pre-restructure file drew.

That inventory is a file in the repo (data/game_sections_before_d8275a0.json), read
out of d8275a0's ui/main_panel.py by the if-block parser that used to run here
against ``git show``. Reading it from history made the test depend on a full clone
with that commit in it; it already went unrunnable once when the commit left the
history.
"""

import json
import os
import sys

import _harness

#: The commit whose hand-written sections the inventory was read from.
BEFORE_REF = "d8275a0"
BEFORE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data",
                           "game_sections_before_d8275a0.json")

#: Buttons deliberately added after the restructure. The "none invented" check
#: below exists to catch typos and copy-paste slips, not to freeze the panel —
#: a genuinely new tool gets listed here.
ADDED_SINCE = {
    # add_facial_bones shipped in v2.8.1; preprocess_model is MHWI's copy of the
    # MHWS one-click import-and-align (89df396). Both landed while BEFORE_REF
    # pointed at a commit that had left the history, so the test could not run.
    "mhwi": {"mhwi.set_mesh_display_condition", "mhwi.add_facial_bones",
             "mhwi.preprocess_model",
             # Quick make: workspace, T-pose, convert, materials, export.
             "mhwi.quick_workspace", "mhwi.quick_tpose", "mhwi.quick_convert",
             "mhwi.quick_materials", "mhwi.quick_export", "mhwi.open_mod_folder",
             # A VRChat avatar: import from its package, chains from its PhysBones.
             "mt.unity_import", "mhwi.quick_physics", "mhwi.make_mod",
             # The exported files, read back into a scene of their own.
             "mhwi.readback"},
    # Fit Colliders to Skin: the chain2 games, the ones with a CLSP.
    # Quick Make: the second half of the MMD / VRChat -> Wilds flow; its chain step
    # picks the skeleton itself (modder.quick_create_chains).
    "mhws": {"mhws.batch_import_dialog", "mhws.mdf_convert_material_dialog",
             "modder.fit_colliders", "modder.pose_check",
             "mhws.quick_workspace", "mhws.quick_tpose", "mhws.quick_convert",
             "mhws.quick_materials", "mhws.quick_export", "modder.quick_create_chains",
             # VRChat uses the same saved pair for all three stages.
             "mt.unity_make_mod", "mt.unity_model_only", "mt.unity_materials", "mt.unity_physics",
             # MMD (core/mmd_flow.py): the same two, from a PMX.
             "mt.mmd_make_mod", "mt.mmd_model"},
    # MHRS got the same batch importer MHWS already had -- same engine, same
    # RE Mesh Editor, so the same round trip was simply missing rather than
    # deliberately absent.
    "mhrs": {"mhrs.batch_import_dialog", "modder.fit_colliders"},
    # Game Pose Check: the games with a frame in assets/validation_poses.
    # RE4 quick make: the same six steps as Wilds.
    "re4": {"re4.mdf_convert_material_dialog", "re4.batch_import_dialog", "modder.pose_check",
            "modder.fit_colliders", "re4.quick_workspace", "re4.quick_tpose", "re4.quick_convert",
            "re4.quick_materials", "re4.quick_export", "modder.quick_create_chains",
            "mt.unity_make_mod", "mt.unity_model_only", "mt.unity_materials", "mt.unity_physics",
            "mt.mmd_make_mod", "mt.mmd_model"},
    "re9": {"re9.mdf_convert_material_dialog", "re9.batch_import_dialog",
            "modder.fit_colliders", "modder.pose_check"},
    # The scheme batch import (core/scheme_batch_import.py), for the games whose
    # export is scheme-driven.
    "oni": {"oni.batch_import_dialog", "modder.pose_check"},
    "dmc5": {"dmc5.batch_import_dialog", "modder.fit_colliders"},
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
#: filters exist for (the BlendShape / ShapeKeys fork games), last among the
#: rig group's shared buttons.  RE9 was left out at first and added later.
ADDED_SHAPEKEY_GAMES = ("mhws", "re4", "mhrs", "re9", "oni", "mhwi")
ADDED_SHAPEKEY = {"mt.sks_configure_shape_keys"}

#: Buttons deliberately moved out of the per-game sections. The texture
#: converter was always one shared operator handed a game name; it now lives in
#: Basic Tools with the target picked from a dropdown, so five identical
#: entry points became one.
MOVED_OUT = {"mt.tex_convert_dialog"}

#: Buttons deliberately merged into another one. MHWI's batch rename became part
#: of "Rename Physics Bones" (mhwi.split_physics_bones), which decides per
#: armature whether to renumber or split.
MERGED_AWAY = {"mhwi.batch_rename_physics_bones",
               # MHWS's import-and-align runs inside Quick Make's one-click convert
               # (mhws.quick_convert); the operator stays for scripts.
               "mhws.preprocess_model"}


#: Every RE Engine game's buttons, group by group, in drawing order (op ids; a
#: processor/generator pair is its two ids in a row).  Moving the six games onto
#: COMMON (ui/game_sections.py) changed only the order of the rig group; a
#: button added since is listed with the commit that added it.
EXPECTED_REE = {
    'mhws': {
        # Quick Make: import-and-align moved here from rig; the rest also stay in
        # their own groups.
        'quick': ["mhws.quick_workspace", "mt.unity_make_mod", "mt.unity_model_only", "mt.unity_materials",
                  "mt.unity_physics", "mt.mmd_make_mod", "mt.mmd_model", "mhws.quick_tpose", "mhws.quick_convert",
                  "modder.pose_check", "modder.quick_create_chains",
                  "modder.fit_colliders", "mhws.quick_materials",
                  "mt.sks_configure_shape_keys", "mhws.quick_export"],
        'io': ["modder.import_reference_model", "mhws.batch_import_dialog",
               "modder.pre_export_check", "mhws.batch_export_dialog"],
        'rig': ["mhw.mmd_face_weights", "mhws.add_facial_bones", "mt.sks_configure_shape_keys",
                "modder.pose_check", "mhws.optimize_skeleton", "mhws.optimize_aux_bones"],
        'material': ["mtk.convert_to_packed_shader", "mhws.mdf_tex_processor_dialog",
                     "mhws.mdf_generator_dialog", "mhws.mdf_convert_material_dialog"],
        'physics': ["modder.fit_colliders", "mhws.auto_create_chains"],
        'port': ["modder.port_mesh_cross_game", "modder.convert_chain_cross_game",
                 "modder.port_mdf_material_cross_game"],
    },
    're4': {
        'quick': ["re4.quick_workspace", "mt.unity_make_mod", "mt.unity_model_only", "mt.unity_materials",
                  "mt.unity_physics", "mt.mmd_make_mod", "mt.mmd_model", "re4.quick_tpose", "re4.quick_convert",
                  "modder.pose_check", "modder.pose_check", "modder.quick_create_chains",
                  "modder.fit_colliders", "re4.quick_materials",
                  "mt.sks_configure_shape_keys", "re4.quick_export"],
        'io': ["modder.import_reference_model", "re4.batch_import_dialog",
               "modder.pre_export_check", "re4.batch_export_dialog"],
        'rig': ["mhw.mmd_face_weights", "re4.add_facial_bones", "mt.sks_configure_shape_keys",
                "modder.pose_check", "modder.pose_check", "re4.fakebone_one_click"],
        'material': ["mtk.convert_to_packed_shader", "re4.mdf_tex_processor_dialog",
                     "re4.mdf_generator_dialog", "re4.mdf_convert_material_dialog"],
        'physics': ["modder.fit_colliders", "re4.auto_create_chains"],
        'port': ["modder.port_mesh_cross_game", "modder.convert_chain_cross_game",
                 "modder.port_mdf_material_cross_game"],
    },
    'mhrs': {
        'io': ["modder.import_reference_model", "mhrs.batch_import_dialog",
               "modder.pre_export_check", "mhrs.batch_export_dialog"],
        'rig': ["mt.sks_configure_shape_keys"],
        'material': ["mtk.convert_to_packed_shader", "mhrs.mdf_tex_processor_dialog",
                     "mhrs.mdf_generator_dialog"],
        'physics': ["modder.fit_colliders", "mhrs.auto_create_chains"],
        'port': ["modder.port_mesh_cross_game", "modder.convert_chain_cross_game",
                 "modder.port_mdf_material_cross_game"],
    },
    're9': {
        'io': ["modder.import_reference_model", "re9.batch_import_dialog",
               "modder.pre_export_check", "re9.batch_export_dialog"],
        # Shape-key configuration: added after COMMON.
        'rig': ["mhw.mmd_face_weights", "re9.add_facial_bones", "mt.sks_configure_shape_keys",
                "modder.pose_check", "modder.pose_check", "re9.sync_child_orientation"],
        'material': ["mtk.convert_to_packed_shader", "re9.mdf_tex_processor_dialog",
                     "re9.mdf_generator_dialog", "re9.mdf_convert_material_dialog"],
        'physics': ["modder.fit_colliders", "re9.auto_create_chains"],
        'port': ["modder.port_mesh_cross_game", "modder.convert_chain_cross_game",
                 "modder.port_mdf_material_cross_game"],
    },
    'dmc5': {
        'io': ["modder.import_reference_model", "dmc5.batch_import_dialog",
               "modder.pre_export_check", "dmc5.batch_export_dialog"],
        'rig': [],
        'material': ["dmc5.mdf_tex_processor_dialog", "dmc5.mdf_bulk_generate"],
        # Auto-create chains: added after COMMON.
        'physics': ["modder.fit_colliders", "dmc5.auto_create_chains"],
        'port': ["modder.port_mesh_cross_game", "modder.convert_chain_cross_game",
                 "modder.port_mdf_material_cross_game"],
    },
    'oni': {
        # The pre-export check: added in its own commit after COMMON.
        'io': ["modder.import_reference_model", "oni.batch_import_dialog",
               "modder.pre_export_check", "oni.batch_export_dialog"],
        # MMD face weights: added with its ONI column, after COMMON.
        'rig': ["mhw.mmd_face_weights", "oni.add_facial_bones", "mt.sks_configure_shape_keys",
                "modder.pose_check", "modder.pose_check"],
        'material': ["mtk.convert_to_packed_shader", "oni.mdf_tex_processor_dialog",
                     "oni.mdf_generator_dialog", "oni.mdf_convert_material_dialog"],
        # Auto-create chains: added after COMMON.
        'physics': ["oni.auto_create_chains"],
        # Port source since phase 5 step 7 (item 5).
        'port': ["modder.port_mesh_cross_game", "modder.convert_chain_cross_game",
                 "modder.port_mdf_material_cross_game"],
    },
}


def _ops_in_order(entries):
    return [e['op'] for entry in entries or []
            for e in (entry if isinstance(entry, list) else [entry])]


def _ops_before():
    """{game: {operator id}} the old hand-written if-blocks drew."""
    with open(BEFORE_FILE, encoding="utf-8") as f:
        buttons = json.load(f)["buttons"]
    assert set(buttons) == {"mhwi", "mhws", "re4", "mhrs", "re9"}, sorted(buttons)
    return {game: set(ops) for game, ops in buttons.items()}


def _ops_in_spec(sections):
    out = {}
    for game, spec in sections.items():
        found = set()
        for group in ("quick", "io", "rig", "material", "physics"):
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
    assert gs.GROUP_ORDER == ('quick', 'io', 'rig', 'material', 'physics', 'port'), gs.GROUP_ORDER
    for game, spec in gs.SECTIONS.items():
        # No per-game box title any more: one game shows at a time, under the
        # picker, so the groups are the only headings.
        unknown = set(spec) - set(gs.GROUP_ORDER)
        assert not unknown, f"{game} has unexpected keys {unknown}"
    print("  group schema                OK ->", " / ".join(gs.GROUP_ORDER))

    # ── the picker offers exactly the games the table has ────────────────────
    assert len(set(gs.GAMES)) == len(gs.GAMES), gs.GAMES
    real = [g.lower() for g in gs.GAMES if g not in gs.PLACEHOLDER_GAMES]
    assert sorted(real) == sorted(gs.SECTIONS), (real, sorted(gs.SECTIONS))
    assert not {g.lower() for g in gs.PLACEHOLDER_GAMES} & set(gs.SECTIONS)
    assert gs.DEFAULT_GAME.lower() in gs.SECTIONS
    items = gs.game_items(None, None)
    assert [i[0] for i in items] == list(gs.GAMES)
    # The stored numbers predate the engine rows; a user's saved choice must
    # still name the same game.
    assert {i[0]: i[3] for i in items} == gs.GAME_IDS
    assert {g: gs.GAME_IDS[g] for g in ("MHWI", "MHWS", "MHRS", "RE4", "RE9",
                                         "DMC5", "ONI")} == \
        {"MHWI": 0, "MHWS": 1, "MHRS": 2, "RE4": 3, "RE9": 4, "DMC5": 5, "ONI": 6}
    assert len(set(gs.GAME_IDS.values())) == len(gs.GAME_IDS)
    assert gs.default_game_index() == gs.GAME_IDS[gs.DEFAULT_GAME]
    # Engine row: the getter follows the game, the setter lands on a real game.
    class _P:
        active_game = "DMC5"
    p = _P()
    ree, mtf = gs.engine_of("DMC5"), gs.engine_of("MHWI")
    assert gs.get_engine(p) == ree
    gs.set_engine(p, mtf)
    assert p.active_game == "MHWI"
    gs.set_engine(p, ree)
    assert p.active_game == "DMC5", "switching back forgot the last game"
    assert [i[0] for i in gs.engine_items(None, None)] == [e[0] for e in gs.ENGINES]
    print("  game picker                 OK ->",
          " | ".join(f"{e[1]}: {' '.join(e[3])}" for e in gs.ENGINES))

    # ── one sub-panel per group, under the given parent ──────────────────────
    panels = gs.make_group_panels("MTK_PT_root")
    assert [p.bl_idname for p in panels] == [f"MTK_PT_game_{g}" for g in gs.GROUP_ORDER]
    assert all(p.bl_parent_id == "MTK_PT_root" for p in panels)
    assert [p.bl_order for p in panels] == list(range(len(panels)))
    opened = [p.bl_idname for p in panels if 'DEFAULT_CLOSED' not in getattr(p, 'bl_options', set())]
    assert opened == ["MTK_PT_game_quick", "MTK_PT_game_io"], opened
    # Each group panel shows exactly for the games that have that group.
    for g in gs.GROUP_ORDER:
        want = sorted(k for k, spec in gs.SECTIONS.items() if spec.get(g))
        got = sorted(k for k in gs.SECTIONS if gs.visible_entries(k, g))
        assert got == want, (g, got, want)
    print("  group sub-panels            OK ->", len(panels), "classes, quick + io open")

    # ── no button lost, none invented ─────────────────────────────────────────
    old = _ops_before()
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
    quick = _ops_in_order(gs.SECTIONS["mhwi"]["quick"])
    assert quick.index("mhwi.open_mod_folder") == quick.index("mhwi.quick_export") + 1, quick
    total = sum(len(v) for v in new.values())
    print(f"  inventory vs {BEFORE_REF}    OK -> {total} buttons, none lost")

    # ── RE Engine games: COMMON first, in its order, then the game's own ──────
    assert set(gs.RE_ENGINE_GAMES) == {k.upper() for k in EXPECTED_REE}
    for game, groups in EXPECTED_REE.items():
        for group in gs.GROUP_ORDER:
            got = _ops_in_order(gs.SECTIONS[game].get(group))
            assert got == groups.get(group, []), f"{game}/{group}: {got} != {groups.get(group)}"
    from mtk.core import game_profile
    for code in gs.RE_ENGINE_GAMES:
        tools = game_profile.get(code).ui_tools
        own = gs.OWN_ENTRIES.get(code, {})
        for group in gs.GROUP_ORDER:
            n_common = len(_ops_in_order(gs._common_entries(code, group, tools)))
            got = _ops_in_order(gs.SECTIONS[code.lower()][group])
            assert got[n_common:] == _ops_in_order(own.get(group)), (code, group, got)
    # A tool the profile lists always draws (none silently built to nothing).
    for code in gs.RE_ENGINE_GAMES:
        tools = game_profile.get(code).ui_tools
        for group, rows in gs.COMMON.items():
            for tool, _build in rows:
                if tool in tools:
                    assert gs._common_entries(code, group, tools), (code, tool)
    print("  RE Engine sections          OK -> COMMON first, then each game's own")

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
    keys.update(e[2] for e in gs.ENGINES)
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
