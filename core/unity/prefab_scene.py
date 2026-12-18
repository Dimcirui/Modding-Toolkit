"""A prefab as Unity would load it: nested prefabs and model instances resolved,
the outer file's overrides applied.

Only what quick make needs is kept: GameObjects (name, active, parent), renderers
(enabled, blend shape weights) and MonoBehaviours (script and raw text, for the
physics step).  Every object of a model instance knows its FBX node, so a prefab
reference to an FBX bone gives the bone's name.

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

from . import fbx_ids, fbx_tree

MASK = 0x7FFFFFFFFFFFFFFF
MODEL_EXT = (".fbx",)

_DOC = re.compile(r"^--- !u!(\d+) &(-?\d+)( stripped)?[^\n]*\n", re.M)
_REF = re.compile(r"\{fileID: (-?\d+)(?:, guid: ([0-9a-fA-F]{32}))?[^}]*\}")
_MOD = re.compile(r"(?m)^    - target: (\{[^}]*\})\s*\n\s+propertyPath: ([^\n]*)\n\s+value: ?([^\n]*)\n"
                  r"\s+objectReference: (\{[^}]*\})")
_WEIGHT = re.compile(r"m_BlendShapeWeights\.Array\.data\[(\d+)\]$")


class GameObject:
    __slots__ = ("name", "active", "parent", "removed", "fbx", "node", "comps")

    def __init__(self, name="", active=True):
        self.name, self.active = name, active
        self.parent = None
        self.removed = False
        self.fbx = None          # Model of the instance it comes from
        self.node = -1           # node index in that model (-1: the model root)
        self.comps = []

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
    __slots__ = ("kind", "owner", "enabled", "removed", "weights", "script", "text")

    def __init__(self, kind, owner=None):
        self.kind, self.owner = kind, owner
        self.enabled, self.removed = True, False
        self.weights = {}        # blend shape index -> weight (0..100), overrides only
        self.script = None       # MonoBehaviour: (fileID, guid)
        self.text = ""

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

    def __init__(self, asset_path, notes=None):
        self.asset_path = asset_path     # guid -> file path or None
        self.notes = {} if notes is None else notes
        self._trees = {}

    def note(self, msg):
        self.notes[msg] = self.notes.get(msg, 0) + 1

    # ── models ──
    def model(self, path, guid):
        if path not in self._trees:
            meta = ""
            if os.path.isfile(path + ".meta"):
                meta = open(path + ".meta", encoding="utf-8", errors="ignore").read()
            nodes = fbx_tree.read_tree(path)
            self._trees[path] = (nodes, fbx_ids.model_ids(nodes, fbx_ids.preserve_hierarchy(meta)))
        nodes, ids = self._trees[path]
        scope, model = Scope(), Model(path, guid, nodes)
        stem = os.path.splitext(os.path.basename(path))[0]
        renderer = {}                               # node -> its one renderer (SMR or MeshRenderer ID)
        for fid, (k, t) in ids.items():
            o = model.objects.get(k)
            if o is None:
                o = model.objects[k] = GameObject(stem if k < 0 else nodes[k].name)
                o.fbx, o.node = model, k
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
                continue
            c = Component(kind, owner)
            c.enabled = _value(doc, "m_Enabled") != "0"
            if kind.endswith("Renderer"):
                c.weights = _weights(doc)
            elif kind == "MonoBehaviour":
                c.script = _ref(_field(doc, "m_Script"))
                c.text = doc
            if owner is not None:
                owner.comps.append(c)
            scope.comps[ident] = c
        for owner, father in own_tf.values():
            owner.parent = scope.objects.get(father) if father else None
            if owner.parent is None:
                scope.roots.append(owner)
        for r in [r for r in scope.roots if isinstance(r.parent, int)]:
            r.parent = scope.objects.get(r.parent) if r.parent else None
        scope.roots = [r for r in scope.roots if r.parent is None]
        return scope

    def _apply(self, child, doc):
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
            elif c is not None:
                m = _WEIGHT.match(prop)
                if m:
                    try:
                        c.weights[int(m.group(1))] = float(value)
                    except ValueError:
                        pass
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
