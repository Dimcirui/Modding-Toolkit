"""core/unity: FBX object fileIDs, the binary FBX tree, and prefab state.

The fileID vectors are Unity's own (from splashedit-ng's fixture, Unity 6000.3).
The FBX and prefabs are written here: a body FBX with two meshes, a one-node
prop FBX (merged into the model root), and a prefab that hides one mesh, sets a
blend shape weight, nests a prefab holding the prop and switches that off.
"""

import os
import struct
import tempfile

import _harness

_harness.load("mtkunity", "core/unity/__init__.py")
import importlib  # noqa: E402

ids = importlib.import_module("mtkunity.fbx_ids")
tree = importlib.import_module("mtkunity.fbx_tree")
scene = importlib.import_module("mtkunity.prefab_scene")


# ── a minimal binary FBX (7400: 32-bit record headers) ──

def _prop(v):
    if isinstance(v, int):
        return b"L" + struct.pack("<q", v)
    v = v.encode() if isinstance(v, str) else v
    return b"S" + struct.pack("<I", len(v)) + v


def _record(name, props=(), children=(), base=0):
    body = b"".join(_prop(p) for p in props)
    head = 13 + len(name)
    kids = b""
    start = base + head + len(body)
    for build in children:
        k = build(start + len(kids))
        kids += k
    if children:
        kids += b"\x00" * 13
    end = base + head + len(body) + len(kids)
    return struct.pack("<IIIB", end, len(props), len(body), len(name)) + name.encode() + body + kids


def write_fbx(path, models, links):
    """models: (uid, name, kind); links: (child uid, parent uid), 0 = scene root."""
    out = tree.MAGIC + b"\x1a\x00" + struct.pack("<I", 7400)
    objs = [lambda b, m=m: _record("Model", (m[0], m[1] + "\x00\x01Model", m[2]), base=b) for m in models]
    cons = [lambda b, c=c: _record("C", ("OO", c[0], c[1]), base=b) for c in links]
    out += _record("Objects", (), objs, base=len(out))
    out += _record("Connections", (), cons, base=len(out))
    out += b"\x00" * 13
    with open(path, "wb") as f:
        f.write(out)


GUID_BODY = "a" * 32
GUID_PROP = "b" * 32
GUID_NEST = "c" * 32


def _pi(ident, guid, parent, mods, removed=""):
    lines = "".join(
        "    - target: {fileID: %d, guid: %s, type: 3}\n      propertyPath: %s\n      value: %s\n"
        "      objectReference: {fileID: 0}\n" % (t, guid, p, v) for t, p, v in mods)
    return ("--- !u!1001 &%d\nPrefabInstance:\n  m_ObjectHideFlags: 0\n  m_Modification:\n"
            "    m_TransformParent: {fileID: %d}\n    m_Modifications:\n%s"
            "    m_RemovedComponents: []\n    m_RemovedGameObjects: [%s]\n"
            "  m_SourcePrefab: {fileID: 100100000, guid: %s, type: 3}\n" % (ident, parent, lines, removed, guid))


def run():
    # 1. hash
    assert ids.xxh64(b"") == 0xEF46DB3751D8E999 and ids.xxh64(b"abc") == 0x44BC2CF5AD770999
    assert ids.xxh64(b"x" * 100) == ids.xxh64(bytes(b"x" * 100))
    assert ids.object_id("GameObject", "//RootNode/root") == 919132149155446097
    assert ids.object_id("Transform", "//RootNode/root") == -8679921383154817045
    assert ids.object_id("GameObject", "//RootNode/root/Circle2") == 3650834566929780429
    assert ids.object_id("SkinnedMeshRenderer", "//RootNode/root/Body") == 1630794972795428178
    print("  fileID hash                     OK -> XXH64 + Unity's vectors")

    tmp = tempfile.mkdtemp(prefix="mtk_unity_")
    body = os.path.join(tmp, "Body.fbx")
    write_fbx(body, [(10, "Armature", "Null"), (11, "Hips", "LimbNode"), (12, "Spine", "LimbNode"),
                     (20, "Body", "Mesh"), (21, "Under", "Mesh")],
              [(10, 0), (11, 10), (12, 11), (20, 0), (21, 0)])
    nodes = tree.read_tree(body)
    names = [(n.name, nodes[n.parent].name if n.parent >= 0 else None) for n in nodes]
    assert names == [("Armature", None), ("Hips", "Armature"), ("Spine", "Hips"),
                     ("Body", None), ("Under", None)], names
    paths = ids.node_paths(nodes)
    assert paths[2] == "//RootNode/root/Armature/Hips/Spine", paths
    prop = os.path.join(tmp, "Prop.fbx")
    write_fbx(prop, [(30, "Sofa", "Mesh")], [(30, 0)])
    assert ids.node_paths(tree.read_tree(prop)) == ["//RootNode/root"]          # merged into the root
    assert ids.node_paths(tree.read_tree(prop), preserve=True) == ["//RootNode/root/Sofa"]
    print("  binary FBX tree                 OK -> parents, paths, single-node merge")

    # 2. prefab: body instance, Under hidden, Body weight[1] = 100; a nested prefab with the prop, switched off
    smr = ids.object_id("SkinnedMeshRenderer", "//RootNode/root/Body")
    under_go = ids.object_id("GameObject", "//RootNode/root/Under")
    root_tf = ids.object_id("Transform", "//RootNode/root")
    spine_go = ids.object_id("GameObject", "//RootNode/root/Armature/Hips/Spine")
    nest = os.path.join(tmp, "Nest.prefab")
    with open(nest, "w", encoding="utf-8") as f:
        f.write("%YAML 1.1\n" + _pi(500, GUID_PROP, 0, [(919132149155446097, "m_IsActive", 0)]))
    avatar = os.path.join(tmp, "Avatar.prefab")
    inst = 1000
    stripped_tf = 2000
    stripped_spine = 2001
    with open(avatar, "w", encoding="utf-8") as f:
        f.write("%YAML 1.1\n")
        f.write(_pi(inst, GUID_BODY, 0, [(under_go, "m_IsActive", 0),
                                         (smr, "m_BlendShapeWeights.Array.data[1]", 100),
                                         (919132149155446097, "m_Name", "Avatar")]))
        f.write(_pi(1001, GUID_NEST, stripped_tf, []))
        f.write("--- !u!4 &%d stripped\nTransform:\n  m_CorrespondingSourceObject: {fileID: %d, guid: %s, type: 3}\n"
                "  m_PrefabInstance: {fileID: %d}\n" % (stripped_tf, root_tf, GUID_BODY, inst))
        f.write("--- !u!1 &%d stripped\nGameObject:\n  m_CorrespondingSourceObject: {fileID: %d, guid: %s, type: 3}\n"
                "  m_PrefabInstance: {fileID: %d}\n" % (stripped_spine, spine_go, GUID_BODY, inst))
        f.write("--- !u!114 &3000\nMonoBehaviour:\n  m_GameObject: {fileID: %d}\n  m_Enabled: 1\n"
                "  m_Script: {fileID: 1661641543, guid: 2a2c05204084d904aa4945ccff20d8e5, type: 3}\n"
                % stripped_spine)
    table = {GUID_BODY: body, GUID_PROP: prop, GUID_NEST: nest}
    reader = scene.Reader(table.get)
    sc = reader.read(avatar)
    assert not reader.notes, reader.notes
    assert [r.name for r in sc.roots] == ["Avatar"], [r.name for r in sc.roots]
    shown = scene.shown_models(sc)
    assert [os.path.basename(m.path) for m in shown] == ["Body.fbx"], shown
    m = shown[0]
    live = {o.name: c.live() for o in m.objects.values() for c in o.comps if c.kind == "Renderer"}
    assert live == {"Body": True, "Under": False}, live
    w = [c.weights for o in m.objects.values() for c in o.comps if c.kind == "Renderer" and o.name == "Body"]
    assert w == [{1: 100.0}], w
    pb = sc.comps[3000]
    assert pb.owner.fbx is m and pb.owner.path() == "Avatar/Armature/Hips/Spine", pb.owner.path()
    prop_model = [x for x in sc.models if x.path == prop][0]
    assert prop_model.root.parent is m.root and not prop_model.root.live()
    print("  prefab state                    OK -> hidden mesh, weight override, nested prop off, bone owner")


if __name__ == "__main__":
    run()
