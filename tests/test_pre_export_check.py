"""core.pre_export_check -- the rules the pre-export check applies.

The point of the module is to disagree with RE Mesh Editor's own name parse in
one specific way (see its docstring), so these tests pin that difference down
rather than just exercising the happy path.
"""

import _harness


def run():
    bpy, ns = _harness.setup(version=(4, 3, 0))
    pc = _harness.load_standalone("pre_export_check", "core/pre_export_check.py")

    # ── 1. only Blender's own .NNN suffix is stripped ─────────────────────────
    assert pc.strip_dedup_suffix("Arcane_Veil_Jewel.001") == "Arcane_Veil_Jewel"
    assert pc.strip_dedup_suffix("Arcane_Veil_Jewel") == "Arcane_Veil_Jewel"
    # RE Mesh's exporter would cut these to "Mat" and "Mat" respectively; this
    # module keeps them whole so the dot can be *reported* instead of silently
    # changing what gets exported.
    assert pc.strip_dedup_suffix("Mat.Body") == "Mat.Body"
    assert pc.strip_dedup_suffix("Mat.Body.001") == "Mat.Body"
    assert pc.strip_dedup_suffix("v1.5") == "v1.5"
    print("  dedup suffix only            OK -> a real dot survives to be reported")

    # ── 2. mesh name parse, including the LOD prefix the importer writes ──────
    for name, want in (
            ("Group_0_Sub_0__Body_Mat", ("Body_Mat", "format")),
            ("LOD_0_Group_2_Sub_13__Body_Mat", ("Body_Mat", "format")),
            ("Group_0_Sub_24__Arcane_Veil_Jewel.001", ("Arcane_Veil_Jewel", "format")),
            # material half is returned raw, illegal characters and all
            ("Group_0_Sub_1__My Mat", ("My Mat", "format")),
            ("Group_0_Sub_1__Mat.Body", ("Mat.Body", "format")),
            # the one-underscore slip gets its own verdict
            ("Group_0_Sub_3_Single_Under", ("Single_Under", "single_underscore")),
            ("Body", (None, "no_format")),
            ("Cube.003", (None, "no_format")),
    ):
        assert pc.parse_mesh_name(name) == want, (name, pc.parse_mesh_name(name))
    print("  mesh name parse              OK -> LOD prefix, .NNN, single-underscore slip")

    # ── 3. legality: whitelist [A-Za-z0-9_] (docs/pre_export_check_plan.md §6.1) ──
    assert pc.name_problems("Body_Mat") == []
    assert pc.name_problems("My Mat") == [pc.SPACE]
    assert pc.name_problems("Mat.Body") == [pc.DOT]
    assert pc.name_problems("") == [pc.EMPTY]
    assert pc.name_problems("头发") == [pc.NON_ASCII]
    assert pc.name_problems("Ｂｏｄｙ") == [pc.NON_ASCII]
    assert pc.name_problems("Café") == [pc.NON_ASCII]
    assert pc.name_problems("Mat-Body") == [pc.SYMBOL]
    # several at once, in a stable order
    assert pc.name_problems("我的 Mat.x-1") == [pc.SPACE, pc.DOT, pc.NON_ASCII, pc.SYMBOL]
    # leading / trailing underscores are inside the whitelist -- no longer flagged
    assert pc.name_problems("_Leading") == [] and pc.name_problems("Mat_") == []
    print("  legality                     OK -> whitelist; space / dot / non-English / symbol")

    # ── 4. the fix: eight-step transliteration, always legal ─────────────────
    for src, want in (
            ("My Mat", "My_Mat"),
            ("Mat.Body 2", "Mat_Body_2"),
            ("Skin.001", "Skin"),                  # 1 Blender's own suffix
            ("Ｂｏｄｙ＿Ａ", "Body_A"),             # 2 fullwidth
            ("Café", "Cafe"),                      # 3 accents
            ("スカート", "Sukaato"),                # 4 katakana, long vowel
            ("めがね", "Megane"),                   # 4 hiragana
            ("ちゃいな", "Chaina"),                 # 4 digraph
            ("コッペ", "Koppe"),                    # 4 sokuon doubles
            ("头发_00", "TouFa_00"),               # 5 pinyin, ASCII kept
            ("肌", "Ji"),
            ("髪", "Fa"),                          # Japanese-only form, read as Mandarin
            ("绿", "Lv"),                          # u-umlaut as v
            ("Mat♥Body", "Mat_Body"),              # 6 other -> _
            ("__A  B__", "A_B"),                   # 7 collapse, trim
            ("♥", "Mat"),                          # 7 empty -> Mat
            ("Body_Mat", "Body_Mat"),
    ):
        got = pc.fix_name(src)
        assert got == want, (src, got, want)
        assert pc.name_problems(got) == [], (src, got)
    print("  fix                          OK -> all eight steps; output always passes the check")

    # step 8: collisions resolved inside one collection, one new name per old name
    plan = pc.plan_name_fixes(["头发", "頭髪", "TouFa_2", "Body Mat"],
                              [("Group_0_Sub_0__头发", "头发", "format"),
                               ("Group_0_Sub_1__頭髪", "頭髪", "format")])
    m = plan['materials']
    assert m["头发"] == "TouFa" and m["頭髪"] == "TouFa_3", m   # TouFa_2 is taken
    assert plan['objects']["Group_0_Sub_1__頭髪"] == "Group_0_Sub_1__TouFa_3"
    print("  collisions                   OK -> TouFa / TouFa_3 (TouFa_2 already taken); meshes follow")

    # ── 4b. bone names: ASCII only, ASCII kept verbatim (§6.2) ────────────────
    assert pc.is_ascii_name("L_Hair_00") and pc.is_ascii_name("Hair.L 01") and pc.is_ascii_name("")
    assert not pc.is_ascii_name("头发_00") and not pc.is_ascii_name("Café") and not pc.is_ascii_name("Ｈair")
    for src, want in (("头发_00", "TouFa_00"), ("Hair.L 左", "Hair.L Zuo"), ("スカート_End", "Sukaato_End"),
                      ("Café", "Cafe"), ("Ｈair", "Hair"), ("♥", "Bone")):
        got = pc.ascii_name(src)
        assert got == want and pc.is_ascii_name(got), (src, got, want)
    plan = pc.allocate_ascii_names(["头发", "頭髪", "TouFa_2", "Root", "头发"], ["TouFa_2", "Root"])
    assert plan == {"头发": "TouFa", "頭髪": "TouFa_3"}, plan
    print("  bone names                   OK -> ASCII kept verbatim; collisions against every armature")

    # ── 5. texture verdicts ──────────────────────────────────────────────────
    vanilla = {"systems/rendering/nullwhite.tex"}
    on_disk = {"Art/Dimcirui/AS/Hair_ALBD.tex"}
    ex = lambda p: p in on_disk  # noqa: E731
    assert pc.classify_tex_path("systems/rendering/NullWhite.tex", vanilla, ex) == pc.TEX_OK
    assert pc.classify_tex_path("Art/Dimcirui/AS/Hair_ALBD.tex", vanilla, ex) == pc.TEX_OK
    assert pc.classify_tex_path("Art/Dimcirui/AS/Gone.tex", vanilla, ex) == pc.TEX_MISSING
    assert pc.classify_tex_path("", vanilla, ex) == pc.TEX_EMPTY
    assert pc.classify_tex_path("   ", vanilla, ex) == pc.TEX_EMPTY
    # another mod's asset is missing, not vanilla
    assert pc.classify_tex_path("MK_MODS/Eku/Public/skin.tex", vanilla, ex) == pc.TEX_MISSING
    print("  texture verdicts             OK -> vanilla / on disk / missing / empty")

    # ── 5b. the fine split under TEX_OK, and what a whole scan adds up to ─────
    # The report needs vanilla and found-on-disk apart, because "no custom
    # texture resolved anywhere" is what indicts the mod root -- and a vanilla
    # path must not count as evidence the root is right.
    assert pc.classify_tex_binding("systems/rendering/NullWhite.tex", vanilla, ex) == pc.TEX_VANILLA
    assert pc.classify_tex_binding("Art/Dimcirui/AS/Hair_ALBD.tex", vanilla, ex) == pc.TEX_FOUND
    assert pc.classify_tex_binding("Art/Dimcirui/AS/Gone.tex", vanilla, ex) == pc.TEX_MISSING
    assert pc.classify_tex_binding("", vanilla, ex) == pc.TEX_EMPTY

    assert pc.texture_verdict(n_found=5, n_missing=0) == pc.TEXV_OK
    assert pc.texture_verdict(n_found=0, n_missing=0) == pc.TEXV_OK   # all-vanilla mod
    # nothing custom resolved -> blame the root, list nothing
    assert pc.texture_verdict(n_found=0, n_missing=12) == pc.TEXV_ROOT_WRONG
    # some did -> the rest are genuinely missing files, name them
    assert pc.texture_verdict(n_found=9, n_missing=3) == pc.TEXV_MISSING
    # the accepted false positive, pinned so it is a decision and not a surprise
    assert pc.texture_verdict(n_found=0, n_missing=1) == pc.TEXV_ROOT_WRONG
    print("  texture scan verdict         OK -> root-wrong vs missing, all-vanilla safe")

    # ── 5b2. the shape of a texture that *did* resolve ───────────────────────
    # Power of two on both sides; the header-read failure is a finding of its
    # own, not a silent skip (a renamed .png lands here).
    assert pc.classify_tex_size((2048, 2048)) == pc.TEXF_OK
    assert pc.classify_tex_size((2048, 1024)) == pc.TEXF_OK   # non-square is fine
    # under 8 px: its own verdict (crashes MH Wilds / breaks quest loading)
    assert pc.classify_tex_size((1, 1)) == pc.TEXF_TOO_SMALL
    assert pc.classify_tex_size((128, 4)) == pc.TEXF_TOO_SMALL
    assert pc.classify_tex_size((8, 8)) == pc.TEXF_OK
    assert pc.classify_tex_size((1000, 1024)) == pc.TEXF_NOT_POW2
    assert pc.classify_tex_size((1024, 768)) == pc.TEXF_NOT_POW2
    # a multiple of four but still not a power of two -- the looser rule the
    # block formats enforce would pass this, and it is still reported
    assert pc.classify_tex_size((1536, 1536)) == pc.TEXF_NOT_POW2
    assert pc.classify_tex_size((0, 512)) == pc.TEXF_NOT_POW2
    assert pc.classify_tex_size(None) == pc.TEXF_UNREADABLE
    print("  texture size                 OK -> pow2 both sides, >= 8, unreadable is its own")

    # header info: (w, h, mips, dxgi); every verdict that applies, not just one
    assert pc.classify_tex_info((2048, 2048, 9, 98)) == []
    assert pc.classify_tex_info((2048, 2048, 5, 98)) == []                   # fewer mips is fine
    assert pc.classify_tex_info((2048, 2048, 12, 98)) == [pc.TEXF_MIPS]      # chain to 1x1
    assert pc.classify_tex_info((64, 128, 4, 72)) == []                      # vanilla SkinMap
    assert pc.classify_tex_info((256, 256, 6, 28)) == [pc.TEXF_RGBA8]
    assert pc.classify_tex_info((4, 4, 3, 29)) == [pc.TEXF_TOO_SMALL, pc.TEXF_RGBA8, pc.TEXF_MIPS]
    assert pc.classify_tex_info((1000, 1024, 1, 98)) == [pc.TEXF_NOT_POW2]
    assert pc.classify_tex_info(None) == [pc.TEXF_UNREADABLE]
    print("  texture file rules           OK -> size, RGBA8, mips past 8 px, all reported")

    # ── 5c. rebuilding a mesh name ───────────────────────────────────────────
    assert pc.rebuild_mesh_name("Group_0_Sub_2__My Mat", "My_Mat") == "Group_0_Sub_2__My_Mat"
    assert pc.rebuild_mesh_name("LOD_1_Group_0_Sub_2__A", "B") == "LOD_1_Group_0_Sub_2__B"
    # the .001 is dropped, not carried into the new name
    assert pc.rebuild_mesh_name("Group_0_Sub_2__A.001", "B") == "Group_0_Sub_2__B"
    # repairing the separator is the same operation, not a second pass
    assert pc.rebuild_mesh_name("Group_0_Sub_3_Single", "Single") == "Group_0_Sub_3__Single"
    assert pc.rebuild_mesh_name("Body", "B") is None
    print("  mesh name rebuild            OK -> prefix kept, separator repaired")

    # ── 5d. the fix plan moves both sides at once ────────────────────────────
    # The trap this pins: renaming only the mdf material would leave
    # Group_0_Sub_0__My Mat pointing at a material that no longer exists.
    # "Slip" is here so the single-underscore mesh has a material to match once
    # its separator is repaired -- without it that mesh dangles for its own
    # reason and 5e below could not tell a surviving match from a broken one.
    mats = ["My Mat", "Good", "头发", "Slip"]
    entries = [("Group_0_Sub_0__My Mat", "My Mat", "format"),
               ("Group_0_Sub_1__My Mat", "My Mat", "format"),   # shares the name
               ("Group_0_Sub_2__Good", "Good", "format"),       # untouched
               ("Group_0_Sub_3_Slip", "Slip", "single_underscore"),
               ("Helmet", "Bad Datablock", "no_format")]
    plan = pc.plan_name_fixes(mats, entries)
    assert plan["materials"] == {"My Mat": "My_Mat", "头发": "TouFa"}, plan["materials"]
    assert plan["objects"] == {
        "Group_0_Sub_0__My Mat": "Group_0_Sub_0__My_Mat",
        "Group_0_Sub_1__My Mat": "Group_0_Sub_1__My_Mat",
        # legal name, illegal separator -- still a rename
        "Group_0_Sub_3_Slip": "Group_0_Sub_3__Slip",
    }, plan["objects"]
    # the fallback case is quarantined into its own bucket, because renaming a
    # datablock reaches objects outside the collections being checked
    assert plan["datablocks"] == {"Bad Datablock": "Bad_Datablock"}, plan["datablocks"]
    # a clean scene plans nothing
    assert pc.plan_name_fixes(["Good"], [("Group_0_Sub_0__Good", "Good", "format")]) == {
        "materials": {}, "objects": {}, "datablocks": {}}
    print("  fix plan                     OK -> mdf + meshes renamed together")

    # ── 5e. after a fix, the check passes ────────────────────────────────────
    # The end-to-end version of test 4's invariant: apply the plan and re-derive
    # the mesh entries, and nothing should be left to report.
    fixed_mats = [plan["materials"].get(m, m) for m in mats]
    fixed_entries = []
    for obj_name, _mat, _how in entries:
        new_obj = plan["objects"].get(obj_name, obj_name)
        mat, how = pc.parse_mesh_name(new_obj)
        fixed_entries.append((new_obj, mat, how))
    for name in fixed_mats:
        assert pc.name_problems(name) == [], name
    for obj_name, mat, how in fixed_entries:
        if how == "no_format":
            continue
        assert how == "format", (obj_name, how)
        assert pc.name_problems(mat) == [], (obj_name, mat)
    # and the meshes still find their materials -- the point of the whole thing
    unmatched, _unused = pc.match_meshes_to_materials(
        [(o, m) for o, m, h in fixed_entries if h != "no_format"], fixed_mats)
    assert unmatched == [], unmatched
    print("  fix plan is a fixed point    OK -> re-check finds nothing, match survives")

    # ── 6. matching, both directions ─────────────────────────────────────────
    meshes = [("Group_0_Sub_0__Body", "Body"),
              ("Group_0_Sub_1__Body", "Body"),        # sharing is fine
              ("Group_0_Sub_2__Gone", "Gone")]        # dangles
    mats = ["Body", "Unused"]
    unmatched, unused = pc.match_meshes_to_materials(meshes, mats)
    assert unmatched == [("Group_0_Sub_2__Gone", "Gone")], unmatched
    assert unused == ["Unused"], unused
    assert pc.duplicate_material_names(["A", "B", "A", "C", "A"]) == ["A"]
    assert pc.duplicate_material_names(["A", "B"]) == []
    print("  matching                     OK -> both directions, sharing allowed")

    # -- 7. object transforms: only the sign of the determinant matters -------
    assert pc.classify_transform(1.0) == pc.XFORM_OK
    assert pc.classify_transform(2.133) == pc.XFORM_OK      # uniform positive scale
    assert pc.classify_transform(-1.0) == pc.XFORM_MIRRORED  # one mirrored axis
    assert pc.classify_transform(-2.133) == pc.XFORM_MIRRORED  # three negative axes
    # Two mirrored axes compose back into a rotation, so the exporter is fine
    assert pc.classify_transform(1.0 * -1.0 * -1.0) == pc.XFORM_OK
    assert pc.classify_transform(0.0) == pc.XFORM_DEGENERATE
    assert pc.classify_transform(-0.0) == pc.XFORM_DEGENERATE
    assert pc.classify_transform(1e-12) == pc.XFORM_DEGENERATE
    assert pc.classify_transform(None) == pc.XFORM_DEGENERATE
    print("  object transforms            OK -> sign decides, collapsed detected")

    # -- 8. physics chains: what the file drives, and how chains overlap -------
    # root -> Hair_00 -> Hair_01 -> Hair_02 -> Hair_02_End ; Hair_00 -> Side_00
    parent = {"root": None, "Hair_00": "root", "Hair_01": "Hair_00",
              "Hair_02": "Hair_01", "Hair_02_End": "Hair_02", "Side_00": "Hair_00"}
    assert pc.driven_bones("Hair_02_End", 4, parent) == ["Hair_00", "Hair_01", "Hair_02", "Hair_02_End"]
    assert pc.driven_bones("Hair_02", 1, parent) == ["Hair_02"]
    # more nodes than there are ancestors: the walk runs out
    assert pc.driven_bones("Hair_01", 4, parent) is None
    # a chain that skips a bone is driven along the real hierarchy regardless
    assert pc.driven_bones("Hair_02", 2, parent) == ["Hair_01", "Hair_02"]
    print("  chain driven bones           OK -> last bone + parents; runs out -> None")

    names = {"Hair_L_02", "hair_r_02", "Hair_R_02", "Spine_3"}
    assert pc.unique_casefold_match("hair_l_02", names) == "Hair_L_02"
    assert pc.unique_casefold_match("HAIR_R_02", names) is None       # two candidates
    assert pc.unique_casefold_match("Spine_3", names) is None         # exact, not a fix
    assert pc.unique_casefold_match("Neck", names) is None
    print("  case-only retarget           OK -> one candidate or nothing")

    A = ["H0", "H1", "H2", "H3"]
    dup, inner, cross = pc.chain_overlaps([
        ("CHAIN_B", A), ("CHAIN_A", list(A)),              # identical -> keep the first by name
        ("CHAIN_C", ["H1", "H2", "X"]),                    # [H1,H2] runs inside A's [H0,H1,H2]
        ("CHAIN_D", ["H3", "Y0", "Y1"]),                   # starts at A's tail: a continuation
        ("CHAIN_E", ["Z0", "H2", "Z1"]),                   # shares H2 only, inside nothing
        ("CHAIN_F", ["solo"]),                             # single node: not compared
    ])
    assert dup == [("CHAIN_A", ["CHAIN_B"])], dup
    assert inner == [("CHAIN_C", "CHAIN_A")], inner
    assert cross == [("CHAIN_A", "CHAIN_E", 1)], cross
    # nothing shared at all
    assert pc.chain_overlaps([("a", ["1", "2"]), ("b", ["3", "4"])]) == ([], [], [])
    # the same bones in another order is crossing, not containment
    assert pc.chain_overlaps([("a", ["1", "2", "3", "t"]), ("b", ["2", "1", "u"])])[2] == [("a", "b", 2)]
    print("  chain overlaps               OK -> duplicate / contained / crossing; tail excluded")


if __name__ == "__main__":
    run()
