"""The Endfield dialog: a material folder in, MHWI .tex files and a filled-in
MRL3 collection out.

Pairing, maths and preset choice are in endfield_tex.py; this reads the images
through Blender, writes the .tex files and makes the MRL3 materials from the
``Efld_*`` presets -- MHW Model Editor's own copy when it has one, so a preset
the user tuned wins over the bundled file.
"""

import json
import os
import shutil
import tempfile

import bpy

from . import endfield_tex
from .mrl3_coef_rules import transparent_coefs
from .mrl3_tex_processor import (
    MHWI_NULL_TEX, MHWI_SRGB_SLOT_TYPES, _import_mhwtex_convert,
)
from .profile import PROFILE
from ...core.gen_pipeline import SlotWriter
from ...core.i18n import T
from ...core.mdf_generator_base import (
    _call_mhwi_read_preset, _import_mhwi_create_collection, get_mhwi_preset_dir,
)
from ...core.mdf_tex_processor_base import _import_tex_utils, image_to_array
from ...core.slot_resolver import resolve_dds_format, write_slot_tex
from ...core.tga_file import write_tga_rgba8

_DIALOG_WIDTH = 560
_LOG_TAG = "MHWI Endfield"
_BUNDLED_PRESETS = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "assets", "mhwi", "mrl3_presets")

#: The all-transparent texture that keeps snow off a material; the presets that
#: want it name it in AlbedoBlendMap.
_SNOW = "snow_Col_CMM"
_SNOW_SIZE = 256


# ── Scan result ───────────────────────────────────────────────────────────────

#: The last scan.  Plans hold plain Python objects a PropertyGroup cannot, so
#: the scene keeps only the check marks and this is rebuilt when it is stale.
_SCAN = {"key": None, "plan": None, "code": "", "guessed": False}


def _source(s):
    return bpy.path.abspath(s.source_dir) if s.source_dir else ""


def _scan(s):
    source = _source(s)
    s.items.clear()
    _SCAN.update(key=source, plan=None, code="", guessed=False)
    if not os.path.isdir(source):
        return
    plan, code, guessed = endfield_tex.scan(source)
    _SCAN.update(plan=plan, code=code, guessed=guessed)
    for row in plan.rows:
        s.items.add().name = row.name


def _current_plan(s):
    """The plan the item list was made from, or None when there is none (or it
    belongs to another file or session: the lists would not line up)."""
    plan = _SCAN["plan"]
    if (plan is None or _SCAN["key"] != _source(s)
            or [i.name for i in s.items] != [r.name for r in plan.rows]):
        return None
    return plan


# ── Properties ────────────────────────────────────────────────────────────────

class MHWI_EndfieldTexItem(bpy.types.PropertyGroup):
    enabled: bpy.props.BoolProperty(name="Make", default=True)


class MHWI_EndfieldTexSettings(bpy.types.PropertyGroup):
    source_dir: bpy.props.StringProperty(
        name="Material Folder", subtype='DIR_PATH', update=lambda self, ctx: _scan(self),
        description="Folder holding the character's textures and material JSON. "
                    "The JSON may be in a Material subfolder")
    output_dir: bpy.props.StringProperty(
        name="Output Folder", subtype='DIR_PATH',
        description="Folder the .tex files go to, inside the mod's nativePC")
    show_options: bpy.props.BoolProperty(name="Options", default=False)
    prefix: bpy.props.StringProperty(
        name="File Name Prefix", description="Put before every texture name, e.g. chen -> chen_cloth_BML")
    shadow: bpy.props.FloatProperty(
        name="Shadow Colour", min=0.0, max=1.0, default=0.5, subtype='FACTOR',
        description="How strongly Endfield's shadow mask darkens the base colour")
    hair_highlight: bpy.props.FloatProperty(
        name="Hair Highlight", min=0.0, max=1.0, default=0.1, subtype='FACTOR',
        description="How strongly the hair highlight mask lightens the base colour")
    flip_g: bpy.props.BoolProperty(
        name="Normal Map OpenGL -> DirectX", default=True,
        description="Invert the normal map's green channel")
    mipmaps: bpy.props.BoolProperty(
        name="Generate MipMaps", default=True, description="Generate a full mipmap chain")
    overwrite: bpy.props.BoolProperty(
        name="Overwrite Existing Textures", default=False, options={'SKIP_SAVE'},
        description="Off: textures already in the output folder are kept as they are")
    items: bpy.props.CollectionProperty(type=MHWI_EndfieldTexItem)


# ── Output ────────────────────────────────────────────────────────────────────

def _output(s):
    """(folder, [folders below nativePC]) or None when the folder is not inside
    a nativePC: the paths in the MRL3 start there."""
    path = os.path.normpath(bpy.path.abspath(s.output_dir)) if s.output_dir.strip() else ""
    parts = path.split(os.sep)
    low = [p.lower() for p in parts]
    native = PROFILE.natives.natives_dir.lower()
    if native not in low:
        return None
    below = parts[len(low) - 1 - low[::-1].index(native) + 1:]
    return (path, below) if below else None


def _file_name(s, stem):
    prefix = bpy.path.clean_name(s.prefix.strip()) if s.prefix.strip() else ""
    return "%s_%s" % (prefix, stem) if prefix else stem


def _rows(s, plan):
    return [row for item, row in zip(s.items, plan.rows) if item.enabled]


def _stems(rows):
    """The textures *rows* need, each once."""
    return list(dict.fromkeys(f for row in rows for f in row.files.values()))


def _tex_path(folder, name):
    return os.path.join(folder, name + ".tex")


def _existing(s, plan):
    out = _output(s)
    if out is None:
        return []
    return [f for f in _stems(_rows(s, plan)) if os.path.isfile(_tex_path(out[0], _file_name(s, f)))]


def _collection_name(s):
    return (_SCAN["code"] or os.path.basename(os.path.normpath(_source(s)))) + ".mrl3"


class _Loader:
    """load(path) -> top-row-first array, keeping the last few images: a set's
    maps read the same sources."""

    _KEEP = 4

    def __init__(self):
        self._cache = {}

    def __call__(self, path):
        arr = self._cache.pop(path, None)
        if arr is None:
            img = bpy.data.images.load(path, check_existing=False)
            try:
                img.colorspace_settings.name = 'Non-Color'
                img.alpha_mode = 'CHANNEL_PACKED'       # alpha is data, keep rgb under it
                w, h = img.size
                if not w or not h:
                    raise ValueError("cannot read %s" % os.path.basename(path))
                arr = image_to_array(img)[::-1]
            finally:
                bpy.data.images.remove(img)
        self._cache[path] = arr
        while len(self._cache) > self._KEEP:
            self._cache.pop(next(iter(self._cache)))
        return arr


# ── MRL3 ──────────────────────────────────────────────────────────────────────

def _preset_path(name):
    own = get_mhwi_preset_dir()
    path = os.path.join(own, name + ".json") if own else ""
    return path if path and os.path.isfile(path) else os.path.join(_BUNDLED_PRESETS, name + ".json")


def _preset_coefs(name):
    with open(_preset_path(name), encoding="utf-8") as f:
        head = json.load(f)["Material Header"]
    return head["surfaceCoef"], head["alphaCoef"]


def _get_collection(context, name):
    col = bpy.data.collections.get(name)
    if col is not None and col.get("~TYPE") == "MHW_MRL3_COLLECTION":
        return col
    create = _import_mhwi_create_collection()
    if create is None:
        raise RuntimeError("Cannot find createCollection from MHW Model Editor")
    return create(name, "COLOR_05", "MHW_MRL3_COLLECTION", None)


def _find_material(col, name):
    for obj in col.all_objects:
        if obj.get("~TYPE") == "MHW_MRL3_MATERIAL" and obj.mhw_mrl3_material.materialName == name:
            return obj.mhw_mrl3_material
    return None


def _make_material(col, row, bindings, snow):
    """Create *row*'s MRL3 material, or point an existing one of that name at
    the textures and leave the rest of it alone."""
    mat = _find_material(col, row.name)
    if mat is None:
        obj = _call_mhwi_read_preset(_preset_path(endfield_tex.preset_name(row)), col)
        obj.name = obj.name.split(" (")[0] + " (%s)" % row.name
        mat = obj.mhw_mrl3_material
        mat.materialName = row.name
        _set_blend(mat, row)
        if "RMTMap" in row.files:
            _set_float(mat, "fRoughness__uiUNorm", 1.0)       # the map holds the final value
    for item in mat.mapList_items:
        if item.name in endfield_tex.SLOTS and row.files:
            item.value = bindings.get(row.files.get(item.name)) or MHWI_NULL_TEX[item.name]
        elif item.name == "AlbedoBlendMap" and item.value.replace("/", "\\").split("\\")[-1] == _SNOW:
            item.value = snow


def _set_blend(mat, row):
    mode = endfield_tex.blend_mode(row)
    if mode == "BLEND":
        mat.surfaceCoef, mat.alphaCoef = _preset_coefs(endfield_tex.BLENDED_PRESET)
    elif mode == "CUTOUT":
        coefs = transparent_coefs(mat.mmtrName, False)
        if coefs:
            # surfaceCoef[1] is the sidedness: keep the preset's.
            mat.surfaceCoef = (coefs[0][0], mat.surfaceCoef[1])
            mat.alphaCoef = coefs[1]


def _set_float(mat, ori_name, value):
    for block in mat.propertyBlock_items:
        for prop in block.propertyList_items:
            if prop.ori_name == ori_name:
                prop.float_value = value


# ── Operator ──────────────────────────────────────────────────────────────────

class MHWI_OT_EndfieldTexDialog(bpy.types.Operator):
    bl_idname = "mhwi.endfield_tex_dialog"
    bl_label = "Endfield Materials to MHWorld"
    # 'UNDO': the MRL3 objects are new data.  No 'REGISTER': a redo would
    # encode everything again.
    bl_options = {'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.endfield_tex_ui.desc")

    def invoke(self, context, event):
        s = context.scene.mhwi_endfield_tex
        s.overwrite = False
        if s.source_dir and _current_plan(s) is None:
            _scan(s)
        return context.window_manager.invoke_props_dialog(self, width=_DIALOG_WIDTH)

    def draw(self, context):
        layout, s = self.layout, context.scene.mhwi_endfield_tex
        col = layout.column(align=True)
        col.prop(s, "source_dir", text=T("mhwi.endfield_tex_ui.source_dir"))
        col.prop(s, "output_dir", text=T("mhwi.endfield_tex_ui.output_dir"))
        if s.output_dir and _output(s) is None:
            row = layout.row()
            row.alert = True
            row.label(text=T("mhwi.endfield_tex_ui.bad_output"), icon='ERROR')

        plan = _current_plan(s)
        if plan is not None:
            self._draw_rows(layout, s, plan)
            exists = _existing(s, plan)
            if exists:
                box = layout.box()
                box.label(text=T("mhwi.endfield_tex_ui.exists").format(n=len(exists)), icon='ERROR')
                box.prop(s, "overwrite", text=T("mhwi.endfield_tex_ui.overwrite"))

        box = layout.box()
        box.prop(s, "show_options", text=T("mhwi.endfield_tex_ui.options"), emboss=False,
                 icon='TRIA_DOWN' if s.show_options else 'TRIA_RIGHT')
        if s.show_options:
            col = box.column(align=True)
            col.prop(s, "prefix", text=T("mhwi.endfield_tex_ui.prefix"))
            col.prop(s, "shadow", text=T("mhwi.endfield_tex_ui.shadow"), slider=True)
            col.prop(s, "hair_highlight", text=T("mhwi.endfield_tex_ui.hair_highlight"), slider=True)
            row = box.row()
            row.prop(s, "flip_g", text=T("mhwi.mrl3_generator.flip_normal_g_name"))
            row.prop(s, "mipmaps", text=T("core.tex_convert_base.generate_mipmaps_name"))

    def _draw_rows(self, layout, s, plan):
        box = layout.box()
        if not plan.rows:
            box.label(text=T("mhwi.endfield_tex_ui.nothing_found"), icon='ERROR')
            return
        box.label(text=_collection_name(s), icon='MATERIAL')
        if _SCAN["guessed"]:
            box.label(text=T("mhwi.endfield_tex_ui.guessed"), icon='INFO')
        col = box.column(align=True)
        for item, row in zip(s.items, plan.rows):
            split = col.split(factor=0.28)
            split.prop(item, "enabled", text=row.name)
            files = dict.fromkeys(row.files[slot] for slot in endfield_tex.SLOTS if slot in row.files)
            split.label(text="  ".join(files) or T("mhwi.endfield_tex_ui.preset_only"))
            if row.missing:
                warn = col.row()
                warn.alert = True
                warn.label(text=T("mhwi.endfield_tex_ui.missing").format(
                    names=", ".join(row.missing)), icon='ERROR')
        lost = [name for name, reason in plan.skipped if reason in ("missing_base", "unreadable")]
        if lost:
            box.label(text=T("mhwi.endfield_tex_ui.skipped_missing").format(n=len(lost)), icon='ERROR')
        rest = len(plan.skipped) - len(lost)
        if rest:
            box.label(text=T("mhwi.endfield_tex_ui.skipped_other").format(n=rest), icon='INFO')

    def _fail(self, key):
        self.report({'ERROR'}, T(key))
        return {'CANCELLED'}

    def execute(self, context):
        s = context.scene.mhwi_endfield_tex
        if not os.path.isdir(_source(s)):
            return self._fail("mhwi.endfield_tex_ui.no_source")
        out = _output(s)
        if out is None:
            return self._fail("mhwi.endfield_tex_ui.bad_output")
        if _current_plan(s) is None:
            _scan(s)
        plan = _current_plan(s)
        rows = _rows(s, plan) if plan is not None else []
        if not rows:
            return self._fail("mhwi.endfield_tex_ui.nothing_selected")
        dds_to_tex = _import_mhwtex_convert()
        if dds_to_tex is None or not hasattr(context.scene, "mhw_mrl3_toolpanel"):
            return self._fail("mhwi.mrl3_generator.cannot_load_tex_convert")

        kept = [] if s.overwrite else _existing(s, plan)
        stems = [f for f in _stems(rows) if f not in kept]
        written, failed = self._convert(context, s, plan, stems, out[0], dds_to_tex)

        bindings = {f: "\\".join(out[1] + [_file_name(s, f)]) for f in written + kept}
        col = _get_collection(context, _collection_name(s))
        for row in rows:
            try:
                _make_material(col, row, bindings, "\\".join(out[1] + [_SNOW]))
            except (RuntimeError, OSError, ValueError, KeyError) as e:
                print("[%s] %s: %s" % (_LOG_TAG, row.name, e))
                failed.append(row.name)
        for name, reason in plan.skipped:
            print("[%s] skipped %s (%s)" % (_LOG_TAG, name, reason))

        if failed:
            self.report({'WARNING'}, T("mhwi.endfield_tex_ui.partial").format(
                n=len(written), col=col.name, failed=", ".join(failed)))
        else:
            self.report({'INFO'}, T("mhwi.endfield_tex_ui.done").format(
                n=len(written), kept=len(kept), mats=len(rows), col=col.name))
        return {'FINISHED'}

    def _convert(self, context, s, plan, stems, folder, dds_to_tex):
        """([written stems], [failed stems]); also writes the snow texture."""
        options = endfield_tex.Options(s.shadow, s.hair_highlight, s.flip_g)
        load, written, failed = _Loader(), [], []
        temp_dir = tempfile.mkdtemp(prefix="mhwi_endfield_")
        wm = context.window_manager
        wm.progress_begin(0, len(stems) + 1)

        def write(slot, name, arr):
            tga = os.path.join(temp_dir, name + ".tga")
            write_tga_rgba8(tga, arr[::-1])
            SlotWriter(
                cache={}, temp_dir=temp_dir, disk_path=lambda _slot: _tex_path(folder, name),
                binding=lambda _slot: name, srgb_slots=MHWI_SRGB_SLOT_TYPES,
                write_tex=write_slot_tex, resolve_format=resolve_dds_format,
                image_to_dds=_import_tex_utils()[0], dds_to_tex=dds_to_tex,
                mipmaps=s.mipmaps, grade_mode='NONE', log_tag=_LOG_TAG).write(slot, tga)

        try:
            if not os.path.isfile(_tex_path(folder, _SNOW)):
                try:
                    write("AlbedoMap", _SNOW, endfield_tex.blank(_SNOW_SIZE))
                except Exception as e:
                    print("[%s] %s: %s" % (_LOG_TAG, _SNOW, e))
                    failed.append(_SNOW)
            for i, stem in enumerate(stems):
                wm.progress_update(i + 1)
                try:
                    recipe = plan.recipes[stem]
                    write(recipe["slot"], _file_name(s, stem), endfield_tex.make(recipe, load, options))
                    written.append(stem)
                except Exception:
                    import traceback
                    traceback.print_exc()
                    failed.append(stem)
        finally:
            wm.progress_end()
            shutil.rmtree(temp_dir, ignore_errors=True)
        return written, failed


classes = [
    MHWI_EndfieldTexItem,
    MHWI_EndfieldTexSettings,
    MHWI_OT_EndfieldTexDialog,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.mhwi_endfield_tex = bpy.props.PointerProperty(type=MHWI_EndfieldTexSettings)


def unregister():
    del bpy.types.Scene.mhwi_endfield_tex
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
