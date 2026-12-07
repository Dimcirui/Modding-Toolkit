"""Phase 5 step 3b: the generic skeleton -- one default human, by part, with no
game's bone names -- written to assets/skeleton_specs/generic.json.

    python scripts/gen_generic_skeleton.py            write it
    python scripts/gen_generic_skeleton.py --check    exit 1 if it is stale

Source: RE4's Leon (assets/reference_skeletons/re4/leon.bones.json), the author's
choice (2026-12-07).  It is the fallback 3c uses when a source model gives no
proportions, so one traceable character beats an average.

Frame: metres, Z up, the character faces -Y, left is +X, soles near Z = 0 (Leon's
as imported).  Leon's rest pose holds the arms down and the forearms forward; each
arm is T-posed by rigid rotations about the shoulder (upper arm onto +-X) and the
elbow (forearm onto +-X), the hand and fingers riding along, so every bone length
stays Leon's.  The legs and the rest are Leon's as they are.

Names are by position in a chain, not the games' preset keys: ``spine_01`` is the
first spine joint above the pelvis in every game, even where a game's preset
calls a different bone spine_01 (RE4's preset spine_01 is Spine_1, the second).
The chains mirror <game>_structure.json's, so 3c pairs them index by index.
``head_top`` is Leon's highest bone (Parietal), the height reference.
"""

import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = ("RE4", "re4", "leon.bones.json")
HEAD_TOP = "Parietal"
FINGERS = ("thumb", "index", "middle", "ring", "pinky")


def _load():
    code, sub, f = SOURCE
    with open(os.path.join(ROOT, "assets", "reference_skeletons", sub, f), encoding="utf-8") as fh:
        bones = json.load(fh)["bones"]
    with open(os.path.join(ROOT, "assets", "skeleton_specs", sub + "_structure.json"),
              encoding="utf-8") as fh:
        st = json.load(fh)
    pos = {b[0]: list(b[2]) for b in bones}
    parent = {b[0]: b[1] for b in bones}
    return pos, parent, st


def _sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def _rotation(u, v):
    """3x3 matrix rotating unit vector u onto unit vector v by the shortest arc."""
    c = sum(u[i] * v[i] for i in range(3))
    k = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    s = math.sqrt(sum(x * x for x in k))
    if s < 1e-12:
        return [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    k = [x / s for x in k]
    K = [[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]]
    KK = [[sum(K[i][m] * K[m][j] for m in range(3)) for j in range(3)] for i in range(3)]
    return [[(1 if i == j else 0) + s * K[i][j] + (1 - c) * KK[i][j] for j in range(3)]
            for i in range(3)]


def _unit(v):
    L = math.sqrt(sum(x * x for x in v))
    return [x / L for x in v]


def _descendants(parent, top):
    kids = {}
    for n, p in parent.items():
        kids.setdefault(p, []).append(n)
    out, stack = [], [top]
    while stack:
        n = stack.pop()
        out.append(n)
        stack.extend(kids.get(n, []))
    return out


def _rotate_subtree(pos, parent, top, pivot, R):
    o = pos[pivot]
    for n in _descendants(parent, top):
        v = _sub(pos[n], o)
        pos[n] = [o[i] + sum(R[i][j] * v[j] for j in range(3)) for i in range(3)]


def generic():
    pos, parent, st = _load()
    ch = st["chains"]
    for s, sign in (("L", 1.0), ("R", -1.0)):
        _clav, upper, fore, hand = ch["arm_" + s]
        for a, b in ((upper, fore), (fore, hand)):
            R = _rotation(_unit(_sub(pos[b], pos[a])), [sign, 0.0, 0.0])
            _rotate_subtree(pos, parent, b, a, R)
    names = {}                      # generic name -> Leon's bone
    chains = {}

    def chain(key, gnames, bones):
        assert len(gnames) == len(bones), (key, gnames, bones)
        chains[key] = list(gnames)
        names.update(zip(gnames, bones))

    chain("root", ["root"], ch["root"])
    names["pelvis"] = parent[ch["spine"][0]]
    chain("spine", ["spine_%02d" % (i + 1) for i in range(len(ch["spine"]))], ch["spine"])
    chain("neck", ["neck"] + ["neck_%02d" % (i + 1) for i in range(1, len(ch["neck"]))], ch["neck"])
    # the head: the neck's last joint's child in the structure, not a clavicle
    names["head"] =[n for n, p in parent.items() if p == ch["neck"][-1] and n in st["parents"]
                     and n not in ch["arm_L"] + ch["arm_R"]][0]
    names["head_top"] = HEAD_TOP
    for s in ("L", "R"):
        chain("arm_" + s, [f"{k}_{s}" for k in ("clavicle", "upperarm", "forearm", "hand")],
              ch["arm_" + s])
        chain("leg_" + s, [f"{k}_{s}" for k in ("thigh", "shin", "foot", "toe")], ch["leg_" + s])
        for f in FINGERS:
            bones = ch[f"{f}_{s}"]
            g = [f"{f}_{i:02d}_{s}" for i in range(1, 4)]
            if len(bones) == 4:     # the palm joint between the hand and the finger
                g = [f"palm_{s}"] + g
            chain(f"{f}_{s}", g, bones)
    gparent = {}
    by_bone = {b: g for g, b in names.items()}
    for g, b in names.items():
        if g == "head_top":
            gparent[g] = "head"
            continue
        p = parent[b]
        while p and p not in by_bone:
            p = parent[p]
        gparent[g] = by_bone.get(p, "")
    joints = {g: [round(x, 6) for x in pos[b]] for g, b in names.items()}
    return {
        "format": 1,
        "note": "generated by scripts/gen_generic_skeleton.py; see its docstring",
        "source": "/".join(SOURCE[1:]),
        "frame": "metres, Z up, faces -Y, left +X, arms T-posed",
        "height": joints["head_top"][2],
        "joints": joints,
        "parents": gparent,
        "chains": chains,
        "source_bones": names,
    }


def _out_path():
    return os.path.join(ROOT, "assets", "skeleton_specs", "generic.json")


def main(argv):
    text = json.dumps(generic(), indent=1, ensure_ascii=False) + "\n"
    path = _out_path()
    old = open(path, encoding="utf-8").read() if os.path.isfile(path) else None
    if "--check" in argv:
        if old != text:
            raise SystemExit("stale: generic.json -- run scripts/gen_generic_skeleton.py")
        return
    if old != text:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    d = json.loads(text)
    print(f"  generic: {len(d['joints'])} joints, height {d['height']:.3f} m, "
          f"chains { {k: len(v) for k, v in d['chains'].items() if not k.endswith('_R')} }")


if __name__ == "__main__":
    main(sys.argv[1:])
