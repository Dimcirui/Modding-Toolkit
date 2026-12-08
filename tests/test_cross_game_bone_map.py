"""core.bone_mapper.build_cross_game_map — compose two bone presets into a rename map.

This is the single mapping that both skeleton conversion and chain conversion must
consume; if they each kept their own copy they would drift, and a chain collider
landing on the wrong bone only fails in-game at boot (see memory
reference_mhwmodfixer), never in a static check.

Runs against the shipped assets/presets/bone/*.json, so it also catches someone
editing a preset in a way that breaks cross-game composition.
"""

import _harness

# The 24 distinct bones that real MHWilds chain2 collision records attach to,
# recovered by parsing shipped files with RE-Chain-Editor's parser and resolving
# the hashes against real armatures (see tests/test_re_hash.py for the method).
# Every one of these must map, or a converted collider dangles.
WILDS_COLLIDER_ATTACH = [
    "Head", "Hip_HJ_00", "Neck_0", "Spine_0", "Spine_1", "Spine_2",
    "L_UpperArm", "R_UpperArm", "L_Forearm", "R_Forearm", "L_Hand", "R_Hand",
    "L_MiddleF1", "R_MiddleF1", "L_Thigh", "R_Thigh", "L_Knee", "R_Knee",
    "L_Shin", "R_Shin", "L_Foot", "R_Foot", "L_Toe", "R_Toe",
]


def run():
    bpy, ns = _harness.setup(version=(4, 3, 0))
    bm = _harness.load_standalone("bone_mapper", "core/bone_mapper.py")

    # 1. MHWilds -> RE4R: same convention family, so this is the pure naming case.
    m = bm.build_cross_game_map("mhws.json", "re4.json")
    assert m is not None, "failed to load mhws.json / re4.json"
    assert (m.src_game, m.dst_game) == ("MHWS", "RE4"), (m.src_game, m.dst_game)
    print(f"  mhws -> re4                 OK -> {len(m)} bones mapped")

    missing = [b for b in WILDS_COLLIDER_ATTACH if m.get(b) is None]
    assert not missing, f"collider attach points with no mapping: {missing}"
    print(f"  collider attach coverage    OK -> {len(WILDS_COLLIDER_ATTACH)}/"
          f"{len(WILDS_COLLIDER_ATTACH)}")

    # 2. L_Knee must land on a bone AT the knee -- not on its parent L_Thigh, which
    #    is 400mm away at the hip (the ancestor-walk was refuted for exactly this
    #    case). Since the aux slots landed it resolves through knee_L to RE4R's own
    #    knee helper instead of collapsing onto the shin; helper -> helper keeps the
    #    deformation role, where the old shin fallback dumped the weights on the
    #    segment bone. Both destinations are at the knee, so the earlier assertion
    #    was not wrong -- this one is just more specific.
    assert m.get("L_Knee") == "L_Help_Knee_s", m.get("L_Knee")
    assert m.get("R_Knee") == "R_Help_Knee_s", m.get("R_Knee")
    print("  L/R_Knee -> RE4R knee slot  OK -> knee_L slot, not L_Thigh / L_Shin")

    # 3. Same-name standard bones must stay put. MHWilds L_Shin and RE4R L_Shin are
    #    the same standard slot (shin_L) -- an earlier reading called them a false
    #    friend and remapped them; that was wrong, and this pins it.
    for b in ("L_Shin", "R_Shin", "L_Thigh", "L_Foot", "L_Toe", "Head", "L_Hand"):
        assert m.get(b) == b, f"{b} should map to itself, got {m.get(b)}"
    print("  same-name slots preserved   OK")

    # 4. aux bones collapse onto the target's main bone.
    assert m.get("Hip_HJ_00") == "Hip", m.get("Hip_HJ_00")
    print("  aux collapse                OK -> Hip_HJ_00 -> Hip")

    # 5. A name in both games' NATIVE skeletons is the same bone, whatever slot
    #    each preset files it under.  The presets put different members of the
    #    Hip -> Spine_0..2 -> Neck_0..1 chain in spine_01/spine_02/neck:
    #        slot        mhws        re4
    #        pelvis      Hip         Hip   (+aux Spine_0)
    #        spine_01    Spine_0     Spine_1
    #        spine_02    Spine_2     Spine_2  (mhws aux: Spine_1)
    #        neck        Neck_0      Neck_1
    #    and composing them used to shift the chain a vertebra (two real Wilds ->
    #    Leon ports: 92 mm / 10 deg off at rest, 133 mm off with Spine_1 bent).
    #    The names, parents and order are the same in all three games.
    for b in ("Spine_0", "Spine_1", "Spine_2", "Neck_0", "Neck_1"):
        assert m.get(b) == b, (b, m.get(b))
    # Wilds' helpers follow their own base bone, not the slot's main
    assert m.get("Spine_1_HJ_00") == "Spine_1", m.get("Spine_1_HJ_00")
    assert m.get("Neck_0_HJ_00") == "Neck_0", m.get("Neck_0_HJ_00")
    assert m.get("Neck_1_HJ_00") == "Neck_1", m.get("Neck_1_HJ_00")
    back = bm.build_cross_game_map("re4.json", "mhws.json")
    for b in ("Spine_0", "Spine_1", "Spine_2", "Neck_0", "Neck_1"):
        assert back.get(b) == b, (b, back.get(b))
    m9s = bm.build_cross_game_map("re9.json", "mhws.json")
    assert m9s.get("Spine_0") == "Spine_0" and m9s.get("Neck_1") == "Neck_1"
    # root stays the port's own business (MHRS spells it Root)
    assert m.get("root") is None
    print("  shared native bones         OK -> Spine_0..2, Neck_0..1 identity; X_HJ_nn -> X")

    # 5. Collapses must be reported: a many-to-one mapping means geometrically
    #    distinct attach points merged, so the caller has to consider compensating
    #    the collider's local offset (~28mm for the knee case).
    #    Since knee_L became a slot the knee family collapses onto RE4R's knee
    #    helper rather than onto the shin -- still many-to-one, still reported.
    assert "L_Help_Knee_s" in m.collapsed, m.collapsed
    assert set(m.collapsed["L_Help_Knee_s"]) >= {"L_Knee", "L_Knee_HJ_00"},         m.collapsed["L_Help_Knee_s"]
    print(f"  collapse reporting          OK -> {len(m.collapsed)} merged targets, "
          f"L_Help_Knee_s <- {m.collapsed['L_Help_Knee_s']}")

    # 6. Cross-convention direction: names must actually change for RE9.
    m9 = bm.build_cross_game_map("mhws.json", "re9.json")
    assert m9.get("L_UpperArm") == "L_Arm_Upper", m9.get("L_UpperArm")
    assert m9.get("Head") == "Head_0", m9.get("Head")
    assert m9.get("L_Shin") == "L_Leg_Lower", m9.get("L_Shin")
    assert m9.get("L_Foot") == "L_Leg_Ankle", m9.get("L_Foot")
    print("  mhws -> re9 renames         OK -> L_UpperArm -> L_Arm_Upper, "
          "Head -> Head_0")

    # RE9's extra ankle joint is already an aux of foot_L in the preset, so the
    # "structural delta" the plan worried about resolves without special-casing.
    m94 = bm.build_cross_game_map("re9.json", "re4.json")
    assert m94.get("L_Leg_Foot") == "L_Foot", m94.get("L_Leg_Foot")
    print("  re9 L_Leg_Foot collapse     OK -> L_Foot (no special case needed)")

    # RE4R's ToeEnd has no RE9 counterpart; it must converge on the toe slot
    # rather than vanish.
    m49 = bm.build_cross_game_map("re4.json", "re9.json")
    assert m49.get("L_ToeEnd") == "L_Leg_Toes", m49.get("L_ToeEnd")
    print("  gap fill L_ToeEnd           OK -> L_Leg_Toes")

    # 6b. Bones the presets used to leave unregistered even though the games ship
    #     them natively (found by diffing the presets against native minimal
    #     skeletons): RE4R L/R_Palm and RE9 L/R_Leg_ToesEnd.  Registering them in
    #     the slot they belong to means a same-named source bone stays put instead
    #     of collapsing onto the main bone -- L_Palm -> L_Palm, not L_Palm -> L_Hand.
    #     RE4R's Neck_0 is not registered in re4.json; both native rigs have it,
    #     so the shared-native identity keeps it as itself.
    assert m.get("L_Palm") == "L_Palm", m.get("L_Palm")
    assert back.get("L_Palm") == "L_Palm", back.get("L_Palm")
    assert m94.get("L_Leg_ToesEnd") == "L_Toe", m94.get("L_Leg_ToesEnd")
    assert m49.get("Neck_0") == "Neck_0", m49.get("Neck_0")   # both rigs have it
    print("  native bones registered     OK -> L_Palm stays, L_Leg_ToesEnd -> L_Toe")

    # 7. Custom physics bones must NOT be in the map -- they travel with the model,
    #    so their names (and therefore hashes) are already identical, and the chain
    #    converter passes them through untouched.
    for b in ("hair_01", "skirt_L_02", "ct_wp_r_01"):
        assert m.get(b) is None, f"{b} should not be mapped"
    print("  custom bones pass through   OK")

    # 8. Every game the cross-game port is offered for must actually have a shipped
    #    preset under that exact game_code.  This caught a real bug: MH Rise's section
    #    key is "mhrs" but its preset says "MHR", so PORTABLE_GAMES held a code no
    #    preset answered to -- the MHRS entry could not resolve its own source game,
    #    and MHRS never appeared as a target.  Read from the source rather than
    #    restating the list, or the test and the code drift apart again.
    portable = _harness.read_literal("core/chain_convert_ops.py", "PORTABLE_GAMES")
    shipped = {}
    for fname in ("mhws.json", "mhwr.json", "re4.json", "re9.json",
                  "sf6.json", "dmc5.json", "oni.json"):
        mgr = bm.BoneMapManager()
        assert mgr.load_preset(fname), fname
        shipped.setdefault(mgr.preset_info.get("game_code"), fname)
    missing = [g for g in portable if g not in shipped]
    assert not missing, f"PORTABLE_GAMES codes with no preset: {missing} (have {sorted(shipped)})"
    assert "MHWI" not in portable, "MHWI is not RE Engine; its physics is mhw_ctc"
    print(f"  portable games resolve      OK -> {list(portable)}")

    # 8a. Onimusha's skeleton is MHWilds' by name (172 bones shared, 0 degrees apart),
    #     so MHWS -> ONI must rename nothing that both presets register.  A rename
    #     here would mean the draft preset drifted from the skeleton it was cut from.
    #     What may move is a bone only MHWS' preset knows (L_KneeDouble_HJ_00,
    #     L_UpperArmTwist_HJ_00 -- in neither shipped rig) collapsing onto its slot.
    oni = bm.build_cross_game_map("mhws.json", "oni.json")
    assert oni is not None
    om = bm.BoneMapManager()
    assert om.load_preset("oni.json")
    oni_names = {n for e in om.mapping_data.values()
                 for n in list(e.get("main", ())) + list(e.get("aux", ()))}
    renamed = {s: d for s, d in oni.mapping.items() if s != d and s in oni_names}
    assert not renamed, f"MHWS -> ONI renames bones ONI has: {sorted(renamed.items())[:6]}"
    assert len(oni.mapping) > 80, len(oni.mapping)
    print(f"  MHWS -> ONI is identity     OK -> {len(oni.mapping)} bones, "
          f"{sum(1 for s, d in oni.mapping.items() if s != d)} MHWS-only collapse")

    # 8b. One spelling for MH Rise, everywhere. It used to be three: the preset said
    #    "MHR", FAMILY_A said "MHR"/"MHWR", and everything else said "MHRS".
    #    build_cross_game_map keys CrossGameBoneMap off preset_info.game_code while
    #    the axis family (now mesh_port_ops.in_family_a, read from the game
    #    profile) and mesh_port._INSERT_RULES key off the other spelling, so a
    #    mismatch produces a silently EMPTY mapping -- no exception, no report, just
    #    nothing mapped. Pinned here because nothing else fails loudly on it.
    mgr = bm.BoneMapManager()
    assert mgr.load_preset("mhwr.json")
    assert mgr.preset_info.get("game_code") == "MHRS", mgr.preset_info
    gp = _harness.load_standalone("game_profile", "core/game_profile.py")
    assert gp.get("MHRS").bone_axes == "A"
    for stale in ("MHR", "MHWR"):
        try:
            gp.get(stale)
            raise AssertionError(f"{stale} is the old spelling; use MHRS")
        except KeyError:
            pass
    # and the composition it exists to enable must actually produce something
    for other in ("mhws.json", "re4.json", "re9.json"):
        for a, b in ((("mhwr.json"), other), (other, "mhwr.json")):
            cm = bm.build_cross_game_map(a, b)
            assert cm and len(cm) > 0, f"{a} -> {b} produced nothing"
    print("  MH Rise spelling pinned     OK -> MHRS in preset and profile")

    # 9. Every game pair must compose without blowing up, and every mapped name
    #    must land on a bone the target preset actually knows.
    games = ["mhws.json", "re4.json", "re9.json", "sf6.json", "dmc5.json", "mhwr.json",
             "oni.json"]
    pairs = 0
    for a in games:
        for b in games:
            if a == b:
                continue
            cm = bm.build_cross_game_map(a, b)
            assert cm is not None and len(cm) > 0, f"{a} -> {b} produced nothing"
            dst = bm.BoneMapManager()
            dst.load_preset(b)
            known = {n for e in dst.mapping_data.values()
                     for n in list(e.get("main", ())) + list(e.get("aux", ()))}
            # Helper bones live outside the standard-key system on purpose, so
            # their targets are not in the preset.  They get their own check below.
            helpers = set(bm._HELPER_NAME_MAP.get(
                (cm.src_game, cm.dst_game), {}).values())
            # ... and a bone in the target's native skeleton is a real bone
            # even when its preset does not file it under a slot (Neck_0, L_Wep).
            native = bm.native_bones(cm.dst_game)
            stray = sorted(set(cm.mapping.values()) - known - helpers - native)
            assert not stray, f"{a} -> {b} maps onto unknown target bones: {stray}"
            pairs += 1
    print(f"  all game pairs compose      OK -> {pairs} pairs, targets all known")

    # 10. The helper-bone map is the one place a bone name would be written out by
    #     hand on both sides with no preset to check it against.  It is empty now,
    #     and twist bones in particular must not come back into it: their names are
    #     per-character, not per-game.  Measured on the three shipped RE4 reference
    #     rigs, the same lower-leg twist bone is called L_Toe_Twist_s (ada),
    #     L_Foot_Twist_s0 (ashley) and L_Shin_Twist_s (leon); the old table spelled
    #     it leon's way and silently did nothing for the other two, because a missed
    #     key does not raise -- the bone merges into the segment bone instead and the
    #     whole roll gradient flattens onto one joint.  core/twist_chain.py resolves
    #     the chain structurally and resamples by normalised position instead.
    mp = _harness.load("mtk.core.mesh_port", "core/mesh_port.py")
    offenders = []
    for (src_game, dst_game), table in bm._HELPER_NAME_MAP.items():
        back = bm._HELPER_NAME_MAP.get((dst_game, src_game))
        assert back is not None, f"{src_game}->{dst_game} has no return direction"
        assert {v: k for k, v in table.items()} == back, (src_game, dst_game)
        offenders += [n for n in list(table) + list(table.values())
                      if "twist" in n.lower()]
    assert not offenders, (
        "twist bones are back in _HELPER_NAME_MAP: %r -- their names are "
        "per-character, use core/twist_chain.py" % sorted(set(offenders)))
    # The target rigs' twist bones must keep arriving through the insert rules,
    # since that is what backs every split target twist_chain produces.
    re9_rules = mp.insert_rules_for("RE9")
    twist_rules = sorted(n for n in re9_rules if "Twist" in n)
    assert len(twist_rules) == 32, len(twist_rules)
    print(f"  helper map free of twists   OK -> {len(bm._HELPER_NAME_MAP)} pair(s), "
          f"RE9 twist bones still built by {len(twist_rules)} insert rules")


if __name__ == "__main__":
    run()
    print("PASS")
