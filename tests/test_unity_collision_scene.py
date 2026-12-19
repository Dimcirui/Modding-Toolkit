"""Only RE collections bound to the target armature contribute scene masks."""
import importlib
from types import SimpleNamespace as NS

import _harness


class Item:
    def __init__(self, kind, name="", **kwargs):
        self.kind = kind
        self.name = name
        self.constraints = {}
        self.parent = None
        self.children = []
        self.__dict__.update(kwargs)

    def get(self, key, default=None):
        return self.kind if key in ("TYPE", "~TYPE") else default


def run():
    _harness.setup()
    scene_masks = importlib.import_module("mtk.core.unity.collision_scene")
    arm, other = NS(name="Avatar"), NS(name="Another")
    shape = Item("RE_CHAIN_COLLISION_CAPSULE_ROOT", re_chain_chaincollision=NS(clspBitFlag0=-2147483648))
    end = Item("RE_CHAIN_COLLISION_CAPSULE_END", constraints={"BoneName": NS(target=arm)})
    direct = Item("RE_CLSP_COLLECTION", "direct", all_objects=[shape, end])
    plane = Item("RE_CHAIN_COLLISION_PLANE", re_chain_chaincollision=NS(clspBitFlag0=4),
                 constraints={"BoneName": NS(target=other)})
    accessory = Item("RE_CLSP_COLLECTION", "accessory", all_objects=[plane])
    header = Item("RE_CHAIN_HEADER", re_chain_header=NS(defaultSettingID=3))
    setting = Item("RE_CHAIN_CHAINSETTINGS", re_chain_chainsettings=NS(id=3, groupDefaultAttr=65536))
    group = Item("RE_CHAIN_CHAINGROUP", re_chain_chaingroup=NS(attrFlags=8, clspFlags0=16), parent=setting)
    link = Item("RE_CHAIN_LINK", re_chain_chainlink=NS(clspFlags0=32), children=[
        Item("RE_CHAIN_LINK_COLLISION", re_chain_chainlink_collision=NS(collisionRadius=.02))])
    node = Item("RE_CHAIN_NODE", constraints={"BoneName": NS(target=other)})
    chain = Item("RE_CHAIN_COLLECTION", "accessory.chain2", all_objects=[header, setting, group, link, node])
    scene = NS(collection=NS(children_recursive=[direct, accessory, chain]))
    assert scene_masks.occupied(scene, arm) == [("direct", 1 << 31)]
    node.constraints["BoneName"].target = arm
    plane.constraints["BoneName"].target = arm
    existing = scene_masks.occupied(scene, arm)
    assert existing == [("direct", 1 << 31), ("accessory", 4),
                        ("accessory.chain2", 16), ("accessory.chain2", 32)], existing
    assert scene_masks.conflicts(existing, 1) == []
    assert scene_masks.conflicts(existing, 48) == ["accessory.chain2 (A 0x00000030)"]
    setting.re_chain_chainsettings.groupDefaultAttr = 32  # own collisions only
    assert scene_masks.occupied(scene, arm) == existing[:2]
    plane.constraints["BoneName"].target = other
    assert scene_masks.occupied(scene, arm) == existing[:1]
    print("PASS Wilds armature scope, existing shapes, group defaults and link filters")


if __name__ == "__main__":
    run()
