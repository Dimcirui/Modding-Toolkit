"""The Endfield texture dialog: a texture folder in, MHWI .tex files out.

Pairing and maths are in endfield_tex.py; this reads the images through
Blender, writes the .tex files and leaves what the materials need (which file
goes where, self-lit, double-sided ...) in a text block.
"""

import os
import shutil
import tempfile

import bpy

from . import endfield_tex
from .mrl3_tex_processor import (
    MHWI_SRGB_SLOT_TYPES, _import_mhwtex_convert,
)
from .profile import PROFILE
from ...core.gen_pipeline import SlotWriter
from ...core.i18n import T
from ...core.mdf_tex_processor_base import _import_tex_utils, image_to_array
from ...core.slot_resolver import resolve_dds_format, write_slot_tex
from ...core.tga_file import write_tga_rgba8

REPORT_NAME = "Endfield -> MHWI"
_DIALOG_WIDTH = 520
#: Why a material was skipped (endfield_tex.Plan.skipped) -> its text.
_SKIP_KEYS = {
    "unsupported": "mhwi.endfield_tex_ui.skip_unsupported",
    "fur": "mhwi.endfield_tex_ui.skip_fur",
    "no_base": "mhwi.endfield_tex_ui.skip_no_base",
    "missing_base": "mhwi.endfield_tex_ui.skip_missing_base",
    "unreadable": "mhwi.endfield_tex_ui.skip_unreadable",
}
_SLOT_ORDER = {s: i for i, s in enumerate(endfield_tex.SLOTS)}


# ── Scan result ───────────────────────────────────────────────────────────────

#: The last scan.  Plans hold plain Python objects a PropertyGroup cannot, so
#: the scene keeps only the check marks and this is rebuilt when it is stale.
_SCAN = {"key": None, "plan": None, "guessed": False}


def _dirs(s):
    return (bpy.path.abspath(s.source_dir) if s.source_dir else "",
            bpy.path.abspath(s.material_dir) if s.material_dir else "")


def _scan(s):
    source, material = _dirs(s)
    s.items.clear()
    _SCAN.update(key=(source, material), plan=None, guessed=False)
    if not os.path.isdir(source):
        return
    plan, guessed = endfield_tex.scan(source, material)
    _SCAN.update(plan=plan, guessed=guessed)
    for entry in plan.entries:
        item = s.items.add()
        item.name = entry.name


def _current_plan(s):
    """The plan the item list was made from, or None when there is none (or it
    belongs to another file or session: the lists would not line up)."""
    plan = _SCAN["plan"]
    if (plan is None or _SCAN["key"] != _dirs(s)
            or [i.name for i in s.items] != [e.name for e in plan.entries]):
        return None
    return plan


def _on_source_dir(self, context):
    self["material_dir"] = endfield_tex.find_material_dir(_dirs(self)[0])
    _scan(self)


def _on_material_dir(self, context):
    _scan(self)


# ── Properties ────────────────────────────────────────────────────────────────

class MHWI_EndfieldTexItem(bpy.types.PropertyGroup):
    enabled: bpy.props.BoolProperty(name="Convert", default=True)


class MHWI_EndfieldTexSettings(bpy.types.PropertyGroup):
    source_dir: bpy.props.StringProperty(
        name="Texture Folder", subtype='DIR_PATH', update=_on_source_dir,
        description="Folder holding the character's T_actor_* images")
    material_dir: bpy.props.StringProperty(
        name="Material JSON Folder", subtype='DIR_PATH', update=_on_material_dir,
        description="Folder holding the M_actor_*.json files. Leave empty to pair by file name")
    base_path: bpy.props.StringProperty(
        name="Base Path", description="Texture directory under nativePC/")
    prefix: bpy.props.StringProperty(
        name="File Name Prefix", description="Put before every file name, e.g. chen -> chen_cloth_BML")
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
        name="Overwrite Existing Files", default=False, options={'SKIP_SAVE'},
        description="Replace files that are already in the output folder")
    items: bpy.props.CollectionProperty(type=MHWI_EndfieldTexItem)


# ── Output ────────────────────────────────────────────────────────────────────

def _base_parts(s):
    """The base path's folders, or None when it is empty or leaves nativePC."""
    parts = [p for p in s.base_path.strip().replace("\\", "/").split("/") if p]
    if parts and parts[0].lower() == "nativepc":
        parts = parts[1:]
    if not parts or any(p in (".", "..") or ":" in p for p in parts):
        return None
    return parts


def _file_name(s, stem):
    prefix = bpy.path.clean_name(s.prefix.strip()) if s.prefix.strip() else ""
    return "%s_%s" % (prefix, stem) if prefix else stem


def _wanted(s, plan):
    """The stems the checked parts need, in order."""
    return list(dict.fromkeys(f for item, entry in zip(s.items, plan.entries) if item.enabled
                              for f in entry.files.values()))


def _out_path(root, parts, name):
    return os.path.join(root, PROFILE.natives.natives_dir, *parts, name + ".tex")


def _existing(context, s, plan):
    root, parts = context.scene.get(PROFILE.natives.root_key, ""), _base_parts(s)
    if not root or parts is None:
        return []
    return [f for f in _wanted(s, plan)
            if os.path.isfile(_out_path(root, parts, _file_name(s, f)))]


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


def _write_report(s, plan, failed, parts):
    """What to set on the materials, as a text block."""
    lines = [T("mhwi.endfield_tex_ui.report_head"), ""]
    if _SCAN["guessed"]:
        lines += [T("mhwi.endfield_tex_ui.guessed"), ""]
    for item, entry in zip(s.items, plan.entries):
        if not item.enabled:
            continue
        mat = entry.material
        lines.append("[%s]  %s" % (entry.name, ", ".join([mat.name] + entry.also)))
        for slot in endfield_tex.SLOTS:
            stem = entry.files.get(slot)
            if stem is None:
                value = T("mhwi.endfield_tex_ui.report_null")
            elif stem in failed:
                value = T("mhwi.endfield_tex_ui.report_failed").format(error=failed[stem])
            else:
                value = "\\".join(parts + [_file_name(s, stem)])
            lines.append("  %-12s %s" % (slot, value))
        if entry.files.get("EmissiveMap", "").endswith("_BML"):
            lines.append("  " + T("mhwi.endfield_tex_ui.report_self_lit"))
        elif "EmissiveMap" in entry.files and not mat.guessed:
            lines.append("  " + T("mhwi.endfield_tex_ui.report_emission").format(
                value="%g" % mat.floats.get("_EmissionBrightness", 1.0)))
        if not mat.guessed:
            if entry.transparent:
                lines.append("  " + T("mhwi.endfield_tex_ui.report_transparent"))
            if mat.floats.get("_Cull", 2.0) == 0.0:
                lines.append("  " + T("mhwi.endfield_tex_ui.report_two_sided"))
        if entry.missing:
            lines.append("  " + T("mhwi.endfield_tex_ui.missing").format(
                names=", ".join(entry.missing)))
        lines.append("")
    if plan.skipped:
        lines.append(T("mhwi.endfield_tex_ui.report_skipped"))
        lines += ["  %s: %s" % (name, T(_SKIP_KEYS[reason]))
                  for name, reason in plan.skipped]
    text = bpy.data.texts.get(REPORT_NAME) or bpy.data.texts.new(REPORT_NAME)
    text.clear()
    text.write("\n".join(lines) + "\n")


# ── Operator ──────────────────────────────────────────────────────────────────

class MHWI_OT_EndfieldTexDialog(bpy.types.Operator):
    bl_idname = "mhwi.endfield_tex_dialog"
    bl_label = "Endfield Textures to MHWorld"
    # 'UNDO': the report text block is new data.  No 'REGISTER': a redo would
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
        root = context.scene.get(PROFILE.natives.root_key, "")

        col = layout.column(align=True)
        col.prop(s, "source_dir", text=T("mhwi.endfield_tex_ui.source_dir"))
        col.prop(s, "material_dir", text=T("mhwi.endfield_tex_ui.material_dir"))

        row = layout.row(align=True)
        row.operator("mhwi.set_natives_root", text="Mod Root", icon='FILE_FOLDER')
        row.label(text=root or T("mhwi.endfield_tex_ui.no_root"))
        col = layout.column(align=True)
        col.prop(s, "base_path", text="nativePC/")
        col.prop(s, "prefix", text=T("mhwi.endfield_tex_ui.prefix"))

        plan = _current_plan(s)
        if plan is not None:
            self._draw_parts(layout, s, plan)

        col = layout.column(align=True)
        col.prop(s, "shadow", text=T("mhwi.endfield_tex_ui.shadow"), slider=True)
        col.prop(s, "hair_highlight", text=T("mhwi.endfield_tex_ui.hair_highlight"), slider=True)
        row = layout.row()
        row.prop(s, "flip_g", text=T("mhwi.mrl3_generator.flip_normal_g_name"))
        row.prop(s, "mipmaps", text=T("core.tex_convert_base.generate_mipmaps_name"))

        exists = _existing(context, s, plan) if plan is not None else []
        if exists:
            box = layout.box()
            box.alert = True
            box.label(text=T("mhwi.endfield_tex_ui.exists").format(n=len(exists)), icon='ERROR')
            box.prop(s, "overwrite", text=T("mhwi.endfield_tex_ui.overwrite"))

    def _draw_parts(self, layout, s, plan):
        box = layout.box()
        if _SCAN["guessed"]:
            box.label(text=T("mhwi.endfield_tex_ui.guessed"), icon='INFO')
        if not plan.entries:
            box.label(text=T("mhwi.endfield_tex_ui.nothing_found"), icon='ERROR')
        col = box.column(align=True)
        for item, entry in zip(s.items, plan.entries):
            split = col.split(factor=0.28)
            split.prop(item, "enabled", text=entry.name)
            files = sorted({(_SLOT_ORDER[slot], f) for slot, f in entry.files.items()
                            if not (slot == "EmissiveMap" and f.endswith("_BML"))})
            split.label(text="  ".join(f for _i, f in files))
            if entry.missing:
                row = col.row()
                row.alert = True
                row.label(text=T("mhwi.endfield_tex_ui.missing").format(
                    names=", ".join(entry.missing)), icon='ERROR')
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
        root = context.scene.get(PROFILE.natives.root_key, "")
        if not root or not os.path.isdir(root):
            return self._fail("mhwi.mrl3_generator.set_mod_root_first")
        if not os.path.isdir(_dirs(s)[0]):
            return self._fail("mhwi.endfield_tex_ui.no_source")
        parts = _base_parts(s)
        if parts is None:
            return self._fail("mhwi.endfield_tex_ui.bad_base_path")
        plan = _current_plan(s)
        if plan is None:
            _scan(s)
            plan = _current_plan(s)
        stems = _wanted(s, plan) if plan is not None else []
        if not stems:
            return self._fail("mhwi.endfield_tex_ui.nothing_selected")
        exists = _existing(context, s, plan)
        if exists and not s.overwrite:
            self.report({'ERROR'}, T("mhwi.endfield_tex_ui.exists_stop").format(n=len(exists)))
            return {'CANCELLED'}
        dds_to_tex = _import_mhwtex_convert()
        if dds_to_tex is None:
            return self._fail("mhwi.mrl3_generator.cannot_load_tex_convert")

        written, failed = self._convert(context, s, plan, stems, root, parts, dds_to_tex)
        _write_report(s, plan, failed, parts)
        if failed:
            self.report({'WARNING'}, T("mhwi.endfield_tex_ui.partial").format(
                n=len(written), failed=", ".join(sorted(failed)), report=REPORT_NAME))
        else:
            self.report({'INFO'}, T("mhwi.endfield_tex_ui.done").format(
                n=len(written), report=REPORT_NAME))
        return {'FINISHED'}

    def _convert(self, context, s, plan, stems, root, parts, dds_to_tex):
        options = endfield_tex.Options(s.shadow, s.hair_highlight, s.flip_g)
        load, written, failed = _Loader(), [], {}
        temp_dir = tempfile.mkdtemp(prefix="mhwi_endfield_")
        wm = context.window_manager
        wm.progress_begin(0, len(stems))
        try:
            for i, stem in enumerate(stems):
                wm.progress_update(i)
                recipe = plan.recipes[stem]
                name = _file_name(s, stem)
                writer = SlotWriter(
                    cache={}, temp_dir=temp_dir,
                    disk_path=lambda _slot, n=name: _out_path(root, parts, n),
                    binding=lambda _slot, n=name: "\\".join(parts + [n]),
                    srgb_slots=MHWI_SRGB_SLOT_TYPES, write_tex=write_slot_tex,
                    resolve_format=resolve_dds_format, image_to_dds=_import_tex_utils()[0],
                    dds_to_tex=dds_to_tex, mipmaps=s.mipmaps, grade_mode='NONE',
                    log_tag="MHWI Endfield")
                try:
                    tga = os.path.join(temp_dir, name + ".tga")
                    write_tga_rgba8(tga, endfield_tex.make(recipe, load, options)[::-1])
                    writer.write(recipe["slot"], tga)
                    written.append(stem)
                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    failed[stem] = str(e)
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
