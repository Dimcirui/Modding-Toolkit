"""The Model node tree of a binary FBX: names, parents, which nodes are meshes.

Reads only ``Objects/Model`` and ``Connections``; geometry, arrays and every other
record are skipped by offset.  ASCII FBX raises ``FbxError`` (Blender's importer
does not take it either).
"""

import struct

MAGIC = b"Kaydara FBX Binary  \x00"


class FbxError(Exception):
    pass


class Node:
    __slots__ = ("uid", "name", "kind", "parent")

    def __init__(self, uid, name, kind):
        self.uid, self.name, self.kind, self.parent = uid, name, kind, -1

    @property
    def is_mesh(self):
        return self.kind == "Mesh"

    def __repr__(self):
        return "Node(%r, %r, parent=%d)" % (self.name, self.kind, self.parent)


def is_binary_fbx(path):
    with open(path, "rb") as f:
        return f.read(len(MAGIC)) == MAGIC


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


def read_tree(path):
    """Model nodes of *path*, parents before children."""
    with open(path, "rb") as f:
        data = f.read()
    if not data.startswith(MAGIC):
        raise FbxError("not a binary FBX: " + path)
    (version,) = struct.unpack_from("<I", data, 23)
    wide = version >= 7500
    models, links = {}, []
    for name, pstart, nprops, cstart, end in _records(data, 27, len(data), wide):
        if name == b"Objects":
            for sub, sp, sn, sc, _se in _records(data, cstart, end, wide):
                if sub == b"Model":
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

