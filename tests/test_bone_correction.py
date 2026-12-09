"""core.bone_correction — derive C from two rigs, gated by the signed-permutation test.

The module is deliberately free of bpy/mathutils, so the geometry is checked here for
real rather than mocked: exact signed permutations, the 2-degree gate, the table
fallback, and the rule that a bone which fails the gate is never silently given an
identity correction.

The numbers the gate is tuned against were measured live in Blender 5.1 on the
three-game dataset (RE4R vs RE9 rigs: 22 of 104 bone pairs clean, the rest 1.6-25.6
degrees off); see docs/chain_chain2_plan.md.
"""

import math

import _harness

# RE9's real corrections, as assets/skeleton_specs/re9_axes.json stores them.
C_LEG_L = ((0, 1, 0), (-1, 0, 0), (0, 0, 1))
C_FLIP_X = ((1, 0, 0), (0, -1, 0), (0, 0, -1))


def rot_x(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))


class Bone:
    def __init__(self, name, mat):
        self.name = name
        self._m = mat

    @property
    def matrix_local(self):
        outer = self

        class M:
            @staticmethod
            def to_3x3():
                return outer._m
        return M


class Bones:
    def __init__(self, bones):
        self._d = {b.name: b for b in bones}

    def get(self, name):
        return self._d.get(name)


class Arm:
    def __init__(self, name, bones):
        self.name = name
        self.data = type("D", (), {"bones": Bones(bones)})()


class Map:
    def __init__(self, d):
        self.mapping = d

    def get(self, k, default=None):
        return self.mapping.get(k, default)


def run():
    bpy, ns = _harness.setup(version=(4, 3, 0))
    bc = _harness.load_standalone("bone_correction", "core/bone_correction.py")

    # --- geometry primitives -------------------------------------------------
    assert bc.is_rotation(bc.IDENTITY) and bc.is_rotation(C_LEG_L)
    assert not bc.is_rotation(((2.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0))), "scale must fail"
    assert bc.mat_apply(C_LEG_L, (1.0, 0.0, 0.0)) == (0.0, -1.0, 0.0)
    # inverse must undo it
    back = bc.mat_apply(bc.inverse_rotation(C_LEG_L), (0.0, -1.0, 0.0))
    assert all(abs(a - b) < 1e-9 for a, b in zip(back, (1.0, 0.0, 0.0))), back
    print("  primitives                  OK -> rotation check, apply, inverse")

    for deg in (0, 1, 2, 5, 30, 90, 180):
        got = bc.angle_between(bc.IDENTITY, rot_x(deg))
        assert abs(got - deg) < 1e-6, (deg, got)
    print("  angle_between               OK -> exact on 0..180 deg, no sign double cover")

    snapped, dev = bc.nearest_signed_permutation(C_LEG_L)
    assert snapped == tuple(tuple(float(v) for v in r) for r in C_LEG_L)
    assert dev < 1e-9, dev
    # a rotation nowhere near an axis relabeling must be rejected outright
    assert bc.nearest_signed_permutation(rot_x(45)) == (None, None)
    print("  nearest_signed_permutation  OK -> exact match, 45deg rejected")

    # --- the gate ------------------------------------------------------------
    # Threshold sits in the gap the live measurement showed (clean bones <=1.03deg,
    # nearest contaminated one 1.62deg).  Pin both sides, since loosening it would let
    # pose contamination through silently.
    cmap = Map({"L_Thigh": "L_Leg_Upper"})
    for deg, expect_derived in ((0, True), (1, True), (2, False), (10, False)):
        src = Arm("src", [Bone("L_Thigh", bc.IDENTITY)])
        # dst rest = src rest @ C, plus a synthetic pose delta of `deg`
        dst_mat = bc.mat_mul(bc.mat_mul(bc.IDENTITY, C_LEG_L), rot_x(deg))
        dst = Arm("dst", [Bone("L_Leg_Upper", dst_mat)])
        cs = bc.derive_bone_correction(src, dst, cmap, src_game="mhws", dst_game="re9")
        c = cs.get("L_Thigh")
        if expect_derived:
            assert c is not None and c.origin == "derived", (deg, cs.summary())
            assert c.matrix == tuple(tuple(float(v) for v in r) for r in C_LEG_L)
        else:
            assert c is None and cs.rejected, (deg, cs.summary())
            assert cs.rejected[0][0] == "L_Thigh"
    print(f"  gate ({bc.DEFAULT_TOLERANCE_DEG}deg)              "
          "OK -> passes at 1deg, rejects at 2deg")

    # --- table fallback ------------------------------------------------------
    src = Arm("src", [Bone("L_Thigh", bc.IDENTITY)])
    dst = Arm("dst", [Bone("L_Leg_Upper", bc.mat_mul(C_LEG_L, rot_x(10)))])
    cs = bc.derive_bone_correction(src, dst, cmap, table={"L_Leg_Upper": C_LEG_L},
                                   src_game="mhws", dst_game="re9")
    c = cs.get("L_Thigh")
    assert c is not None and c.origin == "table" and not cs.rejected, cs.summary()
    assert c.deviation_deg is not None and c.deviation_deg > 2, c.deviation_deg
    print(f"  table fallback              OK -> {c!r}")

    # A failing bone with no table entry must be REJECTED, never given identity --
    # a silent identity writes physics in the wrong convention, and broken chain
    # physics only fails at boot.
    cs = bc.derive_bone_correction(src, dst, cmap, table={"SomeOtherBone": C_FLIP_X})
    assert not cs.corrections and len(cs.rejected) == 1, cs.summary()
    print("  no silent identity          OK -> rejected instead")

    # --- no reference skeleton ----------------------------------------------
    cs = bc.derive_bone_correction(src, None, cmap, table={"L_Leg_Upper": C_LEG_L},
                                   src_game="mhws", dst_game="re9")
    assert cs.get("L_Thigh").origin == "table", cs.summary()
    # table-only mode with nothing in the table at all = caller is knowingly running
    # same-convention, so identity is allowed there and only there
    cs = bc.derive_bone_correction(src, None, cmap)
    assert cs.get("L_Thigh").origin == "identity"
    print("  no target rig               OK -> table, else explicit identity")

    # --- pose-mismatch flag --------------------------------------------------
    many = Map({f"B{i}": f"T{i}" for i in range(10)})
    src = Arm("src", [Bone(f"B{i}", bc.IDENTITY) for i in range(10)])
    dst = Arm("dst", [Bone(f"T{i}", rot_x(20) if i > 3 else bc.IDENTITY)
                      for i in range(10)])
    cs = bc.derive_bone_correction(src, dst, many)
    assert cs.pose_mismatch_suspected, cs.summary()
    assert len(cs.rejected) == 6 and len(cs.corrections) == 4, cs.summary()
    print(f"  pose-mismatch flag          OK -> {cs.summary()}")

    # --- offset transfer -----------------------------------------------------
    # The whole point: local_dst = C^-1 @ local_src, so that R_d @ local_d equals
    # R_s @ local_s -- the collider stays in the same anatomical place.
    c = bc.BoneCorrection("L_Thigh", "L_Leg_Upper", C_LEG_L, "derived", 0.0)
    local_src = (0.01, -0.02, 0.03)
    local_dst = c.apply_to_offset(local_src)
    rs, rd = bc.IDENTITY, C_LEG_L
    a = bc.mat_apply(rs, local_src)
    b = bc.mat_apply(rd, local_dst)
    assert all(abs(x - y) < 1e-9 for x, y in zip(a, b)), (a, b)
    print("  offset transfer identity    OK -> R_d @ (C^-1 @ v) == R_s @ v")

    # A collider carries an orientation too, and a tapered capsule's axis comes from
    # it -- convert only the position and the capsule points the wrong way.
    # C^-1 applied as a quaternion must agree with C^-1 applied as a matrix.
    for mat in (C_LEG_L, C_FLIP_X, bc.IDENTITY, ((0, 0, 1), (1, 0, 0), (0, 1, 0))):
        c = bc.BoneCorrection("b", "t", mat, "derived", 0.0)
        q = c.apply_to_rotation((1.0, 0.0, 0.0, 0.0))     # identity rotation in
        # rotating a probe vector by q must equal multiplying by C^-1
        w, x, y, z = q
        as_mat = ((1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)),
                  (2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)),
                  (2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)))
        expect = bc.inverse_rotation(mat)
        assert bc.angle_between(as_mat, expect) < 1e-6, (mat, bc.angle_between(as_mat, expect))
    print("  apply_to_rotation           OK -> matches C^-1 incl. 180deg flips")

    # 180-degree rotations are the case a naive matrix->quaternion conversion gets
    # wrong, and RE9's whole right side is family A flipped about X.
    q = bc.mat_to_quat(C_FLIP_X)
    assert abs(q[0]) < 1e-9 and abs(abs(q[1]) - 1.0) < 1e-9, q
    print(f"  mat_to_quat 180deg branch   OK -> {tuple(round(v, 3) for v in q)}")

    # same_convention_set is identity everywhere and needs no rigs
    cs = bc.same_convention_set(cmap, "mhws", "re4")
    assert cs.get("L_Thigh").is_identity and not cs.rejected
    print("  same_convention_set         OK -> identity, no rigs needed")

    test_converted_re9(bc)
    test_expand(bc)


def test_converted_re9(bc):
    """An RE9 rig RE Mesh Editor converted is family A in Blender, so deriving
    against a family-A rig in the same pose has to give identity everywhere --
    straight through the signed-permutation gate, never via the RE9 table."""
    # Converted RE9 rest = file @ C^-1; with file = family-A frame @ C that is the
    # family-A frame itself, whatever C is (thumbs included, not a permutation).
    frames = {"L_Thigh": rot_x(-90), "R_Upperarm": rot_x(17.0), "Hip": bc.IDENTITY}
    src = Arm("re4", [Bone(n, m) for n, m in frames.items()])
    dst = Arm("re9_converted", [Bone(n + "_9", m) for n, m in frames.items()])
    cmap = Map({n: n + "_9" for n in frames})
    # The table would turn a leg; it must not be consulted.
    table = {n + "_9": C_LEG_L for n in frames}
    cs = bc.derive_bone_correction(src, dst, cmap, table=table)
    assert not cs.rejected, cs.rejected
    for n in frames:
        c = cs.get(n)
        assert c.origin == "derived" and c.is_identity and c.deviation_deg < 1e-6, (n, c)
    print("  converted RE9 rig           OK -> identity, passes the gate, no table")


def test_expand(bc):
    """A bone with no trustworthy C of its own inherits its nearest corrected
    ancestor's -- but only when that claim survives a check."""
    # Hip's relabel: family A -> RE9, a signed permutation.
    hip_c = ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    cset = bc.CorrectionSet("MHWS", "RE9")
    cset.corrections["Hip"] = bc.BoneCorrection("Hip", "Hip", hip_c, "derived", 0.02)

    parents = {"Hip": None, "Spine_0": "Hip", "L_Shoulder": "Spine_0",
               "Hip_HJ_00": "Hip", "hair_01": "Hip"}
    ident = bc.IDENTITY
    # Spine_0 sits at the same orientation as Hip; the helper rides on Hip exactly;
    # hair hangs at its own angle; the clavicle is mapped but does not share the
    # torso's relabel.
    tilt = ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0))       # 90 deg away
    src_rots = {"Hip": ident, "Spine_0": ident, "L_Shoulder": ident,
                "Hip_HJ_00": ident, "hair_01": tilt}
    # target rig: the torso really is at Hip's relabel, the clavicle is not
    dst_rots = {"Hip": hip_c, "Spine_1": hip_c, "L_Arm_Clavicle": tilt}

    class Map:
        mapping = {"Spine_0": "Spine_1", "L_Shoulder": "L_Arm_Clavicle"}
        def get(self, n, d=None):
            return self.mapping.get(n, d)

    added = bc.expand_corrections(cset, parents, src_rots, dst_rots, Map())
    assert cset.get("Spine_0") is not None, "torso should inherit the hip relabel"
    assert cset.get("Spine_0").origin == "inherited"
    assert cset.get("L_Shoulder") is None, "checked against the target rig, and failed"
    # Non-base bones are not this function's business: mesh_port_ops.sync_child_
    # orientation handles them wholesale, because in RE9 a region's orientation is
    # shared by helpers and physics bones alike.
    assert cset.get("Hip_HJ_00") is None, "unmapped bones belong to the sync pass"
    assert cset.get("hair_01") is None, "unmapped bones belong to the sync pass"
    print(f"  torso inherits, checked     OK -> {added} added, clavicle refused")

    # The check is against the *target* rig, so a wrong inheritance cannot slip
    # through by being close to the source: the clavicle above sits at the same
    # orientation as its parent in the source rig and is still refused.
    assert bc.INHERIT_TOLERANCE_DEG < 90.0

    # ── invert_correction_table ──────────────────────────────────────────────
    # The shipped tables describe RE9's deviation from the family-A convention --
    # a property of RE9, not of which end of a port it sits on.  Looked up by target
    # game alone they only worked one way round, and porting *out* of RE9 fell back
    # to the bare derivation: measured, R_Arm_Clavicle 179.8 degrees out and thumbs
    # 89-106, against 1 rejected bone forward and 10 back.
    flip_x = ((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, -1.0))
    rot_z = ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
    fwd = {"R_Arm_Clavicle": flip_x, "L_Hand_ThumbF_1": rot_z}
    names = {"R_Arm_Clavicle": "R_Shoulder", "L_Hand_ThumbF_1": "L_Thumb1"}

    inv = bc.invert_correction_table(fwd, names)
    # Re-keyed into the *other* game's naming -- the half that is easy to miss, and
    # that silently matches nothing when missed, since the table is read by target name.
    assert set(inv) == {"R_Shoulder", "L_Thumb1"}, sorted(inv)
    # Transposed, since C is orthonormal and the reverse port needs C^-1.
    assert inv["L_Thumb1"] == bc.mat3_transpose(rot_z)
    # A symmetric entry is its own inverse; that must not be mistaken for a no-op.
    assert inv["R_Shoulder"] == flip_x
    # Round trip returns the original table, keys included.
    back = bc.invert_correction_table(inv, {v: k for k, v in names.items()})
    assert back == {k: bc.as_matrix3(v) for k, v in fwd.items()}, back
    # A bone the map cannot place is dropped rather than kept under a name the target
    # rig does not have -- an unplaceable entry would only ever match nothing.
    assert bc.invert_correction_table({"Nope": flip_x}, names) == {}
    assert bc.invert_correction_table(None, names) == {}
    assert bc.invert_correction_table(fwd, None) == {}
    print("  invert_correction_table     OK -> transposed and re-keyed, both halves")

    # ── relocalise_frame ─────────────────────────────────────────────────────
    # A chain node's angle-limit direction is stored relative to its bone, so the
    # moment a port re-orients that bone the same stored value points elsewhere.
    # Measured MHWS -> RE9 on a real asset: all 293 chain bones rotate by exactly
    # 90 degrees, and every angle limit carried verbatim was 90 degrees out.
    ident = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    rz90 = ((0, -1, 0), (1, 0, 0), (0, 0, 1))       # 90 degrees about Z

    assert bc.mat3_transpose(rz90) == ((0, 1, 0), (-1, 0, 0), (0, 0, 1))
    assert bc.mat3_mul(ident, rz90) == rz90
    assert bc.mat3_mul(rz90, bc.mat3_transpose(rz90)) == ident

    # Same world frame on two differently oriented bones must give different local
    # values -- that difference *is* the compensation.
    assert bc.relocalise_frame(ident, rz90) == rz90
    assert bc.relocalise_frame(rz90, rz90) == ident
    # Bone and frame agreeing in world space is local-identity whatever they share.
    assert bc.relocalise_frame(rz90, rz90) == bc.relocalise_frame(ident, ident)
    # Round trip: re-applying the bone's own rotation returns the world frame.
    assert bc.mat3_mul(rz90, bc.relocalise_frame(rz90, ident)) == ident
    # A rig whose bones did not move gets its frames back unchanged, which is what
    # makes this safe to run on a same-convention port that needs no correction.
    for m in (ident, rz90):
        assert bc.relocalise_frame(m, m) == ident
    print("  relocalise_frame            OK -> compensates the bone, identity if it "
          "did not move")


if __name__ == "__main__":
    run()
    print("PASS")
