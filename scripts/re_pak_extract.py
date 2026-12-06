"""
Dev-only (scripts/ is not in release zips): extract a filtered subset of a RE Engine game's
paks, newest patch winning, using RE-Asset-Library's own pak reader.

Why not RE-Asset-Library's extractPakMP: it queues every pak's entries and hands
them to a process pool, so when a file exists in both the base pak and a patch,
which copy lands on disk last is up to scheduling. This walks paks newest-first
and takes the first hit per path, so the result is deterministic and current.

Usage:
    python scripts/re_pak_extract.py <game dir> <*_STM.list> <path regex> <out dir>
e.g.
    python scripts/re_pak_extract.py "E:/Program/Steam/steamapps/common/MonsterHunterWilds" \
        ".../lists/MHWS_STM.list" "\\.mdf2\\.\\d+$" "E:/Data/MHWS/Asset_Extract/MDF2_SURVEY"
"""
import os
import re
import sys
import zlib

RAL = os.environ.get("RE_ASSET_LIBRARY", os.path.join(
    os.environ.get("APPDATA", ""), "Blender Foundation", "Blender", "5.1",
    "scripts", "addons", "RE-Asset-Library-main"))
sys.path.insert(0, RAL)

import zstandard as zstd                                          # noqa: E402
from modules.pak import re_pak_utils as pu                        # noqa: E402
from modules.pak.file_re_pak import ReadPakTOC                    # noqa: E402
from modules.encryption.re_pak_encryption import decryptResource  # noqa: E402


def main(game_dir, list_path, pattern, out_dir):
    rx = re.compile(pattern, re.IGNORECASE)
    wanted = {}
    hasher = pu.FastMMH3()
    with open(list_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            p = line.strip()
            if p and not p.startswith("#") and rx.search(p):
                wanted[pu.pathToPakHashFast(hasher, p)] = p
    print(f"{len(wanted)} listed paths match {pattern!r}")

    paks = pu.scanForPakFiles(game_dir)[::-1]          # newest first
    print(f"{len(paks)} paks (newest first)")
    dctx = zstd.ZstdDecompressor()
    done, stats = set(), {}
    for pak in paks:
        hits = [(h, e) for e in ReadPakTOC(pak)
                for h in [pu.concatInt(e.hashNameLower, e.hashNameUpper)]
                if h in wanted and h not in done]
        if not hits:
            continue
        with open(pak, "rb") as s:
            for h, e in hits:
                s.seek(e.offset)
                data = s.read(e.compressedSize or e.decompressedSize)
                if e.encryptionType > 0:
                    data = decryptResource(data)
                if e.compressionType == pu.CompressionTypes.COMPRESSION_TYPE_DEFLATE:
                    data = zlib.decompress(data, wbits=-zlib.MAX_WBITS)
                elif e.compressionType == pu.CompressionTypes.COMPRESSION_TYPE_ZSTD:
                    data = dctx.decompress(data, max_output_size=max(e.decompressedSize, 1))
                out = os.path.join(out_dir, wanted[h])
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with open(out, "wb") as o:
                    o.write(data)
                done.add(h)
        stats[os.path.basename(pak)] = len(hits)
        print(f"  {os.path.basename(pak)}: {len(hits)}")
    print(f"extracted {len(done)}/{len(wanted)}; not in any pak: {len(wanted) - len(done)}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
