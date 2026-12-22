"""lilToon materials from Unity sources to v2 mdf2 materials and textures, in Blender.

The steps of REE-lilToon's ``lil_convert.py``, with the parts that leave Python
(subprocesses, ``mdf_clone``, ``png_to_tex``) replaced by the toolkit's own:

1. ``open_sources``: unitypackages are unpacked into a cache (by md5), folders
   used as they are; every .mat is read and the lilToon ones kept (FakeShadow
   is not a material of its own in the game: skipped).
2. ``pair``: renderer slots precede importer remaps and names (Blender's ``.001``
   suffix ignored, then case, then the ASCII slug); a prefab, when given, limits
   the candidates to the materials it uses.
3. ``convert``: the vendored ``lil_base_textures`` / ``lil_mdf_params`` write the
   PNGs and the mdf2 edits (``mdf_actions.json``); the PNGs become .tex through
   ``write_slot_tex``; each material is built from the bundled v2 preset
   (``assets/liltoon/<game>.json``) by RE Mesh Editor and the edits are applied
   to its properties, bindings and flags.

Texture names are the RE material names (``_UseSC`` dropped), as the generator's.
"""

import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import threading
from pathlib import Path

from .vendor import install_image
from .vendor.lil_sources import BASE, LINEAR, SRGB, find_mats, prefab_materials, read_mat, shader_names, unpack
from .vendor.lil_sources import _read_prefab
from .vendor.unity_mat_merge import conflict_lines, guid_map

_ADDON_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

#: toolkit game code -> converter game, base-map table, bundled preset, power-of-two sides
GAMES = {
    "MHWS": dict(conv="wilds", base="wilds", preset="mhws.json", pow2=False),
    "RE4": dict(conv="re4v2", base="re4v2", preset="re4.json", pow2=True),
}

# flag bits lil_convert sets (mdf2 flag word 0)
_TWO_SIDE = 0x1
_BASE_ALPHA_TEST = 0x2
_ALPHA_TEST = 0x04000000


class LilToonError(Exception):
    """A problem the user has to fix (shown as the operator's error)."""


#: Release page of the author's shader packs, all games on the one page.
PACK_URL = "https://ifdian.net/album/03f13586fa5711f18ea252540083324c/11246bccdfe211f1ae6d5254001e7c00"


def supported(game_code):
    return game_code in GAMES


def preset_path(game_code):
    return os.path.join(_ADDON_ROOT, "assets", "liltoon", GAMES[game_code]["preset"])


def cache_root():
    return os.path.join(tempfile.gettempdir(), "mtk_liltoon")


# ── 1. sources ──────────────────────────────────────────────────────────────

def _md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


_unpack_lock = threading.Lock()


def _unpacked(pkg):
    """Folder holding *pkg* unpacked; unpacks once per package content."""
    dest = os.path.join(cache_root(), _md5(pkg))
    done = os.path.join(dest, ".done")
    with _unpack_lock:
        if os.path.isfile(done):
            return dest
        shutil.rmtree(dest, ignore_errors=True)
        unpack(Path(pkg), Path(dest))
        with open(done, "w", encoding="utf-8") as f:
            f.write(pkg)
    return dest


class Sources:
    """The Unity sources of one conversion: roots, GUID table and the .mat files read."""

    def __init__(self, roots):
        self.roots = roots
        self.guids = guid_map(roots)
        # A leftover .meta is not an asset. Do not let it satisfy a dependency.
        orphaned = {g for g, hit in self.guids.items()
                    if not os.path.exists(hit[0] if isinstance(hit, tuple) else hit)}
        for guid in orphaned:
            del self.guids[guid]
        # guid_map keeps the first identical copy. Its file may be gone
        # while a later package still supplies the same GUID.
        for root in roots[1:]:
            if not orphaned:
                break
            candidates = guid_map([root])
            for guid in orphaned.intersection(candidates):
                hit = candidates[guid]
                if os.path.isfile(hit[0] if isinstance(hit, tuple) else hit):
                    self.guids[guid] = hit
                    orphaned.remove(guid)
        shaders = shader_names(roots)
        self.missing = []
        self.missing_by_mat = {}
        self.unreadable = []
        self._model_materials = {}
        self.lil, self.other, self.fake_shadow = [], [], []
        for p in find_mats(roots):
            try:
                missing = []
                m = read_mat(p, self.guids, shaders, missing)
            except (OSError, ValueError, UnicodeError):
                self.unreadable.append(str(p))
                continue
            if missing:
                self.missing.extend(missing)
                self.missing_by_mat[os.path.normcase(str(p))] = missing
            shader = m["shader"] or ""
            if "FakeShadow" in shader:
                self.fake_shadow.append(m)
            elif "lilToon" in shader:
                self.lil.append(m)
            else:
                self.other.append(m)

    def prefab_assets(self, prefab):
        """Paths (normcased) of the .mat files *prefab* uses, and the notes of reading it."""
        notes = {}
        self.guids.asked.clear()
        found = prefab_materials(prefab, self.guids, notes)
        if self.guids.asked:
            raise LilToonError("\n".join(conflict_lines(self.guids, self.guids.asked)))
        paths = set()
        for g in found:
            hit = self.guids.get(g)
            if hit is not None:
                paths.add(os.path.normcase(hit[0] if isinstance(hit, tuple) else hit))
        return paths, notes

    def renderer_remaps(self, prefabs):
        """Recover overrides for older imports without per-material provenance."""
        from ..unity import prefab_scene

        def asset(guid):
            hit = self.guids.get(guid)
            return hit[0] if isinstance(hit, tuple) else hit

        reader = prefab_scene.Reader(asset)
        result = {}
        for prefab in prefabs:
            try:
                scene = reader.read(str(prefab))
            except (OSError, ValueError):
                continue
            for _, _, live, slots in prefab_scene.material_slots(scene, reader):
                if not live:
                    continue
                for _, name, guid in slots:
                    if guid and (guid in self.guids.conflicts or (asset(guid) or "").lower().endswith(".mat")):
                        result.setdefault(name, set()).add(guid)
        return result

    def model_materials(self, path):
        """Importer remaps of this FBX only, before any renderer overrides."""
        if path not in self._model_materials:
            try:
                text = Path(str(path) + ".meta").read_text(encoding="utf-8", errors="ignore")
            except OSError:
                text = ""
            self._model_materials[path] = {n.strip(): g for n, g in _REMAP.findall(text)}
        return self._model_materials[path]

    def model_remaps(self, prefabs=()):
        """``{FBX material name: {.mat path}}`` from the models' importer remaps
        (``externalObjects`` in the .fbx.meta): which .mat Unity draws an FBX material
        with, whatever the two are called.  The models *prefabs* instance, else every
        model in the sources."""
        if prefabs:
            models = set()
            for p in prefabs:
                scope = _read_prefab(Path(p), self.guids, {})
                models |= {str(m) for _hub, m in scope.models}
        else:
            models = {os.path.join(d, f) for r in self.roots for d, _, fs in os.walk(r)
                      for f in fs if f.lower().endswith(".fbx")}
        out = {}
        for model in models:
            for name, g in self.model_materials(model).items():
                hit = self.guids.get(g)
                if hit is not None:
                    path = hit[0] if isinstance(hit, tuple) else hit
                    out.setdefault(name.strip(), set()).add(os.path.normcase(path))
        self.guids.asked.clear()             # a clash here only matters if a pair uses it
        return out

    def prefabs(self):
        return sorted(os.path.join(d, f) for r in self.roots for d, _, fs in os.walk(r)
                      for f in fs if f.endswith(".prefab"))


def open_sources(paths):
    return open_resolved_sources([os.path.abspath(bpy_path(p)) for p in paths])


def source_root(path):
    """Keep loose folders intact, but exclude Unity's generated project files."""
    assets = os.path.join(path, "Assets")
    if os.path.isdir(assets) and (os.path.isdir(os.path.join(path, "ProjectSettings"))
                                  or os.path.isfile(os.path.join(path, "Packages", "manifest.json"))):
        return assets
    return path


def open_resolved_sources(paths):
    """Absolute paths only. Safe for the panel worker, which must never access bpy."""
    roots = []
    for p in paths:
        if os.path.isfile(p) and p.lower().endswith(".unitypackage"):
            root = _unpacked(p)
        elif os.path.isdir(p):
            root = source_root(os.path.normpath(p))
        else:
            raise LilToonError("not a unitypackage or folder: " + p)
        if os.path.normcase(root) not in map(os.path.normcase, roots):
            roots.append(root)
    if not roots:
        raise LilToonError("no Unity source given")
    # Adding a parent as a suggestion also covers the original subfolder.
    selected = set(map(Path, roots))
    return Sources([r for r in roots if selected.isdisjoint(Path(r).parents)])


def bpy_path(p):
    try:
        import bpy
        return bpy.path.abspath(p)
    except ImportError:
        return p


# ── 2. pairing ──────────────────────────────────────────────────────────────

_SUFFIX = re.compile(r"\.\d{3,}$")
#: one material entry of a ModelImporter's ``externalObjects``
_REMAP = re.compile(r"type: UnityEngine:Material\s+assembly: [^\n]*\s+name: ([^\n]*)\s+"
                    r"second: \{fileID: 2100000, guid: ([0-9a-f]{32})")


def _slug(name):
    return re.sub(r"[^A-Za-z0-9_]+", "_", name).strip("_").lower()


SLOT_GUID = "mtk_unity_material_guid"


def slot_guids(materials):
    return {m.name: m[SLOT_GUID] for m in materials if m.get(SLOT_GUID)}


def pair(blender_names, sources, prefab=None, bindings=None):
    """``{blender material: .mat dict}`` plus a report.  *prefab*: a path or a list of
    paths (the avatar and its outfits); their materials are the candidates.

    report keys: ``unmatched`` (no lilToon .mat of that name), ``ambiguous``
    (several, name -> paths), ``not_liltoon`` (a .mat of that name exists but
    uses another shader), ``prefab_notes``."""
    blender_names = list(blender_names)
    bindings = bindings or {}
    pool = sources.lil
    report = dict(unmatched=[], ambiguous={}, not_liltoon=[], prefab_notes={})
    prefabs = [prefab] if isinstance(prefab, str) else [p for p in (prefab or ()) if p]
    if prefabs:
        scope = set()
        for p in prefabs:
            got, notes = sources.prefab_assets(p)
            scope |= got
            report["prefab_notes"].update(notes)
        pool = [m for m in pool if os.path.normcase(m["asset"]) in scope]
    other_names = {m["name"].casefold() for m in sources.other + sources.fake_shadow}
    overrides = sources.renderer_remaps(prefabs) if prefabs and any(
        name not in bindings for name in blender_names) else {}
    remaps = sources.model_remaps(prefabs)
    by_path = {os.path.normcase(m["asset"]): m for m in sources.lil}
    others = {os.path.normcase(m["asset"]) for m in sources.other + sources.fake_shadow}
    out = {}
    for bl in blender_names:
        base = bl if bl in remaps or bl in overrides else _SUFFIX.sub("", bl)
        # An imported slot is authoritative even for a hidden mesh manually selected.
        # Legacy imports can only use unambiguous FBX-name -> renderer mappings.
        ids = {bindings[bl]} if bl in bindings else overrides.get(base, set())
        if ids:
            clashes = ids & sources.guids.conflicts.keys()
            if clashes:
                raise LilToonError("\n".join(conflict_lines(sources.guids, clashes)))
            paths = set()
            for guid in ids:
                hit = sources.guids.get(guid)
                if hit:
                    paths.add(os.path.normcase(hit[0] if isinstance(hit, tuple) else hit))
            if len(ids) > 1:
                report["ambiguous"][bl] = sorted(paths)
            elif not paths:
                report["unmatched"].append(bl)
            else:
                path = next(iter(paths))
                if path in by_path:
                    out[bl] = by_path[path]
                elif path in others:
                    report["not_liltoon"].append(bl)
                else:
                    report["unmatched"].append(bl)
            continue
        # No renderer override: use the FBX importer's remap.
        mapped = remaps.get(base) or next((v for k, v in remaps.items() if k.casefold() == base.casefold()), None)
        if mapped and len(mapped) == 1:
            path = next(iter(mapped))
            if path in by_path:
                out[bl] = by_path[path]
                continue
            if path in others:
                report["not_liltoon"].append(bl)
                continue
        hits = [m for m in pool if m["name"] == bl]
        if not hits:
            hits = [m for m in pool if m["name"] == base]
        if not hits:
            hits = [m for m in pool if m["name"].casefold() == base.casefold()]
        if not hits:
            hits = [m for m in pool if _slug(m["name"]) == _slug(base)]
        paths = sorted({os.path.normcase(m["asset"]) for m in hits})
        if len(paths) == 1:
            out[bl] = hits[0]
        elif paths:
            report["ambiguous"][bl] = paths
        elif base.casefold() in other_names:
            report["not_liltoon"].append(bl)
        else:
            report["unmatched"].append(bl)
    return out, report


def check_references(sources, pairs):
    """Texture references of the paired materials: raises on a GUID whose files differ
    between the sources; returns the ones that resolved nowhere as (mat file, property)."""
    files = {os.path.normcase(m["asset"]) for m in pairs.values()}
    hits = [hit for p in files for hit in sources.missing_by_mat.get(p, ())]
    clashes = {x[2] for x in hits if x[2] in sources.guids.conflicts}
    if clashes:
        raise LilToonError("\n".join(conflict_lines(sources.guids, clashes)))
    return sorted({(x[0], x[1]) for x in hits})


# ── 3. conversion ───────────────────────────────────────────────────────────

def _run(main, argv):
    try:
        main(argv)
    except SystemExit as e:
        if e.code not in (None, 0):
            raise LilToonError(str(e.code)) from None


def _suffix_of(stem, names):
    owner = max((n for n in names if stem.startswith(n)), key=len, default="")
    return stem[len(owner):]


def _pow2_copy(png, dest_dir):
    """RE4: sides that are not powers of two go to the nearest one (lil_convert's pow2_copy)."""
    from .pil_shim import Image
    img = Image.open(png)
    size = tuple(1 << max(3, round(math.log2(v))) for v in img.size)
    if size == img.size:
        return png
    os.makedirs(dest_dir, exist_ok=True)
    out = os.path.join(dest_dir, os.path.basename(png))
    img.resize(size, Image.LANCZOS).save(out)
    return out


def _set_property(obj, name, values):
    item = next((p for p in obj.re_mdf_material.propertyList_items if p.prop_name == name), None)
    if item is None:
        raise LilToonError(f"the preset has no property {name}")
    dt = item.data_type
    if dt in ("VEC4", "COLOR"):
        if len(values) != 4:
            raise LilToonError(f"{name}: 4 values expected, got {len(values)}")
        setattr(item, "float_vector_value" if dt == "VEC4" else "color_value", tuple(values))
    elif dt == "VEC3":
        item.float_vector3_value = tuple(values)
    elif dt == "VEC2":
        item.float_vector2_value = tuple(values)
    elif dt == "BOOL":
        item.bool_value = bool(values[0])
    else:
        if len(values) != 1:
            raise LilToonError(f"{name}: 1 value expected, got {len(values)}")
        item.float_value = float(values[0])


def _set_binding(obj, slot, path):
    b = next((b for b in obj.re_mdf_material.textureBindingList_items if b.textureType == slot), None)
    if b is None:
        raise LilToonError(f"the preset has no texture slot {slot}")
    b.path = path


def convert(game_code, pairs, re_names, mdf_col, natives_root, base_path, *, tex_version,
            use_art_prefix, read_preset, image_to_dds, dds_to_tex, write_slot_tex, log=print):
    """Generate the mdf2 materials of *pairs* (``{blender material: .mat dict}``) into
    *mdf_col* and write their textures under *natives_root*.

    *re_names* maps each Blender material to its RE material name. Returns a dict:
    ``materials`` (RE names made), ``textures`` (files written), ``not_converted``
    (texture name -> lilToon features the template lacks)."""
    import bpy
    from .pil_shim import set_loader, bpy_loader
    from .vendor import lil_base_textures, lil_mdf_params

    g = GAMES[game_code]
    install_image()
    set_loader(bpy_loader)

    base = base_path.strip("/\\").replace("\\", "/")
    prefix = (f"Art/{base}/" if use_art_prefix else f"{base}/")
    order = sorted(pairs)
    tex_names = {bl: re_names[bl].removesuffix("_UseSC") for bl in order}
    if len(set(tex_names.values())) != len(order):
        raise LilToonError("two materials share one texture name: " + ", ".join(sorted(tex_names.values())))

    picked = []
    for bl in order:
        m = json.loads(json.dumps(pairs[bl]))
        m["name"] = tex_names[bl]
        picked.append(m)
    names = [m["name"] for m in picked]

    tmp = tempfile.mkdtemp(prefix="mtk_liltoon_")
    try:
        mats_json = os.path.join(tmp, "materials.json")
        with open(mats_json, "w", encoding="utf-8") as f:
            json.dump({"renderers": [dict(path="all", enabled=True, activeInHierarchy=True, materials=names)],
                       "materials": picked}, f, ensure_ascii=False)
        png = os.path.join(tmp, "png")
        base_game = "re4" if g["base"] == "re4v2" else g["base"]
        _run(lil_base_textures.main, [mats_json, "/", png, "--game", base_game])
        _run(lil_mdf_params.main, [mats_json, "/", png, "--tex-prefix", prefix, "--game", g["conv"],
                                   "--index", *[f"{n}={i}" for i, n in enumerate(names)]])
        with open(os.path.join(png, "mdf_actions.json"), encoding="utf-8") as f:
            actions = json.load(f)
        with open(os.path.join(png, "lil_mdf_params.json"), encoding="utf-8") as f:
            params = json.load(f)

        base_map = BASE[g["base"]]
        # materials on the same _MainTex share one ALBD (it is _MainTex.rgb with A = 1)
        first, albd = {}, {}
        for m in picked:
            src = (m["textures"].get("_MainTex") or {}).get("asset")
            albd[m["name"]] = first.setdefault(os.path.normcase(src), m["name"]) if src else m["name"]

        used = {p.rsplit("/", 1)[-1][:-4] for x in actions for p in [x.get("path", "")] if p.startswith(prefix)}
        used |= {n + s for n in names for s in base_map.values() if s != "_ALBD"} | {v + "_ALBD" for v in albd.values()}
        written = []
        for fn in sorted(os.listdir(png)):
            stem, ext = os.path.splitext(fn)
            if ext != ".png" or stem not in used:
                continue
            suffix = _suffix_of(stem, names)
            srgb = any(suffix.startswith(s) for s in SRGB) and not any(suffix.startswith(s) for s in LINEAR)
            src = os.path.join(png, fn)
            if g["pow2"]:
                src = _pow2_copy(src, os.path.join(tmp, "pow2"))
            parts = prefix.strip("/").split("/")
            disk = os.path.join(natives_root, "natives", "STM", *parts, f"{stem}.tex.{tex_version}")
            # QUALITY mips (each level box-averaged from the source): lilToon art is full of
            # thin high-contrast lines (hair strands, outlines) that Fast's recursive CUBIC
            # leaves 20-30% too sharp by mip 3-4, and they shimmer at a distance in game
            write_slot_tex(src, disk, tmp, dds_fmt="BC7_UNORM_SRGB" if srgb else "BC7_UNORM",
                           generate_mipmaps=True, mip_quality='QUALITY', image_to_dds=image_to_dds,
                           dds_to_tex=lambda p, o: dds_to_tex(p, tex_version, o))
            written.append(disk)

        preset = preset_path(game_code)
        made = []
        for i, bl in enumerate(order):
            re_name, name = re_names[bl], names[i]
            obj = read_preset(preset, mdf_col)
            if obj is None:
                raise LilToonError("RE Mesh Editor could not read " + preset)
            obj.re_mdf_material.materialName = re_name
            for old in [o for o in mdf_col.all_objects
                        if o is not obj and o.get("~TYPE") == "RE_MDF_MATERIAL"
                        and o.re_mdf_material.materialName == re_name]:
                bpy.data.objects.remove(old)
            for x in (x for x in actions if x["material_index"] == i):
                act = x["action"]
                if act == "set_master":
                    obj.re_mdf_material.mmtrPath = x["path"]
                elif act == "set_property":
                    _set_property(obj, x["name"], x["values"])
                elif act == "set_slot":
                    _set_binding(obj, x["name"], x["path"])
                else:
                    raise LilToonError("unexpected converter action " + act)
            for slot, suffix in base_map.items():
                _set_binding(obj, slot, prefix + (albd[name] if suffix == "_ALBD" else name) + suffix + ".tex")
            m = picked[i]
            flags = obj.re_mdf_material.flags
            transparent = "Transparent" in (m["shader"] or "") or m["renderQueue"] > 2450
            if transparent:
                if g["conv"] == "wilds":
                    flags.flagIntValue |= _BASE_ALPHA_TEST | _ALPHA_TEST
                    _set_property(obj, "UseTempDither", [1.0])
                    _set_property(obj, "AlphaTest_Ref", [0.1])
                else:
                    flags.flagIntValue |= _BASE_ALPHA_TEST
            if m["floats"].get("_Cull", 2) == 0:
                flags.flagIntValue |= _TWO_SIDE
            made.append(re_name)
            log(f"[lilToon] {bl} -> {re_name} ({os.path.basename(m['asset'])})")
        return dict(materials=made, textures=written,
                    not_converted={n: params.get(n, {}).get("not_converted", []) for n in names})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
