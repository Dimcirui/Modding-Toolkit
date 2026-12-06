"""In-Blender check of the Toolkit against RE Mesh Editor's converted RE9 bone axes.

    blender.exe --background --factory-startup --python-exit-code 1 --python tests/blender_re9_bone_axes.py

Needs RE-Mesh-Editor-MeshFixes (the fork with REME_FEATURES["re9_bone_axes"]) and
this addon (Modding-Toolkit-dev) in the 5.1 user addons, plus the Airi Seraphim
three-game dataset (RE9 + RE4R .mesh).  Each RE9 rig is imported twice -- with
REME's axis conversion (marked) and without (unmarked) -- and:

1. ree_to_tpose puts both in the same T-pose: arms horizontal, legs vertical, and
   the marked rig's world frames @ C equal the unmarked rig's (no double correction).
   The old behaviour (RE9 table on a marked rig) is run too, to show it breaks.
2. RE9 -> RE4R from either rig gives the same RE4R skeleton, and the marked one's
   result carries no RE9 markers.
3. RE4R -> RE9 with the fork installed comes out marked, and REME's own export
   matrices (fileWorldMatrices) equal what the old unmarked port wrote.
"""
import importlib
import math
import os
import statistics
import sys
import traceback

import addon_utils
import bpy
from mathutils import Matrix

REME = "RE-Mesh-Editor-MeshFixes"
MTK = "Modding-Toolkit-dev"
# The dataset is not in the repo. Point these at the Airi Seraphim mod's
# ch0100_20_00.mesh.250925211 (RE9) and cha000_00.mesh.221108797 (RE4R).
RE9_MESH = os.environ.get("MTK_RE9_AXES_RE9_MESH", "")
RE4_MESH = os.environ.get("MTK_RE9_AXES_RE4_MESH", "")
if not (os.path.isfile(RE9_MESH) and os.path.isfile(RE4_MESH)):
    print("SKIP: set MTK_RE9_AXES_RE9_MESH and MTK_RE9_AXES_RE4_MESH to the dataset's .mesh files")
    sys.exit(0)
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail else ""), flush=True)


def angle(a, b):
    return math.degrees((a.to_3x3().normalized().inverted()
                         @ b.to_3x3().normalized()).to_quaternion().angle)


def import_rig(path, convert):
    before = set(bpy.data.objects)
    d, f = os.path.split(path)
    bpy.ops.re_mesh.importfile(files=[{"name": f}], directory=d, clearScene=False,
                               importArmatureOnly=True, loadMaterials=False,
                               loadMDFData=False, re9BoneAxes=convert)
    arm = next(o for o in bpy.data.objects if o not in before and o.type == 'ARMATURE')
    arm.name = arm.data.name = ("RE9" if path == RE9_MESH else "RE4") + (
        "_marked" if convert else "_plain")
    return arm


def activate(arm):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm


def copy_rig(arm, name):
    c = arm.copy()
    c.data = arm.data.copy()
    c.name = c.data.name = name
    bpy.context.scene.collection.objects.link(c)
    return c


def head(arm, name):
    return arm.matrix_world @ arm.data.bones[name].head_local


def elevation(arm, a, b):
    v = head(arm, b) - head(arm, a)
    return math.degrees(math.asin(max(-1.0, min(1.0, v.normalized().z))))


def tpose_metrics(arm):
    return {
        "L_arm": elevation(arm, "L_Arm_Upper", "L_Arm_Hand"),
        "R_arm": elevation(arm, "R_Arm_Upper", "R_Arm_Hand"),
        "L_leg": elevation(arm, "L_Leg_Upper", "L_Leg_Ankle"),
        "R_leg": elevation(arm, "R_Leg_Upper", "R_Leg_Ankle"),
        "spine": elevation(arm, "Hip", "Head_0"),
    }


def is_tpose(m):
    # Not exact: on this model upper arm -> wrist sits 1.2 deg up and hip -> ankle 3
    # deg in from vertical in the T-pose itself, and the spine is not zeroed at all.
    return (all(abs(m[k]) < 2.0 for k in ("L_arm", "R_arm"))
            and all(m[k] < -85.0 for k in ("L_leg", "R_leg")) and m["spine"] > 80.0)


def correction(bone):
    v = bone.get("reAxisCorrection")
    return None if v is None else Matrix((v[0:3], v[3:6], v[6:9]))


def port(src, source_game, target_game, ref):
    before = set(bpy.data.objects)
    activate(src)
    r = bpy.ops.modder.port_mesh_cross_game(
        source_game=source_game, skeleton_only=True, source_armature=src.name,
        target_game=target_game, reference_skeleton=ref)
    assert 'FINISHED' in r, r
    return next(o for o in bpy.data.objects if o not in before and o.type == 'ARMATURE')


def file_world(arm, axes):
    """What REME's exporter writes for each bone (its own code path)."""
    rot = Matrix.Rotation(math.radians(-90.0), 4, 'X')
    data = arm.data.copy()
    data.transform(rot @ arm.matrix_world)
    out = {k: v.copy() for k, v in axes.fileWorldMatrices(data).items()}
    bpy.data.armatures.remove(data)
    return out


def main():
    for mod in (REME, MTK):
        addon_utils.enable(mod, default_set=True)
    pose_ops = importlib.import_module(MTK + ".core.pose_ops")
    port_ops = importlib.import_module(MTK + ".core.mesh_port_ops")
    importlib.import_module(MTK + ".core.port_consent")._GRANTED = True
    axes = importlib.import_module(REME + ".modules.mesh.re9_bone_axes")
    check("fork detected", port_ops.reme_re9_axes_module() is axes)

    re9_m = import_rig(RE9_MESH, True)
    re9_p = import_rig(RE9_MESH, False)
    check("REME marks only the converted import",
          pose_ops._has_reme_re9_axes(re9_m) and not pose_ops._has_reme_re9_axes(re9_p))

    # ── 1. ree_to_tpose ────────────────────────────────────────────────────────
    old = copy_rig(re9_m, "RE9_marked_oldbehaviour")
    tm, tp = copy_rig(re9_m, "RE9_marked_T"), copy_rig(re9_p, "RE9_plain_T")
    for a in (tm, tp):
        activate(a)
        bpy.ops.modder.ree_to_tpose()
    mm, mp = tpose_metrics(tm), tpose_metrics(tp)
    fmt = lambda m: ", ".join(f"{k} {v:+.2f}" for k, v in m.items())
    check("T-pose, marked rig", is_tpose(mm), fmt(mm))
    check("T-pose, unmarked rig", is_tpose(mp), fmt(mp))

    zeroed = [n for n in pose_ops._REE_TPOSE_BONES["RE9"] if n in tm.data.bones]
    pos = max((head(tm, n) - head(tp, n)).length for n in zeroed)
    rot = max(angle(tm.data.bones[n].matrix_local.to_3x3() @ correction(tm.data.bones[n]),
                    tp.data.bones[n].matrix_local) for n in zeroed)
    check("marked and unmarked land on the same pose", pos < 1e-3 and rot < 0.05,
          f"{len(zeroed)} bones, max head diff {pos * 1000:.3f} mm, "
          f"max file-frame diff {rot:.4f} deg")

    orig = pose_ops._has_reme_re9_axes
    pose_ops._has_reme_re9_axes = lambda a: False      # what the Toolkit did before
    try:
        activate(old)
        bpy.ops.modder.ree_to_tpose()
    finally:
        pose_ops._has_reme_re9_axes = orig
    mo = tpose_metrics(old)
    check("(control) RE9 table on a marked rig does NOT give a T-pose",
          not is_tpose(mo), fmt(mo))

    # ── 2. RE9 -> RE4R ─────────────────────────────────────────────────────────
    # Not the Airi rig: its RE9 forearm twists (L_Arm_Lower_Twist_*) leave the plan
    # unable to place L_Forearm_Twist_s1, marked or not -- a separate, pre-existing
    # block.  The shipped RE9 reference ports; its marked twin is made with REME's
    # own computeCorrections, i.e. what REME's importer would have produced.
    ref_skel = importlib.import_module(MTK + ".core.ref_skeleton")
    src_p = ref_skel.import_reference_armature("re9", "leon.fbx")
    src_p.name = "RE9_ref_plain"
    src_m = copy_rig(src_p, "RE9_ref_marked")
    port_ops.convert_to_reme_axes(src_m, axes)
    # Even this rig hits the twist block (L/R_Forearm_Twist_s1, L/R_UpperArm_Twist_s2
    # unplaceable) -- also without any marker.  Those four are not what this test is
    # about, so they are dropped from the plan here and the correction path runs.
    real_build = port_ops.build_port_plan

    def lenient_build(*a, **kw):
        plan = real_build(*a, **kw)
        print(f"INFO plan blocks dropped (pre-existing): unplaceable {plan.uninsertable}, "
              f"split unbacked {plan.splits_unbacked}", flush=True)
        plan.uninsertable = []
        plan.splits_unbacked = []
        return plan
    port_ops.build_port_plan = lenient_build
    try:
        out_p = port(src_p, "RE9", "RE4", "leon.fbx")
        out_m = port(src_m, "RE9", "RE4", "leon.fbx")
        section3(pose_ops, port_ops, axes, fmt)
    finally:
        port_ops.build_port_plan = real_build
    check("RE9 -> RE4R from a marked rig drops the markers",
          "REMeshBoneAxes" not in out_m.data
          and not any("reAxisCorrection" in b for b in out_m.data.bones))
    common = [b.name for b in out_m.data.bones if b.name in out_p.data.bones]
    diffs = sorted(((angle(out_m.data.bones[n].matrix_local, out_p.data.bones[n].matrix_local), n)
                    for n in common), reverse=True)
    body = [d for d, n in diffs if n in pose_ops._RE4R_LIMBS]
    check("RE9 -> RE4R: marked and unmarked sources give the same limb axes",
          body and max(body) < 2.0,
          f"{len(body)} limb bones max {max(body):.2f} deg; all {len(diffs)} bones "
          f"median {statistics.median(d for d, _ in diffs):.2f}, "
          f"worst {[(n, round(d, 1)) for d, n in diffs[:4]]}")
    # A refused port in place must hand the converted rig back as it was.  The real
    # (non-lenient) plan refuses this rig, which is exactly the case.
    victim = copy_rig(src_m, "RE9_ref_marked_inplace")
    before = {b.name: (b.matrix_local.copy(), list(b["reAxisCorrection"]))
              for b in victim.data.bones}
    activate(victim)
    try:
        bpy.ops.modder.port_mesh_cross_game(
            source_game="RE9", skeleton_only=True, source_armature=victim.name,
            target_game="RE4", reference_skeleton="leon.fbx", replace_original=True)
        refused = False
    except RuntimeError:
        refused = True
    worst = max(max(angle(b.matrix_local, before[b.name][0]),
                    max(abs(x - y) for x, y in zip(b["reAxisCorrection"], before[b.name][1])))
                for b in victim.data.bones)
    check("refused in-place port restores the converted rig",
          refused and pose_ops._has_reme_re9_axes(victim) and worst < 1e-3,
          f"refused={refused}, worst {worst:.6f}")
    check("RE9 -> RE4R: ... and the same axes on every bone",
          len(common) == len(out_p.data.bones) and diffs[0][0] < 0.5,
          f"{len(common)}/{len(out_p.data.bones)} bones, worst {diffs[0][1]} {diffs[0][0]:.3f} deg")



def section3(pose_ops, port_ops, axes, fmt):
    # ── 3. RE4R -> RE9 ─────────────────────────────────────────────────────────
    re4 = import_rig(RE4_MESH, False)
    out_b = port(re4, "RE4", "RE9", "leon.fbx")
    orig_mod = port_ops.reme_re9_axes_module
    port_ops.reme_re9_axes_module = lambda: None     # upstream REME: old behaviour
    try:
        out_a = port(re4, "RE4", "RE9", "leon.fbx")
    finally:
        port_ops.reme_re9_axes_module = orig_mod
    check("RE4R -> RE9 with the fork is marked",
          pose_ops._has_reme_re9_axes(out_b)
          and all(correction(b) is not None for b in out_b.data.bones))
    check("RE4R -> RE9 without the fork is unmarked (old behaviour)",
          not pose_ops._has_reme_re9_axes(out_a)
          and not any("reAxisCorrection" in b for b in out_a.data.bones))
    fb, fa = file_world(out_b, axes), file_world(out_a, axes)
    rot = max(angle(fb[n], fa[n]) for n in fa)
    pos = max((fb[n].translation - fa[n].translation).length for n in fa)
    check("RE4R -> RE9: REME export of the marked result == old unmarked result",
          set(fb) == set(fa) and rot < 0.01 and pos < 1e-5,
          f"{len(fa)} bones, max {rot:.5f} deg, {pos * 1000:.4f} mm")
    # Body bones in the marked result should look like the family-A source: the port's
    # derived C and REME's table agree there.
    src_names = {d: s for s, d in port_ops.build_cross_game_map(
        *(port_ops._preset_by_game()[g] for g in ("RE4", "RE9"))).mapping.items()}
    body = [(angle(out_b.data.bones[n].matrix_local, re4.data.bones[src_names[n]].matrix_local), n)
            for n in axes.RE9_BODY_CORRECTION
            if n in out_b.data.bones and (src_names.get(n) or "") in re4.data.bones]
    body.sort(reverse=True)
    print(f"INFO marked RE9 body bones vs RE4R source rest: {len(body)} bones, "
          f"worst {[(n, round(d, 2)) for d, n in body[:5]]}", flush=True)
    t = copy_rig(out_b, "RE9_ported_T")
    activate(t)
    bpy.ops.modder.ree_to_tpose()
    mt = tpose_metrics(t)
    check("RE4R -> RE9 marked result T-poses", is_tpose(mt), fmt(mt))


try:
    main()
except Exception:
    traceback.print_exc()
    results.append(False)
print(f"\n{sum(results)}/{len(results)} passed", flush=True)
sys.exit(0 if results and all(results) else 1)
