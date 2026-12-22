"""In-Blender check of shape keys in MHWI batch export (core/shapekey_mod3.py).

    blender.exe --background --factory-startup --python-exit-code 1 --python tests/blender_shapekey_batch_export_mhwi.py

Needs this addon (Modding-Toolkit-dev) in the 5.1 user addons and a checkout of
MHW-Model-Editor-ShapeKeys, its folder given in MHW_SHAPEKEYS_DIR.  A synthetic
mesh goes through the real mhwi.batch_export into a temp mod root and the
MHWKEYS block of the written .mod3 is read back with the fork's own reader.
"""
import importlib
import os
import shutil
import struct
import sys
import tempfile
import traceback

import addon_utils
import bmesh
import bpy
import numpy as np
from mathutils import Vector

MTK = "Modding-Toolkit-dev"
EDITOR = "MHW_ShapeKeys_Test"
SRC = os.environ.get("MHW_SHAPEKEYS_DIR", "")
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail != "" else ""), flush=True)


EXPR = ["jawOpen", "eyeBlinkLeft", "eyeBlinkRight", "mouthSmileLeft"]
EXPR_MUTED, EXPR_LOCKED = "eyeBlinkRight", "mouthSmileLeft"
SCULPT = {"Corset": 0.4, "Bang_Short": 1.0, "Chest": 0.0}
STEP = 0.001


def build(name):
    col = bpy.data.collections.new(name)
    col["~TYPE"] = "MHW_MOD3_COLLECTION"
    bpy.context.scene.collection.children.link(col)
    ad = bpy.data.armatures.new(name + " Armature")
    arm = bpy.data.objects.new(name + " Armature", ad)
    col.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    b = ad.edit_bones.new("MhBone_000")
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
    me.materials.append(bpy.data.materials.new("mat"))
    obj.vertex_groups.new(name="MhBone_000").add(list(range(len(me.vertices))), 1.0, "REPLACE")
    obj.modifiers.new("Armature", "ARMATURE").object = arm
    me.shade_smooth()
    # Authored normals that no longer follow the geometry.
    me.normals_split_custom_set([Vector((0.0, -1.0, 0.3)).normalized()[:]] * len(me.loops))
    obj.shape_key_add(name="Basis")
    for i, kn in enumerate(EXPR + list(SCULPT) + ["muted_key", "DUMMY_x", "locked_key"]):
        k = obj.shape_key_add(name=kn)
        k.value = 0.0       # 5.1 adds keys at 1
        for j, v in enumerate(me.vertices):
            k.data[j].co = v.co + Vector((STEP * (i + 1), 0, 0)) * (1 if v.co.z > 0 else 0)
    kb = me.shape_keys.key_blocks
    for kn, v in SCULPT.items():
        kb[kn].value = v
    kb["muted_key"].mute = True
    kb["muted_key"].value = 1.0
    kb["locked_key"].lock_shape = True
    kb["locked_key"].value = 0.5
    kb[EXPR_MUTED].mute = True
    kb[EXPR_MUTED].value = 0.7
    kb[EXPR_LOCKED].lock_shape = True
    kb["Corset"].relative_key = kb["muted_key"]     # its reference never goes out
    return col, obj


def snapshot(obj):
    me = obj.data
    kb = me.shape_keys.key_blocks
    co = []
    for k in kb:
        a = np.empty(len(me.vertices) * 3, np.float32)
        k.data.foreach_get("co", a)
        co.append(a.tobytes())
    n = np.empty(len(me.loops) * 3, np.float32)
    me.corner_normals.foreach_get("vector", n)
    return (me.name, me.as_pointer(), obj.active_shape_key_index,
            [(k.name, k.mute, k.lock_shape, k.value, k.relative_key.name) for k in kb], co,
            n.tobytes(), me.shape_keys.get("MHW_StaticNormals"))


def read(codec, path):
    """{ordinal: shapes}, and mesh 0's vertex positions."""
    with open(path, "rb") as f:
        b = f.read()
        nd, = struct.unpack_from("<H", b, 8)
        draws, vb, _ib, tail = struct.unpack_from("<4Q", b, 72)
        counts = [struct.unpack_from("<H", b, draws + 80 * i + 2)[0] for i in range(nd)]
        recs = codec.read_block(f, tail + 24, counts)
    stride = b[draws + 14]
    sub, off = struct.unpack_from("<2I", b, draws + 16)
    base, = struct.unpack_from("<I", b, draws + 36)
    start = vb + off + (sub + base) * stride
    pos = np.array([struct.unpack_from("<3f", b, start + stride * i) for i in range(counts[0])])
    nor = np.array([struct.unpack_from("<3b", b, start + stride * i + 12) for i in range(counts[0])]) / 127
    return recs, pos, nor


class Stub:
    calls = []
    def __getattr__(self, name):
        def f(*a, **k):
            Stub.calls.append((name, k.get("text"), a[0] if a else None, a[1] if len(a) > 1 else None))
            return Stub()
        return f
    def __setattr__(self, name, value):
        if name == "url":
            Stub.calls.append(("url", value, None, None))


def main(tmp):
    addon_utils.enable(MTK, default_set=True)
    sk = importlib.import_module(MTK + ".core.shapekey_export")
    m3 = importlib.import_module(MTK + ".core.shapekey_mod3")
    be = importlib.import_module(MTK + ".games.mhwi.batch_export")
    s = bpy.context.scene.mhw_suite_settings
    pg = s.mhwi_shapekeys

    # No fork enabled
    check("no editor: no modes", sk.available_modes("MHWI") == [])
    Stub.calls = []
    sk.draw(Stub(), bpy.context.scene, "MHWI", [], None)
    check("no editor: box offers the download",
          ("url", m3.EDITOR_URL, None, None) in Stub.calls and
          sk.T("core.shapekey_export.need_mod3_fork") in [c[1] for c in Stub.calls])

    addons = os.path.join(tmp, "scripts", "addons")
    shutil.copytree(SRC, os.path.join(addons, EDITOR), ignore=shutil.ignore_patterns(".git"))
    sys.path.insert(0, addons)
    addon_utils.enable(EDITOR, default_set=True)
    codec = importlib.import_module(EDITOR + ".addons.MHW_Model_Editor.modules.mod3.shape_codec")
    check("modes from RNA", sk.available_modes("MHWI") == [m for m, _n in sk.MODES], sk.available_modes("MHWI"))
    check("mode labels are the mod3 ones",
          [i[1] for i in sk._mode_items(pg, None)] == [sk.T("core.shapekey_export.mod3_mode1"),
                                                      sk.T("core.shapekey_export.mode_keepnormals_surface")])
    check("other games keep theirs", sk._mode_items(s.mhws_shapekeys, None)[0][1] ==
          sk.T("core.shapekey_export.mode_mode1"))

    col, obj = build("f_body026_0000.mod3")
    data = be._load_armor_sets(s.mhwi_armor_sets_file)
    model = next(i[0] for i in be.get_mhwi_hr_armor_callback(s, bpy.context) if i[0] != 'NONE')
    entry = be.get_armor_entry(data, model)
    s.mhwi_rank_tab, s.mhwi_gender = 'HR', 'F'
    s.mhwi_selected_hr_armor = model
    s.mhwi_cleanup_before_export = s.mhwi_confuse_before_export = s.mhwi_watermark_before_export = False
    bpy.context.scene["mhwi_natives_root"] = tmp
    be.set_binding(bpy.context.scene, model, "body", "mod3", col.name)
    check("export collections", be.export_mod3_collections(bpy.context.scene, entry) == [col])
    path = be._make_filepath(tmp, model, "f", "body", "mod3")

    before = snapshot(obj)
    n_meshes = len(bpy.data.meshes)

    def export():
        if os.path.isfile(path):
            os.remove(path)
        r = bpy.ops.mhwi.batch_export()
        ok = r == {"FINISHED"} and os.path.isfile(path)
        same = snapshot(obj) == before and len(bpy.data.meshes) == n_meshes
        return ok, same, *(read(codec, path) if ok else ({}, None, None))

    check("default filter = expression keys only", pg.key_filter == "EXPRESSION" and pg.mode == "KEEPNORMALS_SURFACE")
    active = [n for n in EXPR if n not in (EXPR_MUTED, EXPR_LOCKED)]
    index = {n: i + 1 for i, n in enumerate(EXPR + list(SCULPT) + ["muted_key", "DUMMY_x", "locked_key"])}
    used = {n for n, v in SCULPT.items() if v}
    base = {}
    for flt, want in (("FOLLOW", set(active) | set(SCULPT)), ("EXPR_SCULPT", set(EXPR) | used),
                      ("EXPRESSION", set(EXPR)), ("SCULPT", used)):
        pg.key_filter = flt
        ok, same, recs, pos, nor = export()
        check(f"{flt}: export ran", ok)
        check(f"{flt}: user's mesh untouched, no mesh left over", same)
        if not recs:
            check(f"{flt}: keys in file", False)
            continue
        rec = recs[0]
        keys = {k["name"]: k for k in rec["keys"][1:]}
        base[flt] = pos
        check(f"{flt}: exported keys", set(keys) == want, sorted(keys))
        check(f"{flt}: none muted", not any(k["mute"] for k in keys.values()))
        vals = {n: round(k["value"], 4) for n, k in keys.items()}
        check(f"{flt}: values", vals == {n: SCULPT.get(n, 0.0) for n in want}, vals)
        size = {n: float(np.abs(k["rows"]["delta"]).max()) for n, k in keys.items()}
        unit = size[next(n for n in want if n != "Corset")] / index[next(n for n in want if n != "Corset")]
        # Corset is stored relative to muted_key: same displacement, new reference
        exp = {n: unit * abs(index[n] - (index["muted_key"] if n == "Corset" else 0)) for n in want}
        check(f"{flt}: displacements", all(abs(size[n] - exp[n]) < unit * 0.02 for n in want), size)
        static = {n for n, k in keys.items() if k.get("static")}
        check(f"{flt}: expression keys static", rec["normal_mode"] == 1 and static == want & set(EXPR), sorted(static))
        # locked_key (value 0.5) is baked; the locked expression key has value 0
        pole = pos[np.argmax(pos[:, 1]), 0] / unit
        check(f"{flt}: locked key baked into the base", abs(abs(pole) - index["locked_key"] * 0.5) < 0.05, pole)
        want_n = np.array(Vector((0.0, -1.0, 0.3)).normalized())
        want_n = np.array([want_n[0], want_n[2], -want_n[1]])
        off = np.degrees(np.arccos(np.clip((nor / np.linalg.norm(nor, axis=1, keepdims=True)) @ want_n, -1, 1)))
        # A sideways shear of the upper half turns only the equator ring.
        check(f"{flt}: authored normals kept", np.median(off) < 1.0 and off.max() < 12, (np.median(off), off.max()))

    pg.key_filter = "EXPRESSION"
    pg.mode = "MODE1"
    _ok, _s, recs, _p, _n = export()
    check("Blender normals mode", recs and recs[0]["normal_mode"] == 2)
    pg.mode = "KEEPNORMALS_SURFACE"
    pg.static_normals = False
    _ok, _s, recs, _p, _n = export()
    check("static off", recs and not any(k.get("static") for k in recs[0]["keys"]))
    pg.static_normals = True
    pg.use_sks = False
    _ok, _s, recs, _p, _n = export()
    check("profile off: as ticked / locked", recs and {k["name"] for k in recs[0]["keys"][1:]} == set(active) | set(SCULPT))
    pg.use_sks = True
    pg.export = False
    ok, same, recs, _p, _n = export()
    check("export off: no keys", ok and same and recs == {}, recs)
    pg.export = True

    # Nothing left to export: an ordinary mod3
    pg.profile = ""
    kb = obj.data.shape_keys.key_blocks
    names = [k.name for k in kb]
    for i, k in enumerate(list(kb)[1:5]):
        k.name = f"plain_{i}"
    before = snapshot(obj)
    ok, same, recs, pos, _n = export()
    check("no expression keys: plain mod3", ok and same and recs == {})
    check("no expression keys: same base", ok and np.allclose(pos, base["EXPRESSION"], atol=1e-4))
    for k, n in zip(kb, names):
        k.name = n

    # The box
    for flt in ("FOLLOW", "EXPR_SCULPT", "EXPRESSION", "SCULPT"):
        pg.key_filter = flt
        Stub.calls = []
        sk.draw(Stub(), bpy.context.scene, "MHWI", [col], None)
        props = [c[3] for c in Stub.calls if c[0] == "prop"]
        check(f"draw {flt}: plugin link, no preset options",
              ("url", m3.PLUGIN_URL, None, None) in Stub.calls and "write_preset" not in props
              and "empty_as_sections" not in props and "static_normals" in props, props)
    kb["jawOpen"].value = 0.3
    pg.key_filter = "EXPRESSION"
    lib = sk.library("MHWI")
    check("resting expression keys listed", sk.resting_expressions(lib, "arkit", [col], "EXPRESSION") == ["jawOpen"])
    kb["jawOpen"].value = 0.0
    check("mizuki bundled", "mizuki" in lib.registry)

    # Configure writes the fork's own flags
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    r = bpy.ops.mt.sks_configure_shape_keys(game="MHWI", key_filter="EXPRESSION")
    check("configure", r == {"FINISHED"} and m3.static_names(obj.data.shape_keys) == set(EXPR)
          and "RE_StaticNormals" not in obj.data.shape_keys and not kb[EXPR_MUTED].mute and kb["Corset"].mute)


if not os.path.isdir(SRC):
    print("SKIP: MHW_SHAPEKEYS_DIR does not name a checkout of MHW-Model-Editor-ShapeKeys")
    sys.exit(0)
folder = tempfile.mkdtemp(prefix="mtk_mhwi_sk_")
try:
    main(folder)
except Exception:
    traceback.print_exc()
    results.append(False)
finally:
    shutil.rmtree(folder, ignore_errors=True)
print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if results and all(results) else 1)
