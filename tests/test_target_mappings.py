"""Phase 5 step 4: a REE game's target mapping is its skeleton spec
(assets/skeleton_specs/<game>_mapping.json), and its bone preset counts only as
the user's edit (core/skeleton_spec.target_mappings).

What this pins:
- every REE spec file equals the bone preset it was seeded from, so an
  untouched install reads the same tables as before the move -- and every
  port's rename map is what it was;
- BoneMapManager, export_prep's head bones and ref_model's MHWS aux list read
  the spec, not the file: an untouched preset whose content differs is ignored,
  a missing one still loads;
- an edited preset overrides part by part, preset_info too; a part it drops
  stays as the spec has it; a broken edit is ignored;
- non-REE targets and import (X) presets still read their file.
"""

import json
import os
import shutil
import tempfile

import _harness

ROOT = _harness.ROOT


def main():
    _harness.setup(version=(4, 3, 0))
    ss = _harness.load_standalone("skeleton_spec", "core/skeleton_spec.py")
    bm = _harness.load_standalone("bone_mapper", "core/bone_mapper.py")
    pg = _harness.load_standalone("preset_guard", "core/preset_guard.py")
    ss = bm._skeleton_spec          # the copy bone_mapper reads
    gp = ss.game_profile
    bone_dir = os.path.join(ROOT, "assets", "presets", "bone")

    # ── spec files equal their presets ──────────────────────────────────────
    codes = []
    for code in gp.codes():
        prof = gp.get(code)
        if prof.engine != gp.RE_ENGINE or not prof.bone_preset:
            continue
        codes.append(code)
        with open(os.path.join(bone_dir, prof.bone_preset), encoding="utf-8") as f:
            preset = json.load(f)
        spec = ss.mapping_file(code)
        assert spec["preset"] == prof.bone_preset, code
        assert spec["mappings"] == preset["mappings"], (code, "spec and shipped preset differ: "
                                                         "change both, or rerun gen_spec_mappings.py")
        assert spec["preset_info"] == preset["preset_info"], code
        assert ss.spec_code_for_preset(prof.bone_preset) == code
        # A preset changed since the last release is not in PRESET_HASHES.json yet
        # (build_release.py refreshes it), so it reads as edited and overrides the
        # spec -- with the same content, which the asserts above pin.
        assert ss.target_mappings(prof.bone_preset) == (preset["preset_info"], preset["mappings"])
    assert sorted(codes) == ["DMC5", "MHRS", "MHWS", "ONI", "RE4", "RE9"], codes
    # A game's import (source) preset files its torso the way its spec does
    # (decision 3): standardizing a MHWS model then names Spine_0 spine_01, and
    # retargeting it to MHWS gives Spine_0 back instead of shifting a vertebra.
    import_dir = os.path.join(ROOT, "assets", "presets", "import")
    for code in codes:
        path = os.path.join(import_dir, gp.get(code).bone_preset)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as f:
            src = json.load(f)["mappings"]
        spec = ss.mapping_file(code)["mappings"]
        for part in ("pelvis", "spine_01", "spine_02", "spine_03", "neck", "head"):
            assert ((src.get(part) or {}).get("main") or [None])[0] ==                 ((spec.get(part) or {}).get("main") or [None])[0], (code, part)
    print("  import torso = spec torso    OK -> pelvis..head main bones agree")
    for name in ("mhwi_world.json", "RE6.json", "hd2.json", "sf6.json"):
        assert ss.spec_code_for_preset(name) is None and ss.target_mappings(name) is None, name
    print("  spec = shipped preset        OK -> 6 REE games; non-REE targets not specs")

    # ── a sandboxed preset folder ───────────────────────────────────────────
    tmp = tempfile.mkdtemp(prefix="mtk_tm_")
    try:
        shutil.copytree(bone_dir, os.path.join(tmp, "bone"))
        tdir = os.path.join(tmp, "bone")
        ss._preset_dir = lambda: tdir
        orig_path = bm.BoneMapManager.get_preset_path

        def sandbox_path(self, filename, is_import_x=False):
            return (os.path.join(tdir, filename) if not is_import_x
                    else orig_path(self, filename, is_import_x))
        bm.BoneMapManager.get_preset_path = sandbox_path
        re4 = os.path.join(tdir, "re4.json")
        with open(re4, encoding="utf-8") as f:
            shipped = json.load(f)

        def write(data):
            with open(re4, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            ss.clear_cache()

        def loaded():
            m = bm.BoneMapManager()
            assert m.load_preset("re4.json"), "load failed"
            return m

        # untouched but content differs: its hash is a shipped one -> ignored
        edited = json.loads(json.dumps(shipped))
        edited["mappings"]["head"] = {"main": ["MyHead"], "aux": []}
        del edited["mappings"]["neck"]
        edited["preset_info"]["default_align_mode"] = "FULL"
        canon = pg.canonical_hash(json.dumps(edited).encode("utf-8"))
        ss._HASHES[:] = [{"assets/presets/bone/re4.json": {canon}}]
        with open(re4, "w", encoding="utf-8") as f:
            json.dump(edited, f, ensure_ascii=False)
        ss._MAPPING_CACHE.clear(); ss._CACHE.clear()
        m = loaded()
        assert m.mapping_data["head"]["main"] == ["Head"], "an untouched preset was read"
        assert "neck" in m.mapping_data
        print("  untouched preset             OK -> not read, the spec answers")

        # edited (hash unknown): overrides part by part; a dropped part stays
        write(edited)                       # clear_cache drops the fake table
        assert ss.preset_user_modified("re4.json")
        m = loaded()
        assert m.mapping_data["head"]["main"] == ["MyHead"]
        assert m.reverse_mapping["MyHead"] == "head" and "Head" not in m.reverse_mapping
        assert m.mapping_data["neck"] == shipped["mappings"]["neck"], "a dropped part vanished"
        assert m.preset_info["default_align_mode"] == "FULL"
        assert m.preset_info["game_code"] == "RE4"
        assert ss.target_mappings("re4.json")[1]["head"]["main"] == ["MyHead"]
        assert dict(ss.get("RE4").bones)["head"] == "Head", "the spec itself took the override"
        # RE9's Head_0 is no RE4 bone, so it takes RE4's head entry (MHWS's Head
        # would keep its name: both games have it, _apply_shared_native_identity)
        cross = bm.build_cross_game_map("re9.json", "re4.json")
        assert cross.mapping["Head_0"] == "MyHead", "the cross-game map ignored the user's edit"
        print("  edited preset                OK -> part-by-part override, dropped part kept")

        # broken edit: ignored
        with open(re4, "w", encoding="utf-8") as f:
            f.write("{ not json")
        ss.clear_cache()
        assert loaded().mapping_data["head"]["main"] == ["Head"]
        # missing file: the spec still loads
        os.remove(re4)
        ss.clear_cache()
        m = loaded()
        assert m.mapping_data == shipped["mappings"] and m.preset_info == shipped["preset_info"]
        print("  broken / missing preset      OK -> the spec answers")

        # non-REE target: still the file
        hd2 = os.path.join(tdir, "hd2.json")
        with open(hd2, encoding="utf-8") as f:
            data = json.load(f)
        data["mappings"]["head"] = {"main": ["HD2Head"], "aux": []}
        with open(hd2, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        m = bm.BoneMapManager()
        assert m.load_preset("hd2.json") and m.mapping_data["head"]["main"] == ["HD2Head"]
        # import (X) preset named like a spec's: still the import file
        m = bm.BoneMapManager()
        assert m.load_preset("re4.json", is_import_x=True)
        with open(os.path.join(ROOT, "assets", "presets", "import", "re4.json"), encoding="utf-8") as f:
            assert m.mapping_data == json.load(f)["mappings"]
        print("  non-REE / import presets     OK -> read from their file")
        bm.BoneMapManager.get_preset_path = orig_path
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        ss.clear_cache()

    print("test_target_mappings: PASS")


if __name__ == "__main__":
    main()
