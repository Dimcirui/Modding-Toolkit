"""CLSP channels already used on the target armature of a Wilds Unity port."""

from .. import collider_fit, rest_clearance


def _chain_masks(objects):
    """A new shape could also be picked up by an existing group or link."""
    scene_flag = rest_clearance.COLLISION_CHARACTER["chain2"]
    links = []
    for obj in objects:
        kind = obj.get("TYPE")
        if kind == "RE_CHAIN_CHAINGROUP" and rest_clearance.group_attr(obj) & scene_flag:
            yield obj.re_chain_chaingroup.clspFlags0
        elif kind == "RE_CHAIN_LINK" and any(
                c.get("TYPE") == "RE_CHAIN_LINK_COLLISION" and c.re_chain_chainlink_collision.collisionRadius > 0
                for c in obj.children):
            links.append(obj)
    if links:
        from .. import pre_export_physics
        header = next((o.re_chain_header for o in objects if o.get("TYPE") == "RE_CHAIN_HEADER"), None)
        setting = pre_export_physics._default_setting(header, objects)
        if setting and setting.re_chain_chainsettings.groupDefaultAttr & scene_flag:
            for link in links:
                yield getattr(link.re_chain_chainlink, "clspFlags0", 0)


def occupied(scene, arm):
    """(collection name, unsigned A mask) per shape or active consumer, before creation."""
    out = []
    for col in scene.collection.children_recursive:
        kind = collider_fit.collection_kind(col)
        if kind not in ("clsp", "chain2"):
            continue
        objects = col.all_objects
        if not any(getattr(o.constraints.get("BoneName"), "target", None) == arm for o in objects):
            continue
        if kind == "clsp":
            masks = (o.re_chain_chaincollision.clspBitFlag0 for o in objects if o.get("TYPE") in (
                "RE_CHAIN_COLLISION_SINGLE", "RE_CHAIN_COLLISION_CAPSULE_ROOT",
                "RE_CHAIN_COLLISION_PLANE", "RE_CHAIN_COLLISION_BOX"))
        else:
            masks = _chain_masks(objects)
        out.extend((col.name, int(mask) & 0xffffffff) for mask in masks if mask)
    return out


def conflicts(existing, used):
    """Report unavoidable overlaps once per file, for shapes actually created."""
    shared = {}
    for name, mask in existing:
        if mask & used:
            shared[name] = shared.get(name, 0) | (mask & used)
    return [f"{name} (A 0x{mask:08X})" for name, mask in sorted(shared.items())]
