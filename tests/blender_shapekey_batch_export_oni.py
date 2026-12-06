"""In-Blender check of shape keys + SKS files in Onimusha batch export.

    blender.exe --background --factory-startup --python-exit-code 1 --python tests/blender_shapekey_batch_export_oni.py

Needs RE-Mesh-Editor-BlendShape and this addon in the 5.1 user addons.  To run a
checkout other than the installed Modding-Toolkit-dev (a worktree), set
MTK_ADDON_DIR to a folder holding a junction to it and MTK_ADDON to that
junction's name.  A synthetic sphere with ARKit expression keys and sculpt keys
is bound to Musashi's head (ch001_00_10, slot Head) and exported through the
real oni.batch_export (the shared scheme exporter) into a temp mod root; the
.mesh is read back for its blendshape names and the SKS files are checked
against the Onimusha adapter's layout: every part is model "musashi" with
representative "musashi" (mods/musashi/musashi.json), the sculpt preset
targets the face part "Head", and the names table is mods/names/musashi_<preset>.json.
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
MTK = os.environ.get("MTK_ADDON", "Modding-Toolkit-dev")
if os.environ.get("MTK_ADDON_DIR"):
    sys.path.insert(0, os.environ["MTK_ADDON_DIR"])
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""), flush=True)


EXPR = ["jawOpen", "eyeBlinkLeft", "eyeBlinkRight", "mouthSmileLeft"]
SCULPT = {"Nose_Long": 0.4, "Jaw_Wide": 1.0, "Chin": 0.0}
SCULPT_NONZERO = {k: v for k, v in SCULPT.items() if v}


def build(name, keys=True):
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
    if keys:
        obj.shape_key_add(name="Basis")
        for i, kn in enumerate(EXPR + list(SCULPT) + ["DUMMY_x"]):
            k = obj.shape_key_add(name=kn)
            for j, v in enumerate(me.vertices):
                k.data[j].co = v.co + Vector((0.001 * (i + 1), 0, 0)) * (1 if v.co.z > 0 else 0)
        for kn, v in SCULPT.items():
            me.shape_keys.key_blocks[kn].value = v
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
    def __iter__(self):
        return iter(())
    def __len__(self):
        return 0


def files_under(root):
    out = []
    for dp, _dn, fns in os.walk(root):
        out += [os.path.relpath(os.path.join(dp, f), root).replace(os.sep, "/") for f in fns]
    return sorted(out)


def find_file(root, name):
    for dp, _dn, fns in os.walk(root):
        if name in fns:
            return os.path.join(dp, name)
    return None


def main(tmp):
    addon_utils.enable(REME, default_set=True)
    addon_utils.enable(MTK, default_set=True)
    frm = importlib.import_module(REME + ".modules.mesh.file_re_mesh")
    sk = importlib.import_module(MTK + ".core.shapekey_export")
    be = importlib.import_module(MTK + ".games.oni.batch_export")
    print("addon from", os.path.dirname(sk.__file__))

    check("REME_FEATURES oniwots", sk.reme_features().get("oniwots_blendshape_export", 0) >= 1,
          sk.reme_features())
    check("ONI is an SKS game", sk.is_sks_game("ONI"))

    scene = bpy.context.scene
    exp = be.EXPORTER
    scheme = exp.load_scheme("Musashi.json")
    groups = {g["name"].split()[-1]: g for g in scheme["groups"]}
    head_entry = groups["Head"]["entries"][0]
    body_entry = groups["Body"]["entries"][0]
    col, obj = build("ch001_00_10.mesh")
    s = scene.mhw_suite_settings
    s.oni_export_scheme = "Musashi.json"
    s.oni_use_blank_export = False
    scene["oni_natives_root"] = tmp
    scene[exp.simplified_key] = False
    cid = scheme["character_id"]
    for g in scheme["groups"]:           # only the head's mesh, nothing else
        for e in g["entries"]:
            for suffix in ("mesh", "mdf2", "chain2", "clsp", "sfur"):
                exp.set_enabled(scene, cid, e["id"], suffix, False)
    exp.set_enabled(scene, cid, head_entry["id"], "mesh", True)
    exp.set_binding(scene, cid, head_entry["id"], "mesh", col.name)
    pg = s.oni_shapekeys

    # The ONI dialog draws the shape-key box
    drawn = []
    real_draw = sk.draw
    sk.draw = lambda layout, sc, game, cols, root=None: drawn.append((game, [c.name for c in cols]))
    try:
        dlg = next(c for c in be.classes if c.__name__.endswith("BatchExportDialog"))
        fake = Stub()
        object.__setattr__(fake, "layout", Stub())
        try:
            dlg.draw(fake, bpy.context)
        except Exception as e:      # later rows may need more than the stub gives
            print("dialog draw stopped at:", repr(e))
    finally:
        sk.draw = real_draw
    check("dialog draws the shape-key box", drawn == [("ONI", [col.name])], drawn)

    Stub.calls = []
    sk.draw(Stub(), scene, "ONI", [col], tmp)
    texts = [t for _n, t, _a in Stub.calls if t]
    ops = [a for n, _t, a in Stub.calls if n == "operator"]
    check("draw: SKS toggle", sk.T("core.shapekey_export.use_sks") in texts, texts)
    check("draw: profile picker", "mt.sks_pick_profile" in ops, ops)
    check("draw: preset name field", sk.T("core.shapekey_export.preset_name") in texts, texts)
    ranked = sk.ranked_profiles("ONI", [col], tmp)
    check("arkit ranked first", ranked and ranked[0][0] == "arkit" and ranked[0][2] == 4, ranked[:2])
    check("face part = Head", exp.sks_face_part(scene, scheme, False) == "Head",
          exp.sks_face_part(scene, scheme, False))

    mesh_file = os.path.basename(head_entry["mesh"])
    mods = os.path.join(tmp, "reframework", "data", "ShapeKeySystem", "mods")
    for key_filter, want, want_values in (
            ("FOLLOW", set(EXPR) | set(SCULPT), SCULPT),
            ("EXPR_SCULPT", set(EXPR) | set(SCULPT_NONZERO), SCULPT_NONZERO)):
        pg.key_filter = key_filter
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        r = bpy.ops.oni.batch_export()
        mesh_path = find_file(tmp, mesh_file)
        names = exported_names(frm, mesh_path) if mesh_path else None
        check(f"{key_filter}: export ran", r == {"FINISHED"} and names is not None, (r, mesh_path))
        check(f"{key_filter}: exported keys", names == want, sorted(names or []))
        got = files_under(mods) if os.path.isdir(mods) else []
        check(f"{key_filter}: SKS files", got == ["musashi/musashi.json", "musashi/sculpt/Musashi.json",
                                                  "names/musashi_Musashi.json"], got)
        if len(got) != 3:
            continue
        b = json.load(open(os.path.join(mods, "musashi", "musashi.json"), encoding="utf-8"))
        check(f"{key_filter}: binding", b == {"schema": "sks.binding/1", "part": "musashi",
                                              "profile": "arkit", "sculpt": "Musashi"}, b)
        c = json.load(open(os.path.join(mods, "musashi", "sculpt", "Musashi.json"), encoding="utf-8"))
        check(f"{key_filter}: sculpt targets Head", c["target"] == {"part": "Head"}
              and c["values"] == want_values, c)
        n = json.load(open(os.path.join(mods, "names", "musashi_Musashi.json"), encoding="utf-8"))
        check(f"{key_filter}: names table = exported keys",
              n["schema"] == "sks.names/1" and set(n["names"]) == want and len(n["names"]) == len(want), n)

    pg.key_filter = "FOLLOW"
    pg.write_preset = False
    shutil.rmtree(os.path.join(tmp, "reframework"), ignore_errors=True)
    bpy.ops.oni.batch_export()
    got = files_under(mods) if os.path.isdir(mods) else []
    check("preset off: names table only", got == ["names/musashi_Musashi.json"], got)
    pg.write_preset = True

    pg.preset_name = "My Musashi"
    shutil.rmtree(os.path.join(tmp, "reframework"), ignore_errors=True)
    bpy.ops.oni.batch_export()
    got = files_under(mods) if os.path.isdir(mods) else []
    check("preset name names the files", got == ["musashi/musashi.json", "musashi/sculpt/My Musashi.json",
                                                 "names/musashi_My Musashi.json"], got)
    pg.preset_name = ""

    # Body bound too, with no keys: the head still wins the target
    bcol, _bobj = build("ch001_00_00.mesh", keys=False)
    exp.set_enabled(scene, cid, body_entry["id"], "mesh", True)
    exp.set_binding(scene, cid, body_entry["id"], "mesh", bcol.name)
    check("keyless body: face part still Head", exp.sks_face_part(scene, scheme, False) == "Head",
          exp.sks_face_part(scene, scheme, False))

    # Nothing with shape keys exported -> no SKS files
    exp.set_enabled(scene, cid, head_entry["id"], "mesh", False)
    shutil.rmtree(os.path.join(tmp, "reframework"), ignore_errors=True)
    r = bpy.ops.oni.batch_export()
    check("no keys: export ran, no SKS files",
          r == {"FINISHED"} and not os.path.isdir(os.path.join(tmp, "reframework")), r)
    check("no keys: no face part", exp.sks_face_part(scene, scheme, False) is None)


tmp = tempfile.mkdtemp(prefix="mtk_sk_oni_")
try:
    main(tmp)
except Exception:
    traceback.print_exc()
    results.append(False)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if results and all(results) else 1)
