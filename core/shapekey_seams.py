"""Shape-key checks on the Basis positions (mesh-skill 01 §12, re4-skill 01 §2).

Coincident vertices.  RE-Mesh-Editor matches each key's vertices back to the
mesh by position (to 1e-6), so two vertices at the same rest position that
move differently in a key -- the two sides of the lip seam, a finger seam --
get each other's displacement: a split lower lip, spikes on the fingertips.
The fix is to stagger every such vertex but the first by 0.01 mm along Z, in
the Basis and in every key alike, so no key's displacement changes.

Positions are read from the Basis key block, not ``vertices.co``: in edit
mode the active key's leftovers can make the two differ by millimetres.

RE4 budget.  A RE4 mesh whose shape-key data exceeds 64 MiB loses every key.
RE-Mesh-Editor-MeshFixes stores, per target, only the rows its keys move, at
8 bytes a row and key; which keys share a target is its call, so only bounds
are known here: at least every key's own moved rows, at most every moved row
times every key.
"""

import numpy as np

#: Rest positions closer than this count as one (RE-Mesh-Editor's matching).
MATCH = 1e-6
#: How far each extra coincident vertex is moved, in metres.
STEP = 1e-5
#: Displacements closer than this are the same.
SAME = 1e-7
#: RE4's shape-key data limit and bytes per stored row and key.
RE4_LIMIT = 64 * 1024 * 1024
ROW_BYTES = 8


def seam_groups(basis, keys):
    """Index arrays of vertices sharing a Basis position (to MATCH) whose
    displacement differs in at least one of *keys* (each N x 3, absolute)."""
    if not len(basis) or not keys:
        return []
    q = np.round(np.asarray(basis, float) / MATCH).astype(np.int64)
    _u, inv, counts = np.unique(q, axis=0, return_inverse=True, return_counts=True)
    inv = inv.reshape(-1)
    shared = np.flatnonzero(counts[inv] > 1)
    if not len(shared):
        return []
    order = shared[np.argsort(inv[shared], kind="stable")]
    cuts = np.flatnonzero(np.diff(inv[order])) + 1
    groups = np.split(order, cuts)
    disp = [np.asarray(k, float) - basis for k in keys]
    out = []
    for g in groups:
        if any(np.abs(d[g] - d[g[0]]).max() > SAME for d in disp):
            out.append(g)
    return out


def seam_offsets(groups, step=STEP):
    """``{vertex index: z offset}``: every vertex of a group but the first,
    stepped 1, 2, 3 ... times *step*."""
    out = {}
    for g in groups:
        for k, vi in enumerate(g[1:], 1):
            out[int(vi)] = k * step
    return out


def moved_rows(basis, keys):
    """``(sum over keys of the rows each moves, rows moved by any key)``."""
    if not keys:
        return 0, 0
    any_moved = np.zeros(len(basis), dtype=bool)
    total = 0
    for k in keys:
        m = np.linalg.norm(np.asarray(k, float) - basis, axis=1) > SAME
        total += int(m.sum())
        any_moved |= m
    return total, int(any_moved.sum())


def re4_budget(per_mesh):
    """``(low bytes, high bytes)`` for one .mesh from ``[(sum, union, n keys)]``
    of its objects (see moved_rows).  Keys of one name on several submeshes
    are one channel in the file, so *n keys* counts names, not objects' keys."""
    low = sum(s for s, _u, _n in per_mesh) * ROW_BYTES
    rows = sum(u for _s, u, _n in per_mesh)
    keys = max((n for _s, _u, n in per_mesh), default=0)
    return low, rows * keys * ROW_BYTES


# ── Blender side ────────────────────────────────────────────────────────────

def _coords(block, n):
    a = np.empty(n * 3, dtype=np.float64)
    block.data.foreach_get("co", a)
    return a.reshape(n, 3)


def key_coords(obj):
    """``(basis, [key, ...], [key names])`` from *obj*'s shape keys, or None
    when it has fewer than two."""
    sk = obj.data.shape_keys
    if sk is None or len(sk.key_blocks) < 2:
        return None
    n = len(obj.data.vertices)
    ref = sk.reference_key
    basis = _coords(ref, n)
    others = [b for b in sk.key_blocks if b != ref]
    return basis, [_coords(b, n) for b in others], [b.name for b in others]


def seam_count(obj):
    """How many vertices of *obj* the seam fix would move."""
    got = key_coords(obj)
    if got is None:
        return 0
    return sum(len(g) - 1 for g in seam_groups(got[0], got[1]))


def fix_seams(obj):
    """Stagger *obj*'s coincident seam vertices; returns how many moved."""
    got = key_coords(obj)
    if got is None:
        return 0
    offsets = seam_offsets(seam_groups(got[0], got[1]))
    if not offsets:
        return 0
    sz = abs(obj.matrix_world.to_scale().z) or 1.0
    idx = np.fromiter(offsets.keys(), dtype=np.int64)
    dz = np.fromiter(offsets.values(), dtype=np.float64) / sz
    n = len(obj.data.vertices)
    blocks = list(obj.data.shape_keys.key_blocks)
    for b in blocks:
        co = _coords(b, n)
        co[idx, 2] += dz
        b.data.foreach_set("co", co.reshape(-1))
    co = np.empty(n * 3, dtype=np.float64)
    obj.data.vertices.foreach_get("co", co)
    co = co.reshape(n, 3)
    co[idx, 2] += dz
    obj.data.vertices.foreach_set("co", co.reshape(-1))
    obj.data.update()
    return len(offsets)


def mesh_budget(meshes):
    """``(low, high)`` bytes of shape-key data for one .mesh made of *meshes*."""
    per = []
    names = set()
    for obj in meshes:
        got = key_coords(obj)
        if got is None:
            continue
        s, u = moved_rows(got[0], got[1])
        names.update(got[2])
        per.append((s, u, 0))
    per = [(s, u, len(names)) for s, u, _n in per]
    return re4_budget(per)
