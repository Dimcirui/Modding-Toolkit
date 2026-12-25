"""In-Blender check of core/unity/armature_merge.

    blender.exe --background --factory-startup --python-exit-code 1 --python tests/blender_unity_merge.py

Needs this addon (Modding-Toolkit-dev) in the 5.1 user addons.  A synthetic body
rig (Hips > Spine > Chest, Hips > Skirt) and an outfit rig, each with a weighted
mesh, the outfit's object scaled and rotated as FBX imports leave it:

* ``ma`` with a suffix: outfit ``Hips_o > Spine_o`` merge by name below the target,
  ``Skirt_o`` sits under ``Spine_o`` (the body's Skirt is under Hips) so it is
  copied in, ``Frill_o`` copied under the merged Spine;
* ``near``: same names, one bone 5 cm off -> copied, not merged.
* two MA outfits with overlapping physics joints, in both import orders.
In both, the meshes do not move at rest.
"""
import importlib
import math
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import bpy
from mathutils import Matrix, Vector

MOD = "Modding-Toolkit-dev"
import addon_utils  # noqa: E402
addon_utils.enable(MOD, default_set=True)
am = importlib.import_module(MOD + ".core.unity.armature_merge")
imp = importlib.import_module(MOD + ".core.unity.import_ops")

ok = True


def check(label, cond, extra=""):
    global ok
    ok &= bool(cond)
    print("[MERGE]", "OK " if cond else "BAD", label, extra)


def rig(name, bones, matrix=Matrix()):
    """bones: (name, parent, head) in world metres before *matrix*."""
    arm = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    bpy.context.scene.collection.objects.link(arm)
    arm.matrix_world = matrix
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    inv = matrix.inverted()
    for n, parent, head in bones:
        e = arm.data.edit_bones.new(n)
        e.head = inv @ Vector(head)
        e.tail = inv @ (Vector(head) + Vector((0, 0, 0.1)))
        if parent:
            e.parent = arm.data.edit_bones[parent]
    bpy.ops.object.mode_set(mode='OBJECT')
    me = bpy.data.meshes.new(name + "_mesh")
    pts = [Vector(h) + Vector((0.02, 0, 0.05)) for _n, _p, h in bones]
    me.from_pydata([inv @ p for p in pts], [], [])
    ob = bpy.data.objects.new(name + "_mesh", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = arm
    ob.matrix_world = matrix
    ob.modifiers.new("Armature", 'ARMATURE').object = arm
    for i, (n, _p, _h) in enumerate(bones):
        ob.vertex_groups.new(name=n).add([i], 1.0, 'REPLACE')
    return arm, ob


def world(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    out = [ev.matrix_world @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    return out


def reset():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)


BODY = [("Hips", None, (0, 0, 1.0)), ("Spine", "Hips", (0, 0, 1.1)), ("Chest", "Spine", (0, 0, 1.25)),
        ("Skirt", "Hips", (0, 0.05, 0.95))]
FBXISH = Matrix.Rotation(math.radians(90), 4, 'X') @ Matrix.Scale(0.01, 4)

# ── ma ──
reset()
body, body_mesh = rig("Body", BODY)
outfit, outfit_mesh = rig("Outfit", [("Hips_o", None, (0, 0, 1.0)), ("Spine_o", "Hips_o", (0, 0, 1.1)),
                                      ("Skirt_o", "Spine_o", (0, 0.05, 0.95)), ("Frill_o", "Spine_o", (0.1, 0, 1.12))],
                          FBXISH)
before = world(outfit_mesh)
rep = am.merge(bpy.context, body, outfit, mode="ma", target="Armature", suffix="_o", tag="Maid")
bones = body.data.bones
check("ma: merged by name", rep["merged"] == 2, rep)
check("ma: Skirt under another parent is copied, not merged into the body's", "Skirt_o" in bones and
      bones["Skirt_o"].parent.name == "Spine" and bones["Skirt"].parent.name == "Hips", [b.name for b in bones])
check("ma: Frill under merged Spine", "Frill" not in bones and bones.get("Frill_o") and
      bones["Frill_o"].parent.name == "Spine")
check("ma: outfit armature gone", "Outfit" not in bpy.data.objects)
check("ma: vertex groups point at body bones",
      all(vg.name in bones for vg in outfit_mesh.vertex_groups), [vg.name for vg in outfit_mesh.vertex_groups])
after = world(outfit_mesh)
d = max((a - b).length for a, b in zip(before, after))
check("ma: mesh unmoved at rest", d < 1e-5, "%.2e m" % d)
check("ma: copied bone keeps world head",
      ((body.matrix_world @ bones["Frill_o"].head_local) - Vector((0.1, 0, 1.12))).length < 1e-5)

# ── near ──
reset()
body, body_mesh = rig("Body", BODY)
outfit, outfit_mesh = rig("Outfit", [("Hips", None, (0, 0, 1.0)), ("Spine", "Hips", (0, 0, 1.15)),
                                      ("Bow", "Spine", (0, -0.1, 1.2))], FBXISH)
before = world(outfit_mesh)
rep = am.merge(bpy.context, body, outfit, mode="near")
bones = body.data.bones
check("near: Hips merged, Spine 5 cm off copied", rep["merged"] == 1 and "Spine_Outfit" in bones, rep)
check("near: Bow under the copied Spine", bones["Bow"].parent.name == "Spine_Outfit")
after = world(outfit_mesh)
d = max((a - b).length for a, b in zip(before, after))
check("near: mesh unmoved at rest", d < 1e-5, "%.2e m" % d)

# A secondary skeleton must not shadow the body's fuzzy preset match.
# A manually attached, offset joint should follow the explicit body anchor.
reset()
body, _ = rig("Body", BODY + [("Upper_leg.L", "Hips", (0.1, 0, 1.0))])
part, mesh = rig("Part", [("UpperLeg_L", None, (0.1, 0, 0.9)), ("Chest", None, (0, 0, 1.3)),
                         ("Strap", "Chest", (0, 0, 1.35))])
before = world(mesh)
rep = am.merge(bpy.context, body, part, attach="Chest")
names = rep["names"]
check("near: normalized aliases isolated", names["UpperLeg_L"] == "UpperLeg_L_Part" and
      mesh.vertex_groups[names["UpperLeg_L"]].weight(0) == 1)
check("near: explicit attachment", body.data.bones[names["Chest"]].parent.name == "Chest" and
      body.data.bones["Strap"].parent.name == names["Chest"])
check("near: attachment unmoved at rest", max((a - b).length for a, b in zip(before, world(mesh))) < 1e-5)

# A prefix removal can claim the previous name of another copied group.
reset()
body, _ = rig("Body", BODY)
outfit, mesh = rig("Outfit", [("o_Spine", None, (0, 0, 1.17)), ("Spine", "o_Spine", (0, 0, 1.2)),
                             ("Ribbon", None, (0, 0.1, 1.07))])
rep = am.merge(bpy.context, body, outfit, mode="ma", target="Hips", prefix="o_")
check("ma: non-root merge target", body.data.bones["Ribbon"].parent.name == "Hips" and "Ribbon" in rep["branches"])
check("ma: name swap keeps weights", mesh.vertex_groups["Spine"].weight(0) == 1 and
      mesh.vertex_groups["Spine_Outfit"].weight(1) == 1)

# Even equally named prefabs must keep their preallocated suffixes when
# both source names already fill Blender's 63-byte limit.
reset()
body, _ = rig("Body", BODY)
long_name = "飘带" * 10 + "Tip"
parts = [rig(n, [(long_name, None, (0, .04, 1.14))]) for n in ("CoatA", "CoatB")]
plans = am.plan_merges(body, {arm: dict(mode="ma", tag="衣装" * 8) for arm, _ in parts})
destinations = [plans[arm].copies[long_name] for arm, _ in parts]
assert len(set(destinations)) == 2 and all(len(n.encode()) <= 63 for n in destinations)
for arm, mesh in reversed(parts):
    plan = plans[arm]
    rep = am.merge(bpy.context, body, arm, plan=plan)
    dest = plan.copies[long_name]
    assert rep["names"][long_name] == dest and mesh.vertex_groups[dest].weight(0) == 1
check("ma: identical outfit labels and long joint names", all(n in body.data.bones for n in destinations))

# An unpacked outfit's full FBX contains a tie omitted from the prefab.
# It must not create a second branch in the body's Spine -> Chest PhysBone.
reset()
body, _ = rig("Body", BODY)
outfit, mesh = rig("Outfit", BODY[:2] + [("Tie", "Spine", (0, .02, 1.14)),
                                        ("TieTip", "Tie", (0, .02, 1.05)),
                                        ("Belt", "Hips", (0, .03, 1.03)),
                                        ("Buckle", "Belt", (0, .02, 1.02)),
                                        ("Marker", "Hips", (0, .02, 1.0))])
for name in ("Tie", "TieTip", "Belt", "Marker"):
    mesh.vertex_groups.remove(mesh.vertex_groups[name])
ps = imp.prefab_scene
sc = ps.Scope()
sc.objects = {1: ps.GameObject("Marker"), 2: ps.GameObject("Spine")}
pb = ps.Component("MonoBehaviour", sc.objects[2])
pb.physics = {}
pb.refs = {"rootTransform": [0], "ignoreTransforms": [], "colliders": []}
sc.comps = {3: pb}
unused = imp._unused_outfit_bones(outfit, sc)
check("ma: weighted descendant and prefab marker kept", unused == {"Tie", "TieTip"}, unused)
rep = am.merge(bpy.context, body, outfit, mode="ma")
ignored = [rep["names"][n] for n in rep["branches"] if n in unused]
physics = importlib.import_module(MOD + ".core.unity.physics")
record = dict(prefab=__file__, fbx="body.fbx", unused_branches=ignored)
with patch.object(ps.Reader, "read", return_value=sc):
    chains, _, _ = physics.gather(SimpleNamespace(guids={}), record, set(body.data.bones.keys()))
paths = physics.physics_plan.plan_paths(body.data.bones, chains[0], True, [])
check("ma: unused outfit fork stays on rig, outside body physics",
      ignored == ["Tie"] and "TieTip" in body.data.bones and [p.bones for p in paths] == [["Spine", "Chest"]])

# Export a real binary FBX with a Root joint and a Null armature wrapper.
# Only the generated file is special. The import is the production operator.
from io_scene_fbx import encode_bin, parse_fbx  # noqa: E402

reset()
rig("Rig", BODY)
write_string = encode_bin.FBXElem.add_string


def export_root(elem, data):
    if elem.id == b"Model" and data == b"LimbNode" and elem.props[1][4:] == b"Hips\x00\x01Model":
        data = b"Root"
    write_string(elem, data)


with tempfile.TemporaryDirectory() as folder:
    path = Path(folder) / "weighted.fbx"
    with patch.object(encode_bin.FBXElem, "add_string", export_root):
        assert bpy.ops.export_scene.fbx(filepath=str(path), bake_anim=False, add_leaf_bones=False) == {'FINISHED'}
    original = path.read_bytes()
    assert any(n.name == "Hips" and n.kind == "Root" for n in imp.fbx_tree.read_tree(str(path)))
    reset()
    parse = parse_fbx.parse
    objects = imp._import_fbx(bpy.context, str(path), bpy.context.scene.collection)
    arm, = [o for o in objects if o.type == "ARMATURE"]
    mesh, = [o for o in objects if o.type == "MESH"]
    check("fbx: weighted root and hierarchy", arm.data.bones["Spine"].parent.name == "Hips" and
          arm.data.bones["Hips"].parent is None and mesh.vertex_groups["Hips"].weight(0) == 1)
    check("fbx: original file and parser intact", path.read_bytes() == original and parse_fbx.parse is parse)
    try:
        with imp._preserve_skin_roots(str(path) + ".other"):
            with patch.object(imp.fbx_tree, "restore_skin_roots", side_effect=AssertionError("wrong FBX")):
                parse_fbx.parse(str(path))
            raise RuntimeError("interrupted")
    except RuntimeError as err:
        assert str(err) == "interrupted"
    check("fbx: parser restored after failure", parse_fbx.parse is parse)


def outfit_fixture(folder, guids, name, side):
    """An unpacked prefab, with a distinct binary FBX per garment."""
    reset()
    bones = BODY[:3]
    x = side * .16
    if side:
        bones += [("Ribbon", "Spine", (x, 0, 1.13)), ("Tip", "Ribbon", (x, 0, 1.23)),
                  ("Trim", "Ribbon", (x, .03, 1.15)), ("Loop", "Hips", (x, .02, 1.0)),
                  ("End" + name, "Loop", (x, .02, .9))]
    _, mesh = rig(name, bones)
    fbx = str(folder / (name + ".fbx"))
    assert bpy.ops.export_scene.fbx(filepath=fbx, bake_anim=False, add_leaf_bones=False) == {'FINISHED'}
    guid = {0: "a", -1: "b", 1: "c"}[side] * 32
    guids[guid] = fbx

    def obj(fid, label, parent):
        return (f"--- !u!1 &{fid}\nGameObject:\n  m_Name: {label}\n  m_IsActive: 1\n"
                f"--- !u!4 &{fid+1}\nTransform:\n  m_GameObject: {{fileID: {fid}}}\n"
                f"  m_Father: {{fileID: {parent}}}\n")

    doc = "%YAML 1.1\n" + obj(10, name, 0) + obj(20, "Armature", 11) + obj(30, mesh.name, 11)
    ids = {None: 21}
    for i, (bone, parent, _) in enumerate(bones):
        fid = 100 + i * 10
        doc += obj(fid, bone, ids[parent])
        ids[bone] = fid + 1
    mesh_id = ps.fbx_ids.file_id("Mesh", mesh.name)
    doc += ("--- !u!137 &32\nSkinnedMeshRenderer:\n  m_GameObject: {fileID: 30}\n"
            f"  m_Mesh: {{fileID: {mesh_id}, guid: {guid}, type: 3}}\n  m_Bones:\n")
    doc += "".join(f"  - {{fileID: {ids[n]}}}\n" for n, _, _ in bones)
    if side:
        doc += ("--- !u!114 &22\nMonoBehaviour:\n  m_GameObject: {fileID: 20}\n"
                "  mergeTarget:\n    referencePath: Armature\n  prefix: \n  suffix: \n"
                "--- !u!114 &301\nMonoBehaviour:\n  m_GameObject: {fileID: 150}\n"
                "  rootTransform: {fileID: 0}\n  shapeType: 0\n  insideBounds: 0\n"
                f"  radius: {.03 if side < 0 else .06}\n")
        for fid, bone in ((201, "Ribbon"), (202, "Loop")):
            doc += (f"--- !u!114 &{fid}\nMonoBehaviour:\n  m_GameObject: {{fileID: 20}}\n"
                    f"  rootTransform: {{fileID: {ids[bone]}}}\n  pull: {.1 if side < 0 else .9}\n"
                    "  endpointPosition: {x: 0, y: 0.05, z: 0}\n  colliders:\n  - {fileID: 301}\n")
            if bone == "Ribbon":
                doc += f"  ignoreTransforms:\n  - {{fileID: {ids['Trim']}}}\n"
    else:
        # Both outfits add Ribbon under Spine. Neither should extend this
        # original body chain or be claimed before its own component runs.
        doc += ("--- !u!114 &201\nMonoBehaviour:\n  m_GameObject: {fileID: 110}\n"
                "  rootTransform: {fileID: 0}\n  endpointPosition: {x: 0, y: 0.05, z: 0}\n")
    prefab = folder / (name + ".prefab")
    prefab.write_text(doc, encoding="utf-8")
    return str(prefab)


def check_order(avatar, outfits, sources):
    reset()
    preview = importlib.import_module(MOD + ".core.unity.preview_materials")
    with patch.object(preview, "bind_slots"), patch.object(preview, "apply"):
        rep = imp.import_unity(bpy.context, sources, avatar, outfits, cull=True, require_armature=True)
    arm = rep["armature"]
    rows = rep["merged"]
    assert [r["armature"] for r in rows] == [Path(p).stem for p in outfits]
    assert all(r["mode"] == "ma" and r["merged"] == 3 and r["added"] == 5 for r in rows)
    plan = physics.prepare_graft(arm, sources)
    bound = physics.physics_plan.bind_paths(plan.paths, arm.data.bones, {}, plan.notes)
    assert not plan.notes and not plan.skipped and len(bound) == 5 and len(plan.colliders) == 2
    targets = {p.component: p.targets for p in bound}
    assert targets["0:201"] == ["Spine", "Chest"]
    meshes = {r["armature"]: bpy.data.objects[r["meshes"][0]] for r in rows}
    for k, row in enumerate(rows, 1):
        tag, names = row["armature"], row["names"]
        assert names["Spine"] == "Spine" and names["Hips"] == "Hips"
        assert names["Ribbon"] == "Ribbon_" + tag and names["Tip"] == "Tip_" + tag
        assert arm.data.bones[names["Tip"]].parent.name == names["Ribbon"]
        assert meshes[tag].vertex_groups[names["Ribbon"]].weight(3) == 1
        for fid, root, tip in ((201, "Ribbon", "Tip"), (202, "Loop", "End" + tag)):
            key = f"{k}:{fid}"
            ch = plan.chains[key]
            assert targets[key] == [names[root], names[tip]]
            assert ch.fields["pull"] == (.1 if tag == "DressA" else .9)
            assert ch.ignore & set(names.values()) == ({names["Trim"]} if root == "Ribbon" else set())
            assert not any(n.startswith("Trim_") and n != names["Trim"] for n in ch.ignore)
            col, = ch.colliders
            assert col.bone == names["Trim"] and col.fields["radius"] == (.03 if tag == "DressA" else .06)
        before = {n: world(ob) for n, ob in meshes.items()}
        joint = arm.pose.bones[names["Ribbon"]]
        joint.matrix_basis = Matrix.Rotation(.5, 4, 'X')
        bpy.context.view_layer.update()
        moved = {n for n, ob in meshes.items() if any((a-b).length > 1e-5 for a, b in zip(before[n], world(ob)))}
        assert moved == {tag}, (tag, moved)
        joint.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()
    return imp.read_source(arm)["names"]


def check_append(avatar, first, second, sources):
    """Incremental naming differs from a batch: never rename the first Ribbon."""
    reset()
    preview = importlib.import_module(MOD + ".core.unity.preview_materials")
    qm = importlib.import_module(MOD + ".core.quick_make")
    with patch.object(preview, "bind_slots"), patch.object(preview, "apply"):
        initial = imp.import_unity(bpy.context, sources, avatar, [first], require_armature=True)
        arm, col = initial["armature"], initial["collection"]
        col["~TYPE"] = "RE_MESH_COLLECTION"
        arm["mtk_unity_fit"] = [0., 1., 0.]
        arm[qm.KEY_REF] = arm
        original = physics.prepare_graft(arm, sources)
        incoming = imp.import_unity(bpy.context, sources, avatar, [first, second],
                                    require_armature=True, base=arm)
    stage = incoming["armature"]
    delta = physics.prepare_graft(stage, sources)
    names = incoming["merged"][0]["names"]
    assert initial["merged"][0]["names"]["Ribbon"] == "Ribbon"
    assert original.chains["1:201"].root == "Ribbon" and "Ribbon" in arm.data.bones
    assert len(incoming["models"]) == 1 and names["Spine"] == "Spine"
    assert names["Ribbon"] == "Ribbon_" + Path(second).stem
    assert names["Tip"] == "Tip_" + Path(second).stem
    assert set(delta.chains) == {"2:201", "2:202"}
    assert delta.chains["2:201"].root == names["Ribbon"]
    assert delta.colliders[0].key == "2:301" and delta.colliders[0].bone == names["Trim"]
    assert stage.data.bones[names["Tip"]].parent.name == names["Ribbon"]
    mesh = bpy.data.objects[incoming["merged"][0]["meshes"][0]]
    assert mesh.vertex_groups[names["Ribbon"]].weight(3) == 1


with tempfile.TemporaryDirectory() as folder:
    guids = {}
    avatar, a, b = [outfit_fixture(Path(folder), guids, n, side)
                    for n, side in (("Avatar", 0), ("DressA", -1), ("DressB", 1))]
    sources = SimpleNamespace(guids=guids)
    ab = check_order(avatar, [a, b], sources)
    ba = check_order(avatar, [b, a], sources)
    check("ma: A+B and B+A keep independent skins, chains, ignores and colliders", ab == ba)
    check_append(avatar, a, b, sources)
    check_append(avatar, b, a, sources)
    check("ma: appending in either order preserves previous names and isolates new joints", True)

print("[MERGE]", "ALL OK" if ok else "FAILED")
if not ok:
    raise SystemExit(1)
