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


def paired(mesh_cols, sources, prefabs):
    """({blender material: .mat}, {blender material: game name}, report, Sources)."""
    from ...core.mdf_generator_base import re_name_map
    mats = {s.material.name: s.material for col in mesh_cols for o in col.all_objects
            if o.type == 'MESH' for s in o.material_slots if s.material is not None}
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
    props["fBaseMapFactor__uiColor"].color_value = [conv.base_factor] * 3 + [1.0]
    # already baked into the map
    props["fRoughness__uiUNorm"].float_value = 1.0
    props["fMetalic__uiUNorm"].float_value = props["fSpecular__uiUNorm"].float_value = float(conv.reflection)
    props["bEmissive"].bool_value = conv.emission > 0
    props["fEmissiveMapFactor__uiColor"].color_value = [conv.emission] * 3 + [1.0]
    if conv.detail_uv:
        props["fDetailNormalBlend__uiUNorm"].float_value = 1.0
        props["fUVTransformDetailNormal"].float4_value = conv.detail_uv
    m.surfaceCoef[0], m.alphaCoef[0], m.alphaCoef[2] = conv.codes


def generate(context, pairs, names, kinds, mrl3_col, natives_root, base_path):
    """Returns dict(materials, textures, lacking, failed); *kinds*: material -> Cloth / Skin / Hair."""
    from ...core.mdf_generator_base import _call_mhwi_read_preset
    if not matcap_editor.ensure():
        raise lp.LilToonError("MHW Model Editor")
    out = dict(materials=[], textures=[], lacking=set(), failed=[])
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
                conv = matcap.convert(pairs[bl], _Images(), kind)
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
