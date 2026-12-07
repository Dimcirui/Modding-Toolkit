"""Phase 5 step 3a: the structural data of each RE Engine game's skeleton spec,
measured from the bundled reference skeletons (assets/reference_skeletons/<game>/
*.bones.json), written to assets/skeleton_specs/<game>_structure.json.

    python scripts/gen_skeleton_structure.py            write every game
    python scripts/gen_skeleton_structure.py --check    exit 1 if a file is stale

The file holds:

    parents       bone -> parent of every bone a spec part names and of every
                  extra bone, closed under ancestors, so a bone the hierarchy
                  passes through without a part (MHWS's COG, RE9's knee Offset,
                  DMC5's Waist) is in it too; the root's parent is ''
    variants      where the game's characters disagree on a parent (RE4's
                  L_Help_Elbow_s hangs from the forearm on Ashley, from the upper
                  arm on Leon and Ada): every reference's; ``parents`` takes the
                  most common
    chains        the bones between parts (CHAINS): root, spine, neck, arms, legs,
                  fingers -- their length is the chain's joint count
    extras        bones outside the parts the census (<game>_bones.json) calls
                  required, with their ancestors; bones under the head are face
                  bones, left to step 6 and only counted (``face_skipped``)
    unknown       bone -> parent of the census's unknown bones outside the head:
                  kept when a model has them, never generated (DMC5's are mostly
                  cloth the census cannot see without paks); not in ``parents``
    twists        each twist part's bone, its segment (part -> next part) and where
                  it sits on it: t = projection / segment length, per reference
    from_fbxskel  bones no reference has but the game's fbxskel does (FBXSKEL)
    unmeasured    parts whose bone neither has

Needs no Blender.  Part -> bone comes from core/skeleton_spec.py, i.e. each
entry's ``main[0]`` in assets/skeleton_specs/<game>_mapping.json.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))

#: bones the reference FBX lacks, read once from the game's fbxskel (its parents
#: agree with every reference parent, and its HJ_01 / HJ_02 sit at the reference's
#: t): game -> {bone: (parent, t on the twist segment, fbxskel)}
FBXSKEL = {
    "MHWS": {"L_UpperArmTwist_HJ_00": ("L_UpperArm", 0.0385, "ch03_000_9000.fbxskel.7"),
             "R_UpperArmTwist_HJ_00": ("R_UpperArm", 0.0385, "ch03_000_9000.fbxskel.7")},
}

#: game code -> reference skeleton directory
GAMES = {"MHWS": "mhws", "RE4": "re4", "RE9": "re9", "ONI": "oni", "DMC5": "dmc5",
         "MHRS": "mhrs"}

#: twist segment -> the part its far end is
TWIST_END = {"upperarm": "forearm", "forearm": "hand", "thigh": "shin", "shin": "foot"}

FINGERS = ("thumb", "index", "middle", "ring", "pinky")


def _spec(code):
    import _harness
    if not getattr(_spec, "mod", None):
        _harness.setup(version=(4, 3, 0))
        _spec.mod = _harness.load_standalone("skeleton_spec", "core/skeleton_spec.py")
    return _spec.mod.get(code)


def _references(sub):
    """[(file, [(bone, parent, head position)])] in file-name order."""
    d = os.path.join(ROOT, "assets", "reference_skeletons", sub)
    out = []
    for f in sorted(os.listdir(d)):
        if f.endswith(".bones.json"):
            with open(os.path.join(d, f), encoding="utf-8") as fh:
                out.append((f, [(b[0], b[1], b[2]) for b in json.load(fh)["bones"]]))
    return out


def _census(code):
    with open(os.path.join(ROOT, "assets", "skeleton_specs", code.lower() + "_bones.json"),
              encoding="utf-8") as f:
        return json.load(f)["bones"]


def _path(parents, top, bone):
    """The bones from below *top* down to *bone*, or None when *bone* is not under
    *top*.  *top* '' means from the root."""
    out = []
    n = bone
    while n and n != top:
        out.append(n)
        n = parents.get(n)
    if n != top and top:
        return None
    return out[::-1]


def _chains(spec, parents):
    b = spec.bones
    out = {"root": _path(parents, "", b["pelvis"])[:-1]}
    torso = _path(parents, b["pelvis"], b["head"])
    chest = parents[b["clavicle_L"]]
    i = torso.index(chest) + 1
    out["spine"], out["neck"] = torso[:i], torso[i:-1]
    for s in ("L", "R"):
        out["arm_" + s] = [b["clavicle_" + s]] + _path(parents, b["clavicle_" + s], b["hand_" + s])
        out["leg_" + s] = [b["thigh_" + s]] + _path(parents, b["thigh_" + s], b["toe_" + s])
        for f in FINGERS:
            out[f"{f}_{s}"] = _path(parents, b["hand_" + s], b[f"{f}_03_{s}"])
    return out


def structure(code):
    spec = _spec(code)
    refs = _references(GAMES[code])
    parent_of, pos, order = {}, {}, []
    for f, bones in refs:
        pos[f] = {n: p for n, _par, p in bones}
        for n, par, _p in bones:
            if n not in parent_of:
                parent_of[n] = {}
                order.append(n)
            parent_of[n][f] = par
    extra_fbx = FBXSKEL.get(code, {})
    for n, (par, _t, src) in extra_fbx.items():
        if n in parent_of:
            raise SystemExit(f"{code}: {n} is in a reference skeleton now; drop it from FBXSKEL")
        parent_of[n] = {src: par}
        order.append(n)

    def parent(n):
        # the most common parent; ties to the first reference file's
        votes = list(parent_of[n].values())
        return max(dict.fromkeys(votes), key=votes.count)

    # extras: what the census keeps, outside the parts, not under the head
    census = _census(code)
    part_bones = set(spec.bones.values())

    def under(n, top):
        while n:
            if n == top:
                return True
            n = census.get(n, {}).get("evidence", {}).get("parent") or (
                parent(n) if n in parent_of else "")
        return False

    extras, unknown, face_skipped = {}, {}, 0
    for n, c in census.items():
        if n in part_bones or c["category"] not in ("required", "unknown"):
            continue
        if under(n, spec.bones["head"]):
            face_skipped += 1
        elif c["category"] == "unknown":
            unknown[n] = parent(n) if n in parent_of else c["evidence"].get("parent", "")
        else:
            extras[n] = {"category": c["category"], "because": c["because"],
                         "chars": c["evidence"]["chars"]}

    wanted = set()
    for n in part_bones | set(extras):
        while n and n in parent_of and n not in wanted:
            wanted.add(n)
            n = parent(n)
    parents = {n: parent(n) for n in order if n in wanted}
    roots = [n for n, p in parents.items() if not p]
    if len(roots) != 1:
        raise SystemExit(f"{code}: expected one root, got {roots}")
    variants = {n: parent_of[n] for n in parents if len(set(parent_of[n].values())) > 1}
    unmeasured = {part: n for part, n in spec.bones.items() if n not in parent_of}
    # an ancestor the census does not keep is still needed to hang its child on
    for n in parents:
        if n not in part_bones and n not in extras:
            extras[n] = {"category": census.get(n, {}).get("category", "?"),
                         "because": ["ancestor_of_kept"],
                         "chars": census.get(n, {}).get("evidence", {}).get("chars", [])}

    twists = {}
    for part, n in sorted(spec.bones.items()):
        m = re.match(r"^(upperarm|forearm|thigh|shin)_twist_\d+_([LR])$", part)
        if not m or n in unmeasured.values():
            continue
        a = spec.bones[f"{m.group(1)}_{m.group(2)}"]
        b = spec.bones[f"{TWIST_END[m.group(1)]}_{m.group(2)}"]
        t = {}
        if n in extra_fbx:
            t[extra_fbx[n][2]] = extra_fbx[n][1]
        for f, p in pos.items():
            if n in p and a in p and b in p:
                d = [p[b][j] - p[a][j] for j in range(3)]
                v = [p[n][j] - p[a][j] for j in range(3)]
                t[f] = round(sum(d[j] * v[j] for j in range(3)) / sum(x * x for x in d), 4)
        twists[part] = {"bone": n, "segment": [a, b], "t": t}

    return {
        "format": 1,
        "note": "generated by scripts/gen_skeleton_structure.py from the reference "
                "skeletons and the bone census; see its docstring",
        "game": code,
        "references": [f for f, _b in refs],
        "parents": parents,
        "variants": variants,
        "chains": _chains(spec, parents),
        "extras": dict(sorted(extras.items())),
        "face_skipped": face_skipped,
        "unknown": dict(sorted(unknown.items())),
        "twists": twists,
        "from_fbxskel": {n: v[2] for n, v in extra_fbx.items() if n in parents},
        "unmeasured": dict(sorted(unmeasured.items())),
    }


def _out_path(code):
    return os.path.join(ROOT, "assets", "skeleton_specs", code.lower() + "_structure.json")


def _text(data):
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def main(argv):
    check = "--check" in argv
    stale = []
    for code in GAMES:
        data = structure(code)
        text = _text(data)
        path = _out_path(code)
        old = open(path, encoding="utf-8").read() if os.path.isfile(path) else None
        if check:
            if old != text:
                stale.append(os.path.basename(path))
            continue
        if old != text:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        ch = {k: len(v) for k, v in data["chains"].items() if not k.endswith("_R")}
        print(f"  {code}: {len(data['parents'])} bones, {len(data['extras'])} extras "
              f"({data['face_skipped']} face skipped), {len(data['unknown'])} unknown, "
              f"{len(data['twists'])} twists, "
              f"chains {ch}, variants {sorted(data['variants'])}, unmeasured {data['unmeasured']}")
    if stale:
        raise SystemExit("stale: " + ", ".join(stale) + " -- run scripts/gen_skeleton_structure.py")


if __name__ == "__main__":
    main(sys.argv[1:])
