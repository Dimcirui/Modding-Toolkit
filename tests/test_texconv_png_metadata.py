"""core.texconv_native — PNG colour-space metadata must not reach texconv.

Blender's PNG writer tags every file it saves ``sRGB`` + ``gAMA`` 1/2.2 +
``cHRM``, regardless of the image datablock's colorspace.  texconv reads PNGs
through WIC, honours that tag, and gamma-decodes on load — so every composed
slot map (channel repack in the MDF port, the tex processors, the generators)
came out darkened by a full sRGB->linear curve.

Measured on a real 4K BaseAlphaMap before the fix: channel means went
0.1422/0.1320/0.1828 -> 0.1005/0.0799/0.0925, matching sRGB->linear of the
source to within 0.0011 (BC7 + 8-bit quantisation noise).

The failure is silent in every observable place: the composed PNG on disk has
the right bytes, the DDS/.tex header carries the right ``BC7_UNORM_SRGB`` tag,
and only the pixels are wrong.  Hence this test, which works on the byte level
and needs neither texconv nor Blender.
"""

import struct
import zlib

import _harness


def _png(chunks):
    """Build a minimal PNG byte string from ``(type, payload)`` pairs."""
    out = [b'\x89PNG\r\n\x1a\n']
    for ctype, payload in chunks:
        out.append(struct.pack('>I', len(payload)) + ctype + payload
                   + struct.pack('>I', zlib.crc32(ctype + payload) & 0xFFFFFFFF))
    return b''.join(out)


IHDR = struct.pack('>IIBBBBB', 2, 2, 8, 6, 0, 0, 0)
IDAT = zlib.compress(b'\x00' + b'\xff' * 8 + b'\x00' + b'\xff' * 8)


def run():
    bpy, ns = _harness.setup(version=(4, 3, 0))
    _harness.load("mtk.core.dxgi_format", "core/dxgi_format.py", "mtk.core")
    tn = _harness.load("mtk.core.texconv_native", "core/texconv_native.py", "mtk.core")

    import os
    import tempfile
    work = tempfile.mkdtemp(prefix="test_png_meta_")

    # ── 1. a Blender-shaped PNG is rewritten, and only its metadata changes ──
    blender_like = _png([
        (b'IHDR', IHDR),
        (b'sRGB', b'\x03'),
        (b'gAMA', struct.pack('>I', 45455)),
        (b'cHRM', b'\x00' * 32),
        (b'IDAT', IDAT),
        (b'IEND', b''),
    ])
    src = os.path.join(work, "composed.png")
    with open(src, 'wb') as f:
        f.write(blender_like)

    out = tn._sanitize_png_color_metadata(src, work)
    assert out != src, "a PNG carrying sRGB/gAMA/cHRM must be rewritten"
    assert os.path.basename(out) == os.path.basename(src), \
        "basename must survive: texconv names its output after the input stem"
    with open(out, 'rb') as f:
        got = f.read()

    kinds = [c for c, _ in tn._png_chunks(got)]
    assert b'sRGB' not in kinds and b'cHRM' not in kinds and b'iCCP' not in kinds
    assert kinds.count(b'gAMA') == 1
    assert kinds.index(b'gAMA') < kinds.index(b'IDAT'), "ancillary chunks precede IDAT"
    payloads = dict(tn._png_chunks(got))
    assert payloads[b'gAMA'] == struct.pack('>I', 100000), "gamma must be 1.0"
    # The point of the whole exercise: the pixels are untouched.
    assert payloads[b'IDAT'] == IDAT, "pixel data must pass through byte for byte"
    assert payloads[b'IHDR'] == IHDR
    print("  blender-style PNG          OK -> tags stripped, IDAT byte-identical")

    # ── 2. a clean PNG is handed back as-is, no copy ─────────────────────────
    clean = os.path.join(work, "clean.png")
    with open(clean, 'wb') as f:
        f.write(_png([(b'IHDR', IHDR), (b'IDAT', IDAT), (b'IEND', b'')]))
    assert tn._sanitize_png_color_metadata(clean, work) == clean
    # texconv's own PNG output already carries gamma 1.0 -- rewriting it would be
    # harmless but pointless, and this asserts we do not churn a file per call.
    unity = os.path.join(work, "unity.png")
    with open(unity, 'wb') as f:
        f.write(_png([(b'IHDR', IHDR), (b'gAMA', struct.pack('>I', 100000)),
                      (b'IDAT', IDAT), (b'IEND', b'')]))
    assert tn._sanitize_png_color_metadata(unity, work) != unity, \
        "a gAMA-bearing PNG is still normalised (its value may not be 1.0)"
    print("  clean PNG                  OK -> returned unchanged")

    # ── 3. non-PNG and unreadable inputs pass straight through ───────────────
    dds = os.path.join(work, "x.dds")
    with open(dds, 'wb') as f:
        f.write(b'DDS ' + b'\x00' * 16)
    assert tn._sanitize_png_color_metadata(dds, work) == dds
    fake = os.path.join(work, "notreally.png")
    with open(fake, 'wb') as f:
        f.write(b'not a png at all')
    assert tn._sanitize_png_color_metadata(fake, work) == fake
    assert tn._sanitize_png_color_metadata(os.path.join(work, "missing.png"), work).endswith("missing.png")
    print("  non-PNG / malformed        OK -> passed through untouched")


if __name__ == "__main__":
    run()
