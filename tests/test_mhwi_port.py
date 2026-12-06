"""core.mhwi_port -- the id partitioning and constants an MHWI -> MHWS rebuild needs.

mod3 has no bone names, only a ``boneFunction`` id, so every routing decision in this
port is a number-range test.  That makes the ranges load-bearing in a way a name-based
port's are not: a bone in the wrong partition is not a mismatch anyone sees, it is
cloth silently welded to the body or a base joint silently dropped.

The ranges are pinned against the shipped MHWI reference rig's own bone list, so a
table edit that disagrees with the reference fails here rather than drifting.
"""

import json
import os

import _harness

mp = _harness.load("mtk.core.mhwi_port", "core/mhwi_port.py")


def _load_preset(filename):
    """A shipped bone preset, from the directory ``build_cross_game_map`` reads.

    ``assets/presets/bone/``, not ``import/`` -- the two differ (``import/`` carries
    the aux candidates the X presets need), and only this one is what the port sees.
    """
    path = os.path.join(_harness.ROOT, "assets", "presets", "bone", filename)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


#: Every bone in the MHWI reference (``f_mesh Armature``, 86 bones), read out of
#: Blender 2026-08-15.  All must classify as ``base``: the reference is a bare body
#: with no cloth, so one ``physics`` or ``unknown`` here means the ranges are wrong.
REFERENCE_RIG_IDS = (
    list(range(0, 22)) + list(range(30, 64)) + [64, 66, 67, 69]
    + list(range(70, 78)) + list(range(80, 86)) + [101, 102, 103, 104]
    + list(range(247, 255))
)


def name(i):
    return "MhBone_%03d" % i


def run():
    # ── 1. Name parsing accepts exactly one format ───────────────────────────
    assert mp.bone_id("MhBone_013") == 13
    assert mp.bone_id("MhBone_000") == 0
    assert mp.bone_id("MhBone_511") == 511
    # What a rig might otherwise carry: RE-style names, Blender's dedup suffix, an
    # empty slot.  Each must be None rather than raising or half-matching.
    for bad in ("Hip", "MhBone_13", "MhBone_0013", "MhBone_013.001", "", None):
        assert mp.bone_id(bad) is None, bad
    print("  name parsing                OK -> only MhBone_NNN, dedup suffix rejected")

    # ── 2. The shipped reference rig is entirely base skeleton ───────────────
    for i in REFERENCE_RIG_IDS:
        assert mp.classify(name(i)) == "base", i
    print(f"  reference rig all base      OK -> {len(REFERENCE_RIG_IDS)} bones")

    # ── 3. Base and physics never overlap ────────────────────────────────────
    # The whole design rests on this: no id is both, so a range test is sufficient
    # here where mesh_port has to fall back to reporting.
    for i in range(0, 512):
        n = name(i)
        assert not (mp.is_base_bone(n) and mp.is_physics_bone(n)), i
    print("  partitions disjoint         OK -> 0..511 checked exhaustively")

    # ── 4. 255 is a sentinel, not a bone ─────────────────────────────────────
    # It sits inside the physics window numerically; only an explicit exclusion
    # keeps mod3's "no parent" / "no such bone" marker out of the cloth group.
    assert mp.classify("MhBone_255") == "unknown"
    assert not mp.is_physics_bone("MhBone_255")
    print("  sentinel 255 excluded       OK -> not routed as physics")

    # ── 5. Physics window edges, and the gaps that are not physics ───────────
    for i in (150, 200, 246, 256, 400, 511):
        assert mp.classify(name(i)) == "physics", i
    for i in (22, 29, 78, 79, 86, 99, 105, 149):
        assert mp.classify(name(i)) == "unknown", i
    assert mp.classify(name(247)) == "base"
    print("  id windows                  OK -> 150-246 / 256-511 physics, gaps unknown")

    # ── 6. partition() covers its input and sorts ────────────────────────────
    names = [name(i) for i in (13, 300, 22, 151, 0, 255)] + ["Hip"]
    got = mp.partition(names)
    assert got["base"] == ["MhBone_000", "MhBone_013"], got
    assert got["physics"] == ["MhBone_151", "MhBone_300"], got
    assert got["unknown"] == ["Hip", "MhBone_022", "MhBone_255"], got
    assert sum(len(v) for v in got.values()) == len(names)
    print("  partition covers input      OK -> nothing dropped, groups sorted")

    # ── 7. The offset is the sole number, not the hip number ─────────────────
    # Guards the one substitution that sinks every ported model 2.7 cm: 1.02 is
    # Hip-to-Hip and reads just as plausible in isolation, and 1.0518 is
    # mesh-sole-to-mesh-sole, which is unstable -- a T-pose conversion moves a mesh
    # sole by 8 mm.  The right figure puts MHWI's sole on MHWilds' ground plane.
    assert mp.SOLE_OFFSET_Z == 1.0468
    print("  sole offset pinned          OK -> 1.0468, not 1.02 and not 1.0518")

    # ── 8. Thumb rotations are mirror-symmetric and hit the right joints ─────
    left, right = mp.THUMB_ROTATIONS["L"], mp.THUMB_ROTATIONS["R"]
    assert len(left) == len(right) == 2
    for (lname, laxis, lang), (rname, raxis, rang) in zip(left, right):
        assert mp.classify(lname) == mp.classify(rname) == "base"
        # Rotation axes are axial vectors: mirroring across x=0 keeps x, flips y/z.
        assert abs(laxis[0] - raxis[0]) < 1e-9, (laxis, raxis)
        assert abs(laxis[1] + raxis[1]) < 1e-9, (laxis, raxis)
        assert abs(laxis[2] + raxis[2]) < 1e-9, (laxis, raxis)
        assert abs(lang - rang) < 0.01, (lang, rang)
    # The third phalanx is carried by its parents; rotating it too would double the
    # swing on the fingertip.
    assert [n for n, _a, _d in left] == ["MhBone_031", "MhBone_032"]
    assert [n for n, _a, _d in right] == ["MhBone_048", "MhBone_049"]
    print("  thumb rotations             OK -> L/R mirrored, applied at joints 1 and 2")

    _parent_chain_checks()


def _parent_chain_checks():
    """The ancestry walk that keeps a chain from being dropped with its parent.

    MHWI 064/067 are the leg skirt attach bones. They are *base* by id, so
    transplant_physics used to look up the presets, find nothing, and orphan the bone
    -- and since its children then had no parent either, the whole skirt went with it.
    """
    # A skirt chain: physics bones under 064, which hangs off the hip.
    parents = {
        "MhBone_013": None,             # Hip
        "MhBone_064": "MhBone_013",     # L skirt attach -- base, unmapped
        "MhBone_300": "MhBone_064",     # skirt chain root (physics)
        "MhBone_301": "MhBone_300",
        "Orphaned": None,
    }
    chain = mp.physics_parent_chain(parents, "MhBone_301")
    assert chain == [("MhBone_300", True), ("MhBone_064", False),
                     ("MhBone_013", False)], chain
    # Nearest first, and each ancestor labelled with whether it keeps its own name.
    assert chain[0][1] is True and chain[1][1] is False
    assert mp.physics_parent_chain(parents, "Orphaned") == []
    assert mp.physics_parent_chain(parents, "nope") == []
    print("  parent chain                OK -> nearest first, physics flagged")

    # A cycle must terminate rather than hang the port.
    assert mp.physics_parent_chain({"a": "b", "b": "a"}, "a") == [
        ("b", False), ("a", False)]
    print("  cycle guard                 OK -> malformed rig reports, not hangs")

    # The overrides are the two the user named, and they are *base* bones whose preset
    # entry is the pelvis -- which is the whole reason they need naming here.
    assert set(mp.PHYSICS_PARENT_OVERRIDES) == set(mp.PORT_TARGET_ORDER)
    assert mp.PHYSICS_PARENT_OVERRIDES["MHWS"] == {"MhBone_064": "L_Thigh",
                                                   "MhBone_067": "R_Thigh"}
    assert mp.PHYSICS_PARENT_OVERRIDES["MHRS"] == {"MhBone_064": "L_Leg_00",
                                                   "MhBone_067": "R_Leg_00"}
    for table in mp.PHYSICS_PARENT_OVERRIDES.values():
        assert set(table) == {"MhBone_064", "MhBone_067"}
        for src in table:
            assert mp.classify(src) == "base", src
            assert not mp.is_physics_bone(src), src
    assert mp.physics_parent_overrides("MHRS")["MhBone_064"] == "L_Leg_00"
    assert mp.physics_parent_overrides("nope") is mp.PHYSICS_PARENT_OVERRIDES["MHWS"]
    print("  skirt overrides             OK -> 064/067 base, aimed at the thighs")

    # The destination is a bone *name*, and _graft_parent drops it silently when the
    # target rig has no such bone -- so a name for the wrong game is indistinguishable
    # from no override at all. Check each against that game's own preset, which is the
    # only place the real bone names live.
    native = json.load(open(os.path.join(_harness.ROOT, "assets", "native_skeletons",
                                         "base_bones.json"), encoding="utf-8"))
    for game, table in mp.PHYSICS_PARENT_OVERRIDES.items():
        preset = _load_preset(mp.PORT_TARGETS[game]["preset"])
        for side, src in (("L", "MhBone_064"), ("R", "MhBone_067")):
            entry = preset["mappings"][f"thigh_{side}"]
            assert table[src] == entry["main"][0], (game, src, entry)
            # The preset is only a proxy; the rig is what _graft_parent looks in.
            assert table[src] in native[game]["bones"], (game, table[src])
    print("  override destinations       OK -> each game's own thigh_L/R, on its rig")


if __name__ == "__main__":
    run()
    print("PASS")
