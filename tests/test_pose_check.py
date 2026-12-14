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
    rig = rig_from(pose, moved_spine)
    own = pc.evaluate(*rig, pose, van)
    cut = pc.evaluate(*rig, pose, van, cutscene=True)
    # listed in both modes; only the cutscene pose moves it
    assert own["pulled"] == cut["pulled"] and [n for n, _ in cut["pulled"]] == ["Spine_1"]
    assert abs(cut["pulled"][0][1] - 30.0) < 0.01
    plain = pc.evaluate(*rig_from(pose), pose, van, cutscene=True)["posed"]
    for name, mats in (("own", own["posed"]), ("cut", cut["posed"])):
        gap = np.linalg.norm(mats["Spine_2"][:3, 3] - mats["Spine_1"][:3, 3]) - \
            np.linalg.norm(plain["Spine_2"][:3, 3] - plain["Spine_1"][:3, 3])
        rise = mats["Spine_1"][:3, 3] - mats["Spine_0"][:3, 3]
        base = plain["Spine_1"][:3, 3] - plain["Spine_0"][:3, 3]
        assert abs(gap) < 1e-6
        assert (abs(np.linalg.norm(rise - base) - 0.03) < 1e-6) == (name == "own"), name
    out = pc.evaluate(*rig_from(pose, with_fakebone), pose, van, cutscene=True)
    assert out["pulled"] == []
    # MH Wilds has no fakebone rule: a moved bone keeps its spacing
    wilds = pc.load_pose("mhws")
    out = pc.evaluate(*rig_from(wilds, moved_spine), wilds, pc.vanilla_locals(wilds))
    assert out["pulled"] == []


def test_parts_share_joints():
    """A part file that disagrees with the body on a bone still follows the body's
    joint; its own extra bones hang off that joint with their own offset."""
    pose = pc.load_pose("re4")
    van = pc.vanilla_locals(pose)
    body = pc.evaluate(*rig_from(pose), pose, van)["posed"]

    def part(locs):
        moved_spine(locs)
        locs["Hair_00"] = ["Head", np.array([0.0, 0.1, 0.0]), np.array([0.0, 0.0, 0.0, 1.0])]
    parents, world = rig_from(pose, part)
    alone = pc.evaluate(parents, world, pose, van)["posed"]
    out = pc.evaluate(parents, world, pose, van, joints=body)
    assert np.linalg.norm(alone["Head"][:3, 3] - body["Head"][:3, 3]) > 0.02
    for name in body:
        assert np.allclose(out["posed"][name], body[name]), name
    local = np.linalg.inv(world["Head"]) @ world["Hair_00"]
    assert np.allclose(out["posed"]["Hair_00"], body["Head"] @ local)
    assert out["pulled"] == []


def test_pose_kinds():
    """Extra frames beside the standing one, per game; RE9 picks the character's."""
    assert pc.available_kinds("RE4") == ["stand", "crouch", "stride"]
    assert pc.available_kinds("MHWS") == ["stand", "arms", "stride"]
    assert pc.available_kinds("MHWI") == []
    grace = pc.pick_pose("RE9", [], "ch0200_20_00 Armature", "crouch")
    assert grace["game"] == "re9_ch02" and grace["pose"] == "crouch"
    assert pc.pick_pose("RE4", [], "", "arms") is None


def test_root_put_back():
    """A stride frame travels and turns on the root; posed, the root sits where it rests."""
    pose = pc.load_pose("re4_stride")
    parents, world = rig_from(pose)
    posed = pc.evaluate(parents, world, pose, pc.vanilla_locals(pose))["posed"]
    root = next(n for n, p in parents.items() if p is None and n == "root")
    assert np.allclose(posed[root], world[root], atol=1e-6)


def test_cutscene_games():
    assert [g for g in pc.GAME_POSES if pc.has_cutscene_spacing(g)] == ["RE4", "RE9", "ONI"]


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
    test_parts_share_joints()
    test_pose_kinds()
    test_root_put_back()
    test_cutscene_games()
    test_matrix_round_trip()
    print("PASS")
