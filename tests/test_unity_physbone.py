"""core/unity/physbone: PhysBone / collider fields and AnimationCurve evaluation.

The component text is the YAML a Unity prefab stores for a VRC PhysBone and a
PhysBone Collider (fields as the SDK serializes them).
"""

import _harness

_harness.load("mtkunity", "core/unity/__init__.py")
import importlib  # noqa: E402

pb = importlib.import_module("mtkunity.physbone")

PHYSBONE = """--- !u!114 &1001
MonoBehaviour:
  m_GameObject: {fileID: 10}
  m_Enabled: 1
  version: 1
  integrationType: 0
  rootTransform: {fileID: 20}
  ignoreTransforms:
  - {fileID: 21}
  endpointPosition: {x: 0, y: 0.05, z: 0}
  multiChildType: 0
  pull: 0.2
  radius: 0.03
  radiusCurve:
    serializedVersion: 2
    m_Curve:
    - serializedVersion: 3
      time: 0
      value: 0.5
      inSlope: 0
      outSlope: 0
      tangentMode: 0
    - serializedVersion: 3
      time: 1
      value: 1
      inSlope: 0
      outSlope: 0
      tangentMode: 0
    m_PreInfinity: 2
    m_PostInfinity: 2
    m_RotationOrder: 4
  maxAngleXCurve:
    serializedVersion: 2
    m_Curve: []
    m_PreInfinity: 2
    m_PostInfinity: 2
    m_RotationOrder: 4
  allowCollision: 1
  colliders:
  - {fileID: 3001}
  - {fileID: 0}
  - {fileID: 3002}
  limitType: 3
  maxAngleX: 45
  maxAngleZ: 20
  limitRotation: {x: 10, y: 0, z: -5}
"""

COLLIDER = """--- !u!114 &3001
MonoBehaviour:
  m_GameObject: {fileID: 11}
  rootTransform: {fileID: 0}
  shapeType: 1
  insideBounds: 0
  bonesAsSpheres: 1
  radius: 0.08
  height: 0.4
  position: {x: 0, y: 0.1, z: 0}
  rotation: {x: 0, y: 0, z: 0.7071068, w: 0.7071068}
"""


def run():
    assert pb.is_physbone(PHYSBONE) and not pb.is_collider(PHYSBONE)
    assert pb.is_collider(COLLIDER) and not pb.is_physbone(COLLIDER)

    f = pb.read_physbone(PHYSBONE)
    assert f["radius"] == 0.03 and f["limitType"] == 3 and f["allowCollision"] == 1, f
    assert f["maxAngleX"] == 45 and f["maxAngleZ"] == 20
    assert f["endpointPosition"] == (0.0, 0.05, 0.0)
    assert f["limitRotation"] == (10.0, 0.0, -5.0)
    assert f["radiusCurve"] == [(0.0, 0.5, 0.0, 0.0), (1.0, 1.0, 0.0, 0.0)], f["radiusCurve"]
    assert f["maxAngleXCurve"] == []
    assert pb.collider_refs(PHYSBONE) == [3001, 0, 3002]
    print("  read_physbone               OK")

    c = pb.read_collider(COLLIDER)
    assert c["shapeType"] == 1 and c["insideBounds"] == 0 and c["radius"] == 0.08 and c["height"] == 0.4
    assert c["bonesAsSpheres"] == 1
    pb.apply_override(c, {}, "bonesAsSpheres", "0", None)
    assert c["bonesAsSpheres"] == 0
    assert c["position"] == (0.0, 0.1, 0.0) and abs(c["rotation"][3] - 0.7071068) < 1e-9
    print("  read_collider               OK")

    ev = pb.curve_eval
    keys = f["radiusCurve"]
    assert ev([], 0.3) == 1.0 and ev([], 0.3, default=2.0) == 2.0
    assert ev(keys, -1) == 0.5 and ev(keys, 2) == 1.0                  # clamped
    assert abs(ev(keys, 0.5) - 0.75) < 1e-12                           # flat tangents: smoothstep midpoint
    assert abs(ev(keys, 0.25) - (0.5 + 0.5 * (3 * 0.0625 - 2 * 0.015625))) < 1e-12
    lin = [(0.0, 0.0, 1.0, 1.0), (1.0, 1.0, 1.0, 1.0)]                  # slope-1 tangents: a straight line
    assert all(abs(ev(lin, t) - t) < 1e-12 for t in (0.1, 0.37, 0.9))
    step = [(0.0, 0.2, 0.0, float("inf")), (1.0, 0.8, float("inf"), 0.0)]
    assert ev(step, 0.6) == 0.2
    print("  curve_eval                  OK")

    # the fitted PhysBone -> chain2 mapping: values inside the calibrated ranges,
    # the shape the RE Chain Editor properties take, curves entering as their mean
    pk = importlib.import_module("mtkunity.physbone_kinematics")
    assert len(pk.FEATURES) == 11 and all(len(v[3]) == 11 for v in pk.FIELDS.values())
    for adv in (0, 1):
        for pull in (0.0, 0.2, 1.0):
            for grav in (0.0, 0.3, 1.0):
                s = pk.chain2_settings({"integrationType": adv, "pull": pull, "spring": 0.5, "stiffness": 0.3,
                                        "gravity": grav, "gravityFalloff": 0.5, "immobile": 0.4})
                assert 0.06 * pk.DAMPING_SCALE - 1e-9 <= s["damping"] <= 0.97 * pk.DAMPING_SCALE + 1e-9 and s["minDamping"] == s["secondDamping"] == s["damping"], s
                assert 0.0 <= s["springForce"] <= 1.0 and s["springCalcType"] == "0"
                assert s["gravity"][0] == s["gravity"][2] == 0.0 and -20.0 <= s["gravity"][1] <= 0.0
                assert 0.18 <= s["reduceSelfDistanceRate"] <= 0.582
                assert s["secondReduceDistanceRate"] == s["reduceSelfDistanceRate"]
                assert 0.0 <= s["motionForce"] <= 120.0
    base = {"pull": 0.4}
    half = {"pull": 0.8, "pullCurve": [(0.0, 0.5, 0.0, 0.0), (1.0, 0.5, 0.0, 0.0)]}   # flat 0.5 curve
    assert pk.features(base) == pk.features(half)
    a = pk.chain2_settings({"pull": 0.2, "spring": 0.2})
    assert pk.settings_key(a) == pk.settings_key(dict(a)) and len(pk.settings_key(a)) == 5
    print("  physbone_kinematics         OK")


if __name__ == "__main__":
    run()
