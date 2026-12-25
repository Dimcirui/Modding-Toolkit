"""Allocate the explicit PhysBone collision relationships on a single part.

Only filters are shared: no geometry is merged. Keep the original shape
order, as multiple contacts can push a node in the same simulation step.
"""

from collections import defaultdict


# On Wilds, avoid the usual body slots when possible. These are candidates,
# not reserved bits: another equipped part may still use any of them.
# Flags B includes weapons and the shared floor, and remains untouched.
WILDS_BITS = (21, 22, 27, 28, 29, 30, 31, 25, 24, 20, 23, 26, *range(20))


def signed32(mask):
    """Blender IntProperty and both file writers take signed ints."""
    return (mask & 0x7fffffff) - (mask & 0x80000000)


def allocate(users, chain2, *, occupied=(), reserved=0, embedded_count=0):
    """Return {shape: single bit} in input order. users maps shapes to group IDs.

    Equal sets of consumers share one bit. If the budget is exceeded, first
    keep as many groups as possible covered, then prefer more group-shape
    pairs. Ties follow source order. Within this part no extra pairs are added.
    occupied lists the masks of other CLSP shapes, groups and links on the
    same armature. Prefer unused bits, then those used by the fewest objects.
    Embedded RE4 masks never participate in that shared namespace.
    """
    buckets = defaultdict(list)
    for shape, groups in users.items():
        if groups:
            buckets[frozenset(groups)].append(shape)
    # Already-authored channels in this file are off limits, even when
    # there are too few remaining bits for the incoming outfit.
    bits = [i for i in (WILDS_BITS if chain2 else range(32)) if not reserved & (1 << i)]
    if chain2 and occupied:
        # A wildcard on one object must not hide conflicts on the others.
        masks = tuple(occupied)
        bits = sorted(bits, key=lambda i: sum(bool(m & (1 << i)) for m in masks))
    # RE4's chainModelCollisionCount is a byte. Wilds has a separate CLSP.
    count = sum(map(len, buckets.values()))
    budget = count if chain2 else max(0, 255 - embedded_count)
    # A Wilds group with all 32 A bits set would also hit every other
    # equipped part's A slots. The toolkit rejects that at pre-export.
    if (len(buckets) <= len(bits) and count <= budget and
            not (chain2 and len(buckets) == 32 and frozenset.intersection(*buckets))):
        masks = {group_set: 1 << bit for group_set, bit in zip(buckets, bits)}
        return {s: masks[frozenset(g)] for s, g in users.items() if g}

    selected, covered, common = {}, set(), None
    remaining = dict(buckets)
    for bit in bits:
        if not remaining or not budget:
            break
        candidates = remaining
        if chain2 and len(bits) == 32 and bit == bits[-1]:
            candidates = [g for g in remaining if common.isdisjoint(g)]
            if not candidates:
                break
        best = max(candidates, key=lambda g: (len(g - covered), len(g) * len(remaining[g])))
        common = best if common is None else common & best
        shapes = remaining.pop(best)
        selected[shapes[0]] = 1 << bit
        budget -= 1
        covered.update(best)
    # Distribute the remaining physical entries among selected masks.
    for groups in sorted(buckets, key=len, reverse=True):
        first, *others = buckets[groups]
        if first in selected:
            for shape in others[:budget]:
                selected[shape] = selected[first]
                budget -= 1
    return {s: selected[s] for s in users if s in selected}


def plane_side(distances):
    """Orient a shared plane toward the simulated nodes at rest.

    Mixed signs cannot all be satisfied: preserve author direction and warn.
    """
    positive = any(d > 1e-6 for d in distances)
    negative = any(d < -1e-6 for d in distances)
    if positive and negative:
        return 0
    return -1 if negative else 1
