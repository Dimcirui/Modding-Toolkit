"""core/skeleton_spec.py: the part vocabulary and each game's spec (phase 5
step 1; since step 4 the spec reads its own mapping file, which equals the bone
preset -- tests/test_target_mappings.py).

What this pins:
- the vocabulary is the one bone_mapper scored and folded on before it moved
  here (same keys, same order, same aux -> parent table);
- every RE Engine game with a bone preset gets a spec whose part -> bone table
  is that preset's ``main[0]``, key for key, and no game gets one otherwise;
- a spec refuses parts outside the vocabulary and is read-only.
"""

import json
import os

import _harness

ROOT = _harness.ROOT


def main():
    _harness.setup(version=(4, 3, 0))
    ss = _harness.load_standalone("skeleton_spec", "core/skeleton_spec.py")
    bm = _harness.load_standalone("bone_mapper", "core/bone_mapper.py")
    gp = ss.game_profile        # the copy the specs read; a second load is a second registry

    # ── vocabulary: bone_mapper reads the same lists ────────────────────────
    assert bm.STANDARD_BONE_NAMES == list(ss.CORE_PARTS)
    assert bm.AUX_BONE_NAMES == list(ss.AUX_PARTS)
    assert bm.AUX_PARENT == ss.AUX_PARENT
    assert len(ss.CORE_PARTS) == 52 and len(ss.AUX_PARTS) == 50
    assert len(set(ss.PARTS)) == len(ss.PARTS), "a part listed twice"
    assert all(ss.AUX_PARENT[k] in ss.CORE_PARTS for k in ss.AUX_PARTS)
    # Keys as they stood in bone_mapper before the move (main d2c2e46).
    assert ss.CORE_PARTS[:6] == ("pelvis", "spine_01", "spine_02", "spine_03", "neck", "head")
    assert ss.AUX_PARTS[0] == "upperarm_twist_01_L" and ss.AUX_PARTS[-1] == "toe_end_R"
    assert ss.AUX_PARENT["toe_end_L"] == "toe_L" and ss.AUX_PARENT["elbow_R"] == "forearm_R"
    print("  vocabulary                   OK -> 52 core + 50 aux + 3 generated, same as bone_mapper")

    # ── every preset key is a part ──────────────────────────────────────────
    bone_dir = os.path.join(ROOT, "assets", "presets", "bone")
    for f in sorted(os.listdir(bone_dir)):
        if not f.endswith(".json"):
            continue
        keys = set(json.load(open(os.path.join(bone_dir, f), encoding="utf-8"))["mappings"])
        assert keys <= set(ss.PARTS), (f, sorted(keys - set(ss.PARTS)))
    # Source presets too (step 4): a key outside the vocabulary is never read --
    # sf6's calf_L/R left SF6's shins unmapped until it became shin_L/R.
    import_dir = os.path.join(ROOT, "assets", "presets", "import")
    for f in sorted(os.listdir(import_dir)):
        if not f.endswith(".json"):
            continue
        keys = set(json.load(open(os.path.join(import_dir, f), encoding="utf-8"))["mappings"])
        assert keys <= set(ss.PARTS), (f, sorted(keys - set(ss.PARTS)))
    # ... and a bone sits under one part only.  Standardizing walks the parts in
    # order and deletes each one's aux after merging it, so a bone listed twice
    # goes to whichever part comes first: mhwr.json had R_Finger_09 (the right
    # ring finger's first joint) in hand_R's aux too, and the finger was merged
    # into the hand.
    for d in (bone_dir, import_dir):
        for f in sorted(os.listdir(d)):
            if not f.endswith(".json"):
                continue
            seen = {}
            for part, entry in json.load(open(os.path.join(d, f), encoding="utf-8"))["mappings"].items():
                for name in list(entry.get("main", ())) + list(entry.get("aux", ())):
                    assert seen.setdefault(name, part) == part, (f, name, seen[name], part)
    print("  bone + import presets        OK -> every key is in the vocabulary, every bone in one part")

    # ── derived specs: preset main[0], key for key ──────────────────────────
    with_spec = []
    for code in gp.codes():
        prof = gp.get(code)
        spec = ss.get(code)
        if prof.engine != gp.RE_ENGINE or not prof.bone_preset:
            assert spec is None, code
            continue
        with_spec.append(code)
        mappings = json.load(open(os.path.join(bone_dir, prof.bone_preset), encoding="utf-8"))["mappings"]
        want = {k: v["main"][0] for k, v in mappings.items() if v.get("main")}
        assert dict(spec.bones) == want, code
        assert len(spec.bones) == len(mappings), code       # no preset entry has an empty main
        assert spec.source == prof.bone_preset and spec.bone_axes == prof.bone_axes, code
        assert spec.code == code
        # the reverse lookup answers with the part a name fills
        for part, name in spec.bones.items():
            assert spec.part_of(name) in {p for p, n in spec.bones.items() if n == name}, (code, name)
    assert sorted(with_spec) == ["DMC5", "MHRS", "MHWS", "ONI", "RE4", "RE9"], with_spec
    assert ss.get("MHWI") is None
    assert ss.get("RE9").bones["head"] == "Head_0"
    assert ss.get("MHRS").bones["pelvis"] == "Waist_00" and ss.get("MHRS").source == "mhwr.json"
    print("  derived specs                OK -> 6 RE Engine games, each equal to its preset's main[0]")

    # ── a spec is checked and read-only ─────────────────────────────────────
    try:
        ss.SkeletonSpec(code="X", bones={"tail": "Tail_0"}, bone_axes="A", source="x.json")
        raise AssertionError("an unknown part was accepted")
    except ValueError:
        pass
    try:
        ss.SkeletonSpec(code="X", bones={"head": ""}, bone_axes="A", source="x.json")
        raise AssertionError("an empty bone name was accepted")
    except ValueError:
        pass
    try:
        ss.get("RE4").bones["head"] = "X"
        raise AssertionError("spec bones are writable")
    except TypeError:
        pass
    try:
        ss.get("NOPE")
        raise AssertionError("an unknown code gave a spec")
    except KeyError:
        pass
    print("  checks                       OK -> unknown part, empty name, writes, unknown code")

    print("test_skeleton_spec: PASS")


if __name__ == "__main__":
    main()
