"""core.chain_convert.prune_groups_by_weights -- the convert dialog's
"only groups weighted on the target mesh".

Checked live in Blender 5.1 on SOR_00 (Body.chain2 -> RE4 keeps all 66 groups and
7 links; ch03_029_0012.chain2 against an unrelated mesh used to lose all 32).
"""

import types

import _harness


class Store(dict):
    """bpy.data.objects: removing an object also drops it from every collection."""

    def __init__(self):
        super().__init__()
        self.cols = []

    def remove(self, obj, do_unlink=True):
        self.pop(obj.name, None)
        for c in self.cols:
            if obj in c.all_objects:
                c.all_objects.remove(obj)
        if obj.parent is not None and obj in obj.parent.children:
            obj.parent.children.remove(obj)


class Obj:
    def __init__(self, store, name, type_, parent=None, bone=None, props=None, **pgs):
        self.name, self._type, self.children, self.parent = name, type_, [], parent
        self._props = dict(props or {})
        con = types.SimpleNamespace(subtarget=bone) if bone else None
        self.constraints = types.SimpleNamespace(get=lambda n, c=con: c)
        for k, v in pgs.items():
            setattr(self, k, types.SimpleNamespace(**v))
        if parent is not None:
            parent.children.append(self)
        store[name] = self

    def get(self, key, default=None):
        return self._type if key == "TYPE" else self._props.get(key, default)


class Col:
    def __init__(self, store, objs):
        self.all_objects = list(objs)
        store.cols.append(self)


def build(store):
    o = lambda *a, **k: Obj(store, *a, **k)
    hdr = o("HDR", "RE_CHAIN_HEADER")
    s_hair = o("S_hair", "RE_CHAIN_CHAINSETTINGS", hdr)
    s_skirt = o("S_skirt", "RE_CHAIN_CHAINSETTINGS", hdr)
    s_spare = o("S_spare", "RE_CHAIN_CHAINSETTINGS", hdr)      # never had a group
    g_hair = o("G_hair", "RE_CHAIN_CHAINGROUP", s_hair)
    n0 = o("hair_0", "RE_CHAIN_NODE", g_hair, bone="Hair_00")
    o("hair_1", "RE_CHAIN_NODE", n0, bone="Hair_01")
    g_skirt = o("G_skirt", "RE_CHAIN_CHAINGROUP", s_skirt)
    k0 = o("skirt_0", "RE_CHAIN_NODE", g_skirt, bone="Skirt_00")
    o("skirt_1", "RE_CHAIN_NODE", k0, bone="Skirt_01")
    cap = o("skirt_0 CAPSULE", "RE_CHAIN_NODE_CAPSULE", props={"chainNode": k0})
    return [o_ for o_ in store.values()]


def run():
    bpy, _ns = _harness.setup(version=(4, 3, 0))
    _harness.load("mtk.core.bone_correction", "core/bone_correction.py", "mtk.core")
    cc = _harness.load("mtk.core.chain_convert", "core/chain_convert.py", "mtk.core")

    # The body mesh weights the skirt only: the hair group goes with its capsules and
    # the settings it emptied; the settings that never had a group stays.
    store = Store()
    bpy.data.objects = store
    col = Col(store, build(store))
    r = cc.prune_groups_by_weights(col, {"Skirt_00", "Skirt_01", "Spine_0"})
    names = {o.name for o in col.all_objects}
    assert r == {"groups_removed": 1, "links_removed": 0, "settings_removed": 1,
                 "groups_left": 1, "skipped_all": False}, r
    assert {"G_hair", "hair_0", "hair_1", "S_hair"}.isdisjoint(names), names
    assert {"G_skirt", "skirt_0", "skirt_1", "skirt_0 CAPSULE", "S_skirt", "S_spare"} <= names

    # A capsule drawing goes with its group.
    store = Store()
    bpy.data.objects = store
    col = Col(store, build(store))
    cc.prune_groups_by_weights(col, {"Hair_00"})
    assert "skirt_0 CAPSULE" not in {o.name for o in col.all_objects}

    # Nothing weighted at all: a wrong mesh -- nothing is removed.
    store = Store()
    bpy.data.objects = store
    col = Col(store, build(store))
    before = {o.name for o in col.all_objects}
    r = cc.prune_groups_by_weights(col, {"Some_Other_Bone"})
    assert r["skipped_all"] and r["groups_removed"] == 0 and r["groups_left"] == 2, r
    assert {o.name for o in col.all_objects} == before

    # While links remain, settings stay put: the header picks theirs by position.
    store = Store()
    bpy.data.objects = store
    objs = build(store)
    link = Obj(store, "LINK", "RE_CHAIN_LINK", store["HDR"],
               re_chain_chainlink={"chainGroupAObject": "G_skirt",
                                   "chainGroupBObject": "G_skirt"})
    col = Col(store, objs + [link])
    r = cc.prune_groups_by_weights(col, {"Skirt_00"})
    assert r["groups_removed"] == 1 and r["settings_removed"] == 0, r
    assert {"S_hair", "LINK"} <= {o.name for o in col.all_objects}

    # A link naming a removed group goes, and with no link left its collisions too.
    store = Store()
    bpy.data.objects = store
    objs = build(store)
    link = Obj(store, "LINK", "RE_CHAIN_LINK", store["HDR"],
               re_chain_chainlink={"chainGroupAObject": "G_hair",
                                   "chainGroupBObject": "G_skirt"})
    lcol = Obj(store, "LINK_COL", "RE_CHAIN_LINK_COLLISION", link)
    col = Col(store, objs + [link, lcol])
    r = cc.prune_groups_by_weights(col, {"Skirt_00"})
    left = {o.name for o in col.all_objects}
    assert r["links_removed"] == 1 and "LINK" not in left and "LINK_COL" not in left, (r, left)
    assert "S_hair" not in left
    print("test_chain_prune: PASS")


if __name__ == "__main__":
    run()
