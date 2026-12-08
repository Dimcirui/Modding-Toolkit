"""Scheme-driven batch import: read a character mod back in through its export scheme.

The counterpart of core/scheme_batch_export.py for the same games (RE4, RE9,
Onimusha, DMC5).  What is found and what each file becomes is
core/scheme_import_plan.py; this module is the Blender side -- the list, the
dialog, the importer calls -- built per game by ``build_import_classes(exporter)``
the way the export dialog is.

After the import the export dialog is set up to write the mod back: every
imported collection bound to its part, blank parts unbound with "Use Blank
Export" on, parts the mod lacks disabled, per-entry (not simplified) mode, and
the scheme with the most files selected.
"""

import os
import re

import bpy
from bpy.props import BoolProperty, CollectionProperty, IntProperty, StringProperty

from .i18n import T
from . import mod_root
from . import mesh_blank
from . import scheme_import_plan as plan
from .re_mesh_compat import call_re_mesh_op, re_mesh_op_available

IMPORTER_WINDOW_WIDTH = 600

#: RE Mesh / Chain Editor's own tag on the collections they make ("~TYPE").
COLLECTION_TYPES = {
    "mesh": "RE_MESH_COLLECTION",
    "mdf2": "RE_MDF_COLLECTION",
    "sfur": "RE_SFUR_COLLECTION",
    "chain": "RE_CHAIN_COLLECTION",
    "chain2": "RE_CHAIN_COLLECTION",
    "clsp": "RE_CLSP_COLLECTION",
}

CHAIN_SLOTS = ("chain", "chain2", "clsp")
_SLOT_ORDER = {s: i for i, s in enumerate(plan.IMPORT_SLOTS)}
_DUP_SUFFIX = re.compile(r"\.\d{3}$")


def _pick(created, slot, path):
    """The collection of *slot*'s type among *created*; by file name when several."""
    want = COLLECTION_TYPES[slot]
    cands = [n for n in created
             if bpy.data.collections.get(n) is not None
             and bpy.data.collections[n].get("~TYPE") == want]
    if len(cands) <= 1:
        return cands[0] if cands else None
    stem = os.path.basename(path).split(".")[0]
    named = [n for n in cands if _DUP_SUFFIX.sub("", n).split(".")[0] == stem]
    if named:
        return named[0]
    # Nested collections of one import: the one no other candidate contains.
    inner = {c.name for n in cands for c in bpy.data.collections[n].children_recursive}
    top = [n for n in cands if n not in inner]
    return top[0] if top else cands[0]


def _armature_in(col_name):
    col = bpy.data.collections.get(col_name or "")
    if col is None:
        return None
    return next((o for o in col.all_objects if o.type == 'ARMATURE'), None)


def _chain_available(slot):
    ns = {"chain": "re_chain", "chain2": "re_chain2", "clsp": "re_clsp"}[slot]
    cat = getattr(bpy.ops, ns, None)
    return cat is not None and "importfile" in dir(cat)


def _mdf_available():
    return "importfile" in dir(bpy.ops.re_mdf)


class ImportRun:
    """One import over the scene's items; ``imported`` is row index -> collection."""

    def __init__(self, exp, scene, items):
        self.exp = exp
        self.scene = scene
        self.items = items
        self.imported = {}
        self.armature = {}       # mesh row index -> armature data name
        self.ok = self.fail = self.skip = 0
        self.tag = f"[{exp.spec.code}]"

    def _created(self, call):
        before = set(bpy.data.collections.keys())
        result = call()
        return result, set(bpy.data.collections.keys()) - before

    def import_mesh(self, i, mdf_i, sfur_i):
        it = self.items[i]
        # The part's material always comes in with the mesh, so the mesh is drawn
        # with it; its MDF collection is kept only when the mdf2 is this part's to
        # import -- a shared one is bound to its owner's collection instead.
        mdf_row = self.items[mdf_i] if mdf_i is not None and self.items[mdf_i].present else None
        mdf = mdf_row if mdf_row is not None and mdf_row.enabled and mdf_row.dup_of < 0 else None
        kwargs = dict(directory=os.path.dirname(it.filepath) + os.sep,
                      files=[{"name": os.path.basename(it.filepath)}],
                      loadMaterials=mdf_row is not None, loadMDFData=bool(mdf), loadShellFur=True)
        if mdf_row is not None:
            kwargs["mdfPath"] = mdf_row.filepath
        _r, created = self._created(lambda: call_re_mesh_op('importfile', 'EXEC_DEFAULT', **kwargs))
        col = _pick(created, "mesh", it.filepath)
        if col is None:
            raise RuntimeError("no mesh collection was created")
        self.imported[i] = col
        self.ok += 1
        arm = _armature_in(col)
        if arm is not None:
            self.armature[i] = arm.data.name
        if mdf:
            m = _pick(created, "mdf2", mdf.filepath)
            if m:
                self.imported[mdf_i] = m
                self.ok += 1
        if sfur_i is not None:
            s = _pick(created, "sfur", self.items[sfur_i].filepath)
            if s:
                self.imported[sfur_i] = s
        print(f"{self.tag} Imported: {os.path.basename(it.filepath)}")

    def import_mdf(self, i):
        it = self.items[i]
        _r, created = self._created(lambda: bpy.ops.re_mdf.importfile(
            'EXEC_DEFAULT', directory=os.path.dirname(it.filepath) + os.sep,
            files=[{"name": os.path.basename(it.filepath)}]))
        col = _pick(created, "mdf2", it.filepath)
        if col is None:
            raise RuntimeError("no MDF collection was created")
        self.imported[i] = col
        self.ok += 1
        print(f"{self.tag} Imported (MDF2): {os.path.basename(it.filepath)}")

    def import_chain(self, i, armature):
        it = self.items[i]
        op = getattr(bpy.ops, {"chain": "re_chain", "chain2": "re_chain2", "clsp": "re_clsp"}[it.slot])
        result, created = self._created(lambda: op.importfile(
            'EXEC_DEFAULT', filepath=it.filepath, targetArmature=armature))
        col = _pick(created, it.slot, it.filepath)
        if 'FINISHED' not in result or col is None:
            raise RuntimeError(f"{it.slot} importer returned {result}")
        self.imported[i] = col
        self.ok += 1
        print(f"{self.tag} Imported: {os.path.basename(it.filepath)} -> {armature}")

    def guarded(self, label, fn, *args):
        try:
            fn(*args)
        except Exception as e:  # one failed file must not stop the rest
            print(f"{self.tag} {label} import FAILED: {e}")
            self.fail += 1

    def run(self):
        parts = {}
        for i, it in enumerate(self.items):
            parts.setdefault((it.scheme, it.entry_id), {})[it.slot] = i
        # Owners before duplicates: a duplicate binds to (and its chains land on)
        # what its owner's import made, and owners can sit in a later scheme only
        # if no earlier row had the same bytes -- so scheme order is owner order.
        for (_scheme, _eid), slots in parts.items():
            mesh_i = slots.get("mesh")
            mdf_i = slots.get("mdf2")
            mesh_it = self.items[mesh_i] if mesh_i is not None else None
            if mesh_it is not None and mesh_it.present and mesh_it.enabled:
                self.guarded(os.path.basename(mesh_it.filepath), self.import_mesh,
                             mesh_i, mdf_i, slots.get("sfur"))
            owner = mesh_i
            if mesh_it is not None and mesh_it.dup_of >= 0:
                owner = mesh_it.dup_of
            armature = self.armature.get(owner)

            if mdf_i is not None and mdf_i not in self.imported:
                mdf = self.items[mdf_i]
                if mdf.present and mdf.enabled and mdf.dup_of < 0:
                    if not _mdf_available():
                        print(f"{self.tag} SKIP {mdf.filepath}: RE Mesh Editor's MDF importer not found")
                        self.skip += 1
                    else:
                        self.guarded(os.path.basename(mdf.filepath), self.import_mdf, mdf_i)

            for slot in CHAIN_SLOTS:
                ci = slots.get(slot)
                if ci is None:
                    continue
                it = self.items[ci]
                if not (it.present and it.enabled):
                    continue
                if not armature:
                    print(f"{self.tag} SKIP {it.filepath}: no armature imported for this part")
                    self.skip += 1
                elif not _chain_available(slot):
                    print(f"{self.tag} SKIP {it.filepath}: RE Chain Editor's {slot} importer not found")
                    self.skip += 1
                else:
                    self.guarded(os.path.basename(it.filepath), self.import_chain, ci, armature)
        return self.imported


def _rows_from_items(items):
    """scheme_import_plan rows rebuilt from the scene's items (ticks as edited)."""
    rows = []
    for it in items:
        r = plan.Row(it.scheme, it.character_id, it.group, it.entry_id, it.slot,
                     it.filepath if it.present else "")
        r.md5, r.kind, r.dup_of = it.md5, it.kind, it.dup_of
        r.enabled, r.is_blank = it.enabled, it.is_blank
        rows.append(r)
    return rows


def apply_export_state(exp, scene, items, imported):
    """Point the export dialog at what was imported (module docstring)."""
    rows = _rows_from_items(items)
    bindings, enabled, any_blank = plan.export_state(rows, imported)
    for (cid, eid, slot), col in bindings.items():
        exp.set_binding(scene, cid, eid, slot, col)
    for (cid, eid, slot), on in enabled.items():
        exp.set_enabled(scene, cid, eid, slot, on)
    settings = scene.mhw_suite_settings
    if any_blank:
        setattr(settings, exp.spec.blank_setting, True)
    if exp.spec.has_simplified:
        scene[exp.simplified_key] = False
    main = plan.main_scheme(rows)
    if main:
        try:
            setattr(settings, exp.spec.scheme_setting, main)
        except TypeError:
            pass
    return bindings, enabled


def scan(exp, scene, items, groups):
    """Fill *items* / *groups* from the mod at the game's Mod Root; the row count."""
    items.clear()
    groups.clear()
    natives_root = mod_root.read(scene, exp.spec.natives_root_key)
    d = exp.schemes_dir()
    schemes = []
    for f in sorted(os.listdir(d)):
        if f.endswith(".json"):
            s = exp.load_scheme(f)
            if s:
                schemes.append((f, s))
    slots = [s for s in plan.IMPORT_SLOTS if s in exp.spec.slots]
    md5s = mesh_blank.shipped_blank_md5s(exp.spec.blank_dir)
    reader = mesh_blank._reader_module()
    rows = plan.scan(natives_root, schemes, slots,
                     classify=lambda p, h: mesh_blank.classify_file(p, md5s, md5=h, module=reader))
    seen = set()
    for r in rows:
        it = items.add()
        for k in ("scheme", "character_id", "group", "entry_id", "slot", "filepath",
                  "present", "md5", "kind", "dup_of", "enabled", "is_blank"):
            setattr(it, k, getattr(r, k))
        key = f"{r.scheme}|{r.group}"
        if key not in seen:
            g = groups.add()
            g.group_key = key
            seen.add(key)
    if len(groups) <= 3:
        for g in groups:
            g.expanded = True
    return rows


def build_import_classes(exp):
    """The property groups, operators and dialog of *exp*'s batch import.

    Scene properties ``<prefix>_scheme_import_items`` / ``_groups``; operators
    ``<prefix>.batch_import_dialog`` (the sidebar's Batch Import button),
    ``.scan_import_files``, ``.batch_import``, ``.toggle_import_group``,
    ``.select_all_import``."""
    spec = exp.spec
    P = spec.op_prefix.upper()
    p = spec.op_prefix
    items_attr = f"{p}_scheme_import_items"
    groups_attr = f"{p}_scheme_import_groups"

    class ImportItem(bpy.types.PropertyGroup):
        scheme: StringProperty()
        character_id: StringProperty()
        group: StringProperty()
        entry_id: StringProperty()
        slot: StringProperty()
        filepath: StringProperty()
        present: BoolProperty()
        md5: StringProperty()
        kind: StringProperty()
        dup_of: IntProperty(default=-1)
        enabled: BoolProperty(default=True)
        is_blank: BoolProperty()

    class ImportGroup(bpy.types.PropertyGroup):
        group_key: StringProperty()
        expanded: BoolProperty(default=False)

    ImportItem.__name__ = f"{P}_SchemeImportItem"
    ImportGroup.__name__ = f"{P}_SchemeImportGroup"

    class Scan(bpy.types.Operator):
        bl_idname = f"{p}.scan_import_files"
        bl_label = "Scan"
        bl_options = {'INTERNAL'}

        @classmethod
        def description(cls, context, properties):
            return T("core.scheme_batch_import.scan_desc")

        def execute(self, context):
            scene = context.scene
            root = mod_root.read(scene, spec.natives_root_key)
            if not root or not os.path.isdir(root):
                self.report({'ERROR'}, T("core.scheme_batch_import.set_mod_root_first"))
                return {'CANCELLED'}
            rows = scan(exp, scene, getattr(scene, items_attr), getattr(scene, groups_attr))
            found = [r for r in rows if r.present]
            if not found:
                self.report({'WARNING'}, T("core.scheme_batch_import.no_files_found"))
            else:
                self.report({'INFO'}, T("core.scheme_batch_import.scan_done").format(
                    n=len(found), blank=len({r.part for r in found if r.is_blank})))
            return {'FINISHED'}

    class Run(bpy.types.Operator):
        bl_idname = f"{p}.batch_import"
        bl_label = f"{spec.code} Batch Import"
        bl_options = {'REGISTER', 'UNDO'}

        @classmethod
        def description(cls, context, properties):
            return T("core.scheme_batch_import.import_desc")

        def execute(self, context):
            if not re_mesh_op_available('importfile'):
                self.report({'ERROR'}, T("core.scheme_batch_import.mesh_editor_missing"))
                return {'CANCELLED'}
            scene = context.scene
            items = getattr(scene, items_attr)
            if not any(it.present for it in items):
                self.report({'WARNING'}, T("core.scheme_batch_import.no_items_selected"))
                return {'CANCELLED'}
            mdf_panel = getattr(scene, "re_mdf_toolpanel", None)
            prev = getattr(mdf_panel, "activeGame", None) if mdf_panel is not None else None
            if spec.mdf_active_game and mdf_panel is not None:
                mdf_panel.activeGame = spec.mdf_active_game
            try:
                run = ImportRun(exp, scene, items)
                imported = run.run()
            finally:
                if spec.mdf_active_game and mdf_panel is not None and prev is not None:
                    mdf_panel.activeGame = prev
            apply_export_state(exp, scene, items, imported)
            msg = T("core.scheme_batch_import.done").format(ok=run.ok, skip=run.skip, fail=run.fail)
            self.report({'WARNING'} if run.fail else {'INFO'}, msg)
            return {'FINISHED'}

    class ToggleGroup(bpy.types.Operator):
        bl_idname = f"{p}.toggle_import_group"
        bl_label = "Toggle Import Group"
        bl_options = {'INTERNAL'}
        group_key: StringProperty()

        def execute(self, context):
            for g in getattr(context.scene, groups_attr):
                if g.group_key == self.group_key:
                    g.expanded = not g.expanded
            return {'FINISHED'}

    class SelectAll(bpy.types.Operator):
        bl_idname = f"{p}.select_all_import"
        bl_label = "Select All Import"
        bl_options = {'INTERNAL'}
        value: BoolProperty()
        group_key: StringProperty()

        @classmethod
        def description(cls, context, properties):
            return T("core.scheme_batch_import.select_desc")

        def execute(self, context):
            for it in getattr(context.scene, items_attr):
                if self.group_key and f"{it.scheme}|{it.group}" != self.group_key:
                    continue
                # Blanks and duplicates keep their state: neither is imported itself.
                if it.present and not it.is_blank and it.dup_of < 0:
                    it.enabled = self.value
            return {'FINISHED'}

    class Dialog(bpy.types.Operator):
        bl_idname = f"{p}.batch_import_dialog"
        bl_label = f"{spec.code} Batch Importer"
        # UNDO on the entry point: the nested batch_import call's push is suppressed.
        bl_options = {'REGISTER', 'UNDO'}

        @classmethod
        def description(cls, context, properties):
            return T("core.scheme_batch_import.dialog_desc")

        def invoke(self, context, event):
            return context.window_manager.invoke_props_dialog(self, width=IMPORTER_WINDOW_WIDTH)

        def draw(self, context):
            draw_dialog(self.layout, context, exp, items_attr, groups_attr)

        def execute(self, context):
            getattr(bpy.ops, p).batch_import()
            return {'FINISHED'}

    def register_props():
        setattr(bpy.types.Scene, items_attr, CollectionProperty(type=ImportItem))
        setattr(bpy.types.Scene, groups_attr, CollectionProperty(type=ImportGroup))

    def unregister_props():
        for a in (items_attr, groups_attr):
            if hasattr(bpy.types.Scene, a):
                delattr(bpy.types.Scene, a)

    classes = [ImportItem, ImportGroup, Scan, Run, ToggleGroup, SelectAll, Dialog]
    return classes, register_props, unregister_props


_SLOT_ICONS = {"mesh": 'MESH_DATA', "mdf2": 'MATERIAL', "sfur": 'OUTLINER_DATA_CURVES',
               "chain": 'CONSTRAINT_BONE', "chain2": 'CONSTRAINT_BONE', "clsp": 'PHYSICS'}


def draw_dialog(layout, context, exp, items_attr, groups_attr):
    spec = exp.spec
    scene = context.scene
    p = spec.op_prefix
    root = mod_root.read(scene, spec.natives_root_key)
    row = layout.row(align=True)
    row.operator(exp.ops.set_natives_root, text="Mod Root", icon='FILE_FOLDER')
    if root:
        parts = root.replace("\\", "/").rstrip("/").split("/")
        row.label(text=".../" + "/".join(parts[-3:]) if len(parts) > 3 else root)
    else:
        row.label(text=T("core.export_prep.not_set"), icon='ERROR')
    layout.operator(f"{p}.scan_import_files", text=T("core.scheme_batch_import.scan_btn"),
                    icon='FILE_REFRESH')

    items = getattr(scene, items_attr)
    groups = getattr(scene, groups_attr)
    if not groups:
        layout.label(text=T("core.scheme_batch_import.click_scan_hint") if root
                     else T("core.scheme_batch_import.set_mod_root_hint"), icon='INFO')
        return

    present = [it for it in items if it.present]
    own = [it for it in present if not it.is_blank and it.dup_of < 0]
    blank_parts = {(it.scheme, it.entry_id) for it in present if it.is_blank}
    dups = [it for it in present if it.dup_of >= 0 and not it.is_blank]
    absent_parts = {(it.scheme, it.entry_id) for it in items}
    absent_parts -= {(it.scheme, it.entry_id) for it in present}
    box = layout.box()
    col = box.column(align=True)
    col.label(text=T("core.scheme_batch_import.summary").format(
        sel=sum(1 for it in own if it.enabled), own=len(own), dup=len(dups),
        blank=len(blank_parts), absent=len(absent_parts)), icon='INFO')
    row = layout.row(align=True)
    op = row.operator(f"{p}.select_all_import", text=T("core.export_prep.select_all"), icon='CHECKBOX_HLT')
    op.value = True
    op = row.operator(f"{p}.select_all_import", text=T("core.scheme_batch_import.deselect_all"),
                      icon='CHECKBOX_DEHLT')
    op.value = False

    scheme_titles = {}
    by_group = {}
    for it in present:
        by_group.setdefault(f"{it.scheme}|{it.group}", {}).setdefault(it.entry_id, []).append(it)
    for g in groups:
        parts = by_group.get(g.group_key)
        if not parts:
            continue
        scheme_file, group_name = g.group_key.split("|", 1)
        if scheme_file not in scheme_titles:
            s = exp.load_scheme(scheme_file) or {}
            scheme_titles[scheme_file] = s.get("character") or scheme_file.rsplit(".", 1)[0]
        n_on = sum(1 for its in parts.values() for it in its if it.enabled)
        hrow = layout.row(align=True)
        t = hrow.operator(f"{p}.toggle_import_group",
                          text=f"{scheme_titles[scheme_file]} / {group_name}  [{n_on}]",
                          icon='TRIA_DOWN' if g.expanded else 'TRIA_RIGHT')
        t.group_key = g.group_key
        for val, icon in ((True, 'CHECKBOX_HLT'), (False, 'CHECKBOX_DEHLT')):
            o = hrow.operator(f"{p}.select_all_import", text="", icon=icon)
            o.value = val
            o.group_key = g.group_key
        if not g.expanded:
            continue
        gbox = layout.box()
        for entry_id, its in parts.items():
            its = sorted(its, key=lambda x: _SLOT_ORDER.get(x.slot, 99))
            row = gbox.row(align=True)
            label = entry_id
            if any(x.is_blank for x in its):
                label += f"  [{T('core.mesh_blank.blank_tag')}]"
            row.label(text=label)
            for it in its:
                text = it.slot.upper()
                icon = _SLOT_ICONS.get(it.slot, 'FILE')
                if it.dup_of >= 0:
                    owner = items[it.dup_of]
                    sub = row.row(align=True)
                    sub.enabled = False
                    sub.label(text=f"{text} = {owner.entry_id}", icon='LINKED')
                else:
                    row.prop(it, "enabled", text=text, icon=icon, toggle=True)
