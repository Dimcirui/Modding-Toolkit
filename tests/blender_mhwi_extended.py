"""Extended bones on a real VRChat avatar whose physics bones fit in no split.

blender -b --factory-startup --python-exit-code 1 --python tests/blender_mhwi_extended.py --
    <unitypackage or Assets folder> <part of the avatar prefab's name>
"""
import hashlib
import importlib
import json
import os
import struct
import sys
import tempfile
import time

import addon_utils
import bpy
import numpy as np

MTK, MHW = os.environ.get("MTK_ADDON", "Modding-Toolkit-dev"), "MHW_Model_Editor-main"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "::", detail, flush=True)


def run(call):
    """(finished, error text)"""
    try:
        return call() == {'FINISHED'}, ""
    except RuntimeError as e:
        return False, str(e).strip()


def main(source, prefab, folder):
    ctx = bpy.context
    for n in (MTK, MHW):
        assert addon_utils.enable(n, default_set=True), n
    ctx.preferences.addons[MHW].preferences.showConsole = False
    qm = importlib.import_module(MTK + ".core.quick_make")
    q = importlib.import_module(MTK + ".games.mhwi.quick_make")
    ext = importlib.import_module(MTK + ".core.mhwi_extended")
    xe = importlib.import_module(MTK + ".games.mhwi.extended_export")
    imp = importlib.import_module(MTK + ".core.unity.import_ops")
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    ws = ctx.scene.mhwi_quick_ws
    ws.source_kind = 'VRCHAT'
    ws.liltoon_sources.add().path = source
    found = [p for p in imp.avatar_prefabs(imp.sources_of(ws)) if prefab.lower() in os.path.basename(p).lower()]
    ws.liltoon_prefab = min(found, key=len)
    ws.mods_dir, ws.mod_name = folder, "ExtTest"
    ctx.scene.mhw_suite_settings.mhwi_selected_hr_armor = "pl001_0000"
    make = lambda: run(lambda: bpy.ops.mhwi.make_mod('EXEC_DEFAULT', game='MHWI'))  # noqa: E731

    t = time.time()
    ok, err = make()
    check("Make Mod stops when nothing fits", not ok and err, f"{time.time() - t:.0f}s {err}")
    _src, ref = qm.scene_pair(ctx)
    qm.select_only(ctx, (ref,), ref)
    ok, err = run(lambda: bpy.ops.mhwi.split_physics_bones('EXEC_DEFAULT'))
    check("the split alone refuses too", not ok and xe.KEY not in ref, err)
    ok, err = run(lambda: bpy.ops.mhwi.split_physics_bones('EXEC_DEFAULT', extended=True))
    check("split with extended bones", ok and xe.KEY in ref, f"{len(ref.data.bones)} bones {err}")
    parts = q.part_collections(qm.mesh_collection_of(ref))
    check("only the body is extended", [p for p, c in parts.items() if xe.is_extended(c)] == ["body"], list(parts))

    sources, sourced = [], xe._source_rows
    xe._source_rows = lambda *a: sources.append(sourced(*a)) or sources[-1]
    plans, planned = [], ext.layout
    ext.layout = lambda *a: plans.append(planned(*a)) or plans[-1]
    t = time.time()
    ok, err = make()
    check("make", ok, f"{time.time() - t:.0f}s {err} {xe.notes}")
    root = os.path.join(folder, "ExtTest")
    files = [os.path.join(r, f) for r, _d, fs in os.walk(root) for f in fs]
    body = next(f for f in files if os.path.basename(f).startswith("f_body") and f.endswith(".mod3"))
    stem = os.path.splitext(body)[0]
    data = {k: open(f"{stem}.{k}", "rb").read() for k in ("mod3", "mrl3", "ctc", "ccl")}
    config = json.load(open(next(f for f in files if f.endswith("body.json")), encoding="utf-8"))
    stats = ext.inspect(data["mod3"], data["ctc"], data["ccl"])
    check("config matches the files", config["statistics"] == stats and all(
        hashlib.sha256(data[k]).hexdigest() == config["sha256"][k] for k in data), stats)
    others = [f for f in files if f.endswith(".mod3") and f != body]
    check("other parts are ordinary", all(ext.sections(open(f, "rb").read()) is None for f in others), len(others))
    check("no temporary data left", not [c.name for c in bpy.data.collections if ".mod3.0" in c.name]
          and len([o for o in bpy.data.objects if o.type == 'ARMATURE']) == len(parts) + 1)

    # the block against the project
    _head, block = ext.sections(data["mod3"])
    n = stats["joints"]
    inverse = np.frombuffer(block["bones"][88 * n:], "<f4").reshape(n, 4, 4).astype(float)
    heads = np.linalg.inv(inverse)[:, 3, :3]
    scene_heads = np.array([ref.matrix_world @ b.head_local for b in ref.data.bones])
    scale = np.ptp(heads, axis=0).max() / np.ptp(scene_heads, axis=0).max()
    scene_heads = np.column_stack([scene_heads[:, 0], scene_heads[:, 2], -scene_heads[:, 1]]) * scale
    gap = np.linalg.norm(heads[:, None] - scene_heads[None], axis=2)
    check("every bone is in the file, where it is in the scene",
          n == len(scene_heads) and gap.min(axis=0).max() < 0.02, f"max {gap.min(axis=0).max():.4f} (file units)")

    local = np.frombuffer(block["bones"][24 * n:88 * n], "<f4").reshape(n, 4, 4).astype(float)
    up = np.frombuffer(block["parents"], "<u2")
    bind = np.linalg.inv(inverse)
    off = max(np.abs((local[k] @ bind[p] if p != ext.NONE else local[k]) - bind[k]).max() for k, p in enumerate(up))
    check("local matrices and parents rebuild the bind pose", off < 1e-3, f"{off:.2e}")

    carrier = ext.Carrier(data["mod3"])
    stream = carrier.stream(ext.VERTEX)
    pos = stream[:, :12].copy().view("<f4")
    skin = np.frombuffer(block["skin"], "<u2").reshape(-1, 16)
    file_ids = [struct.unpack_from("<H", block["bones"], 24 * k)[0] for k in range(n)]
    back = {new: old for old, new in plans[0].new_id.items()}
    joint_name = {k: f"MhBone_{back[i]:03d}" for k, i in enumerate(file_ids)}
    meshes = [o for o in parts["body"].all_objects if o.type == 'MESH']
    rows, co = [], []
    for ob in meshes:
        names = {g.index: g.name for g in ob.vertex_groups if g.name in ref.data.bones}
        shape = ob.evaluated_get(ctx.evaluated_depsgraph_get()).data      # with its active shape keys
        for v, shown in zip(ob.data.vertices, shape.vertices, strict=True):
            co.append((ob.matrix_world @ shown.co)[:])
            top = sorted(((g.weight, names[g.group]) for g in v.groups if g.weight >= 0.001 and g.group in names),
                         reverse=True)[:8]
            total = sum(w for w, _b in top)
            rows.append({b: w / total for w, b in top})
    co, source = np.array(co), sources[0]
    found = np.column_stack([pos[:, 0], -pos[:, 2], pos[:, 1]]) / 100
    check("every vertex sits where its source does", len(source) == len(found)
          and np.abs(co[source] - found).max() < 1e-4)
    mask = np.frombuffer(block["mask"], "u1")
    errors = []
    for k, i in enumerate(source):
        have = {}
        for j, w in zip(skin[k, :8].tolist(), skin[k, 8:].tolist()):
            if w:
                have[joint_name[j]] = have.get(joint_name[j], 0.0) + w / 1023
        errors.append(sum(abs(rows[i].get(b, 0) - have.get(b, 0)) for b in rows[i].keys() | have.keys()))
    bad, tried, worst = sum(e > 0.02 for e in errors), len(errors), max(errors)
    check("weights in the file equal the scene's", not bad, f"{bad}/{tried} off, worst {worst:.4f}")
    check("extended vertices use extended bones", (skin[mask == 1][:, :8] >= stats["core"]).any(axis=1).mean() > 0.3,
          f"{(skin[mask == 1][:, :8] >= stats['core']).any(axis=1).mean():.2f} of {int(mask.sum())}")

    ctc = q.ctc_collection(q._armature_in(parts["body"]))
    count = lambda kind: sum(o.get("~TYPE") == kind for o in ctc.all_objects)  # noqa: E731
    check("every chain is there", (stats["chains"], stats["nodes"]) == (count("MHW_CTC_CHAIN"), count("MHW_CTC_NODE")))
    table = [struct.unpack_from("<3H", block["domains"], 6 * k) for k in range(_head["domains"])]
    print("INFO domains", table, "native", struct.unpack_from("<2I", data["ctc"], 16))

    rb = importlib.import_module(MTK + ".games.mhwi.readback")
    compared = []
    real = rb.MHWI_OT_Readback._compare
    rb.MHWI_OT_Readback._compare = staticmethod(lambda *a: compared.extend(real(*a)) or [])
    check("read-back agrees with the project", bpy.ops.mhwi.readback() == {'FINISHED'} and not compared, compared)
    bpy.ops.mhwi.readback()

    qm.select_only(ctx, (ref,), ref)
    names = [b.name for b in ref.data.bones]
    ops = importlib.import_module(MTK + ".games.mhwi.operators")
    physics = [n_ for n_ in names if ext.is_physics_id(int(n_[7:]))]
    rule = ops._rename_rule(ref, physics, False)
    check("renaming again keeps every number", rule == 'EXTENDED' and ops._renumber_report(ref, physics, rule)["fits"]
          and all(a == b for a, b in ops._plan_renumber(ref, ops._rename_batches(ref, physics, rule))))

    ctx.scene.mhw_suite_settings.mhwi_gender = 'BOTH'
    ok, err = make()
    check("both genders: the second one is refused", not ok and len(xe.notes) >= 2, xe.notes)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:]
    with tempfile.TemporaryDirectory(prefix="mtk_ext_") as temp:
        try:
            main(argv[0], argv[1], temp)
        finally:
            print(f"{sum(results)}/{len(results)} passed", flush=True)
    sys.exit(not all(results))
