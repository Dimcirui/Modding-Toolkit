"""In-Blender check: empty shape keys become SKS section titles (core/shapekey_export.py).

    blender.exe --background --factory-startup --python-exit-code 1 --python tests/blender_shapekey_sections.py

Two objects in one MHWS mesh collection.  "x" is empty on A but moves on B, so it
stays a key; "=====EYE=====", "plain_empty" and the trailing separator move nothing
anywhere, so they leave the mesh and become sections of the names table.
"""
import contextlib
import importlib
import io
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


ORDER_A = ["Zeta", "=====EYE=====", "x", "alpha", "plain_empty", "beta", "===== TAIL ====="]
MOVES_A = {"Zeta", "alpha", "beta"}
ORDER_B = ["x", "gamma"]
MOVES_B = {"x", "gamma"}
#: The fork numbers channels per target (the set of submeshes a key moves on), not by
#: Blender's key order: "x" moves only on B, so it comes after A's keys.
FORK_ORDER = ["Zeta", "alpha", "beta", "x", "gamma"]


def sphere(name, col, arm, z):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bm.loops.layers.uv.new()
    bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=0.1, calc_uvs=True)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, z))
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    obj.parent = arm
    obj.vertex_groups.new(name="Hip").add(list(range(len(me.vertices))), 1.0, "REPLACE")
    obj.modifiers.new("Armature", "ARMATURE").object = arm
    return obj


def add_keys(obj, order, moves):
    obj.shape_key_add(name="Basis", from_mix=False)
    for i, kn in enumerate(order):
        k = obj.shape_key_add(name=kn, from_mix=False)     # from the mix, an "empty" key isn't
        if kn in moves:
            for j, v in enumerate(obj.data.vertices):
                k.data[j].co = v.co + Vector((0.002 * (i + 1), 0, 0))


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
    a = sphere("Group_0_Sub_0__mat", col, arm, 0.0)
    b = sphere("Group_0_Sub_1__mat", col, arm, 0.3)
    add_keys(a, ORDER_A, MOVES_A)
    add_keys(b, ORDER_B, MOVES_B)
    return col, a, b


def exported_order(frm, path):
    with contextlib.redirect_stdout(io.StringIO()):
        mesh = frm.readREMesh(path)
    out = []
    bsh = getattr(mesh, "blendShapeHeader", None)
    if bsh is None or not bsh.blendShapeList:
        return out
    for data in bsh.blendShapeList:
        for t in data.blendTargetList[:data.targetCount]:
            for ch in range(t.blendShapeNum):
                n = mesh.rawNameList[mesh.blendShapeNameRemapList[int(t.blendSSIndex) + ch]]
                if n not in out:
                    out.append(n)
    return out


def flags(*objs):
    return [(o.name, k.name, k.mute, k.lock_shape) for o in objs for k in o.data.shape_keys.key_blocks]


def main(tmp):
    addon_utils.enable(REME, default_set=True)
    addon_utils.enable(MTK, default_set=True)
    frm = importlib.import_module(REME + ".modules.mesh.file_re_mesh")
    sk = importlib.import_module(MTK + ".core.shapekey_export")
    be = importlib.import_module(MTK + ".games.mhws.batch_export")

    col, a, b = build("ch02_001_0002.mesh")
    s = bpy.context.scene.mhw_suite_settings
    s.mhws_armor_scheme = "mhws_armor_sets.json"
    s.mhws_selected_armor = "pl001"
    s.mhws_armor_variant = "mm"
    s.mhws_autofix = False
    bpy.context.scene["mhws_natives_root"] = tmp
    be.set_binding(bpy.context.scene, "pl001", "mm", "2", "mesh", col.name)
    pg = s.mhws_shapekeys
    pg.write_preset = False         # sections alone must still produce a names table
    # no expression profile matches these names, and the default (expression keys
    # only) would then export nothing: sections are a FOLLOW-export feature here
    pg.key_filter = "FOLLOW"

    check("moving_names merges objects", sk.moving_names(col) == MOVES_A | MOVES_B,
          sorted(sk.moving_names(col)))
    check("section_title", sk.section_title("=====EYE=====") == "EYE"
          and sk.section_title("===== TAIL =====") == "TAIL" and sk.section_title("plain") == "plain")

    mesh_path = os.path.join(tmp, "natives", "STM", "Art", "Model", "Character", "ch02", "001", "000",
                             "2", "ch02_001_0002.mesh.241111606")
    names_dir = os.path.join(tmp, "reframework", "data", "ShapeKeySystem", "mods", "names")
    before = flags(a, b)

    check("empty_as_sections on by default", pg.empty_as_sections)
    r = bpy.ops.mhws.batch_export()
    order = exported_order(frm, mesh_path)
    check("export ran", r == {"FINISHED"}, r)
    check("mesh channels: empty keys gone, order kept", order == FORK_ORDER, order)
    check("flags restored", flags(a, b) == before)
    files = os.listdir(names_dir) if os.path.isdir(names_dir) else []
    data = json.load(open(os.path.join(names_dir, files[0]), encoding="utf-8")) if len(files) == 1 else None
    check("one names table", len(files) == 1, files)
    check("MHWS table holds sections only, no names", data is not None and "names" not in data, data)
    secs = {d["before"]: d["title"] for d in (data or {}).get("sections", [])}
    check("sections: EYE before x, plain_empty before beta, trailing dropped",
          secs == {"x": "EYE", "beta": "plain_empty"}, secs)

    pg.empty_as_sections = False
    shutil.rmtree(os.path.join(tmp, "reframework"), ignore_errors=True)
    bpy.ops.mhws.batch_export()
    check("toggle off: no names table on MHWS", not os.path.isdir(names_dir))
    check("toggle off: mesh still has no empty channels (REME drops them)",
          exported_order(frm, mesh_path) == FORK_ORDER,
          exported_order(frm, mesh_path))


tmp = tempfile.mkdtemp(prefix="mtk_sksec_")
try:
    main(tmp)
except Exception:
    traceback.print_exc()
    results.append(False)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if results and all(results) else 1)
