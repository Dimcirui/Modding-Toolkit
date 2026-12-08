"""core/port_mapping.py — which source bone becomes which target bone, and what
happens to the rest.

The model is REasy's (seifhassine/REasy, MIT, ``file_handlers/mesh/blender/mapping.py``):
every source bone gets one row; a row is either *mapped* to a target bone or carries an
explicit action -- MERGE its weights into the nearest mapped ancestor, ADD it to the
target rig as it is, or DROP its weights.  REasy cannot be imported in Blender (it
uses Python 3.15 ``lazy import``), so the logic is restated here without numpy.  The
JSON written by :meth:`PortMapping.to_json` is REasy's ``reasy-bone-mapping`` format,
so a mapping saved by either tool loads in the other.

Order of evidence
-----------------
Each layer only fills rows the layers above it left empty:

1. ``role``      both rigs resolve the same body part (``core.skeleton_roles``).  The
                 spine and neck map proportionally along the chain, so a 3-bone spine
                 lands on a 3-bone spine bone for bone whatever the presets call them.
2. ``preset``    the hand-made bone presets, where *both* games list the bone as the
                 ``main`` of the same standard key (and ``bone_mapper._PRESET_GAP_FILL``).
                 This is the override layer: knee helpers, twist bones, palms -- what
                 the role table does not describe.  A preset pair that contradicts a
                 layer-1 role pair loses and is reported in ``conflicts``.
3. ``fallback``  a role the target lacks, routed to its fallback role (knee -> shin,
                 toe -> ball -> ankle).
4. ``exact``     the same name, among the target's skeleton bones.
5. ``name``      the same normalised name (``l|thigh``), when exactly one target bone has it.
6. ``position``  the nearest target joint within ``0.02 x`` the target skeleton's size,
                 searched only below the mapped ancestor's target.
7. ``manual``    a saved mapping (:meth:`apply_json`) overrides all of the above.

Why a preset is not simply trusted: a preset maps bones to *standard keys*, and the
key is chosen per preset.  mhws.json puts ``Spine_0`` in ``spine_01`` and re4.json puts
``Spine_1`` there, so composing them shifts the trunk by one vertebra; mhws.json files
``L_Instep`` (the ball of the foot, measured 80 mm in front of the ankle) under the foot
because re4.json has no instep key, where RE4's ball joint is ``L_Toe``.  Body-part
roles carry no such choice.

Unmapped rows
-------------
A bone the source game's own skeleton has (native list, presets, or a claimed role) and
that has a mapped ancestor MERGEs into it: it is rig furniture of the source game.
Anything else is ADDed -- the model's own hair, cloth and prop bones, which are the
reason a port exists.  Nothing is dropped unless a manual mapping says so.

Losses
------
:meth:`PortMapping.losses` lists every step that loses deformation data: weighted bones
merged into another bone and weighted bones dropped.  :func:`influence_overflow` counts
the vertices that will be cut to the target's weights-per-vertex limit.  The operator
shows both and runs only once the user has accepted them.
"""

import json
import math
from dataclasses import dataclass, field

from . import skeleton_roles

MERGE, ADD, DROP = "merge", "add", "drop"
ACTIONS = (MERGE, ADD, DROP)

ROLE, PRESET, FALLBACK, EXACT, NAME, POSITION, MANUAL, LOADED = (
    "role", "preset", "fallback", "exact", "name", "position", "manual", "loaded")
#: Most trusted first; the order the layers run in.
ORIGINS = (ROLE, PRESET, FALLBACK, EXACT, NAME, POSITION, MANUAL, LOADED)

MAPPING_FORMAT = "reasy-bone-mapping"

#: Position tolerance as a fraction of the target skeleton's largest extent (REasy's
#: value: 34 mm on a 1.7 m character).
POSITION_TOLERANCE = 0.02


@dataclass(frozen=True)
class Bone:
    name: str
    parent: str = ""
    head: tuple = None     # rest head, metres, the same frame on both rigs; None if unknown


@dataclass
class MappingRow:
    source: str
    weighted: int = 0      # vertices with a non-zero weight on this bone
    target: str = ""
    action: str = ADD      # what an unmapped row does with its weights
    origin: str = ""       # one of ORIGINS; "" when unmapped
    known: bool = False    # part of the source game's skeleton rather than the model's own
    merge_into: str = ""   # MERGE rows: the *source* bone whose weights these join

    @property
    def mapped(self):
        return bool(self.target)


@dataclass(frozen=True)
class Conflict:
    """A lower layer that disagreed with the layer that won.  Reported, not applied."""
    source: str
    chosen: str
    chosen_origin: str
    other: str
    other_origin: str


@dataclass(frozen=True)
class Loss:
    """One lossy step.  *kind*: ``merge`` (several bones' weights become one bone's) or
    ``drop`` (weights discarded).  *sources* are the weighted source bones affected."""
    kind: str
    sources: tuple
    target: str
    vertices: int

    def key(self):
        return (self.kind, self.sources, self.target)


@dataclass
class PortMapping:
    source: dict                      # name -> Bone, in the rig's order
    target: dict                      # name -> Bone
    rows: list = field(default_factory=list)
    families: tuple = ()              # (source family, target family) when roles resolved
    conflicts: list = field(default_factory=list)
    #: The target's trunk in order -- hips, spine chain, neck chain, head -- when its
    #: roles resolved; what :meth:`chain_gaps` walks.
    trunk: tuple = ()

    def __post_init__(self):
        self._rows = {row.source: row for row in self.rows}

    def row(self, name):
        return self._rows.get(name)

    def ancestors(self, name):
        seen = {name}
        parent = self.source[name].parent if name in self.source else ""
        while parent and parent not in seen:
            seen.add(parent)
            yield parent
            parent = self.source[parent].parent if parent in self.source else ""

    def mapped_ancestor(self, name):
        """The target of the nearest mapped ancestor, or ``""``.

        REasy falls back to the target's root here.  This does not: a bone with no
        mapped ancestor is outside the body (a prop root, a second rig), and merging it
        into the scene origin is never what the model meant.  It is ADDed instead.
        """
        for parent in self.ancestors(name):
            row = self.row(parent)
            if row is not None and row.mapped:
                return row.target
        return ""

    def merge_target(self, name):
        """The target bone a MERGE row's weights end up on, or ``""``."""
        row = self.row(name)
        if row is not None and row.merge_into:
            into = self.row(row.merge_into)
            return into.target if into is not None else ""
        return self.mapped_ancestor(name)

    def set_target(self, name, target, origin=MANUAL):
        row = self._rows[name]
        row.target = target if target in self.target else ""
        row.origin = origin if row.target else ""

    def set_action(self, name, action):
        if action not in ACTIONS:
            raise ValueError(f"action {action!r}")
        row = self._rows[name]
        row.target, row.origin, row.action = "", "", action
        if action == MERGE and not row.merge_into:
            row.merge_into = next((a for a in self.ancestors(name)
                                   if self.row(a) is not None and self.row(a).mapped), "")

    def skeleton_size(self):
        heads = [b.head for b in self.target.values() if b.head is not None]
        if len(heads) < 2:
            return 1.0
        return max(max(h[i] for h in heads) - min(h[i] for h in heads) for i in range(3))

    # ── results ──────────────────────────────────────────────────────────────

    def chain_gaps(self):
        """``{target bone: (before, after, t)}`` for trunk bones no source bone lands on.

        A source chain shorter than the target's -- MHRise's 2 spine bones and 1 neck
        onto the 3 + 2 of MHWilds / RE4 / RE9, or a single-neck rig such as Endfield's
        -- is paired end to end, which leaves the target's middle bones without a
        source.  The game animates them all the same, and each child's motion is
        relative to its parent, so a missing ``Neck_1`` shifts the head.  Each gap is
        to be inserted between its nearest landed neighbours along the trunk, at the
        fraction *t* the target reference puts it (by position when both neighbours
        have one, else evenly by index).  Gaps at either end of the trunk have no
        neighbour on one side and are left out.
        """
        landed = {row.target for row in self.rows if row.mapped}
        trunk = list(self.trunk)
        out = {}
        for i, name in enumerate(trunk):
            if name in landed:
                continue
            before = next((j for j in range(i - 1, -1, -1) if trunk[j] in landed), None)
            after = next((j for j in range(i + 1, len(trunk)) if trunk[j] in landed), None)
            if before is None or after is None:
                continue
            a, b = trunk[before], trunk[after]
            t = (i - before) / (after - before)
            heads = [self.target[n].head if n in self.target else None for n in (a, name, b)]
            if all(h is not None for h in heads):
                ha, hn, hb = heads
                axis = [y - x for x, y in zip(ha, hb)]
                length = sum(c * c for c in axis)
                if length > 0:
                    t = sum((y - x) * c for x, y, c in zip(ha, hn, axis)) / length
            out[name] = (a, b, min(1.0, max(0.0, t)))
        return out

    def mapping(self):
        """``{source: target}`` for every row that lands on a target bone: the mapped
        rows, plus MERGE rows sent to their mapped ancestor's target."""
        out = {}
        for row in self.rows:
            if row.mapped:
                out[row.source] = row.target
            elif row.action == MERGE:
                into = self.merge_target(row.source)
                if into:
                    out[row.source] = into
        return out

    def merges(self):
        """``{source: source bone it merges into}`` for the MERGE rows that have one.

        In source names on purpose: the port merges before it renames, so the bone
        taking the weights is still called what the source game calls it.
        """
        return {row.source: row.merge_into for row in self.rows
                if not row.mapped and row.action == MERGE and row.merge_into}

    def kept(self):
        """Source bones that stay as they are (ADD, or MERGE with nowhere to go)."""
        mapped = self.mapping()
        return [row.source for row in self.rows
                if row.source not in mapped and row.action != DROP]

    def dropped(self):
        return [row.source for row in self.rows if not row.mapped and row.action == DROP]

    def losses(self):
        """Every weighted bone whose weights stop being its own: merged with another
        weighted bone into one target, merged into an ancestor, or dropped."""
        groups = {}
        for src, dst in self.mapping().items():
            groups.setdefault(dst, []).append(src)
        weighted = {row.source: row.weighted for row in self.rows}
        out = []
        for dst, srcs in sorted(groups.items()):
            live = sorted(s for s in srcs if weighted.get(s, 0) > 0)
            if len(live) > 1:
                out.append(Loss(MERGE, tuple(live), dst, sum(weighted[s] for s in live)))
        for name in self.dropped():
            if weighted.get(name, 0) > 0:
                out.append(Loss(DROP, (name,), "", weighted[name]))
        return out

    def counts(self):
        """``{origin: n}`` over mapped rows, plus ``merge`` / ``add`` / ``drop`` for the rest."""
        out = {}
        mapped = self.mapping()
        for row in self.rows:
            if row.mapped:
                key = row.origin
            elif row.action == MERGE and row.source in mapped:
                key = MERGE
            elif row.action == DROP:
                key = DROP
            else:
                key = ADD
            out[key] = out.get(key, 0) + 1
        return out

    # ── persistence (REasy's format) ─────────────────────────────────────────

    def to_json(self):
        entries = {row.source: {"target": row.target} if row.mapped else {"action": row.action}
                   for row in self.rows}
        return json.dumps({"format": MAPPING_FORMAT, "version": 1, "entries": entries}, indent=1)

    def apply_json(self, text):
        data = json.loads(text)
        if (not isinstance(data, dict) or data.get("format") != MAPPING_FORMAT
                or not isinstance(data.get("entries", {}), dict)):
            raise ValueError("not a bone mapping file")
        applied = 0
        for row in self.rows:
            entry = data.get("entries", {}).get(row.source)
            if not isinstance(entry, dict):
                continue
            target = entry.get("target", "")
            row.target, row.origin = (target, LOADED) if target in self.target else ("", "")
            if not row.mapped:
                row.action = entry.get("action") if entry.get("action") in ACTIONS else MERGE
                if row.action == MERGE and not row.merge_into:
                    row.merge_into = next((a for a in self.ancestors(row.source)
                                           if self.row(a) is not None and self.row(a).mapped), "")
            applied += 1
        return applied


def suggest(source, target, weighted=None, *, overrides=None, known=(), target_joints=None,
            merge_hints=None, fixed=(), positions=True, table=None):
    """Map *source* onto *target* (both lists of :class:`Bone`).

    *weighted*      ``{bone: vertex count}``; also makes role claiming prefer weighted
                    bones where several match.
    *overrides*     ``{source: target}`` from the presets (layer 2).
    *known*         source bones that belong to the source game's skeleton: they MERGE
                    when left unmapped, every other unmapped bone is ADDed.
    *target_joints* the target bones the exact / name layers may land on.  None means
                    all of them.  Pass the target game's skeleton (native bones, preset
                    bones) so a reference character's own hair and cloth bones never
                    capture a source bone.  The position layer is narrower still: only
                    the target's body joints (claimed roles and preset overrides, twist
                    bones excluded), so a helper next to the hip cannot become a weapon
                    socket that happens to sit there.
    *fixed*         source bones that keep their name and place whatever the layers say
                    (the scene-origin bone, which the port handles itself).  They are
                    never a merge destination either.
    *merge_hints*   ``{source: [source bone, ...]}``: where an unmapped known bone's
                    weights should go, in order of preference, before falling back to
                    its nearest mapped ancestor (``bone_mapper.preset_merge_hints``).
    """
    weighted = dict(weighted or {})
    target = list(target)
    # A target game's skeleton bone that this reference character lacks is still a
    # valid name to port onto: the port renames, it does not rebuild onto the
    # reference.  It just has no position to match against.
    present = {b.name for b in target}
    target += [Bone(n) for n in sorted(set(target_joints or ()) - present)]
    fixed = set(fixed)
    mapping = PortMapping({b.name: b for b in source}, {b.name: b for b in target},
                          [MappingRow(b.name, int(weighted.get(b.name, 0))) for b in source])
    joints = set(mapping.target) if target_joints is None else set(target_joints) & set(mapping.target)
    taken = set()

    def claim(row, name, origin):
        if row.source in fixed:
            return
        row.target, row.origin = name, origin
        taken.add(name)

    src_roles = skeleton_roles.resolve(source, weighted, table)
    dst_roles = skeleton_roles.resolve(target, None, table)
    fallback_pairs = []
    if src_roles and dst_roles:
        mapping.families = (src_roles.family.name, dst_roles.family.name)
        mapping.trunk = tuple(dst_roles.bones("hips")[:1] + dst_roles.bones("spine")
                              + dst_roles.bones("neck") + dst_roles.bones("head")[:1])
        for bone, joint, direct in skeleton_roles.role_pairs_tagged(src_roles, dst_roles, table):
            row = mapping.row(bone)
            if row is None or row.mapped or joint not in mapping.target:
                continue
            if direct:
                claim(row, joint, ROLE)
            else:
                fallback_pairs.append((row, joint))

    for src, dst in sorted((overrides or {}).items()):
        row = mapping.row(src)
        if row is None or dst not in mapping.target:
            continue
        if row.mapped:
            if row.target != dst:
                mapping.conflicts.append(Conflict(src, row.target, row.origin, dst, PRESET))
            continue
        claim(row, dst, PRESET)

    for row, joint in fallback_pairs:
        if not row.mapped:
            claim(row, joint, FALLBACK)

    for row in mapping.rows:
        if not row.mapped and row.source in joints and row.source not in taken:
            claim(row, row.source, EXACT)

    keys = {}
    for name in joints:
        keys.setdefault(skeleton_roles.normalized_name(name), []).append(name)
    for row in mapping.rows:
        if row.mapped:
            continue
        candidates = [n for n in keys.get(skeleton_roles.normalized_name(row.source), ())
                      if n not in taken]
        if len(candidates) == 1:
            claim(row, candidates[0], NAME)

    if positions:
        body = set(overrides.values()) if overrides else set()
        if dst_roles:
            for key, names in dst_roles.roles.items():
                # The scene origin and the centre of gravity are not body joints:
                # an IK target or an offset null sitting there would land on them.
                if skeleton_roles.split_key(key)[0] not in ("root", "cog"):
                    body.update(names)
        body = {n for n in body if "twist" not in n.lower()}
        _suggest_positions(mapping, taken, claim, body)

    claimed = set()
    if src_roles:
        for names in src_roles.roles.values():
            claimed.update(names)
    known = set(known) | claimed
    hints = merge_hints or {}
    for row in mapping.rows:
        row.known = row.source in known
        if row.mapped or not row.known or row.source in fixed:
            continue
        for into in list(hints.get(row.source, ())) + list(mapping.ancestors(row.source)):
            other = mapping.row(into)
            if other is not None and other.mapped:
                row.merge_into = into
                break
        row.action = MERGE if row.merge_into else ADD
    return mapping


def _suggest_positions(mapping, taken, claim, joints):
    tolerance = POSITION_TOLERANCE * mapping.skeleton_size()
    children = {}
    for bone in mapping.target.values():
        children.setdefault(bone.parent, []).append(bone.name)

    def descendants(name):
        stack, result = list(children.get(name, ())), []
        while stack:
            result.append(stack.pop())
            stack.extend(children.get(result[-1], ()))
        return result

    for row in mapping.rows:
        bone = mapping.source[row.source]
        if row.mapped or bone.head is None:
            continue
        anchor = mapping.mapped_ancestor(row.source)
        pool = [n for n in (descendants(anchor) if anchor else mapping.target)
                if n in joints and n not in taken and mapping.target[n].head is not None]
        if not pool:
            continue
        best = min(pool, key=lambda n: math.dist(bone.head, mapping.target[n].head))
        if math.dist(bone.head, mapping.target[best].head) <= tolerance:
            claim(row, best, POSITION)


def influence_overflow(vertices, mapping, limit, splits=None):
    """How many vertices end up with more than *limit* influences after the port.

    *vertices*  iterable of ``{group name: weight}``, one per vertex.
    *mapping*   ``{source group: target group}``; groups not in it keep their name,
                a None target is a dropped group.
    *splits*    ``{source group: [target, ...]}`` -- a twist bone whose weight is spread
                over several target bones, which adds influences rather than merging.
    Returns ``(vertices over the limit, worst influence count)``.
    """
    splits = splits or {}
    over = worst = 0
    for groups in vertices:
        targets = set()
        for name, weight in groups.items():
            if weight <= 0:
                continue
            if name in splits:
                targets.update(splits[name])
            else:
                dst = mapping.get(name, name)
                if dst is not None:          # None: dropped, weight gone
                    targets.add(dst)
        n = len(targets)
        worst = max(worst, n)
        if n > limit:
            over += 1
    return over, worst


def final_names(plan):
    """``({source group: final group or None}, {source group: [final groups]})`` after
    *plan* (a ``core.mesh_port.PortPlan``): merges followed to their survivor, renames applied, drops None."""
    rename = dict(plan.renames)
    merge = dict(plan.merges)

    def final(name):
        seen = set()
        while name in merge and name not in seen:
            seen.add(name)
            name = merge[name]
        return rename.get(name, name)

    mapping = {name: final(name) for name in set(rename) | set(merge)}
    for name in plan.drops:
        mapping[name] = None
    splits = {src: [final(d) for d, _f in rows] for src, rows in plan.splits}
    return mapping, splits


def port_losses(plan, weight_data, limit, palette_limit=None, mesh_label=""):
    """``[(key, kind, detail)]`` for every lossy step *plan* takes on this model.

    kind ``merge``: several weighted bones end on one bone (detail: sources, target,
    vertices).  ``drop``: a weighted bone removed.  ``influences``: vertices over the
    target's per-vertex limit (detail: count, worst).  ``palette``: more weighted
    bones than the target's .mesh can index (detail: *mesh_label*, count) -- not
    something the port does, but the export will fail on it, so it is listed with
    the rest.  Counted over all the meshes together: the exporter builds one bone
    table per .mesh file from every object in the collection.  *key* identifies a
    step independently of the counts, so the dialog's list and the run's can be
    compared.
    """
    counts, rows, per_mesh = weight_data
    final, splits = final_names(plan)
    out = []
    groups = {}
    split_src = set(splits)
    for name, n in counts.items():
        if n <= 0 or name in split_src:
            continue
        dst = final.get(name, name)
        if dst is None:
            out.append((("drop", (name,), ""), "drop", ((name,), "", n)))
            continue
        groups.setdefault(dst, []).append(name)
    for dst, srcs in sorted(groups.items()):
        if len(srcs) > 1:
            srcs = tuple(sorted(srcs))
            out.append((("merge", srcs, dst), "merge",
                        (srcs, dst, sum(counts[s] for s in srcs))))
    over, worst = influence_overflow(rows, final, limit, splits)
    if over:
        out.append((("influences", limit), "influences", (over, worst)))
    if palette_limit:
        targets = set()
        for used in per_mesh.values():
            for name in used:
                if name in splits:
                    targets.update(splits[name])
                elif final.get(name, name) is not None:
                    targets.add(final.get(name, name))
        if len(targets) > palette_limit:
            # Keyed by the count, not the name: the run works on a copy whose
            # collection is named differently, and the two lists are compared.
            out.append((("palette", len(targets)), "palette", (mesh_label, len(targets))))
    return out


__all__ = ["ACTIONS", "ADD", "Bone", "Conflict", "DROP", "EXACT", "FALLBACK", "LOADED",
           "Loss", "MANUAL", "MERGE", "MappingRow", "NAME", "ORIGINS", "POSITION",
           "PRESET", "PortMapping", "ROLE", "final_names", "influence_overflow",
           "port_losses", "suggest"]
