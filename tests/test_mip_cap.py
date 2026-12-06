"""core.texconv_native — mip chains stop at a short side of 8, not 1x1.

Vanilla MHWilds / Onimusha .tex end at 8 on the short side (8x8, 8x16, 16x8);
the 1-4 px levels of a full chain crash some games.  The cap is passed to
texconv as -m N, so N comes from the source header: this checks the count rule
and the header readers it depends on, neither of which needs texconv.
"""

import os
import struct
import tempfile
import zlib

import _harness


def run():
    _harness.setup(version=(4, 3, 0))
    _harness.load("mtk.core.dxgi_format", "core/dxgi_format.py", "mtk.core")
    tn = _harness.load("mtk.core.texconv_native", "core/texconv_native.py", "mtk.core")

    # ── 1. level count: vanilla shapes ──
    cases = {
        (2048, 2048): 9,    # ... 16, 8
        (4096, 4096): 10,
        (128, 64): 4,       # 128x64 64x32 32x16 16x8
        (64, 512): 4,       # ends 8x64
        (1024, 2048): 8,    # ends 8x16
        (8, 8): 1,
        (8, 16): 1,
        (4, 4): 1,
        (16, 16): 2,
    }
    for (w, h), want in cases.items():
        got = tn.mip_level_count(w, h)
        assert got == want, f"{w}x{h}: {got} levels, want {want}"

    work = tempfile.mkdtemp(prefix="test_mip_cap_")

    # ── 2. header readers ──
    png = os.path.join(work, "a.png")
    ihdr = struct.pack('>IIBBBBB', 300, 200, 8, 6, 0, 0, 0)
    with open(png, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + struct.pack('>I', 13) + b'IHDR' + ihdr
                + struct.pack('>I', zlib.crc32(b'IHDR' + ihdr) & 0xFFFFFFFF))
    assert tn._read_image_size(png) == (300, 200)

    tga = os.path.join(work, "a.tga")
    with open(tga, 'wb') as f:
        f.write(struct.pack('<BBB5s2H2HBB', 0, 0, 2, b'\0' * 5, 0, 0, 512, 64, 32, 8))
    assert tn._read_image_size(tga) == (512, 64)

    dds = os.path.join(work, "a.dds")
    with open(dds, 'wb') as f:
        f.write(b'DDS ' + struct.pack('<5I', 124, 0, 32, 128, 0))  # height 32, width 128
    assert tn._read_image_size(dds) == (128, 32)

    jpg = os.path.join(work, "a.jpg")
    with open(jpg, 'wb') as f:
        f.write(b'\xff\xd8\xff\xe0' + b'\0' * 20)
    assert tn._read_image_size(jpg) is None   # unknown -> texconv's own full chain

    print("test_mip_cap: OK")


if __name__ == "__main__":
    run()
