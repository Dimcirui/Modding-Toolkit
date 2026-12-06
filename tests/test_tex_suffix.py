"""core.tex_suffix -- filename -> slot / PBR input, and which material it is for."""

import _harness


def run():
    import os
    if not os.path.isfile(os.path.join(_harness.ROOT, "core", "tex_suffix.py")):
        print("  SKIP: core/tex_suffix.py is on the parked feat/texture-recognition branch")
        return
    ts = _harness.load_standalone("tex_suffix", "core/tex_suffix.py")

    # ── 1. suffix tokenisation (the survey measures with the same function) ──
    assert ts.suffix("ch03_032_5012_ALBD.tex.241106027") == "albd"
    assert ts.suffix("Art/x/it0000_0021_0_FX_MSK4.tex") == "fx_msk4"
    assert ts.suffix("body_detail_MSK4.png") == "detail_msk4"
    assert ts.suffix("cage_000_MSK4.dds") == "msk4"          # numeric qualifier dropped
    assert ts.prefix("Shinano_body_NRRO.png") == "shinano_body"
    print("  suffix / prefix              OK")

    # ── 2. vocabularies in order: game table, addon abbrevs, DCC names ───────
    mhws = ts.load_suffix_map("mhws")
    assert mhws["albd"] == "BaseDielectricMap" and mhws["xm_msk4"] == "FxMap"
    ab = ts.abbrev_index({'NormalRoughness': 'NRMR', 'NormalRoughnessMap': 'NRMR',
                          'BaseAlphaMap': 'BaseAlpha'})
    assert ts.classify("a_NRRO.png", mhws, ab) == ('slot', ['NormalRoughnessOcclusionMap'])
    assert ts.classify("a_BaseAlpha.png", mhws, ab) == ('slot', ['BaseAlphaMap'])
    assert ts.classify("a_NRMR.png", {}, ab) == ('slot', ['NormalRoughness', 'NormalRoughnessMap'])
    assert ts.classify("T_Body_BaseColor.png", mhws, ab) == ('pbr', 'color', False)
    assert ts.classify("T_Body_Base_Color.png", mhws, ab) == ('pbr', 'color', False)
    assert ts.classify("T_Body_Normal_OpenGL.png", mhws, ab) == ('pbr', 'normal', True)
    assert ts.classify("T_Body_Ambient_Occlusion.tga", mhws, ab) == ('pbr', 'ao', False)
    assert ts.classify("albedo.png", mhws, ab) == ('pbr', 'color', False)
    assert ts.classify("readme.png", mhws, ab) is None
    print("  vocabulary order             OK -> game > addon abbrev > DCC")

    # ── 3. plan: owner by prefix, only real targets, conflicts not guessed ───
    mats = {
        "body": ({'BaseDielectricMap', 'NormalRoughnessOcclusionMap', 'NormalRoughnessMap'},
                 {'color', 'normal', 'roughness', 'ao'}),
        "hair": ({'BaseAlphaMap'}, {'color', 'alpha'}),
    }
    files = ["body_ALBD.png", "body_NRRO.png", "hair_BaseAlpha.png",
             "body_Roughness.png", "body_Metallic.png",      # body has no metallic input
             "hair_Roughness.png",                          # hair reads no roughness
             "other_ALBD.png"]                              # names no material
    p = ts.plan(files, mats, mhws, ab)
    assert p["body"]["slots"] == {"BaseDielectricMap": "body_ALBD.png",
                                  "NormalRoughnessOcclusionMap": "body_NRRO.png"}
    assert p["body"]["pbr"] == {"roughness": ("body_Roughness.png", False)}
    assert p["hair"]["slots"] == {"BaseAlphaMap": "hair_BaseAlpha.png"} and not p["hair"]["pbr"]
    assert set(p["_unmatched"]) == {"body_Metallic.png", "hair_Roughness.png", "other_ALBD.png"}
    # One material: files naming no material are offered to it; two files for
    # one target are a conflict, assigned to neither.
    one = ts.plan(["x_ALBD.png", "y_ALBD.png", "z_NRRO.png"], {"body": mats["body"]}, mhws, ab)
    assert one["body"]["conflicts"] == {"BaseDielectricMap": ["x_ALBD.png", "y_ALBD.png"]}
    assert one["body"]["slots"] == {"NormalRoughnessOcclusionMap": "z_NRRO.png"}
    # The material's slot list picks among abbrev candidates.
    nr = ts.plan(["body_NRMR.png"], {"body": mats["body"]}, {}, ab)
    assert nr["body"]["slots"] == {"NormalRoughnessMap": "body_NRMR.png"}
    print("  plan                         OK -> prefix owner, real targets, conflicts reported")


if __name__ == "__main__":
    run()
    print("PASS")
