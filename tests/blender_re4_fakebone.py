"""Run blender -b --python-exit-code 1 -P tests/blender_re4_fakebone.py
with this Toolkit and RE Mesh Editor enabled. Never open a user scene.
"""
import importlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

import bpy

repo = Path(__file__).resolve().parents[1]
ops = next(m for k, m in sys.modules.items() if k.endswith(".games.re4.operators")
           and Path(m.__file__).resolve().is_relative_to(repo))
be = importlib.import_module(ops.__package__ + ".batch_export")
Run = importlib.import_module(ops.__package__ + ".quick_make")._SkeletonRun
ctx = bpy.context
mounts = ops.fakebone_mounts


def load(path):
    bpy.ops.object.select_all(action='DESELECT')
    assert 'FINISHED' in bpy.ops.re_fbxskel.importfile(filepath=str(path))
    return ctx.active_object


def local(b):
    return b.parent.matrix_local.inverted() @ b.matrix_local


def close(a, b):
    return max(abs(x - y) for r, s in zip(a, b) for x, y in zip(r, s)) < 0.00005


def export(scheme, folder, arm, *, body=True, fake=True, dlc=None):
    exporter = be.RE4Exporter(be.SPEC)
    exporter.get_enabled = lambda *args: True
    exporter.get_binding = lambda *args: arm.name
    exporter.use_simplified = lambda *args: True
    groups = scheme["body_groups_for_fbxskel"]
    donor = {group: (dlc if i and dlc else arm) for i, group in enumerate(groups)}
    donor_collections = {}
    for obj in set(donor.values()):
        col = bpy.data.collections.new("test body")
        ctx.scene.collection.children.link(col)
        col.objects.link(obj)
        donor_collections[obj] = col.name
    exporter.get_group_binding = lambda scene, cid, group, kind: donor_collections[donor[group]]
    settings = SimpleNamespace(re4_use_body_arm=body, re4_use_fakebone=fake)
    run = Run()
    exporter.export_scheme_fbxskel(SimpleNamespace(report=print), ctx, ctx.scene,
                                   settings, str(folder), scheme, run)
    assert run.failed == 0 and len(run.written) == len(be._fbxskel_paths(scheme)), run.written
    return [Path(p) for p in run.written]


def test(role, folder):
    scheme = json.loads((repo / f"assets/export_schemes/re4/re4_{role}.json").read_text("utf-8-sig"))
    native = Path(ops._get_native_skeletons_dir()) / scheme["native_skeleton"]
    arm = load(native)
    original = set(arm.data.bones.keys())
    ref = ops.ref_skeleton.build_from_rest("re4", ("leon" if role == "luis" else role) + ".fbx")
    helpers = set(mounts.MOUNTS[native.name])
    assert len(helpers) == {"leon": 14, "ada": 4, "ashley": 2, "luis": 2}[role]
    for path in export(scheme, folder / "ordinary", arm, fake=False):
        assert be.skeleton_bone_names(path) == original
    for path in export(scheme, folder / "fallback", arm):
        result = load(path)
        bones = result.data.bones
        extra = {"Wep_Hip_s"} if path.name == "cha800.fbxskel.5" else set()
        assert set(bones.keys()) == original | be.FAKEBONE_ENDS | helpers | extra
        assert len(be.FAKEBONE_ENDS) == 44 and bones["R_Thigh"].parent.name == "Hip_endR"
        for name in original:
            assert close(bones[name].matrix_local, arm.data.bones[name].matrix_local), name
        for name in helpers:
            expected = ref.data.bones[name]
            assert bones[name].parent.name == expected.parent.name
            assert close(local(bones[name]), local(expected)), (name, local(bones[name]), local(expected))
        if extra:
            assert abs(local(bones["Wep_Hip_s"]).translation.y + 0.0005) < 1e-6
        assert not be.EXPORTER._bones_not_in_native(scheme, [str(path)], result.name)
        print("RE4 TEST", path.name, len(bones), "rest OK")
    assert set(arm.data.bones.keys()) == original

    # Test both bound-arm export and the one-click path on the same input.
    paths = export(scheme, folder / "bound", arm, body=False)
    for path in paths:
        other = folder / "fallback" / path.relative_to(folder / "bound")
        assert be.skeleton_bone_names(path) == be.skeleton_bone_names(other)
    bpy.ops.object.select_all(action="DESELECT")
    ctx.view_layer.objects.active = arm
    arm.select_set(True)
    for _ in range(2):
        assert 'FINISHED' in bpy.ops.re4.fakebone_one_click(native_skeleton=native.name)
        assert set(arm.data.bones.keys()) == original | be.FAKEBONE_ENDS | helpers

    # Repair a pre-fix 105-bone rig without re-joining any intermediates.
    bpy.ops.object.mode_set(mode='EDIT')
    for helper in helpers:
        arm.data.edit_bones.remove(arm.data.edit_bones[helper])
    bpy.ops.object.mode_set(mode='OBJECT')
    previous = {b.name: b.matrix_local.copy() for b in arm.data.bones}
    assert len(previous) == 105
    assert ops.do_fakebone(ctx, arm, str(native))
    assert set(arm.data.bones.keys()) == previous.keys() | helpers
    assert all(close(arm.data.bones[n].matrix_local, mat) for n, mat in previous.items())

    # Existing custom offsets override the reference. Use a different donor
    # for Ada's DLC, and make sure the two slots do not bleed into each other.
    bpy.ops.object.select_all(action="DESELECT")
    ctx.view_layer.objects.active = ref
    ref.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    name = "R_Thigh_Twist_s" if role in ("leon", "luis") else "R_Thigh_Twist_s1"
    ref.data.edit_bones[name].head.x += 0.01
    ref.data.edit_bones[name].tail.x += 0.01
    if role == "leon":
        tip = ref.data.edit_bones.new("R_Holster_chain_end")
        tip.tail = (0, 0.1, 0)
    bpy.ops.object.mode_set(mode='OBJECT')
    if role == "leon":
        assert "R_Holster_chain_end" in be.EXPORTER._bones_not_in_native(
            scheme, be._fbxskel_paths(scheme), ref.name)
    paths = export(scheme, folder / "custom", ref, dlc=arm)
    for path in paths:
        bones = load(path).data.bones
        src = arm if path.name == "cha800.fbxskel.5" else ref
        assert close(local(bones[name]), local(src.data.bones[name]))
        assert not any("chain" in n.lower() for n in bones.keys())
    if role in ("ada", "luis"):
        shared = ops.ref_skeleton.build_from_rest("re4", "leon.fbx")
        for path in export(scheme, folder / "shared", shared):
            assert be.skeleton_bone_names(path) == original | be.FAKEBONE_ENDS | set(mounts.LEON)
    print("RE4 TEST", role, "ordinary, bound, repeat, donor OK")


work = repo / "work"
work.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=work, prefix="re4_mounts_") as folder:
    for role in ("leon", "ada", "ashley", "luis"):
        test(role, Path(folder))
    print("RE4 TEST PASS")
