"""PhysBone topology before grafting. Pure Python, independent of Blender operators.

Paths contain only source bones. A virtual endpoint has its own target name,
never a source index. Keep the normalized depths even if a later graft simplifies
the path. The component key includes the prefab instance, not just a bone name.
"""

from dataclasses import dataclass, field


IGNORE, FIRST, AVERAGE = 0, 1, 2


@dataclass
class Path:
    component: str
    bones: list
    positions: list
    endpoint: bool
    targets: list = field(default_factory=list)

    def source(self, i):
        return self.bones[i] if i < len(self.bones) else None

    def sample(self, i):
        return self.positions[i] if i < len(self.positions) else 1.0


def plan_paths(bones, chain, add_end, notes):
    """Split the original hierarchy, respecting ignore subtrees and sibling order.

    RE has no joint solver averaging independent branches. For Average pin the
    common root rather than give the first strand extra motion. At deeper
    forks keep the existing first-continuation rule.
    """
    root = chain.root
    if root not in bones:
        notes.append(f"{root}: missing source root")
        return []
    mode = chain.fields.get("multiChildType", IGNORE)
    has_end = any(chain.fields.get("endpointPosition", ()))
    leaves, stack = [], [(root, [])]
    while stack:
        name, previous = stack.pop()
        kids = [b.name for b in bones[name].children if b.name not in chain.ignore]
        kids.sort(key=lambda n: chain.order.get(n, float("inf")))
        path = previous + [name]
        if name == root and len(kids) > 1 and mode != FIRST:
            path = []
            if mode != IGNORE:
                notes.append(f"{root}: multiChildType={mode} approximated with fixed root")
        if not kids:
            leaves.append(path)
        stack.extend((kid, path) for kid in reversed(kids))

    deepest = max(len(p) for p in leaves) - 1 + int(has_end)
    used, out = set(), []
    for path in leaves:
        offset = next(i for i, n in enumerate(path) if n not in used)
        used.update(path)
        real = path[offset:]
        endpoint = has_end and add_end
        if len(real) + int(endpoint) < 2:
            notes.append(f"{real[-1]}: no segment to simulate")
            continue
        ts = [i / max(deepest, 1) for i in range(offset, len(path))]
        out.append(Path(chain.key, real, ts, endpoint))
    return out


def bind_paths(paths, target_bones, mapping, notes):
    """Bind only source members; never traverse children of a mapped game bone.

    Reject overlaps before writing metadata, following the RE builder's
    first-wins rule. A skipped component must not overwrite an accepted path.
    """
    used, out = set(), []
    for path in paths:
        names = [mapping.get(n, n) for n in path.bones]
        missing = [n for n in names if n not in target_bones]
        if missing:
            notes.append(f"{path.component}: missing target {missing[0]}")
            continue
        if len(set(names)) != len(names) or not used.isdisjoint(names):
            notes.append(f"{path.component}: overlapping chain at {names[-1]}")
            continue
        used.update(names)
        path.targets = names
        out.append(path)
    return out
