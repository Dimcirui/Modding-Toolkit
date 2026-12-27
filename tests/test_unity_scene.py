"""core/unity: FBX object fileIDs, the binary FBX tree, and prefab state.

The fileID vectors are Unity's own (from splashedit-ng's fixture, Unity 6000.3).
The FBX and prefabs are written here: a body FBX with two meshes, a one-node
prop FBX (merged into the model root), and a prefab that hides one mesh, sets a
blend shape weight, nests a prefab holding the prop and switches that off.
"""

import os
import struct
import tempfile
from types import SimpleNamespace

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


def check_skin_roots():
    # Blender's parsed element shape. IDs and OO links, not the spelling
    # of the joint or a stray weight array, establish a deforming Root.
    def elem(kind, *props, children=()):
        return SimpleNamespace(id=kind, props=list(props), elems=children)

    models = [elem(b"Model", i, b"Pelvis", b"Root") for i in range(1, 8)]
    models.append(elem(b"Model", 8, b"Hips", b"Null"))
    models.append(elem(b"Model", 9, b"Hips", b"LimbNode"))
    clusters = [elem(b"Deformer", 10 + i, b"", b"Cluster", children=[
        elem(b"Indexes", [0, 1]), elem(b"Weights", w)])
        for i, w in enumerate(([0., .4], [0., 0.], [1.], [1., 1.], [1., 1.]))]
    skin = elem(b"Deformer", 20, b"", b"Skin")
    mesh = elem(b"Geometry", 30, b"", b"Mesh")
    links = [(1, 10), (2, 11), (3, 12), (4, 13), (5, 14), (10, 6), (8, 10), (9, 10),
             (10, 20), (11, 20), (12, 20), (14, 30), (20, 30)]
    connections = [elem(b"C", b"OO", c, p) for c, p in links] + [elem(b"C", b"OP", 7, 10)]
    root = elem(b"", children=[elem(b"Objects", children=models + clusters + [skin, mesh]),
                               elem(b"Connections", children=connections)])
    tree.restore_skin_roots(root)
    assert [o.props[2] for o in models] == [b"LimbNode"] + [b"Root"] * 6 + [b"Null", b"LimbNode"]
    models[0].props[2] = b"Root"
    mesh.props[2] = b"Shape"
    tree.restore_skin_roots(root)
    assert models[0].props[2] == b"Root"
    print("  FBX skin roots                  OK -> weighted mesh joint only")


def run():
    check_skin_roots()
    # 1. hash
    assert ids.xxh64(b"") == 0xEF46DB3751D8E999 and ids.xxh64(b"abc") == 0x44BC2CF5AD770999
    assert ids.xxh64(b"x" * 100) == ids.xxh64(bytes(b"x" * 100))
    assert ids.object_id("GameObject", "//RootNode/root") == 919132149155446097
    assert ids.object_id("Transform", "//RootNode/root") == -8679921383154817045
    assert ids.object_id("GameObject", "//RootNode/root/Circle2") == 3650834566929780429
    assert ids.object_id("SkinnedMeshRenderer", "//RootNode/root/Body") == 1630794972795428178
    print("  fileID hash                     OK -> XXH64 + Unity's vectors")

    tmp = tempfile.mkdtemp(prefix="mtk_unity_")
    # The generic reader still counts live Cloth components but only MHWI
    # requests the per-vertex coefficients during import, including appends.
    cloth = os.path.join(tmp, "Cloth.prefab")
    with open(cloth, "w", encoding="utf8") as f:
        f.write("--- !u!1 &1\nGameObject:\n  m_Name: Dress\n  m_IsActive: 1\n"
                "--- !u!4 &2\nTransform:\n  m_GameObject: {fileID: 1}\n  m_Father: {fileID: 0}\n"
                "--- !u!183 &3\nCloth:\n  m_GameObject: {fileID: 1}\n  m_Enabled: 1\n"
                "  m_Coefficients:\n  - maxDistance: 0.25\n")
    plain = scene.Reader({}.get).read(cloth).comps[3]
    kept = scene.Reader({}.get, keep_cloth=True).read(cloth).comps[3]
    assert plain.live() and kept.live() and plain.kind == kept.kind == "Cloth"
    assert not plain.text and "maxDistance: 0.25" in kept.text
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

    old_meta = ("ModelImporter:\n  fileIDToRecycleName:\n    100000: //RootNode\n    100002: Hips\n"
                "    400002: Hips\n    13700000: Body\n    4300000: Body\n  externalObjects: {}\n")
    t = ids.table_ids(old_meta, nodes)
    assert t == {100000: (-1, "GameObject"), 100002: (1, "GameObject"), 400002: (1, "Transform"),
                 13700000: (3, "SkinnedMeshRenderer"), 4300000: (3, "Mesh")}, t
    new_meta = ("ModelImporter:\n  internalIDToNameTable:\n  - first:\n      4: 7\n    second: Spine\n"
                "  externalObjects: {}\n")
    assert ids.table_ids(new_meta, nodes) == {7: (2, "Transform")}
    assert ids.table_ids("  internalIDToNameTable: []\n  externalObjects: {}\n", nodes) == {}
    print("  old .meta name tables           OK -> fileIDToRecycleName, internalIDToNameTable")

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
    every = [(os.path.basename(pth), node, live) for pth, node, _c, live in scene.all_meshes(sc, reader)]
    assert sorted(every) == [("Body.fbx", "Body", True), ("Body.fbx", "Under", False), ("Prop.fbx", "Sofa", False)], every
    print("  prefab state                    OK -> hidden mesh, weight override, nested prop off, bone owner")

    # 3. an unpacked outfit prefab: own objects, m_Mesh into the FBX, Modular Avatar components
    mesh_id = ids.file_id("Mesh", "Under")
    outfit = os.path.join(tmp, "Outfit.prefab")
    with open(outfit, "w", encoding="utf-8") as f:
        f.write("%%YAML 1.1\n"
                "--- !u!1 &10\nGameObject:\n  m_Name: Outfit\n  m_IsActive: 1\n"
                "--- !u!4 &11\nTransform:\n  m_GameObject: {fileID: 10}\n  m_Father: {fileID: 0}\n"
                "--- !u!1 &20\nGameObject:\n  m_Name: Dress\n  m_IsActive: 1\n"
                "--- !u!4 &21\nTransform:\n  m_GameObject: {fileID: 20}\n  m_Father: {fileID: 11}\n"
                "--- !u!137 &22\nSkinnedMeshRenderer:\n  m_GameObject: {fileID: 20}\n  m_Enabled: 1\n"
                "  m_Materials:\n  - {fileID: 2100000, guid: " + GUID_PROP + ", type: 2}\n  - {fileID: 0}\n"
                "  m_Bones:\n  - {fileID: 31}\n  - {fileID: 0}\n  m_RootBone: {fileID: 31}\n"
                "  m_Mesh: {fileID: %d, guid: %s, type: 3}\n  m_BlendShapeWeights:\n  - 0\n  - 50\n"
                "--- !u!1 &30\nGameObject:\n  m_Name: Armature.1\n  m_IsActive: 1\n"
                "--- !u!4 &31\nTransform:\n  m_GameObject: {fileID: 30}\n  m_Father: {fileID: 11}\n"
                "--- !u!114 &32\nMonoBehaviour:\n  m_GameObject: {fileID: 30}\n  m_Enabled: 1\n"
                "  m_Script: {fileID: 11500000, guid: %s, type: 3}\n  mergeTarget:\n    referencePath: Armature\n"
                "  prefix: \n  suffix: _o\n  mangleNames: 1\n"
                "--- !u!114 &23\nMonoBehaviour:\n  m_GameObject: {fileID: 20}\n  m_Enabled: 1\n"
                "  m_Script: {fileID: 11500000, guid: %s, type: 3}\n  Bindings:\n  - ReferenceMesh:\n"
                "      referencePath: Body\n    Blendshape: Big\n    LocalBlendshape: \n"
                % (mesh_id, GUID_BODY, "d" * 32, "e" * 32))
    sc = reader.read(outfit)
    live = [(os.path.basename(pth), node, c.weights) for pth, node, c in scene.live_meshes(sc, reader)]
    assert live == [("Body.fbx", "Under", {0: 0.0, 1: 50.0})], live
    assert sc.comps[22].materials == {0: GUID_PROP, 1: ""}
    variant = os.path.join(tmp, "Variant.prefab")
    table[GUID_NEST] = outfit
    with open(variant, "w", encoding="utf-8") as f:
        mods = [(22, "m_Materials.Array.data[0]", ""), (22, "m_Materials.Array.size", "1"),
                (22, "m_RootBone", ""), (22, "m_Bones.Array.size", "1")]
        f.write(_pi(500, GUID_NEST, 0, mods).replace(
            "objectReference: {fileID: 0}", "objectReference: {fileID: 2100000, guid: " + GUID_BODY + "}", 1))
    override = reader.read(variant)
    assert override.comps[500 ^ 22].materials == {0: GUID_BODY}
    inherited = override.comps[500 ^ 22]
    assert inherited.refs == {"m_RootBone": [0], "m_Bones": [500 ^ 31]}
    assert scene.merge_armature_for(override, [inherited])[0] is override.objects[500 ^ 31]
    assert sc.comps[22].materials == {0: GUID_PROP, 1: ""}
    ma = [(o.name, t, pre, suf) for o, t, pre, suf in scene.merge_armatures(sc)]
    assert ma == [("Armature.1", "Armature", "", "_o")], ma
    # Two unpacked outfits with identical object names. The bounds root is
    # shared and the first rule in the prefab belongs to the other outfit.
    with open(variant, "w", encoding="utf-8") as f:
        f.write(_pi(500, GUID_NEST, 0, []))
        mods = [(22, "m_RootBone", ""), (22, "m_Bones.Array.data[1]", ""),
                (32, "prefix", "Dress_"), (32, "mergeTarget.referencePath", "Armature/Hips")]
        f.write(_pi(700, GUID_NEST, 0, mods).replace(
            "objectReference: {fileID: 0}", "objectReference: {fileID: %d}" % (500 ^ 31)))
    pair = reader.read(variant)
    a, b = pair.comps[500 ^ 22], pair.comps[700 ^ 22]
    assert scene.merge_armature_for(pair, [b]) is None  # conflicting bone references
    b.refs["m_Bones"][1] = 0
    assert scene.merge_armature_for(pair, [b]) == (pair.objects[700 ^ 31], "Armature/Hips", "Dress_", "_o")
    assert scene.merge_armature_for(pair, [a, b]) is None
    b.refs.clear()
    assert scene.merge_armature_for(pair, [b]) is None  # no avatar-wide sibling fallback
    assert scene.merge_armature_for(pair, [b], outfit=True)[0] is pair.objects[700 ^ 31]
    pair.comps[700 ^ 32].enabled = False
    assert scene.merge_armature_for(pair, [b], outfit=True) is None
    outer_root = scene.GameObject("Avatar")
    pair.objects[500 ^ 11].parent = outer_root
    pair.roots = [outer_root]
    a.refs.clear()
    assert scene.merge_armature_for(pair, [a])[0] is pair.objects[500 ^ 31]
    assert scene.merge_armature_for(pair, [b]) is None
    print("  outfit merge rules              OK -> skin references, conflicts and disabled components")

    # One fully resolved replacement skin under a body joint with a spacer.
    # A missing reference or the same name on another model is insufficient.
    joint, child, spacer = scene.GameObject("Hips"), scene.GameObject("Spine"), scene.GameObject("Locator")
    child.parent, joint.parent, spacer.parent = joint, spacer, m.objects[1]
    pair.objects.update({91: joint, 92: child})
    a.refs["m_Bones"] = [91, 92]
    parents = {"Hips": None, "Spine": "Hips"}
    assert scene.skin_attachment(pair, [a], body, parents) == "Hips"
    assert scene.skin_attachment(pair, [a], prop, parents) is None
    a.refs["m_Bones"].append(0)
    assert scene.skin_attachment(pair, [a], body, parents) is None
    print("  unpacked attachment             OK -> verified parent and complete joint subtree")
    sync = [(o.name, b) for o, b in scene.blendshape_syncs(sc)]
    assert sync == [("Dress", [("Body", "Big", "Big")])], sync
    # PhysBone (root transform + ignore list) and a collider, on the outfit's own bones
    pb_prefab = os.path.join(tmp, "Pb.prefab")
    with open(pb_prefab, "w", encoding="utf-8") as f:
        f.write("%YAML 1.1\n"
                "--- !u!1 &1\nGameObject:\n  m_Name: Skirt\n  m_IsActive: 1\n"
                "--- !u!4 &2\nTransform:\n  m_GameObject: {fileID: 1}\n  m_Father: {fileID: 0}\n"
                "--- !u!1 &3\nGameObject:\n  m_Name: Bow\n  m_IsActive: 1\n"
                "--- !u!4 &4\nTransform:\n  m_GameObject: {fileID: 3}\n  m_Father: {fileID: 2}\n"
                "--- !u!114 &5\nMonoBehaviour:\n  m_GameObject: {fileID: 1}\n  m_Enabled: 1\n"
                "  rootTransform: {fileID: 2}\n  ignoreTransforms:\n  - {fileID: 4}\n"
                "  endpointPosition: {x: 0, y: 0, z: 0}\n"
                "--- !u!114 &6\nMonoBehaviour:\n  m_GameObject: {fileID: 3}\n  m_Enabled: 1\n"
                "  rootTransform: {fileID: 0}\n  shapeType: 0\n  insideBounds: 0\n")
    sc = reader.read(pb_prefab)
    pbs = [(r.name, [i.name for i in ign]) for r, ign in scene.physbones(sc)]
    assert pbs == [("Skirt", ["Bow"])], pbs
    assert [o.name for o in scene.colliders(sc)] == ["Bow"]
    print("  unpacked outfit prefab          OK -> m_Mesh by name hash, Merge Armature, Blendshape Sync, PhysBone")

    # An inherited local fileID crosses two instance boundaries. References
    # overridden in the middle file, however, start in that file's ID space.
    with open(pb_prefab, encoding="utf-8") as f:
        base = f.read().replace("  endpointPosition:", "  colliders:\n  - {fileID: 6}\n  endpointPosition:")
    with open(pb_prefab, "w", encoding="utf-8") as f:
        f.write(base)
    table[GUID_NEST] = pb_prefab
    mods = [(5, "radius", "0.08"), (5, "endpointPosition.y", "0.06"),
            (5, "radiusCurve.m_Curve.Array.size", "1"),
            (5, "radiusCurve.m_Curve.Array.data[0].value", "0.5"),
            (4, "m_LocalPosition.z", "0.9"), (5, "colliders.Array.size", "2"),
            (5, "colliders.Array.data[1]", "")]
    middle = _pi(500, GUID_NEST, 0, mods).replace(
        "data[1]\n      value: \n      objectReference: {fileID: 0}",
        "data[1]\n      value: \n      objectReference: {fileID: 42}")
    with open(variant, "w", encoding="utf-8") as f:
        f.write(middle + "--- !u!114 &42 stripped\nMonoBehaviour:\n"
                "  m_CorrespondingSourceObject: {fileID: 6}\n  m_PrefabInstance: {fileID: 500}\n"
                "--- !u!114 &43 stripped\nMonoBehaviour:\n"
                "  m_CorrespondingSourceObject: {fileID: 5}\n  m_PrefabInstance: {fileID: 500}\n")
    outer = os.path.join(tmp, "Outer.prefab")
    table["a" * 32] = variant
    with open(outer, "w", encoding="utf-8") as f:
        f.write(_pi(8000, "a" * 32, 0, [(43, "multiChildType", "1")]))
        f.write(_pi(9000, "a" * 32, 0, [(42, "m_Enabled", "0")]))
    sc = reader.read(outer)
    assert len(scene.physbones(sc)) == 2 and len(scene.colliders(sc)) == 1
    c = sc.comps[8000 ^ 43]
    assert c.physics["multiChildType"] == 1 and c.physics["radius"] == .08
    assert c.physics["endpointPosition"] == (0, .06, 0)
    assert c.physics["radiusCurve"] == [(0., .5, 0., 0.)]
    assert scene._root(sc, c).name == "Skirt"
    bow, = scene.ignored_objects(sc, c)
    assert bow.name == "Bow" and bow.tf[0][2] == .9
    assert c.refs["colliders"] == [8000 ^ 500 ^ 6, 8000 ^ 42]
    assert all(sc.comps[i].owner is bow for i in c.refs["colliders"])
    assert not sc.comps[9000 ^ 42].live()
    assert "multiChildType" not in sc.comps[9000 ^ 43].physics
    print("  nested PhysBones               OK -> aliases, overrides, live colliders, isolated instances")


if __name__ == "__main__":
    run()
