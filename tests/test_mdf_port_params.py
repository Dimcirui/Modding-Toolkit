"""core.mdf_port_params -- which Property List entries survive a game change.

CANON is hand-written, and its failure mode is silence: a name that no longer
exists in a prefab does not raise, it just quietly stops migrating, and the user
gets a material at prefab defaults with nothing to explain why.  So the table is
checked against the shipped prefabs here, not trusted.
"""

import _harness


def run():
    bpy, ns = _harness.setup(version=(4, 3, 0))
    _harness.load("mtk.core.mdf_port", "core/mdf_port.py", "mtk.core")
    pp = _harness.load("mtk.core.mdf_port_params", "core/mdf_port_params.py", "mtk.core")
    mp = __import__("sys").modules["mtk.core.mdf_port"]

    games = mp.PORTABLE_GAMES
    prefabs = {g: sorted(mp.load_prefabs(g)) for g in games}

    # ── 1. every CANON name is real ──────────────────────────────────────────
    # A candidate that appears in no prefab of its game is a typo, not a shader
    # that lacks the knob -- the whole point of a candidate list is that at least
    # one member lands somewhere.
    for label, per_game in pp.CANON:
        assert set(per_game) <= set(games), f"{label}: unknown game key"
        for game, names in per_game.items():
            for name in names:
                assert any(name in pp.prefab_props(game, a) for a in prefabs[game]), \
                    f"CANON '{label}': {game} name '{name}' is in no {game} prefab"
    print(f"  CANON names exist           OK -> {len(pp.CANON)} concepts, "
          f"{sum(len(n) for _, g in pp.CANON for n in g.values())} names")

    # ── 2. a concept never resolves to two different types ───────────────────
    # Data Type is what migrate_property_value gates on; a concept whose two sides
    # disagree can never migrate, so it is a table error worth catching here
    # rather than a runtime skip nobody reads.
    for label, per_game in pp.CANON:
        types_seen = {}
        for game, names in per_game.items():
            for arch in prefabs[game]:
                props = pp.prefab_props(game, arch)
                for name in names:
                    if name in props:
                        types_seen.setdefault(props[name], []).append(f"{game}/{arch}:{name}")
        assert len(types_seen) <= 1, f"CANON '{label}' spans types: {types_seen}"
    print("  CANON types agree           OK -> one Data Type per concept")

    # ── 3. the PBR basics actually pair up on every port direction ───────────
    # This is the regression that started the feature: MHWS names them
    # ColorParam/RoughnessParam/MetalParam, so a plain name intersection found
    # nothing at all between MHWS and the other two.
    import itertools
    canon_by_label = dict(pp.CANON)

    def resolved(game, props, label):
        """The name this concept lands on for a real prefab, or None."""
        return next((n for n in canon_by_label[label][game] if n in props), None)

    basics = ("Base Color", "Roughness", "Metallic", "Translucency")
    # MHRS is held out of this loop and checked separately below: its one shader
    # drives base colour and roughness from maps, so two of the four basics have
    # no scalar to pair with and "every basic reaches the target" is not a claim
    # that can hold for it.
    # ONI likewise: its roughness/metal/translucency knobs are *Scale multipliers,
    # deliberately not paired (see CANON's comment), so it gets its own check below.
    multi = [g for g in games if g not in ("MHRS", "ONI")]
    for src, dst in itertools.permutations(multi, 2):
        src_a = "standard"
        dst_a = mp._ARCHETYPE_MAP[dst].get(src_a) or mp.FALLBACK_ARCHETYPE[dst]
        sp = pp.prefab_props(src, src_a)
        dp = pp.prefab_props(dst, dst_a)
        pairs = pp.migration_pairs(src, sp, dst, dp, "BASIC")
        got = dict(pairs)
        # Every PBR basic must reach the target -- whether it got there by the
        # concept table (anything involving MHWS) or by a verbatim name match
        # (RE4 <-> RE9) is an implementation detail this assert does not care about.
        for label in basics:
            s, d = resolved(src, sp, label), resolved(dst, dp, label)
            assert s and d, f"{src} {src_a} -> {dst} {dst_a}: '{label}' missing ({s} -> {d})"
            assert got.get(s) == d, \
                f"{src} {src_a} -> {dst} {dst_a}: '{label}' not migrated ({s} -> {d})"
        assert len(pairs) >= 5, f"{src} standard -> {dst} {dst_a}: only {len(pairs)} pairs"
        assert len(pairs) == len({s for s, _ in pairs}), \
            f"{src}->{dst}: a source param is migrated to two destinations"
    print("  every direction pairs up    OK -> >=5 basic pairs per direction")

    # ── MHRS: four concepts, and they must survive both directions ───────────
    # PL_Default is MHRS's only shader and it exposes no Base Color or Roughness
    # scalar (those come from BaseDielectricMap / NRMR_NRRTMap). The blanks in
    # CANON are therefore the shader, not an unfinished row -- but the four it
    # does have are the whole material port for that game, so they get pinned.
    have = {label for label, per in pp.CANON if per.get("MHRS")}
    assert have == {"Metallic", "Translucency",
                    "Emissive Color", "Emissive Intensity"}, sorted(have)
    for label in ("Base Color", "Roughness"):
        assert not dict(pp.CANON)[label]["MHRS"], label
    mhrs_props = pp.prefab_props("MHRS", "standard")
    for label in have:
        names = dict(pp.CANON)[label]["MHRS"]
        assert any(n in mhrs_props for n in names), (label, names)

    # ── ONI: only the rows whose names mean the same thing ───────────────────
    oni_have = {label for label, per in pp.CANON if per.get("ONI")}
    assert oni_have == {"Base Color", "Emissive Color", "Emissive Intensity",
                        "Primary Specular Color", "Specular Shift Offset"}, sorted(oni_have)
    oni_props = {a: pp.prefab_props("ONI", a) for a in prefabs["ONI"]}
    for label in oni_have:
        names = dict(pp.CANON)[label]["ONI"]
        assert any(n in props for props in oni_props.values() for n in names), (label, names)
    got = dict(pp.migration_pairs("MHWS", pp.prefab_props("MHWS", "standard"),
                                  "ONI", oni_props["standard"], "BASIC"))
    assert got.get("ColorParam") == "BaseColor", got.get("ColorParam")
    got = dict(pp.migration_pairs("MHWS", pp.prefab_props("MHWS", "hair"),
                                  "ONI", oni_props["hair"], "BASIC"))
    assert got.get("PrimalySpecularColor") == "Primary_Specular_Color", got
    print(f"  ONI pins its {len(oni_have)} concepts OK -> ColorParam->BaseColor, hair specular")
    # A near-miss must not have crept in: these exist in PL_Default and read like
    # the missing concepts, which is exactly why they are not in the table.
    assert "Blend_roughness" in mhrs_props and "S_col_R" in mhrs_props
    for _label, per in pp.CANON:
        assert "Blend_roughness" not in per["MHRS"], "Blend_roughness is not Roughness"
        assert "S_col_R" not in per["MHRS"], "S_col_R is a colour-change slot"
    for other in ("MHWS", "RE4", "RE9"):
        dst_a = mp._ARCHETYPE_MAP["MHRS"].get("standard")
        out = dict(pp.migration_pairs(other, pp.prefab_props(other, "standard"),
                                      "MHRS", mhrs_props, "BASIC"))
        back = dict(pp.migration_pairs("MHRS", mhrs_props, other,
                                       pp.prefab_props(other, "standard"), "BASIC"))
        assert dst_a == "standard"
        for label in have:
            s = next((n for n in dict(pp.CANON)[label][other]
                      if n in pp.prefab_props(other, "standard")), None)
            d = next((n for n in dict(pp.CANON)[label]["MHRS"] if n in mhrs_props), None)
            if not (s and d):
                continue
            assert out.get(s) == d, (other, "->MHRS", label, s, d, out.get(s))
            assert back.get(d) == s, ("MHRS->", other, label, d, s, back.get(d))
    print("  MHRS four concepts          OK -> migrate both ways, no near-misses")

    # ── 4. BASIC really is a subset of ALL, and excludes what it claims to ───
    sp = pp.prefab_props("RE4", "hair")
    dp = pp.prefab_props("RE9", "hair")
    basic = pp.migration_pairs("RE4", sp, "RE9", dp, "BASIC")
    allp = pp.migration_pairs("RE4", sp, "RE9", dp, "ALL")
    assert set(basic) < set(allp), "BASIC must be a strict subset of ALL here"
    assert ("LightDirection", "LightDirection") in allp
    assert ("LightDirection", "LightDirection") not in basic, \
        "LightDirection is a shader-internal constant, not the authored look"
    print(f"  BASIC excludes non-look     OK -> RE4 hair->RE9 hair "
          f"{len(basic)} basic / {len(allp)} all")

    # ── 5. unsupported source materials still migrate ────────────────────────
    # plan_material returns archetype None for a shader outside the prefab range;
    # migration works off the live Property Lists, so it must not depend on that.
    fake_src = {"ColorParam": "COLOR", "RoughnessParam": "FLOAT", "Whatever": "FLOAT"}
    pairs = pp.migration_pairs("MHWS", fake_src, "RE9", pp.prefab_props("RE9", "standard"), "BASIC")
    assert ("ColorParam", "BaseColor") in pairs
    assert ("RoughnessParam", "Roughness") in pairs
    assert not any(s == "Whatever" for s, _ in pairs)
    print("  unclassified source works   OK -> resolves off live props")

    # ── 6. counter exposure: always on, blend 1, never overwritten ───────────
    import json
    for arch in prefabs["MHWS"]:
        info = mp.load_prefabs("MHWS")[arch]
        with open(info["path"], encoding="utf-8") as f:
            vals = {p["Property Name"]: p["Value"] for p in json.load(f)["Property List"]}
        for name in pp.PREFAB_OWNED_NAMES:
            if name in vals:
                assert vals[name] == 1.0, f"MHWS {arch}: {name} = {vals[name]}, want 1"
    dp = pp.prefab_props("MHWS", "standard")
    for mode in pp.MODES:
        pairs = pp.migration_pairs("MHWS", dp, "MHWS", dp, mode)
        assert not any(s in pp.PREFAB_OWNED_NAMES for s, _ in pairs), mode
    print("  counter exposure            OK -> MHWS prefabs 1/1, never migrated")


if __name__ == "__main__":
    run()
