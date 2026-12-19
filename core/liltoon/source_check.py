"""Read-only dependency check for the combined Unity sources. No Blender API."""

import os
import re
import tarfile
import zlib
from pathlib import Path

from .pipeline import open_resolved_sources, source_root
from .vendor.lil_sources import prefab_materials

# lilToon serializes old slot assignments even with their feature disabled.
# Only consider inputs consumed by the preview or the RE texture converter.
_FEATURES = {
    "_AlphaMaskMode": ("_AlphaMask",),
    "_UseBumpMap": ("_BumpMap",),
    "_UseBump2ndMap": ("_Bump2ndMap", "_Bump2ndScaleMask"),
    "_UseMain2ndTex": ("_Main2ndTex", "_Main2ndBlendMask"),
    "_UseMain3rdTex": ("_Main3rdTex", "_Main3rdBlendMask"),
    "_UseMatCap": ("_MatCapTex", "_MatCapBlendMask"),
    "_UseMatCap2nd": ("_MatCap2ndTex", "_MatCap2ndBlendMask"),
    "_UseShadow": ("_ShadowColorTex", "_Shadow2ndColorTex", "_Shadow3rdColorTex",
                   "_ShadowBorderMask", "_ShadowBlurMask", "_ShadowStrengthMask"),
    "_UseRim": ("_RimColorTex",),
    "_UseRimShade": ("_RimShadeMask",),
    "_UseBacklight": ("_BacklightColorTex",),
    "_UseReflection": ("_ReflectionColorTex", "_SmoothnessTex", "_MetallicGlossMap"),
    "_UseGlitter": ("_GlitterColorTex",),
    "_UseEmission": ("_EmissionMap", "_EmissionBlendMask"),
    "_UseEmission2nd": ("_Emission2ndMap", "_Emission2ndBlendMask"),
}
_SWITCH = {slot: switch for switch, slots in _FEATURES.items() for slot in slots}


def check_sources(paths, selected=()):
    """Return category -> unique GUID -> one example. All paths are absolute.

    Narrow a source to its selected prefabs, but still check newly added
    outfits in other roots before their prefab has been picked.
    """
    src = open_resolved_sources(paths)
    issues = {}
    materials = set()
    selected = {os.path.normcase(p) for p in selected}
    prefabs = src.prefabs()
    known = {os.path.normcase(p) for p in prefabs}

    def add(kind, guid, example):
        if not guid.startswith("0000000000000000"):
            issues.setdefault(kind, {}).setdefault(guid, example)

    def material(guid, origin):
        if guid in src.guids.conflicts:
            add("conflict", guid, origin)
        elif guid not in src.guids:
            add("material", guid, origin)
        else:
            hit = src.guids[guid]
            materials.add(os.path.normcase(hit[0] if isinstance(hit, tuple) else hit))

    for p in selected - known:
        add("unreadable", p, os.path.basename(p))
    for root in dict.fromkeys(src.roots):
        prefix = os.path.normcase(os.path.join(root, ""))
        group = [p for p in prefabs if os.path.normcase(p).startswith(prefix)]
        chosen = [p for p in group if os.path.normcase(p) in selected]
        for p in chosen or group:
            notes = {}
            src.guids.asked.clear()
            for guid in sorted(prefab_materials(p, src.guids, notes)):
                material(guid, os.path.basename(p))
            for guid in src.guids.asked:
                add("conflict", guid, os.path.basename(p))
            if notes:
                add("incomplete", p, os.path.basename(p))
        if not group:
            for model in Path(root).rglob("*"):
                if model.suffix.lower() == ".fbx":
                    for guid in src.model_materials(str(model)).values():
                        material(guid, model.name)

    # With no explicit prefab selection include standalone .mat files as well.
    for p in src.unreadable:
        add("unreadable", p, os.path.basename(p))
    for mat in src.lil + src.other:
        path = os.path.normcase(mat["asset"])
        if selected and path not in materials:
            continue
        for _, slot, guid in src.missing_by_mat.get(path, ()):
            if slot == "_MainTex":
                kind = "main"
            elif slot in _SWITCH and mat["floats"].get(_SWITCH[slot], 1) > 0:
                kind = "aux"
            else:
                continue
            if guid in src.guids.conflicts:
                kind = "conflict"
            add(kind, guid, f"{mat['name']} · {slot}")
    return issues


# Suggestions are optional. Bound the work so an unrelated large sibling
# cannot indefinitely block subsequent checks on the single worker.
_TEXTURES = {".png", ".jpeg", ".jpg", ".psd", ".tga", ".bmp", ".tif", ".tiff",
             ".exr", ".hdr", ".dds", ".webp"}


def _package_matches(path, wanted):
    assets, names = set(), set()
    try:
        with tarfile.open(path, "r|gz") as archive:
            for member in archive:
                guid, _, part = member.name.lstrip("./").partition("/")
                if guid not in wanted or not member.isfile() or not member.size:
                    continue
                if part == "asset":
                    assets.add(guid)
                elif part == "pathname" and member.size <= 4096:
                    name = archive.extractfile(member).read().decode("utf8", "replace")
                    if Path(name).suffix.lower() in wanted[guid]:
                        names.add(guid)
                if len(names) == len(assets) == len(wanted):
                    break
    except (OSError, EOFError, tarfile.TarError, zlib.error):
        return set()
    return assets & names


def _candidate_dir(path, roots, loose):
    if path in roots or path.name.startswith(".") or path.is_symlink():
        return False
    if hasattr(os.path, "isjunction") and os.path.isjunction(path):
        return False
    if path.name.lower() in ("library", "packages", "projectsettings", "temp", "logs"):
        return False
    # Outside Assets the parent can be a general downloads folder.
    return not loose or re.search(r"mat|tex|image|mask|材质|素材|贴图|マテリアル|テクスチャ", path.name, re.I)


def _nearby(paths, wanted):
    roots = {Path(source_root(p)) for p in paths}
    parents = {p.parent for p in roots if p.name.lower() != "assets" and p.parent != p.parent.parent}
    hits = {}
    budget = 20000
    package_bytes = 512 * 1024 * 1024
    for parent in sorted(parents):
        if parent in roots or any(p in roots for p in parent.parents):
            continue
        in_assets = any(p.name.lower() == "assets" for p in (parent, *parent.parents))
        for folder, dirs, files in os.walk(parent):
            here = Path(folder)
            budget -= 1 + len(files)
            if budget < 0:
                break
            dirs[:] = [d for d in dirs if _candidate_dir(here / d, roots, not in_assets and here == parent)]
            for filename in files:
                path = here / filename
                try:
                    if here == parent and path.suffix.lower() == ".unitypackage" and path not in roots:
                        size = path.stat().st_size
                        if size <= package_bytes and not path.is_symlink():
                            package_bytes -= size
                            found = _package_matches(path, wanted)
                            if found:
                                hits[path] = found
                        continue
                    if here == parent and not in_assets:
                        continue
                    if path.suffix.lower() != ".meta" or path.is_symlink():
                        continue
                    asset = path.with_suffix("")
                    ext = asset.suffix.lower()
                    if ext != ".mat" and ext not in _TEXTURES:
                        continue
                    with path.open("rb") as stream:
                        m = re.search(rb"^guid: ([0-9a-f]{32})", stream.read(4096), re.M)
                    if m and ext in wanted.get(m[1].decode(), ()) and asset.is_file():
                        target = parent if here == parent else parent / here.relative_to(parent).parts[0]
                        hits.setdefault(target, set()).add(m[1].decode())
                except OSError:
                    continue
    return {str(p): len(hits[p]) for p in sorted(hits, key=lambda p: (-len(hits[p]), p))}


def check_with_hints(paths, selected=()):
    issues = check_sources(paths, selected)
    wanted = {g: {".mat"} for g in issues.get("material", ())}
    for kind in ("main", "aux"):
        wanted.update({g: _TEXTURES for g in issues.get(kind, ())})
    if wanted:
        matches = _nearby(paths, wanted)
        if matches:
            issues["suggestions"] = matches
    return issues
