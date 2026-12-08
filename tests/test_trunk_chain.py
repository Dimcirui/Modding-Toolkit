"""core/trunk_chain.py: the torso goes by position along the chain (phase 5 step 6a).

What this pins:
- every source segment's fractions sum to 1, a chain matched to itself maps one
  to one, and a short chain onto a long one splits by segment centre;
- every REE spec has a placeable torso, MHWS / RE4's spine being all three of
  Spine_0..2;
- the bug this replaces: one MMD-shaped torso planned onto MHWS and onto RE4 --
  whose torsos are the same bones -- gives every target bone nearly the same share
  of each source bone (it used to be Spine_0 in one, Spine_1 in the other);
- spine weights never reach the neck;
- a source without a neck or head is refused, so the caller keeps the old rule.
"""

import _harness

#: an MMD torso (上半身, 上半身2, 首, 頭) in MMD units
MMD = {
    "spine": [("上半身", (0.0, 0.0, 11.5)), ("上半身2", (0.0, 0.1, 13.0))],
    "neck": [("首", (0.0, 0.3, 15.8))],
    "head": (0.0, 0.2, 17.0),
}


def _shares(rows):
    """``{(source, target): fraction}``"""
    return {(s, t): w for s, parts in rows for t, w in parts}


def main():
    _harness.setup(version=(4, 3, 0))
    _harness.load_standalone("skeleton_spec", "core/skeleton_spec.py")
    _harness.load_standalone("skeleton_build", "core/skeleton_build.py")
    tc = _harness.load_standalone("trunk_chain", "core/trunk_chain.py")

    # sums, identity, centre split
    line = [(0, 0, 0), (0, 0, 1), (0, 0, 2), (0, 0, 3)]
    assert tc.split(line, line) == [[(0, 1.0)], [(1, 1.0)], [(2, 1.0)]]
    two = [(0, 0, 0), (0, 0, 1.5), (0, 0, 3)]
    rows = tc.split(two, line)
    assert [[j for j, _w in r] for r in rows] == [[0, 1], [1, 2]], rows
    assert abs(rows[0][0][1] - 0.75) < 1e-9 and abs(rows[1][1][1] - 0.75) < 1e-9, rows
    for r in rows:
        assert abs(sum(w for _j, w in r) - 1.0) < 1e-9
    assert tc.split([(0, 0, 0), (0, 0, 0)], line) is None

    # every REE spec has a torso
    heads = {"MHWS": "Head", "RE4": "Head", "RE9": "Head_0", "ONI": "Head",
             "MHRS": "Head_00", "DMC5": "Head"}
    dst = {}
    for code, head in heads.items():
        d = tc.target_chain(code, head)
        assert d is not None, code
        dst[code] = d
    for code in ("MHWS", "RE4"):
        assert [b for b, _h in dst[code]["spine"]] == ["Spine_0", "Spine_1", "Spine_2"], code
        assert [b for b, _h in dst[code]["neck"]] == ["Neck_0", "Neck_1"], code
    assert tc.target_chain("MHWS", "NoSuchHead") is None

    # the same source onto two games with the same torso: the same shares
    plans = {code: tc.plan(MMD, dst[code]) for code in dst}
    for code, rows in plans.items():
        assert rows is not None, code
        neck = {b for b, _h in dst[code]["neck"]}
        for src, parts in rows:
            assert abs(sum(w for _t, w in parts) - 1.0) < 1e-9, (code, src)
            if src != "首":
                assert not neck & {t for t, _w in parts}, (code, src, parts)
    a, b = _shares(plans["MHWS"]), _shares(plans["RE4"])
    for key in set(a) | set(b):
        assert abs(a.get(key, 0.0) - b.get(key, 0.0)) < 0.2, (key, a, b)
    # every target vertebra gets something
    for code in ("MHWS", "RE4"):
        got = {t for _s, parts in plans[code] for t, _w in parts}
        assert {"Spine_0", "Spine_1", "Spine_2", "Neck_0", "Neck_1"} <= got, (code, got)

    # missing pieces: refused
    assert tc.plan(dict(MMD, neck=[]), dst["MHWS"]) is None
    assert tc.plan(dict(MMD, head=None), dst["MHWS"]) is None

    for code in ("MHWS", "RE4"):
        print(code, "  ".join(f"{s}->" + "+".join(f"{t}:{w:.2f}" for t, w in p)
                              for s, p in plans[code]))
    print("PASS")


if __name__ == "__main__":
    main()
