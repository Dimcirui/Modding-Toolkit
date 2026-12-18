"""Bundled lilToon v2 presets from the shader packs' sample mdf2.

    blender -b --python scripts/build_liltoon_presets.py -- <REE-lilToon checkout>

RE Mesh Editor reads each sample (its round trip of these files is byte-identical,
checked 2026-12-17) and the first material is written as an RE Mesh Editor preset
JSON, built field for field as its ``saveAsPreset`` does, to
assets/liltoon/<game>.json. ``saveAsPreset`` itself is not called: it
writes into RE Mesh Editor's own Presets folder.
"""

import importlib
import json
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = {   # toolkit preset dir -> (sample under the checkout, material, RE Mesh Editor game name)
    "mhws": ("lilToon/packs/LIL_Toon_Shader_Pack/v2/Wilds_Sample.mdf2.45", "Wilds_lilToon2", "MHWILDS"),
    "re4": ("lilToon/packs/LIL_Toon_RE4_Shader_Pack/v2/RE4_Sample.mdf2.32", "RE4_lilToon2", "RE4"),
}


def reme_module(sub):
    for name in bpy.context.preferences.addons.keys():
        try:
            return importlib.import_module(name + ".modules.mdf." + sub)
        except Exception:
            continue
    raise SystemExit("RE Mesh Editor is not enabled")


def preset_dict(obj, game):
    m = obj.re_mdf_material
    props = []
    for p in m.propertyList_items:
        if p.data_type == "VEC4":
            value = list(p.float_vector_value)
        elif p.data_type == "COLOR":
            value = list(p.color_value)
        elif p.data_type == "BOOL":
            value = 1.0 if p.bool_value else 0.0
        else:
            value = p.float_value
        props.append({"Property Name": p.prop_name, "Data Type": p.data_type, "Value": value,
                      "Padding": p.padding, "FrontPadding": p.frontPadding})
    return {
        "presetType": "RE_MDF_MATERIAL",
        "MDFVersion": game,
        "presetVersion": reme_module("re_mdf_presets").PRESET_VERSION,
        "Material Header": {"Material Name": m.materialName, "Master Material Path": m.mmtrPath,
                            "Material Shader Type": m.shaderType},
        "Flags": {"Ver32Unknown": m.flags.ver32Unknown, "Ver32Unknown1": m.flags.ver32Unknown1,
                  "Ver32Unknown2": m.flags.ver32Unknown2, "FlagBitFlag": m.flags.flagIntValue,
                  "FlagBitFlagB": m.flags.flagIntValueB, "ShaderLODNum": m.flags.shaderLODNum,
                  "BakeTextureArraySize": m.flags.bakeTextureArraySize},
        "Property List": props,
        "Texture Bindings": [{"Texture Type": b.textureType, "Texture Path": b.path}
                             for b in m.textureBindingList_items],
        "MMTRS Data": [str(i.indexString) for i in m.mmtrsData_items],
        "GPBF Data": [str(i.gpbfDataString) for i in m.gpbfData_items],
    }


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argv) != 1:
        raise SystemExit(__doc__)
    checkout = argv[0]
    mdf = reme_module("blender_re_mdf")
    for folder, (rel, material, game) in SAMPLES.items():
        before = set(bpy.data.objects)
        mdf.importMDFFile(os.path.join(checkout, rel))
        obj = next(o for o in bpy.data.objects if o not in before and o.get("~TYPE") == "RE_MDF_MATERIAL"
                   and o.re_mdf_material.materialName == material)
        out = os.path.join(ROOT, "assets", "liltoon", folder + ".json")
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            json.dump(preset_dict(obj, game), f, ensure_ascii=False, indent=4)
        print("wrote", out, len(obj.re_mdf_material.propertyList_items), "properties,",
              len(obj.re_mdf_material.textureBindingList_items), "textures")


main()
