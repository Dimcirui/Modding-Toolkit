"""core/pose_check.py: the game pose applied to a rig built from vanilla skeleton files."""

import importlib.util
import math
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("pose_check", os.path.join(ROOT, "core", "pose_check.py"))
pc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pc)


def rig_from(pose, edit=None):
    """(parents, rest_world) of the pose's vanilla skeleton; *edit(locals)* may change it first."""
    bones = pc.read_skeleton(os.path.join(pc.ASSETS, *pose["skeleton"].split("/")))
    locs = {b["name"]: [bones[b["parent"]]["name"] if b["parent"] >= 0 else None,
                        np.array(b["t"], float), np.array(b["r"], float)] for b in bones}
    if edit:
        edit(locs)
    parents = {n: v[0] for n, v in locs.items()}
    world = {}
    for n in pc.hierarchy_order(parents):
        m = pc.compose(locs[n][1], locs[n][2], (1, 1, 1))
        world[n] = m if parents[n] is None else world[parents[n]] @ m
    return parents, world


def test_vanilla_is_clean():
    for game, names in pc.GAME_POSES.items():
        for name in names:
            pose = pc.load_pose(name)
            parents, world = rig_from(pose)
            out = pc.evaluate(parents, world, pose, pc.vanilla_locals(pose))
            assert out["pulled"] == [], (name, out["pulled"])


def test_pick_pose():
    leon = pc.pick_pose("RE9", [b["name"] for b in pc.read_skeleton(
        os.path.join(pc.ASSETS, "native_skeletons", "re9", "ch01.refskel.8"))])
    assert leon["game"] == "re9_ch01"
    both = [b["name"] for b in pc.read_skeleton(
        os.path.join(pc.ASSETS, "native_skeletons", "re9", "ch01.refskel.8"))] + [
        b["name"] for b in pc.read_skeleton(
            os.path.join(pc.ASSETS, "native_skeletons", "re9", "ch02.refskel.8"))]
    assert pc.pick_pose("RE9", both, "ch0200_20_00 Armature")["game"] == "re9_ch02"
    assert pc.pick_pose("RE9", both, "ch0100_20_00 Armature")["game"] == "re9_ch01"
    assert pc.pick_pose("MHWI", ["root"]) is None


def test_standing_frame():
    pose = pc.load_pose("mhws")
    parents, world = rig_from(pose)
    posed = pc.evaluate(parents, world, pose)["posed"]
    for side in "LR":
        assert world[side + "_Hand"][1, 3] > 1.0 and posed[side + "_Hand"][1, 3] < 0.95
        assert posed[side + "_Toe"][1, 3] < 0.03


def moved_spine(locs):
    locs["Spine_1"][1] = locs["Spine_1"][1] + np.array([0.0, 0.03, 0.0])


def with_fakebone(locs):
    """Spine_0 > Spine_0_end > Spine_1: the 3 cm sits on the fakebone, Spine_1 keeps
    its vanilla offset below it (re4 do_fakebone)."""
    locs["Spine_0_end"] = ["Spine_0", np.array([0.0, 0.03, 0.0]), np.array([0.0, 0.0, 0.0, 1.0])]
    locs["Spine_1"][0] = "Spine_0_end"


def test_pulled_without_fakebone():
    pose = pc.load_pose("re4")
    van = pc.vanilla_locals(pose)
    out = pc.evaluate(*rig_from(pose, moved_spine), pose, van)
    assert [n for n, _ in out["pulled"]] == ["Spine_1"]
    assert abs(out["pulled"][0][1] - 30.0) < 0.01
    out = pc.evaluate(*rig_from(pose, with_fakebone), pose, van)
    assert out["pulled"] == []
    # MH Wilds has no fakebone rule: a moved bone keeps its spacing
    wilds = pc.load_pose("mhws")
    out = pc.evaluate(*rig_from(wilds, moved_spine), wilds, pc.vanilla_locals(wilds))
    assert out["pulled"] == []


def test_matrix_round_trip():
    rng = np.random.default_rng(1)
    for _ in range(50):
        q = rng.normal(size=4)
        q /= np.linalg.norm(q)
        back = pc.matrix_quat(pc.quat_matrix(q))
        assert pc.quat_angle(q, back) < 1e-4


if __name__ == "__main__":
    test_vanilla_is_clean()
    test_pick_pose()
    test_standing_frame()
    test_pulled_without_fakebone()
    test_matrix_round_trip()
    print("PASS")
