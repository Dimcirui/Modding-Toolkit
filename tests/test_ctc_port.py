"""core.ctc_port -- what one MHWI chain becomes in MHWilds.

Everything pinned here fails *silently* if it drifts.  Chain physics is the one
subsystem where a wrong value produces a file that exports, loads and inspects
clean, and only misbehaves once the game boots -- so the offline suite is the only
place a mistake can still be cheap.

The four that would otherwise go unnoticed:

* the ``AngleMode`` 3 collision.  Both enums have a value 3 and they mean different
  shapes, so an ``int()`` round-trip is wrong in a way nothing downstream reports.
* flag translation has to **clear** as well as set.  The defaults it is layered over
  already carry ``AngleLimit``, so an OR-only version turns every chain's angle limit
  on and the bug looks like "MHWI chains are stiff in Wilds".
* clustering keys the *output*.  Keyed on ctc's source fields instead, two chains
  differing only in a dropped field emit two byte-identical ChainSettings.
* the unit rule is per field.  Gravity is already metric in the scene and node radii
  are not, so both a blanket /100 and a blanket 1:1 are wrong.

The mapping itself is the user's, measured in game across both titles.  It is pinned,
not re-derived: "these two fields have similar names so they must correspond" is
exactly the reasoning it exists to prevent.
"""

import _harness

cp = _harness.load("mtk.core.ctc_port", "core/ctc_port.py")


def run():
    # ── 1. The AngleMode 3 collision ─────────────────────────────────────────
    # ctc 3 is Oval; chain2 3 is LimitConeBox and Oval lives at 4.
    assert cp.translate_angle_mode("3") == "4", cp.translate_angle_mode("3")
    assert cp.translate_angle_mode(3) == "4"          # int input, string enum out
    for v in ("0", "1", "2"):
        assert cp.translate_angle_mode(v) == v, v
    # Out of range is None, never a silent fallback to Free -- that would drop a
    # limit the author set.
    assert cp.translate_angle_mode("4") is None
    assert cp.translate_angle_mode("") is None
    for v in ("0", "1", "2"):
        assert cp.translate_collision_shape(v) == v
    assert cp.translate_collision_shape("3") is None  # chain2-only StretchCapsule
    print("  angle mode / shape          OK -> ctc Oval(3) lands on chain2 Oval(4)")

    # ── 2. Bit layouts match the two addons' own tables ──────────────────────
    # ctc's documented defaults must decode to the flags its source says they are;
    # if either bit table were transcribed wrong, this is where it shows.
    col = cp.decode_bits(cp.CTC_COLLISION_BITS, cp.CTC_COLLISION_DEFAULT)
    assert col == {"CollisionFlags_None": False, "CollisionSelfEnable": False,
                   "CollisionModelEnable": True, "CollisionVGroundEnable": False}, col
    cha = cp.decode_bits(cp.CTC_CHAIN_BITS, cp.CTC_CHAIN_DEFAULT)
    assert [k for k, v in cha.items() if v] == [
        "AngleLimitEnable", "AngleLimitRestitutionEnable",
        "EndRotConstraintEnable", "StretchBothEnable"], cha
    # The group default decomposes exactly, with no leftover bits -- a leftover would
    # mean this is the .chain vocabulary, where 4/65536/131072 mean other things.
    named = 0
    for name in ("RootRotation", "AngleLimit", "WindDefault", "EnableEnvWind",
                 "CollisionCharacter"):
        named |= cp.CHAIN2_GROUP_ATTR[name]
    assert named == cp.GROUP_DEFAULTS["attrFlags"] == 99331, named
    assert cp.CHAIN2_GROUP_ATTR["ScaleAnimation"] == 4          # .chain puts this at 65536
    assert cp.CHAIN2_GROUP_ATTR["CollisionCharacter"] == 65536  # .chain puts this at 131072
    print("  bit tables                  OK -> 99331 decodes exactly, chain2 vocabulary")

    # ── 3. Translation sets AND clears ───────────────────────────────────────
    m = cp.translate_flags(cp.CTC_COLLISION_DEFAULT, cp.CTC_CHAIN_DEFAULT)
    # Every routed flag appears in exactly one of the two masks, never neither.
    for domain, table in (("group", cp.CHAIN2_GROUP_ATTR),
                          ("settings", cp.CHAIN2_SETTINGS_ATTR)):
        on, off = m[f"{domain}_on"], m[f"{domain}_off"]
        assert on & off == 0, (domain, on, off)
        for _flag, routes in cp.FLAG_ROUTES.items():
            for d, target in routes:
                if d != domain:
                    continue
                bit = table[target]
                assert (on | off) & bit, (domain, target)
    # A chain with the angle limit off must clear it out of the 99331 default.
    off_all = cp.translate_flags(0, 0)
    group = cp.apply_flags(cp.GROUP_DEFAULTS["attrFlags"],
                           off_all["group_on"], off_all["group_off"])
    assert not group & cp.CHAIN2_GROUP_ATTR["AngleLimit"], group
    assert group & cp.CHAIN2_GROUP_ATTR["RootRotation"]     # untouched bits survive
    assert group & cp.CHAIN2_GROUP_ATTR["EnableEnvWind"]
    print("  flag set/clear              OK -> AngleLimit clears out of 99331")

    # ── 4. VGround is the one bit that fans out to two domains ──────────────
    vg = cp.translate_flags(cp.CTC_COLLISION_BITS["CollisionVGroundEnable"], 0)
    assert vg["group_on"] & cp.CHAIN2_GROUP_ATTR["CollisionVGround"]
    assert vg["settings_on"] & cp.CHAIN2_SETTINGS_ATTR["VirtualGroundRoot"]
    no_vg = cp.translate_flags(0, 0)
    assert no_vg["settings_off"] & cp.CHAIN2_SETTINGS_ATTR["VirtualGroundRoot"]
    # ...and clearing it must not disturb the settings' own Default bit.
    settings = cp.apply_flags(cp.SETTINGS_DEFAULTS["settingsAttrFlags"],
                              no_vg["settings_on"], no_vg["settings_off"])
    assert settings == cp.CHAIN2_SETTINGS_ATTR["Default"], settings
    print("  vground fan-out             OK -> group + settings, Default preserved")

    # ── 5. Dropped flags are reported only when actually set ────────────────
    quiet = cp.translate_flags(0, 0)
    assert quiet["dropped"] == (), quiet["dropped"]
    loud = cp.translate_flags(cp.CTC_COLLISION_BITS["CollisionFlags_None"],
                              cp.CTC_CHAIN_BITS["AngleFreeEnable"]
                              | cp.CTC_CHAIN_BITS["PartBlendEnable"])
    assert set(loud["dropped"]) == {"CollisionFlags_None", "AngleFreeEnable",
                                    "PartBlendEnable"}, loud["dropped"]
    # No flag is both routed and discarded.
    assert not set(cp.FLAG_ROUTES) & set(cp.DISCARDED_FLAGS)
    # Every ctc bit is accounted for -- routed or explicitly dropped, never forgotten.
    all_ctc = set(cp.CTC_COLLISION_BITS) | set(cp.CTC_CHAIN_BITS)
    assert all_ctc == set(cp.FLAG_ROUTES) | set(cp.DISCARDED_FLAGS), all_ctc
    print("  dropped flags               OK -> every ctc bit routed or declared")

    # ── 5b. The BASIC tier routes one flag and touches nothing else ─────────
    # AngleLimitEnable is the only ctc flag measured to behave the same in MHWilds;
    # the rest share a name and not a meaning, so BASIC must leave the target's own
    # value alone -- neither set nor cleared.
    b = cp.translate_flags(cp.CTC_COLLISION_DEFAULT, cp.CTC_CHAIN_DEFAULT, "BASIC")
    only = cp.CHAIN2_GROUP_ATTR["AngleLimit"]
    assert b["group_on"] | b["group_off"] == only, (b["group_on"], b["group_off"])
    assert b["settings_on"] == b["settings_off"] == 0
    assert set(b["deferred"]) == set(cp.FLAG_ROUTES) - cp.BASIC_FLAGS
    # ...and it still *clears* when the source says off, or Basic would be no mode
    # at all for the one flag it does carry.
    off = cp.translate_flags(0, 0, "BASIC")
    assert off["group_off"] == only and off["group_on"] == 0
    grp = cp.apply_flags(cp.GROUP_DEFAULTS["attrFlags"],
                         off["group_on"], off["group_off"])
    assert not grp & cp.CHAIN2_GROUP_ATTR["AngleLimit"]
    # Every other routed bit of the default survives BASIC untouched.
    for name in ("CollisionModel", "StretchBoth", "EndRotConstraint"):
        bit = cp.CHAIN2_GROUP_ATTR[name]
        assert bool(grp & bit) == bool(cp.GROUP_DEFAULTS["attrFlags"] & bit), name
    # A vground chain must not touch settingsAttrFlags under BASIC either.
    vg = cp.translate_flags(cp.CTC_COLLISION_BITS["CollisionVGroundEnable"], 0, "BASIC")
    assert vg["settings_on"] == vg["settings_off"] == 0
    assert cp.BASIC_FLAGS <= set(cp.FLAG_ROUTES) and "ALL" in cp.FLAG_MODES
    print("  basic flag tier             OK -> angle limit only, rest left alone")

    # ── 6. Units are per field, not blanket ─────────────────────────────────
    # Gravity is already metric in the scene: MHW Model Editor divided it on import.
    values = {"Gravity": (0.0, -9.8, 0.0), "Damping": 0.1, "TransForceCoef": 0.2,
              "SpringCoef": 0.01, "WindRate": 0.1}
    fields, report = cp.build_settings(values, cp.CTC_COLLISION_DEFAULT,
                                       cp.CTC_CHAIN_DEFAULT)
    assert fields["gravity"] == (0.0, -9.8, 0.0), fields["gravity"]
    assert fields["damping"] == 0.1
    # the more movement ctc passes on, the less chain2 follows rigidly
    assert abs(fields["reduceSelfDistanceRate"] - 0.8) < 1e-9
    for given, want in ((0.0, 1.0), (1.0, 0.0), (1.5, 0.0), (-0.5, 1.0)):
        out, _ = cp.build_settings({"TransForceCoef": given}, 4, 39)
        assert out["reduceSelfDistanceRate"] == want
    assert fields["springForce"] == 0.01
    assert abs(fields["windEffectCoef"] - 0.05) < 1e-9, fields["windEffectCoef"]
    # Node radii are the field that IS in centimetres.
    node, unmapped = cp.build_node({"BoneColRadius": 1.6, "AngleLimitRadius": 0.2618,
                                    "AngleMode": "1", "CollisionShape": "1"})
    assert not unmapped, unmapped
    assert abs(node["collisionRadius"] - 0.016) < 1e-9, node["collisionRadius"]
    assert node["angleLimitRad"] == 0.2618          # radians on both sides, no scaling
    print("  units                       OK -> gravity 1:1, node radius x0.01")

    # ── 6b. Mass rides the node mapping, not the discard list ───────────────
    node2, _ = cp.build_node({"Mass": 2.5})
    assert node2["gravityCoef"] == 2.5, node2
    assert "Mass" not in cp.DISCARDED_NODE_FIELDS
    # WidthRate stays dropped, which is why Oval cannot port faithfully even though
    # ANGLE_MODE_MAP has a destination for it.
    assert "WidthRate" in cp.DISCARDED_NODE_FIELDS
    assert cp.translate_angle_mode("3") is not None
    print("  Mass -> gravityCoef         OK -> node gravity multiplier carried")

    # ── 6c. Angle limit frames ──────────────────────────────────────────────
    # Roll matters for Hinge and Oval only; a cone is symmetric about its X axis.
    assert not cp.needs_roll("0") and not cp.needs_roll("1")
    assert cp.needs_roll("2") and cp.needs_roll("3")
    assert cp.FRAME_FORWARD_AXIS == "X"

    # The relocalisation maths itself lives in core/bone_correction and is checked
    # in tests/test_bone_correction.py, next to the module that owns it.
    print("  angle limit frame           OK -> roll-sensitivity table, forward axis")

    # ── 7. Nothing is mapped twice, and every target is a real field ────────
    dsts = [d for _s, d, _f in cp.CHAIN_TO_SETTINGS]
    assert len(dsts) == len(set(dsts)), dsts
    assert set(dsts) <= set(cp.SETTINGS_DEFAULTS), set(dsts) - set(cp.SETTINGS_DEFAULTS)
    srcs = [s for s, _d, _f in cp.CHAIN_TO_SETTINGS]
    assert not set(srcs) & set(cp.DISCARDED_CHAIN_FIELDS)
    node_srcs = [s for s, _d, _f in cp.NODE_TO_CHAIN2]
    assert not set(node_srcs) & set(cp.DISCARDED_NODE_FIELDS)
    assert cp.VECTOR_CHAIN_FIELDS <= set(srcs)
    # SETTINGS_TRANSLATED must cover everything build_settings computes, or the
    # clustering key silently ignores a field that varies per chain.
    assert set(cp.SETTINGS_TRANSLATED) == set(dsts) | {"settingsAttrFlags",
                                                       "groupDefaultAttr"}
    print("  table integrity             OK -> no double mapping, targets all exist")

    # ── 8. Dropped chain fields are reported ────────────────────────────────
    values2 = dict(values, ReflectCoef=0.1, LimitForce=1.0, ColGroup=1)
    _f2, report2 = cp.build_settings(values2, cp.CTC_COLLISION_DEFAULT,
                                     cp.CTC_CHAIN_DEFAULT)
    assert set(report2["dropped_fields"]) == {"ReflectCoef", "LimitForce", "ColGroup"}
    assert report["dropped_fields"] == ()
    print("  dropped fields              OK -> reported, never silently paired")

    # ── 9. Clustering keys the output, not the source ───────────────────────
    # Two chains differing only in a dropped field must share one ChainSettings.
    a, _ = cp.build_settings(values, 4, 39)
    b, _ = cp.build_settings(dict(values, ReflectCoef=0.9), 4, 39)
    assert cp.settings_key(a) == cp.settings_key(b)
    # Two chains differing in a mapped field must not.
    c, _ = cp.build_settings(dict(values, Damping=0.5), 4, 39)
    assert cp.settings_key(a) != cp.settings_key(c)
    # ...nor two differing only in a flag, since flags reach groupDefaultAttr.
    d, _ = cp.build_settings(values, 4, 0)
    assert cp.settings_key(a) != cp.settings_key(d)
    clusters = cp.cluster_settings([("ch0", a), ("ch1", b), ("ch2", c), ("ch3", d)])
    assert [ids for _f, ids in clusters] == [["ch0", "ch1"], ["ch2"], ["ch3"]], clusters
    print("  clustering                  OK -> merges on output, splits on flags")

    # ── 10. Float noise does not split a cluster ────────────────────────────
    # 0.1 * 0.5 and 0.05 are different floats; keyed raw they would emit two settings.
    e, _ = cp.build_settings(dict(values, WindRate=0.1), 4, 39)
    f, _ = cp.build_settings(dict(values, WindRate=0.1 + 1e-12), 4, 39)
    assert e["windEffectCoef"] != f["windEffectCoef"]
    assert cp.settings_key(e) == cp.settings_key(f)
    print("  cluster precision           OK -> rounding absorbs multiply noise")

    # ── 11. Group and settings get the same group mask ──────────────────────
    grp = cp.build_group(4, 39)
    st, _ = cp.build_settings(values, 4, 39)
    for name in ("AngleLimit", "CollisionModel", "StretchBoth", "EndRotConstraint"):
        bit = cp.CHAIN2_GROUP_ATTR[name]
        assert bool(grp["attrFlags"] & bit) == bool(st["groupDefaultAttr"] & bit), name
    # The group keeps its own untranslated defaults.
    assert grp["clspFlags0"] == -1 and grp["nodeInterpolationMode"] == "3"
    print("  group/settings sync         OK -> same routed bits on both sides")

    # ── 12. The sphere rule is degenerate in every component ────────────────
    s = cp.sphere_as_capsule("MhBone_013", (0.0, 0.0, 0.0), 0.12)
    assert s["begin_bone"] == s["end_bone"] == "MhBone_013"
    assert s["begin_offset"] == s["end_offset"] == (0.0, 0.0, 0.0)
    assert s["begin_radius"] == s["end_radius"] == 0.12
    assert s["shape"] == cp.CLSP_SHAPE_CAPSULE
    # A real capsule keeps its two ends distinct but still shares one radius, since
    # ccl has no per-end radius to carry.
    c2 = cp.capsule("MhBone_001", "MhBone_002", (0.0, 0.0, 0.0), (0.0, -0.129, 0.017),
                    0.088)
    assert c2["begin_bone"] != c2["end_bone"]
    assert c2["begin_offset"] != c2["end_offset"]
    assert c2["begin_radius"] == c2["end_radius"] == 0.088
    print("  collision shapes            OK -> sphere degenerate, capsule preserved")

    # ── 13. Defaults carry no second copy of the collider filter path ───────
    # the game profile (chain_convert.collider_filter) is the single source; a duplicate here
    # is a second thing to keep right when MHWilds' path changes.
    assert "colliderFilterInfoPath" not in cp.SETTINGS_DEFAULTS
    assert "id" not in cp.SETTINGS_DEFAULTS      # assigned at export
    assert cp.SETTINGS_DEFAULTS["gravity"] == (0.0, -9.8, 0.0)
    # per-game tuning lives in the game profiles (chain_convert.chain2_header), not here
    assert "calculateMode" not in cp.HEADER_DEFAULTS and "wilds_unkn1" not in cp.HEADER_DEFAULTS
    bits, mask, over = cp.collider_bits(3)
    assert bits == [1, 2, 4] and mask == 7 and over == 0
    bits, mask, over = cp.collider_bits(33)
    assert bits[30] == 1 << 30 and bits[31:] == [0, 0] and over == 2 and mask == (1 << 31) - 1
    assert -1 not in bits and mask != -1
    assert all(cp.HEADER_DEFAULTS[f"collisionFilterHit{i}"] == "0" for i in range(8))
    print("  defaults                    OK -> no duplicated cfil path, no id")


if __name__ == "__main__":
    run()
    print("PASS")
