"""core/unity/constraints: reading Unity's and VRChat's components, and the weight shares."""

import importlib
import os
import tempfile

import numpy as np

import _harness

_harness.load("mtkunity", "core/unity/__init__.py")
C = importlib.import_module("mtkunity.constraints")
scene = importlib.import_module("mtkunity.prefab_scene")
fails = []


def check(name, ok, detail=""):
    if not ok:
        fails.append(name)
    print("PASS" if ok else "FAIL", name, detail if not ok else "")


def vrc(rows, weight=0.5, affects=("Rotation",), extra="", active=1, frozen=0, target=0):
    slots = "".join(f"    source{i}:\n      SourceTransform: {{fileID: {f}}}\n      Weight: {w}\n"
                    f"      ParentPositionOffset: {{x: 0, y: 0, z: 0}}\n" for i, (f, w) in enumerate(rows))
    return (f"MonoBehaviour:\n  m_GameObject: {{fileID: 1}}\n  m_Enabled: 1\n  IsActive: {active}\n"
            f"  GlobalWeight: {weight}\n  TargetTransform: {{fileID: {target}}}\n  FreezeToWorld: {frozen}\n"
            f"  Sources:\n{slots}    totalLength: {len(rows)}\n    overflowList: []\n"
            + "".join(f"  Affects{a}X: 1\n" for a in affects) + extra)


OWN = """RotationConstraint:
  m_GameObject: {fileID: 1}
  m_Enabled: 1
  m_Weight: 0.25
  m_Active: 1
  m_Sources:
  - sourceTransform: {fileID: 21}
    weight: 1
  - sourceTransform: {fileID: 31}
    weight: 3
"""
f, src, tgt = C.read("MonoBehaviour", vrc([(21, 1), (31, 0.5)], 0.9, target=11))
check("VRChat rotation", (f["kind"], f["weight"], src[:3], f["weights"][:2], tgt) == ("rotation", 0.9, [21, 31, 0], [1, 0.5], 11))
check("VRChat parent", C.read("MonoBehaviour", vrc([(2, 1)], affects=("Position", "Rotation")))[0]["kind"] == "parent")
check("VRChat aim", C.read("MonoBehaviour", vrc([(2, 1)], extra="  AimAxis: {x: 0, y: 0, z: 1}\n"))[0]["kind"] == "aim")
check("other scripts are left alone", C.read("MonoBehaviour", "MonoBehaviour:\n  Sources:\n") is None)
f, src, _t = C.read("RotationConstraint", OWN)
check("Unity rotation", (f["weight"], src, f["weights"]) == (0.25, [21, 31], [1, 3]))
near = lambda a, b: set(a) == set(b) and all(abs(a[k] - b[k]) < 1e-5 for k in b)
check("shares follow both weights", near(C.shares(f, ["a", "b"]), {"a": 0.0625, "b": 0.1875}))
check("a source that is no bone", C.shares(f, ["a", None]) is None)
check("an empty slot is skipped", near(C.shares(f, ["", "b"]), {"b": 0.25}))

pts, w = [(0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)], [1, 1, 1, 1]
check("same head: all of it", C.pivot_factor(pts, w, (0, 0, 0), (0, 0, 0)) == 1)
check("one skin radius away: half", abs(C.pivot_factor(pts, w, (0, 0, 0), (0, 1, 0)) - 0.5) < 1e-9)
check("far away: none", C.pivot_factor(pts, w, (0, 0, 0), (0, 10, 0)) == 0)

check("one step", near(C.resolve({"a": {"x": 0.4}})["a"], {"a": 0.6, "x": 0.4}))
check("a chain", near(C.resolve({"a": {"b": 0.5}, "b": {"x": 0.5}})["a"], {"a": 0.5, "b": 0.25, "x": 0.25}))
loop = C.resolve({"a": {"b": 0.5}, "b": {"a": 0.5}})
check("a loop settles", near(loop["a"], {"a": 2 / 3, "b": 1 / 3}), loop)
stuck = C.resolve({"a": {"b": 1.0}, "b": {"a": 1.0}})
check("a loop that keeps nothing stays finite", all(np.isfinite(list(r.values())).all() and abs(sum(r.values()) - 1) < 1e-3
                                                   for r in stuck.values()), stuck)


def go(i, name, father):
    return (f"--- !u!1 &{i}\nGameObject:\n  m_Name: {name}\n  m_IsActive: 1\n"
            f"--- !u!4 &{i}1\nTransform:\n  m_GameObject: {{fileID: {i}}}\n  m_Father: {{fileID: {father}}}\n")


with tempfile.TemporaryDirectory() as tmp:
    base, outer = os.path.join(tmp, "base.prefab"), os.path.join(tmp, "outer.prefab")
    with open(base, "w", encoding="utf-8") as fh:
        fh.write("%YAML 1.1\n" + go(1, "Root", 0) + go(2, "Left", 11) + go(3, "Right", 11)
                 + "--- !u!114 &50\n" + vrc([(21, 1), (0, 1)]) + "--- !u!114 &51\n" + vrc([(31, 1)], active=0))
    guid = "c" * 32
    with open(outer, "w", encoding="utf-8") as fh:
        mod = lambda p, v, r="{fileID: 0}": (f"    - target: {{fileID: 50, guid: {guid}, type: 3}}\n      propertyPath: {p}\n"
                                             f"      value: {v}\n      objectReference: {r}\n")
        fh.write("%YAML 1.1\n--- !u!1001 &900\nPrefabInstance:\n  m_Modification:\n    m_TransformParent: {fileID: 0}\n"
                 "    m_Modifications:\n" + mod("GlobalWeight", 0.8)
                 + mod("Sources.source1.SourceTransform", "", f"{{fileID: {(900 ^ 31) & scene.MASK}}}")
                 + f"    m_RemovedComponents: []\n  m_SourcePrefab: {{fileID: 100100000, guid: {guid}, type: 3}}\n")
    rows = scene.bone_constraints(scene.Reader(lambda g: base).read(outer))
    check("overrides and references through a nested prefab", len(rows) == 1 and rows[0][1]["weight"] == 0.8
          and [s if s == "" else s.name for s in rows[0][2]][:3] == ["Left", "Right", ""] and rows[0][0].name == "Root", rows)

print("ALL PASS" if not fails else f"FAILS: {fails}")
raise SystemExit(bool(fails))
