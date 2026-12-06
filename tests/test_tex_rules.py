"""NRRO hemi-octahedral packing (core/re_normal_pack.py) and the texture size
rules (core/tex_size.py) -- both bpy-free.

The decode is the game's own (mmtr-skill 01 §1):
    u = 2G-1, v = 2A-1, p = sign(u)u^2, q = sign(v)v^2,
    x = (p+q)/2, y = (p-q)/2, z = 1-|x|-|y|, normalize.
"""

import math

import numpy as np

import _harness


def game_decode(G, A):
    u, v = 2 * G - 1, 2 * A - 1
    p, q = np.sign(u) * u * u, np.sign(v) * v * v
    x, y = (p + q) / 2, (p - q) / 2
    z = 1 - np.abs(x) - np.abs(y)
    n = np.sqrt(x * x + y * y + z * z)
    return x / n, y / n, z / n


def run():
    rnp = _harness.load_standalone("re_normal_pack", "core/re_normal_pack.py")
    ts = _harness.load_standalone("tex_size", "core/tex_size.py")

    # ── encoder is the inverse of the game's decoder: tilt preserved ─────────
    worst = 0.0
    for deg in (0, 5, 15, 30, 45, 60, 80, 89):
        for az in range(0, 360, 15):
            t, a = math.radians(deg), math.radians(az)
            x, y = math.sin(t) * math.cos(a), math.sin(t) * math.sin(a)   # DirectX plain
            G, A = rnp.encode_normal_ga(np.array(y * .5 + .5), np.array(x * .5 + .5))
            gx, gy, gz = game_decode(G.astype(np.float64), A.astype(np.float64))
            worst = max(worst, abs(math.degrees(math.acos(min(1.0, float(gz)))) - deg))
            # the slot's Y is the plain map's Y negated (DirectX in, OpenGL-like slot)
            assert abs(float(gx) - x) < 1e-5 and abs(float(-gy) - y) < 1e-5, (deg, az)
    assert worst < 1e-3, worst
    print(f"  encode -> game decode        OK -> tilt kept to {worst:.1e} deg (old encoder: 15->12.6, 80->66.4)")

    # the old rotation-only encoder, for the record of what was wrong
    def old_encode(g, a):
        x, y = a * 2 - 1, g * 2 - 1
        c = math.cos(math.radians(45))
        nx, ny = x * c - y * c, x * c + y * c
        f = lambda v: np.sign(v) * np.sqrt(np.abs(v))
        return (f(nx) + 1) / 2, (f(ny) + 1) / 2
    for deg, want in ((15, 12.6), (80, 66.4)):
        t = math.radians(deg)
        G, A = old_encode(np.array(.5), np.array(math.sin(t) * .5 + .5))
        assert abs(math.degrees(math.acos(float(game_decode(G, A)[2]))) - want) < 0.1
    print("  old encoder reproduced       OK -> 15->12.6, 80->66.4 under the game decode")

    # ── decode: unit length, z >= 0, round trip through 8 bits ───────────────
    rng = np.random.default_rng(1)
    G = rng.random((64, 64)).astype(np.float32)
    A = rng.random((64, 64)).astype(np.float32)
    x, y, z = rnp.decode_normal_xyz(G, A)
    assert np.allclose(x * x + y * y + z * z, 1.0, atol=1e-6) and (z >= 0).all()
    # corners of the square (p, q = +-1) are horizontal normals -- reachable only
    # by the L1 encoding, and they are in vanilla (2% of pixels, p^2+q^2 up to 2)
    cx, cy, cz = rnp.decode_normal_xyz(np.array(1.0), np.array(1.0))
    assert abs(float(cz)) < 1e-9 and abs(float(cx) - 1.0) < 1e-9
    G2, A2 = rnp.encode_normal_ga(y * .5 + .5, x * .5 + .5)
    assert np.abs(G2 - G).max() < 1e-4 and np.abs(A2 - A).max() < 1e-4
    q = lambda v: np.round(v * 255) / 255
    G8, A8 = rnp.encode_normal_ga(q(y * .5 + .5), q(x * .5 + .5))
    x2, y2, z2 = rnp.decode_normal_xyz(q(G8), q(A8))
    ang = np.degrees(np.arccos(np.clip(x * x2 + y * y2 + z * z2, -1, 1)))
    assert ang.mean() < 0.5, ang.mean()
    dx, dy = rnp.decode_normal_ga(G, A)
    assert np.allclose(dx, x) and np.allclose(dy, y)
    print(f"  decode / round trip          OK -> unit, z>=0, exact in float, {ang.mean():.2f} deg mean at 8 bits")

    # ── sizes ────────────────────────────────────────────────────────────────
    snap = ts.snap_to_power_of_two
    assert snap(1) == 8 and snap(4) == 8 and snap(8) == 8 and snap(0) == 8
    assert snap(1000) == 1024 and snap(1100) == 1024 and snap(1300) == 2048
    assert snap(2048) == 2048 and snap(9) == 8 and snap(11) == 16
    assert ts.legal_size(128, 1) == (128, 8)
    assert ts.is_legal_size(8, 2048) and not ts.is_legal_size(4, 4) and not ts.is_legal_size(1000, 1024)
    print("  size snap                    OK -> powers of two, never under 8")

    # vanilla: 64x64 -> 4, 128x256 -> 5, 2048 -> 9, under 8 -> 1
    vm = ts.vanilla_mip_count
    assert (vm(64, 64), vm(128, 256), vm(2048, 2048), vm(4, 4), vm(128, 1), vm(8, 8)) == (4, 5, 9, 1, 1, 1)
    for w in (8, 16, 64, 512, 4096):
        for h in (8, 32, 1024):
            assert vm(w, h) == int(math.log2(min(w, h))) - 2
    print("  mip count                    OK -> floor(log2(short side)) - 2")


if __name__ == "__main__":
    run()
