"""The fileIDs Unity gives the objects of an imported model.

Since Unity 2019.3 (``fileIdsGeneration: 2``, empty ``internalIDToNameTable`` in
the .meta) an object's fileID is the XXH64 (seed 0) of
``Type:<type>-><path><n>`` read as a signed 64-bit integer:

* the model root is ``//RootNode/root``; the FBX nodes hang below it by name,
  ``//RootNode/root/Armature/Hips``;
* a GameObject uses its node path, a component the path plus ``/<type>``:
  ``Type:Transform->//RootNode/root/Armature/Hips/Transform0``;
* ``n`` counts repeats of one type and path, from 0;
* an FBX with a single top-level node merges it into the root, unless the
  importer's Preserve Hierarchy is on.

Measured on Shinano: every FBX object its prefabs reference resolves.
"""

import re
import struct

_M = (1 << 64) - 1
_P1, _P2, _P3, _P4, _P5 = (11400714785074694791, 14029467366897019727, 1609587929392839161,
                           9650029242287828579, 2870177450012600261)

#: component types a model's nodes can carry (renderers only on mesh nodes)
NODE_TYPES = ("GameObject", "Transform")
MESH_TYPES = ("SkinnedMeshRenderer", "MeshRenderer", "MeshFilter")
ROOT = "//RootNode/root"


def _rotl(x, r):
    return ((x << r) | (x >> (64 - r))) & _M


def _round(acc, lane):
    acc = (acc + lane * _P2) & _M
    return (_rotl(acc, 31) * _P1) & _M


def _merge(acc, v):
    acc ^= _round(0, v)
    return (acc * _P1 + _P4) & _M


def xxh64(data, seed=0):
    n, i = len(data), 0
    if n >= 32:
        v = [(seed + _P1 + _P2) & _M, (seed + _P2) & _M, seed & _M, (seed - _P1) & _M]
        while i + 32 <= n:
            for k in range(4):
                v[k] = _round(v[k], struct.unpack_from("<Q", data, i + 8 * k)[0])
            i += 32
        h = (_rotl(v[0], 1) + _rotl(v[1], 7) + _rotl(v[2], 12) + _rotl(v[3], 18)) & _M
        for k in range(4):
            h = _merge(h, v[k])
    else:
        h = (seed + _P5) & _M
    h = (h + n) & _M
    while i + 8 <= n:
        h ^= _round(0, struct.unpack_from("<Q", data, i)[0])
        h = (_rotl(h, 27) * _P1 + _P4) & _M
        i += 8
    if i + 4 <= n:
        h ^= (struct.unpack_from("<I", data, i)[0] * _P1) & _M
        h = (_rotl(h, 23) * _P2 + _P3) & _M
        i += 4
    while i < n:
        h ^= (data[i] * _P5) & _M
        h = (_rotl(h, 11) * _P1) & _M
        i += 1
    h ^= h >> 33
    h = (h * _P2) & _M
    h ^= h >> 29
    h = (h * _P3) & _M
    h ^= h >> 32
    return h


def file_id(type_name, path, n=0):
    h = xxh64(("Type:%s->%s%d" % (type_name, path, n)).encode("utf-8"))
    return h - (1 << 64) if h >> 63 else h


def object_id(type_name, node_path, n=0):
    """fileID of a node's GameObject or one of its components."""
    return file_id(type_name, node_path if type_name == "GameObject" else node_path + "/" + type_name, n)


def preserve_hierarchy(meta_text):
    m = re.search(r"(?m)^\s*preserveHierarchy:\s*(\d)", meta_text or "")
    return bool(m and m.group(1) == "1")


def node_paths(nodes, preserve=False):
    """Unity path of every node of an FBX tree (``fbx_tree.Node`` list, parents
    before children); the merged single top-level node gets the root path."""
    tops = [k for k, n in enumerate(nodes) if n.parent < 0]
    single = len(tops) == 1 and not preserve
    paths = []
    for n in nodes:
        if n.parent < 0:
            paths.append(ROOT if single else ROOT + "/" + n.name)
        else:
            paths.append(paths[n.parent] + "/" + n.name)
    return paths


def model_ids(nodes, preserve=False):
    """``{fileID: (node index or -1 for the root, type)}`` for a model's objects.

    The root (``-1``) only exists on its own when it was not merged with a node.
    """
    paths = node_paths(nodes, preserve)
    taken, out = {}, {}

    def put(k, t, p):
        key = (t, p)
        n = taken.get(key, 0)
        taken[key] = n + 1
        out[object_id(t, p, n)] = (k, t)

    if ROOT not in paths:
        for t in NODE_TYPES:
            put(-1, t, ROOT)
    for k, (node, p) in enumerate(zip(nodes, paths)):
        for t in NODE_TYPES + (MESH_TYPES if node.is_mesh else ()):
            put(k, t, p)
    return out
