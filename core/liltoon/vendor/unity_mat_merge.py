"""Merge Unity .mat files (lilToon presets, add-on materials) into an avatar JSON for lil_mdf_params.py.

    python -I converter/unity_mat_merge.py <avatar.json> <out.json> --meta-root <dir> [...] \
        [--replace <material>=<preset.mat>] [--merge <material>=<add-on.mat>:<prefix>[,<prefix>...]]

--replace swaps a material's floats / colors / textures for the preset's (the name stays, so --index still matches),
e.g. an AMS hair colour preset. --merge copies only the properties whose names start with one of the prefixes,
e.g. the Main 2nd / 3rd layers of a make-up material onto the face (`_Main2nd,_Main3rd,_UseMain2nd,_UseMain3rd,
_Color2nd,_Color3rd`). Texture GUIDs are resolved through the *.meta files under each --meta-root and through
unpacked .unitypackage folders (<guid>/pathname); resolved textures are absolute paths, which lil_mdf_params.py
loads as they are. A GUID that resolves nowhere is reported and the texture left empty. A GUID whose files differ
between the sources (e.g. two versions of one package) resolves to neither: the conflict is listed and the run stops.
"""
import argparse
import hashlib
import json
import os
import re
import sys


class GuidMap(dict):
    """GUID -> asset path, or (asset, pathname) for an unpacked .unitypackage. GUIDs whose files differ between
    the sources are left out and listed in .conflicts (GUID -> paths); looking one up with .get() adds it to .asked."""

    def __init__(self):
        super().__init__()
        self.conflicts = {}
        self.asked = set()

    def get(self, key, default=None):
        if key in self.conflicts:
            self.asked.add(key)
        return super().get(key, default)


def _asset_path(hit):
    return hit[0] if isinstance(hit, tuple) else hit


def _content(path):
    if os.path.isdir(path):
        return "folder"
    h = hashlib.sha1()
    with open(path, "rb") as fp:
        for chunk in iter(lambda: fp.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def guid_map(roots):
    found = {}
    for root in roots:
        for d, _, files in os.walk(root):
            for f in files:
                p = os.path.join(d, f)
                if f.endswith(".meta"):
                    m = re.search(r"^guid: ([0-9a-f]{32})", open(p, encoding="utf-8", errors="ignore").read(), re.M)
                    if m:
                        found.setdefault(m[1], []).append(p[:-5])
                elif f == "pathname" and re.fullmatch(r"[0-9a-f]{32}", os.path.basename(d)):
                    # unpacked .unitypackage: the asset sits next to pathname as "asset"
                    asset = os.path.join(d, "asset")
                    name = open(p, encoding="utf-8").read().splitlines()[0]
                    if os.path.isfile(asset):
                        found.setdefault(os.path.basename(d), []).append((asset, name))
    out = GuidMap()
    for g, hits in found.items():
        # copies with the same bytes (the lilToon shipped in every package, shared textures) are one asset
        if len(hits) > 1 and len({_content(_asset_path(h)) for h in hits if os.path.exists(_asset_path(h))}) > 1:
            out.conflicts[g] = [f"{h[0]} ({h[1]})" if isinstance(h, tuple) else h for h in hits]
        else:
            out[g] = hits[0]
    return out


def conflict_lines(guids, keys):
    """Text lines naming each conflicting GUID in *keys* and its files."""
    lines = []
    for g in sorted(keys):
        lines.append(f"GUID {g} has different files in the sources:")
        lines.extend("  " + p for p in guids.conflicts[g])
    return lines


def parse_mat(path, guids, missing):
    """Unity YAML material -> {'floats', 'colors', 'textures'} in the avatar JSON layout."""
    text = open(path, encoding="utf-8").read()
    floats, colors, textures = {}, {}, {}
    sec = None
    lines = text.splitlines()
    for i, l in enumerate(lines):
        s = l.strip()
        if s in ("m_TexEnvs:", "m_Floats:", "m_Colors:", "m_Ints:"):
            sec = s[:-1]
            continue
        m = re.match(r"- (_\w+):\s*(.*)$", s)
        if not m or sec is None:
            continue
        key, rest = m[1], m[2]
        if sec in ("m_Floats", "m_Ints"):
            floats[key] = float(rest)
        elif sec == "m_Colors":
            c = re.findall(r"[rgba]: ([-0-9.eE+]+)", rest)
            colors[key] = [float(x) for x in c]
        elif sec == "m_TexEnvs":
            block = " ".join(lines[i + 1:i + 4])
            g = re.search(r"guid: ([0-9a-f]{32})", block)
            sc = re.search(r"m_Scale: \{x: ([-0-9.eE+]+), y: ([-0-9.eE+]+)\}", block)
            of = re.search(r"m_Offset: \{x: ([-0-9.eE+]+), y: ([-0-9.eE+]+)\}", block)
            asset = None
            if g:
                hit = guids.get(g[1])
                if hit is None:
                    missing.append((os.path.basename(path), key, g[1]))
                else:
                    asset = hit[0] if isinstance(hit, tuple) else hit
            textures[key] = dict(asset=asset, scale=[float(sc[1]), float(sc[2])] if sc else [1, 1],
                                 offset=[float(of[1]), float(of[2])] if of else [0, 0])
    return dict(floats=floats, colors=colors, textures=textures)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("avatar")
    ap.add_argument("out")
    ap.add_argument("--meta-root", nargs="+", required=True)
    ap.add_argument("--replace", nargs="*", default=[])
    ap.add_argument("--merge", nargs="*", default=[])
    a = ap.parse_args()
    d = json.load(open(a.avatar, encoding="utf-8"))
    mats = {m["name"]: m for m in d["materials"]}
    guids = guid_map(a.meta_root)
    missing = []
    for spec in a.replace:
        name, mat = spec.split("=", 1)
        p = parse_mat(mat, guids, missing)
        mats[name].update(p)
        mats[name]["preset"] = mat
        print("replaced", name, "<-", os.path.basename(mat))
    for spec in a.merge:
        name, rest = spec.split("=", 1)
        mat, prefixes = rest.rsplit(":", 1)
        prefixes = tuple(prefixes.split(","))
        p = parse_mat(mat, guids, missing)
        n = 0
        for sec in ("floats", "colors", "textures"):
            for k, v in p[sec].items():
                if k.startswith(prefixes):
                    mats[name][sec][k] = v
                    n += 1
        mats[name].setdefault("merged", []).append(mat)
        print("merged", n, "properties into", name, "<-", os.path.basename(mat))
    if guids.asked:
        raise SystemExit("\n".join(conflict_lines(guids, guids.asked)) +
                         "\nkeep one version of each: drop the other source or its file from --meta-root")
    for m in missing:
        print("unresolved texture", *m, file=sys.stderr)
    json.dump(d, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
