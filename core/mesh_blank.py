"""Tell a blank .mesh (a part a mod hides) from a real one before importing it.

A character mod for an RE Engine game ships every part the character has, and most
of them are blanks: a file that keeps the part's slot but draws nothing.  Importing
them all gives dozens of empty armatures and collections, so the batch importers
classify each mesh from its header first and leave the blanks unticked.

Measured on 295 mesh files (the shipped blanks of every game, plus RE4, RE9,
Onimusha and DMC5 mods), 243 blanks and 52 real meshes:

- Header bounding box, largest side under 1 mm: every blank, no real mesh.  Most
  blanks are one degenerate triangle; the rest are one degenerate face per
  material (RE4 ``cha002_01``: 114 indices over 37 materials).  Their boxes are
  all zero.
- It has to be the *largest* side: the smallest real mesh, DMC5 ``wp01_009_03``,
  is a 27-vertex line 1.8 m long and about 0.1 mm across.
- "At most one triangle" (<= 4 vertices, <= 6 indices) catches 221 of the 243 and
  no real mesh; it stands in when the box cannot be read.
- Neither bone count nor file size works: blanks carry 57 to 761 bones and range
  from 496 B to 180 KB.

A file byte-identical to a blank this addon ships is a blank whatever its header
says; that check needs no reader at all.

The header is read with RE Mesh Editor's own classes (``modules/mesh/file_re_mesh``
in whichever build is enabled), header only -- the file header, then the main mesh
header at ``meshGroupOffset`` with its LOD 0 groups.  The layouts differ per
version, so this borrows the reader rather than copying it.  Without a reader, or
on a file it cannot read, the answer is UNKNOWN, which the importers treat as real:
a blank imported by mistake costs a collection, a real mesh left out costs a part.
"""

import hashlib
import importlib
import math
import os

BLANK = "BLANK"
REAL = "REAL"
UNKNOWN = "UNKNOWN"

#: Largest bounding-box side, in metres, below which a mesh draws nothing visible.
BLANK_EXTENT = 0.001
#: "One triangle": at most this many vertices / indices over LOD 0.
TRIANGLE_VERTS = 4
TRIANGLE_INDICES = 6


def classify_facts(facts):
    """BLANK / REAL / UNKNOWN from header facts: a dict with ``extent`` (largest
    bounding-box side, or None when unreadable), ``verts`` and ``indices`` (LOD 0
    totals, or None)."""
    if facts is None:
        return UNKNOWN
    extent = facts.get("extent")
    if extent is not None and math.isfinite(extent):
        return BLANK if extent < BLANK_EXTENT else REAL
    verts, indices = facts.get("verts"), facts.get("indices")
    if verts is None or indices is None:
        return UNKNOWN
    if verts <= TRIANGLE_VERTS and indices <= TRIANGLE_INDICES:
        return BLANK
    return REAL


def file_md5(path, chunk=1 << 20):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def _addon_dir():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


_blank_md5_cache = {}


def shipped_blank_md5s(blank_dir):
    """md5 of every .mesh file under ``assets/blank_files/<blank_dir>``."""
    if blank_dir in _blank_md5_cache:
        return _blank_md5_cache[blank_dir]
    out = set()
    root = os.path.join(_addon_dir(), "assets", "blank_files", blank_dir)
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if ".mesh" in name.lower():
                try:
                    out.add(file_md5(os.path.join(dirpath, name)))
                except OSError:
                    pass
    _blank_md5_cache[blank_dir] = out
    return out


# ── RE Mesh Editor's header reader ─────────────────────────────────────────

_MESH_MODULE = "modules.mesh.file_re_mesh"


def _reader_module():
    """RE Mesh Editor's ``file_re_mesh`` from an enabled build, or None."""
    try:
        import bpy
        enabled = list(bpy.context.preferences.addons.keys())
    except Exception:
        enabled = []
    for pkg in enabled:
        try:
            mod = importlib.import_module(f"{pkg}.{_MESH_MODULE}")
        except Exception:
            continue
        if all(hasattr(mod, n) for n in ("FileHeader", "MainMeshHeader",
                                          "meshFileVersionToNewVersionDict")):
            return mod
    return None


def _file_version(path):
    try:
        return int(os.path.splitext(path)[1].lstrip("."))
    except ValueError:
        return None


def read_header_facts(path, module=None):
    """``{"extent", "verts", "indices"}`` from *path*'s header, or None."""
    mod = module or _reader_module()
    file_version = _file_version(path)
    if mod is None or file_version is None:
        return None
    table = getattr(mod, "meshFileVersionToNewVersionDict", None)
    if table is None:
        return None
    version = table.get(file_version)
    if version is None:
        nearest = getattr(mod, "getNearestRemapVersion", None)
        if nearest is None:
            return None
        version = nearest(file_version)
    try:
        with open(path, "rb") as f:
            header = mod.FileHeader()
            header.read(f, version)
            if not header.meshGroupOffset:
                return None
            f.seek(header.meshGroupOffset)
            main = mod.MainMeshHeader()
            main.read(f, version, 0)
    except Exception:
        return None
    facts = {"extent": None, "verts": None, "indices": None}
    try:
        lo, hi = main.bbox.min, main.bbox.max
        facts["extent"] = max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z)
    except Exception:
        pass
    try:
        groups = main.lodGroupList[0].meshGroupList if main.lodGroupList else []
        facts["verts"] = sum(g.vertexCount for g in groups)
        facts["indices"] = sum(g.faceCount for g in groups)
    except Exception:
        pass
    return facts


def mark_blank_parts(items, part_key, blank_dir):
    """Untick every file of a part whose mesh is a blank, and flag it ``is_blank``.

    *items*: the scan's import items (``filepath``, ``filetype``, ``enabled``,
    ``is_blank``); *part_key*: item -> the part it belongs to.  The part's other
    files go too: with no mesh there is no armature for a chain to land on, and a
    blank part's material is a blank's.  Returns the number of blank parts."""
    by_part = {}
    for it in items:
        by_part.setdefault(part_key(it), []).append(it)
    md5s = shipped_blank_md5s(blank_dir)
    module = _reader_module()
    n = 0
    for part_items in by_part.values():
        mesh = next((it for it in part_items if it.filetype == "mesh"), None)
        if mesh is None or classify_file(mesh.filepath, md5s, module=module) != BLANK:
            continue
        for it in part_items:
            it.is_blank = True
            it.enabled = False
        n += 1
    return n


def classify_file(path, blank_md5s=(), md5=None, module=None):
    """BLANK / REAL / UNKNOWN for the mesh at *path*.  *blank_md5s*: md5 of the
    blanks this addon ships for the game; *md5*: the file's, when already known."""
    if blank_md5s:
        if md5 is None:
            try:
                md5 = file_md5(path)
            except OSError:
                return UNKNOWN
        if md5 in blank_md5s:
            return BLANK
    return classify_facts(read_header_facts(path, module))
