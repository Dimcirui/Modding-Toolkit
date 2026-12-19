"""The Model node tree of a binary FBX: names, parents, which nodes are meshes.

Reads Model, Material and Connections. Only the material index array is
needed from Geometry, to recover the order of Unity submeshes. Blender's
importer and this reader both require a binary FBX.
"""

import struct
import zlib

MAGIC = b"Kaydara FBX Binary  \x00"


class FbxError(Exception):
    pass


class Node:
    __slots__ = ("uid", "name", "kind", "parent", "materials", "material_order")

    def __init__(self, uid, name, kind):
        self.uid, self.name, self.kind, self.parent = uid, name, kind, -1
        self.material_order = ()
        self.materials = []  # FBX slot order is connection order, not object order

    @property
    def is_mesh(self):
        return self.kind == "Mesh"

    def __repr__(self):
        return "Node(%r, %r, parent=%d)" % (self.name, self.kind, self.parent)


def is_binary_fbx(path):
    with open(path, "rb") as f:
        return f.read(len(MAGIC)) == MAGIC


def restore_skin_roots(root):
    """Mark weighted Root models as bones in Blender's in-memory FBX tree.

    The legacy importer treats Root like Null even when a skin uses it as
    a joint. Only follow Model -> Cluster -> Skin -> mesh Geometry links.
    A scene root or an empty cluster is not evidence of a deforming bone.
    """
    objects = next((e.elems for e in root.elems if e.id == b"Objects"), ())
    models = {e.props[0]: e for e in objects
              if e.id == b"Model" and len(e.props) >= 3 and e.props[2] == b"Root"}
    if not models:
        return
    connections = next((e.elems for e in root.elems if e.id == b"Connections"), ())
    links = [(e.props[1], e.props[2]) for e in connections
             if e.id == b"C" and len(e.props) >= 3 and e.props[0] == b"OO"]
    meshes = {e.props[0] for e in objects
              if e.id == b"Geometry" and len(e.props) >= 3 and e.props[2] == b"Mesh"}
    deformers = {e.props[0]: e for e in objects if e.id == b"Deformer" and len(e.props) >= 3}
    skins = {c for c, p in links if p in meshes and c in deformers and deformers[c].props[2] == b"Skin"}
    clusters = {c for c, p in links if p in skins and c in deformers and deformers[c].props[2] == b"Cluster"}
    for model, cluster in links:
        if model not in models or cluster not in clusters:
            continue
        arrays = {e.id: e.props[0] for e in deformers[cluster].elems if e.props}
        indices, weights = arrays.get(b"Indexes", ()), arrays.get(b"Weights", ())
        if len(indices) == len(weights) and any(i >= 0 and w > 0 for i, w in zip(indices, weights)):
            models[model].props[2] = b"LimbNode"


def _props(data, pos, count):
    out = []
    for _ in range(count):
        t = data[pos:pos + 1]
        pos += 1
        if t in b"YCIFDL":
            size = {b"Y": 2, b"C": 1, b"I": 4, b"F": 4, b"D": 8, b"L": 8}[t]
            fmt = {b"Y": "<h", b"C": "<?", b"I": "<i", b"F": "<f", b"D": "<d", b"L": "<q"}[t]
            out.append(struct.unpack_from(fmt, data, pos)[0])
            pos += size
        elif t in b"SR":
            (n,) = struct.unpack_from("<I", data, pos)
            out.append(bytes(data[pos + 4:pos + 4 + n]))
            pos += 4 + n
        elif t in b"fdlibc":
            _length, _enc, n = struct.unpack_from("<III", data, pos)
            out.append(None)                         # arrays are never needed here
            pos += 12 + n
        else:
            raise FbxError("unknown FBX property type %r" % t)
    return out, pos


def _records(data, pos, end, wide):
    """(name, props, children start, record end) of the records in [pos, end)."""
    head = 25 if wide else 13
    fmt = "<QQQB" if wide else "<IIIB"
    while pos + head <= end:
        rec_end, nprops, plen, nlen = struct.unpack_from(fmt, data, pos)
        if rec_end == 0:
            return
        name = bytes(data[pos + head:pos + head + nlen])
        pstart = pos + head + nlen
        yield name, pstart, nprops, pstart + plen, rec_end
        pos = rec_end


def _name(raw):
    """``b"Hips\\x00\\x01Model"`` -> ``"Hips"``."""
    return raw.split(b"\x00\x01")[0].decode("utf-8", "replace")


def _material_order(data, start, end, wide):
    """Unity creates submeshes on first use, omitting unused FBX slots."""
    for name, _, _, child, stop in _records(data, start, end, wide):
        if name != b"LayerElementMaterial":
            continue
        for key, pos, _, _, limit in _records(data, child, stop, wide):
            if key != b"Materials" or data[pos:pos + 1] != b"i":
                continue
            count, enc, length = struct.unpack_from("<III", data, pos + 1)
            if not count or count > 16_000_000 or pos + 13 + length > limit:
                return ()
            raw = data[pos + 13:pos + 13 + length]
            if enc:
                try:
                    raw = zlib.decompressobj().decompress(raw, count * 4 + 1)
                except zlib.error:
                    return ()
            if len(raw) == count * 4:
                return tuple(dict.fromkeys(i for i, in struct.iter_unpack("<i", raw) if i >= 0))
    return ()


def read_tree(path):
    """Model nodes of *path*, parents before children."""
    with open(path, "rb") as f:
        data = f.read()
    if not data.startswith(MAGIC):
        raise FbxError("not a binary FBX: " + path)
    (version,) = struct.unpack_from("<I", data, 23)
    wide = version >= 7500
    models, materials, orders, links = {}, {}, {}, []
    for name, pstart, nprops, cstart, end in _records(data, 27, len(data), wide):
        if name == b"Objects":
            for sub, sp, sn, sc, se in _records(data, cstart, end, wide):
                if sub == b"Geometry" and sn >= 3:
                    props, _ = _props(data, sp, 3)
                    if props[2] == b"Mesh":
                        orders[props[0]] = _material_order(data, sc, se, wide)
                elif sub == b"Material" and sn >= 2:
                    props, _ = _props(data, sp, 2)
                    materials[props[0]] = _name(props[1])
                elif sub == b"Model":
                    props, _ = _props(data, sp, sn)
                    if len(props) >= 3:
                        uid = props[0]
                        models[uid] = Node(uid, _name(props[1]), props[2].decode("utf-8", "replace"))
        elif name == b"Connections":
            for sub, sp, sn, _sc, _se in _records(data, cstart, end, wide):
                if sub == b"C":
                    props, _ = _props(data, sp, sn)
                    if len(props) >= 3 and props[0] == b"OO":
                        links.append((props[1], props[2]))
    for child, parent in links:
        if child in materials and parent in models:
            models[parent].materials.append(materials[child])
        elif child in orders and parent in models:
            models[parent].material_order = orders[child]
    parent_of = {c: p for c, p in links if c in models and p in models}
    order, index = [], {}

    def visit(uid, seen=()):
        if uid in index or uid in seen:
            return
        p = parent_of.get(uid)
        if p is not None:
            visit(p, seen + (uid,))
        index[uid] = len(order)
        order.append(models[uid])

    for uid in models:                              # file order, parents first
        visit(uid)
    for n in order:
        p = parent_of.get(n.uid)
        n.parent = index[p] if p is not None else -1
    return order

