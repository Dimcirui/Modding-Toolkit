"""Read-only dependency check for the combined Unity sources. No Blender API."""

import os
from pathlib import Path

from .pipeline import open_resolved_sources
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
