"""Phase 5 step 3d: how well build_skeleton places a game's bones on a character
it was not measured on.  Nothing in the addon calls it yet.

For every game with more than one reference (RE4, RE9, DMC5, MHRS) and every
ordered pair of its characters: build with one character's T-pose data and the
other's proportions, and compare each bone placed from that data with the other
character's real T-pose.  (Rebuilding a character from its own data is exact;
test_skeleton_build pins that.)

What this pins, per bone class:
- anchors: position exact.  Their rotation is the chosen reference character's
  (thumbs differ by up to 46 degrees between characters of one game); that is the
  game's own per-character orientation, not an error, so it has no limit;
- bones inside a chain, twist bones, extra bones: within LIMIT_MM of where the
  other character holds them, and within LIMIT_DEG of its rotation;
- the few bones whose placement is per character beyond those limits are named in
  PER_CHARACTER with their own limit, so a port has to take them from the chosen
  reference character rather than trust a generic placement.

Measured 2026-12-07 (max): chain 39 mm (DMC5 Foot_twist), twist 35 mm (RE4
UpperArm_Twist_s2: Leon's twist bones sit at t 0.43 / 0.79, Ada's and Ashley's at
1/3 / 2/3), extra 58 mm (RE9 NeckA/NeckB: Grace's neck), RE4 Wep 91 mm.
"""

import collections
import math

import _harness

GAMES = ("RE4", "RE9", "DMC5", "MHRS")
LIMIT_MM = {"chain": 45.0, "twist": 40.0, "extra": 60.0}
LIMIT_DEG = 25.0
#: game -> bone -> (mm, degrees or None for no limit)
PER_CHARACTER = {
    "RE4": {"L_Wep": (100.0, LIMIT_DEG), "R_Wep": (100.0, LIMIT_DEG),
            # a toe-end marker: each character turns it its own way
            "L_ToeEnd": (LIMIT_MM["extra"], None), "R_ToeEnd": (LIMIT_MM["extra"], None)},
}


def _angle(r1, r2):
    m = [[sum(r1[k][i] * r2[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    tr = m[0][0] + m[1][1] + m[2][2]
    s = math.sqrt((m[2][1] - m[1][2]) ** 2 + (m[0][2] - m[2][0]) ** 2 + (m[1][0] - m[0][1]) ** 2)
    return math.degrees(math.atan2(s, tr - 1))


def bone_class(st, anchors, name):
    if name in anchors:
        return "anchor"
    if name in {v["bone"] for v in st["twists"].values()}:
        return "twist"
    if name in {b for c in st["chains"].values() for b in c}:
        return "chain"
    return "extra"


def main():
    _harness.setup(version=(4, 3, 0))
    ss = _harness.load_standalone("skeleton_spec", "core/skeleton_spec.py")
    sb = _harness.load_standalone("skeleton_build", "core/skeleton_build.py")
    worst = collections.defaultdict(lambda: (0.0, 0.0))
    for code in GAMES:
        st = ss.structure(code)
        tab = sb.tpose_table(code)
        assert len(tab) > 1, code
        for src in tab:
            for dst in tab:
                if src == dst:
                    continue
                built = sb.build_skeleton(code, src, sb.reference_proportions(code, dst))
                for x in built.bones:
                    if x.name not in tab[dst] or x.source != src:
                        continue
                    mm = math.dist(x.head, tab[dst][x.name][0]) * 1000
                    deg = _angle(x.rotation, tab[dst][x.name][1])
                    c = bone_class(st, built.anchors, x.name)
                    if c == "anchor":
                        assert mm < 1e-3, (code, src, dst, x.name, mm)
                        continue
                    lim_mm, lim_deg = PER_CHARACTER.get(code, {}).get(
                        x.name, (LIMIT_MM[c], LIMIT_DEG))
                    assert mm <= lim_mm, (code, c, x.name, f"{src} -> {dst}", round(mm, 1))
                    assert lim_deg is None or deg <= lim_deg, (code, c, x.name, src, dst, round(deg, 1))
                    w = worst[(code, c)]
                    worst[(code, c)] = (max(w[0], mm), max(w[1], deg))
    for (code, c), (mm, deg) in sorted(worst.items()):
        print(f"  {code:5s} {c:6s} worst {mm:5.1f} mm {deg:5.1f} deg")
    print("test_skeleton_cross: PASS")


if __name__ == "__main__":
    main()
