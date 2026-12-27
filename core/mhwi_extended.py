"""core/mhwi_extended.py -- the extended-bones block of a .mod3 (pure logic, no bpy).

A .mod3 holds 255 bones.  Anforthy's MHWI-ExtendedBones runtime (a plugin the player
installs) reads the rest from a block behind the index buffer.  The file stays a valid
.mod3: its own skeleton, skin, .ctc and .ccl cover the *core* bones, and a vertex that
follows an extended bone falls back to the nearest core one.

The layout and the limits follow the author's writer for runtime 0.27.1 (see NOTICE.md).
A *domain* is a set of chains solved together: the first is the native .ctc, the others
live in the block only.
"""

from collections import Counter
import hashlib
import json
import struct

import numpy as np

RUNTIME, VERSION = "MHWI-ExtendedBones", "0.27.1"
URL = "https://github.com/Anforthy/MHWI-ExtendedBones/releases/tag/v0.27.1"
MAGIC = b"WJ18MHW\0"

CORE_LIMIT, JOINT_LIMIT = 255, 767
CHAIN_LIMIT, NODE_LIMIT, CHAIN_NODES = 147, 512, (2, 24)
DOMAIN_LIMIT, DOMAIN_COLLIDERS = 5, 24
CORE_NODES = 100            # what one native .ctc is filled up to
FIRST_ID, LAST_FILE_ID = 512, 511
NONE = 65535
CTC_HEAD, CTC_CHAIN, CTC_NODE, CCL_HEAD, CCL_ITEM = 80, 80, 112, 16, 64
VERTEX = 32                 # position, normal, tangent, one UV, 4 weights, 4 bones
VERTEX_TYPE = 0xF637401C
#: chain flags the runtime takes: limits, end rotation and stretch, with or without colliders
CHAIN_FLAGS, COLLIDE = 0x2700, 4


class ExtendedError(ValueError):
    """*key* names the message, *values* fill it."""

    def __init__(self, key, **values):
        super().__init__(f"{key} {values}")
        self.key, self.values = key, values


def require(ok, key, **values):
    if not ok:
        raise ExtendedError(key, **values)


def is_physics_id(i):
    return 150 <= i <= 245 or 260 <= i


# ---------------------------------------------------------------------------
# which bones and chains go where
# ---------------------------------------------------------------------------

class Layout:
    """``core`` / ``extended``: bone ids, parents first; ``new_id``: id -> id in the files;
    ``domains``: chain indices of each domain, the native one first; ``fallback``: bone ->
    the core bone standing in for it."""


def layout(ids, parents, chains, mass, anchors=()):
    """*ids* parents first, *parents* {id: id or None}, *chains* lists of ids from root to
    tip, *mass* {id: weight}, *anchors* the bones colliders sit on.

    Every bone that is no chain node has to be in the core, and a chain is never cut."""
    present = set(ids)
    require(len(present) == len(ids), "layout")
    require(all(0 <= i <= LAST_FILE_ID for i in ids), "bone_name",
            name=next((i for i in ids if not 0 <= i <= LAST_FILE_ID), "?"))
    require(len(ids) <= JOINT_LIMIT, "joints", n=len(ids), cap=JOINT_LIMIT)
    require(len(chains) <= CHAIN_LIMIT, "chains", n=len(chains), cap=CHAIN_LIMIT)
    owner = {}
    for j, path in enumerate(chains):
        require(CHAIN_NODES[0] <= len(path) <= CHAIN_NODES[1], "chain_nodes",
                name=path[0] if path else "?", n=len(path), cap=CHAIN_NODES[1])
        for i in path:
            require(i in present and i not in owner, "chain_bone", name=i)
            owner[i] = j
    require(len(owner) <= NODE_LIMIT, "nodes", n=len(owner), cap=NODE_LIMIT)

    def closed(nodes):
        out, todo = set(), list(nodes)
        while todo:
            i = todo.pop()
            if i is None or i in out:
                continue
            out.add(i)
            todo.append(parents[i])
            if i in owner:
                todo.extend(chains[owner[i]])
        return out

    def above(path):
        """The chain *path* hangs from, or None."""
        i = parents[path[0]]
        while i is not None and i not in owner:
            i = parents[i]
        return None if i is None else owner[i]

    depth = {}

    def visit(j, seen=()):
        require(j not in seen, "layout")
        if j not in depth:
            up = above(chains[j])
            depth[j] = 0 if up is None else visit(up, seen + (j,)) + 1
        return depth[j]
    for j in range(len(chains)):
        visit(j)

    core = closed((present - owner.keys()) | set(anchors))
    require(len(core) <= CORE_LIMIT, "fixed_bones", n=len(core), cap=CORE_LIMIT)
    require(len(core & owner.keys()) <= CORE_NODES, "nodes",
            n=len(core & owner.keys()), cap=CORE_NODES)
    load = {i: float(mass.get(i, 0.0)) for i in ids}
    for i in reversed(ids):
        if parents[i] is not None:
            load[parents[i]] += load[i]
    for j in sorted(range(len(chains)), key=lambda j: -load[chains[j][0]]):
        trial = core | closed(chains[j])
        if len(trial) <= CORE_LIMIT and len(trial & owner.keys()) <= CORE_NODES:
            core = trial

    out = Layout()
    out.core = [i for i in ids if i in core]
    out.extended = [i for i in ids if i not in core]
    by_depth = sorted(range(len(chains)), key=lambda j: depth[j])
    native = [j for j in by_depth if chains[j][0] in core]
    rest = [j for j in by_depth if chains[j][0] not in core]
    require(native and rest, "no_domain")

    # later domains: a chain never comes before the one it hangs from
    base = {i for i in ids if not is_physics_id(i)}
    rank = {j: 0 for j in native}
    windows = [set(base) for _ in range(DOMAIN_LIMIT - 1)]
    groups = [[] for _ in windows]
    fixed = closed(anchors)
    for j in rest:
        first = rank.get(above(chains[j]), 0)
        need = closed(chains[j]) | fixed
        fits = [k for k, w in enumerate(windows) if k + 1 >= first and len(w | need) <= CORE_LIMIT]
        require(fits, "window")
        k = min(fits, key=lambda k: (first > 0 and k + 1 != first, len(windows[k] | need)))
        windows[k] |= need
        groups[k].append(j)
        rank[j] = k + 1
    out.domains = [native] + [g for g in groups if g]

    # Selection by mass can put the Blender bone numbered 150 outside
    # the carrier. Number its actual native chains independently, preserving
    # all fixed IDs and their collision references. The runtime-only table
    # must still have its own disjoint IDs >= FIRST_ID.
    out.new_id = {i: i for i in out.core if i not in owner}
    taken = set(out.new_id)
    active = (i for block in (range(150, 200), range(300, 512))
              for i in block if i not in taken)
    tips = (i for block in (range(300, 512), range(200, 246), range(260, 300))
            for i in block if i not in taken)
    for terminal, pool in ((False, active), (True, tips)):
        for j in native:
            for i in (chains[j][-1:] if terminal else chains[j][:-1]):
                nr = next(pool, None)
                require(nr is not None, "layout")
                taken.add(nr)
                out.new_id[i] = nr
    out.new_id.update({i: FIRST_ID + k for k, i in enumerate(out.extended)})

    out.fallback = {}
    for i in ids:
        out.fallback[i] = i if i in core else out.fallback[parents[i]]
    return out


# ---------------------------------------------------------------------------
# physics
# ---------------------------------------------------------------------------

def split_ctc(blob):
    """``(header, [(chain, [node])])`` of a .ctc."""
    n_chains, n_nodes = struct.unpack_from("<2I", blob, 16)
    require(len(blob) == CTC_HEAD + CTC_CHAIN * n_chains + CTC_NODE * n_nodes, "physics_file")
    at, out = CTC_HEAD + CTC_CHAIN * n_chains, []
    for k in range(n_chains):
        chain = blob[CTC_HEAD + CTC_CHAIN * k:CTC_HEAD + CTC_CHAIN * (k + 1)]
        nodes = []
        count, = struct.unpack_from("<I", chain)
        require(count <= (len(blob) - at) // CTC_NODE, "physics_file")
        for _ in range(count):
            nodes.append(blob[at:at + CTC_NODE])
            at += CTC_NODE
        out.append((chain, nodes))
    require(at == len(blob), "physics_file")
    return blob[:CTC_HEAD], out


def split_ccl(blob):
    n = struct.unpack_from("<I", blob, 8)[0]
    require(len(blob) == CCL_HEAD + CCL_ITEM * n, "physics_file")
    return blob[:CCL_HEAD], [blob[CCL_HEAD + CCL_ITEM * k:CCL_HEAD + CCL_ITEM * (k + 1)] for k in range(n)]


def node_id(node):
    return struct.unpack_from("<I", node, 72)[0]


def unlock_ids(blob):
    """Validate the external CTC, returning only active IDs needing part unlock.

    Never inspect the runtime's private, embedded domain stream as a file.
    Legacy low IDs on manually authored chains are not reassigned here.
    """
    result = set()
    seen = set()
    for _chain, nodes in split_ctc(blob)[1]:
        for k, node in enumerate(nodes):
            i = node_id(node)
            require(i <= LAST_FILE_ID and i not in seen and not 246 <= i <= 259,
                    "chain_bone", name=i)
            seen.add(i)
            if k + 1 < len(nodes):
                require(not 200 <= i < 300, "chain_bone", name=i)
                if i >= 300:
                    result.add(i)
    return result


def collider_ids(item):
    return struct.unpack_from("<2H", item, 4)


def _pack_ctc(head, chains):
    head = bytearray(head)
    struct.pack_into("<2I", head, 16, len(chains), sum(len(n) for _c, n in chains))
    return bytes(head) + b"".join(c for c, _n in chains) + b"".join(x for _c, n in chains for x in n)


def _pack_ccl(head, items):
    head = bytearray(head)
    struct.pack_into("<2I", head, 8, len(items), CCL_ITEM * len(items))
    return bytes(head) + b"".join(items)


def physics(plan, ctc, ccl, near):
    """The part's whole .ctc / .ccl, rearranged into *plan*'s domains.

    *near(collider index, chain indices)* is the distance used to keep the closest
    colliders where a domain has room for fewer than there are.  Returns a dict: ``ctc``
    / ``ccl`` (native domain), ``full_ctc`` / ``full_ccl``, ``rows`` (the domain table) and
    what had to be left out: ``ground`` chains, ``far`` colliders."""
    chead, chains = split_ctc(ctc)
    lhead, items = split_ccl(ccl)
    out_chains, out_items, rows, ground, far = [], [], [], 0, set()

    def renamed(node):
        node = bytearray(node)
        struct.pack_into("<I", node, 72, plan.new_id[node_id(node)])
        return bytes(node)

    def moved(item):
        item = bytearray(item)
        struct.pack_into("<2H", item, 4, *(plan.new_id[i] for i in collider_ids(item)))
        return bytes(item)

    for group in plan.domains:
        first, colliding = len(out_chains), []
        for j in group:
            chain, nodes = bytearray(chains[j][0]), chains[j][1]
            flags = struct.unpack_from("<I", chain, 4)[0]
            ground += bool(flags & 8)
            if flags & COLLIDE:
                colliding.append(j)
            struct.pack_into("<I", chain, 4, CHAIN_FLAGS | (flags & COLLIDE))
            out_chains.append((bytes(chain), [renamed(n) for n in nodes]))
        used = list(range(len(items))) if colliding else []
        if len(used) > DOMAIN_COLLIDERS:
            ranked = sorted(used, key=lambda k: near(k, colliding))
            used = sorted(ranked[:DOMAIN_COLLIDERS])
            far.update(ranked[DOMAIN_COLLIDERS:])
        rows.append((first, len(out_items), len(used), len(group)))
        out_items += [moved(items[k]) for k in used]
    n_chains, n_items = rows[0][3], rows[0][2]
    return dict(ctc=_pack_ctc(chead, out_chains[:n_chains]), ccl=_pack_ccl(lhead, out_items[:n_items]),
                full_ctc=_pack_ctc(chead, out_chains), full_ccl=_pack_ccl(lhead, out_items),
                rows=[r[:3] for r in rows], ground=ground, far=len(far))


# ---------------------------------------------------------------------------
# the .mod3
# ---------------------------------------------------------------------------

def _cut(blob, at, size, n):
    return [blob[at + size * k:at + size * (k + 1)] for k in range(n)]


class Carrier:
    """The parts of a v237 .mod3 the block refers to."""

    def __init__(self, blob):
        self.blob = blob
        require(blob[:6] == b"MOD\0\xed\0", "carrier", at="__init__ 1")
        self.bones, self.draws = struct.unpack_from("<2H", blob, 6)
        self.vertices, self.indices = struct.unpack_from("<2I", blob, 12)
        self.skeleton, = struct.unpack_from("<Q", blob, 48)
        self.draw_table, self.vb, self.fb, self.tail = struct.unpack_from("<4Q", blob, 72)
        self.end = (self.fb + 2 * self.indices + 3) & ~3

    def rows(self):
        """``(24-byte bone rows, local matrices, inverse bind matrices)``, one per bone."""
        n, at = self.bones, self.skeleton
        return (_cut(self.blob, at, 24, n), _cut(self.blob, at + 24 * n, 64, n),
                _cut(self.blob, at + 88 * n, 64, n))

    def stream(self, stride):
        require(self.vb + stride * self.vertices == self.fb, "stream")
        return np.frombuffer(self.blob, "u1", stride * self.vertices, self.vb).reshape(-1, stride)

    def check_draws(self):
        at = 0
        for d in range(self.draws):
            q = self.draw_table + 80 * d
            count, = struct.unpack_from("<H", self.blob, q + 2)
            start, skip, kind, _first, _n, add = struct.unpack_from("<6I", self.blob, q + 16)
            require(self.blob[q + 14] == VERTEX and kind == VERTEX_TYPE and not skip and start + add == at, "stream")
            at += count
        require(at == self.vertices, "stream")


def quantise(weights):
    """Rows of weights as integers that sum to 1023; empty rows stay empty."""
    total = weights.sum(axis=1, keepdims=True)
    scaled = np.divide(weights * 1023.0, total, out=np.zeros_like(weights), where=total > 0)
    out = np.floor(scaled).astype("i4")
    rows = np.arange(len(out))
    out[rows, weights.argmax(axis=1)] += np.where(total[:, 0] > 0, 1023 - out.sum(axis=1), 0)
    return out


def skin(carrier, source, joints, weights, extended, stand_in):
    """``(skin bytes, mask bytes)`` for every vertex of the file.

    *source*: the row of each file vertex in *joints* / *weights* (8 influences, joint
    index and 0..1023) / *extended* (needs the runtime) / *stand_in* (core joint it is
    pinned to in the file).  Vertices the file can hold keep what the file says."""
    raw = carrier.stream(VERTEX)
    packed = raw[:, 24:28].copy().view("<u4")[:, 0]
    file_w = np.stack([(packed >> (10 * k)) & 1023 for k in range(3)], axis=1).astype("i4")
    file_w = np.column_stack([file_w, 1023 - file_w.sum(axis=1)])
    file_b = raw[:, 28:32].astype("i4")
    require(file_w.min() >= 0 and file_b.max() < carrier.bones, "carrier", at="skin 1")
    need = extended[source]
    require(need.any(), "nothing_extended")
    pinned = (file_w[need, 0] == 1023) & (file_b[need, 0] == stand_in[source[need]])
    require(pinned.all(), "carrier", at="skin 2")
    n = len(source)
    j, w = np.zeros((n, 8), "<u2"), np.zeros((n, 8), "<u2")
    j[:, :4], w[:, :4] = np.where(file_w > 0, file_b, 0), file_w
    j[need], w[need] = np.where(weights > 0, joints, 0)[source[need]], weights[source[need]]
    require((w.sum(axis=1) == 1023).all(), "carrier", at="skin 3")
    return np.column_stack([j, w]).astype("<u2").tobytes(), need.astype("u1").tobytes()


def attach(carrier, bones, parents, mirror, phys, skin_bytes, mask):
    """The finished .mod3.  *bones*: ``(rows, locals, inverses)`` of every joint, core first."""
    require(carrier.end == carrier.tail and carrier.end < len(carrier.blob), "carrier", at="attach 1")
    n = len(parents)
    n_chains, n_nodes = struct.unpack_from("<2I", phys["full_ctc"], 16)
    n_items, = struct.unpack_from("<I", phys["full_ccl"], 8)
    ext = bytearray(64)
    for part in (b"".join(b"".join(x) for x in bones), struct.pack(f"<{n}H", *parents),
                 struct.pack(f"<{n}H", *range(n)), struct.pack(f"<{n}H", *mirror),
                 b"".join(struct.pack("<3H", *r) for r in phys["rows"]),
                 phys["full_ctc"], phys["full_ccl"], skin_bytes, mask):
        ext += bytes(-len(ext) % 16) + part
    ext += bytes(-len(ext) % 16)
    struct.pack_into("<8s9I", ext, 0, MAGIC, len(ext), carrier.bones, n, carrier.draws, carrier.vertices,
                     n_chains, n_nodes, n_items, len(phys["rows"]))
    out = bytearray(carrier.blob[:carrier.end]) + ext + carrier.blob[carrier.end:]
    struct.pack_into("<Q", out, 96, carrier.end + len(ext))
    return bytes(out)


def sections(blob):
    """``(header dict, {name: bytes})`` of the block, or None in an ordinary .mod3."""
    if len(blob) < 320 or blob[:6] != b"MOD\0\xed\0":
        return None
    end = Carrier(blob).end
    if blob[end:end + 8] != MAGIC:
        return None
    names = ("size", "core", "joints", "draws", "vertices", "chains", "nodes", "colliders", "domains")
    head = dict(zip(names, struct.unpack_from("<9I", blob, end + 8)))
    n, v = head["joints"], head["vertices"]
    at, out = 64, {}
    for name, size in (("bones", 152 * n), ("parents", 2 * n), ("order", 2 * n), ("mirror", 2 * n),
                       ("domains", 6 * head["domains"]),
                       ("ctc", CTC_HEAD + CTC_CHAIN * head["chains"] + CTC_NODE * head["nodes"]),
                       ("ccl", CCL_HEAD + CCL_ITEM * head["colliders"]), ("skin", 32 * v), ("mask", v)):
        at = (at + 15) & ~15
        out[name] = blob[end + at:end + at + size]
        at += size
    require((at + 15) & ~15 == head["size"] and end + head["size"] == struct.unpack_from("<Q", blob, 96)[0],
            "block")
    return head, out


def inspect(blob, ctc, ccl, *, details=None):
    """The runtime's entry conditions, plus the structure the block promises.
    Returns the statistics the config carries."""
    found = sections(blob)
    require(found is not None, "block")
    h, part = found
    c = Carrier(blob)
    c.check_draws()
    require(len(blob) < 128 * 1024 * 1024, "file_size")
    require(c.fb == c.vb + VERTEX * c.vertices and c.end + 64 < c.tail < len(blob), "stream")
    require((h["core"], h["draws"], h["vertices"]) == (c.bones, c.draws, c.vertices), "block")
    require(20 < h["core"] <= CORE_LIMIT < h["joints"] <= JOINT_LIMIT and 0 < h["vertices"] <= 2_000_000, "block")
    require(2 <= h["domains"] <= min(DOMAIN_LIMIT, h["chains"]) and h["chains"] <= CHAIN_LIMIT
            and 4 <= h["nodes"] <= NODE_LIMIT
            and h["colliders"] <= DOMAIN_COLLIDERS * h["domains"], "block")
    head, native = split_ctc(ctc)
    _lhead, items = split_ccl(ccl)
    require(head[:4] == b"CTC\0" and ccl[:4] == b"CCL\0", "physics_file")
    _full_head, chains = split_ctc(part["ctc"])
    _h, all_items = split_ccl(part["ccl"])
    nodes, own = sum(len(p) for _c, p in chains), sum(len(p) for _c, p in native)
    require(_full_head[:4] == b"CTC\0" and _h[:4] == b"CCL\0" and
            (len(chains), nodes, len(all_items)) == (h["chains"], h["nodes"], h["colliders"]), "physics_file")
    require(0 < len(native) < h["chains"] and 0 < own <= h["core"]
            and h["joints"] - h["core"] == nodes - own, "block")
    rows = [struct.unpack_from("<3H", part["domains"], 6 * k) for k in range(h["domains"])]
    require(rows[0] == (0, 0, len(items)) and rows[1][0] == len(native), "block")
    require(chains[:len(native)] == native and all_items[:len(items)] == items, "physics_file")
    require(len(part["mask"]) == h["vertices"] and max(part["mask"]) == 1, "nothing_extended")

    n = h["joints"]
    ids = [struct.unpack_from("<H", part["bones"], 24 * k)[0] for k in range(n)]
    parents = struct.unpack(f"<{n}H", part["parents"])
    require(len(set(ids)) == n and all(p == NONE or p < k for k, p in enumerate(parents)), "block")
    require(max(ids[:h["core"]]) <= LAST_FILE_ID < min(ids[h["core"]:]), "block")
    row, done = {i: k for k, i in enumerate(ids)}, set()
    all_nodes = {node_id(x) for _c, path in chains for x in path}
    require(len(all_nodes) == nodes and all_nodes <= set(ids), "physics_file")
    # The writer repeats CCL entries per domain. A multiset union preserves
    # identical entries within one domain without counting copies in others.
    merged, counts = Counter(), []
    for k, (start, off, count) in enumerate(rows):
        stop, end = rows[k + 1][:2] if k + 1 < len(rows) else (len(chains), len(all_items))
        require(start < stop <= len(chains) and off + count == end <= len(all_items)
                and count <= DOMAIN_COLLIDERS, "physics_file")
        group = all_items[off:end]
        require(all(i in row and row[i] < h["core"] for item in group for i in collider_ids(item)),
                "physics_file")
        merged |= Counter(group)
        counts.append(count)
    for chain, path in chains:
        require(CHAIN_NODES[0] <= len(path) <= CHAIN_NODES[1], "physics_file")
        path = [node_id(x) for x in path]
        require(struct.unpack_from("<I", chain, 4)[0] in (CHAIN_FLAGS, CHAIN_FLAGS | COLLIDE), "block")
        up = parents[row[path[0]]]
        while up != NONE and ids[up] not in all_nodes:
            up = parents[up]
        require(up == NONE or ids[up] in done, "chain_order")
        done.update(path)
    skinned = np.frombuffer(part["skin"], "<u2").reshape(-1, 16)
    require((skinned[:, 8:].sum(axis=1) == 1023).all() and skinned[:, :8].max() < n, "block")
    if details is not None:
        details.update(header=h, counts=counts, coverage=sum(merged.values()))
    return dict(core=h["core"], joints=n, draws=h["draws"], vertices=h["vertices"], chains=h["chains"],
                nodes=h["nodes"], active=sum(part["mask"]))


def config(model, files, statistics):
    """The text of ``plugins/MHWI-ExtendedBones/<part>.json``.  *model*: path below
    nativePC, ``pl/f_equip/pl001_0000/body/mod/f_body001_0000.mod3``; *files*: the bytes of
    the .mod3, .mrl3, .ctc and .ccl as they are on disk."""
    _pl, equip, equipment, part, _mod, _name = model.split("/")
    data = dict(schema=1, runtime=RUNTIME, version=VERSION,
                gender={"f": "female", "m": "male"}[equip[0]], equipment=equipment, part=part, model=model,
                statistics=statistics,
                sha256={k: hashlib.sha256(files[k]).hexdigest() for k in ("mod3", "mrl3", "ctc", "ccl")})
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"
