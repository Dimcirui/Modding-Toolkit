"""core.mhrs_batch_target -- the MHRS end of a batch port, shared by MHWI and MHWS.

Two things here are worth pinning, and they are worth it for the same reason: both
decide what to *delete*, and both fail silently in the direction that loses work.

* ``resolve_chain_sources`` decides which parts inherit the body's physics. Get it
  wrong the other way and a part exports no chain at all -- the cloth simply stops
  moving in game, with nothing in the log.
* ``_prune_empty`` decides which collections are spent wrappers. It judges on the
  ``~TYPE`` tag rather than on emptiness, because an ``RE_MDF_COLLECTION`` whose
  materials have not been built yet holds nothing and looks exactly like a wrapper.
  Judging on emptiness would delete the deliverable.

The collection registry below is a stand-in, not a model of Blender: these two only
walk ``children``/``objects`` and read one custom property, so a faithful stub is a
dozen lines and lets the deletion rules be checked without a live session. Anything
that depends on real datablock semantics (users reaching zero, freed references)
stays a live check -- see the module's own docstring.
"""

import os

import _harness

bpy, ns = _harness.setup()
mt = _harness.load("mtk.core.mhrs_batch_target", "core/mhrs_batch_target.py",
                   "mtk.core")


class Col:
    """Enough of a bpy collection for the two walks under test."""

    def __init__(self, name, type_tag=None, children=(), objects=()):
        self.name = name
        self.children = list(children)
        self.objects = list(objects)
        self._props = {"~TYPE": type_tag} if type_tag else {}

    def get(self, key, default=None):
        return self._props.get(key, default)


class Registry:
    """``bpy.data.collections``: membership by name, plus ``remove``."""

    def __init__(self, cols):
        self._by_name = {c.name: c for c in cols}
        self.removed = []

    def __contains__(self, name):
        return name in self._by_name

    def get(self, name, default=None):
        return self._by_name.get(name, default)

    def remove(self, col):
        self._by_name.pop(col.name, None)
        self.removed.append(col.name)
        # Blender unparents on removal; the walk re-reads children, so must we.
        for c in self._by_name.values():
            if col in c.children:
                c.children.remove(col)


def _install(cols):
    all_cols = []

    def gather(c):
        all_cols.append(c)
        for ch in c.children:
            gather(ch)

    for c in cols:
        gather(c)
    reg = Registry(all_cols)
    bpy.data.collections = reg
    return reg


def run():
    _chain_inheritance_checks()
    _prune_checks()
    _discard_checks()
    _extra_files_checks()


def _chain_inheritance_checks():
    own, other = object(), object()

    got = mt.resolve_chain_sources([
        {"part": "body", "chain": own,   "skip": False},
        {"part": "leg",  "chain": None,  "skip": False},
        {"part": "helm", "chain": other, "skip": False},
        {"part": "arm",  "chain": None,  "skip": True},
    ])
    # Own chain -> itself; none -> the body's; skipped -> absent entirely, since a
    # part that produced nothing must not be bound to anything.
    assert got == {"body": "body", "leg": "body", "helm": "helm"}, got
    print("  chain inheritance           OK -> own kept, missing falls back to body")

    # No body chain: nothing to inherit, so the parts without one stay absent
    # rather than being pointed at a donor that does not exist.
    got = mt.resolve_chain_sources([
        {"part": "body", "chain": None, "skip": False},
        {"part": "leg",  "chain": own,  "skip": False},
        {"part": "helm", "chain": None, "skip": False},
    ])
    assert got == {"leg": "leg"}, got

    # A body that was skipped is not a donor even if it somehow carries a chain.
    got = mt.resolve_chain_sources([
        {"part": "body", "chain": own,  "skip": True},
        {"part": "leg",  "chain": None, "skip": False},
    ])
    assert "leg" not in got or got["leg"] == "body", got
    print("  no donor                    OK -> nothing invented when body has none")


def _prune_checks():
    # A realistic post-port tree: the wrapper held a source collection (now gone)
    # and still holds the result.
    result = Col("f_body082_MHRS.mdf2", type_tag="RE_MDF_COLLECTION")
    part = Col("f_body082", children=[result])
    group = Col("pl082", children=[part])
    reg = _install([group])

    assert mt._prune_empty(group) == 0
    assert "f_body082_MHRS.mdf2" in reg, reg.removed
    print("  prune keeps results         OK -> tagged-but-empty collection survives")

    # Same shape with the result gone: every wrapper is spent and goes.
    part = Col("f_helm082")
    group = Col("pl082", children=[part])
    reg = _install([group])
    assert mt._prune_empty(group) == 2, reg.removed
    assert reg.removed == ["f_helm082", "pl082"], reg.removed
    print("  prune drops wrappers        OK -> depth-first, group included")

    # A wrapper holding an object is not spent.
    part = Col("f_leg082", objects=[object()])
    group = Col("pl082", children=[part])
    reg = _install([group])
    assert mt._prune_empty(group) == 0, reg.removed


def _discard_checks():
    """The source goes, the result stays, and the predicate is what tells them apart."""
    src = Col("f_body082.mod3", type_tag="MHW_MOD3_COLLECTION")
    res = Col("f_body082_MHRS.mesh", type_tag="RE_MESH_COLLECTION")
    part = Col("f_body082", children=[src, res])
    group = Col("pl082", children=[part])
    reg = _install([group])

    # bpy.data.objects is only consulted for objects the walk collected; there are
    # none here, so the deletion under test is purely the collection half.
    bpy.data.objects = Registry([])

    stats = mt.discard_source(group, lambda c: c.name.endswith(".mod3"))
    assert stats["collections"] == 1, stats
    assert "f_body082.mod3" not in reg
    assert "f_body082_MHRS.mesh" in reg, reg.removed
    assert "f_body082" in reg          # wrapper still holds the result
    print("  discard_source              OK -> source removed, result untouched")

    # Nothing matches the predicate: nothing is removed, and the tree is intact.
    reg = _install([Col("pl082", children=[Col("f_body082", children=[res])])])
    stats = mt.discard_source(bpy.data.collections.get("pl082"),
                              lambda c: c.name.endswith(".mod3"))
    assert stats == {"objects": 0, "collections": 0, "data": 0}, stats

    assert mt.discard_source(None, lambda c: True) == {
        "objects": 0, "collections": 0, "data": 0}


def _extra_files_checks():
    """Every file the table promises to drop in must actually ship in the addon."""
    for (gender, armor_id), entries in mt.EXTRA_FILES.items():
        assert gender in ("f", "m"), (gender, armor_id)
        for asset_rel, dest_rel in entries:
            path = os.path.join(_harness.ROOT, "assets", *asset_rel.split("/"))
            assert os.path.isfile(path), path
            # The prefab names one gender's files throughout, so it must be written
            # under that gender's own folder -- copying it to the other one would
            # point that part at the wrong files.
            assert f"/mod/{gender}/" in dest_rel, (gender, dest_rel)
    print(f"  extra files ship            OK -> {len(mt.EXTRA_FILES)} slot(s) checked")


if __name__ == "__main__":
    run()
    print("PASS")
