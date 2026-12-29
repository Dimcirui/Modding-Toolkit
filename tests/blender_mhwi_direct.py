"""Integration checks for the MHWI direct workflow using synthetic rigs.

From a checkout, with a Blender executable and an unpacked MHW Model Editor:
    python tests/blender_mhwi_direct.py --blender <executable> --editor <addon-directory>

The child process uses temporary copies of both add-ons and a fresh profile.
No game, Unity project, downloaded avatar, or installed Blender add-on is needed.
"""
import argparse
import importlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace


TOOLKIT = "Modding-Toolkit"
EDITOR = "MHW_Model_Editor-main"


def check_numbering():
    ops = importlib.import_module(TOOLKIT + ".games.mhwi.operators")
    budget = importlib.import_module(TOOLKIT + ".core.mhwi_physics_budget")

    def allocate(count, tails, active, reserved=()):
        names = [f"Bone{i}" for i in range(count + tails)]
        names[0] = "MhBone_507"  # existing ID from before the split
        bones = [SimpleNamespace(name=name) for name in names + list(reserved)]
        rig = SimpleNamespace(data=SimpleNamespace(bones=bones))
        batches = [(names[:count], active), (names[count:], budget.SLOT_TAIL_IDS)]
        rows = ops._plan_renumber(rig, batches, fresh=True)
        ids = [int(new[7:]) if new else None for _, new in rows]
        assigned = [n for n in ids if n is not None]
        assert len(assigned) == len(set(assigned))
        assert all(150 <= n <= 511 and not 246 <= n <= 259 for n in assigned)
        return ids

    for active in (budget.SLOT_PHYSICS_IDS, budget.BODY_IDS, budget.EXTENDED_IDS):
        assert allocate(3, 2, active) == [150, 151, 152, 300, 301]
        assert allocate(2, 1, active, ("MhBone_150", "MhBone_300")) == [151, 152, 301]
    assert allocate(51, 1, budget.SLOT_PHYSICS_IDS)[-2:] == [None, 300]
    assert allocate(51, 1, budget.BODY_IDS)[-2:] == [300, 301]
    assert None not in allocate(262, 86, budget.EXTENDED_IDS)
    assert allocate(262, 87, budget.EXTENDED_IDS)[-1] is None


def check_tips(bpy):
    from mathutils import Vector

    tips = importlib.import_module(TOOLKIT + ".games.mhwi.ctc_tips")
    physics = importlib.import_module(TOOLKIT + ".core.unity.physics")
    path = importlib.import_module(TOOLKIT + ".core.unity.physics_plan").Path
    ctx = bpy.context
    arm = bpy.data.objects.new("Tips", bpy.data.armatures.new("Tips"))
    ctx.scene.collection.objects.link(arm)
    ctx.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bones = arm.data.edit_bones

    def add(name, parent, head):
        bone = bones.new(name)
        bone.head = head
        bone.tail = bone.head + Vector((0, 0, .03))
        if parent:
            bone.parent = bones[parent]

    add("Trunk", None, (0, 0, 0))
    add("R", "Trunk", (0, 0, 1))
    add("Mid", "R", (0, .2, 1))
    add("Tip", "Mid", (.3, .2, 1))
    add("ChildRoot", "Tip", (.33, .2, 1))
    add("ChildEnd", "ChildRoot", (.4, .2, 1))
    add("Tip_End", "Trunk", (0, .1, 1))
    add("Stem", "Trunk", (1, 0, 1))
    add("Branch_End", "Stem", (1, .25, 1))
    bpy.ops.object.mode_set(mode='OBJECT')
    data = bpy.data.meshes.new("Tips")
    data.from_pydata([(0, 0, 0), (0, 0, .2), (.2, 0, .2)], [], [(0, 1, 2)])
    obj = bpy.data.objects.new("TipsMesh", data)
    ctx.scene.collection.objects.link(obj)
    obj.parent = arm
    obj.modifiers.new("Armature", "ARMATURE").object = arm
    for i, name in enumerate(("Tip", "Branch_End", "ChildRoot")):
        obj.vertex_groups.new(name=name).add([i], 1., "REPLACE")
    obj.vertex_groups.new(name="Tip_End_1")  # a reserved name, even without weight
    obj.vertex_groups.new(name="ChildEnd")
    chain = physics.Chain("R", (), {"endpointPosition": (0., 0., 0.)}, [], "a", {})
    paths = [
        path("a", ["R", "Mid", "Tip"], [0, .5, 1], False, ["R", "Mid", "Tip"]),
        path("a", ["Stem", "Branch_End"], [0, 1], False, ["Stem", "Branch_End"]),
        path("a", ["ChildRoot", "ChildEnd"], [0, 1], False, ["ChildRoot", "ChildEnd"]),
    ]
    arm[physics.KEY_PLAN] = physics.Plan({"a": chain}, [], paths, [], 0, 1.).dump()

    def weights():
        return [[(g.group, g.weight) for g in v.groups] for v in data.vertices]

    initial = weights()
    assert tips.repair(ctx, arm, [obj]) == (3, 2)
    assert weights() == initial and arm.data.bones["ChildRoot"].parent.name == "Tip"
    saved = arm[physics.KEY_PLAN]
    assert tips.repair(ctx, arm, [obj]) == (3, 0) and saved == arm[physics.KEY_PLAN]
    plan = physics.Plan.load(saved)
    assert plan.paths[2].targets[-1] == "ChildEnd"
    for strand, delta in zip(plan.paths[:2], ((.3, 0, 0), (0, .25, 0))):
        tip = arm.data.bones[strand.targets[-1]]
        assert tip.name not in obj.vertex_groups and not tip.children and strand.endpoint
        assert (tip.head_local - tip.parent.head_local - Vector(delta)).length < 1e-6
    tips.validate(plan, [(arm, "arm")])
    obj.vertex_groups.new(name=tip.name).add([1], .1, 'REPLACE')
    try:
        tips.validate(plan, [(arm, "arm")])
    except ValueError as exc:
        assert tip.name in str(exc)
    else:
        raise AssertionError("An edited tail with positive weight was accepted")
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.objects.remove(arm, do_unlink=True)


def check_hands(bpy):
    from mathutils import Vector

    def load(name):
        return importlib.import_module(TOOLKIT + "." + name)

    q = load("games.mhwi.quick_make")
    native = load("core.ref_model_ops")
    context = bpy.context
    presets = context.scene.mhw_suite_settings
    presets.import_preset_enum = "VRChat.json"
    presets.target_preset_enum = "mhwi_world.json"
    source_map, target_map = (q.hand_fit.BoneMapManager() for _ in range(2))
    assert source_map.load_preset(presets.import_preset_enum, is_import_x=True)
    assert target_map.load_preset(presets.target_preset_enum, is_import_x=False)
    for gender in ("female", "male"):
        ref = native.import_model("MHWI", gender)
        assert ref
        src = bpy.data.objects.new("Source", bpy.data.armatures.new("Source"))
        context.scene.collection.objects.link(src)
        q.qm.select_only(context, (src,), src)
        bpy.ops.object.mode_set(mode='EDIT')
        keys = {}
        try:
            def joint(key, parent):
                x = source_map.mapping_data[key]['main'][0]
                y = target_map.mapping_data[key]['main'][0]
                pt = ref.matrix_world @ ref.data.bones[y].head_local
                b = src.data.edit_bones.new(x)
                b.head = (pt.x * .87, pt.y * .9, pt.z - .02 * abs(pt.x))
                b.tail = b.head + Vector((0., 0., .01))
                b.parent = parent
                keys[key] = x, y, pt, b.head.copy()
                return b

            for side in ('_L', '_R'):
                arm = joint('upperarm' + side, None)
                fore = joint('forearm' + side, arm)
                wrist = joint('hand' + side, fore)
                for digit in ("thumb", "index", "middle", "ring", "pinky"):
                    parent = wrist
                    for i in (1, 2, 3):
                        parent = joint(f"{digit}_0{i}{side}", parent)
        finally:
            bpy.ops.object.mode_set(mode='OBJECT')
        digits = [k for k in keys if '_0' in k]
        for name in ("Body", "Gloves"):
            me = bpy.data.meshes.new(name)
            me.from_pydata([keys[k][3] for k in digits] + [(0, 0, -.5)], [], [])
            obj = bpy.data.objects.new(name, me)
            context.scene.collection.objects.link(obj)
            obj.parent = src
            obj.modifiers.new("Skin", 'ARMATURE').object = src
            for i, key in enumerate(digits):
                obj.vertex_groups.new(name=keys[key][0]).add([i], 1., 'REPLACE')
            obj.shape_key_add(name='Basis')
            shape = obj.shape_key_add(name='Test')
            shape.data[-1].co.x += .012
            shape.data[0].co.z += .001
        context.view_layer.update()
        q.qm.align_pair(context, src, ref, q.PROFILE)
        context.view_layer.update()
        assert ref["mtk_mhwi_finger_joints"] == len(digits) == 30
        for key in digits:
            x, y, target, old = keys[key]
            assert (target - old).length > .02
            assert (src.matrix_world @ src.data.bones[x].head_local - target).length < 2e-6
            assert (ref.matrix_world @ ref.data.bones[y].head_local - target).length < 2e-6
        for obj in q.hand_fit.pose_bake.bound_meshes(src):
            me = obj.data
            shape = me.shape_keys.key_blocks["Test"]
            for i, key in enumerate(digits):
                assert (me.vertices[i].co - keys[key][2]).length < 3e-6
            assert (me.vertices[0].co - shape.data[0].co).length > .0001
            assert (me.vertices[-1].co - Vector((0, 0, -.5))).length < 1e-7
            assert abs(shape.data[-1].co.x - .012) < 1e-7
        q.hand_fit.fit(context, src, ref)
        assert (src.data.bones[keys['thumb_03_L'][0]].head_local - keys['thumb_03_L'][2]).length < 2e-6
        print("CHECK", gender, "30 finger landmarks, weighted mesh, gloves, shape keys, protected vertices, repeat")


def check_cancelled_export(bpy):
    from unittest.mock import patch
    q = importlib.import_module(TOOLKIT + ".games.mhwi.quick_make")
    output = importlib.import_module(TOOLKIT + ".games.mhwi.quick_output")
    context = bpy.context
    ws = context.scene.mhwi_quick_ws
    with tempfile.TemporaryDirectory() as folder:
        ws.mods_dir, ws.mod_name, ws.make_zip = folder, "Rollback", True
        archive = Path(folder).resolve() / "last.zip"
        archive.write_bytes(b"previous export")
        q._remember_archive(context.scene, archive)
        assert q._published_zip(context.scene) == archive
        op = SimpleNamespace(game="MHWI", report=lambda *args: None)
        with patch.object(q.qm, "converted_pair", return_value=(None, None, None)):
            assert q.MHWI_OT_QuickExport.execute(op, context) == {'CANCELLED'}
        assert q._published_zip(context.scene) == archive
        with patch.object(q, "workspace_missing", return_value=["mhws.quick.ws_need_mods_dir"]):
            assert q.MHWI_OT_MakeMod.execute(op, context) == {'CANCELLED'}
        assert q._published_zip(context.scene) == archive
        archive.unlink()
        assert q._published_zip(context.scene) is None

        mesh = bpy.data.collections.new("Rollback.mod3")
        materials = bpy.data.collections.new("Rollback.mrl3")
        mesh[q.KEY_MATERIALS] = "saved"

        def add_record(name):
            obj = bpy.data.objects.new(name, None)
            obj["~TYPE"] = "MHW_MRL3_MATERIAL"
            materials.objects.link(obj)
            return obj

        edited = add_record("edited")
        with output.session(Path(folder) / "Rollback"):
            with output.material_changes(mesh, materials, (q.KEY_MATERIALS, q.KEY_TEXTURES)):
                mesh[q.KEY_MATERIALS] = "replacement"
                mesh[q.KEY_TEXTURES] = "staged"
                repaired = add_record("repaired").name
            later = add_record("unrelated")
        assert mesh[q.KEY_MATERIALS] == "saved" and q.KEY_TEXTURES not in mesh
        assert repaired not in bpy.data.objects and set(materials.objects) == {edited, later}
        for obj in (edited, later):
            bpy.data.objects.remove(obj, do_unlink=True)
        for col in (mesh, materials):
            bpy.data.collections.remove(col)
    print("CHECK cancelled export preserves archive and restores material records")


def in_blender():
    import bpy

    assert bpy.app.background and not bpy.app.online_access
    profile = Path(os.environ["BLENDER_USER_SCRIPTS"]).resolve()
    enabled = []
    try:
        for name in (EDITOR, TOOLKIT):
            assert 'FINISHED' in bpy.ops.preferences.addon_enable(module=name)
            enabled.append(name)
            assert Path(importlib.import_module(name).__file__).resolve().is_relative_to(profile)
        # The editor toggles a Windows console during native MOD3 import.
        # In background mode Blender has no window and can crash in C++.
        prefs = bpy.context.preferences.addons[EDITOR].preferences
        if hasattr(prefs, "showConsole"):
            prefs.showConsole = False
        check_numbering()
        check_tips(bpy)
        check_hands(bpy)
        limits = runpy.run_path(str(Path(__file__).with_name("blender_mhwi_ctc_limits.py")))
        limits["check"](bpy, TOOLKIT)
        check_cancelled_export(bpy)
    finally:
        for name in reversed(enabled):
            assert 'FINISHED' in bpy.ops.preferences.addon_disable(module=name)
    assert not hasattr(bpy.types.Scene, "mhwi_quick_ws")
    print("PASS MHWI direct integration")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", required=True, type=Path)
    parser.add_argument("--editor", required=True, type=Path)
    args = parser.parse_args()
    if not (args.editor / "__init__.py").is_file():
        parser.error("--editor must point at the add-on folder containing __init__.py")
    script = Path(__file__).resolve()
    with tempfile.TemporaryDirectory(prefix="mhwi-direct-") as tmp:
        env = os.environ.copy()
        for key in ("RESOURCES", "SCRIPTS", "CONFIG", "DATAFILES", "EXTENSIONS"):
            folder = Path(tmp) / key
            folder.mkdir()
            env["BLENDER_USER_" + key] = str(folder)
        env.update(TMPDIR=tmp, TEMP=tmp, TMP=tmp, PYTHONDONTWRITEBYTECODE="1")
        addons = Path(env["BLENDER_USER_SCRIPTS"]) / "addons"
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".git", "*_updater", "tests")
        shutil.copytree(args.editor, addons / EDITOR, ignore=ignore)
        shutil.copytree(script.parents[1], addons / TOOLKIT, ignore=ignore)
        subprocess.run([str(args.blender.resolve()), "-b", "--factory-startup", "--offline-mode",
                        "--disable-autoexec", "--python-exit-code", "1", "-P", str(script)],
                       cwd=tmp, env=env, check=True, timeout=180)


if __name__ == "__main__":
    if "bpy" in sys.modules:
        in_blender()
    else:
        main()
