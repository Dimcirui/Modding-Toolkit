"""A prefab as Unity would load it: nested prefabs and model instances resolved,
the outer file's overrides applied.

Only what quick make needs is kept: GameObjects (name, active, parent), renderers
(enabled, blend shape weights, the mesh an unpacked prefab points at) and
MonoBehaviours (script and raw text: Modular Avatar, PhysBone).  Every object of a
model instance knows its FBX node, so a prefab reference to an FBX bone gives the
bone's name.

Rules (REE-Modding-Skill ``sources/vrchat/01-data.md`` section 5):

* an object of a source seen from the outer file has the local ID
  ``(PrefabInstance ID ^ source ID) & 0x7FFFFFFFFFFFFFFF``;
* ``m_Modifications`` target source objects by their ID in the source;
* ``m_RemovedComponents`` / ``m_RemovedGameObjects`` drop source objects; objects
  the outer file adds are its own documents, parented to stripped stand-ins;
* a model's objects carry the IDs of ``fbx_ids``.
"""

import os
import re

from . import constraints, fbx_ids, fbx_tree, physbone

MASK = 0x7FFFFFFFFFFFFFFF
MODEL_EXT = (".fbx",)

_DOC = re.compile(r"^--- !u!(\d+) &(-?\d+)( stripped)?[^\n]*\n", re.M)
_REF = re.compile(r"\{fileID: (-?\d+)(?:, guid: ([0-9a-fA-F]{32}))?[^}]*\}")
_MOD = re.compile(r"(?m)^    - target: (\{[^}]*\})\s*\n\s+propertyPath: ([^\n]*)\n\s+value: ?([^\n]*)\n"
                  r"\s+objectReference: (\{[^}]*\})")
_SLOT = re.compile(r"m_Materials\.Array\.data\[(\d+)\]$")
_SLOTS = re.compile(r"(?m)^  m_Materials:[ \t]*(\[[^\n]*\]|(?:\n  -[ \t]+\{[^}]*\})*)")
_WEIGHT = re.compile(r"m_BlendShapeWeights\.Array\.data\[(\d+)\]$")
_BONES = re.compile(r"m_Bones\.Array\.(size|data\[(\d+)\])$")


class GameObject:
    __slots__ = ("name", "active", "parent", "removed", "fbx", "node", "comps", "tf", "order")

    def __init__(self, name="", active=True):
        self.name, self.active = name, active
        self.parent = None
        self.removed = False
        self.fbx = None          # Model of the instance it comes from
        self.order = None
        self.node = -1           # node index in that model (-1: the model root)
        self.comps = []
        self.tf = None           # the prefab's own object: (position, rotation xyzw, scale), Unity local

    def live(self):
        """Active in the hierarchy and not removed."""
        o, seen = self, set()
        while o is not None and id(o) not in seen:
            if o.removed or not o.active:
                return False
            seen.add(id(o))
            o = o.parent
        return True

    def path(self):
        names, o, seen = [], self, set()
        while o is not None and id(o) not in seen:
            names.append(o.name)
            seen.add(id(o))
            o = o.parent
        return "/".join(reversed(names))


class Component:
    __slots__ = ("kind", "owner", "enabled", "removed", "weights", "script", "text", "mesh", "materials",
                 "physics", "refs", "merge", "constraint")

    def __init__(self, kind, owner=None):
        self.kind, self.owner = kind, owner
        self.enabled, self.removed = True, False
        self.materials = {}      # slot -> GUID, empty string for an explicit null
        self.weights = {}        # blend shape index -> weight (0..100), overrides only
        self.script = None       # MonoBehaviour: (fileID, guid)
        self.text = ""
        self.physics = None
        self.constraint = None   # constraints.read fields
        self.refs = {}
        self.merge = None
        self.mesh = (0, "")      # renderer of the prefab's own: m_Mesh (fileID, guid)

    def live(self):
        return self.enabled and not self.removed and self.owner is not None and self.owner.live()


class Model:
    """One instance of an FBX: its tree and its objects."""

    def __init__(self, path, guid, nodes):
        self.path, self.guid, self.nodes = path, guid, nodes
        self.objects = {}        # node index (-1 root) -> GameObject
        self.root = None


class Scope:
    def __init__(self):
        self.objects = {}        # local ID -> GameObject (GameObject and Transform IDs both)
        self.comps = {}          # local ID -> Component
        self.roots = []
        self.models = []


def _ref(text):
    m = _REF.search(text or "")
    return (int(m.group(1)), (m.group(2) or "").lower()) if m else (0, "")


def _field(doc, key):
    m = re.search(r"(?m)^\s+" + key + r":[ \t]*(\{[^}]*\})", doc)
    return m.group(1) if m else ""


def _value(doc, key):
    m = re.search(r"(?m)^  " + key + r":[ \t]*([^\n]*)$", doc)
    return m.group(1).strip() if m else ""


def _xyz(doc, key, default):
    m = re.search(r"(?m)^  " + key + r": \{([^}]*)\}", doc)
    if not m:
        return default
    vals = dict(re.findall(r"(\w+): (-?[0-9.]+(?:[eE][-+]?\d+)?)", m.group(1)))
    try:
        return tuple(float(vals[k]) for k in "xyzw"[:len(default)])
    except KeyError:
        return default


def _weights(doc):
    m = re.search(r"(?m)^  m_BlendShapeWeights:[ \t]*(\[\])?((?:\n  -[ \t]*[-0-9.eE]+)*)", doc)
    if not m:
        return {}
    return {i: float(v) for i, v in enumerate(re.findall(r"-[ \t]*([-0-9.eE]+)", m.group(2)))}


def _blocks(path):
    text = open(path, encoding="utf-8-sig", errors="replace").read()
    if "--- !u!" not in text:
        raise ValueError("not a text prefab (Force Text serialization needed): " + path)
    heads = list(_DOC.finditer(text))
    for j, h in enumerate(heads):
        end = heads[j + 1].start() if j + 1 < len(heads) else len(text)
        body = text[h.end():end]
        yield int(h.group(1)), int(h.group(2)), bool(h.group(3)), body.split(":", 1)[0].strip(), body


class Reader:
    """Reads prefabs against one GUID table (``guid -> path``)."""

    def __init__(self, asset_path, notes=None, *, keep_cloth=False):
        self.asset_path = asset_path     # guid -> file path or None
        self.notes = {} if notes is None else notes
        self.keep_cloth = keep_cloth  # Only retain large coefficient arrays for cloth conversion.
        self._trees = {}

    def note(self, msg):
        self.notes[msg] = self.notes.get(msg, 0) + 1

    # ── models ──
    def _load(self, path):
        if path not in self._trees:
            meta = ""
            if os.path.isfile(path + ".meta"):
                meta = open(path + ".meta", encoding="utf-8", errors="ignore").read()
            nodes = fbx_tree.read_tree(path)
            table = fbx_ids.table_ids(meta, nodes)
            if table:                                # an older model: IDs listed in the .meta
                meshes = {f: nodes[k].name for f, (k, t) in table.items() if t == "Mesh" and k >= 0}
                ids = {f: v for f, v in table.items() if v[1] != "Mesh"}
                if not any(k == -1 for k, _t in ids.values()):
                    ids.update({f: v for f, v in fbx_ids.model_ids(nodes).items() if v[0] == -1})
            else:
                meshes = {fbx_ids.file_id("Mesh", n.name): n.name for n in nodes if n.is_mesh}
                ids = fbx_ids.model_ids(nodes, fbx_ids.preserve_hierarchy(meta))
            self._trees[path] = (nodes, ids, meshes)
        return self._trees[path]

    def mesh_node(self, ref):
        """(FBX path, mesh node name) of an ``m_Mesh`` reference into a model, or None.
        A model's mesh asset is named after its node: ``Type:Mesh-><name>0``."""
        fid, guid = ref
        path = self.asset_path(guid) if fid and guid else None
        if path is None or not path.lower().endswith(MODEL_EXT):
            return None
        try:
            name = self._load(path)[2].get(fid)
        except (OSError, fbx_tree.FbxError) as e:
            self.note(str(e))
            return None
        return (path, name) if name is not None else None

    def model(self, path, guid):
        nodes, ids, _meshes = self._load(path)
        scope, model = Scope(), Model(path, guid, nodes)
        stem = os.path.splitext(os.path.basename(path))[0]
        renderer = {}                               # node -> its one renderer (SMR or MeshRenderer ID)
        for fid, (k, t) in ids.items():
            o = model.objects.get(k)
            if o is None:
                o = model.objects[k] = GameObject(stem if k < 0 else nodes[k].name)
                o.fbx, o.node, o.order = model, k, k
            if t in fbx_ids.NODE_TYPES:
                scope.objects[fid] = o
                continue
            if t.endswith("Renderer"):
                c = renderer.get(k)
                if c is None:
                    c = renderer[k] = Component("Renderer", o)
                    o.comps.append(c)
            else:
                c = Component(t, o)
                o.comps.append(c)
            scope.comps[fid] = c
        for k, o in model.objects.items():
            p = nodes[k].parent if k >= 0 else -2
            if p >= 0:
                o.parent = model.objects.get(p)
            elif p == -1:
                o.parent = model.objects.get(-1)    # None when the single top node is the root
        model.root = model.objects.get(-1) or next(o for o in model.objects.values() if o.parent is None)
        scope.roots = [model.root]
        scope.models = [model]
        return scope

    # ── prefabs ──
    def read(self, path, chain=()):
        if path in chain or len(chain) > 32:
            self.note("prefab loop or nesting too deep")
            return Scope()
        scope = Scope()
        docs = list(_blocks(path))
        insts = {}
        for cls, ident, stripped, kind, doc in docs:
            if kind != "PrefabInstance" or stripped:
                continue
            fid, guid = _ref(_field(doc, "m_SourcePrefab") or _field(doc, "m_ParentPrefab"))
            src = self.asset_path(guid)
            if src is None:
                self.note("nested prefab or model not found")
                continue
            low = src.lower()
            try:
                if low.endswith(".prefab"):
                    child = self.read(src, chain + (path,))
                elif low.endswith(MODEL_EXT):
                    child = self.model(src, guid)
                else:
                    self.note("unsupported source: " + os.path.basename(src))
                    continue
            except (OSError, ValueError, fbx_tree.FbxError) as e:
                self.note(str(e))
                continue
            # A stripped alias and the instance ID may refer to the very same
            # component. Rebase inherited references once before applying
            # overrides, whose references use the enclosing file's IDs.
            for c in dict.fromkeys(child.comps.values()):
                for key, ids in c.refs.items():
                    c.refs[key] = [(ident ^ i) & MASK if i else 0 for i in ids]
            self._apply(child, doc)
            insts[ident] = child
            for k, o in child.objects.items():
                scope.objects.setdefault((ident ^ k) & MASK, o)
            for k, c in child.comps.items():
                scope.comps.setdefault((ident ^ k) & MASK, c)
            scope.models += child.models
            parent = _ref(_field(doc, "m_TransformParent"))[0]
            for r in child.roots:
                r.parent = parent                  # outer transform ID, resolved below
            scope.roots += child.roots
        # stripped stand-ins and the file's own objects
        own_tf = {}
        child_orders = {}
        mesh_filters = {}
        for cls, ident, stripped, kind, doc in docs:
            if kind == "PrefabInstance":
                continue
            if stripped:
                inst = insts.get(_ref(_field(doc, "m_PrefabInstance"))[0])
                src = _ref(_field(doc, "m_CorrespondingSourceObject"))[0]
                if inst is not None:
                    if src in inst.objects:
                        scope.objects[ident] = inst.objects[src]
                    elif src in inst.comps:
                        scope.comps[ident] = inst.comps[src]
            elif kind == "GameObject":
                scope.objects[ident] = GameObject(_value(doc, "m_Name"), _value(doc, "m_IsActive") != "0")
        for cls, ident, stripped, kind, doc in docs:
            if stripped or kind in ("PrefabInstance", "GameObject"):
                continue
            owner = scope.objects.get(_ref(_field(doc, "m_GameObject"))[0])
            if kind in ("Transform", "RectTransform"):
                if owner is not None:
                    scope.objects[ident] = owner
                    own_tf[ident] = (owner, _ref(_field(doc, "m_Father"))[0])
                    child_orders.update({fid: i for i, fid in enumerate(_list_ids(doc, "m_Children"))})
                    owner.tf = (_xyz(doc, "m_LocalPosition", (0.0, 0.0, 0.0)),
                                _xyz(doc, "m_LocalRotation", (0.0, 0.0, 0.0, 1.0)),
                                _xyz(doc, "m_LocalScale", (1.0, 1.0, 1.0)))
                continue
            c = Component(kind, owner)
            c.enabled = _value(doc, "m_Enabled") != "0"
            if kind.endswith("Renderer"):
                slots = _SLOTS.search(doc)
                if slots:
                    c.materials = {i: g.lower() if int(fid) else ""
                                   for i, (fid, g) in enumerate(_REF.findall(slots[1]))}
                c.weights = _weights(doc)
                c.mesh = _ref(_field(doc, "m_Mesh"))
                if kind == "SkinnedMeshRenderer":
                    c.refs["m_RootBone"] = [_ref(_field(doc, "m_RootBone"))[0]]
                    c.refs["m_Bones"] = _list_ids(doc, "m_Bones")
            elif kind == "MeshFilter":
                mesh_filters[owner] = _ref(_field(doc, "m_Mesh"))
            elif kind == "Cloth" and self.keep_cloth:
                c.text = doc
            elif kind == "MonoBehaviour":
                c.script = _ref(_field(doc, "m_Script"))
                c.text = doc
                if "\n  mergeTarget:" in doc:
                    c.merge = {"mergeTarget.referencePath": _ref_path(doc, "mergeTarget") or "",
                               "prefix": _value(doc, "prefix"), "suffix": _value(doc, "suffix")}
                    c.refs["mergeTarget.targetObject"] = [_ref(_field(doc, "targetObject"))[0]]
                if physbone.is_physbone(doc):
                    c.physics = physbone.read_physbone(doc)
                    c.refs["ignoreTransforms"] = _list_ids(doc, "ignoreTransforms")
                    c.refs["colliders"] = physbone.collider_refs(doc)
                elif physbone.is_collider(doc):
                    c.physics = physbone.read_collider(doc)
                if c.physics is not None:
                    c.refs["rootTransform"] = [_ref(_field(doc, "rootTransform"))[0]]
            found = constraints.read(kind, doc)
            if found:
                c.constraint, sources, target = found
                c.refs["constraintSources"], c.refs["constraintTarget"] = sources, [target]
            if owner is not None:
                owner.comps.append(c)
            scope.comps[ident] = c
        for c in scope.comps.values():
            if c.kind == "MeshRenderer" and c.owner in mesh_filters:
                c.mesh = mesh_filters[c.owner]
        for fid, order in child_orders.items():
            if fid in scope.objects:
                scope.objects[fid].order = order
        for owner, father in own_tf.values():
            owner.parent = scope.objects.get(father) if father else None
            if owner.parent is None:
                scope.roots.append(owner)
        for r in [r for r in scope.roots if isinstance(r.parent, int)]:
            r.parent = scope.objects.get(r.parent) if r.parent else None
        scope.roots = [r for r in scope.roots if r.parent is None]
        return scope

    def _apply(self, child, doc):
        sizes = {}
        for target, prop, value, ref in _MOD.findall(doc):
            fid = _ref(target)[0]
            prop = prop.strip().strip('"')
            o, c = child.objects.get(fid), child.comps.get(fid)
            if o is None and c is None:
                continue
            if prop == "m_IsActive" and o is not None:
                o.active = value.strip() != "0"
            elif prop == "m_Name" and o is not None:
                o.name = value.strip()
            elif prop == "m_Enabled" and c is not None:
                c.enabled = value.strip() != "0"
            elif c is not None and c.physics is not None:
                physbone.apply_override(c.physics, c.refs, prop, value.strip(), _ref(ref)[0])
            elif c is not None and c.constraint is not None:
                constraints.apply_override(c.constraint, c.refs, prop, value.strip(), _ref(ref)[0])
            elif prop == "m_RootOrder" and o is not None and value.strip().isdigit():
                o.order = int(value)
            elif o is not None and o.tf is not None:
                # Only prefab-owned transforms have a full base TRS here.
                key, _, axis = prop.partition(".")
                index = {"m_LocalPosition": 0, "m_LocalRotation": 1, "m_LocalScale": 2}.get(key)
                if index is not None and len(axis) == 1 and axis in "xyzw"[:len(o.tf[index])]:
                    tf = list(o.tf)
                    v = list(tf[index])
                    try:
                        v["xyzw".index(axis)] = float(value)
                    except ValueError:
                        continue
                    tf[index] = tuple(v)
                    o.tf = tuple(tf)
            elif c is not None:
                if c.merge is not None and prop in c.merge:
                    c.merge[prop] = value.strip()
                    continue
                if prop in ("m_RootBone", "mergeTarget.targetObject"):
                    c.refs[prop] = [_ref(ref)[0]]
                    continue
                bones = _BONES.fullmatch(prop)
                if bones:
                    try:
                        size = int(bones[2]) + 1 if bones[2] else int(value)
                    except ValueError:
                        continue
                    if 0 <= size <= 65536:
                        seq = c.refs.setdefault("m_Bones", [])
                        seq.extend([0] * (size - len(seq)))
                        if bones[2]:
                            seq[size - 1] = _ref(ref)[0]
                        else:
                            del seq[size:]
                    continue
                slot = _SLOT.fullmatch(prop)
                if slot:
                    file_id, guid = _ref(ref)
                    c.materials[int(slot[1])] = guid if file_id else ""
                elif prop == "m_Materials.Array.size" and value.strip().isdigit():
                    sizes[c] = int(value)
                m = _WEIGHT.match(prop)
                if m:
                    try:
                        c.weights[int(m.group(1))] = float(value)
                    except ValueError:
                        pass
        for c, size in sizes.items():
            c.materials = {i: g for i, g in c.materials.items() if i < size}
        for key in ("m_RemovedComponents", "m_RemovedGameObjects"):
            m = re.search(r"(?m)^    " + key + r":[ \t]*(?:\[\])?((?:\n    -[ \t]*\{[^}]*\})*)", doc)
            for ref in re.findall(r"\{[^}]*\}", m.group(1)) if m else ():
                fid = _ref(ref)[0]
                hit = child.objects.get(fid) or child.comps.get(fid)
                if hit is not None:
                    hit.removed = True


def renderers(scope):
    """Every renderer component reachable in *scope*."""
    seen, out = set(), []
    for c in scope.comps.values():
        if c.kind.endswith("Renderer") and id(c) not in seen:
            seen.add(id(c))
            out.append(c)
    return out


def shown_models(scope):
    """Model instances with at least one renderer live, in file order."""
    out = []
    for m in scope.models:
        if any(c.kind.endswith("Renderer") and c.live() for o in m.objects.values() for c in o.comps):
            out.append(m)
    return out


def all_meshes(scope, reader):
    """``[(FBX path, mesh node name, renderer, shown by default)]`` of every renderer:
    those of model instances and those of the prefab's own objects that point at a
    model mesh.  One entry per mesh; a shown renderer wins over a hidden one."""
    out, at = [], {}
    for c in renderers(scope):
        o = c.owner
        if o is None or c.removed:
            continue
        if o.fbx is not None and o.node >= 0:
            key = (o.fbx.path, o.fbx.nodes[o.node].name)
        else:
            key = reader.mesh_node(c.mesh)
            if key is None:
                continue
        live = c.live()
        if key not in at:
            at[key] = len(out)
            out.append((key[0], key[1], c, live))
        elif live and not out[at[key]][3]:
            out[at[key]] = (key[0], key[1], c, live)
    return out


def material_slots(scope, reader):
    """Yield mesh identity, renderer and (FBX slot, name, override GUID) in Unity order."""
    for path, name, renderer, live in all_meshes(scope, reader):
        owner = renderer.owner
        if owner.fbx is not None and owner.node >= 0:
            node = owner.fbx.nodes[owner.node]
        else:
            node = next((n for n in reader._load(path)[0] if n.is_mesh and n.name == name), None)
        if node is None:
            continue
        order = node.material_order or range(len(node.materials))
        slots = [(i, node.materials[i], renderer.materials.get(j))
                 for j, i in enumerate(order) if i < len(node.materials)]
        yield path, name, live, slots


def live_meshes(scope, reader):
    """``[(FBX path, mesh node name, renderer)]`` of the renderers shown by default."""
    return [(p, n, c) for p, n, c, live in all_meshes(scope, reader) if live]


def _ref_path(text, key):
    m = re.search(r"(?m)^  " + key + r":\s*\n\s+referencePath: ?([^\n]*)$", text)
    return m.group(1).strip() if m else None


def merge_armatures(scope):
    """Modular Avatar Merge Armature components that are on: ``[(GameObject, target path, prefix, suffix)]``.

    Recognized by their fields, not their script GUID."""
    out = []
    for c in dict.fromkeys(scope.comps.values()):
        if c.merge is None or not c.live():
            continue
        target = c.merge["mergeTarget.referencePath"]
        obj = scope.objects.get(c.refs["mergeTarget.targetObject"][0])
        if obj is not None:
            target = obj.fbx.nodes[obj.node].name if obj.fbx and obj.node >= 0 else obj.name
        out.append((c.owner, target, c.merge["prefix"], c.merge["suffix"]))
    return out


def ancestors(go):
    """The object itself and its parents, at most once each."""
    seen = set()
    while go is not None and go not in seen:
        seen.add(go)
        yield go
        go = go.parent


def merge_armature_for(scope, renderers, *, outfit=False):
    """Find one live Merge Armature for the retained meshes of an armature.

    Unpacking a model removes the FBX identity from its GameObjects. Its
    skinned renderers still point at the actual transforms. The bounds root
    can be shared by the whole avatar, so prefer the skin's bone references.
    """
    rules = merge_armatures(scope)
    if not rules:
        return None
    owners = {m[0] for m in rules}

    def referenced(ids):
        matches = set()
        for fid in set(ids):
            for go in ancestors(scope.objects.get(fid)):
                if go in owners:
                    matches.add(go)
                    break
        return matches

    selected = set()
    for c in renderers:
        bones = c.refs.get("m_Bones", ())
        hits = referenced(bones)
        if not hits and c.owner.fbx is not None:
            hits = {o for o in owners if o.fbx is c.owner.fbx}
        if not hits and any(fid in scope.objects for fid in bones):
            # A known skin outside the live merge branches must not borrow
            # an unrelated sibling's rule (e.g. its own component is off).
            continue
        if not hits:
            hits = referenced(c.refs.get("m_RootBone", ()))
        if not hits and c.owner.fbx is None:
            # Old unpacked outfits can lack bone references. Accept siblings
            # inside an outfit, never the avatar root shared by all outfits.
            for parent in ancestors(c.owner):
                if parent in scope.roots and not outfit:
                    break
                hits = {o for o in owners if o.fbx is None and (o is parent or o.parent is parent)}
                if hits:
                    break
        selected.update(hits)
    matches = [m for m in rules if m[0] in selected]
    return matches[0] if len(matches) == 1 else None


def skin_attachment(scope, renderers, primary, parents):
    """An unpacked skin may graft a single joint subtree under its namesake
    in the body, with placement transforms in between. Require the complete
    skin to agree with the secondary FBX hierarchy and an explicit body anchor.
    """
    joints = {}
    for c in renderers:
        ids = c.refs.get("m_Bones")
        if not ids or c.owner.fbx is not None:
            return None
        for fid in ids:
            go = scope.objects.get(fid)
            if go is None or go.fbx is not None or go.name not in parents:
                return None
            if joints.setdefault(go.name, go) is not go:
                return None
    roots = []
    for name, go in joints.items():
        parent = joints.get(parents[name])
        if parent is None:
            roots.append(go)
        elif go.parent is not parent:
            return None
    if len(roots) != 1:
        return None
    root = roots[0]
    anchor = next((o for o in ancestors(root.parent) if o.fbx is not None), None)
    if (anchor and anchor.fbx.path == primary and anchor.node >= 0
            and anchor.fbx.nodes[anchor.node].name == root.name):
        return root.name
    return None


def blendshape_syncs(scope):
    """Modular Avatar Blendshape Sync: ``[(GameObject, [(reference mesh path, shape, local shape)])]``."""
    out = []
    for c in scope.comps.values():
        if c.kind != "MonoBehaviour" or not c.live() or "\n  Bindings:" not in c.text or "ReferenceMesh:" not in c.text:
            continue
        pairs = re.findall(r"ReferenceMesh:\s*\n\s+referencePath: ?([^\n]*)\n"
                           r"(?:[ \t]+targetObject:[^\n]*\n)?\s+Blendshape: ?([^\n]*)\n"
                           r"\s+LocalBlendshape: ?([^\n]*)", c.text)
        if pairs:
            out.append((c.owner, [(a.strip(), b.strip(), (l.strip() or b.strip())) for a, b, l in pairs]))
    return out


def _list_ids(text, key):
    m = re.search(r"(?m)^  " + key + r":[ \t]*(?:\[\])?((?:\n  -[ \t]*\{[^}]*\})*)", text)
    return [_ref(ref)[0] for ref in re.findall(r"\{[^}]*\}", m.group(1))] if m else []


def ignored_objects(scope, c):
    return [scope.objects[i] for i in c.refs["ignoreTransforms"] if i in scope.objects]


def _root(scope, c):
    fid = c.refs["rootTransform"][0]
    return scope.objects.get(fid) if fid else c.owner


def physbones(scope):
    """Enabled PhysBones, each with its root and ignored subtrees."""
    out = []
    for c in dict.fromkeys(scope.comps.values()):
        if "ignoreTransforms" in c.refs and c.live():
            root = _root(scope, c)
            if root is not None:
                out.append((root, ignored_objects(scope, c)))
    return out


def bone_constraints(scope):
    """Working constraints: ``[(target, fields, [source GameObject | None | ""])]``."""
    out = []
    for c in dict.fromkeys(scope.comps.values()):
        f = c.constraint
        if f is None or not c.live() or not f["active"] or f["frozen"]:
            continue
        fid = c.refs["constraintTarget"][0]
        target = scope.objects.get(fid) if fid else c.owner
        if target is not None:
            out.append((target, f, [scope.objects.get(i) if i else "" for i in c.refs["constraintSources"]]))
    return out


def colliders(scope):
    """Active PhysBone collider roots, once per instance."""
    out = []
    for c in dict.fromkeys(scope.comps.values()):
        if c.physics is not None and "shapeType" in c.physics and c.live():
            root = _root(scope, c)
            if root is not None:
                out.append(root)
    return out
