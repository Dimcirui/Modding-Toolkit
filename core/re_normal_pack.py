"""Hemi-octahedral normal packing for RE Engine's 3-in-1 normal slots.

NormalRoughnessOcclusionMap / NormalRoughnessCavityMap / NormalRoughness-
TranslucentMap pack roughness in R and a third quantity (AO, cavity,
translucency) in B, so the normal has to fit in G and A.  The game's shader
decodes that pair as

    u = 2G - 1,  v = 2A - 1
    p = sign(u) * u^2,  q = sign(v) * v^2
    X = (p + q) / 2,  Y = (p - q) / 2,  Z = 1 - |X| - |Y|
    n = normalize(X, Y, Z)

i.e. an octahedral (L1-normalised) encoding rotated 45 degrees, stored
sign-sqrt.  ``encode_normal_ga`` is the exact inverse of that.

An earlier version copied RE Mesh Editor's packer (45-degree rotation and
sign-sqrt, no L1 normalisation).  Decoded by the formula above, its output
comes back flatter than the source: 15 degrees read as 12.6, 80 as 66.4.
Vanilla MHWS NRRO shows the encoding is the L1 one: about 2% of pixels have
p^2 + q^2 > 1 (up to 2.0), which the rotation-only scheme cannot produce.

Sign convention.  The plain normal maps this addon reads and writes are
DirectX (+Y down); the packed slot's Y is the opposite sign, so a plain map's
Y is negated on the way in and out.  That matches RE Mesh Editor's preview
(it decodes the slot straight into Blender's OpenGL convention) and the
convention the previous encoder used, so already-encoded textures keep their
orientation.

Only concerns the G/A pair; R and B pass through as a plain per-channel copy.
"""

import numpy as np


def _signed_sqrt(v):
    return np.sign(v) * np.sqrt(np.abs(v))


def encode_normal_ga(green, alpha):
    """Plain tangent-space normal (G = Y, A = X, both 0..1, DirectX) -> the
    packed G/A pair of a 3-in-1 slot, both 0..1.  Inverse of decode_normal_ga.

    The caller routes the source normal map's G into ``green`` and its R into
    ``alpha`` (that is what the slot's channel map does).  Z is rebuilt from X/Y,
    so a source whose X/Y run past the unit circle is treated as horizontal.
    """
    x = np.asarray(alpha, dtype=np.float64) * 2.0 - 1.0
    y = -(np.asarray(green, dtype=np.float64) * 2.0 - 1.0)   # DirectX -> slot
    z = np.sqrt(np.clip(1.0 - x * x - y * y, 0.0, None))
    s = np.abs(x) + np.abs(y) + z
    s = np.where(s > 0.0, s, 1.0)
    ox, oy = x / s, y / s
    p, q = ox + oy, ox - oy
    new_green = np.clip((_signed_sqrt(p) + 1.0) * 0.5, 0.0, 1.0)
    new_alpha = np.clip((_signed_sqrt(q) + 1.0) * 0.5, 0.0, 1.0)
    return new_green.astype(np.float32), new_alpha.astype(np.float32)


def decode_normal_xyz(green, alpha):
    """The packed G/A pair (0..1) -> unit normal (x, y, z) as the game reads it,
    with y in the DirectX convention of a plain normal map.  z >= 0."""
    u = np.asarray(green, dtype=np.float64) * 2.0 - 1.0
    v = np.asarray(alpha, dtype=np.float64) * 2.0 - 1.0
    p, q = np.sign(u) * u * u, np.sign(v) * v * v
    x, y = (p + q) * 0.5, (p - q) * 0.5
    z = np.clip(1.0 - np.abs(x) - np.abs(y), 0.0, None)
    n = np.sqrt(x * x + y * y + z * z)
    n = np.where(n > 0.0, n, 1.0)
    return x / n, -y / n, z / n


def decode_normal_ga(green, alpha):
    """The packed G/A pair (0..1) -> plain tangent-space X/Y in -1..1
    (DirectX).  Inverse of encode_normal_ga.  The result is already a unit
    vector's X/Y, so the caller's usual sqrt(1 - x^2 - y^2) gives its Z."""
    x, y, _z = decode_normal_xyz(green, alpha)
    return x, y
