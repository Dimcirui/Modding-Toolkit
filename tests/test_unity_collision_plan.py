"""The two RE file formats must preserve the PhysBone-to-shape matrix."""
import importlib

import _harness

_harness.load("mtkunity", "core/unity/__init__.py")
cp = importlib.import_module("mtkunity.collision_plan")


def verify(users, chain2):
    slots = cp.allocate(users, chain2)
    assert list(slots) == [s for s in users if s in slots]
    assert slots == cp.allocate(users, chain2)
    masks = {}
    for shape, bit in slots.items():
        assert 0 < bit <= 0x80000000 and not bit & (bit - 1)
        assert cp.signed32(bit) & 0xffffffff == bit
        for group in users[shape]:
            masks[group] = masks.get(group, 0) | bit
    for g in set().union(*users.values()):
        mask = cp.signed32(masks.get(g, 0))
        assert not chain2 or mask != -1
        for s, b in slots.items():
            assert bool(mask & cp.signed32(b)) == (g in users[s])
    return slots


def run():
    for chain2 in (False, True):
        assert not verify({}, chain2)
        # Distinct geometry, interleaved references and an orphan.
        groups = [{"a", "b"}, {"b"}, {"a"}]
        users = {i: groups[i % 3] for i in range(75)}
        users[75] = set()
        slots = verify(users, chain2)
        assert len(slots) == 75 and len(set(slots.values())) == 3
        assert 75 not in slots
        users = {i: {i} for i in range(32)}
        slots = verify(users, chain2)
        assert len(slots) == 32 and 0x80000000 in slots.values()
        users[32] = {0, 1}
        slots = verify(users, chain2)
        assert len(slots) == 32 and 32 in slots and set(range(2, 32)) <= slots.keys()
    # All-A is blocked for CLSP, but the equivalent internal RE4 mask is valid.
    users = {i: {i, 100} for i in range(32)}
    assert len(verify(users, True)) == 31
    assert len(verify(users, False)) == 32
    users = {i: {1} for i in range(256)}
    assert len(verify(users, True)) == 256
    assert list(verify(users, False)) == list(range(255))
    # Prefer disjoint slots, including bit 31. When every bit is already in
    # use, one wildcard must not conceal the extra users of the first choice.
    users = {"a": {1}, "b": {1}, "c": {2}}
    first, second, third = [1 << i for i in cp.WILDS_BITS[:3]]
    assert cp.allocate(users, True, occupied=[first]) == {"a": second, "b": second, "c": third}
    assert cp.allocate(users, True, occupied=[-1, first]) == cp.allocate(users, True, occupied=[first])
    assert cp.allocate(users, True, occupied=[0x7fffffff])["a"] == 1 << 31
    assert cp.allocate(users, False, occupied=[1]) == cp.allocate(users, False)
    for chain2 in (False, True):
        assert not cp.allocate(users, chain2, reserved=0xffffffff)
        assert set(cp.allocate(users, chain2, reserved=0xfffffffe).values()) == {1}
    assert len(cp.allocate(users, False, embedded_count=254)) == 1
    assert not cp.allocate(users, False, embedded_count=255)
    assert cp.signed32(0x80000000) == -2147483648
    assert cp.signed32(0xffffffff) == -1
    assert cp.plane_side([0, -1, 1e-9]) == -1
    assert cp.plane_side([0, 1]) == cp.plane_side([]) == 1
    assert cp.plane_side([-1, 1]) == 0
    print("PASS Unity collision filters, capacity and plane orientation")


if __name__ == "__main__":
    run()
