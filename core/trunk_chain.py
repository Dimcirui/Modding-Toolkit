"""Torso by position along the chain, not by slot name (phase 5 step 6a).

The spec slots ``spine_01`` .. ``spine_03`` and ``neck`` do not name the same
vertebra in every game: MHWS / Onimusha's ``spine_01`` is Spine_0, RE4 / RE9's is
Spine_1.  Renaming a non-REE source's spine slot by slot therefore put the same
model's first spine bone on Spine_0 in one game and Spine_1 in the other, and left
the vertebra in between with no weights at all.  Which target vertebra a weight
belongs to depends on where it sits on the torso, so that is what decides.

Each side's spine runs from its first spine joint to its first neck joint, its neck
from there to the head; both are normalised to 0..1 by cumulative length.  Every
vertex a source torso bone weights is projected onto that bone's chain, and its
weight goes to the target bone whose segment centre is nearest that position,
split linearly between the two when it falls between two centres.  Going by
vertex rather than by bone matters when one source bone covers two target bones
(an MMD neck onto Neck_0 + Neck_1): the lower half of its region follows the lower
bone instead of both halves following the average.  Spine and neck are matched
separately so a long source neck cannot pull the upper spine's weights into the
target's neck.

The slot names keep one job: telling which source bones form the torso.

No Blender import: plain lists in, plain lists out, so it runs offline.
"""

import math

#: source slots that make up the torso, in chain order
SPINE_SLOTS = ("spine_01", "spine_02", "spine_03")
NECK_SLOTS = ("neck",)

#: fractions below this are dropped and the rest renormalised
MIN_FRACTION = 1e-3


def _dist(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def centres(points):
    """Normalised centre of each segment of the polyline *points* (n + 1 joints ->
    n values in 0..1), or None when the chain has no length."""
    lengths = [_dist(points[i], points[i + 1]) for i in range(len(points) - 1)]
    total = sum(lengths)
    if not lengths or total <= 0.0:
        return None
    out, run = [], 0.0
    for seg in lengths:
        out.append((run + seg / 2.0) / total)
        run += seg
    return out


def _rows_at(t, d):
    """``[(target index, fraction), ...]`` for chain position *t* against the
    target segment centres *d*."""
    if t <= d[0]:
        return [(0, 1.0)]
    if t >= d[-1]:
        return [(len(d) - 1, 1.0)]
    j = max(i for i in range(len(d) - 1) if d[i] <= t)
    f = (t - d[j]) / (d[j + 1] - d[j])
    rows = [(j, w) for j, w in ((j, 1.0 - f), (j + 1, f)) if w >= MIN_FRACTION]
    total = sum(w for _j, w in rows)
    return [(j, w / total) for j, w in rows]


def chain_position(points, p):
    """Where *p* projects onto the polyline *points*, as normalised arc length
    (0..1): the nearest point on any segment."""
    lengths = [_dist(points[i], points[i + 1]) for i in range(len(points) - 1)]
    total = sum(lengths)
    best, best_t, run = None, 0.0, 0.0
    for i, seg in enumerate(lengths):
        a, b = points[i], points[i + 1]
        if seg > 0.0:
            u = sum((p[k] - a[k]) * (b[k] - a[k]) for k in range(3)) / (seg * seg)
            u = min(1.0, max(0.0, u))
        else:
            u = 0.0
        q = [a[k] + (b[k] - a[k]) * u for k in range(3)]
        d = _dist(p, q)
        if best is None or d < best:
            best, best_t = d, (run + seg * u) / total
        run += seg
    return best_t


class Chain:
    """One sub-chain (spine or neck): the source polyline and the target bones."""

    def __init__(self, src_points, dst_names, dst_points):
        self.src_points = list(src_points)
        self.names = list(dst_names)
        self.centres = centres(dst_points)

    def rows_at(self, p):
        """``[(target bone, fraction), ...]`` for a vertex at *p* (source rig space)."""
        t = chain_position(self.src_points, p)
        return [(self.names[j], w) for j, w in _rows_at(t, self.centres)]

    def rows_at_t(self, t):
        return [(self.names[j], w) for j, w in _rows_at(t, self.centres)]

    def targets_between(self, t0, t1):
        """The target bones a source segment from *t0* to *t1* reaches, in order."""
        idx = {j for t in (t0, t1) for j, _w in _rows_at(t, self.centres)}
        idx |= {j for j, c in enumerate(self.centres) if t0 <= c <= t1}
        return [self.names[j] for j in sorted(idx)]


def split(src_points, dst_points):
    """For each source segment, ``[(target index, fraction), ...]`` summing to 1,
    taken at the segment's centre.  None when either chain has no length."""
    s, d = centres(src_points), centres(dst_points)
    if s is None or d is None:
        return None
    return [_rows_at(c, d) for c in s]


def target_chain(code, head_bone):
    """*code*'s torso for :func:`plan`, from its spec: the structure file's spine
    and neck chains as :func:`skeleton_build.build_skeleton` places them with the
    generic proportions.  That is where the generated skeleton puts them (a chain
    with the generic joint count is anchored joint by joint), so two games whose
    torsos are the same bones get the same split.  None when the spec lacks
    either chain or the head."""
    from . import skeleton_build, skeleton_spec

    chains = skeleton_spec.structure(code).get("chains", {})
    if not chains.get("spine") or not chains.get("neck"):
        return None
    try:
        built = skeleton_build.build_skeleton(code)
    except (ValueError, KeyError):
        return None
    heads = {b.name: tuple(b.head) for b in built.bones}
    out = {"head": heads.get(head_bone)}
    for key in ("spine", "neck"):
        out[key] = [(b, heads.get(b)) for b in chains[key]]
        if any(h is None for _b, h in out[key]):
            return None
    return out if out["head"] is not None else None


def plan(src, dst):
    """``[(source bone, Chain, (t0, t1)), ...]`` for the torso: each source torso
    bone, the sub-chain its vertices are split along, and its segment's span on
    that chain (for reporting which target bones it reaches).

    *src* / *dst*: ``{"spine": [(bone, head), ...], "neck": [(bone, head), ...],
    "head": head}``.  None when either side lacks a piece (no spine, no neck, no
    head) -- the caller keeps the slot-by-slot rule then."""
    for side in (src, dst):
        if not side.get("spine") or not side.get("neck") or side.get("head") is None:
            return None
    out = []
    for key, end in (("spine", lambda s: s["neck"][0][1]), ("neck", lambda s: s["head"])):
        sp = [h for _b, h in src[key]] + [end(src)]
        dp = [h for _b, h in dst[key]] + [end(dst)]
        sc = centres(sp)
        if sc is None or centres(dp) is None:
            return None
        chain = Chain(sp, [b for b, _h in dst[key]], dp)
        ends = [0.0]
        for i in range(len(sc)):
            ends.append(2 * sc[i] - ends[-1])
        out += [(src[key][i][0], chain, (ends[i], ends[i + 1])) for i in range(len(src[key]))]
    return out
