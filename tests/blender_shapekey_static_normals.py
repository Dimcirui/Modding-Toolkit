"""In-Blender check of Static Normals on expression keys (core/shapekey_export.py).

    blender.exe --background --factory-startup --python-exit-code 1 --python tests/blender_shapekey_static_normals.py

Needs RE-Mesh-Editor-BlendShape (REME_FEATURES["static_normals"]) and this addon
(Modding-Toolkit-dev) in the 5.1 user addons.  The configure operator flags the
expression keys it exports for good; a batch export flags them only while the
mesh is written (the fork sees them flagged) and puts the flags back afterwards.
"""
import importlib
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

EXPR = ["jawOpen", "eyeBlinkLeft", "eyeBlinkRight", "mouthSmileLeft"]
SCULPT = ["Corset", "Chest"]


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""), flush=True)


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
    for i, kn in enumerate(EXPR + SCULPT):
        k = obj.shape_key_add(name=kn)
        for j, v in enumerate(me.vertices):
            k.data[j].co = v.co + Vector((0.001 * (i + 1), 0, 0)) * (1 if v.co.z > 0 else 0)
    kb = me.shape_keys.key_blocks
    kb["Corset"].value = 0.4
    kb["eyeBlinkRight"].mute = True         # forced out by the expression filter
    return col, obj


def static_names(sk, obj):
    return {k.name for k in obj.data.shape_keys.key_blocks if sk.is_static(k)}


def main(tmp):
    addon_utils.enable(REME, default_set=True)
    addon_utils.enable(MTK, default_set=True)
    sk = importlib.import_module(MTK + ".core.shapekey_export")
    brm = importlib.import_module(REME + ".modules.mesh.blender_re_mesh")
    be = importlib.import_module(MTK + ".games.mhws.batch_export")

    check("fork reads static normals", sk.has_static_normals(), sk.reme_features())
    check("property name matches the fork", sk.STATIC_NORMALS_PROP == brm.STATIC_NORMALS_PROPERTY)

    # ── configure operator: permanent flags ──
    col, obj = build("ch02_001_0002.mesh")
    sk.set_static(obj.data.shape_keys.key_blocks["Chest"], True)    # the user's own, left alone
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    r = bpy.ops.mt.sks_configure_shape_keys(game="MHWS", key_filter="EXPRESSION")
    check("configure ran", r == {"FINISHED"}, r)
    got = static_names(sk, obj)
    check("configure flags the expression keys", got == set(EXPR) | {"Chest"}, sorted(got))
    check("fork agrees", all(brm.hasStaticNormals(obj.data, obj.data.shape_keys.key_blocks[n])
                             for n in EXPR))

    # option off
    for n in EXPR:
        sk.set_static(obj.data.shape_keys.key_blocks[n], False)
    bpy.ops.mt.sks_configure_shape_keys(game="MHWS", key_filter="EXPRESSION", static_normals=False)
    check("configure with the option off flags nothing", static_names(sk, obj) == {"Chest"},
          sorted(static_names(sk, obj)))

    # ── batch export: flags only while the mesh is written ──
    obj.data.shape_keys.key_blocks["eyeBlinkRight"].mute = True
    s = bpy.context.scene.mhw_suite_settings
    pg = s.mhws_shapekeys
    check("export option defaults on", pg.static_normals)
    s.mhws_armor_scheme = "mhws_armor_sets.json"
    s.mhws_selected_armor = "pl001"
    s.mhws_armor_variant = "mm"
    s.mhws_autofix = False
    bpy.context.scene["mhws_natives_root"] = tmp
    be.set_binding(bpy.context.scene, "pl001", "mm", "2", "mesh", col.name)

    seen = {}
    orig = brm.hasStaticNormals

    def spy(meshData, shapeKey):
        v = orig(meshData, shapeKey)
        seen[shapeKey.name] = v
        return v
    brm.hasStaticNormals = spy
    try:
        r = bpy.ops.mhws.batch_export(mod_root=tmp) if "mod_root" in \
            bpy.ops.mhws.batch_export.get_rna_type().properties.keys() else bpy.ops.mhws.batch_export()
    finally:
        brm.hasStaticNormals = orig
    check("batch export ran", r == {"FINISHED"}, r)
    flagged_seen = {n for n, v in seen.items() if v}
    check("fork saw the expression keys flagged during export",
          set(EXPR) <= flagged_seen, (sorted(flagged_seen), sorted(seen)))
    check("flags back afterwards", static_names(sk, obj) == {"Chest"}, sorted(static_names(sk, obj)))
    check("mute back afterwards", obj.data.shape_keys.key_blocks["eyeBlinkRight"].mute)

    seen.clear()
    pg.static_normals = False
    brm.hasStaticNormals = spy
    try:
        bpy.ops.mhws.batch_export()
    finally:
        brm.hasStaticNormals = orig
    flagged_seen = {n for n, v in seen.items() if v}
    check("option off: no expression key flagged", not (set(EXPR) & flagged_seen), sorted(flagged_seen))


tmp = tempfile.mkdtemp(prefix="mtk_sn_")
try:
    main(tmp)
except Exception:
    traceback.print_exc()
    results.append(False)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if results and all(results) else 1)
