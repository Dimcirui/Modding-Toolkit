"""core/trunk_chain.py: the torso goes by position along the chain (phase 5 step 6a).

What this pins:
- every split sums to 1, a chain matched to itself maps one to one, and a short
  chain onto a long one splits by segment centre;
- a point projects onto the chain by nearest point, clamped to its ends;
- every REE spec has a placeable torso, MHWS / RE4's spine being all three of
  Spine_0..2;
- the bug this replaces: one MMD-shaped torso onto MHWS and onto RE4 -- whose
  torsos are the same bones -- gives the same split at every point (it used to be
  Spine_0 in one, Spine_1 in the other);
- per vertex, not per bone: the bottom of a one-bone neck goes to Neck_0, its top
  to Neck_1, and shares move monotonically up the chain;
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

    # the same source onto two games with the same torso: the same split everywhere
    plans = {code: tc.plan(MMD, dst[code]) for code in dst}
    for code, rows in plans.items():
        assert rows is not None, code
        neck = {b for b, _h in dst[code]["neck"]}
        for src, chain, (t0, t1) in rows:
            assert 0.0 <= t0 < t1 <= 1.0 + 1e-9, (code, src, t0, t1)
            if src != "首":
                assert not neck & set(chain.names), (code, src, chain.names)
            for k in range(11):
                parts = chain.rows_at_t(k / 10)
                assert abs(sum(w for _b, w in parts) - 1.0) < 1e-9, (code, src, parts)
    for (sa, ca, _ta), (sb, cb, _tb) in zip(plans["MHWS"], plans["RE4"]):
        assert sa == sb
        for k in range(21):
            pa, pb = dict(ca.rows_at_t(k / 20)), dict(cb.rows_at_t(k / 20))
            for n in set(pa) | set(pb):
                assert abs(pa.get(n, 0) - pb.get(n, 0)) < 1e-9, (sa, k, pa, pb)

    # per vertex: a one-bone neck's bottom and top go to different bones
    neck = next(c for s_, c, _t in plans["MHWS"] if s_ == "首")
    assert neck.rows_at(MMD["neck"][0][1]) == [("Neck_0", 1.0)]
    assert neck.rows_at(MMD["head"]) == [("Neck_1", 1.0)]
    spine = next(c for s_, c, _t in plans["MHWS"] if s_ == "上半身")
    order = {n: i for i, n in enumerate(spine.names)}
    prev = -1.0
    for k in range(21):
        mean = sum(order[n] * w for n, w in spine.rows_at_t(k / 20))
        assert mean >= prev - 1e-9, (k, mean, prev)
        prev = mean
    # every target vertebra is reachable
    for code in ("MHWS", "RE4"):
        got = {t for _s, c, span in plans[code] for t in c.targets_between(*span)}
        assert {"Spine_0", "Spine_1", "Spine_2", "Neck_0", "Neck_1"} <= got, (code, got)

    # projection: nearest point, clamped
    poly = [(0, 0, 0), (0, 0, 1), (0, 0, 2)]
    assert abs(tc.chain_position(poly, (0.3, 0.0, 0.5)) - 0.25) < 1e-9
    assert tc.chain_position(poly, (0, 0, -1)) == 0.0
    assert abs(tc.chain_position(poly, (0, 0, 5)) - 1.0) < 1e-9

    # missing pieces: refused
    assert tc.plan(dict(MMD, neck=[]), dst["MHWS"]) is None
    assert tc.plan(dict(MMD, head=None), dst["MHWS"]) is None

    for code in ("MHWS", "RE4"):
        print(code, "  ".join(f"{s_}->{','.join(c.targets_between(*span))}"
                              for s_, c, span in plans[code]))
    print("PASS")


if __name__ == "__main__":
    main()
