"""Run directly with python -B tests/test_unity_physics_plan.py."""
import importlib
from types import SimpleNamespace

import _harness

_harness.load("mtkunity", "core/unity/__init__.py")
plan = importlib.import_module("mtkunity.physics_plan")


def skeleton(**parents):
    bones = {n: SimpleNamespace(name=n, children=[]) for n in parents}
    for name, parent in parents.items():
        if parent:
            bones[parent].children.append(bones[name])
    return bones


def run():
    bones = skeleton(R=None, B="R", A="R", Trim="R", Lace="Trim", A2="A")
    chain = SimpleNamespace(root="R", ignore={"Trim"}, key="0:42", order={"A": 0, "B": 1},
                            fields={"endpointPosition": (0, .06, 0)})
    notes = []
    for mode, expected in ((0, [["A", "A2"], ["B"]]),
                           (1, [["R", "A", "A2"], ["B"]]),
                           (2, [["A", "A2"], ["B"]])):
        chain.fields["multiChildType"] = mode
        paths = plan.plan_paths(bones, chain, True, notes)
        assert [p.bones for p in paths] == expected
        assert all(p.endpoint for p in paths)
        assert len(notes) == int(mode == 2)
        if mode == 1:
            assert paths[0].positions == [0, 1/3, 2/3]
            assert paths[1].positions == [1/3]
        else:
            assert paths[0].positions == [0, .5]
        assert paths[0].source(len(expected[0])) is None
        assert paths[0].sample(len(expected[0])) == 1

    chain.root = "B"
    assert plan.plan_paths(bones, chain, True, notes)[0].bones == ["B"]
    assert not plan.plan_paths(bones, chain, False, notes)
    chain.fields["endpointPosition"] = (0, 0, 0)
    assert not plan.plan_paths(bones, chain, True, notes)
    chain.root = "A"
    paths = plan.plan_paths(bones, chain, True, notes)
    assert paths[0].positions == [0, 1] and not paths[0].endpoint

    # An unrelated child on the game skeleton never becomes a source node.
    targets = skeleton(GameA=None, A2="GameA", A2_End="A2", weapon="GameA")
    duplicate = plan.Path("1:42", ["A", "A2"], [0, 1], False)
    bound = plan.bind_paths(paths + [duplicate], targets, {"A": "GameA"}, notes)
    assert len(bound) == 1 and bound[0].component == "0:42"
    assert bound[0].targets == ["GameA", "A2"] and "overlapping" in notes[-1]
    assert not plan.bind_paths([duplicate], targets, {}, notes)
    assert "missing target" in notes[-1]
    print("PASS PhysBone source paths, branch modes, endpoints, depth and target binding")


if __name__ == "__main__":
    run()
