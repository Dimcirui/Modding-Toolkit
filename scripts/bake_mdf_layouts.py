"""Bake assets/mhws/mdflayouts_MHWILDS.json.gz from the installed game's paks.

    python scripts/bake_mdf_layouts.py [--lib <REAssetLibrary>/MHWILDS]
        [--list .../MHWs_STM_Release_MOD.list] [--asset-lib <checkouts>/RE-Asset-Library-main]
        [--fixer <checkouts>/MHWilds-Offline-Fixer]

Same record as MHWilds-Offline-Fixer's bakers/dump_mdf_layouts.py (and readable
by it), with one change in *which* vanilla material becomes a shader's
template: the most common layout among every vanilla material using that
shader, not the first one met.  Measured 2026-09-28 over 26018 vanilla
materials: 12 of 549 shaders have more than one property layout in vanilla,
always one dominant (1765 vs 9, 280 vs 2, ...), and first-met can land on the
rare one.  The other vanilla layouts are kept as ``alts`` so a material that is
identical to *some* vanilla material is not reported as outdated.

Needs zstandard, a RE-Asset-Library checkout (PakCacheStream), the offline
fixer's vendored file_re_mdf, and RE Asset Library's extract info for the game.
"""

import argparse
import collections
import contextlib
import gzip
import io
import json
import os
import re
import sys
import time

GAME = "MHWILDS"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "mhws", "mdflayouts_MHWILDS.json.gz")
#: Companion checkouts sit next to this repo.
CHECKOUTS = os.path.dirname(ROOT)
LIST_ENTRY = re.compile(r"^(?P<path>.*\.(?P<ext>[A-Za-z0-9_]+))\.(?P<version>\d+)$")


def read_list(path):
    out = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            m = LIST_ENTRY.match(line) if line and not line.startswith("#") else None
            if m and m.group("ext").lower() == "mdf2":
                out.append(line)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lib", default=r"E:/Data/Blender/REAssetLibrary/MHWILDS")
    ap.add_argument("--list", default=r"E:/Data/MOD工具/RE9/REE PAK/ree-pak-tools/filelist/MHWs_STM_Release_MOD.list")
    ap.add_argument("--asset-lib", default=os.path.join(CHECKOUTS, "RE-Asset-Library-main"))
    ap.add_argument("--fixer", default=os.path.join(CHECKOUTS, "MHWilds-Offline-Fixer"))
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()

    sys.path.insert(0, args.asset_lib)
    sys.path.insert(0, args.fixer)
    from modules.pak.re_pak_utils import PakCacheStream, loadGameInfo
    from _vendor.file_re_mdf import MDFFile
    from _vendor.pymmh3 import hashUTF8

    info = loadGameInfo(os.path.join(args.lib, f"GameInfo_{GAME}.json"))
    version = int(info["fileVersionDict"]["MDF2_VERSION"])
    with open(os.path.join(args.lib, f"ExtractInfo_{GAME}.json"), encoding="utf-8") as fh:
        extract = json.load(fh)

    paths = read_list(args.list)
    exemplars = collections.defaultdict(dict)   # key -> {signature: first material}
    counts = collections.defaultdict(collections.Counter)
    t0 = time.time()
    stream = PakCacheStream(args.lib, GAME)
    try:
        for path in paths:
            data = stream.retrieveFileData(path.replace("/", os.sep))
            if data is None:
                continue
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    mdf = MDFFile()
                    mdf.read(io.BytesIO(data), version)
            except Exception:
                continue
            for m in mdf.materialList:
                key = str(hashUTF8(m.mmtrPath.lower()))
                sig = (tuple((p.propName, p.padding, p.frontPadding) for p in m.propertyList),
                       tuple(sorted(t.textureType for t in m.textureList)))
                counts[key][sig] += 1
                exemplars[key].setdefault(sig, m)
    finally:
        stream.closeStreams()

    def record(m):
        return {
            "name": os.path.splitext(os.path.basename(m.mmtrPath))[0],
            "mmtr": m.mmtrPath,
            "shaderType": m.shaderType,
            "shaderLODNum": m.shaderLODNum,
            "bakeTextureArraySize": m.bakeTextureArraySize,
            "flags": m.flags.asInt32,
            "flagsB": m.flagsB.asInt32,
            "gpbfNames": [e.name for e in m.gpbfBufferNameList],
            "gpbfPaths": [e.name for e in m.gpbfBufferPathList],
            "hasMmtrsData": m.mmtrsData is not None,
            "properties": [{"n": p.propName, "p": p.padding, "f": p.frontPadding, "v": list(p.propValue)}
                           for p in m.propertyList],
            "textures": [{"t": t.textureType, "p": t.texturePath} for t in m.textureList],
        }

    layouts = {}
    multi = 0
    for key, c in counts.items():
        ranked = c.most_common()
        top = ranked[0][0]
        entry = record(exemplars[key][top])
        entry["count"] = ranked[0][1]
        if len(ranked) > 1:
            multi += 1
            entry["alts"] = [{"props": [list(p) for p in sig[0]], "textures": list(sig[1]), "count": n}
                             for sig, n in ranked[1:]]
        layouts[key] = entry

    snap = {"game": GAME, "mdf2Version": version, "exeCRC": extract.get("exeCRC"),
            "sourceList": os.path.basename(args.list), "bakedAt": time.strftime("%Y-%m-%d"),
            "template": "most common vanilla layout", "layouts": layouts}
    with gzip.open(args.out, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(snap, fh, separators=(",", ":"))
    print(f"{len(layouts)} shaders ({multi} with alternative vanilla layouts), "
          f"{sum(sum(c.values()) for c in counts.values())} materials, "
          f"{time.time() - t0:.0f}s -> {args.out} ({os.path.getsize(args.out) // 1024} KB)")


if __name__ == "__main__":
    main()
