"""core.mdf_port -- which target material a source material becomes.

Runs against the shipped prefabs in assets/mdf_presets/, so it also catches a prefab
being renamed or losing its Master Material Path: either would make classification
fall back silently, which is exactly the failure this feature must not have.
"""

import _harness


def run():
    bpy, ns = _harness.setup(version=(4, 3, 0))
    mp = _harness.load_standalone("mdf_port", "core/mdf_port.py")

    # ── 1. every game's prefabs load and carry a shader path ─────────────────
    prefabs = {g: mp.load_prefabs(g) for g in mp.PORTABLE_GAMES}
    for game, entries in prefabs.items():
        assert entries, game
        for name, info in entries.items():
            assert info["mmtr"], f"{game}/{name} has no Master Material Path"
    assert set(prefabs["MHWS"]) >= {"standard", "hair", "skin", "basic", "weapon",
                                    "transparent"}
    assert set(prefabs["RE4"]) >= {"standard", "hair", "emissive", "transparent"}
    assert set(prefabs["RE9"]) >= {"standard", "hair", "skin", "emissive", "transparent"}
    print("  prefabs load                OK -> " + ", ".join(
        f"{g}:{len(v)}" for g, v in prefabs.items()))

    # Two archetypes sharing one shader path would make classify() ambiguous.
    for game, entries in prefabs.items():
        paths = [i["mmtr"].lower() for i in entries.values()]
        assert len(paths) == len(set(paths)), f"{game} has duplicate .mmtr paths"
    print("  shader paths unique         OK -> classification is unambiguous")

    # ── 2. classification is by shader, exact match only ─────────────────────
    hair_mmtr = prefabs["MHWS"]["hair"]["mmtr"]
    assert mp.classify("MHWS", hair_mmtr) == "hair"
    assert mp.classify("MHWS", hair_mmtr.replace("/", "\\").upper()) == "hair"
    # A material named like hair but built on another shader is NOT hair: names are
    # not evidence, and a wrong archetype renders wrong while looking plausible.
    assert mp.classify("MHWS", "MaterialShader/SomeoneElses_Hair_Custom.mmtr") is None
    print("  classify by shader          OK -> path match, no name guessing")

    # The runner-up transparency shaders are recognised without being shipped, and
    # must not collide with a prefab's own path -- a collision would mean the same
    # .mmtr claiming two archetypes, with the prefab silently winning.
    for game, extra in mp._ALSO_CLASSIFIES_AS.items():
        shipped = {i["mmtr"].lower() for i in prefabs[game].values()}
        for path, archetype in extra.items():
            assert path == path.lower().replace("\\", "/"), (game, path)
            assert path not in shipped, f"{game}: {path} is already a prefab's shader"
            assert mp.classify(game, path.replace("/", "\\").upper()) == archetype
            assert archetype in prefabs[game], f"{game}: no prefab for '{archetype}'"
    print("  second transparency shader  OK -> classified, not shipped")

    # ── 3. the mapping the user settled on ───────────────────────────────────
    # standard, hair and transparent pair one to one across the three multi-
    # archetype games. MHRS is excluded on purpose, not overlooked -- see below.
    MULTI = ("MHWS", "RE4", "RE9")
    for src in ("standard", "hair", "transparent"):
        for dst in MULTI:
            target, path, exact = mp.target_prefab(src, dst)
            assert (target, exact) == (src, True), (src, dst, target, exact)
    print("  standard/hair/transparent   OK -> 1:1 across the three multi-archetype games")

    # MHRS has exactly one archetype and that is the game, not a missing asset:
    # PL_Default is the only master material worth using there. So everything
    # lands on standard, and only standard -> standard is an exact pairing.
    assert set(prefabs["MHRS"]) == {"standard"}, sorted(prefabs["MHRS"])
    for src in ("standard", "hair", "skin", "emissive", "transparent",
                "weapon", "basic"):
        target, path, exact = mp.target_prefab(src, "MHRS")
        assert target == "standard", (src, target)
        assert exact is (src == "standard"), (src, exact)
        assert path, (src, path)
    # ...and out of MHRS the source is always standard, which every target has.
    for dst in MULTI:
        assert mp.target_prefab("standard", dst) [:1] == ("standard",), dst
    print("  MHRS single archetype       OK -> all -> standard, only standard exact")

    # skin exists in MHWS and RE9; RE4R's standard doubles as skin.
    assert mp.target_prefab("skin", "RE9")[:1] == ("skin",)
    assert mp.target_prefab("skin", "MHWS")[0] == "skin"
    assert mp.target_prefab("skin", "RE4")[0] == "standard"
    assert mp.target_prefab("skin", "RE4")[2] is False, "RE4 skin is a substitution"
    print("  skin -> RE4 standard        OK -> flagged as not exact")

    # emissive corresponds exactly between RE4R and RE9; MHWS has none, so basic.
    assert mp.target_prefab("emissive", "RE4")[0] == "emissive"
    assert mp.target_prefab("emissive", "RE9")[0] == "emissive"
    assert mp.target_prefab("emissive", "MHWS")[0] == "basic"
    assert mp.target_prefab("emissive", "MHWS")[2] is False
    print("  emissive RE4<->RE9 exact    OK -> MHWS falls back to basic")

    # MHWS-only archetypes land on the target's standard.
    for src in ("weapon", "basic"):
        for dst in ("RE4", "RE9"):
            assert mp.target_prefab(src, dst)[0] == "standard", (src, dst)
    print("  weapon/basic -> standard    OK")

    # ── 4. an unclassifiable material falls back, and says so ────────────────
    for game, expected in (("MHWS", "basic"), ("RE4", "standard"), ("RE9", "standard")):
        target, path, exact = mp.target_prefab(None, game)
        assert (target, exact) == (expected, False), (game, target, exact)
        assert path and path.endswith(".json")
    print("  unknown -> per-game fallback OK -> MHWS basic, RE4/RE9 standard")

    plan = mp.plan_material("MHWS", "RE9", "MaterialShader/Nobody/Knows.mmtr")
    assert plan["unsupported"] is True and plan["exact"] is False
    assert plan["target"] == "standard" and plan["path"]
    plan_ok = mp.plan_material("MHWS", "RE9", prefabs["MHWS"]["hair"]["mmtr"])
    assert plan_ok == {"archetype": "hair", "target": "hair",
                       "path": plan_ok["path"], "exact": True, "unsupported": False,
                       "routed": False}
    print("  plan_material reports both  OK -> unsupported and inexact are distinct")

    # ── 5. ONI: the shader decides hair/skin, the pixels decide the rest ──────
    assert set(prefabs["ONI"]) == {"standard", "hair", "skin", "emissive", "weapon"}
    assert prefabs["ONI"]["standard"]["mmtr"].endswith("V_Chara_PL_Cloth_ALP.mmtr")
    assert prefabs["ONI"]["emissive"]["mmtr"].endswith("V_Chara_EM_Bone.mmtr")
    std = prefabs["MHWS"]["standard"]["mmtr"]
    p = mp.plan_material("MHWS", "ONI", std)
    assert p["target"] == "standard" and not p["routed"]
    assert mp.needs_alpha_probe("ONI", p, has_emissive=True)
    assert not mp.needs_alpha_probe("ONI", p, has_emissive=False)
    assert not mp.needs_alpha_probe("RE9", mp.plan_material("MHWS", "RE9", std), True)
    for opaque, emi, want in ((True, True, "emissive"), (False, True, "standard"),
                              (None, True, "standard"), (True, False, "standard")):
        got = mp.plan_material("MHWS", "ONI", std, alpha_opaque=opaque, has_emissive=emi)
        assert got["target"] == want and got["routed"] == (want == "emissive"), (opaque, emi, got)
        assert got["path"].endswith(f"{want}.json"), got["path"]
    # hair and skin are never routed, whatever their alpha
    for arch in ("hair", "skin"):
        got = mp.plan_material("MHWS", "ONI", prefabs["MHWS"][arch]["mmtr"],
                               alpha_opaque=True, has_emissive=True)
        assert got["target"] == arch and not got["routed"], got
    # transparent/weapon/basic all start on standard
    for arch in ("transparent", "weapon", "basic"):
        assert mp.plan_material("MHWS", "ONI", prefabs["MHWS"][arch]["mmtr"])["target"] == "standard"
    # no prefab ships a path into some character's own folder
    import json
    for name, info in prefabs["ONI"].items():
        with open(info["path"], encoding="utf-8") as f:
            for b in json.load(f)["Texture Bindings"]:
                low = b["Texture Path"].lower()
                assert "model/character/" not in low and "model/item/" not in low \
                    and "human/player" not in low, (name, b)
    print("  ONI routing                 OK -> opaque+EMI -> EM_Bone, else Cloth_ALP; hair/skin by shader")


if __name__ == "__main__":
    run()
    print("PASS")
