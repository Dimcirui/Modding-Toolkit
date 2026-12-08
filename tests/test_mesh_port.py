"""core.mesh_port.build_port_plan -- the rig half of a cross-game mesh port.

Runs against the shipped bone presets, using each preset's own bone names as a
stand-in rig, so it also catches a preset edit that breaks the port.  The four
outcomes a source bone can have (rename / merge / pass through / insert) are
asymmetric between directions, and the test pins that asymmetry: MHWS -> RE4 is
mostly merging (MHWilds carries ~39 helper bones nobody else has) while RE4 -> MHWS
is mostly inserting the same set back.
"""

import _harness


def _preset_bones(bm, fname):
    """Every bone a preset registers -- a usable stand-in for that game's rig."""
    mgr = bm.BoneMapManager()
    assert mgr.load_preset(fname), fname
    names, mains = set(), set()
    for entry in mgr.mapping_data.values():
        for n in entry.get("main", ()):
            names.add(n)
            mains.add(n)
        for n in entry.get("aux", ()):
            names.add(n)
    return names, mains


#: Bones the native minimal skeletons carry that no preset registers -- found by
#: importing the games' own .fbxskel/.refskel files and diffing against the presets.
#: A stand-in rig built from a preset alone would be missing exactly these, which is
#: the set insertion is about, so they are added back here.  They stay out of the
#: presets on purpose: RE4R's Neck_0 is not MHWilds' Neck_0 (its neck slot is Neck_1),
#: and registering it would flip the validated Neck_0 -> Neck_1 mapping.
NATIVE_EXTRA = {
    "re4.json": {"Neck_0", "L_Wep", "R_Wep", "Null_Offset", "root"},
    "re9.json": {"L_Wep", "R_Wep", "GroundAngle", "R_Prop_Hip_A", "root",
                 "C_Prop_Spine_A", "C_Prop_Spine_B", "C_Prop_Spine_C",
                 "C_Prop_Hip_A", "C_Prop_Hip_B"}
    # The four-segment twist chains: real on both shipped RE9 rigs, in no preset
    # (the standard keys do not reach helper bones), and the port has to build the
    # segments the source lacks rather than merge the ones it has into the limb.
    | {f"{s}_{limb}_Twist_{i}"
       for s in ("L", "R")
       for limb in ("Arm_Upper", "Arm_Lower", "Leg_Upper", "Leg_Lower")
       for i in range(4)},
    # MHWilds' extra knee joint: real on both shipped rigs, and colliders attach to
    # it, but it is neither a main nor an aux in mhws.json -- bone_mapper's
    # _PRESET_GAP_FILL is what routes it to the shin slot.
    "mhws.json": {"L_Knee", "R_Knee", "Neck_1", "root"},
}


def run():
    bpy, ns = _harness.setup(version=(4, 3, 0))
    bm = _harness.load_standalone("bone_mapper", "core/bone_mapper.py")
    # Into the package tree, not standalone: mesh_port imports SOLE_OFFSET_Z from
    # mhwi_port rather than keeping a second copy of a measured constant.
    mhwi = _harness.load("mtk.core.mhwi_port", "core/mhwi_port.py", "mtk.core")
    mp = _harness.load("mtk.core.mesh_port", "core/mesh_port.py", "mtk.core")

    # ── rig origin convention ────────────────────────────────────────────────
    # Measured on the reference bodies: MHWilds' root is on the ground and its Hip
    # rides 1.02 above it, while MHRS's Root and Waist_00 are the same point. So a
    # port between the two conventions has to move the model, and one between two
    # games of the same convention must not.
    assert mp.RIG_ORIGIN["MHWS"] == "GROUND" and mp.RIG_ORIGIN["MHRS"] == "PELVIS"
    for a, b in (("MHWS", "RE4"), ("RE4", "RE9"), ("RE9", "MHWS"), ("MHWS", "MHWS")):
        assert mp.origin_shift(a, b) == 0.0, (a, b)
    # Leaving a pelvis frame lifts the model; entering one drops it.
    assert mp.origin_shift("MHRS", "MHWS") == mhwi.SOLE_OFFSET_Z
    assert mp.origin_shift("MHWS", "MHRS") == -mhwi.SOLE_OFFSET_Z
    # Exactly reversible -- a round trip must not resize anyone. This is the whole
    # reason it is one constant rather than a per-model measurement.
    for a, b in (("MHWS", "MHRS"), ("MHRS", "RE9")):
        assert mp.origin_shift(a, b) + mp.origin_shift(b, a) == 0.0, (a, b)
    # The constant is imported, not restated, so the two pipelines cannot drift.
    assert "SOLE_OFFSET_Z" not in open(
        _harness.ROOT + "/core/mesh_port.py", encoding="utf-8").read().split(
            "from .mhwi_port import")[0]
    # An unregistered game is assumed GROUND rather than guessed at: every RE Engine
    # game measured so far is, so that is the way to be wrong least often.
    assert mp.origin_shift("SOMETHING_NEW", "MHWS") == 0.0
    assert mp.origin_shift("SOMETHING_NEW", "MHRS") == -mhwi.SOLE_OFFSET_Z
    print("  rig origin convention       OK -> MHRS shifts, RE-to-RE does not")

    # ── MHRS insert rules cover the whole rig ────────────────────────────────
    # Checked against the shipped assets rather than a restated list: every bone
    # MHRS has that the preset does not fill has to have a placement rule, or the
    # port reports it as unplaceable and refuses to run. 79 base bones - 51 the
    # preset maps - Root (plumbing) = 27.
    import json as _json
    _base = set(_json.load(open(
        _harness.ROOT + "/assets/native_skeletons/base_bones.json",
        encoding="utf-8"))["MHRS"]["bones"])
    _pre = _json.load(open(_harness.ROOT + "/assets/presets/bone/mhwr.json",
                           encoding="utf-8"))["mappings"]
    _mapped = set()
    for _v in _pre.values():
        _m = _v.get("main")
        _mapped.update([_m] if isinstance(_m, str) else (_m or []))
        _mapped.update(_v.get("aux") or [])
    rules = mp.insert_rules_for("MHRS")
    need = (_base - _mapped) - mp.PLUMBING_BONES
    assert len(need) == 27, sorted(need)
    assert not (need - set(rules)), sorted(need - set(rules))
    # No rule for a bone MHRS does not have -- a typo here would place a phantom.
    assert not (set(rules) - _base), sorted(set(rules) - _base)
    # Every colocate anchor must be a bone the preset actually produces, or the
    # rule silently finds nothing to sit on.
    for name, (rule, anchor) in rules.items():
        if rule == "colocate":
            assert anchor in _mapped, (name, anchor)
    # The palm pair is the one that cannot be {s}-templated: the right hand's palm
    # is called R_Grip_00 because it doubles as the weapon grip.
    assert rules["L_Finger_09"] == ("colocate", "L_Arm_03")
    assert rules["R_Grip_00"] == ("colocate", "R_Arm_03")
    # _W helpers ride a joint that is not always their parent: L_Arm_00_W hangs off
    # L_Arm_00 but sits on L_Arm_01, 137.5 mm away.
    assert rules["L_Arm_00_W"] == ("colocate", "L_Arm_01")
    print(f"  MHRS insert rules           OK -> {len(need)} unmapped bones, all placed")

    # ── the plumbing root is a name, not a constant ──────────────────────────
    # MHWS/RE4/RE9 spell it "root", MHRS spells it "Root", and RE Engine binds by
    # name hash -- so pass-through is only correct when the two agree. Caught by
    # the first real MHWS -> MHRS run: it produced 79 bones of which 6 were the
    # wrong 6, because every reference bone parented to Root then had no parent to
    # be inserted under.
    for g in ("MHWS", "RE4", "RE9"):
        assert mp.plumbing_root(g) == "root", g
    assert mp.plumbing_root("MHRS") == "Root"
    assert mp.plumbing_root("SOMETHING_NEW") == "root"
    assert mp.PLUMBING_BONES == {"root", "Root"}

    cm_to = bm.build_cross_game_map("mhws.json", "mhwr.json")
    plan = mp.build_port_plan(["root", "Hip", "L_UpperArm"], cm_to, dst_game="MHRS")
    assert ("root", "Root") in plan.renames, plan.renames
    assert "root" not in plan.passthrough
    # and back again
    cm_from = bm.build_cross_game_map("mhwr.json", "mhws.json")
    back = mp.build_port_plan(["Root", "Waist_00"], cm_from, dst_game="MHWS")
    assert ("Root", "root") in back.renames, back.renames
    # Two games that agree must not rename it -- this path is every port that
    # already worked, and it has to stay a no-op.
    same = mp.build_port_plan(["root", "Hip"],
                              bm.build_cross_game_map("mhws.json", "re4.json"),
                              dst_game="RE4")
    assert not [r for r in same.renames if r[0] == "root"], same.renames
    assert "root" in same.passthrough
    # A rig that already carries the target spelling is left alone rather than
    # ending up with two origin bones.
    both = mp.build_port_plan(["root", "Root", "Hip"], cm_to, dst_game="MHRS")
    assert not [r for r in both.renames if r[0] == "root"], both.renames
    print("  plumbing root renamed       OK -> root <-> Root, no-op when they agree")

    mhws_bones, mhws_mains = _preset_bones(bm, "mhws.json")
    re4_bones, re4_mains = _preset_bones(bm, "re4.json")
    re9_bones, _re9_mains = _preset_bones(bm, "re9.json")
    mhws_bones |= NATIVE_EXTRA["mhws.json"]
    re4_bones |= NATIVE_EXTRA["re4.json"]
    re9_bones |= NATIVE_EXTRA["re9.json"]

    # Per-asset physics bones are not in any preset; they must survive untouched,
    # because their names -- and so their hashes -- are already right in the target.
    CUSTOM = ["hair_01", "skirt_L_02", "ct_wp_r_01"]

    # ── 1. MHWS -> RE4: the merge-heavy direction ────────────────────────────
    m = bm.build_cross_game_map("mhws.json", "re4.json")
    plan = mp.build_port_plan(sorted(mhws_bones) + CUSTOM + ["L_Knee", "R_Knee"],
                              m, src_main_names=mhws_mains, dst_bones=re4_bones)
    print(f"  mhws -> re4 plan            OK -> {plan.summary()}")

    for b in CUSTOM:
        assert b in plan.passthrough, b
    assert not any(b in dict(plan.renames) or b in dict(plan.merges) for b in CUSTOM)
    print("  custom bones untouched      OK -> 3 passed through")

    merges = dict(plan.merges)
    renames = dict(plan.renames)

    # MHWilds' extra knee joint DOES have an RE4R counterpart now that knee_L is a
    # real slot: it renames to RE4R's knee helper instead of merging onto the shin.
    # The thing being pinned either way is that its weights never vanish.
    assert renames.get("L_Knee") == "L_Help_Knee_s", renames.get("L_Knee")
    assert "L_Knee" not in merges, "it renames now, it does not merge away"
    assert "L_Shin" not in merges, "L_Shin is the survivor, not the merged one"
    print("  L_Knee -> RE4R knee helper  OK -> renamed, not merged into L_Shin")

    # Helpers collapse onto the anatomical bone even when neither is named like the
    # target: the source preset's main bone wins the tie.
    assert merges.get("Hip_HJ_00") == "Hip", merges.get("Hip_HJ_00")
    assert merges.get("COG") == "Hip", merges.get("COG")
    print("  HJ helpers merge into base  OK -> Hip_HJ_00, COG -> Hip")

    # Same name in both native rigs: kept as itself, with its own helper merged
    # into it -- not shifted a vertebra (RE4 issue 3).
    for b in ("Spine_0", "Spine_1", "Spine_2", "Neck_0", "Neck_1"):
        assert b not in renames and b not in merges, (b, renames.get(b), merges.get(b))
    assert merges.get("Spine_1_HJ_00") == "Spine_1", merges.get("Spine_1_HJ_00")
    assert merges.get("Neck_0_HJ_00") == "Neck_0", merges.get("Neck_0_HJ_00")
    print("  spine/neck kept as is       OK -> Spine_0..2, Neck_0..1 identity, X_HJ_00 -> X")

    # ... so nothing has to be synthesised for them either.
    inserts = {n: (r, a) for n, r, a in plan.inserts}
    assert "Neck_0" not in inserts and "Spine_0" not in inserts, inserts
    print(f"  target-only bones inserted  OK -> {sorted(inserts)}")

    # L_Palm is registered on both sides now, so it is carried across rather than
    # merged onto the hand or re-invented.
    assert "L_Palm" not in merges and "L_Palm" not in inserts, "L_Palm should survive"
    print("  L_Palm carried across       OK -> not merged, not re-inserted")

    assert not plan.uninsertable, plan.uninsertable
    print("  nothing unplaceable         OK")

    # Every one of these games has the same neck chain (Spine_2 -> Neck_0 -> Neck_1
    # -> Head).  The presets file different members under the neck slot, which used
    # to shift the chain and leave the source's Neck_1 clashing with the renamed
    # Neck_0; the shared-native identity removes the shift, so no clash remains.
    assert not any(src.startswith(("Neck_", "Spine_")) for src, _ in plan.clashes), plan.clashes
    assert plan.ok
    print("  no spine/neck name clash    OK")

    # 1b. The source game's own rig furniture must not survive the port.  A bone in
    #     MHWilds' native skeleton that RE4R has no slot for is *skeleton*, not model,
    #     so it merges into its nearest mapped ancestor -- while a per-asset bone with
    #     the same lack of mapping is model data and passes through untouched.  Before
    #     this, only preset-registered helpers merged, so half of one family survived.
    #     The stand-in has to be a bone mhws.json does NOT list -- L_Elbow_HJ_00 used
    #     to qualify, but it now occupies the elbow_L slot and renames instead.
    native = {"L_Wrist_HJ_00", "L_Hand"}
    parents = {b: None for b in mhws_bones}
    parents.update({"L_Wrist_HJ_00": "L_Hand", "hair_01": "L_Hand"})
    plan_f = mp.build_port_plan(sorted(mhws_bones) + ["L_Wrist_HJ_00", "hair_01"], m,
                                src_main_names=mhws_mains, dst_bones=re4_bones,
                                src_parents=parents, src_native_bones=native)
    assert dict(plan_f.merges).get("L_Wrist_HJ_00") == "L_Hand", plan_f.merges
    assert "hair_01" in plan_f.passthrough, plan_f.passthrough
    assert "L_Wrist_HJ_00" not in plan_f.passthrough
    print("  rig furniture merges        OK -> helper merged, per-asset bone kept")

    # ── 2. RE4 -> MHWS: the same rig delta, seen from the other side ─────────
    back = bm.build_cross_game_map("re4.json", "mhws.json")
    hj_rules = {"L_Shoulder_HJ_00": ("colocate", "L_Shoulder")}
    plan_b = mp.build_port_plan(sorted(re4_bones) + CUSTOM, back,
                                src_main_names=re4_mains, dst_bones=mhws_bones,
                                extra_rules=hj_rules)
    print(f"  re4 -> mhws plan            OK -> {plan_b.summary()}")

    ins_b = {n: (r, a) for n, r, a in plan_b.inserts}
    # L_Knee 不再需要凭空插入：knee_L 成为槽位后，RE4R 的膝辅助骨改名就是它。
    # 少插一根就少一根靠 colocate 猜出来的坐标，这是好事，但得钉住。
    assert "L_Knee" not in ins_b, ins_b.get("L_Knee")
    assert dict(plan_b.renames).get("L_Help_Knee_s") == "L_Knee", plan_b.renames
    assert ins_b.get("COG") == ("colocate", "Hip"), ins_b.get("COG")
    assert ins_b.get("L_Shoulder_HJ_00") == ("colocate", "L_Shoulder")
    print("  extra_rules feed HJ table   OK -> MHWS helpers placed, not guessed")

    # Direction asymmetry, stated as a fact rather than a hope: MHWilds has helpers
    # RE4R does not, so going out destroys more than it creates.
    assert len(plan.merges) > len(plan.inserts), (len(plan.merges), len(plan.inserts))
    # The round trip is lossy and stays lossy -- plan_b starts from re4_bones, which
    # no longer holds the merged-away helpers, so they are simply gone.  What the
    # return direction must not do is destroy at the same rate.  (The older form of
    # this, inserts > merges coming back, was a proxy that stopped holding at 4 vs 4
    # once the aux slots let helpers round-trip by name instead of by colocate
    # guess -- same coverage, fewer invented positions.)
    assert len(plan_b.merges) * 4 < len(plan.merges), (len(plan_b.merges),
                                                       len(plan.merges))
    assert len(plan_b.inserts) >= len(plan_b.merges), (len(plan_b.inserts),
                                                       len(plan_b.merges))
    print(f"  direction asymmetry         OK -> out {len(plan.merges)} merges, "
          f"back {len(plan_b.merges)} merges / {len(plan_b.inserts)} inserts")

    # ── 3. Cross-convention direction (RE9), where names share nothing ───────
    m9 = bm.build_cross_game_map("mhws.json", "re9.json")
    plan9 = mp.build_port_plan(sorted(mhws_bones) + CUSTOM, m9,
                               src_main_names=mhws_mains, dst_bones=re9_bones)
    r9 = dict(plan9.renames)
    assert r9.get("L_Thigh") == "L_Leg_Upper", r9.get("L_Thigh")
    # Into the survivor under its source name (merges run before renames); the
    # survivor then becomes L_Leg_Upper.
    assert dict(plan9.merges).get("L_ThighTwist_HJ_00") == "L_Thigh"
    # Every merge lands on a bone the source rig has: a merge into a target-game
    # name made a vertex group of that name before the rename got there, and the
    # renamed bone's own weights were left on a temporary group (2026-12-08).
    for p_, src_list in ((plan, set(mhws_bones) | set(CUSTOM) | {"L_Knee", "R_Knee"}),
                         (plan_b, set(re4_bones) | set(CUSTOM)),
                         (plan9, set(mhws_bones) | set(CUSTOM))):
        bad = [(a, b) for a, b in p_.merges if b not in src_list]
        assert not bad, bad[:5]
    ins9 = {n: (r, a) for n, r, a in plan9.inserts}
    # Not colocated with the ankle: measured on three native RE9 rigs, L_Leg_Foot
    # hangs directly below it at the toe joint's height (X/Y within 0.5 mm of the
    # ankle, Z within 1.3 mm of the toes).  Colocating put it ~70 mm too high and
    # pivoted the forefoot from the ankle.
    assert ins9.get("L_Leg_Foot") == ("drop", ("L_Leg_Ankle", "L_Leg_Toes")),         ins9.get("L_Leg_Foot")
    # Both halves of a paired anchor get the side expansion, not just the first.
    assert dict((n, a) for n, _r, a in plan9.inserts).get("R_Leg_Foot") ==         ("R_Leg_Ankle", "R_Leg_Toes")
    # The palm is carried by a rename now, not rebuilt: MHWS and RE9 each list one
    # aux under hand_L, so the source's own palm bone (position and weights) becomes
    # the target's instead of collapsing into the hand.  The insert rule stays for
    # source rigs that genuinely have no palm -- checked against the table below.
    assert r9.get("L_Palm") == "L_Hand_Palm", r9.get("L_Palm")
    assert "L_Hand_Palm" not in ins9, ins9.get("L_Hand_Palm")
    # RE9's twist chain: the nodes MHWilds also has arrive by rename through the
    # twist slots -- real position and real weights, instead of a bone invented at a
    # measured fraction.  The fraction rule stays for the nodes MHWilds lacks (its
    # arms stop at three, RE9 has four; its shins have no twist chain at all).
    assert r9.get("L_UpperArmTwist_HJ_00") == "L_Arm_Upper_Twist_0",         r9.get("L_UpperArmTwist_HJ_00")
    assert "L_Arm_Upper_Twist_0" not in ins9, ins9.get("L_Arm_Upper_Twist_0")
    assert ins9.get("L_Arm_Upper_Twist_3") == (
        "fraction", ("L_Arm_Upper", "L_Arm_Lower", 1.0)), ins9.get("L_Arm_Upper_Twist_3")
    assert ins9.get("R_Leg_Lower_Twist_2") == (
        "fraction", ("R_Leg_Lower", "R_Leg_Ankle", 2 / 3)), ins9.get("R_Leg_Lower_Twist_2")
    print(f"  mhws -> re9 plan            OK -> {plan9.summary()}")

    # Palm rides on Hand, not on the midpoint to the finger roots it parents: measured
    # 12.0 mm vs 47.0 mm off the real bone on the MHWS rig, and Hand wins on all four
    # rigs tested.  Pinned because "midpoint of its children" is the intuitive guess.
    for game, hand in (("RE9", "L_Arm_Hand"), ("RE4", "L_Hand"), ("MHWS", "L_Hand")):
        rules = mp.insert_rules_for(game)
        palm = [n for n in rules if n.endswith("Palm") and n.startswith("L_")]
        assert palm, game
        assert rules[palm[0]] == ("colocate", hand), (game, rules[palm[0]])
    print("  Palm co-locates on Hand     OK -> 3 games, not the child midpoint")

    # ── 4. A target bone with no rule must be reported, never guessed ────────
    plan_x = mp.build_port_plan(sorted(mhws_bones), m, src_main_names=mhws_mains,
                                dst_bones=re4_bones | {"Spine_3"})
    assert "Spine_3" not in plan_x.uninsertable, "unknown bones are not the port's job"
    # An insertion whose anchor will not exist has nowhere to go.  Ancestor-walking
    # is not the answer -- L_Knee's parent L_Thigh sits 400 mm away at the hip -- so
    # it must surface as unplaceable instead of landing somewhere plausible-looking.
    class _Map:
        src_game, dst_game = "SRC", "RE4"
        mapping = {"Spine_2": "Spine_2"}

        def get(self, name, default=None):
            return self.mapping.get(name, default)

    plan_y = mp.build_port_plan(["Spine_2"], _Map(), dst_bones={"Spine_2", "Neck_0"})
    assert not any(n == "Neck_0" for n, _r, _a in plan_y.inserts), plan_y.inserts
    assert "Neck_0" in plan_y.uninsertable, plan_y.uninsertable
    assert not plan_y.ok
    print("  unplaceable reported        OK -> no anchor, no silent placement")


if __name__ == "__main__":
    run()
    print("PASS")
