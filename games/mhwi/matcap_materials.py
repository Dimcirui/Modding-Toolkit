"""MHWI quick make: lilToon materials as Anforthy's dual MatCap mrl3 materials.

The conversion is ``core/liltoon/matcap.py``; here are pairing, textures on disk and
the MRL3 collection.  The mod needs his shader package installed (SHADER_URL).
"""

import hashlib
import os
import shutil
import tempfile

import bpy

from ...core.liltoon import matcap
from ...core.liltoon import pipeline as lp
from . import matcap_editor

SHADER_URL = "https://github.com/Anforthy/MHWI-MatCap-Runtime/releases/latest"

SUFFIX = {"AlbedoMap": "_BML", "NormalMap": "_NM", "DetailNormalMap": "_DNM", "RMTMap": "_RMT",
          "EmissiveMap": "_EMI", "MatCapMap": "_CAP", "MatCap2ndMap": "_CAP2",
          "MatCapMainMaskMap": "_MSK", "MatCap2ndMaskMap": "_MSK2"}
_VECTORS = ("fMainCapControl", "fSecondCapControl", "fMainCapTint", "fSecondCapTint",
            "fMainMaskST", "fSecondMaskST", "fMainCapST", "fSecondCapST")


def bindings(mesh_cols):
    """Return Blender materials and their inferred roles across all parts."""
    mats, owners = {}, {}
    for col in mesh_cols:
        for ob in col.all_objects:
            if ob.type != 'MESH':
                continue
            for slot in ob.material_slots:
                m = slot.material
                if m is not None:
                    mats[m.name] = m
                    # The converted object may already be Group_0_Sub_N__White.
                    node = matcap.mesh_role(ob)
                    owners.setdefault(m.name, set()).add(node or ob.name)
    return mats, {k: matcap.guess_kind(k, names) for k, names in owners.items()}


def signature(ws, cols, dest, texture_base, pairs=None, previous=None):
    """Track the local source inputs, not the artist's editable MRL3 values."""
    import json
    from ...core.liltoon.ops import source_paths
    from ...core.mdf_generator_base import re_name_map
    mats, roles = bindings(cols)
    roles.update({r.name: r.kind for r in ws.matcap_materials if r.name in mats})
    files = set()
    if pairs is not None:
        for mat in pairs.values():
            files.add(str(mat["asset"]))
            files.update(str(tex["asset"]) for tex in mat["textures"].values() if tex and tex.get("asset"))
    elif previous:
        files.update(previous["files"])
    paths = [bpy.path.abspath(p) for p in source_paths(ws)]
    prefabs = [bpy.path.abspath(p) for p in [ws.liltoon_prefab, *(o.path for o in ws.unity_outfits)] if p.strip()]

    def stamp(path):
        try:
            st = os.stat(path)
        except OSError:
            return None
        # Directory mtime changes when the output folder is first created.
        if os.path.isdir(path):
            return "folder"
        return [st.st_size, st.st_mtime_ns]

    deps = {p: [stamp(p), stamp(p + ".meta")] for p in files}
    return json.dumps(dict(schema=2, dest=dest, base=texture_base, kinds=roles,
                           names=re_name_map(set(mats)), guids=lp.slot_guids(mats.values()),
                           sources=[(p, stamp(p)) for p in paths + prefabs], files=deps),
                      ensure_ascii=False, sort_keys=True)


def material_names(col):
    return [o.mhw_mrl3_material.materialName for o in col.all_objects
            if o.get("~TYPE") == "MHW_MRL3_MATERIAL"]


def paired(mesh_cols, sources, prefabs):
    """({blender material: .mat}, {blender material: game name}, report, Sources)."""
    from ...core.mdf_generator_base import re_name_map
    mats, _ = bindings(mesh_cols)
    src = lp.open_sources(sources)
    pairs, rep = lp.pair(list(mats), src, [bpy.path.abspath(p) for p in prefabs if p.strip()],
                         lp.slot_guids(mats.values()))
    return pairs, re_name_map(set(mats)), rep, src


class _Images:
    """Source images of one material: several maps read the same file."""

    def __init__(self):
        self.cache = {}

    def __call__(self, path):
        from ...core.liltoon.pil_shim import bpy_loader
        if path not in self.cache:
            self.cache[path] = bpy_loader(path)[0]
        return self.cache[path]


class _Writer:
    """Writes each different image once; materials sharing a map share its file."""

    def __init__(self, natives_root, base_path, temp_dir):
        from ...core.mdf_generator_base import _import_mhwi_tex_convert, _import_tex_utils
        self.image_to_dds = _import_tex_utils()[0]
        self.dds_to_tex = _import_mhwi_tex_convert()
        if self.dds_to_tex is None:
            raise lp.LilToonError("MHW Model Editor")
        self.parts = [p for p in base_path.replace("/", "\\").split("\\") if p]
        self.folder = os.path.join(natives_root, "nativePC", *self.parts)
        self.temp, self.done, self.files = temp_dir, {}, []

    def __call__(self, name, image, srgb):
        from ...core.slot_resolver import write_slot_tex
        from ...core.tga_file import write_tga_rgba8
        key = image.shape, srgb, hashlib.md5(image.tobytes()).digest()
        if key not in self.done:
            tga = os.path.join(self.temp, name + ".tga")
            write_tga_rgba8(tga, image[::-1] / 255.0)
            path = os.path.join(self.folder, name + ".tex")
            write_slot_tex(tga, path, self.temp, dds_fmt="BC7_UNORM_SRGB" if srgb else "BC7_UNORM",
                           generate_mipmaps=True, mip_quality='QUALITY',
                           image_to_dds=self.image_to_dds, dds_to_tex=self.dds_to_tex)
            self.files.append(path)
            self.done[key] = "\\".join(self.parts + [name])
        return self.done[key]


def _fill(m, name, conv, refs):
    m.materialName = name
    maps = {i.name: i for i in m.mapList_items}
    for slot, ref in refs.items():
        maps[slot].value = ref
    props = {p.ori_name: p for b in m.propertyBlock_items for p in b.propertyList_items}
    for key, value in zip(_VECTORS, conv.vectors):
        props[key].float4_value = value
    props["fBaseMapFactor__uiColor"].color_value = conv.base_factor + [1.0]
    # already baked into the map
    props["fRoughness__uiUNorm"].float_value = 1.0
    props["fMetalic__uiUNorm"].float_value = props["fSpecular__uiUNorm"].float_value = float(conv.reflection)
    props["bEmissive"].bool_value = conv.emission > 0
    props["fEmissiveMapFactor__uiColor"].color_value = [conv.emission] * 3 + [1.0]
    if conv.detail_uv:
        props["fDetailNormalBlend__uiUNorm"].float_value = 1.0
        props["fUVTransformDetailNormal"].float4_value = conv.detail_uv
    m.surfaceCoef[0], m.alphaCoef[0], m.alphaCoef[2] = conv.codes


def checked_convert(mat, images, kind, sources, name, report):
    """Validate GUIDs of maps the active lilToon features actually read.

    The .mat retains stale texture slots even after features are turned off.
    Avoid maintaining a second, divergent copy of the converter's switches.
    """
    missing = sources.missing_by_mat.get(os.path.normcase(mat["asset"]), ()) if sources else ()
    if not missing:
        return matcap.convert(mat, images, kind)
    used = set()

    class Slots(dict):
        def get(self, key, default=None):
            used.add(key)
            return super().get(key, default)

    conv = matcap.convert(dict(mat, textures=Slots(mat["textures"])), images, kind)
    for _, key, guid in missing:
        if key not in used or key == "_MainGradationTex":  # currently unsupported
            continue
        slot = name + " " + key
        if guid in sources.guids.conflicts:
            report["required"].append(slot)
        elif key == "_MainTex" and len(mat["colors"].get("_Color", ())) == 4:
            report["solid"].append(name)
            report["fallback"].add(guid)
        elif key in ("_BumpMap", "_Bump2ndMap"):
            report["fallback"].add(guid)  # flat normal in the preset
        else:
            report["required"].append(slot)
    return conv


def generate(context, pairs, names, kinds, mrl3_col, natives_root, base_path, sources=None):
    """Returns dict(materials, textures, lacking, failed); *kinds*: material -> Cloth / Skin / Hair."""
    from ...core.mdf_generator_base import _call_mhwi_read_preset
    if not matcap_editor.ensure():
        raise lp.LilToonError("MHW Model Editor")
    out = dict(materials=[], textures=[], lacking=set(), failed=[], required=[], solid=[], fallback=set())
    temp = tempfile.mkdtemp(prefix="mhwi_matcap_")
    wm = context.window_manager
    wm.progress_begin(0, len(pairs))
    try:
        write = _Writer(natives_root, base_path, temp)
        for i, bl in enumerate(sorted(pairs)):
            wm.progress_update(i)
            name = names[bl]
            if name in out["materials"]:
                continue                             # Blender's .001 of a material already made
            kind = kinds.get(bl) or matcap.guess_kind(bl)
            try:
                pending = len(out["required"])
                conv = checked_convert(pairs[bl], _Images(), kind, sources, bl, out)
                if len(out["required"]) != pending:
                    out["failed"].append(bl)
                    continue
                refs = {slot: write(name + SUFFIX[slot], image, srgb)
                        for slot, (image, srgb) in conv.maps.items()}
                obj = _call_mhwi_read_preset(os.path.join(matcap_editor.ASSETS, kind + ".json"), mrl3_col)
            except (OSError, ValueError, KeyError, RuntimeError) as e:
                print(f"[MatCap] FAIL {bl}: {e}")
                out["failed"].append(bl)
                continue
            _fill(obj.mhw_mrl3_material, name, conv, refs)
            for old in [o for o in mrl3_col.all_objects if o is not obj and o.get("~TYPE") == "MHW_MRL3_MATERIAL"
                        and o.mhw_mrl3_material.materialName == name]:
                bpy.data.objects.remove(old)
            out["materials"].append(name)
            out["lacking"].update(conv.lacking)
            print(f"[MatCap] {bl} -> {name} ({kind}, {os.path.basename(pairs[bl]['asset'])})")
        out["textures"] = write.files
    finally:
        wm.progress_end()
        shutil.rmtree(temp, ignore_errors=True)
    return out
