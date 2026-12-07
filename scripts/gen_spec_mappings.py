"""Phase 5 step 4: each RE Engine game's part -> bone table as its own file,
assets/skeleton_specs/<game>_mapping.json, so the spec no longer reads it from the
bone preset (assets/presets/bone/<GameProfile.bone_preset>).

    python scripts/gen_spec_mappings.py            seed every game from its preset
    python scripts/gen_spec_mappings.py --check    exit 1 if a file differs from its preset

The file is the authority from here on: core/skeleton_spec.py serves it as the
game's target mapping, and a bone preset is read only as a user's override
(``target_mappings``).  The shipped preset is kept identical to it, because users
start their own edits from that file; tests/test_skeleton_spec.py checks the two
stay equal, so a change goes into both.  Seeding copies the preset's ``mappings``
and ``preset_info`` unchanged, which is what keeps every port's rename map the
same as before the move.

Needs no Blender.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))


def _codes():
    import _harness
    _harness.setup(version=(4, 3, 0))
    ss = _harness.load_standalone("skeleton_spec", "core/skeleton_spec.py")
    gp = ss.game_profile
    return [(c, gp.get(c).bone_preset) for c in gp.codes()
            if gp.get(c).engine == gp.RE_ENGINE and gp.get(c).bone_preset]


def seeded(preset):
    with open(os.path.join(ROOT, "assets", "presets", "bone", preset), encoding="utf-8") as f:
        data = json.load(f)
    return {"preset": preset, "preset_info": data.get("preset_info", {}),
            "mappings": data.get("mappings", {})}


def path(code):
    return os.path.join(ROOT, "assets", "skeleton_specs", code.lower() + "_mapping.json")


def main(argv):
    check = "--check" in argv
    stale = []
    for code, preset in _codes():
        want = seeded(preset)
        p = path(code)
        if check:
            try:
                with open(p, encoding="utf-8") as f:
                    have = json.load(f)
            except (OSError, ValueError):
                have = None
            if have != want:
                stale.append(code)
            continue
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            json.dump(want, f, ensure_ascii=False, indent=1)
            f.write("\n")
        print("wrote", os.path.relpath(p, ROOT), len(want["mappings"]), "parts")
    if check:
        print("stale:", stale or "none")
        return 1 if stale else 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
