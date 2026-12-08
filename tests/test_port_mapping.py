"""core.port_mapping + core.skeleton_roles: the cross-game bone mapping pipeline.

Real skeletons where the repo has them: assets/reference_skeletons/*/*.bones.json
(MHWS, RE4, RE9, MHRS, ONI).  SF6 and Endfield have no reference in the repo, so
their rigs are built from names (SF6's from sf6.json, Endfield's from a 3ds Max
Biped rig as exported by the game) with heads where a test needs them.

    python tests/test_port_mapping.py
"""

import io
import json
import os
import contextlib

import _harness

ROOT = _harness.ROOT


def _load():
    _harness.setup()
    bm = _harness.load("mtk.core.bone_mapper", "core/bone_mapper.py", "mtk.core")
    sr = _harness.load("mtk.core.skeleton_roles", "core/skeleton_roles.py", "mtk.core")
    pm = _harness.load("mtk.core.port_mapping", "core/port_mapping.py", "mtk.core")
    mp = _harness.load("mtk.core.mesh_port", "core/mesh_port.py", "mtk.core")
    return bm, sr, pm, mp


def _ref(pm, rel):
    with open(os.path.join(ROOT, "assets", "reference_skeletons", rel), encoding="utf-8") as f:
        return [pm.Bone(n, p, tuple(h)) for n, p, h in json.load(f)["bones"]]


PRESET = {"MHWS": "mhws.json", "RE4": "re4.json", "RE9": "re9.json", "MHRS": "mhwr.json",
          "ONI": "oni.json", "SF6": "sf6.json"}
REF = {"MHWS": "mhws/MHWilds_Female.bones.json", "RE4": "re4/leon.bones.json",
       "RE9": "re9/leon.bones.json", "MHRS": "mhrs/f_shadow.bones.json",
       "ONI": "oni/musashi.bones.json"}


def _port(bm, pm, src_game, dst_game, src_bones=None, weighted=None):
    with contextlib.redirect_stdout(io.StringIO()):
        return bm.build_port_mapping(
            src_game, dst_game, src_bones if src_bones is not None else _ref(pm, REF[src_game]),
            _ref(pm, REF[dst_game]), weighted or {}, PRESET.get(src_game),
            PRESET.get(dst_game), fixed={"root", "Root"})


def _chain(pm, pairs):
    """Bones from ``[(name, parent)]`` with no heads."""
    return [pm.Bone(n, p) for n, p in pairs]


def _sf6_rig(pm):
    pairs = [("Root", ""), ("C_Hip", "Root"), ("C_Spine1", "C_Hip"), ("C_Spine2", "C_Spine1"),
             ("C_Chest", "C_Spine2"), ("C_Neck", "C_Chest"), ("C_Head", "C_Neck")]
    for s in "LR":
        pairs += [(f"{s}_Shoulder", "C_Chest"), (f"{s}_UpperArm", f"{s}_Shoulder"),
                  (f"{s}_ForeArm", f"{s}_UpperArm"), (f"{s}_Hand", f"{s}_ForeArm")]
        for f in ("Thumb", "Index", "Middle"):
            pairs += [(f"{s}_{f}1", f"{s}_Hand"), (f"{s}_{f}2", f"{s}_{f}1"),
                      (f"{s}_{f}3", f"{s}_{f}2")]
        for f in ("Ring", "Pinky"):      # SF6 keeps a metacarpal: Ring1..4, Pinky1..4
            pairs += [(f"{s}_{f}1", f"{s}_Hand")] + [
                (f"{s}_{f}{i}", f"{s}_{f}{i - 1}") for i in range(2, 5)]
        pairs += [(f"{s}_Thigh", "C_Hip"), (f"{s}_Knee", f"{s}_Thigh"),
                  (f"{s}_Foot", f"{s}_Knee"), (f"{s}_Metatarsal", f"{s}_Foot"),
                  (f"{s}_Toe", f"{s}_Metatarsal")]
    return _chain(pm, pairs)


def _biped_rig(pm):
    """Arknights: Endfield's naming (3ds Max Biped), as the game's FBX has it."""
    pairs = [("Root", ""), ("Bip001", "Root"), ("Bip001_Pelvis", "Bip001"),
             ("Bip001_Spine", "Bip001_Pelvis"), ("Bip001_Spine1", "Bip001_Spine"),
             ("Bip001_Spine2", "Bip001_Spine1"), ("Bip001_Neck", "Bip001_Spine2"),
             ("Bip001_Head", "Bip001_Neck")]
    for s in "LR":
        pairs += [(f"Bip001_{s}_Clavicle", "Bip001_Spine2"),
                  (f"Bip001_{s}_UpperArm", f"Bip001_{s}_Clavicle"),
                  (f"Bip001_{s}_Forearm", f"Bip001_{s}_UpperArm"),
                  (f"Bip001_{s}_Hand", f"Bip001_{s}_Forearm"),
                  (f"Bip001_{s}UpArmTwist", f"Bip001_{s}_UpperArm"),
                  (f"Bip001_{s}_Forearm_ty_minus", f"Bip001_{s}_Forearm"),
                  (f"Bip001_{s}_Thigh", "Bip001_Pelvis"),
                  (f"Bip001_{s}_Calf", f"Bip001_{s}_Thigh"),
                  (f"Bip001_{s}_Foot", f"Bip001_{s}_Calf"),
                  (f"Bip001_{s}_Toe0", f"Bip001_{s}_Foot"),
                  (f"{s}_sleeveA_01_jnt", f"Bip001_{s}_UpperArm")]
        for f in range(5):
            pairs += [(f"Bip001_{s}_Finger{f}", f"Bip001_{s}_Hand"),
                      (f"Bip001_{s}_Finger{f}1", f"Bip001_{s}_Finger{f}"),
                      (f"Bip001_{s}_Finger{f}2", f"Bip001_{s}_Finger{f}1")]
    return _chain(pm, pairs)


def run():
    bm, sr, pm, mp = _load()

    # ── homonyms: body part decides, not the name ──
    m, _ = _port(bm, pm, "SF6", "MHWS", _sf6_rig(pm))
    got = m.mapping()
    assert m.families == ("re_sf6", "re_classic"), m.families
    # SF6's L_Knee is the shin; MHWilds has a bone called L_Knee, which is the knee.
    assert got["L_Knee"] == "L_Shin", got["L_Knee"]
    assert got["L_Metatarsal"] == "L_Instep" and got["L_Toe"] == "L_Toe"
    print("  SF6 L_Knee -> MHWS L_Shin    OK (same name, different body part)")

    m, cross = _port(bm, pm, "MHWS", "RE4")
    got = m.mapping()
    # MHWilds: L_Instep is the ball (80 mm ahead of the ankle), L_Toe the tip;
    # RE4: L_Toe is the ball, L_ToeEnd the tip.
    assert got["L_Instep"] == "L_Toe" and m.row("L_Instep").origin == pm.ROLE
    assert got["L_Toe"] == "L_Toe"
    m2, _ = _port(bm, pm, "RE4", "MHWS")
    got2 = m2.mapping()
    assert got2["L_Toe"] == "L_Instep" and got2["L_ToeEnd"] == "L_Toe", (
        got2["L_Toe"], got2["L_ToeEnd"])
    assert any(c.source == "L_Toe" and c.other == "L_Toe" for c in m2.conflicts)
    print("  RE4/Wilds L_Toe              OK (ball <-> ball, tip <-> tip, conflict reported)")

    # ── trunk: proportional chain, preset's off-by-one overruled and reported ──
    for name in ("Spine_0", "Spine_1", "Spine_2", "Neck_0", "Neck_1", "Hip", "Head"):
        assert got[name] == name, (name, got.get(name))
    assert {c.source for c in m.conflicts} >= {"Spine_0", "Neck_0"}
    merges = m.merges()
    for n in ("Spine_0", "Spine_1", "Spine_2", "Neck_0", "Neck_1"):
        assert merges.get(n + "_HJ_00") == n, (n, merges.get(n + "_HJ_00"))
    # a helper merges into its nearest parent: L_Hand_HJ_01 hangs off L_Palm, HJ_00 off
    # L_Hand (author's rule, 2026-12-04)
    assert merges.get("L_Hand_HJ_01") == "L_Palm" and merges.get("L_Hand_HJ_00") == "L_Hand", (
        merges.get("L_Hand_HJ_01"), merges.get("L_Hand_HJ_00"))
    # preset beats a role *fallback*: Wilds' knee joint onto RE4's knee helper, not
    # into the shin (RE4 has no knee role).
    assert got["L_Knee"] == "L_Help_Knee_s" and m.row("L_Knee").origin == pm.PRESET
    assert cross.mapping["L_Shin"] == "L_Shin"
    print("  Wilds->RE4 trunk/knee        OK (Spine/Neck identity, HJ_00 into base, knee helper)")

    m, _ = _port(bm, pm, "MHWS", "MHRS")
    got = m.mapping()
    # 3 spine bones onto 2, 2 neck bones onto 1: ends stay ends.
    assert (got["Spine_0"], got["Spine_2"]) == ("Spine_00", "Spine_01"), got
    # the middle one sits at exactly .5 and goes to the lower bone (author's
    # decision, 2026-12-04)
    assert got["Spine_1"] == "Spine_00", got["Spine_1"]
    assert got["Neck_0"] == got["Neck_1"] == "Neck_00"

    # a role the target lacks falls back to the *last* bone of the fallback chain:
    # a neck onto a rig without one lands on the top of the spine, not its base
    fam = sr.role_table().families[0]
    src_res = sr.Resolution(fam, {"spine": ["a0", "a1", "a2"], "neck": ["n0", "n1"]})
    dst_res = sr.Resolution(fam, {"spine": ["S0", "S1", "S2"]})
    assert dict(sr.role_pairs(src_res, dst_res)) == {
        "a0": "S0", "a1": "S1", "a2": "S2", "n0": "S2", "n1": "S2"}
    dst_res = sr.Resolution(fam, {"spine": ["S0", "S1", "S2"], "neck": ["N0", "N1", "N2"]})
    assert dict(sr.role_pairs(src_res, dst_res))["n1"] == "N2"     # 2 onto 3: 0->0, 1->2
    dst_res = sr.Resolution(fam, {"spine": ["S0", "S1"]})
    assert [dict(sr.role_pairs(src_res, dst_res))[b] for b in ("a0", "a1", "a2")] == [
        "S0", "S0", "S1"]                                            # 3 onto 2: .5 goes down
    # every tie goes down, not only the first: 5 onto 3 puts a1 at .5 and a3 at 1.5
    # (banker's rounding would send 1.5 up to 2)
    five = sr.Resolution(fam, {"spine": ["a0", "a1", "a2", "a3", "a4"]})
    three = sr.Resolution(fam, {"spine": ["S0", "S1", "S2"]})
    assert [dict(sr.role_pairs(five, three))[f"a{i}"] for i in range(5)] == [
        "S0", "S0", "S1", "S1", "S2"]
    # MHRise's right hand is numbered differently from its left (R_Grip_00 palm).
    assert got["R_Palm"] == "R_Grip_00" and got["L_Palm"] == "L_Finger_09"
    assert got["R_RingF1"] == "R_Finger_09" and got["R_PinkyF1"] == "R_Finger_12"
    assert got["L_RingF1"] == "L_Finger_10" and got["L_PinkyF1"] == "L_Finger_13"
    print("  proportional spine 3->2      OK; MHRS right hand renumbering OK")

    # ── a shorter source chain leaves the target's middle bones to be inserted ──
    assert m.chain_gaps() == {}                                       # 3+2 onto 2+1
    m, _ = _port(bm, pm, "MHRS", "RE4")
    gaps = m.chain_gaps()
    assert set(gaps) == {"Spine_1", "Neck_1"}, gaps
    assert gaps["Spine_1"][:2] == ("Spine_0", "Spine_2") and abs(gaps["Spine_1"][2] - .5) < .01
    assert gaps["Neck_1"][:2] == ("Neck_0", "Head") and abs(gaps["Neck_1"][2] - .5) < .01
    # t is measured, not the index: musashi's Spine_1 sits 3/4 of the way up
    m, _ = _port(bm, pm, "MHRS", "ONI")
    assert abs(m.chain_gaps()["Spine_1"][2] - .747) < .01, m.chain_gaps()
    m, _ = _port(bm, pm, "MHWS", "RE4")
    assert m.chain_gaps() == {}
    # an end gap has no neighbour on one side and is left alone; t falls back to the
    # index when a bone has no position
    gm = pm.PortMapping({}, {n: pm.Bone(n) for n in "HABCD"},
                        [pm.MappingRow("x", 0, "A"), pm.MappingRow("y", 0, "C")], trunk=tuple("HABCD"))
    assert gm.chain_gaps() == {"B": ("A", "C", .5)}, gm.chain_gaps()
    print("  short chain gaps             OK (MHRS->RE4 Spine_1/Neck_1 at the reference's t)")

    # ── roles resolve every shipped reference to its profile's family ──
    _harness.load("mtk.core.game_profile", "core/game_profile.py", "mtk.core")
    _harness._pkg("mtk.games", os.path.join(ROOT, "games"))
    for code in REF:
        g = code.lower()
        _harness._pkg(f"mtk.games.{g}", os.path.join(ROOT, "games", g))
        prof = _harness.load(f"mtk.games.{g}.profile", f"games/{g}/profile.py",
                             f"mtk.games.{g}").PROFILE
        res = sr.resolve(_ref(pm, REF[code]))
        assert res is not None and res.family.name == prof.role_family, (code, res)
        assert prof.max_weights_per_vertex <= prof.weight_widths[-1]
    print("  profile role_family          OK (every reference resolves to it)")

    # ── position fallback: only inside the mapped ancestor's subtree, scaled ──
    tgt = [pm.Bone("Hip", "", (0, 0, 1.0)), pm.Bone("Spine_0", "Hip", (0, 0, 1.1)),
           pm.Bone("L_Thigh", "Hip", (0.1, 0, 0.9)), pm.Bone("L_Shin", "L_Thigh", (0.1, 0, 0.5)),
           pm.Bone("L_Foot", "L_Shin", (0.1, 0, 0.1)), pm.Bone("Head", "Spine_0", (0, 0, 1.7)),
           pm.Bone("R_Thigh", "Hip", (-0.1, 0, 0.9)), pm.Bone("R_Shin", "R_Thigh", (-0.1, 0, 0.5)),
           pm.Bone("R_Foot", "R_Shin", (-0.1, 0, 0.1)), pm.Bone("Neck_0", "Spine_0", (0, 0, 1.5))]
    src = [pm.Bone("pelvis", "", (0, 0, 1.0)), pm.Bone("thigh.L", "pelvis", (0.1, 0, 0.9)),
           pm.Bone("Q", "thigh.L", (0.1, 0, 0.52)),      # 20 mm from L_Shin: inside 0.02 * 1.6
           pm.Bone("P", "thigh.L", (0.1, 0, 0.30)),      # 200 mm from anything: stays
           pm.Bone("R", "pelvis", (-0.1, 0, 0.51))]      # near R_Shin, but outside the subtree...
    m = pm.suggest(src, tgt, overrides={"pelvis": "Hip", "thigh.L": "L_Thigh",
                                        "Q_unused": "L_Foot"},
                   known={"Q", "P", "R"}, target_joints=None)
    assert m.row("Q").target == "L_Shin" and m.row("Q").origin == pm.POSITION
    assert not m.row("P").mapped and m.row("P").action == pm.MERGE
    assert m.merges()["P"] == "thigh.L"
    # R's mapped ancestor is the pelvis -> Hip, whose subtree holds R_Shin: allowed.
    assert m.row("R").target == "R_Shin"
    # ...but a bone under the thigh is never matched to the other leg.
    src2 = src[:2] + [pm.Bone("S", "thigh.L", (-0.1, 0, 0.51))]
    m = pm.suggest(src2, tgt, overrides={"pelvis": "Hip", "thigh.L": "L_Thigh"}, known={"S"})
    assert not m.row("S").mapped
    print("  position fallback            OK (tolerance, subtree, merge otherwise)")

    # ── actions, losses, manual layer, REasy file format ──
    m, _ = _port(bm, pm, "MHWS", "RE4", weighted={"Spine_0": 900, "Spine_0_HJ_00": 300,
                                                  "L_Shin": 500, "Hair_00": 40})
    src_bones = _ref(pm, REF["MHWS"]) + [pm.Bone("Hair_00", "Head", (0, 0, 1.7))]
    m, _ = _port(bm, pm, "MHWS", "RE4", src_bones,
                 {"Spine_0": 900, "Spine_0_HJ_00": 300, "L_Shin": 500, "Hair_00": 40})
    assert m.row("Hair_00").action == pm.ADD and "Hair_00" in m.kept()
    assert m.row("root").mapped is False and "root" not in m.merges()
    losses = {(l.kind, l.sources, l.target) for l in m.losses()}
    assert ("merge", ("Spine_0", "Spine_0_HJ_00"), "Spine_0") in losses, losses
    m.set_action("L_Shin", pm.DROP)
    assert ("drop", ("L_Shin",), "") in {(l.kind, l.sources, l.target) for l in m.losses()}
    saved = m.to_json()
    assert json.loads(saved)["format"] == "reasy-bone-mapping"
    fresh, _ = _port(bm, pm, "MHWS", "RE4", src_bones)
    fresh.apply_json(saved)
    assert fresh.row("L_Shin").action == pm.DROP and fresh.dropped() == ["L_Shin"]
    fresh.apply_json(json.dumps({"format": "reasy-bone-mapping", "version": 1,
                                 "entries": {"L_Knee": {"target": "L_Shin"}}}))
    assert fresh.row("L_Knee").target == "L_Shin" and fresh.row("L_Knee").origin == pm.LOADED
    try:
        fresh.apply_json("{}")
        raise AssertionError("accepted a non-mapping file")
    except ValueError:
        pass
    print("  actions / losses / json      OK (ADD custom, MERGE furniture, DROP listed)")

    rows = [{"A": .5, "B": .5}, {"A": .4, "B": .3, "C": .3}, {"C": 1.0}]
    assert pm.influence_overflow(rows, {}, 2) == (1, 3)
    assert pm.influence_overflow(rows, {"B": "A"}, 2) == (0, 2)
    assert pm.influence_overflow(rows, {"C": None}, 1) == (2, 2)
    assert pm.influence_overflow(rows, {}, 2, splits={"C": ["X", "Y", "Z"]}) == (2, 5)
    print("  influence overflow           OK")

    # ── port_losses: only weighted bones count; a merge into an unweighted bone is a
    #    rename (measured: SOR_00's Spine_0 carries 0 vertices, its HJ_00 all of them) ──
    from types import SimpleNamespace
    plan = SimpleNamespace(renames=[("Spine_1", "Spine_00")],
                           merges=[("Spine_0_HJ_00", "Spine_0"), ("Spine_2", "Spine_1")],
                           drops=["Prop"], splits=[("L_ArmTwist", [("T1", .5), ("T2", .5)])])
    final, splits = pm.final_names(plan)
    assert final["Spine_2"] == "Spine_00" and final["Prop"] is None, final
    assert splits == {"L_ArmTwist": ["T1", "T2"]}
    lossless = ({"Spine_0_HJ_00": 9}, [{"Spine_0_HJ_00": 1.0}] * 9, {"body": {"Spine_0_HJ_00"}})
    assert pm.port_losses(plan, lossless, 8) == []
    weights = ({"Spine_0": 3, "Spine_0_HJ_00": 9, "Spine_1": 4, "Spine_2": 2, "Prop": 1,
                "L_ArmTwist": 5, "Zero": 0},
               [{"Spine_0": .5, "Spine_0_HJ_00": .5}, {"L_ArmTwist": .6, "Spine_1": .4},
                {"Prop": 1.0}],
               {"body": {"Spine_0", "Spine_0_HJ_00", "Spine_1", "Spine_2", "L_ArmTwist"}})
    got = {(kind, detail) for _key, kind, detail in pm.port_losses(plan, weights, 2, 2)}
    assert got == {("merge", (("Spine_0", "Spine_0_HJ_00"), "Spine_0", 12)),
                   ("merge", (("Spine_1", "Spine_2"), "Spine_00", 6)),
                   ("drop", (("Prop",), "", 1)),
                   ("influences", (1, 3)),
                   ("palette", ("", 4))}, got
    # The palette is per .mesh file: two objects under the limit each, over it together.
    two = ({"A": 1, "B": 1, "C": 1}, [{"A": 1.0}, {"B": 1.0}, {"C": 1.0}],
           {"hair": {"A", "B"}, "body": {"B", "C"}})
    none = SimpleNamespace(renames=[], merges=[], drops=[], splits=[])
    got = [d for _k, kind, d in pm.port_losses(none, two, 8, 2, mesh_label="x.mesh")
           if kind == "palette"]
    assert got == [("x.mesh", 3)], got
    print("  port losses                  OK (merge into unweighted = none; split, drop, palette per file)")

    # ── a non-RE source: Endfield (3ds Max Biped) onto MHWS and RE4 ──
    biped = _biped_rig(pm)
    res = sr.resolve(biped)
    assert res.family.name == "biped", res.family.name
    for dst in ("MHWS", "RE4"):
        with contextlib.redirect_stdout(io.StringIO()):
            m, _ = bm.build_port_mapping(None, dst, biped, _ref(pm, REF[dst]), {},
                                         None, PRESET[dst], fixed={"root", "Root"})
        got = m.mapping()
        assert [got[f"Bip001_Spine{s}"] for s in ("", "1", "2")] == [
            "Spine_0", "Spine_1", "Spine_2"], got
        assert got["Bip001_Neck"] == "Neck_0" and got["Bip001_Pelvis"] == "Hip"
        assert got["Bip001_L_Calf"] == "L_Shin" and got["Bip001_L_Foot"] == "L_Foot"
        assert got["Bip001_L_Toe0"] == ("L_Instep" if dst == "MHWS" else "L_Toe")
        assert [got[f"Bip001_L_Finger1{i}"] for i in ("", "1", "2")] == [
            "L_IndexF1", "L_IndexF2", "L_IndexF3"]
        assert got["Bip001_L_Finger0"] == "L_Thumb1"
        # nothing in the source game's skeleton is known here: helpers are kept
        assert m.row("Bip001_L_Forearm_ty_minus").action == pm.ADD
        assert m.row("L_sleeveA_01_jnt").action == pm.ADD
        # one neck bone onto two: Neck_1 is inserted between Neck_0 and the head
        assert set(m.chain_gaps()) == {"Neck_1"}, m.chain_gaps()
    print("  Endfield biped -> MHWS/RE4   OK (spine 3->3, neck->Neck_0, toe by part)")

    # ── build_port_plan carries the explicit merges and drops ──
    plan = mp.build_port_plan(
        ["Hip", "Spine_0", "Spine_0_HJ_00", "Twist", "Twist_HJ", "Hair", "Gone"],
        type("C", (), {"src_game": "MHWS", "dst_game": "RE4",
                       "mapping": {"Hip": "Hip", "Spine_0": "Spine_0"},
                       "get": lambda self, n, d=None: self.mapping.get(n, d)})(),
        src_parents={"Spine_0": "Hip", "Spine_0_HJ_00": "Spine_0", "Twist": "Spine_0",
                     "Twist_HJ": "Twist", "Hair": "Spine_0", "Gone": "Hip"},
        twist_transfer={"Twist": [("A", 0.5), ("B", 0.5)]},
        merge_into={"Spine_0_HJ_00": "Spine_0", "Twist_HJ": "Twist"}, drop_bones=["Gone"])
    assert ("Spine_0_HJ_00", "Spine_0") in plan.merges
    # a merge into a bone being split walks on to its mapped ancestor
    assert ("Twist_HJ", "Spine_0") in plan.merges
    assert plan.drops == ["Gone"] and "Hair" in plan.passthrough
    print("  plan: explicit merges/drops  OK")

    # ── every shipped reference has a bone table ──
    refdir = os.path.join(ROOT, "assets", "reference_skeletons")
    for g in os.listdir(refdir):
        for f in os.listdir(os.path.join(refdir, g)):
            if f.lower().endswith(".fbx"):
                side = os.path.join(refdir, g, os.path.splitext(f)[0] + ".bones.json")
                assert os.path.isfile(side), f"no bone table for {g}/{f}"
    print("  reference bone tables        OK")
    print("PASS")


if __name__ == "__main__":
    run()
