"""In-Blender check of shape keys in MHWS batch export (core/shapekey_export.py).

    blender.exe --background --factory-startup --python-exit-code 1 --python tests/blender_shapekey_batch_export.py

Needs RE-Mesh-Editor-BlendShape and this addon (Modding-Toolkit-dev) in the 5.1
user addons.  A synthetic sphere with ARKit-named expression keys (one unticked,
one locked) and sculpt keys is exported through the real mhws.batch_export into a temp
mod root, and the written .mesh is read back for its blendshape names.
"""
import contextlib
import io
import importlib
import json
import os
import shutil
import sys
import tempfile
import traceback

import addon_utils
import bmesh
import bpy
from mathutils import Vector

REME = "RE-Mesh-Editor-MeshFixes"
MTK = "Modding-Toolkit-dev"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""), flush=True)


EXPR = ["jawOpen", "eyeBlinkLeft", "eyeBlinkRight", "mouthSmileLeft"]
EXPR_MUTED, EXPR_LOCKED = "eyeBlinkRight", "mouthSmileLeft"
SCULPT = {"Corset": 0.4, "Bang_Short": 1.0, "Chest": 0.0}
SCULPT_NONZERO = {k: v for k, v in SCULPT.items() if v}


def build(name):
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    ad = bpy.data.armatures.new(name + " Armature")
    arm = bpy.data.objects.new(name + " Armature", ad)
    col.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    b = ad.edit_bones.new("Hip")
    b.head, b.tail = (0, 0, 0), (0, 0, 0.1)
    bpy.ops.object.mode_set(mode="OBJECT")
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bm.loops.layers.uv.new()
    bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=0.1, calc_uvs=True)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("Group_0_Sub_0__mat", me)
    col.objects.link(obj)
    obj.parent = arm
    obj.vertex_groups.new(name="Hip").add(list(range(len(me.vertices))), 1.0, "REPLACE")
    obj.modifiers.new("Armature", "ARMATURE").object = arm
    obj.shape_key_add(name="Basis")
    for i, kn in enumerate(EXPR + list(SCULPT) + ["muted_key", "DUMMY_x", "locked_key"]):
        k = obj.shape_key_add(name=kn)
        for j, v in enumerate(me.vertices):
            k.data[j].co = v.co + Vector((0.001 * (i + 1), 0, 0)) * (1 if v.co.z > 0 else 0)
    kb = me.shape_keys.key_blocks
    for kn, v in SCULPT.items():
        kb[kn].value = v
    kb["muted_key"].mute = True
    kb["muted_key"].value = 1.0
    kb["locked_key"].lock_shape = True
    kb["locked_key"].value = 0.5
    kb[EXPR_MUTED].mute = True
    kb[EXPR_LOCKED].lock_shape = True
    return col, obj


def exported_names(frm, path):
    with contextlib.redirect_stdout(io.StringIO()):
        mesh = frm.readREMesh(path)
    names = set()
    bsh = getattr(mesh, "blendShapeHeader", None)
    if bsh is None or not bsh.blendShapeList:
        return names
    for data in bsh.blendShapeList:
        for t in data.blendTargetList[:data.targetCount]:
            for ch in range(t.blendShapeNum):
                names.add(mesh.rawNameList[mesh.blendShapeNameRemapList[int(t.blendSSIndex) + ch]])
    return names


class Stub:
    calls = []
    def __getattr__(self, name):
        def f(*a, **k):
            Stub.calls.append((name, k.get("text"), a[0] if a else None))
            return Stub()
        return f
    def __setattr__(self, name, value):
        pass


def flags(obj):
    return {k.name: (k.mute, k.lock_shape) for k in obj.data.shape_keys.key_blocks}


def run_common(sk, frm, game, pg, col, obj, tmp, export_op, mesh_path, sks_dir, part, sculpt_name):
    check("default mode = REME default", pg.export and pg.mode == "KEEPNORMALS_SURFACE", (pg.export, pg.mode))
    check("default filter = expression keys only", pg.key_filter == "EXPRESSION", pg.key_filter)

    ranked = sk.ranked_profiles(game, [col], tmp)
    check("arkit ranked first (unticked/locked keys count)",
          ranked[0][0] == "arkit" and ranked[0][2] == 4, ranked[:3])
    e, scu = sk.split_keys(sk.library(game, tmp), "arkit", col)
    check("split", e == EXPR and scu == list(SCULPT) + ["muted_key", "locked_key"], (e, scu))

    flags_before = flags(obj)
    bpath = os.path.join(sks_dir, part + ".json")
    spath = os.path.join(sks_dir, "sculpt", sculpt_name + ".json")
    active_expr = [n for n in EXPR if n not in (EXPR_MUTED, EXPR_LOCKED)]
    cases = (
        ("FOLLOW", set(active_expr) | set(SCULPT), "arkit", SCULPT),
        ("EXPR_SCULPT", set(EXPR) | set(SCULPT_NONZERO), "arkit", SCULPT_NONZERO),
        ("EXPRESSION", set(EXPR), "arkit", None),
        ("SCULPT", set(SCULPT_NONZERO), None, SCULPT_NONZERO),
    )
    for key_filter, want, want_profile, want_values in cases:
        pg.key_filter = key_filter
        shutil.rmtree(os.path.join(tmp, "reframework"), ignore_errors=True)
        r = export_op()
        names = exported_names(frm, mesh_path) if os.path.isfile(mesh_path) else None
        check(f"{key_filter}: export ran", r == {"FINISHED"} and names is not None, r)
        check(f"{key_filter}: exported keys", names == want, sorted(names or []))
        check(f"{key_filter}: mute/lock flags restored", flags(obj) == flags_before)
        b = json.load(open(bpath, encoding="utf-8")) if os.path.isfile(bpath) else None
        c = json.load(open(spath, encoding="utf-8")) if os.path.isfile(spath) else None
        want_b = {"schema": "sks.binding/1", "part": part}
        if want_profile:
            want_b["profile"] = want_profile
        if want_values:
            want_b["sculpt"] = sculpt_name
        check(f"{key_filter}: binding", b == want_b, b)
        if want_values:
            check(f"{key_filter}: sculpt values", c is not None and c["values"] == want_values
                  and c["schema"] == "sks.sculpt/1" and c["target"] == {"part": part}, c)
        else:
            check(f"{key_filter}: no sculpt preset", c is None, c)

    # No matching profile: expression-only (the default) sends nothing out
    # instead of falling back to every ticked key; expression + sculpt still falls back.
    none_out = [k.name for _o, k, _e, out in sk.plan(None, None, col, "EXPRESSION") if out]
    check("EXPRESSION without a profile exports nothing",
          sk.effective_filter("EXPRESSION", None) == "EXPRESSION" and none_out == [], none_out)
    check("EXPR_SCULPT without a profile falls back to follow",
          sk.effective_filter("EXPR_SCULPT", None) == "FOLLOW")

    # Dialog box, per filter
    for key_filter in ("FOLLOW", "EXPR_SCULPT", "EXPRESSION", "SCULPT"):
        pg.key_filter = key_filter
        Stub.calls = []
        sk.draw(Stub(), bpy.context.scene, game, [col], tmp)
        texts = [t for _n, t, _a in Stub.calls if t]
        ops = [a for n, _t, a in Stub.calls if n == "operator"]
        check(f"draw {key_filter}: texts are str", texts and all(isinstance(t, str) for t in texts), texts)
        # sculpt-only needs the profile too, to leave the expression keys out
        check(f"draw {key_filter}: profile picker", "mt.sks_pick_profile" in ops, ops)
        check(f"draw {key_filter}: sculpt-only hint",
              (sk.T("core.shapekey_export.sculpt_only_hint") in texts) == (key_filter == "SCULPT"), texts)
        check(f"draw {key_filter}: inactive-expression warning only for follow",
              ("mt.sks_inactive_expression_keys" in ops) == (key_filter == "FOLLOW"), ops)
    lib = sk.library(game, tmp)
    for key_filter, n_out in (("FOLLOW", 5), ("EXPR_SCULPT", 6), ("EXPRESSION", 4), ("SCULPT", 2)):
        got = sk.count_keys(lib, "arkit", [col], key_filter)
        check(f"count {key_filter}: exported / expression / used / unused", got == (n_out, 4, 2, 3), got)
    check("inactive list", sorted(r[1] for r in sk._inactive_cache.get(game, [])) ==
          sorted([EXPR_MUTED, EXPR_LOCKED]), sk._inactive_cache.get(game))

    pg.profile = "mmd"
    pg.key_filter = "FOLLOW"
    Stub.calls = []
    sk.draw(Stub(), bpy.context.scene, game, [col], tmp)
    check("chosen profile shown", any("MMD" in (t or "") for _n, t, _a in Stub.calls), Stub.calls)
    pg.profile = ""

    pg.export = False
    Stub.calls = []
    sk.draw(Stub(), bpy.context.scene, game, [col], tmp)
    check("export off: box shows only the toggle",
          [t for _n, t, _a in Stub.calls if t] == [sk.T("core.shapekey_export.export_toggle")], Stub.calls)
    shutil.rmtree(os.path.join(tmp, "reframework"), ignore_errors=True)
    export_op()
    check("export off: no blendshapes", exported_names(frm, mesh_path) == set())
    check("export off: no preset", not os.path.isdir(os.path.join(tmp, "reframework")))
    pg.export = True

    check("use_sks on by default", pg.use_sks)
    pg.use_sks = False
    pg.key_filter = "EXPRESSION"
    Stub.calls = []
    sk.draw(Stub(), bpy.context.scene, game, [col], tmp)
    check("SKS off: box stops at the SKS toggle",
          [t for _n, t, _a in Stub.calls if t] == [sk.T("core.shapekey_export.export_toggle"),
                                                   sk.T("core.shapekey_export.mode_label"),
                                                   sk.T("core.shapekey_export.use_sks")], Stub.calls)
    shutil.rmtree(os.path.join(tmp, "reframework"), ignore_errors=True)
    export_op()
    check("SKS off: keys export as ticked / locked",
          exported_names(frm, mesh_path) == set(active_expr) | set(SCULPT), sorted(exported_names(frm, mesh_path)))
    check("SKS off: no preset", not os.path.isdir(os.path.join(tmp, "reframework")))
    check("SKS off: flags untouched", flags(obj) == flags_before)
    pg.use_sks = True
    pg.key_filter = "FOLLOW"

    pg.write_preset = False
    shutil.rmtree(os.path.join(tmp, "reframework"), ignore_errors=True)
    export_op()
    check("preset off: nothing written", not os.path.isdir(os.path.join(tmp, "reframework")))
    pg.write_preset = True

    # Activate All: ticks and unlocks the two inactive expression keys, nothing else
    Stub.calls = []
    sk.draw(Stub(), bpy.context.scene, game, [col], tmp)
    r = bpy.ops.mt.sks_inactive_expression_keys(game=game)
    kb = obj.data.shape_keys.key_blocks
    check("activate all ran", r == {"FINISHED"}, r)
    check("activate all: expression keys active",
          all(not kb[n].mute and not kb[n].lock_shape for n in EXPR))
    check("activate all: sculpt flags untouched",
          kb["muted_key"].mute and kb["locked_key"].lock_shape)


def main(tmp):
    addon_utils.enable(REME, default_set=True)
    addon_utils.enable(MTK, default_set=True)
    frm = importlib.import_module(REME + ".modules.mesh.file_re_mesh")
    sk = importlib.import_module(MTK + ".core.shapekey_export")
    be = importlib.import_module(MTK + ".games.mhws.batch_export")

    check("REME_FEATURES found", sk.reme_features().get("wilds_blendshape_export", 0) >= 1, sk.reme_features())
    check("modes from RNA", sk.available_modes("MHWS") == [m for m, _n in sk.MODES], sk.available_modes("MHWS"))

    col, obj = build("ch02_001_0002.mesh")
    s = bpy.context.scene.mhw_suite_settings
    s.mhws_armor_scheme = "mhws_armor_sets.json"
    s.mhws_selected_armor = "pl001"
    s.mhws_armor_variant = "mm"
    s.mhws_autofix = False
    bpy.context.scene["mhws_natives_root"] = tmp
    be.set_binding(bpy.context.scene, "pl001", "mm", "2", "mesh", col.name)

    check("preset name falls back to the body part ID", be.preset_default_name(s, "ch02_001_000") == "ch02_001_0002")
    s.mhws_fbxskel_name = "my_skel"
    check("fbxskel name ignored while Bonesystem is off", be.preset_default_name(s, "ch02_001_000") == "ch02_001_0002")
    s.mhws_use_bonesystem = True
    check("preset name falls back to the fbxskel name", be.preset_default_name(s, "ch02_001_000") == "my_skel")
    s.mhws_use_bonesystem = False
    s.mhws_fbxskel_name = ""

    mesh_path = os.path.join(tmp, "natives", "STM", "Art", "Model", "Character", "ch02", "001", "000",
                             "2", "ch02_001_0002.mesh.241111606")
    sks_dir = os.path.join(tmp, "reframework", "data", "ShapeKeySystem", "mods", "ch02_001_000")
    run_common(sk, frm, "MHWS", s.mhws_shapekeys, col, obj, tmp, bpy.ops.mhws.batch_export,
               mesh_path, sks_dir, "ch02_001_0002", "ch02_001_0002")


tmp = tempfile.mkdtemp(prefix="mtk_sk_")
try:
    main(tmp)
except Exception:
    traceback.print_exc()
    results.append(False)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if results and all(results) else 1)
