"""Blender materials that look like the Unity ones, right after the import.

The FBX carries material names but not the Unity materials, so the imported
meshes come in untextured.  Each Blender material gets the main texture, main
colour and alpha mode of the .mat quick make will pair it with (the same
``liltoon.pipeline.pair`` the material step uses, so what shows here is what
gets converted), or of the one non-lilToon .mat of that name.

That is enough to see a missing texture, a wrong pairing or a cutout gone
opaque before anything is generated, and it is what the game's own presets
read for the materials that are not lilToon (image straight into Base Color,
so the generator copies it instead of baking).
"""

import os
import re

import bpy

KEY = "mtk_unity_mat"
_WHITE = 0.995


def _find_other(name, sources):
    hits = {os.path.normcase(m["asset"]): m for m in sources.other if m["name"].casefold() == name.casefold()}
    return next(iter(hits.values())) if len(hits) == 1 else None


def _alpha_mode(mat_dict):
    """'OPAQUE', 'CLIP' or 'BLEND' from the lilToon mode, else the render queue."""
    f = mat_dict.get("floats", {})
    if "_TransparentMode" in f:
        mode = int(f["_TransparentMode"])
        return 'OPAQUE' if mode == 0 else 'CLIP' if mode == 1 else 'BLEND'
    q = mat_dict.get("renderQueue") or 2000
    return 'BLEND' if q >= 3000 else 'CLIP' if q >= 2450 else 'OPAQUE'


def _load(path):
    try:
        return bpy.data.images.load(path, check_existing=True)
    except RuntimeError:
        return None


def build(mat, mat_dict):
    """Rebuild *mat*'s nodes from the Unity material; returns False when it has no main texture."""
    tex = mat_dict.get("textures", {}).get("_MainTex") or {}
    path = tex.get("asset")
    img = _load(path) if path and os.path.isfile(path) else None
    color = list(mat_dict.get("colors", {}).get("_Color", (1.0, 1.0, 1.0, 1.0)))[:4]
    color += [1.0] * (4 - len(color))
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (400, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (100, 0)
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    bsdf.inputs["Roughness"].default_value = 0.8
    mode = _alpha_mode(mat_dict)
    if img is None:
        bsdf.inputs["Base Color"].default_value = color
        mat[KEY] = mat_dict.get("asset", "")
        return False
    node = nt.nodes.new("ShaderNodeTexImage")
    node.image = img
    node.location = (-500, 0)
    scale, offset = tex.get("scale", [1, 1]), tex.get("offset", [0, 0])
    if list(scale) != [1, 1] or list(offset) != [0, 0]:
        uv = nt.nodes.new("ShaderNodeTexCoord")
        uv.location = (-900, 0)
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.location = (-720, 0)
        mp.inputs["Location"].default_value = (offset[0], offset[1], 0.0)
        mp.inputs["Scale"].default_value = (scale[0], scale[1], 1.0)
        nt.links.new(uv.outputs["UV"], mp.inputs["Vector"])
        nt.links.new(mp.outputs[0], node.inputs["Vector"])
    if all(c >= _WHITE for c in color[:3]):
        nt.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
    else:                                            # tinted: Unity multiplies the texture by it
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = 'RGBA'
        mix.blend_type = 'MULTIPLY'
        mix.location = (-200, 100)
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(node.outputs["Color"], mix.inputs["A"])
        mix.inputs["B"].default_value = color
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    cutoff = float(mat_dict.get("floats", {}).get("_Cutoff", 0.5))
    if mode != 'OPAQUE':
        nt.links.new(node.outputs["Alpha"], bsdf.inputs["Alpha"])
        if hasattr(mat, "surface_render_method"):            # 4.2+
            mat.surface_render_method = 'BLENDED' if mode == 'BLEND' else 'DITHERED'
            if mode == 'CLIP':
                cmp = nt.nodes.new("ShaderNodeMath")
                cmp.operation = 'GREATER_THAN'
                cmp.location = (-200, -200)
                cmp.inputs[1].default_value = cutoff
                nt.links.new(node.outputs["Alpha"], cmp.inputs[0])
                nt.links.new(cmp.outputs[0], bsdf.inputs["Alpha"])
        elif hasattr(mat, "blend_method"):
            mat.blend_method = mode
            if mode == 'CLIP' and hasattr(mat, "alpha_threshold"):
                mat.alpha_threshold = cutoff
    elif hasattr(mat, "surface_render_method"):
        mat.surface_render_method = 'DITHERED'
    mat[KEY] = mat_dict.get("asset", "")
    return True


def _variant_name(mat, used):
    """Two renderer variants must not export to one RE name (.001 is stripped)."""
    base = re.sub(r"\.\d+$", "", mat.name)
    if base in used:
        stem = base.encode("utf8")[:46].decode("utf8", "ignore")
        number = 1
        while f"{stem}_slot{number}" in used or bpy.data.materials.get(f"{stem}_slot{number}"):
            number += 1
        base = mat.name = f"{stem}_slot{number}"
    used.add(base)


def bind_slots(objects, wanted, sources):
    """Keep renderer overrides on the materials through mesh joining and splitting.

    A shared FBX material may be overridden differently on two meshes. Split
    only those users, before building any nodes. Ignore unused FBX slots.
    """
    from ..liltoon.pipeline import SLOT_GUID, _SUFFIX
    variants = {}
    slotless = []
    used_names = set()
    for (path, node), ob in objects.items():
        renderer = wanted[path][node]
        if not ob.material_slots:
            if ob.data.polygons and renderer.materials.get(0):
                slotless.append((ob, renderer.materials[0]))
            continue
        # Only used material indices become Unity submeshes, in first-face order.
        order = dict.fromkeys(face.material_index for face in ob.data.polygons)
        remaps = sources.model_materials(path)
        for index, slot_index in enumerate(order):
            if slot_index >= len(ob.material_slots):
                continue
            slot = ob.material_slots[slot_index]
            mat = slot.material
            if mat is None:
                continue
            guid = renderer.materials.get(index)
            hit = sources.guids.get(guid) if guid else None
            if hit and not (hit[1] if isinstance(hit, tuple) else hit).lower().endswith(".mat"):
                guid = None  # embedded FBX material
            if not guid:
                guid = remaps.get(mat.name) or remaps.get(_SUFFIX.sub("", mat.name))
            users = variants.setdefault(mat, {})
            if guid not in users:
                target = mat.copy() if users else mat
                if guid or users:
                    _variant_name(target, used_names)
                if guid:
                    target[SLOT_GUID] = guid
                elif SLOT_GUID in target:
                    del target[SLOT_GUID]
                users[guid] = target
            if users[guid] != mat:
                slot.material = users[guid]
    # A mesh exported without a material has one Unity submesh. Its
    # renderer can still supply a .mat. Prefer an existing variant even if
    # the slotless mesh came first in FBX order.
    by_guid = {guid: mat for variants_by_guid in variants.values()
               for guid, mat in variants_by_guid.items() if guid}
    for ob, guid in slotless:
        if guid not in by_guid:
            hit = sources.guids.get(guid)
            path = hit[1] if isinstance(hit, tuple) else hit
            if not path or not path.lower().endswith(".mat"):
                continue
            mat = bpy.data.materials.new(os.path.splitext(os.path.basename(path))[0])
            _variant_name(mat, used_names)
            mat[SLOT_GUID] = guid
            by_guid[guid] = mat
        ob.data.materials.append(by_guid[guid])


def _restore_images(mat, sources, cache):
    """An embedded FBX material may still reference the author's old folder."""
    if not mat.node_tree:
        return
    for node in mat.node_tree.nodes:
        image = node.image if node.type == 'TEX_IMAGE' else None
        if not image or image.source != 'FILE' or image.packed_file or not image.filepath:
            continue
        if image.size[0] or os.path.isfile(bpy.path.abspath(image.filepath)):
            continue
        name = image.filepath.replace("\\", "/").rsplit("/", 1)[-1].casefold()
        if name not in cache:
            paths = {}
            for hit in sources.guids.values():
                path, label = hit if isinstance(hit, tuple) else (hit, hit)
                if os.path.basename(label).casefold() == name and os.path.isfile(path):
                    paths[os.path.normcase(path)] = path
            conflicts = getattr(sources.guids, "conflicts", {})
            ambiguous = any(name in p.casefold() for group in conflicts.values() for p in group)
            cache[name] = _load(next(iter(paths.values()))) if len(paths) == 1 and not ambiguous else None
        restored = cache[name]
        if restored and restored.size[0]:
            node.image = restored


def apply(objects, sources, prefabs):
    """Preview materials on *objects*' materials.  Returns {made, untextured, unpaired}."""
    from ..liltoon.pipeline import pair, slot_guids, _SUFFIX
    mats = []
    for ob in objects:
        for slot in getattr(ob, "material_slots", ()):
            if slot.material is not None and slot.material not in mats:
                mats.append(slot.material)
    rep = dict(made=0, untextured=[], unpaired=[])
    if not mats:
        return rep
    bindings = slot_guids(mats)
    pairs, report = pair([m.name for m in mats], sources, list(prefabs), bindings)
    recovered = {}
    for m in mats:
        d = pairs.get(m.name)
        if d is None and m.name in bindings:
            hit = sources.guids.get(bindings[m.name])
            path = hit[0] if isinstance(hit, tuple) else hit
            d = next((v for v in sources.other if v["asset"] == path), None)
        elif d is None and (m.name in report["not_liltoon"] or m.name in report["unmatched"]):
            d = _find_other(_SUFFIX.sub("", m.name), sources)
        if d is None:
            if m.name not in bindings and m.name in report["unmatched"]:
                _restore_images(m, sources, recovered)
            rep["unpaired"].append(m.name)
            continue
        if build(m, d):
            rep["made"] += 1
        else:
            rep["untextured"].append(m.name)
    return rep
