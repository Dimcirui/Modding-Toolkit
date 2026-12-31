"""games/<g>/profile.py against the tables the code still reads.

Few callers read the profiles yet (core/game_profile.py), so a value changed in
one place only would go unnoticed until the switch-over.  Each field here is checked
against where the code keeps it today; a failure names the table.  Tables are
read with ast where loading their module would pull in Blender-only imports.
"""

import ast
import dataclasses
import glob
import json
import os
import re
import sys

import _harness

GAMES = {"mhws": "MHWS", "mhrs": "MHRS", "re4": "RE4", "re9": "RE9", "oni": "ONI", "mhwi": "MHWI",
         "dmc5": "DMC5"}
ROOT = _harness.ROOT

#: The per-module tables phase 4 step 3 replaced with profile lookups, as they
#: stood before (main 25e0764).  Each derivation is checked against its old table,
#: so a structural commit cannot change a value unnoticed; a deliberate change
#: edits the entry here and says so.
OLD = {
    "_GAME_TEX_VERSION": {"MHWS": 241106027, "MHRS": 28, "RE4": 143221013, "RE9": 250813143},
    "CHAIN_EXT_BY_GAME": {"MHWS": ".chain2", "RE4": ".chain", "RE9": ".chain2",
                          "MHRS": ".chain", "ONI": ".chain2", "DMC5": ".chain"},
    "CHAIN_VERSION_BY_GAME": {"MHWS": 14, "RE4": 53, "RE9": 15, "MHRS": 48, "ONI": 17, "DMC5": 21},
    "COLLIDER_FILTER_BY_GAME": {"MHWS": "System/Collision/Filter/Character/Character_Chain.cfil",
                                "RE4": "", "RE9": "", "MHRS": "", "ONI": "",
                                # Deliberate change (2026-12-06): RE-Chain-Editor's DMC5 cfil.
                                "DMC5": "Collision/CollisionFilter/Chain/ChainCloth.cfil"},
    "MAX_INFLUENCES": {"MHWS": 12, "ONI": 12},
    "DEFAULT_INFLUENCES": 8,
    "_GAME_BONE_PRESET": {"mhws": "mhws.json", "mhrs": "mhwr.json", "re4": "re4.json",
                          "re9": "re9.json", "oni": "oni.json", "dmc5": "dmc5.json"},
    "FAMILY_A": {"MHWS", "RE4", "SF6", "DMC5", "MHRS", "ONI"},
    "_NULL_TABLE_GAME": {"MHWS": "MHWILDS", "RE4": "RE4", "RE9": "RE9", "MHRS": "MHRSB"},
    # export_autofix.GAME_ITEMS: MHWS every item, three games the _PORTABLE ones
    "GAME_ITEMS": {"MHWS": "all", "MHRS": "portable", "RE4": "portable", "RE9": "portable"},
    "natives root keys": {g.upper(): f"{g}_natives_root" for g in
                          ("mhws", "mhrs", "re4", "re9", "oni", "dmc5", "mhwi")},
    "octahedral slots": {
        "MHWS": frozenset({"NormalRoughnessOcclusionMap", "NormalRoughnessTranslucentMap",
                           "NormalRoughnessTranlucentMap"}),
        "MHRS": frozenset({"NormalRoughnessOcclusionMap", "NormalRoughnessCavityMap",
                           "NormalRoughnessTranslucentMap", "NormalRoughnessTranlucentMap"}),
        "RE4": frozenset({"NormalRoughnessCavityMap"}),
        "RE9": frozenset({"NormalRoughnessCavityMap"}),
    },
    "sRGB slots": {
        "DMC5": frozenset({"BaseDielectricMap", "BaseAlphaMap", "EmissiveMap", "Emissive_ColorMap",
                           "BaseShiftMap", "SkinMap", "BaseMetalMap", "TimeLock_EmissiveColor"}),
        "MHWI": frozenset({"AlbedoMap", "EmissiveMap"}),
    },
    # replaced by the output-changing fix commit, not by a structural one
    "_OCTAHEDRAL_TARGET_GAMES": {"DDS", "MHWS", "RE4", "RE9"},
    "_MAX_WEIGHTED_BONES": {"MHWS": 1024},      # anything else 256
    "CHAIN2_HEADER_BY_GAME": {
        "MHWS": {"calculateMode": 3, "chainAttrFlags": 4, "highFPSCalculateMode": 2,
                 "modelCollisionSearch": 1, "calculateStepTime": 2.0, "wilds_unkn1": 1, "wilds_unkn2": 1},
        "ONI": {"calculateMode": 3, "chainAttrFlags": 2, "highFPSCalculateMode": 2,
                "modelCollisionSearch": 1, "calculateStepTime": 1.0, "wilds_unkn1": 1, "wilds_unkn2": 1},
    },
}


def _src(rel):
    return open(os.path.join(ROOT, rel), encoding="utf-8").read()


def _literal(node, names):
    """literal_eval, plus frozenset()/set() calls and module-level names."""
    if isinstance(node, ast.Call) and getattr(node.func, "id", None) in ("frozenset", "set"):
        return frozenset(_literal(node.args[0], names)) if node.args else frozenset()
    if isinstance(node, ast.Name) and node.id in names:
        return names[node.id]
    if isinstance(node, ast.Set):
        return {_literal(e, names) for e in node.elts}
    if isinstance(node, ast.List):
        return [_literal(e, names) for e in node.elts]
    if isinstance(node, ast.Tuple):
        return tuple(_literal(e, names) for e in node.elts)
    if isinstance(node, ast.Dict):
        return {_literal(k, names): _literal(v, names) for k, v in zip(node.keys, node.values)}
    return ast.literal_eval(node)


def _assigned(rel, name):
    """The literal value of module-level ``name = ...`` in *rel*."""
    tree = ast.parse(_src(rel))
    names = {}
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Name):
                    try:
                        names[t.id] = _literal(node.value, names)
                    except (ValueError, TypeError, SyntaxError):
                        pass
    assert name in names, f"{rel}: no literal {name}"
    return names[name]


def _register_kwargs(rel, game):
    """kwargs of ``register_game_tex_config("<game>", ...)`` in *rel*."""
    for node in ast.walk(ast.parse(_src(rel))):
        if (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "register_game_tex_config"
                and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value == game):
            out = {}
            for kw in node.keywords:
                try:
                    out[kw.arg] = ast.literal_eval(kw.value)
                except ValueError:
                    out[kw.arg] = ast.unparse(kw.value)      # a non-literal, as source
            return out
    return None


def _scheme_versions(scheme_dir):
    """{type: {version}} over every path the game's export schemes list."""
    found = {}
    for f in glob.glob(os.path.join(ROOT, "assets", "export_schemes", scheme_dir, "*.json")):
        for m in re.finditer(r"\.(mesh|mdf2|chain2|chain|clsp)\.(\d+)\"", open(f, encoding="utf-8").read()):
            found.setdefault(m.group(1), set()).add(int(m.group(2)))
    return found


def run():
    _harness.setup()
    gp = _harness.load("mtk.core.game_profile", "core/game_profile.py", "mtk.core")
    sys.modules["mtk.core"].game_profile = gp
    profiles = {}
    for g, code in GAMES.items():
        _harness._pkg(f"mtk.games.{g}", os.path.join(ROOT, "games", g))
        mod = _harness.load(f"mtk.games.{g}.profile", f"games/{g}/profile.py", f"mtk.games.{g}")
        assert mod.PROFILE.code == code, (g, mod.PROFILE.code)
        assert gp.get(code) is mod.PROFILE
        profiles[code] = mod.PROFILE
    assert set(gp.codes()) == set(GAMES.values())

    # ── the registry and the record refuse what the old tables let through ──
    try:
        gp.get("SF6")
        raise AssertionError("an unknown game got a profile")
    except KeyError:
        pass

    # ── get() loads a game's profile.py itself when it is not registered yet ──
    real_import = gp._import_profile
    calls = []
    oni = profiles["ONI"]
    try:
        gp.unregister("ONI")
        gp._import_profile = lambda name: (calls.append(name), gp.register(oni))
        assert gp.get("ONI") is oni
        assert calls == ["oni"], calls
        assert gp.get("ONI") is oni and len(calls) == 1          # once, not per lookup
        gp.unregister("ONI")
        gp._import_profile = lambda name: None                     # registers nothing
        try:
            gp.get("ONI")
            raise AssertionError("a profile.py that registers nothing went unnoticed")
        except ValueError:
            pass
    finally:
        gp._import_profile = real_import
        gp.register(oni)
    # the real loader runs profile.py alone: the game package (operators, panels)
    # is never imported, so a module may read a profile while it is being imported
    for name in [n for n in sys.modules if n.startswith("mtk.games.dmc5")]:
        del sys.modules[name]
    dmc5 = profiles["DMC5"]
    gp.unregister("DMC5")
    try:
        fresh = gp.get("DMC5")
        assert fresh is not dmc5 and fresh.code == "DMC5"
        assert "mtk.games.dmc5.profile" in sys.modules
        assert "mtk.games.dmc5" not in sys.modules, "the game package was imported"
    finally:
        gp.unregister("DMC5")
        gp.register(dmc5)
        _harness._pkg("mtk.games.dmc5", os.path.join(ROOT, "games", "dmc5"))
    print("  get() loads missing profiles OK -> games/<g>/profile.py alone, once")
    p = profiles["MHWS"]
    fields = {f.name: getattr(p, f.name) for f in dataclasses.fields(p)}
    fields["file_versions"] = dict(p.file_versions)
    gp.GameProfile(**{**fields, "code": "TESTA"})          # complete: fine
    for missing in fields:
        try:
            gp.GameProfile(**{k: v for k, v in fields.items() if k != missing})
            raise AssertionError(f"profile without {missing} was accepted")
        except TypeError:
            pass
    for bad in ({"chain_format": "chain"},                  # chain2 versions on a .chain game
                {"file_versions": {"mesh": 1, "mdf2": 1, "tex": 1, "chain2": 1}},   # no clsp
                {"engine": gp.MT_FRAMEWORK},
                {"bone_axes": "B"},
                {"collider_filter": None},
                {"engine": gp.MT_FRAMEWORK, "chain_format": "ctc+ccl", "file_versions": {},
                 "chain2_header": None},                   # a ctc game with a collider filter
                {"chain2_header": {}},
                {"chain2_header": {"calculateMode": "3"}},
                {"srgb_slots": {"BaseDielectricMap"}},     # a set, not a frozenset
                {"octahedral_slots": frozenset({"BaseDielectricMap"})},    # also sRGB
                {"ui_tools": frozenset({"no_such_tool"})},
                {"ui_tools": {"auto_chain"}}):             # a set, not a frozenset
        try:
            gp.GameProfile(**{**fields, "code": "TESTB", **bad})
            raise AssertionError(f"accepted {bad}")
        except ValueError:
            pass
    try:
        gp.register(gp.GameProfile(**fields))
        raise AssertionError("second MHWS profile accepted")
    except ValueError:
        pass
    try:
        p.file_versions["mesh"] = 1
        raise AssertionError("file_versions is writable")
    except TypeError:
        pass
    assert p.ext("mesh") == "mesh.241111606"

    # ── engine / chain format / chain version ───────────────────────────────
    _harness.load("mtk.core.bone_correction", "core/bone_correction.py", "mtk.core")
    cc = _harness.load("mtk.core.chain_convert", "core/chain_convert.py", "mtk.core")
    sys.modules["mtk.core"].chain_convert = cc
    ree = [c for c, pr in profiles.items() if pr.engine == gp.RE_ENGINE]
    assert {c: cc.chain_ext(c) for c in ree} == OLD["CHAIN_EXT_BY_GAME"]
    try:
        cc.chain_ext("MHWI")
        raise AssertionError("MHWI got an RE chain extension")
    except ValueError:
        pass
    assert profiles["MHWI"].chain_format == "ctc+ccl"
    assert {c: cc.chain_version(c) for c in ree} == OLD["CHAIN_VERSION_BY_GAME"]
    assert {c: cc.collider_filter(c) for c in ree} == OLD["COLLIDER_FILTER_BY_GAME"]
    assert profiles["MHWI"].collider_filter == ""
    assert {c: cc.chain2_header(c) for c in ree if cc.chain2_header(c)} == OLD["CHAIN2_HEADER_BY_GAME"]
    assert cc.chain2_header("MHWI") == {}
    # The MHWI ctc port no longer gives a target without a header MHWS's (MHRS:
    # .chain, where the header tuning is never written anyway).
    assert 'chain2_header("MHWS")' not in _src("core/ctc_port_ops.py")
    try:
        profiles["MHWS"].chain2_header["calculateMode"] = 1
        raise AssertionError("chain2_header is writable")
    except TypeError:
        pass

    # ── tex versions: tex_convert_base derives them; each game's own constant ─
    targets = _assigned("core/tex_convert_base.py", "TEX_TARGET_GAMES")
    assert targets == ("MHWI", "MHWS", "MHRS", "RE4", "RE9"), targets   # dropdown order is stored
    game_tex = {c: profiles[c].file_versions["tex"] for c in targets
                if profiles[c].engine == gp.RE_ENGINE}
    assert game_tex == OLD["_GAME_TEX_VERSION"], game_tex
    assert "_GAME_TEX_VERSION" not in _src("core/tex_convert_base.py")
    # 贴图处理's NRMR / NRRO split is offered where the profile has octahedral
    # slots.  Deliberate change: MHRS joins (its processor already encodes its
    # NRR? slots octahedral; only the tool's NONCOLOR label differs).
    octa_targets = {"DDS"} | {c for c in targets if profiles[c].octahedral_slots}
    assert octa_targets == OLD["_OCTAHEDRAL_TARGET_GAMES"] | {"MHRS"}, octa_targets
    assert "_OCTAHEDRAL_TARGET_GAMES" not in _src("core/tex_convert_base.py")
    own_tex = {"MHWS": ("games/mhws/mdf_tex_processor.py", "MHWS_TEX_VERSION"),
               "MHRS": ("games/mhrs/mdf_tex_processor.py", "MHRS_TEX_VERSION"),
               "RE4": ("games/re4/mdf_tex_processor.py", "RE4_TEX_VERSION"),
               "RE9": ("games/re9/mdf_tex_processor.py", "RE9_TEX_VERSION"),
               "ONI": ("games/oni/tex_config.py", "ONI_TEX_VERSION")}
    for code, (rel, name) in own_tex.items():
        assert profiles[code].file_versions["tex"] == _assigned(rel, name), (code, rel)
        if code in game_tex:
            assert profiles[code].file_versions["tex"] == game_tex[code], (code, "_GAME_TEX_VERSION")
    assert set(game_tex) <= set(own_tex)
    assert _assigned("games/mhws/mdf_generator.py", "MHWS_TEX_VERSION") == profiles["MHWS"].file_versions["tex"]

    # ── mesh / mdf2 / physics versions: batch-export tables and scheme files ─
    for code, rel, table in (("MHWS", "games/mhws/batch_export.py", "MHWS_EXTS"),
                             ("MHRS", "games/mhrs/batch_export.py", "MHRS_EXTS")):
        exts = _assigned(rel, table)
        for ft, ver in profiles[code].file_versions.items():
            if ft in exts:
                assert exts[ft] == f"{ft}.{ver}", (code, table, ft)
        assert {"mesh", "mdf2"} <= set(exts), (code, table)
    for code, scheme_dir in (("RE4", "re4"), ("RE9", "re9"), ("ONI", "oni"), ("DMC5", "dmc5")):
        seen = _scheme_versions(scheme_dir)
        assert seen, scheme_dir
        for ft, vers in seen.items():
            assert vers == {profiles[code].file_versions[ft]}, (code, ft, vers)
    re4_unlock = _assigned("games/re4/batch_export.py", "UNLOCK_EXTS")
    assert re4_unlock["chain"] == profiles["RE4"].ext("chain")
    for g in ("re9", "oni"):
        m = re.search(r"unlock_exts=(\{[^}]*\})", _src(f"games/{g}/batch_export.py"))
        unlock = ast.literal_eval(m.group(1))
        for ft in ("chain2", "clsp"):
            assert unlock[ft] == profiles[g.upper()].ext(ft), (g, ft)

    # ── weights per vertex ──────────────────────────────────────────────────
    # export_autofix.max_influences returns the field (tests/test_export_autofix.py)
    old = OLD["MAX_INFLUENCES"]
    for code, prof in profiles.items():
        assert prof.max_weights_per_vertex == old.get(code, OLD["DEFAULT_INFLUENCES"]), code
    assert "MAX_INFLUENCES" not in _src("core/export_autofix.py")

    # ── bone preset: export_prep's head lookup ──────────────────────────────
    prep = _harness.load("mtk.core.export_prep", "core/export_prep.py", "mtk.core")
    presets = {c.lower(): pr.bone_preset for c, pr in profiles.items() if pr.bone_preset}
    assert presets == OLD["_GAME_BONE_PRESET"], presets
    for code, prof in profiles.items():
        if prof.bone_preset is None:
            assert prep.head_bone_names(code.lower()) == set(), code
            continue
        with open(os.path.join(ROOT, "assets", "presets", "bone", prof.bone_preset), encoding="utf-8") as f:
            info = json.load(f)["preset_info"]
        assert info["game_code"] == code, (code, prof.bone_preset, info["game_code"])
        assert prep.head_bone_names(code.lower()), (code, "no head bone")
    assert "_GAME_BONE_PRESET" not in _src("core/export_prep.py")

    # ── auto-fix: upstream null-table key, offered items ────────────────────
    # (export_autofix.null_path / offered_items read these; test_export_autofix
    # checks the item lists themselves)
    # Deliberate change: DMC5 got auto-fix (portable items) when it moved onto the
    # scheme exporter.
    keys = {c: pr.null_table_key for c, pr in profiles.items() if pr.null_table_key}
    assert keys == {**OLD["_NULL_TABLE_GAME"], "DMC5": "DMC5"}, keys
    tiers = {c: pr.autofix_items for c, pr in profiles.items() if pr.autofix_items}
    assert tiers == {**OLD["GAME_ITEMS"], "DMC5": "portable"}, tiers
    for name in ("_NULL_TABLE_GAME", "GAME_ITEMS"):
        assert name not in _src("core/export_autofix.py"), name

    # ── bones one .mesh can weight: the pre-export check's limit ────────────
    # Deliberate change: DMC5 255 (REasy) instead of the old default 256.  ONI
    # and MHWI have no check.
    checked = ("MHWS", "MHRS", "RE4", "RE9", "DMC5")
    old = {c: OLD["_MAX_WEIGHTED_BONES"].get(c, 256) for c in checked}
    assert {c: profiles[c].max_deform_bones for c in checked} == {**old, "DMC5": 255}
    assert "_MAX_WEIGHTED_BONES" not in _src("core/pre_export_check_ops.py")

    # ── bone axes ───────────────────────────────────────────────────────────
    # mesh_port_ops.in_family_a reads bone_axes.  The old set also held SF6, which
    # has no profile and is no port's source or target (no profile offers one).
    family_a = {c for c, pr in profiles.items() if pr.bone_axes == "A"}
    assert family_a == OLD["FAMILY_A"] - {"SF6"}, family_a
    port_games = {c for c, pr in profiles.items() if "port_source" in pr.ui_tools}
    assert port_games and "SF6" not in port_games and port_games <= set(profiles), port_games
    assert "FAMILY_A" not in _src("core/mesh_port_ops.py")
    assert profiles["RE9"].bone_axes == "RE9" and profiles["MHWI"].bone_axes == "MHWI"

    # ── sRGB / octahedral: the processors' own class attributes ─────────────
    for name in ("slot_resolver", "slot_sources", "mdf_tex_processor_base", "mdf_generator_base"):
        m = _harness.load(f"mtk.core.{name}", f"core/{name}.py", "mtk.core")
        setattr(sys.modules["mtk.core"], name, m)
    base = sys.modules["mtk.core.mdf_tex_processor_base"]
    on = type("S", (), {"octahedral_normals": True})()
    for g in ("mhws", "re4", "re9", "mhrs", "dmc5"):
        code = GAMES[g]
        proc = _harness.load(f"mtk.games.{g}.mdf_tex_processor", f"games/{g}/mdf_tex_processor.py",
                             f"mtk.games.{g}")
        classes = [c for c in vars(proc).values() if isinstance(c, type)
                   and issubclass(c, base.MdfTexProcessBase) and c.__module__ == proc.__name__]
        assert classes, g
        for c in classes:
            assert frozenset(c._srgb_slot_types) == profiles[code].srgb_slots, (code, c.__name__)
            assert base.octahedral_slots(c, on) == profiles[code].octahedral_slots, (code, c.__name__)
    # ONI: the full NRR? vocabulary (unpack/pack with octahedral=True).
    assert profiles["ONI"].octahedral_slots == frozenset(base.NORMAL_OCTAHEDRAL_SLOT_TYPES)
    assert "SRGB_SLOT_TYPES" in _src("core/mdf_port_tex.py")
    # MHWI: its own sRGB set; composes with octahedral=False.
    assert "MHWI_SRGB_SLOT_TYPES = PROFILE.srgb_slots" in _src("games/mhwi/mrl3_tex_processor.py")
    # the per-game constants are now the profile's; their old literal values
    for code, old in OLD["octahedral slots"].items():
        assert profiles[code].octahedral_slots == old, code
        g = code.lower()
        src = _src(f"games/{g}/mdf_tex_processor.py")
        assert f"{code}_OCTAHEDRAL_SLOT_TYPES = PROFILE.octahedral_slots" in src, code
    for code, old in OLD["sRGB slots"].items():
        assert profiles[code].srgb_slots >= old, code
    assert profiles["MHWI"].srgb_slots == OLD["sRGB slots"]["MHWI"]
    # every REE game: the shared names plus its own; written, ported, repaired and
    # generated textures all read the game's set.
    for code, slot, data in (("MHWS", "Detail_ALBD_R", "MultiBlend_ALBDMap"), ("RE4", "BaseDielectricMapBase", "Frost_Mask"),
                             ("RE9", "LightDamage_ALBD", "EmissiveMask"), ("ONI", "FilmMap", "Wave_Mask"),
                             ("MHRS", "BaseMap", "Mask"), ("DMC5", "TransBaseMetalMap", "NoiseMap")):
        assert profiles[code].srgb_slots > frozenset(base.SRGB_SLOT_TYPES), code
        assert slot in profiles[code].srgb_slots and data not in profiles[code].srgb_slots, code
        rel = "games/oni/tex_config.py" if code == "ONI" else f"games/{code.lower()}/mdf_tex_processor.py"
        assert _register_kwargs(rel, code)["srgb_slot_types"] in ("PROFILE.srgb_slots", "DMC5_SRGB_SLOT_TYPES"), code
        if code != "DMC5":
            assert "_srgb_slot_types = PROFILE.srgb_slots" in _src(f"games/{code.lower()}/mdf_generator.py"), code
    assert "octahedral=False" in _src("games/mhwi/mrl3_tex_processor.py")
    for code, prof in profiles.items():
        assert prof.octahedral_slots <= frozenset(base.NORMAL_OCTAHEDRAL_SLOT_TYPES), code

    # ── natives layout ──────────────────────────────────────────────────────
    for code, rel in (("MHWS", "games/mhws/mdf_tex_processor.py"), ("MHRS", "games/mhrs/mdf_tex_processor.py"),
                      ("RE4", "games/re4/mdf_tex_processor.py"), ("RE9", "games/re9/mdf_tex_processor.py"),
                      ("ONI", "games/oni/tex_config.py"),
                      ("DMC5", "games/dmc5/mdf_tex_processor.py")):
        cfg = _register_kwargs(rel, code)
        assert cfg is not None, (code, rel)
        nat = profiles[code].natives
        # the key itself is the profile's (no literal anywhere, checked below)
        assert cfg["natives_root_key"] == "PROFILE.natives.root_key", (code, cfg["natives_root_key"])
        assert "from .profile import PROFILE" in _src(rel), rel
        assert cfg["path_fixed_prefix"] == nat.tex_prefix, (code, "path_fixed_prefix")
        assert cfg.get("platform_segment", "STM") == nat.platform, (code, "platform_segment")
        assert nat.natives_dir == "natives"
    for g in ("re9", "oni"):
        assert "natives_root_key=PROFILE.natives.root_key" in _src(f"games/{g}/batch_export.py"), g
    mhwi = profiles["MHWI"].natives
    assert f'"{mhwi.natives_dir}", "pl"' in _src("games/mhwi/batch_export.py")
    assert "_natives_root_key  = PROFILE.natives.root_key" in _src("games/mhwi/mrl3_tex_processor_ui.py")
    # Every scene-key spelling lives in the profiles: games/<g>/ modules read
    # PROFILE.natives.root_key, core/ goes through game_profile.root_key(code).
    # The keys themselves are an external contract (saved .blend files).
    assert {c: pr.natives.root_key for c, pr in profiles.items()} == OLD["natives root keys"]
    literal = re.compile(r"[\"'](?:%s)_natives_root[\"']" % "|".join(g for g in GAMES))
    for sub in ("core", "games", "ui"):
        for dirpath, _dirs, files in os.walk(os.path.join(ROOT, sub)):
            for name in files:
                rel = os.path.relpath(os.path.join(dirpath, name), ROOT).replace(os.sep, "/")
                if not name.endswith(".py") or rel.endswith("/profile.py"):
                    continue
                hit = literal.search(_src(rel))
                assert not hit, f"{rel}: {hit.group(0)} -- read the profile's root_key"
    print("test_game_profiles: PASS")


if __name__ == "__main__":
    run()
