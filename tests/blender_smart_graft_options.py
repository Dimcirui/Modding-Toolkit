"""In-Blender check of the Graft Physics Bones dialog options (modder.smart_graft).

    blender.exe --background --factory-startup --python-exit-code 1 --python tests/blender_smart_graft_options.py

Needs this addon (Modding-Toolkit-dev) in the 5.1 user addons.  A synthetic
source rig (MHWS import-preset names + a few physics chains, weighted on a
mesh) is grafted onto a synthetic target rig, for an MHWI and a non-MHWI target
and several option combinations.  Each run rebuilds the scene, since the graft
edits weights and the target.
"""
import importlib
import json
import os
import sys
import traceback

import addon_utils
import bpy

MTK = "Modding-Toolkit-dev"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""), flush=True)


ADDON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# name -> (parent, weighted)
PHYSICS = {
    "Hair_root": ("Hip", False),     # empty single-child root: dropped by Resolve Branches
    "Hair_0": ("Hair_root", True),
    "Hair_1": ("Hair_0", True),
    "Hair_2": ("Hair_1", True),
    "Hair_3": ("Hair_2", True),
    "Hair_4": ("Hair_3", True),
    "IK_dummy": ("Hip", False),      # helper: no weight anywhere below
    "Tail_0": ("Hip", True),         # fork: A is the long main branch, B a short side one
    "Tail_A1": ("Tail_0", True),
    "Tail_A2": ("Tail_A1", True),
    "Tail_A3": ("Tail_A2", True),
    "Tail_A4": ("Tail_A3", True),
    "Tail_A5": ("Tail_A4", True),
    "Tail_B1": ("Tail_0", True),
}


def mains(preset_dir, fname):
    d = json.load(open(os.path.join(ADDON_DIR, "assets", "presets", preset_dir, fname), encoding="utf-8"))
    out = []
    for entry in d["mappings"].values():
        for n in entry.get("main", [])[:1]:
            if n not in out:
                out.append(n)
    return out


def make_arm(name, base_names, physics=None):
    ad = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(name, ad)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    root = ad.edit_bones.new(base_names[0])
    root.head, root.tail = (0, 0, 1.0), (0, 0, 1.1)
    for i, n in enumerate(base_names[1:]):
        b = ad.edit_bones.new(n)
        b.head, b.tail = (0.01 * i, 0, 1.0), (0.01 * i, 0, 1.1)
        b.parent = root
    for i, (n, (par, _w)) in enumerate((physics or {}).items()):
        b = ad.edit_bones.new(n)
        b.head, b.tail = (0.3, 0.02 * i, 1.0 - 0.05 * i), (0.3, 0.02 * i, 0.95 - 0.05 * i)
        b.parent = ad.edit_bones[par]
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm


def make_mesh(arm):
    me = bpy.data.meshes.new("body")
    weighted = [n for n, (_p, w) in PHYSICS.items() if w]
    verts = [(0.01 * i, 0.0, 0.5) for i in range(len(weighted) * 4 + 4)]
    me.from_pydata(verts, [], [])
    obj = bpy.data.objects.new("body", me)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = arm
    obj.modifiers.new("Armature", "ARMATURE").object = arm
    hip = obj.vertex_groups.new(name="Hip")
    hip.add([len(verts) - 1, len(verts) - 2], 1.0, "REPLACE")
    for i, n in enumerate(weighted):
        obj.vertex_groups.new(name=n).add([4 * i, 4 * i + 1, 4 * i + 2, 4 * i + 3], 1.0, "REPLACE")
    for n, (_p, w) in PHYSICS.items():
        if not w:
            obj.vertex_groups.new(name=n)
    return obj


def build(target_preset):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    src = make_arm("Source", mains("import", "mhws.json"), PHYSICS)
    make_mesh(src)
    tgt = make_arm("Target", mains("bone", target_preset))
    bpy.ops.object.select_all(action="DESELECT")
    src.select_set(True)
    tgt.select_set(True)
    bpy.context.view_layer.objects.active = tgt
    return src, tgt


def run(so, target_preset, **opts):
    src, tgt = build(target_preset)
    s = bpy.context.scene.mhw_suite_settings
    s.import_preset_enum = "mhws.json"
    s.target_preset_enum = target_preset
    before = {b.name for b in tgt.data.bones}
    g = so.MODDER_OT_SmartGraftBones._gather(_Reporter(), bpy.context)
    o = so.GraftOptions(**{k: v for k, v in opts.items()})
    is_mhwi = g["is_mhwi"]
    if not is_mhwi:
        o = so.GraftOptions(**{**opts, "dissolve_centre": False})
    plan = so._plan_graft_simplify(g["source_arm"], set(g["physics_bones_names"]),
                                   g["mesh_objects"], g["src_mapper"], o, is_mhwi)
    r = bpy.ops.modder.smart_graft("EXEC_DEFAULT", **opts)
    tgt = bpy.data.objects["Target"]
    new = {b.name for b in tgt.data.bones} - before
    return r, new, plan, is_mhwi


class _Reporter:
    def report(self, level, msg):
        print("report", level, msg)


def main():
    addon_utils.enable(MTK, default_set=True)
    so = importlib.import_module(MTK + ".core.standard_ops")

    for preset, game in (("mhwi_world.json", "MHWI"), ("mhws.json", "MHWS")):
        base = dict(drop_helpers=True, dissolve_centre=True, decimate=False,
                    resolve_forks=False, add_end=True)

        r, new, plan, is_mhwi = run(so, preset, **base)
        check(f"{game}: is_mhwi detected", is_mhwi == (game == "MHWI"), is_mhwi)
        check(f"{game} plain: ran", r == {"FINISHED"}, r)
        ends = {n for n in new if n.endswith("_End")}
        check(f"{game} plain: helper dropped, empty root kept",
              "IK_dummy" not in new and "Hair_root" in new, sorted(new))
        check(f"{game} plain: ends at weighted leaves and at the fork",
              ends == {"Hair_4_End", "Tail_A5_End", "Tail_B1_End", "Tail_0_End"}, sorted(ends))
        check(f"{game} plain: preview count = grafted", plan.bone_count == len(new)
              and plan.end_count == len(ends), (plan.bone_count, plan.end_count, len(new)))

        r, new, plan, _ = run(so, preset, **{**base, "drop_helpers": False})
        check(f"{game} keep helpers: IK_dummy grafted", "IK_dummy" in new, sorted(new))
        check(f"{game} keep helpers: preview count = grafted", plan.bone_count == len(new),
              (plan.bone_count, len(new)))

        r, new, plan, _ = run(so, preset, **{**base, "resolve_forks": True})
        ends = {n for n in new if n.endswith("_End")}
        check(f"{game} resolve: empty root dropped", "Hair_root" not in new, sorted(new))
        check(f"{game} resolve: main branch continues (no fork end)",
              "Tail_0_End" not in ends and ends == {"Hair_4_End", "Tail_A5_End", "Tail_B1_End"},
              sorted(ends))
        roles = {b.name: b.get("chain_role") for b in bpy.data.objects["Target"].pose.bones
                 if b.name in new}
        check(f"{game} resolve: Tail_A1 marked main_continue", roles.get("Tail_A1") == "main_continue", roles)
        check(f"{game} resolve: preview count = grafted", plan.bone_count == len(new),
              (plan.bone_count, len(new)))

        r, new, plan, _ = run(so, preset, **{**base, "add_end": False})
        check(f"{game} no tail bones: none added", not any(n.endswith("_End") for n in new), sorted(new))
        check(f"{game} no tail bones: preview count = grafted", plan.bone_count == len(new)
              and plan.end_count == 0, (plan.bone_count, len(new)))

        r, new, plan, _ = run(so, preset, **{**base, "resolve_forks": True, "decimate": True})
        check(f"{game} halve: some bones dropped", bool(plan.decimated), plan.decimated)
        check(f"{game} halve: decimated bones not grafted", not (set(plan.decimated) & new),
              sorted(new))
        check(f"{game} halve: preview count = grafted", plan.bone_count == len(new),
              (plan.bone_count, len(new)))
        if game == "MHWI":
            check("MHWI: slot items computed", bool(plan.items), plan.items)
        else:
            check(f"{game}: no MHWI slot items", plan.items == [], plan.items)

    # Unity supplies the explicit dependencies of its own physics plan.
    src, tgt = build("mhws.json")
    settings = bpy.context.scene.mhw_suite_settings
    settings.import_preset_enum = settings.target_preset_enum = "mhws.json"
    result = bpy.ops.modder.smart_graft(
        "EXEC_DEFAULT", drop_helpers=True, add_end=False, resolve_forks=False, decimate=True,
        preserve_bones=json.dumps(["IK_dummy"] + [f"Hair_{i}" for i in range(5)]))
    check("Unity: zero-weight anchor preserved", result == {"FINISHED"} and "IK_dummy" in tgt.data.bones)
    check("Unity: planned chain survives decimation", all(f"Hair_{i}" in tgt.data.bones for i in range(5)))
    check("Unity: no heuristic tail", "Hair_4_End" not in tgt.data.bones)


class Stub:
    calls = []
    def __getattr__(self, name):
        def f(*a, **k):
            Stub.calls.append((name, k.get("text"), a[1] if len(a) > 1 else None))
            return Stub()
        return f
    def __setattr__(self, name, value):
        pass


def dialog(so, preset):
    """invoke's defaults and draw's rows, through a stand-in for the operator."""
    build(preset)
    s = bpy.context.scene.mhw_suite_settings
    s.import_preset_enum = "mhws.json"
    s.target_preset_enum = preset
    cls = so.MODDER_OT_SmartGraftBones

    class Fake:
        _gather = cls._gather
        _preview_key = staticmethod(cls._preview_key)
        _options = cls._options
        report = _Reporter.report
        layout = Stub()

    f = Fake()
    for k in ("drop_helpers", "dissolve_centre", "decimate", "resolve_forks", "add_end"):
        setattr(f, k, None)
    try:
        r = cls.invoke(f, bpy.context, None)
    except Exception as e:      # no window in background: the dialog call itself fails
        r = repr(e)
    Stub.calls = []
    cls.draw(f, bpy.context)
    props = [p for n, _t, p in Stub.calls if n == "prop"]
    texts = [t for _n, t, _p in Stub.calls if t]
    return f, props, texts, r


def dialog_checks(so):
    f, props, texts, r = dialog(so, "mhwi_world.json")
    check("MHWI dialog defaults", (f.drop_helpers, f.resolve_forks, f.add_end, f.decimate) ==
          (True, True, True, False), (f.drop_helpers, f.resolve_forks, f.add_end, f.decimate, r))
    check("MHWI dialog rows", props[:4] == ["drop_helpers", "decimate", "resolve_forks", "add_end"]
          and "mhwi_physics_unlocked" in props, props)
    check("MHWI dialog shows the slot estimate",
          any(so.T("core.standard_ops.graft_budget_header").split("{")[0] in (t or "") for t in texts), texts)
    f, props, texts, r = dialog(so, "mhws.json")
    check("non-MHWI dialog defaults", (f.drop_helpers, f.resolve_forks, f.add_end, f.decimate) ==
          (True, False, True, False), (f.drop_helpers, f.resolve_forks, f.add_end, f.decimate, r))
    check("non-MHWI dialog rows: no skirt chain / unlock",
          props == ["drop_helpers", "decimate", "resolve_forks", "add_end"], props)
    check("non-MHWI dialog shows the bone count",
          so.T("core.standard_ops.graft_count").format(n=17, e=4) in texts, texts)


try:
    main()
    dialog_checks(importlib.import_module(MTK + ".core.standard_ops"))
except Exception:
    traceback.print_exc()
    results.append(False)
print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if results and all(results) else 1)
