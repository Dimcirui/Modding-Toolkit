"""Write assets/validation_poses/<game>.json: one frame of a game's standing motion.

    <python with pythonnet> scripts/gen_validation_pose.py --reelib <REE Content Editor dir>
        <file.motlist> <motion index> <game> <skeleton> <untracked> [--frame N] [--pose KIND]

The motlist is read by REE-Lib (REE Content Editor's library) on .NET 10, so run it with a
Python that has pythonnet. <skeleton> names the skeleton file under assets/ the frame is for.
<untracked> says where a bone channel the motion does not key gets its value in game:
"skeleton" (the character's skeleton file) or "motion" (the motion's own bone list). For "motion" the bone list is written as "base".
--pose names the kind of frame (core/pose_check.POSE_KINDS); anything but "stand" is written
to <game>_<kind>.json beside the standing frame.
--no-fakebone skeleton marks the games whose cutscenes key every body bone's translation to the
vanilla skeleton file's value, so a skeleton without fakebones is checked at those spacings.
"""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _reelib(folder):
    cfg = Path(tempfile.gettempdir()) / "mtk_reelib.runtimeconfig.json"
    cfg.write_text(json.dumps({"runtimeOptions": {"tfm": "net10.0", "framework": {
        "name": "Microsoft.NETCore.App", "version": "10.0.0"}}}), encoding="utf-8")
    from pythonnet import load
    load("coreclr", runtime_config=str(cfg))
    import clr
    sys.path.append(str(folder))
    clr.AddReference(str(Path(folder) / "REE-Lib.dll"))
    import ReeLib
    return ReeLib


def _r(vals):
    return [round(float(x), 7) for x in vals]


def _sample(frames, values, t):
    """A channel at frame t: held before the first key and after the last, linear between."""
    if len(values) == 1 or t <= frames[0]:
        return values[0]
    if t >= frames[-1]:
        return values[-1]
    k = max(i for i, f in enumerate(frames) if f <= t)
    u = (t - frames[k]) / (frames[k + 1] - frames[k])
    a, b = values[k], values[k + 1]
    if len(a) == 4 and sum(x * y for x, y in zip(a, b)) < 0:
        b = [-x for x in b]
    v = [x + (y - x) * u for x, y in zip(a, b)]
    if len(v) == 4:
        n = sum(x * x for x in v) ** 0.5
        v = [x / n for x in v]
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reelib", required=True)
    ap.add_argument("motlist")
    ap.add_argument("index", type=int)
    ap.add_argument("game")
    ap.add_argument("skeleton")
    ap.add_argument("untracked", choices=("skeleton", "motion"))
    ap.add_argument("--frame", type=float, default=0.0)
    ap.add_argument("--pose", default="stand")
    ap.add_argument("--no-fakebone", choices=("skeleton",),
                    help="where a skeleton without fakebones gets every bone's translation in the game's "
                         "cutscenes (RE4: constant tracks equal to leon.skeleton.5)")
    a = ap.parse_args()

    ReeLib = _reelib(a.reelib)
    ml = ReeLib.MotlistFile(ReeLib.FileHandler(a.motlist))
    if not ml.Read():
        sys.exit(f"REE-Lib could not read {a.motlist}")
    mot = list(ml.MotFiles)[a.index]
    v3 = lambda v: [v.X, v.Y, v.Z]
    q4 = lambda q: [q.X, q.Y, q.Z, q.W]
    order = [str(b.boneName) for b in mot.Bones]
    names = {int(b.boneHash): str(b.boneName) for b in mot.Bones}
    base = {str(b.boneName): {"t": _r(v3(b.translation)), "r": _r(q4(b.quaternion))} for b in mot.Bones}

    keyed = {}
    for clip in mot.BoneClips:
        name = names.get(int(clip.ClipHeader.boneHash))
        if name is None:            # keyed, but not in the motion's bone list: no name to find it by
            continue
        for key, present, prop, attr in (("t", clip.HasTranslation, "Translation", "translations"),
                                         ("r", clip.HasRotation, "Rotation", "rotations"),
                                         ("s", clip.HasScale, "Scale", "translations")):
            track = getattr(clip, prop) if present else None
            raw = getattr(track, attr) if track is not None else None
            if raw is None:
                continue
            values = [q4(x) if key == "r" else v3(x) for x in raw]
            frames = [int(f) for f in track.frameIndexes] if track.frameIndexes is not None else [0] * len(values)
            keyed.setdefault(name, {})[key] = _r(_sample(frames, values, a.frame))

    out = {
        "game": a.game,
        "motion": str(mot.Name),
        "frame": a.frame,
        **({"pose": a.pose} if a.pose != "stand" else {}),
        "skeleton": a.skeleton,
        "untracked": a.untracked,
        **({"no_fakebone": a.no_fakebone} if a.no_fakebone else {}),
        "space": "game: Y up, local to the parent bone; r is a quaternion x y z w",
        "bones": {n: dict(sorted(keyed[n].items(), key=lambda kv: "trs".index(kv[0])))
                  for n in order if n in keyed},
    }
    if a.untracked == "motion":
        out["base"] = {n: {k: v for k, v in base[n].items() if k not in keyed.get(n, {})}
                       for n in order if set(base[n]) - set(keyed.get(n, {}))}

    stem = a.game if a.pose == "stand" else f"{a.game}_{a.pose}"
    path = ROOT / "assets" / "validation_poses" / f"{stem}.json"
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("{\n")
        heads = [k for k in out if k not in ("bones", "base")]
        for k in heads:
            f.write(f"  {json.dumps(k)}: {json.dumps(out[k], ensure_ascii=False)},\n")
        blocks = [k for k in ("bones", "base") if k in out]
        for j, k in enumerate(blocks):
            f.write(f"  {json.dumps(k)}: {{\n")
            items = list(out[k].items())
            for i, (n, c) in enumerate(items):
                f.write(f"    {json.dumps(n)}: {json.dumps(c)}{',' if i < len(items) - 1 else ''}\n")
            f.write("  }" + ("," if j < len(blocks) - 1 else "") + "\n")
        f.write("}\n")
    print(path, len(out["bones"]), "bones keyed", len(out.get("base", {})), "base")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
