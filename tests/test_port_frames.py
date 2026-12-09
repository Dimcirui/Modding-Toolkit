"""RE9's C tables and their inversion -- the table half of the bone-frame fix.

``core/port_frames.py`` itself needs Blender; it is checked on Karin's model by
the Karin_phase2 project's port_frames/scripts/verify_port.py (every direction:
frames vs the T-posed reference, mesh shift, collider world position).  What can be checked here:

* every RE9 C is a pure axis relabel -- a signed permutation with det +1.  The thumbs
  used to carry a measured, non-permutation matrix that folded RE4's thumb tilt into C;
  the tilt is the port's job now (reference frames), C only names the axes.
* ``L/R_Leg_Foot`` has a C, the toes' (it used to have none: 120 degrees off basis).
* inverting the table for a port *out of* RE9 keeps ``L_Foot`` on the ankle's C even
  though ``L_Leg_Foot`` maps onto ``L_Foot`` too (first entry wins).
"""

import sys
import types

import _harness


def is_signed_permutation(m):
    rows = [list(r) for r in m]
    for r in rows:
        nz = [abs(v) for v in r if abs(v) > 1e-9]
        if nz != [1] and nz != [1.0]:
            return False
    for c in range(3):
        if sum(1 for r in rows if abs(r[c]) > 1e-9) != 1:
            return False
    a, b, c = rows
    det = (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
           + a[2] * (b[0] * c[1] - b[1] * c[0]))
    return abs(det - 1) < 1e-9


def load_pose_ops():
    # pose_ops builds its basis with mathutils.Matrix at import; the tables under test
    # are plain tuples, so an identity stand-in is enough.
    sys.modules.setdefault("mathutils", types.SimpleNamespace(
        Matrix=lambda rows: rows, Vector=lambda v: v, Quaternion=lambda *a: a))
    return _harness.load("mtk.core.pose_ops", "core/pose_ops.py", "mtk.core")


def run():
    _harness.setup()
    po = load_pose_ops()
    bc = _harness.load("mtk.core.bone_correction", "core/bone_correction.py", "mtk.core")

    # 1. Every RE9 C is an axis relabel.
    table = {**po._REE_BONE_CORRECTION["RE9"], **po._REE_C_SUPPLEMENT["RE9"]}
    bad = [n for n, m in table.items() if not is_signed_permutation(m)]
    assert not bad, bad
    thumbs = [n for n in table if "ThumbF" in n]
    assert len(thumbs) == 6, thumbs
    print(f"  RE9 C are signed perms     OK -> {len(table)} bones, thumbs included")

    # 2. Thumbs: rotate X 90 left, mirrored right; the foot pivot takes the toes' C.
    sup = po._REE_C_SUPPLEMENT["RE9"]
    tpose = po._REE_BONE_CORRECTION["RE9"]
    assert sup["L_Hand_ThumbF_2"] == ((1, 0, 0), (0, 0, -1), (0, 1, 0))
    assert sup["R_Hand_ThumbF_2"] == ((1, 0, 0), (0, 0, 1), (0, -1, 0))
    assert sup["L_Leg_Foot"] == tpose["L_Leg_Toes"] and sup["R_Leg_Foot"] == tpose["R_Leg_Toes"]
    # ... and stays out of the T-pose zeroing list, which is built from the T-pose table.
    assert "L_Leg_Foot" not in po._REE_TPOSE_BONES["RE9"]
    assert not any("ThumbF" in n for n in po._REE_TPOSE_BONES["RE9"])
    print("  thumb / foot pivot C       OK -> Rx(90) / mirrored, Leg_Foot = toes, not zeroed")

    # 3. Inversion: first entry wins on a shared target.
    ordered = {"L_Leg_Ankle": tpose["L_Leg_Ankle"], "L_Leg_Foot": tpose["L_Leg_Toes"]}
    inv = bc.invert_correction_table(ordered, {"L_Leg_Ankle": "L_Foot",
                                               "L_Leg_Foot": "L_Foot"})
    assert inv == {"L_Foot": bc.mat3_transpose(tpose["L_Leg_Ankle"])}, inv
    # The order _fallback_table builds it in: T-pose table first, supplement second.
    backward = {**po._REE_BONE_CORRECTION["RE9"], **po._REE_C_SUPPLEMENT["RE9"]}
    keys = list(backward)
    assert keys.index("L_Leg_Ankle") < keys.index("L_Leg_Foot")
    inv = bc.invert_correction_table(backward, {"L_Leg_Ankle": "L_Foot",
                                                "L_Leg_Foot": "L_Foot"})
    assert inv["L_Foot"] == bc.mat3_transpose(tpose["L_Leg_Ankle"]), inv["L_Foot"]
    print("  inversion, shared target   OK -> L_Foot keeps the ankle's C")
    print("PASS")


if __name__ == "__main__":
    run()
