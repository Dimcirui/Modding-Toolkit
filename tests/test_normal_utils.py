"""core.normal_utils.integral_normals -- shading a cut-up mesh as one surface.

The game will not take welded seams, so a body ships cut into many pieces.  The
property that matters is therefore an *equivalence*: cutting a mesh apart must
not change the normals it gets.  Every test here builds the same surface twice,
once whole and once shattered into disconnected faces, and pins that the two
come out identical -- which is a stronger statement than any single expected
vector, and it is exactly what "treat the selection as one whole" means.

The old implementation could not satisfy this, for two reasons that are both
pinned below: it read Blender's own corner normals back (so sharp edges had
already split them), and its spatial hash was a single rounded cell (so two
points a hair apart could straddle a boundary and never meet).
"""

import numpy as np

import _harness

nu = _harness.load("mtk.core.normal_utils", "core/normal_utils.py")


# ── mesh builders (plain arrays, no bpy) ────────────────────────────────────

def _grid(n=5, bend=0.35):
    """A curved n x n quad grid as (co, lv, ls, lt), shared vertices."""
    xs = np.linspace(-1.0, 1.0, n)
    co = np.array([[x, y, bend * (x * x + y * y)] for y in xs for x in xs])
    lv = []
    for j in range(n - 1):
        for i in range(n - 1):
            a = j * n + i
            lv += [a, a + 1, a + n + 1, a + n]
    lv = np.array(lv, np.int64)
    nf = (n - 1) ** 2
    return co, lv, np.arange(nf, dtype=np.int64) * 4, np.full(nf, 4, np.int64)


def _shatter(co, lv, ls, lt):
    """Split every face onto its own vertices -- the shape a game mesh ships in,
    taken to its limit: no two faces share a vertex any more."""
    return co[lv].copy(), np.arange(len(lv), dtype=np.int64), ls, lt


def _quad(pts):
    return np.array(pts, np.float64), np.arange(4, dtype=np.int64), \
        np.array([0], np.int64), np.array([4], np.int64)


def _join(*meshes):
    co, lv, ls, lt = [], [], [], []
    voff = loff = 0
    for c, v, s, t in meshes:
        co.append(c)
        lv.append(v + voff)
        ls.append(s + loff)
        lt.append(t)
        voff += len(c)
        loff += len(v)
    return (np.concatenate(co), np.concatenate(lv),
            np.concatenate(ls), np.concatenate(lt))


def _angle_deg(a, b):
    return np.degrees(np.arccos(np.clip((a * b).sum(-1), -1.0, 1.0)))


#: arccos is ill-conditioned near zero: a unit vector dotted with itself lands on
#: 0.9999999999999998 about as often as on 1.0, which reads back as 1.2e-6
#: degrees. That is the floor of this comparison, not a real disagreement, and
#: anything the eye or the exporter could see is four orders of magnitude above.
EPS_DEG = 1e-4


# ── tests ──────────────────────────────────────────────────────────────────

def test_cutting_the_mesh_apart_changes_nothing():
    whole = _grid()
    n_whole, _, _ = nu.integral_normals(*whole, distance=1e-5)
    n_cut, merged, degenerate = nu.integral_normals(*_shatter(*whole), distance=1e-5)

    assert degenerate == 0
    # 25 grid vertices, 9 of them (the corners of the 4x4 face grid... ) shared
    assert merged > 0
    worst = _angle_deg(n_whole, n_cut).max()
    assert worst < EPS_DEG, f"shattering moved a normal by {worst} deg"


def test_shared_position_gets_one_normal():
    """Not just equal to the unsplit answer -- literally one value per position,
    which is what makes the seam invisible."""
    co, lv, ls, lt = _shatter(*_grid())
    out, _, _ = nu.integral_normals(co, lv, ls, lt, distance=1e-5)
    cid, _ = nu.position_clusters(co, 1e-5)
    for c in np.unique(cid[lv]):
        grp = out[cid[lv] == c]
        assert _angle_deg(grp, grp[0]).max() < EPS_DEG


def test_weighting_is_by_corner_angle_not_face_count():
    """A position where one side carries four faces and the other one must not
    be pulled toward the dense side -- the unsplit mesh has no idea how the
    faces were distributed, so neither may the result."""
    whole = _grid(n=5)
    co, lv, ls, lt = whole
    # Cut only the right half away onto its own vertices: the seam column now
    # has an uneven number of faces on each side of the cut.
    seam = np.array([i for i in range(len(lv)) if co[lv[i]][0] >= 0.0])
    co2 = np.concatenate([co, co[lv[seam]]])
    lv2 = lv.copy()
    lv2[seam] = np.arange(len(seam)) + len(co)
    n_whole, _, _ = nu.integral_normals(*whole, distance=1e-5)
    n_cut, _, _ = nu.integral_normals(co2, lv2, ls, lt, distance=1e-5)
    assert _angle_deg(n_whole, n_cut).max() < EPS_DEG


def test_sharp_edges_do_not_enter_the_calculation():
    """Two quads meeting at 90 degrees, split apart at the fold.  Treating them
    as one surface means the fold gets the 45-degree bisector, not two face
    normals -- there is nowhere in the maths for a sharp edge to be read."""
    a = _quad([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)])
    b = _quad([(0, 1, 0), (1, 1, 0), (1, 1, 1), (0, 1, 1)])
    mesh = _join(a, b)
    out, merged, _ = nu.integral_normals(*mesh, distance=1e-5)
    assert merged == 2
    bisector = np.array([0.0, -1.0, 1.0]) / np.sqrt(2.0)
    # the fold itself: the wall lies in y=1, so the shared edge is y=1 *and* z=0
    fold = [i for i, p in enumerate(mesh[0][mesh[1]])
            if abs(p[1] - 1.0) < 1e-9 and abs(p[2]) < 1e-9]
    assert len(fold) == 4
    for i in fold:
        assert _angle_deg(out[i], bisector) < EPS_DEG


def test_near_coincident_points_across_a_cell_boundary_merge():
    """The failure the rounded single-cell hash had: two points closer than the
    distance, on opposite sides of a boundary, never met."""
    d = 1e-5
    co = np.array([[0.40 * d, 0, 0], [1.35 * d, 0, 0]])
    assert np.round(co[0] / d)[0] != np.round(co[1] / d)[0]  # the old key differs
    cid, n = nu.position_clusters(co, d)
    assert n == 1 and cid[0] == cid[1]

    far = np.array([[0.0, 0, 0], [1.5 * d, 0, 0]])
    _, n_far = nu.position_clusters(far, d)
    assert n_far == 2


def test_opposed_surfaces_are_reported_not_silently_garbage():
    """Back-to-back cards (eyelashes) cancel out.  They must keep their own face
    normal and be counted, and the angle limit must separate them."""
    front = _quad([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)])
    back = _quad([(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)])
    mesh = _join(front, back)

    out, _, degenerate = nu.integral_normals(*mesh, distance=1e-5)
    assert degenerate == 4
    assert _angle_deg(out[0], np.array([0.0, 0.0, 1.0])) < EPS_DEG
    assert _angle_deg(out[4], np.array([0.0, 0.0, -1.0])) < EPS_DEG

    out, _, degenerate = nu.integral_normals(*mesh, distance=1e-5, angle_limit=90.0)
    assert degenerate == 0
    assert _angle_deg(out[0], np.array([0.0, 0.0, 1.0])) < EPS_DEG
    assert _angle_deg(out[4], np.array([0.0, 0.0, -1.0])) < EPS_DEG


def test_mirrored_faces_are_flipped_before_averaging():
    """A negatively scaled object draws with its normals flipped: its winding,
    read in world space, runs the other way round.  Two halves of a body joined
    that way share a seam, and unless the mirrored half is brought into agreement
    *before* anything is averaged, the seam cancels itself out."""
    a = _quad([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)])          # -> +Z
    b = _quad([(0, 1, 0), (0, 2, 0), (1, 2, 0), (1, 1, 0)])          # -> -Z
    mesh = _join(a, b)
    up = np.array([0.0, 0.0, 1.0])

    _, _, degenerate = nu.integral_normals(*mesh, distance=1e-5)
    # two shared positions along the seam, both cancelling
    assert degenerate == 2, "the seam should cancel when the mirror is ignored"

    out, _, degenerate = nu.integral_normals(
        *mesh, distance=1e-5, face_flip=np.array([1.0, -1.0]))
    assert degenerate == 0
    seam = [i for i in range(8) if abs(mesh[0][mesh[1][i]][1] - 1.0) < 1e-9]
    assert len(seam) == 4
    for i in seam:
        assert _angle_deg(out[i], up) < EPS_DEG


def test_face_normals_handle_ngons():
    hexagon = np.array([[np.cos(t), np.sin(t), 0.0]
                        for t in np.linspace(0, 2 * np.pi, 7)[:6]])
    fn = nu.face_normals(hexagon, np.arange(6, dtype=np.int64),
                         np.array([0], np.int64), np.array([6], np.int64))
    assert _angle_deg(fn[0], np.array([0.0, 0.0, 1.0])) < EPS_DEG


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_"):
            _fn()
            print(f"  {_name[5:].replace('_', ' '):<48} OK")
    print("PASS")
