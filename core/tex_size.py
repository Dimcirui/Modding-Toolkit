"""Texture sizes the games accept.

Every side a power of two and at least MIN_SIDE (8) px; the mip chain stops
at the level whose shorter side is 8 px.  MH Wilds rejects sides that are not
a power of two, and a side under 8 crashes it or breaks quest loading.  The
mip rule is texconv_native.mip_level_count.

No bpy: used by the converters, the generator, the export check and tests.
"""

#: Smallest side a texture may have.
MIN_SIDE = 8


def is_power_of_two(v):
    v = int(v)
    return v > 0 and (v & (v - 1)) == 0


def snap_to_power_of_two(v, tolerance=0.15):
    """A legal side for a source side of *v* px: the nearest power of two when
    it is within *tolerance*, otherwise the next one up, and never under
    MIN_SIDE.

    Snapping down only costs a little detail when the source was already close;
    anything further away is rounded up so no conversion throws pixels away to
    hit a target.
    """
    v = int(v)
    if v <= MIN_SIDE:
        return MIN_SIDE
    lo = 1 << (v.bit_length() - 1)
    hi = lo if lo == v else lo << 1
    for candidate in (lo, hi):
        if abs(v - candidate) / float(v) <= tolerance:
            return max(candidate, MIN_SIDE)
    return hi


def is_legal_size(w, h):
    return all(is_power_of_two(v) and int(v) >= MIN_SIDE for v in (w, h))


def legal_size(w, h):
    """(width, height) snapped to the nearest legal size."""
    return snap_to_power_of_two(w), snap_to_power_of_two(h)


def vanilla_mip_count(w, h):
    """Mips in a vanilla chain of a (w, h) texture: down to the level whose
    shorter side is 8 px; a texture whose shorter side is under 8 has one."""
    side, n = min(int(w), int(h)), 1
    while side > MIN_SIDE:
        side //= 2
        n += 1
    return n
