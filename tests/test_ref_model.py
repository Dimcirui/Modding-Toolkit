"""core.ref_model — where each game's reference body lives, and what "merge" means.

The bone tables are read from the shipped assets, so this also catches a model file
that was renamed or dropped out of the repo: a missing file would otherwise surface
as a greyed-out button with no explanation of why.
"""

import os

import _harness


def run():
    bpy, ns = _harness.setup(version=(4, 3, 0))
    rm = _harness.load_standalone("ref_model", "core/ref_model.py")

    # ── 1. every registered model file actually ships ────────────────────────
    root = _harness.ROOT
    checked = 0
    for game, entries in rm.MODELS.items():
        for ident, _label, kind, payload in entries:
            if kind == "fbx":
                subdir, filename = payload
                path = os.path.join(root, "assets", "reference_skeletons", subdir, filename)
            elif kind == "remesh":
                path = os.path.join(root, payload.replace("/", os.sep))
            else:
                continue                      # MBT's own bundled model, not ours
            assert os.path.isfile(path), f"{game}/{ident}: missing {path}"
            checked += 1
    print(f"  bundled models present      OK -> {checked} file(s)")

    # ── 2. base bone tables ──────────────────────────────────────────────────
    # Pooled from the games' own skeleton files (see the JSON's `sources`), which is
    # what lets "auxiliary bone" be defined as "not in the native skeleton" instead
    # of a hand-kept list of helper names.
    for game, low in (("MHWS", 200), ("RE4", 120), ("RE9", 80)):
        base = rm.load_base_bones(game)
        assert base and len(base) >= low, (game, base and len(base))
        assert "Hip" in base or "Hip_HJ_00" in base or "COG" in base, sorted(base)[:5]
    print("  native bone tables          OK -> MHWS %d, RE4 %d, RE9 %d" % tuple(
        len(rm.load_base_bones(g)) for g in ("MHWS", "RE4", "RE9")))

    # MHRS's 79 bones come off the shadow model this addon already ships, not off a
    # skeleton file -- Rise has no .fbxskel to read and the low-poly rig IS the whole
    # base skeleton. The cross-game port needs the table (mesh_port_ops passes it as
    # src_native_bones), which is why it exists at all.
    mhrs = rm.load_base_bones("MHRS")
    assert mhrs and len(mhrs) == 79, mhrs and len(mhrs)
    assert {"Waist_00", "Cog", "L_Arm_01", "R_Grip_00"} <= mhrs, sorted(mhrs)[:5]

    # MHWI ships none, and both games still show no post-import options. Note the
    # dialog is gated on OPTIONLESS_GAMES *before* it consults load_base_bones, so
    # MHRS gaining a table does not make the auxiliary switch appear -- see the
    # OPTIONLESS_GAMES docstring for why that is on purpose rather than an oversight.
    assert rm.load_base_bones("MHWI") is None
    for game in ("MHRS", "MHWI"):
        assert game in rm.OPTIONLESS_GAMES, game
        assert game not in rm.FACIAL_ROOTS, game
    assert rm.OPTIONLESS_GAMES == {"MHRS", "MHWI", "ONI"}, rm.OPTIONLESS_GAMES
    assert rm.load_base_bones("ONI") is None and "ONI" not in rm.FACIAL_ROOTS
    print("  optionless games            OK -> MHRS 79 native bones, still no switches")

    # ── 3. merging walks up to the nearest survivor ──────────────────────────
    parents = {
        "Root": None, "Head": "Root",
        "FacialDef_Face": "Head", "Jaw": "FacialDef_Face", "Lip": "Jaw",
        "hair_01": "Head",
    }
    doomed = rm.descendants(parents, "FacialDef_Face")
    assert doomed == {"Jaw", "Lip"}, doomed
    pairs = dict((d, k) for k, d in rm.plan_merges(parents, doomed))
    # Lip's own parent is doomed too, so it skips past it to the root of the face --
    # merging into a bone that is about to be deleted would lose the weights.
    assert pairs == {"Jaw": "FacialDef_Face", "Lip": "FacialDef_Face"}, pairs
    print("  merge to nearest survivor   OK -> chained doom resolves to the root")

    # A bone with no surviving ancestor is left alone rather than deleted.
    assert rm.plan_merges({"A": None}, {"A"}) == []
    print("  no survivor -> left alone   OK")

    # ── 4. the two options stay independent ──────────────────────────────────
    # MHWilds' native bonesystem skeleton contains no facial bones at all (measured:
    # no HeadAll_SCL, no fcParam_*, no *_LOD0*), so "not in the native skeleton"
    # would swallow the whole face.  Auxiliary merging excludes the facial rig for
    # exactly that reason -- otherwise ticking one box would silently do the other.
    parents4 = dict(parents)
    aux = rm.aux_doomed("RE4", parents4)
    assert aux is not None
    assert "Jaw" not in aux and "Lip" not in aux, sorted(aux)
    assert "hair_01" in aux, sorted(aux)      # a real non-native bone still merges
    print("  aux excludes the face       OK -> checkboxes stay independent")

    # MHWS is list-driven rather than subtree-driven, since its facial rig is not one
    # clean subtree; the list lives with the operator that already had it.
    assert "MHWS" not in rm.FACIAL_ROOTS
    mhws_list = ("C_Jaw_LOD02", "fcParam_000")
    p5 = {"Head": None, "C_Jaw_LOD02": "Head", "fcParam_000": "Head", "hair": "Head"}
    assert rm.facial_doomed("MHWS", p5, mhws_list) == {"C_Jaw_LOD02", "fcParam_000"}
    assert rm.aux_doomed("MHWS", p5, mhws_list) == {"hair"}, rm.aux_doomed("MHWS", p5, mhws_list)
    print("  MHWS list-driven face       OK -> aux leaves the listed bones alone")

    # ── 5. MHWilds' helpers need a second source ─────────────────────────────
    # Its native bonesystem skeleton includes the _HJ_ helpers, so "not native" finds
    # 5 bones on the reference body and the option would do nothing visible. The
    # preset's own aux lists are what "auxiliary" means for MHWilds.
    helpers = rm.preset_aux_bones("MHWS")
    assert "Hip_HJ_00" in helpers and "L_Palm" in helpers, sorted(helpers)[:5]
    assert "Hip_HJ_00" in rm.load_base_bones("MHWS"), "premise: it IS a native bone"
    p6 = {"Hip": None, "Hip_HJ_00": "Hip", "L_Shin": "Hip", "L_Shin_HJ_00": "L_Shin"}
    assert rm.aux_doomed("MHWS", p6) == {"Hip_HJ_00", "L_Shin_HJ_00"}, rm.aux_doomed("MHWS", p6)
    # ...and only for MHWilds: RE9's aux entries are real joints.
    assert rm.preset_aux_bones("RE9") == set()
    print(f"  MHWS preset helpers         OK -> {len(helpers)} aux names, RE9 unaffected")

    # ── 6. ref_model 的槽位正则不能和 bone_mapper 的权威列表漂移 ─────────────
    # 两处各写一遍是因为 bone_mapper 顶层 import bpy，ref_model 要能脱离 Blender
    # 加载。漂移的症状是"合并辅助骨"静默漏掉整整一族骨头，没有任何报错。
    bm = _harness.load_standalone("bone_mapper_names", "core/bone_mapper.py")
    authoritative = set(bm.AUX_BONE_NAMES)
    matched = {k for k in authoritative if rm._AUX_SLOT_KEY.match(k)}
    assert matched == authoritative, sorted(authoritative - matched)[:5]
    for k in bm.STANDARD_BONE_NAMES:
        assert not rm._AUX_SLOT_KEY.match(k), k
    print(f"  槽位正则与权威列表一致      OK -> {len(authoritative)} 键全中, 52 标准键全不中")


if __name__ == "__main__":
    run()
    print("PASS")
