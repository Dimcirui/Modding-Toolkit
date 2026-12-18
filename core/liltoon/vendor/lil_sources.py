"""lilToon sources without Unity: unitypackage unpacking, shader identification, .mat reading and the materials a
prefab uses. Shared by lil_convert.py and by hosts that import it (Modding Toolkit in Blender), so nothing here needs
SKILL_TOOLS, PIL or subprocess.
"""
import os
import re
import sys
import tarfile
from pathlib import Path

try:   # vendored as a package (Modding Toolkit)
    from .unity_mat_merge import parse_mat
except ImportError:
    from unity_mat_merge import parse_mat

SRGB = ("_ALBD", "_MATCAP", "_EMI", "_MAIN2ND", "_MAIN3RD", "_SHADOW1", "_SHADOW2", "_SHADOW3", "_GLITTER", "_REFL")
LINEAR = ("_NRRO", "_ATOS", "_NRMR", "_ATOC", "_ACOT", "_LILMASK", "_BUMP2")
QUEUES = {"Background": 1000, "Geometry": 2000, "AlphaTest": 2450, "Transparent": 3000, "Overlay": 4000}
LILTOON_SHADERS = {   # guid -> (name, queue) of lilToon's shaders (stable across versions; from lilToon 1.7.3)
    "85d6126cae43b6847aff4b13f4adb8ec": ("Hidden/lilToonCutout", 2450),
    "3b4aa19949601f046a20ca8bdaee929f": ("Hidden/lilToonCutoutOutline", 2450),
    "55706696b2bdb5d4d8541b89e17085c8": ("Hidden/lilToonFur", 3000),
    "544c75f56e9af8048b29a6ace5f52091": ("Hidden/lilToonFurCutout", 2450),
    "54bc8b41278802d4a81b27fe402994e2": ("Hidden/lilToonFurTwoPass", 3000),
    "a8d94439709469942bc7dcc9156ba110": ("Hidden/lilToonGem", 2900),
    "381af8ba8e1740a41b9768ccfb0416c2": ("Hidden/lilToonLite", 2000),
    "b957dce3d03ff5445ac989f8de643c7f": ("Hidden/lilToonLiteCutout", 2450),
    "8cf5267d397b04846856f6d3d9561da0": ("Hidden/lilToonLiteCutoutOutline", 2450),
    "34c2907eba944ed45a43970e0c11bcfd": ("Hidden/lilToonLiteOnePassTransparent", 2460),
    "701268c07d37f5441b25b2cb99fae4b3": ("Hidden/lilToonLiteOnePassTransparentOutline", 2460),
    "583a88005abb81a4ebbce757b4851a0d": ("Hidden/lilToonLiteOutline", 2000),
    "0e3ece1bd59542743bccadb21f68318e": ("Hidden/lilToonLiteTransparent", 2460),
    "1c12a37046f07ac4486881deaf0187ea": ("Hidden/lilToonLiteTransparentOutline", 2460),
    "82226adb1a0b8c4418f574cfdcf523da": ("Hidden/lilToonLiteTwoPassTransparent", 2460),
    "62df797f407281640a224388953448cc": ("Hidden/lilToonLiteTwoPassTransparentOutline", 2460),
    "1e50f1bc4d1b0e34cbf16b82589f6407": ("Hidden/lilToonMultiFur", 3000),
    "69f861c14129e724096c0955f8079012": ("Hidden/lilToonMultiGem", 2900),
    "51b2dee0ab07bd84d8147601ff89e511": ("Hidden/lilToonMultiOutline", 2900),
    "d7af54cdd86902d41b8c240e06b93009": ("Hidden/lilToonMultiRefraction", 2900),
    "b269573b9937b8340b3e9e191a3ba5a8": ("Hidden/lilToonOnePassTransparent", 2460),
    "7171688840c632447b22ec14e2bdef7e": ("Hidden/lilToonOnePassTransparentOutline", 2460),
    "efa77a80ca0344749b4f19fdd5891cbe": ("Hidden/lilToonOutline", 2000),
    "dce3f3e248acc7b4daeda00daf616b4d": ("Hidden/lilToonRefraction", 2900),
    "3fb94a39b2685ee4d9817dcaf6542d99": ("Hidden/lilToonRefractionBlur", 2900),
    "3eef4aee6ba0de047b0d40409ea2891c": ("Hidden/lilToonTessellation", 2000),
    "bbfffd5515b843c41a85067191cbf687": ("Hidden/lilToonTessellationCutout", 2450),
    "5ba517885727277409feada18effa4a6": ("Hidden/lilToonTessellationCutoutOutline", 2450),
    "90f83c35b0769a748abba5d0880f36d5": ("Hidden/lilToonTessellationOnePassTransparent", 2460),
    "67ed0252d63362a4ab23707a720508b7": ("Hidden/lilToonTessellationOnePassTransparentOutline", 2460),
    "c6d605ee23b18fc46903f38c67db701f": ("Hidden/lilToonTessellationOutline", 2000),
    "afa1a194f5a2fd243bda3a17bca1b36e": ("Hidden/lilToonTessellationTransparent", 2460),
    "9b0c2630b12933248922527d4507cfa9": ("Hidden/lilToonTessellationTransparentOutline", 2460),
    "7e398ea50f9b70045b1774e05b46a39f": ("Hidden/lilToonTessellationTwoPassTransparent", 2460),
    "7e61dbad981ad4f43a03722155db1c6a": ("Hidden/lilToonTessellationTwoPassTransparentOutline", 2460),
    "165365ab7100a044ca85fc8c33548a62": ("Hidden/lilToonTransparent", 2460),
    "3c79b10c7e0b2784aaa4c2f8dd17d55e": ("Hidden/lilToonTransparentOutline", 2460),
    "6a77405f7dfdc1447af58854c7f43f39": ("Hidden/lilToonTwoPassTransparent", 2460),
    "9cf054060007d784394b8b0bb703e441": ("Hidden/lilToonTwoPassTransparentOutline", 2460),
    "00795bf598b44dc4e9bd363348e77085": ("_lil/[Optional] lilToonFakeShadow", 2505),
    "7ec9f85eb7ee04943adfe19c2ba5901f": ("_lil/[Optional] lilToonFurOnlyCutout", 2450),
    "33aad051c4a3a844a8f9330addb86a97": ("_lil/[Optional] lilToonFurOnlyTransparent", 3000),
    "f8d9dfac6dbfaaf4c9c3aaf4bd8c955f": ("_lil/[Optional] lilToonFurOnlyTwoPass", 3000),
    "d28e4b78ba8368e49a44f86c0291df58": ("_lil/[Optional] lilToonLiteOverlay", 2460),
    "dc9ded9f9d6f16c4e92cbb8f4269ae31": ("_lil/[Optional] lilToonLiteOverlayOnePass", 2460),
    "fba17785d6b2c594ab6c0303c834da65": ("_lil/[Optional] lilToonOutlineOnly", 2000),
    "3b3957e6c393b114bab6f835b4ed8f5d": ("_lil/[Optional] lilToonOutlineOnlyCutout", 2450),
    "0c762f24b85918a49812fc5690619178": ("_lil/[Optional] lilToonOutlineOnlyTransparent", 2460),
    "94274b8ef5d3af842b9427384cba3a8f": ("_lil/[Optional] lilToonOverlay", 2460),
    "33e950d038b8dfd4f824f3985c2abfb7": ("_lil/[Optional] lilToonOverlayOnePass", 2460),
    "9294844b15dca184d914a632279b24e1": ("_lil/lilToonMulti", 2000),
    "df12117ecd77c31469c224178886498e": ("lilToon", 2000),
}
BASE = {   # base maps per game: texture slot -> file suffix
    "wilds": {"BaseDielectricMap": "_ALBD", "NormalRoughnessOcclusionMap": "_NRRO", "AlphaTranslucentOcclusionSSSMap": "_ATOS"},
    "re4": {"BaseDielectricMap": "_ALBD", "NormalRoughnessMap": "_NRMR", "AlphaTranslucentOcclusionCavityMap": "_ATOC"},
    "re4v2": {"BaseDielectricMap": "_ALBD", "NormalRoughnessMap": "_NRMR", "AlphaTranslucentOcclusionCavityMap": "_ATOC"},
    "re9": {"BaseDielectricMap": "_ALBD", "NormalRoughnessMap": "_NRMR", "AlphaCavityOcclusionTranslucentMap": "_ACOT"},
}


def unpack(pkg, dest):
    """unitypackage = tar.gz of <guid>/{pathname, asset, asset.meta}; writes Assets/... with the .meta next to it."""
    entries = {}
    with tarfile.open(pkg, "r:gz") as t:
        for m in t:
            if not m.isfile():
                continue
            guid, _, part = m.name.lstrip("./").partition("/")
            if part in ("pathname", "asset", "asset.meta"):
                entries.setdefault(guid, {})[part] = t.extractfile(m).read()
    dest.mkdir(parents=True, exist_ok=True)
    n = 0
    for guid, e in entries.items():
        if "pathname" not in e or "asset" not in e:
            continue
        rel = e["pathname"].decode("utf-8").splitlines()[0].strip().replace("\\", "/")
        parts = rel.split("/")
        if rel.startswith("/") or ":" in rel or any(p in ("", ".", "..") for p in parts):
            print("skipped unsafe path", rel, file=sys.stderr)
            continue
        p = dest.joinpath(*parts)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(e["asset"])
        Path(str(p) + ".meta").write_bytes(e.get("asset.meta") or f"guid: {guid}\n".encode())
        n += 1
    return n


def shader_names(roots):
    """guid -> (shader name, render queue) for every .shader under the sources (lilToon's own package)."""
    out = {}
    for root in roots:
        for d, _, files in os.walk(root):
            for f in files:
                if f.endswith(".shader.meta"):
                    g = re.search(r"^guid: ([0-9a-f]{32})", open(os.path.join(d, f), encoding="utf-8", errors="ignore").read(), re.M)
                    src = open(os.path.join(d, f[:-5]), encoding="utf-8", errors="ignore").read()
                    s = re.search(r'Shader\s+"([^"]+)"', src[:2000])
                    q = re.search(r'"Queue"\s*=\s*"(\w+)([+-]\d+)?"', src)
                    if g and s:
                        base = QUEUES.get(q[1], 2000) if q else 2000
                        out[g[1]] = (s[1], base + int(q[2] or 0) if q else base)
    return out


def find_mats(roots):
    mats = []
    for root in roots:
        for d, _, files in os.walk(root):
            mats += [Path(d) / f for f in files if f.endswith(".mat")]
    return mats


# ── prefabs ─────────────────────────────────────────────────────────────────────────────────────────────────────
# Nested prefabs and Prefab Variants with their material overrides, read from text (Force Text) prefabs. The structure
# follows MHW Model Editor 0.19.0 MatCap, unity_mrl3/engine/prefab_io.py (GPL-3).
#  - a PrefabInstance names its source in m_SourcePrefab (m_ParentPrefab in old files); sources are read recursively;
#  - an object of the source has the local ID (instance fileID ^ source fileID) & 0x7FFFFFFFFFFFFFFF in the outer file,
#    which is how stripped objects and modifications find it;
#  - modifications override m_Materials.Array.data[i] / .size per renderer; m_Removed* drop objects, m_Added* attach
#    objects of the outer file under the source's.
# The importer remaps (externalObjects) of a model instance count as candidates for its default slots.

_DOC = re.compile(r"(?m)^--- !u!(\d+) &(-?\d+)( stripped)?[ \t]*$")
_REF = re.compile(r"\{[^{}]*\}")
_FID = re.compile(r"\bfileID:\s*(-?\d+)")
_GUID = re.compile(r"\bguid:\s*([0-9a-fA-F]{32})\b")
_SLOTS = re.compile(r"(?m)^  m_Materials:[ \t]*(\[[^\n]*\]|(?:\n  -[ \t]+\{[^}]*\})*)")
_MODS = re.compile(r"(?m)^    - target:\s*(\{[^}]*\})\s+propertyPath:[ \t]*([^\n]*)\n[ \t]*value:[ \t]*([^\n]*)\n"
                   r"[ \t]*objectReference:\s*(\{[^}]*\})")
_SLOT = re.compile(r"m_Materials\.Array\.data\[(\d+)\]$")
_MAT_META = re.compile(r"fileID: 2100000, guid: ([0-9a-f]{32})")
MODEL_EXT = (".fbx", ".obj", ".blend", ".dae", ".gltf", ".glb")
_KEEP = ("Transform", "RectTransform", "PrefabInstance", "GameObject", "MeshFilter")


def _fid(text):
    m = _FID.search(text)
    return int(m[1]) if m else 0


def _guid(text):
    m = _GUID.search(text)
    return m[1].lower() if m else ""


def _field(doc, key):
    m = re.search(r"(?m)^ +" + key + r":[ \t]*(\{[^}]*\})", doc)
    return m[1] if m else ""


def _removed(doc, key):
    m = re.search(r"(?m)^    " + key + r":[ \t]*(?:\[\])?((?:\n    -[ \t]*\{[^}]*\})*)", doc)
    return [_fid(x) for x in _REF.findall(m[1])] if m else []


def _material(ref):
    return _guid(ref) or None if _fid(ref) else None


def _asset(guids, g):
    """(file on disk, name whose extension tells the type) of an asset GUID, or (None, '')."""
    hit = guids.get(g)
    if hit is None:
        return None, ""
    return (hit[0], hit[1]) if isinstance(hit, tuple) else (hit, hit)


class _Node:
    __slots__ = ("owner", "parent", "removed", "slots")

    def __init__(self):
        self.owner = self.parent = None
        self.removed = False
        self.slots = {}

    def live(self):
        n, seen = self, set()
        while n is not None and n not in seen:
            if n.removed:
                return False
            seen.add(n)
            n = n.owner or n.parent
        return True


class _Scope:
    def __init__(self):
        self.refs, self.renderers, self.hub, self.models = {}, set(), _Node(), []

    def node(self, i):
        if i and i not in self.refs:
            self.refs[i] = _Node()
            self.refs[i].parent = self.hub
        return self.refs.get(i)

    def renderer(self, i):
        n = self.node(i)
        if n is not None:
            self.renderers.add(n)
        return n

    def attach(self, inst, doc):
        # objects the outer file adds under the source's (variant prefabs point them at a stripped Transform)
        for key in ("m_AddedGameObjects", "m_AddedComponents"):
            part = re.search(r"(?ms)^    " + key + r":\s*\n(.*?)(?=^    [A-Za-z_]|^  [A-Za-z_]|\Z)", doc)
            if not part:
                continue
            for entry in re.split(r"(?m)^    - targetCorrespondingSourceObject:", part[1])[1:]:
                src, to = _REF.search(entry), _fid(_field(entry, "addedObject"))
                if not src or not to:
                    continue
                parent, obj = inst.node(_fid(src[0])), self.refs.get(to)
                if parent is None or obj is None:
                    continue
                if key == "m_AddedComponents" and obj in self.renderers:
                    if obj.owner is None or obj.owner.parent is self.hub:
                        obj.owner = parent
                elif key == "m_AddedGameObjects":
                    node = obj.owner or obj
                    if node is not parent and node.parent in (None, self.hub):
                        node.parent = parent


def _blocks(path, notes):
    text = open(path, encoding="utf-8-sig", errors="replace").read()
    if "--- !u!" not in text:
        notes["not a text prefab (Force Text serialization needed): " + str(path)] = 1
        return []
    heads, out = list(_DOC.finditer(text)), []
    for j, h in enumerate(heads):
        start = h.end() + 1
        end = heads[j + 1].start() if j + 1 < len(heads) else len(text)
        kind = text[start:text.find(":", start, min(start + 90, end))]
        if h[3] or kind.endswith("Renderer") or kind in _KEEP:
            out.append((int(h[2]), kind, bool(h[3]), text[start:end]))
    return out


def _read_prefab(path, guids, notes, chain=()):
    if path in chain or len(chain) >= 36:
        notes["prefab loop or nesting too deep"] = notes.get("prefab loop or nesting too deep", 0) + 1
        return _Scope()
    scope, instances, roots = _Scope(), {}, []
    docs = _blocks(path, notes)
    for ident, kind, stripped, doc in docs:
        if kind != "PrefabInstance" or stripped:
            continue
        child = _Scope()
        src_path, src_name = _asset(guids, _guid(_field(doc, "m_SourcePrefab") or _field(doc, "m_ParentPrefab")))
        if src_path is None:
            notes["nested prefab or model not found"] = notes.get("nested prefab or model not found", 0) + 1
        elif src_name.lower().endswith(".prefab"):
            child = _read_prefab(Path(src_path), guids, notes, chain + (path,))
        elif src_name.lower().endswith(MODEL_EXT):
            child.models.append((child.hub, src_path))
        # each instance owns its own copy of the source's renderer slots
        updates, sizes = {}, {}
        for target, prop, value, ref in _MODS.findall(doc):
            prop = prop.strip().strip('"')
            i = _fid(target)
            if not prop.startswith("m_Materials.Array.") or not i:
                continue
            m = _SLOT.fullmatch(prop)
            if m:
                updates.setdefault(i, {})[int(m[1])] = _material(ref)
            elif prop == "m_Materials.Array.size" and value.strip().isdigit():
                sizes[i] = int(value)
        for i in updates.keys() | sizes.keys():
            n = child.renderer(i)
            n.slots.update(updates.get(i, {}))
            if i in sizes:
                n.slots = {k: v for k, v in n.slots.items() if k < sizes[i]}
        for key in ("m_RemovedComponents", "m_RemovedGameObjects"):
            for i in _removed(doc, key):
                if i:
                    child.node(i).removed = True
        instances[ident] = child
        scope.renderers |= child.renderers
        scope.models += child.models
        for k, n in child.refs.items():
            if k:
                scope.refs.setdefault((ident ^ k) & 0x7FFFFFFFFFFFFFFF, n)
        roots.append((child, _fid(_field(doc, "m_TransformParent")), doc))
    for ident, kind, stripped, doc in docs:
        if kind == "PrefabInstance":
            continue
        if stripped:
            inst = instances.get(_fid(_field(doc, "m_PrefabInstance")))
            src = _fid(_field(doc, "m_CorrespondingSourceObject"))
            if inst is not None and src:
                scope.refs[ident] = inst.node(src)
        else:
            n = _Node()
            n.parent = scope.hub
            scope.refs[ident] = n
    for ident, kind, stripped, doc in docs:
        if stripped or kind == "PrefabInstance":
            continue
        n = scope.node(ident)
        if kind in ("Transform", "RectTransform"):
            go, parent = scope.node(_fid(_field(doc, "m_GameObject"))), scope.node(_fid(_field(doc, "m_Father")))
            n.owner = go
            if go is not None:
                go.parent = parent or scope.hub
        elif kind.endswith("Renderer"):
            n.owner = scope.node(_fid(_field(doc, "m_GameObject")))
            scope.renderers.add(n)
            m = _SLOTS.search(doc)
            if m:
                n.slots = {k: _material(x) for k, x in enumerate(_REF.findall(m[1]))}
    for child, parent, doc in roots:
        child.hub.parent = scope.node(parent) or scope.hub
        scope.attach(child, doc)
    return scope


def prefab_materials(prefab, guids, notes=None):
    """Material GUIDs a prefab uses: the slots of its live renderers after every nested prefab, variant override and
    removal, plus the importer remaps of the live model instances. *notes* (a dict) collects what could not be read."""
    notes = {} if notes is None else notes
    scope = _read_prefab(Path(prefab), guids, notes)
    found = set()
    for n in scope.renderers:
        if n.live():
            found |= {g for g in n.slots.values() if g and not g.startswith("0000000000000000")}
    for hub, model in scope.models:
        meta = str(model) + ".meta"
        if hub.live() and os.path.isfile(meta):
            found |= set(_MAT_META.findall(open(meta, encoding="utf-8", errors="ignore").read()))
    return found


def read_mat(path, guids, shaders, missing):
    text = open(path, encoding="utf-8", errors="ignore").read()
    m = parse_mat(str(path), guids, missing)
    g = re.search(r"m_Shader: \{fileID: \d+, guid: ([0-9a-f]{32})", text)
    name = re.search(r"^  m_Name: (.*)$", text, re.M)
    rq = re.search(r"m_CustomRenderQueue: (-?\d+)", text)
    shader, queue = shaders.get(g[1]) or LILTOON_SHADERS.get(g[1], (None, None)) if g else (None, None)
    mode = m["floats"].get("_TransparentMode", 0)
    if shader is None and "_lilToonVersion" in m["floats"]:
        # unknown lilToon variant: blending (_DstBlend not Zero) means transparent
        mode = 2 if m["floats"].get("_DstBlend", 0) != 0 else mode
        shader = "lilToon(" + ("Transparent" if mode >= 2 else "Cutout" if mode == 1 else "Opaque") + ")"
    if rq and int(rq[1]) >= 0:
        queue = int(rq[1])
    elif queue is None:
        queue = 3000 if "Transparent" in (shader or "") else 2450 if mode == 1 else 2000
    m.update(name=name[1].strip() if name else path.stem, asset=str(path), shader=shader, renderQueue=queue)
    return m
