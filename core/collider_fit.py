"""Fit a CLSP's colliders to the skin (chain-skill 04, "按蒙皮拟合碰撞体").

Every collider keeps its bones and its slot bit; only where it sits and how
thick it is change.  Starting from the colliders already there -- the bundled
full body CLSP, or the user's own -- is what makes this generic: each skin
point goes to the collider nearest to it, so a collider that exists gets the
body around it, whatever the clsp's layout.

The rules, all from chain-skill 04:

* skin points are vertices weighted to base bones; a vertex whose chain-bone
  weights sum to 0.3 or more (sleeves, coats, ribbons) is left out, and so are
  the meshes the user unticks (loose outer layers);
* a collider between two bones is fitted along its segment: five slices, the
  slice centroids regressed to a straight axis, the radius the 99th percentile
  of the slices' distances to it plus 5 mm;
* thigh, shin, foot, upper arm and forearm become tapered capsules: one
  straight line covers every slice's 99th percentile, its two ends are the
  radii.  The thigh starts at 12 % of its segment (the hip capsule covers the
  hip, and a start at the joint pushes the radius out to ~0.13);
* a collider on one bone keeps its axis direction and is re-centred on its
  points;
* a left / right pair takes the smaller radius on both sides.

Where this departs from the skill, after fitting a ported body by hand:

* the torso layers take their skin by height band, and their radius is half
  the front-to-back thickness -- the skill counts half the layer's height too,
  which made each layer a sphere wider than the chest;
* a limb's axis is regressed on its own weighted skin, not on the points it
  wins from its neighbours (the hip takes the thigh's inner top);
* the shoulder, neck and hand run along their bones; the neck and the
  shoulders take their narrowest slice (the flare between them is neither's)
  and only skin above the neck's head;
* the head is a vertical capsule on the head bone, fitted to the face mesh
  only, its radius the skin's nearest approach per sector rather than a
  percentile of every point (the mouth's inside shrank it to 1.7 cm).

The pure functions take numpy arrays and know nothing of Blender; the scene
side is at the bottom.
"""

import re

import numpy as np

#: Added to every radius (chain-skill 04: 99th percentile + 5 mm).
MARGIN = 0.005
PERCENTILE = 99.0
SLICES = 5
#: Where the thigh capsule starts along Thigh -> Knee.
THIGH_START = 0.12
#: A vertex with at least this much chain-bone weight is cloth, not skin.
CHAIN_WEIGHT_MAX = 0.3
#: A mesh whose chain-dominated vertices exceed this share is ticked off by
#: default (cloth, hair).  A body with breast jiggle bones stays ticked.
MESH_CHAIN_SHARE = 0.2
#: Fewer points than this and a collider is left as it was.
MIN_POINTS = 12
#: A point further than this outside every collider is not skin of any of them.
MAX_GAP = 0.15
MIN_RADIUS = 0.01
#: How far past its ends (as a share of its length) a two-bone collider claims points.
SEGMENT_SLACK = 0.05
#: The head capsule's radius: this percentile of the outward-facing face skin.
INSCRIBED_PERCENTILE = 2.0
#: Head skin starts this far past the head bone's head (below it is neck).
HEAD_BASE_GAP = 0.02

#: (start bone, end bone) patterns fitted as tapered capsules; ``{s}`` is L or R.
TAPERED_PAIRS = (
    ("{s}_Thigh", "{s}_Knee"),
    ("{s}_Shin", "{s}_Foot"),
    ("{s}_Foot", "{s}_Toe"),
    ("{s}_UpperArm", "{s}_Forearm"),
    ("{s}_Forearm", "{s}_Hand"),
)

_SIDE = re.compile(r"(^|_)([LR])(_|$)")


#: Words in a mesh name that mark a loose outer layer, unticked by default
#: (chain-skill 04: shoes, loose sleeves, coats and hoods make the colliders
#: push the chains and cloth away from the body).  Lower-cased substrings.
OUTER_LAYER_WORDS = ("shoe", "boot", "sleeve", "coat", "jacket", "cape", "cloak", "hood",
                     "skirt", "hair", "靴", "鞋", "袖", "外套", "披风", "斗篷", "兜帽",
                     "裙", "发", "髪")


def default_ticked(name, chain_share):
    """Whether a mesh starts ticked in the Fit Colliders dialog."""
    low = name.lower()
    return chain_share < MESH_CHAIN_SHARE and not any(w in low for w in OUTER_LAYER_WORDS)


def is_template(bone, template):
    """Whether rig bone *bone* is the full body template's *template* under any
    game's name (_BODY_NAMES): RE4's thigh collider runs L_Thigh -> L_Shin, the
    Wilds one L_Thigh -> L_Knee."""
    return bone in _BODY_NAMES.get(template, (template,))


def is_tapered_pair(start, end):
    for s in ("L", "R"):
        for a, b in TAPERED_PAIRS:
            if is_template(start, a.format(s=s)) and is_template(end, b.format(s=s)):
                return True
    return False


#: Along UpperArm -> Forearm, the slices before this share do not set the
#: radius: they are the deltoid and the armpit, which the shoulder capsule and
#: the chest cover.  Counted, the arm's root swelled to 0.09 round an arm 0.04
#: thick.
UPPERARM_RADIUS_FROM = 0.2


def radius_fraction(start, end):
    """From where along the segment the slices set the radius."""
    for s in ("L", "R"):
        if is_template(start, f"{s}_UpperArm") and is_template(end, f"{s}_Forearm"):
            return UPPERARM_RADIUS_FROM
    return 0.0


def start_fraction(start, end):
    """Where along the segment the capsule starts (the thigh's 12 %)."""
    for s in ("L", "R"):
        if is_template(start, f"{s}_Thigh") and is_template(end, f"{s}_Knee"):
            return THIGH_START
    return 0.0


#: (start bone, end bone) template pairs whose axis is the bone segment itself:
#: the shoulder, the neck and the hand.  Regressed, the short shoulder segment
#: takes the neck's centroids and climbs to the chin; chain-skill 04 runs the
#: hand along Hand -> MiddleF1.
ANCHORED_PAIRS = (
    ("Neck_0", "{s}_UpperArm"),
    ("Neck_0", "Head"),
    ("{s}_Hand", "{s}_MiddleF1"),
)


def is_anchored_pair(start, end):
    for s in ("L", "R"):
        for a, b in ANCHORED_PAIRS:
            if is_template(start, a.format(s=s)) and is_template(end, b.format(s=s)):
                return True
    return False


#: The torso's one-bone colliders, bottom to top (chain-skill 04: horizontal
#: capsules layered by height).
TORSO = ("Hip_HJ_00", "Spine_0", "Spine_1", "Spine_2")


def torso_bands(colliders, height, neck_height):
    """``{index: (lo, hi)}``: the height band each torso collider takes skin from.

    Each layer runs from its own bone's head up to the next layer's, the top
    one to the neck's head and the hip down without limit.  Left to the
    nearest-shape assignment alone, a layer drifts: the chest capsule grew
    into the neck and head (r 0.19 at chin height on a ported RE4 body).
    *height(bone)* gives a bone head's height on the body's up axis.
    """
    layers = []
    for i, c in enumerate(colliders):
        if c["start_bone"] != c["end_bone"]:
            continue
        k = next((k for k, t in enumerate(TORSO) if is_template(c["start_bone"], t)), None)
        if k is not None:
            layers.append((k, i, height(c["start_bone"])))
    order = sorted({(k, h) for k, _i, h in layers})
    bands = {}
    for k, i, h in layers:
        later = [hh for kk, hh in order if kk > k]
        hi = later[0] if later else (np.inf if neck_height is None else neck_height)
        lo = -np.inf if k == order[0][0] else h
        bands[i] = (lo, max(hi, lo))
    return bands


def mirror_name(name):
    """``L_x`` <-> ``R_x`` (any ``_L_`` / ``_R`` token); None when unsided."""
    m = _SIDE.search(name)
    if not m:
        return None
    other = "R" if m.group(2) == "L" else "L"
    return name[:m.start(2)] + other + name[m.end(2):]


# ── geometry ────────────────────────────────────────────────────────────────

def _unit(v):
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else None


def segment_distance(points, a, b):
    """Distance of each point to segment a-b, and the clamped parameter t."""
    d = b - a
    dd = float(d @ d)
    if dd < 1e-18:
        return np.linalg.norm(points - a, axis=1), np.zeros(len(points))
    t = np.clip((points - a) @ d / dd, 0.0, 1.0)
    return np.linalg.norm(points - (a + t[:, None] * d), axis=1), t


def surface_distance(points, shape, strict=False):
    """Signed distance of each point outside *shape* (negative inside).

    *shape* is ``(start, end, r_start, r_end)`` in world space; a sphere is a
    capsule with start == end.  The radius varies linearly along a tapered one.
    *strict*: a point that projects off the segment (past SEGMENT_SLACK) is at
    infinity -- a two-bone collider owns its segment, not what lies round its
    ends (the neck is not the shoulder capsule's, though it starts at Neck_0).
    """
    a, b, ra, rb = shape
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    dist, t = segment_distance(points, a, b)
    out = dist - (ra + (rb - ra) * t)
    if strict:
        d = b - a
        dd = float(d @ d)
        if dd > 1e-18:
            raw = (points - a) @ d / dd
            out = np.where((raw < -SEGMENT_SLACK) | (raw > 1 + SEGMENT_SLACK), np.inf, out)
    return out


def assign(points, shapes, strict=None, eligible=None):
    """Index of the nearest shape for each point, -1 when none is within MAX_GAP.

    *strict* is a parallel list of flags (see surface_distance); *eligible*, a
    points x shapes bool matrix (see eligibility), the shapes each point may go to."""
    if not shapes:
        return np.full(len(points), -1)
    strict = strict or [False] * len(shapes)
    d = np.stack([surface_distance(points, s, k) for s, k in zip(shapes, strict)], axis=1)
    if eligible is not None:
        d = np.where(eligible, d, np.inf)
    idx = np.argmin(d, axis=1)
    idx[d[np.arange(len(points)), idx] > MAX_GAP] = -1
    return idx


def eligibility(dominant, parent_of, colliders):
    """points x colliders bool matrix: which colliders each skin point may go to.

    A point's *dominant* bone (its largest base weight) is walked up to the
    nearest bone some collider starts or ends on.  When one collider starts on
    it (or sits on it alone), those that only end on it are ruled out: the
    chin, weighted to Head, is the head capsule's and not the neck's, which
    ends at Head; the top of the foot is the foot capsule's, not the shin's.
    Everything else is left to geometry: a ported body often has no neck or
    shoulder weights at all (Head and Spine_2 carry them), so weights alone
    cannot hand those colliders their skin.
    """
    starts, ends = {}, {}
    for i, c in enumerate(colliders):
        starts.setdefault(c["start_bone"], set()).add(i)
        if c["end_bone"] != c["start_bone"]:
            ends.setdefault(c["end_bone"], set()).add(i)
    n = len(colliders)
    rows = {}
    for name in set(dominant):
        x = name
        while x is not None and x not in starts and x not in ends:
            x = parent_of.get(x)
        row = np.ones(n, dtype=bool)
        if x in starts:
            for i in ends.get(x, ()):
                if i not in starts[x]:
                    row[i] = False
        rows[name] = row
    if not len(dominant):
        return np.ones((0, n), dtype=bool)
    return np.stack([rows[name] for name in dominant])


def _slice_stats(t, dist, lo, hi):
    """(slice centre t, 99th percentile distance) for each non-empty slice."""
    edges = np.linspace(lo, hi, SLICES + 1)
    out = []
    for i in range(SLICES):
        last = i == SLICES - 1
        sel = (t >= edges[i]) & ((t <= edges[i + 1]) if last else (t < edges[i + 1]))
        if sel.sum() >= 3:
            out.append(((edges[i] + edges[i + 1]) / 2, float(np.percentile(dist[sel], PERCENTILE))))
    return out


def _covering_line(stats):
    """``r(t) = r0 + r1 t`` through the slices' percentiles, raised to cover all."""
    ts = np.array([s[0] for s in stats])
    rs = np.array([s[1] for s in stats])
    if len(ts) < 2:
        return float(rs.max()), 0.0
    r1, r0 = np.polyfit(ts, rs, 1)
    r0 += float(np.max(rs - (r0 + r1 * ts)))
    return float(r0), float(r1)


def _slice_axis(points, a, u, length, start_t):
    """(start, end) of the line through the slices' centroids, or None."""
    t = (points - a) @ u / length
    sel = (t >= start_t) & (t <= 1.0)
    p, t = points[sel], t[sel]
    edges = np.linspace(start_t, 1.0, SLICES + 1)
    tc, cc = [], []
    for i in range(SLICES):
        last = i == SLICES - 1
        s = (t >= edges[i]) & ((t <= edges[i + 1]) if last else (t < edges[i + 1]))
        if s.sum() >= 3:
            tc.append((edges[i] + edges[i + 1]) / 2)
            cc.append(p[s].mean(axis=0))
    if len(tc) < 3:
        # The rest of the segment is a neighbour's skin (a ported neck weighted to
        # Head and Spine_2): two slices regress no line worth trusting.
        return None
    coef = np.polyfit(np.array(tc), np.array(cc), 1)     # (2, 3): slope, intercept
    slope, icpt = coef[0], coef[1]
    return icpt + slope * start_t, icpt + slope * 1.0


def fit_segment(points, a, b, tapered=False, start_t=0.0, axis_points=None, anchored=False,
                narrowest=False, radius_from=0.0):
    """A capsule for the skin between bone heads *a* and *b*.

    Returns ``(start, end, r_start, r_end)`` or None with too few points.  The
    axis is the straight line through the slices' centroids of *axis_points*
    (default *points*); the capsule runs from *start_t* to 1 along it.
    *anchored*: the axis is the bone segment itself.  The radii come from
    *points*; untapered, both are the largest slice's, or with *narrowest* the
    smallest's (the neck and the shoulders: the flare between them gave a neck
    as thick as the chest, or shoulders standing 4 cm above the skin).
    Slices before *radius_from* (a share of the capsule) do not set the radii.
    A tapered end takes the line's value no further than half a slice past the
    last slice with skin: extrapolated to the far end, it ran down to nothing.

    *axis_points* is there for the limbs: the points a collider ends up with are
    cut by its neighbours -- the hip capsule takes the inner top of the thigh --
    so their slice centroids lean outward (a thigh starting 9 cm outside its
    joint); the limb's own weighted skin is the whole cross-section.
    """
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    d = b - a
    length = float(np.linalg.norm(d))
    if length < 1e-6:
        return None
    u = d / length
    t = (points - a) @ u / length
    sel = (t >= start_t) & (t <= 1.0)
    p = points[sel]
    if len(p) < MIN_POINTS:
        return None
    if anchored:
        start, end = a + d * start_t, b
    else:
        src = p if axis_points is None else np.asarray(axis_points, float)
        line = _slice_axis(src, a, u, length, start_t)
        if line is None and axis_points is not None:
            line = _slice_axis(p, a, u, length, start_t)
        if line is None:
            return None
        start, end = line
    axis = _unit(end - start)
    if axis is None:
        return None
    rel = p - start
    along = rel @ axis
    dist = np.linalg.norm(rel - along[:, None] * axis, axis=1)
    span = float(np.linalg.norm(end - start))
    stats = _slice_stats(along / span, dist, 0.0, 1.0)
    if not stats:
        return None
    later = [st for st in stats if st[0] >= radius_from]
    if later:
        stats = later
    if tapered:
        r0, r1 = _covering_line(stats)
        half = 0.5 / SLICES
        ta = max(0.0, stats[0][0] - half)
        tb = min(1.0, stats[-1][0] + half)
        ra, rb = r0 + r1 * ta, r0 + r1 * tb
    elif narrowest:
        ra = rb = min(r for _t, r in stats)
    else:
        ra = rb = max(r for _t, r in stats)
    ra = max(ra + MARGIN, MIN_RADIUS)
    rb = max(rb + MARGIN, MIN_RADIUS)
    return start, end, ra, rb


def fit_along(points, direction):
    """A capsule along a fixed *direction* (one-bone colliders), or None.

    Centred on the points; the radius is their 99th percentile distance to the
    axis plus the margin; the ends are pulled in by the radius from the 1st /
    99th percentile extents along the axis, and meet in the middle when the
    points are no wider than the capsule is thick.
    """
    v = _unit(np.asarray(direction, float))
    if v is None or len(points) < MIN_POINTS:
        return None
    c = points.mean(axis=0)
    rel = points - c
    s = rel @ v
    dist = np.linalg.norm(rel - s[:, None] * v, axis=1)
    r = max(float(np.percentile(dist, PERCENTILE)) + MARGIN, MIN_RADIUS)
    lo = float(np.percentile(s, 100 - PERCENTILE)) + r
    hi = float(np.percentile(s, PERCENTILE)) - r
    if lo > hi:
        lo = hi = (lo + hi) / 2
    return c + lo * v, c + hi * v, r, r


def fit_layer(points, direction, forward):
    """A torso layer: a capsule along *direction* (across the body) whose radius
    is half the skin's front-to-back thickness (along *forward*) plus the
    margin, centred between front and back.  Or None.

    The layer's own height is left out of the radius: counting it, each band
    became a sphere wider than the body (r 0.14 on a chest 0.21 across, 6 cm in
    front of it); the layers above and below cover the height.
    """
    v = _unit(np.asarray(direction, float))
    if v is None or len(points) < MIN_POINTS:
        return None
    f = np.asarray(forward, float)
    f = _unit(f - (f @ v) * v)
    if f is None:
        return fit_along(points, direction)
    c = points.mean(axis=0)
    rel = points - c
    depth = rel @ f
    lo_f = float(np.percentile(depth, 100 - PERCENTILE))
    hi_f = float(np.percentile(depth, PERCENTILE))
    c = c + f * (lo_f + hi_f) / 2
    r = max((hi_f - lo_f) / 2 + MARGIN, MIN_RADIUS)
    s = (points - c) @ v
    lo = float(np.percentile(s, 100 - PERCENTILE)) + r
    hi = float(np.percentile(s, PERCENTILE)) - r
    if lo > hi:
        lo = hi = (lo + hi) / 2
    return c + lo * v, c + hi * v, r, r


def fit_inscribed(points, normals, origin, direction, base):
    """The head: a capsule inside the face, not around it (chain-skill 04: an
    enclosing head sphere swallows the bangs' nodes).

    The axis stays where the collider already is (*origin*, *direction*): the
    back of the head is under the hair, so there is no skin to centre it
    between.  Only skin above the head bone's head (*base*) and facing away
    from the axis counts -- not the neck, the inside of the mouth or the eye
    sockets -- and the radius is the 2nd percentile of its distance to the
    axis, so the capsule touches the face from inside.
    """
    v = _unit(np.asarray(direction, float))
    if v is None or len(points) < MIN_POINTS or normals is None:
        return None
    h = (points - np.asarray(base, float)) @ v
    side = 1.0 if np.median(h) >= 0 else -1.0
    keep = h * side > HEAD_BASE_GAP
    points, normals = points[keep], normals[keep]
    o = np.asarray(origin, float)
    rel = points - o
    s = rel @ v
    radial = rel - s[:, None] * v
    dist = np.linalg.norm(radial, axis=1)
    facing = np.einsum("ij,ij->i", normals, radial) / np.maximum(dist, 1e-12)
    out = (facing > 0.5) & (dist > 0)
    if out.sum() < MIN_POINTS:
        return None
    r = max(_inner_surface(radial[out], dist[out], s[out], v), MIN_RADIUS)
    lo = float(np.percentile(s[out], 100 - PERCENTILE)) + r
    hi = float(np.percentile(s[out], PERCENTILE)) - r
    if lo > hi:
        lo = hi = (lo + hi) / 2
    return o + lo * v, o + hi * v, r, r


#: Sectors round the head axis, and layers along it, for the inscribed radius.
HEAD_SECTORS = 16
HEAD_LAYERS = 4


def _inner_surface(radial, dist, along, axis):
    """The skin's nearest approach to the axis: the INSCRIBED_PERCENTILE of the
    outermost distance in each sector x layer cell.

    The outermost point of a cell is the skin there; what lies inside it (the
    mouth, the tongue, the backs of the eyes) is not.  A percentile of all the
    points took those: 1.7 cm for a head 10 cm across."""
    e1 = np.array([1.0, 0.0, 0.0]) if abs(axis[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    e1 = e1 - (e1 @ axis) * axis
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(axis, e1)
    ang = np.arctan2(radial @ e2, radial @ e1)
    sector = ((ang + np.pi) / (2 * np.pi) * HEAD_SECTORS).astype(int) % HEAD_SECTORS
    span = float(along.max() - along.min())
    layer = np.clip(((along - along.min()) / max(span, 1e-9) * HEAD_LAYERS).astype(int),
                    0, HEAD_LAYERS - 1)
    cell = sector * HEAD_LAYERS + layer
    tops = [float(dist[cell == k].max()) for k in np.unique(cell) if (cell == k).sum() >= 3]
    if not tops:
        return float(np.percentile(dist, INSCRIBED_PERCENTILE))
    return float(np.percentile(tops, INSCRIBED_PERCENTILE))


def is_head(start, end):
    return start == end and start == "Head"


def fit_sphere(points):
    if len(points) < MIN_POINTS:
        return None
    c = points.mean(axis=0)
    r = max(float(np.percentile(np.linalg.norm(points - c, axis=1), PERCENTILE)) + MARGIN,
            MIN_RADIUS)
    return c, c.copy(), r, r


def fit_all(points, colliders, rounds=2, normals=None, mirror=None, eligible=None):
    """Fit every collider in *colliders* to *points*.

    *colliders* is ``[dict]`` with ``start_bone``, ``end_bone``, ``kind``
    (``'sphere'`` / ``'capsule'`` / ``'tapered'``), ``shape`` (the current
    ``(start, end, r_start, r_end)``), ``a`` / ``b`` (the two bones' heads) and
    ``direction`` (the current axis, for one-bone colliders).  Returns
    ``{index: (start, end, r_start, r_end, kind)}`` for those fitted; the rest
    had too few points.  Points are reassigned to the refitted shapes
    *rounds* times.  *mirror* maps a world point to its left / right mirror
    image (default: x -> -x).  *eligible*: see eligibility.
    """
    shapes = [c["shape"] for c in colliders]
    strict = [c["start_bone"] != c["end_bone"] for c in colliders]
    result = {}
    for _ in range(rounds):
        owner = assign(points, shapes, strict, eligible)
        result = {}
        for i, c in enumerate(colliders):
            p = points[owner == i]
            kind = c["kind"]
            if c["start_bone"] != c["end_bone"]:
                if is_tapered_pair(c["start_bone"], c["end_bone"]):
                    kind = "tapered"
                fit = fit_segment(p, c["a"], c["b"], tapered=kind == "tapered",
                                  start_t=start_fraction(c["start_bone"], c["end_bone"]),
                                  axis_points=c.get("axis_points"),
                                  anchored=c.get("anchored", False),
                                  narrowest=c.get("narrowest", False),
                                  radius_from=radius_fraction(c["start_bone"], c["end_bone"]))
            elif is_head(c["start_bone"], c["end_bone"]):
                fit = fit_inscribed(p, None if normals is None else normals[owner == i],
                                    c.get("origin", c["shape"][0]),
                                    c.get("up", c["direction"]), c["a"])
            elif c.get("forward") is not None:
                fit = fit_layer(p, c["direction"], c["forward"])
            elif kind == "sphere":
                fit = fit_sphere(p)
            else:
                fit = fit_along(p, c["direction"])
            if fit is not None:
                result[i] = (*fit, kind)
                shapes[i] = fit
    _symmetrize(colliders, result, mirror)
    return result


def _pair_key(c):
    return (c["start_bone"], c["end_bone"])


def _flip_x(p):
    q = np.array(p, float)
    q[0] = -q[0]
    return q


def _symmetrize(colliders, result, mirror=None):
    """A left / right pair takes the smaller radius on each end, and the mean
    of its own axis and the mirror image of the other's."""
    mirror = mirror or _flip_x
    by_key = {}
    for i, c in enumerate(colliders):
        by_key.setdefault(_pair_key(c), []).append(i)
    done = set()
    for i, c in enumerate(colliders):
        if i in done or i not in result:
            continue
        ms, me = mirror_name(c["start_bone"]), mirror_name(c["end_bone"])
        if ms is None and me is None:
            continue
        key = (ms or c["start_bone"], me or c["end_bone"])
        if key == _pair_key(c):
            continue
        j = next((k for k in by_key.get(key, ()) if k in result and k not in done), None)
        if j is None:
            continue
        a, b = result[i], result[j]
        ra, rb = min(a[2], b[2]), min(a[3], b[3])
        sa = (np.asarray(a[0], float) + mirror(b[0])) / 2
        ea = (np.asarray(a[1], float) + mirror(b[1])) / 2
        result[i] = (sa, ea, ra, rb, a[4])
        result[j] = (mirror(sa), mirror(ea), ra, rb, b[4])
        done.update((i, j))


def skin_filter(weights, chain_cols):
    """Which rows of *weights* (verts x bones, normalised or not) are skin.

    A vertex is skin when it has some base-bone weight and its chain-bone
    weights (the columns in *chain_cols*) sum to less than CHAIN_WEIGHT_MAX of
    its total.
    """
    total = weights.sum(axis=1)
    chain = weights[:, chain_cols].sum(axis=1) if len(chain_cols) else np.zeros(len(weights))
    with np.errstate(invalid="ignore", divide="ignore"):
        share = np.where(total > 0, chain / total, 1.0)
    return (total - chain > 0) & (share < CHAIN_WEIGHT_MAX)


# ── body collider set ────────────────────────────────────────────────────────────

#: The full body CLSP of RE Chain Editor (DimFork Presets/ClspPresets/full_body.clsp.3,
#: MH Wilds player skeleton): (start bone, end bone, CLSP slot bit).  All capsules;
#: a one-bone entry is a capsule on that bone.  The bits are what groups' CLSP
#: Flags A tick boxes name (re_chain_names.FULL_BODY_CLSP_NAMES).
BODY_TEMPLATE = (
    ("Hip_HJ_00", "Hip_HJ_00", 0x1), ("Hip_HJ_00", "Hip_HJ_00", 0x800000),
    ("Spine_0", "Spine_0", 0x2), ("Spine_1", "Spine_1", 0x4), ("Spine_2", "Spine_2", 0x8),
    ("Neck_0", "L_UpperArm", 0x10), ("Neck_0", "R_UpperArm", 0x20),
    ("L_UpperArm", "L_Forearm", 0x40), ("R_UpperArm", "R_Forearm", 0x80),
    ("L_Forearm", "L_Hand", 0x100), ("R_Forearm", "R_Hand", 0x200),
    ("L_Hand", "L_MiddleF1", 0x400), ("R_Hand", "R_MiddleF1", 0x800),
    ("Neck_0", "Head", 0x1000), ("Head", "Head", 0x2000),
    ("L_Thigh", "L_Knee", 0x4000), ("R_Thigh", "R_Knee", 0x8000),
    ("L_Shin", "L_Foot", 0x10000), ("R_Shin", "R_Foot", 0x20000),
    ("L_Foot", "L_Toe", 0x40000), ("R_Foot", "R_Toe", 0x80000),
)

#: Template bone -> the names it goes by, first match on the armature wins:
#: MH Wilds, RE4 / Onimusha, DMC5, MH Rise, RE9.  The Wilds leg has four
#: joints and its knee is ``L_Knee``; the others bend at the shin bone.  MH Rise
#: has two spine bones, so the middle one of the three has no counterpart.
_BODY_NAMES = {
    "Hip_HJ_00": ("Hip_HJ_00", "Hip", "Waist_00"),
    "Spine_0": ("Spine_0", "Waist", "Spine_00"),
    "Spine_1": ("Spine_1", "Stomach"),
    "Spine_2": ("Spine_2", "Chest", "Spine_01"),
    "Neck_0": ("Neck_0", "Neck", "Neck_00"),
    "Head": ("Head", "Head_00", "Head_0"),
}
for _s in "LR":
    for _k, _v in {"UpperArm": ("UpperArm", "Arm_01", "Arm_Upper"),
                   "Forearm": ("Forearm", "Arm_02", "Arm_Lower"),
                   "Hand": ("Hand", "Arm_03", "Arm_Hand"),
                   "MiddleF1": ("MiddleF1", "Finger_06", "Hand_MiddleF_1"),
                   "Thigh": ("Thigh", "Leg_00", "Leg_Upper"),
                   "Knee": ("Knee", "Shin", "Leg_01", "Leg_Lower"),
                   "Shin": ("Shin", "Leg_01", "Leg_Lower"),
                   "Foot": ("Foot", "Leg_02", "Leg_Ankle"),
                   "Toe": ("Toe", "Leg_03", "Leg_Toes")}.items():
        _BODY_NAMES[f"{_s}_{_k}"] = tuple(f"{_s}_{x}" for x in _v)


def body_name(template_bone, bone_names):
    """The rig's name for a template bone, or None."""
    return next((n for n in _BODY_NAMES.get(template_bone, (template_bone,)) if n in bone_names), None)


_SHAPES = None


def body_shapes():
    """(torso length, {bit: shape}) of assets/presets/physics/body_colliders.json
    (scripts/gen_body_colliders.py): the full body CLSP's capsules, rig-free."""
    global _SHAPES
    if _SHAPES is None:
        import json
        import os
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "assets", "presets", "physics", "body_colliders.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        _SHAPES = (data["torso"], {s["bit"]: s for s in data["shapes"]})
    return _SHAPES


def preset_shape(bit, head, across, forward):
    """``(start, end, r, r)`` of the full body CLSP's shape *bit* on a rig, or None.

    *head(template bone)* gives the rig's bone head (world) or None; *across* and
    *forward* are the rig's body axes (world): the game's X and +Z.  Sizes scale
    with the rig's hip-to-neck length; a two-bone capsule's ends keep their
    place along its bones."""
    torso, shapes = body_shapes()
    s = shapes.get(bit)
    if s is None:
        return None
    ends = [head(n) for n in (s["start"], s["anchor"][0], s["anchor"][1], "Hip_HJ_00", "Neck_0")]
    if any(e is None for e in ends):
        return None
    origin, a, b, hip, neck = (np.asarray(e, float) for e in ends)
    scale = float(np.linalg.norm(neck - hip)) / torso
    u = b - a
    length = float(np.linalg.norm(u))
    if length < 1e-6 or scale < 1e-6:
        return None
    u /= length
    ref = np.asarray(across if s["ref"] == "x" else forward, float)
    v = ref - (ref @ u) * u
    if np.linalg.norm(v) < 1e-6:
        return None
    v /= np.linalg.norm(v)
    w = np.cross(u, v)

    def at(p):
        along = p[0] * length if s["span"] else p[0] * scale
        return origin + along * u + scale * (p[1] * v + p[2] * w)
    r = s["r"] * scale
    return at(s["p0"]), at(s["p1"]), r, r


def place_preset(col, arm, roots, body):
    """Give *roots* (one per *body* entry, as body_pairs lists them) the full body
    CLSP's shapes, rebuilt on *arm*'s bones; ``(placed names, skipped names)``."""
    from mathutils import Vector
    names = {b.name for b in arm.data.bones}
    mw = arm.matrix_world

    def head(t):
        n = body_name(t, names)
        return None if n is None else np.array(mw @ arm.data.bones[n].head_local)
    rot = mw.to_3x3()
    across = np.array((rot @ Vector((1.0, 0.0, 0.0))).normalized())
    forward = np.array((rot @ Vector((0.0, -1.0, 0.0))).normalized())   # game +Z
    by_obj = {c["obj"]: c for c in read_colliders(col, arm)}
    placed, skipped = [], []
    for root, (_s, _e, bit) in zip(roots, body):
        c = by_obj.get(root)
        shape = preset_shape(bit, head, across, forward) if c is not None else None
        if shape is None:
            skipped.append(root.name)
            continue
        write_collider(c, (*shape, "capsule"), arm)
        placed.append(root.name)
    return placed, skipped


def body_pairs(bone_names, bits=True):
    """``[(start, end, bit)]`` of the body set on a rig with *bone_names*; an
    entry whose bones the rig lacks is left out, and so is one that lands on
    a pair another template entry already took (MH Rise's missing spine).
    Without *bits* (a chain / chain2 target, no CLSP slots to fill) the second
    shape on one pair goes too."""
    names = set(bone_names)

    def pick(b):
        return body_name(b, names)
    out, owner = [], {}
    for start, end, bit in BODY_TEMPLATE:
        s, e = pick(start), pick(end)
        if s is None or e is None:
            continue
        if owner.setdefault((s, e), (start, end)) != (start, end):
            continue
        if not bits and any((s, e) == (x, y) for x, y, _ in out):
            continue
        out.append((s, e, bit))
    return out


# ── Blender side ────────────────────────────────────────────────────────────

CAP_ROOT = "RE_CHAIN_COLLISION_CAPSULE_ROOT"
CAP_START = "RE_CHAIN_COLLISION_CAPSULE_START"
CAP_END = "RE_CHAIN_COLLISION_CAPSULE_END"
SINGLE = "RE_CHAIN_COLLISION_SINGLE"
#: chainCollisionShape identifiers (RE Chain Editor's own list, not the file's).
SHAPE_SPHERE, SHAPE_CAPSULE, SHAPE_TAPERED = "1", "2", "5"
_KIND_OF = {SHAPE_SPHERE: "sphere", SHAPE_CAPSULE: "capsule", SHAPE_TAPERED: "tapered"}
_SHAPE_OF = {v: k for k, v in _KIND_OF.items()}


def _bone_of(obj):
    con = obj.constraints.get("BoneName")
    return getattr(con, "subtarget", "") or "" if con is not None else ""


def _child(root, kind):
    return next((c for c in root.children if c.get("TYPE") == kind), None)


def arm_scale(arm):
    return max(abs(v) for v in arm.matrix_world.to_scale())


def bone_frame(arm, bone_name):
    """World matrix of *bone_name*'s rest frame -- what a collider's offset is in."""
    bone = arm.data.bones.get(bone_name)
    if bone is None:
        return None
    return arm.matrix_world @ bone.matrix_local


def clsp_collections(arm):
    """CLSP collections with a collider bound to *arm*."""
    out = []
    for col in _bpy().data.collections:
        if col.get("~TYPE") != "RE_CLSP_COLLECTION":
            continue
        if any(_collider_arm(o) is arm for o in col.all_objects):
            out.append(col)
    return out


def collection_kind(col):
    """"clsp", "chain2", "chain" or None: what RE Chain Editor writes *col* as
    (a chain collection is chain2 when its name says so, as RE Chain Editor
    decides it on creation)."""
    t = col.get("~TYPE")
    if t == "RE_CLSP_COLLECTION":
        return "clsp"
    if t == "RE_CHAIN_COLLECTION":
        text = (col.name + " " + str(col.get("~ASSETPATH") or "")).lower()
        return "chain2" if ".chain2" in text else "chain"
    return None


def collider_targets(arm, kinds):
    """Collections of *kinds* that can take *arm*'s colliders: nothing in them
    is bound to another armature.  Ones bound to *arm* come first."""
    mine, free = [], []
    for col in _bpy().data.collections:
        if collection_kind(col) not in kinds:
            continue
        bound = {_collider_arm(o) for o in col.all_objects} - {None}
        if arm in bound:
            mine.append(col)
        elif not bound:
            free.append(col)
    return mine + free


def _collider_arm(obj):
    for o in ([obj] + list(obj.children)):
        con = o.constraints.get("BoneName")
        if con is not None and getattr(con, "target", None) is not None:
            return con.target
    return None


def _bpy():
    import bpy
    return bpy


def read_colliders(col, arm):
    """``[dict]`` for every sphere / capsule / tapered capsule in *col* (see fit_all).

    World positions come from the rest frames, so a posed rig reads the same.
    Boxes and planes are not fitted.
    """
    from mathutils import Vector
    s = arm_scale(arm)
    out = []
    for obj in col.all_objects:
        kind = obj.get("TYPE")
        pg = getattr(obj, "re_chain_chaincollision", None)
        if pg is None or kind not in (CAP_ROOT, SINGLE):
            continue
        shape = _KIND_OF.get(pg.chainCollisionShape)
        if shape is None:
            continue
        if kind == CAP_ROOT:
            so, eo = _child(obj, CAP_START), _child(obj, CAP_END)
            if so is None or eo is None:
                continue
            sb, eb = _bone_of(so), _bone_of(eo)
            soff, eoff = Vector(pg.collisionOffset), Vector(pg.endCollisionOffset)
        else:
            sb = eb = _bone_of(obj)
            soff = eoff = Vector(pg.collisionOffset)
        fs, fe = bone_frame(arm, sb), bone_frame(arm, eb)
        if fs is None or fe is None:
            continue
        p0 = np.array(fs @ soff)
        p1 = np.array(fe @ eoff)
        r0 = pg.radius * s
        r1 = (pg.endRadius if shape == "tapered" else pg.radius) * s
        direction = p1 - p0
        if np.linalg.norm(direction) < 1e-6:
            # A one-bone sphere-like capsule: keep the bone's X, the torso's axis.
            direction = np.array(fs.to_3x3().col[0])
        out.append({
            "obj": obj, "start_bone": sb, "end_bone": eb, "kind": shape,
            "shape": (p0, p1, r0, r1), "direction": direction,
            "a": np.array(arm.matrix_world @ arm.data.bones[sb].head_local),
            "b": np.array(arm.matrix_world @ arm.data.bones[eb].head_local),
        })
    return out


def write_collider(c, fit, arm):
    """Write one fitted shape back through the property group (its update
    callbacks move the START / END empties, which is what export reads)."""
    from mathutils import Vector
    start, end, ra, rb, kind = fit
    s = arm_scale(arm)
    pg = c["obj"].re_chain_chaincollision
    if c["obj"].get("TYPE") == CAP_ROOT and kind != c["kind"]:
        pg.chainCollisionShape = _SHAPE_OF[kind]
    fs, fe = bone_frame(arm, c["start_bone"]), bone_frame(arm, c["end_bone"])
    pg.collisionOffset = fs.inverted() @ Vector(start)
    if c["obj"].get("TYPE") == CAP_ROOT:
        pg.endCollisionOffset = fe.inverted() @ Vector(end)
    pg.radius = ra / s
    if kind == "tapered":
        pg.endRadius = rb / s


def chain_bone_names(arm):
    """Bones a vertex weighted to is cloth rather than skin: every bone a chain
    node sits on, and the bones marked with a chain role plus everything below
    them (before chains exist, the graft's marks are all there is).

    Not the import presets' "not a base bone" set: that one also takes in the
    face and the helper bones, and would leave the face out of the head fit."""
    names = set()
    stack = [b for b in arm.data.bones
             if arm.pose.bones.get(b.name) is not None
             and arm.pose.bones[b.name].get("chain_role")]
    while stack:
        b = stack.pop()
        if b.name not in names:
            names.add(b.name)
            stack.extend(b.children)
    for obj in _bpy().data.objects:
        if obj.get("TYPE") == "RE_CHAIN_NODE":
            con = obj.constraints.get("BoneName")
            if con is not None and getattr(con, "target", None) is arm and con.subtarget:
                names.add(con.subtarget)
    return names


def deformed_meshes(arm):
    return [o for o in _bpy().data.objects if o.type == 'MESH' and any(
        m.type == 'ARMATURE' and m.object is arm for m in o.modifiers)]


def mesh_weights(obj, bone_names):
    """(rest world positions, verts x bones weight matrix, column bone names,
    world normals)."""
    me = obj.data
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(n, 3)
    mw = np.array(obj.matrix_world)
    co = co @ mw[:3, :3].T + mw[:3, 3]
    nrm = np.empty(n * 3, dtype=np.float64)
    me.vertices.foreach_get("normal", nrm)
    nrm = nrm.reshape(n, 3) @ np.linalg.inv(mw[:3, :3])     # normals: inverse transpose
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
    cols = [g for g in obj.vertex_groups if g.name in bone_names]
    w = np.zeros((n, len(cols)), dtype=np.float32)
    col_of = {g.index: j for j, g in enumerate(cols)}
    for v in me.vertices:
        for ge in v.groups:
            j = col_of.get(ge.group)
            if j is not None:
                w[v.index, j] = ge.weight
    return co, w, [g.name for g in cols], nrm


def mesh_chain_share(obj, arm, chain_names=None):
    """Share of *obj*'s weighted vertices that are cloth (chain weight >= 0.3)."""
    chain_names = chain_bone_names(arm) if chain_names is None else chain_names
    bones = {b.name for b in arm.data.bones}
    _co, w, names, _n = mesh_weights(obj, bones)
    weighted = w.sum(axis=1) > 0
    if not weighted.any():
        return 1.0
    chain_cols = [j for j, n in enumerate(names) if n in chain_names]
    skin = skin_filter(w, chain_cols)
    return 1.0 - float(skin[weighted].mean())


def skin_points(meshes, arm, chain_names=None):
    """(points, normals, dominant base bone names) of *meshes*' skin vertices,
    world space, rest pose."""
    chain_names = chain_bone_names(arm) if chain_names is None else chain_names
    bones = {b.name for b in arm.data.bones}
    pts, nrms, dom = [], [], []
    for obj in meshes:
        co, w, names, nrm = mesh_weights(obj, bones)
        chain_cols = [j for j, n in enumerate(names) if n in chain_names]
        keep = skin_filter(w, chain_cols)
        base = w.copy()
        base[:, chain_cols] = 0
        top = np.argmax(base, axis=1)
        pts.append(co[keep])
        nrms.append(nrm[keep])
        dom += [names[j] for j in top[keep]]
    if not pts:
        return np.zeros((0, 3)), np.zeros((0, 3)), []
    return np.concatenate(pts), np.concatenate(nrms), dom


def initial_shape(c, points, dominant):
    """A first guess for a body collider: fitted to the skin weighted mostly to
    its own bones, so the nearest-shape assignment starts from a sensible size
    whatever the collider held before (RE Chain Editor's defaults, a hand-made
    shape, an earlier fit) -- and pressing again gives the same result."""
    mask = np.isin(np.asarray(dominant), [c["start_bone"], c["end_bone"]])
    p = points[mask]
    if c["start_bone"] != c["end_bone"]:
        return fit_segment(p, c["a"], c["b"], anchored=c.get("anchored", False))
    if c.get("forward") is not None:
        return fit_layer(p, c["direction"], c["forward"])
    return fit_along(p, c["direction"])


def owner_bones(dominant, parent_of, stop):
    """Each point's dominant bone walked up to the first bone in *stop* (None
    when there is none), as an object array."""
    memo = {}
    out = []
    for name in dominant:
        if name not in memo:
            x = name
            while x is not None and x not in stop:
                x = parent_of.get(x)
            memo[name] = x
        out.append(memo[name])
    return np.array(out, dtype=object)


def face_source(source, dominant, parent_of, head_bone, stop):
    """The mesh (an entry of *source*) the head collider is fitted to: the one
    with the most skin weighted to the head (chain-skill 04: face points only --
    a headdress or hat weighted rigidly to the head would swell the head
    capsule, and its inner side, close to the axis, would shrink the inscribed
    one to nothing).  *stop*: the bones colliders sit on, where the walk up
    from each point's dominant bone ends."""
    if head_bone is None or not len(source):
        return None
    on_head = owner_bones(dominant, parent_of, stop) == head_bone
    if not on_head.any():
        return None
    names, counts = np.unique(np.asarray(source)[on_head], return_counts=True)
    return names[int(np.argmax(counts))]


def restrict(eligible, colliders, height, bands, head_base, source=None, face=None,
             on_head=None, neck_base=None):
    """Narrow *eligible* (points x colliders) in place: a torso layer takes only
    its band (torso_bands); the colliders starting on the neck (the neck, the
    shoulders) only skin above the neck bone's head (*neck_base*) -- the
    shoulder segment lies across the top of the chest, and every chest point
    below it projects onto it; nothing but the head takes skin above the head
    bone's head, or skin weighted to the head (*on_head*, a bool per point:
    the chin, which went to the shoulder capsules and swelled them to 0.17);
    and the head takes only the *face* mesh's skin."""
    for i, (lo, hi) in bands.items():
        eligible[:, i] &= (height >= lo) & (height <= hi)
    for i, c in enumerate(colliders):
        if neck_base is not None and is_template(c["start_bone"], "Neck_0"):
            eligible[:, i] &= height >= neck_base
        if is_head(c["start_bone"], c["end_bone"]):
            if face is not None and source is not None:
                eligible[:, i] &= np.asarray(source) == face
            continue
        if head_base is not None:
            eligible[:, i] &= height <= head_base + HEAD_BASE_GAP
        if on_head is not None:
            eligible[:, i] &= ~np.asarray(on_head, bool)
    return eligible


def plan_fit(col, arm, meshes, only=None):
    """Fit *col*'s colliders (those in *only*, when given) to *meshes*' skin,
    writing nothing: ``(colliders, {index: fit})``.  With *only* (the body set) each starts
    from initial_shape, and one left without skin copies a fitted collider on
    the same bones (the full body set's second hip shape)."""
    chain_names = chain_bone_names(arm)
    pts, nrm, dom, src = [], [], [], []
    for obj in meshes:
        p, n, d = skin_points([obj], arm, chain_names)
        pts.append(p)
        nrm.append(n)
        dom += d
        src += [obj.name] * len(p)
    pts = np.concatenate(pts) if pts else np.zeros((0, 3))
    nrm = np.concatenate(nrm) if nrm else np.zeros((0, 3))
    cols = [c for c in read_colliders(col, arm) if only is None or c["obj"] in only]
    if not len(pts) or not cols:
        return cols, {}
    m = arm.matrix_world
    mi = m.inverted()
    from mathutils import Vector

    def mirror(p):
        q = mi @ Vector(p)
        q.x = -q.x
        return np.array(m @ q)
    parent_of = {b.name: (b.parent.name if b.parent else None) for b in arm.data.bones}
    up = np.array((m.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized())
    names = {b.name for b in arm.data.bones}

    def height(bone):
        return float(np.array(m @ arm.data.bones[bone].head_local) @ up)
    neck, head = body_name("Neck_0", names), body_name("Head", names)
    for c in cols:
        if is_head(c["start_bone"], c["end_bone"]):
            # chain-skill 04: a vertical capsule on the head bone.
            b = arm.data.bones[c["start_bone"]]
            c["origin"] = np.array(m @ b.head_local)
            c["up"] = np.array(m @ b.tail_local) - c["origin"]
    stop = {c["start_bone"] for c in cols} | {c["end_bone"] for c in cols}
    owners = owner_bones(dom, parent_of, stop)
    for c in cols:
        if c["start_bone"] == c["end_bone"]:
            continue
        if is_anchored_pair(c["start_bone"], c["end_bone"]):
            c["anchored"] = True
            c["narrowest"] = is_template(c["start_bone"], "Neck_0")
        elif is_tapered_pair(c["start_bone"], c["end_bone"]):
            c["axis_points"] = pts[owners == c["start_bone"]]
    bands = torso_bands(cols, height, None if neck is None else height(neck))
    for i in bands:
        f = np.cross(up, cols[i]["direction"])
        cols[i]["forward"] = f if np.linalg.norm(f) > 1e-6 else None
    for c in cols:     # after the axis rules above, which it follows
        if only is not None:
            guess = initial_shape(c, pts, dom)
            if guess is not None:
                c["shape"] = guess
    eligible = restrict(eligibility(dom, parent_of, cols), cols, pts @ up, bands,
                        None if head is None else height(head), src,
                        face_source(src, dom, parent_of, head, stop),
                        owners == head if head is not None else None,
                        None if neck is None else height(neck))
    result = fit_all(pts, cols, normals=nrm, mirror=mirror, eligible=eligible)
    for i, c in enumerate(cols):
        if i in result or only is None:
            continue
        twin = next((j for j in result if (cols[j]["start_bone"], cols[j]["end_bone"])
                     == (c["start_bone"], c["end_bone"])), None)
        if twin is not None:
            result[i] = result[twin]
    return cols, result


def fit_collection(col, arm, meshes, only=None):
    """Fit *col*'s colliders (those in *only*, when given) to *meshes*' skin and
    write them; ``(fitted names, skipped names)``.  See plan_fit."""
    cols, result = plan_fit(col, arm, meshes, only)
    for i, fit in result.items():
        write_collider(cols[i], fit, arm)
    fitted = [cols[i]["obj"].name for i in sorted(result)]
    skipped = [c["obj"].name for i, c in enumerate(cols) if i not in result]
    return fitted, skipped
