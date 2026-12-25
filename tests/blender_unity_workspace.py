"""Run in separate factory Blender processes with RE Mesh and RE Chain Editor.

-- start <new temp directory> <Assets or package> <avatar prefab> <outfit A>
-- append <same directory> <outfit B> [extra source ...]
-- check <same directory> [--export]
-- model <new temp directory> <Assets> <avatar> <outfit A> <outfit B>
-- package <new temp directory> <base.unitypackage> <avatar path in package> <outfit A path>
-- extend <same directory> <outfit B.unitypackage> <outfit B path in package>
"""

import importlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

import addon_utils
import bpy


def stage(name):
    assert getattr(bpy.ops.mt, "unity_" + name)(game=game) == {'FINISHED'}, name


def chain():
    return quick._own_collection(ref, "chain2" if game == "MHWS" else "chain", scene=ctx.scene)


def groups():
    return physics._bound_groups(chain(), ref, physics.Plan.load(ref[physics.KEY_PLAN]).paths)


def tune():
    group, (_, nodes) = next((g, pair) for g, pair in groups().items()
                             if pair[0].component.startswith("1:") and len(pair[1]) >= 2)
    group.parent.re_chain_chainsettings.damping = .314
    node = nodes[1]
    node.re_chain_chainnode.angleLimitRad = .412
    frame = next(o for o in node.children if o.get("TYPE") == "RE_CHAIN_NODE_FRAME")
    frame.rotation_mode = 'XYZ'
    frame.rotation_euler.y = .217
    root = next(o for o in ctx.scene.objects if o.get("mtk_unity_collider", "").startswith("1:"))
    root.re_chain_chaincollision.radius = .023
    mesh = next(o for o in qm.mesh_collection_of(ref).all_objects
                if o.get(imp.KEY_OWNER) == 1 and o.active_material and o.active_material.get(work.MDF))
    mesh.data.vertices[0].co.x += .003
    mat = mesh.active_material
    mat.diffuse_color[1] = .345
    mdf = mat[work.MDF]
    prop = next(p for p in mdf.re_mdf_material.propertyList_items if p.data_type == "FLOAT")
    prop.float_value = .728
    mdf.name = "Hand edited MDF"
    group.name = "Hand edited group"
    ctx.scene["test_ids"] = json.dumps([o.name for o in (group, node, frame, root, mesh, mdf)] + [prop.prop_name])
    ctx.scene["test_values"] = json.dumps(values())


def values():
    *ids, prop = json.loads(ctx.scene["test_ids"])
    group, node, frame, root, mesh, mdf = [bpy.data.objects[n] for n in ids]
    assert mesh.active_material[work.MDF] == mdf
    return [group.parent.re_chain_chainsettings.damping, node.re_chain_chainnode.angleLimitRad,
            frame.rotation_euler.y, root.re_chain_chaincollision.radius, mesh.data.vertices[0].co.x,
            mesh.active_material.diffuse_color[1],
            next(p.float_value for p in mdf.re_mdf_material.propertyList_items if p.prop_name == prop)]


def preserved():
    expected = json.loads(ctx.scene["test_values"])
    actual = values()
    assert all(abs(a - b) < 1e-6 for a, b in zip(actual, expected)), (actual, expected)
    print("PASS preserved", [round(x, 6) for x in actual], flush=True)


def counts():
    return (len(ref.data.bones), len(qm.pose_bake.attached_meshes(ref)),
            len(qm._mdf_names(ref[work.MDF])), len(groups()),
            sum("mtk_unity_collider" in o for o in ctx.scene.objects))


def check_bindings():
    record = imp.read_source(src)
    assert ws[work.RIG] == src and ref[qm.KEY_SRC] == src
    meshes = qm.pose_bake.attached_meshes(ref)
    assert {ob[imp.KEY_RENDERER] for ob in meshes} == set(record["renderers"])
    for ob in meshes:
        assert record["renderers"][ob[imp.KEY_RENDERER]] == ob[imp.KEY_MESH]
        assert ob.find_armature() == ref
        assert ob.data.uv_layers and ob.active_material, ob.name
        assert ob.active_material[work.MDF].name in ref[work.MDF].all_objects
    print("PASS renderer bindings", len(record["renderers"]), "->", len(meshes), flush=True)


def check_files():
    # The other equipment slots are exported as blanks. Check the actual
    # body files, including edited values, rather than just the extensions.
    def body(kind):
        path, = root.rglob("ch02_001_0002." + kind + ".*")
        return str(path)

    editor = "RE-Chain-Editor-DimFork.modules."
    chains = importlib.import_module(editor + "file_re_chain2").readREChain2(body("chain2"))
    shapes = importlib.import_module(editor + "file_re_clsp").readRECLSP(body("clsp")).clspEntryList
    mdf = importlib.import_module("RE-Mesh-Editor.modules.mdf.file_re_mdf").readMDF(body("mdf2"))
    assert len(chains.ChainGroupList) == len(groups())
    assert len(shapes) == counts()[-1]
    assert len(mdf.materialList) == counts()[2]
    assert any(abs(cs.damping - .314) < 1e-6 for cs in chains.ChainSettingsList)
    assert any(abs(n.angleLimitRad - .412) < 1e-6 for g in chains.ChainGroupList for n in g.nodeList)
    # CLSP stores a uniform capsule's radius in the sphere-radius field.
    assert any(abs(c.collisionSphereRadius - .023) < 1e-6 for c in shapes)
    *_, label, name = json.loads(ctx.scene["test_ids"])
    mat = bpy.data.objects[label].re_mdf_material.materialName
    assert any(abs(p.propValue[0] - .728) < 1e-6 for m in mdf.materialList if m.materialName == mat
               for p in m.propertyList if p.propName == name)
    print("PASS exported damping, angle, collider radius and MDF property", flush=True)


def save(filename):
    assert bpy.ops.wm.save_as_mainfile(filepath=str(root / filename), relative_remap=False) == {'FINISHED'}


def reopen(filename):
    assert bpy.ops.wm.open_mainfile(filepath=str(root / filename), load_ui=False) == {'FINISHED'}
    ws = flow._ws(ctx, game)
    src = flow.unity_armature(ctx, ws)
    assert src.get(imp.KEY_BASIS)
    return ws, src, src[qm.KEY_REF]


def masks():
    """An existing outfit's collider must never affect the incoming one."""
    bits = {}
    for ob in ctx.scene.objects:
        if "mtk_unity_collider" in ob:
            k = ob["mtk_unity_collider"].split(":")[0]
            bits[k] = bits.get(k, 0) | ob.re_chain_chaincollision.clspBitFlag0
    assert bits["2"] and not (bits["2"] & (bits.get("0", 0) | bits["1"])), bits
    for group, (path, _) in groups().items():
        own = path.component.split(":")[0]
        assert group["mtk_unity_physbone"] == path.component
        assert not group.re_chain_chaingroup.clspFlags0 & ~bits.get(own, 0)
    print("PASS separate collider masks", bits, flush=True)


addon = "Modding-Toolkit-dev"
for name in ("RE-Mesh-Editor", "RE-Chain-Editor-DimFork", addon):
    assert addon_utils.enable(name, default_set=True), name
flow = importlib.import_module(addon + ".core.unity.quick_flow")
quick = importlib.import_module(addon + ".core.quick_chain_ops")
work, qm, imp = flow.workspace, flow.qm, flow.import_ops
physics = work.physics
assert Path(flow.__file__).resolve().parents[2] == Path(__file__).resolve().parents[1]
ctx = bpy.context
mode, folder, *args = sys.argv[sys.argv.index("--") + 1:]
root = Path(folder).resolve()
game = "MHWS"
if mode in ("start", "model", "package"):
    root.mkdir(parents=True, exist_ok=True)
    ws = flow._ws(ctx, game)
    ws.source_kind = 'VRCHAT'
    ws.mods_dir, ws.mod_name = str(root), "WorkspaceTest"
    settings = ctx.scene.mhw_suite_settings
    settings.mhws_armor_scheme = "mhws_armor_sets.json"
    settings.mhws_selected_armor = "pl001"
    settings.mhws_armor_variant = "mm"
    ws.liltoon_sources.add().path = args[0]
    if mode == "package":
        base = Path(imp.sources_of(ws).roots[0])
        args[1:] = [str(base / name) for name in args[1:]]
    ws.liltoon_prefab = args[1]
    ws.unity_outfits.add().path = args[2]
    imp.fill_mesh_list(ws, imp.sources_of(ws))
    stage("model_only")
    ref = ctx.active_object
    src = ref[qm.KEY_SRC]
    assert ws[work.RIG] == src
    assert all(m.prefab in (args[1], args[2]) for m in ws.unity_meshes)
    assert chain() is None and not ref.get(work.MDF)
    print("PASS model only", len(ref.data.bones), flush=True)
    if mode == "model":
        old = set(qm.pose_bake.attached_meshes(ref))
        paths = physics.Plan.load(ref[physics.KEY_PLAN]).paths
        ws.unity_outfits.add().path = args[3]
        imp.fill_mesh_list(ws, imp.sources_of(ws))
        stage("model_only")
        meshes = set(qm.pose_bake.attached_meshes(ref))
        assert old < meshes and all(o[imp.KEY_OWNER] == 2 for o in meshes - old)
        plan = physics.Plan.load(ref[physics.KEY_PLAN])
        assert plan.paths[:len(paths)] == paths and len(plan.paths) > len(paths)
        assert chain() is None
        print("PASS append before physics", len(meshes), len(ref.data.bones), len(plan.paths), flush=True)
        stage("physics")
        assert len(groups()) == len(plan.paths)
        print("PASS combined pending physics", len(groups()), flush=True)
        sys.exit(0)
    stage("physics")
    assert groups() and not ref.get(work.MDF)
    print("PASS physics only", len(groups()), flush=True)
    if mode == "package":
        assert all(imp.read_source(src)["guids"])
        save("package.blend")
        sys.exit(0)
    stage("materials")
    tune()
    preserved()
    print("BASE", counts(), flush=True)
    save("before.blend")
elif mode == "extend":
    ws, src, ref = reopen("package.blend")
    assert ws[work.RIG] == src
    ws.liltoon_sources.add().path = args[0]
    sources = imp.sources_of(ws)
    ws.unity_outfits.add().path = str(Path(sources.roots[-1]) / args[1])
    imp.fill_mesh_list(ws, sources)
    before = (set(bpy.data.objects), set(bpy.data.collections), src[imp.KEY_SOURCE], ref[physics.KEY_PLAN])
    extend = work._extend

    def fail_after_graft(context, arm, staged, names, added):
        extend(context, arm, staged, names, added)
        if arm == ref:
            raise ValueError("model fault")

    bones = set(src.data.bones.keys()), set(ref.data.bones.keys())
    with patch.object(work, "_extend", side_effect=fail_after_graft):
        try:
            stage("model_only")
        except RuntimeError as exc:
            assert "model fault" in str(exc), exc
        else:
            raise AssertionError("model fault was missed")
    assert before == (set(bpy.data.objects), set(bpy.data.collections), src[imp.KEY_SOURCE], ref[physics.KEY_PLAN])
    assert bones == (set(src.data.bones.keys()), set(ref.data.bones.keys()))
    stage("model_only")
    assert all(imp.read_source(src)["guids"])
    col = chain()
    before = set(bpy.data.objects), set(bpy.data.collections)
    with patch.object(physics, "_make_colliders", side_effect=ValueError("physics fault")):
        try:
            stage("physics")
        except RuntimeError as exc:
            assert "physics fault" in str(exc), exc
        else:
            raise AssertionError("physics fault was missed")
    assert before == (set(bpy.data.objects), set(bpy.data.collections))
    assert ref[work.PHYSICS] == 2
    stage("physics")
    assert col == chain() and ref[work.PHYSICS] == 3
    masks()
    print("PASS separate packages and failed append retries", len(groups()), flush=True)
elif mode == "append":
    ws, src, ref = reopen("before.blend")
    preserved()
    before = counts()
    for path in args[1:]:
        ws.liltoon_sources.add().path = path
    ws.unity_outfits.add().path = args[0]
    imp.fill_mesh_list(ws, imp.sources_of(ws))
    ws.unity_outfits.move(1, 0)
    stage("model_only")
    assert ctx.active_object == ref and len(ref.data.bones) > before[0]
    assert len(qm.pose_bake.attached_meshes(ref)) > before[1]
    assert len(qm._mdf_names(ref[work.MDF])) == before[2]
    assert ref[work.PHYSICS] == 2 and ref[work.MATERIALS] == 2
    preserved()
    stage("materials")
    assert ref[work.MATERIALS] == 3 and ref[work.PHYSICS] == 2
    preserved()
    stage("physics")
    preserved()
    masks()
    after = counts()
    print("APPEND", before, "->", after, flush=True)
    assert all(b > a for a, b in zip(before, after)), after
    save("after.blend")
else:
    assert mode == "check"
    ws, src, ref = reopen("after.blend")
    preserved()
    before = counts(), set(bpy.data.objects), set(bpy.data.collections)
    ws.unity_outfits.move(1, 0)
    for name in ("model_only", "materials", "physics"):
        stage(name)
    assert before == (counts(), set(bpy.data.objects), set(bpy.data.collections))
    status = work.stage_status(ctx, ws)
    assert len(status) == 3 and all(all(s) for s in status.values())
    check_bindings()
    masks()
    preserved()
    print("PASS reopen, reorder and repeat", counts(), flush=True)
    if "--export" in args:
        assert Path(ws.mods_dir).resolve() == root
        stage("make_mod")
        kinds = {p.name.split(".")[-2] for p in root.rglob("*") if p.is_file() and "." in p.name and p.stat().st_size}
        assert {"mesh", "mdf2", "chain2", "clsp", "tex"} <= kinds, kinds
        preserved()
        print("PASS temporary workspace export", sorted(kinds), flush=True)
    if "--export" in args or "--read" in args:
        check_files()
