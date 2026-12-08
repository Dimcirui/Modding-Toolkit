"""What a scheme batch import finds in a mod folder, and what it will do -- no bpy.

The scheme files the batch exporter reads (``assets/export_schemes/<game>/``) list
every part of a character and the paths the game loads them from.  Import walks
the same lists backwards: for each part and slot, is the file in the mod?

Three things decide what a found file becomes:

- **Blank** (core/mesh_blank.py): a part whose mesh is a blank is listed but left
  unticked, with its other files.  After the import the part is left unbound and
  enabled, so the export writes the addon's own blank there.
- **Absent**: a part the mod does not ship at all is one the game draws from its
  own files.  It is disabled for export, or "Use Blank Export" -- which a mod
  with blanks needs on -- would blank it.
- **Duplicate**: character mods reuse files across parts and skins (RE9: 44 mesh
  files, 4 distinct).  Each distinct file is imported once; every part that ships
  the same bytes is bound to that one collection.

Every scheme of the game with at least one file in the mod takes part, so a mod
with several skins comes in as one list; their shared files collapse to one
import through the duplicate rule.
"""

import os

from . import mesh_blank

#: Slots the import reads.  sfur has no importer of its own: RE Mesh Editor loads
#: it with the mesh, and the import binds what that call created.
IMPORT_SLOTS = ("mesh", "mdf2", "sfur", "chain", "chain2", "clsp")


def as_list(value):
    if not value:
        return []
    return value if isinstance(value, list) else [value]


def full_path(natives_root, base_path, rel):
    bp = base_path.replace("\\", "/").replace("/", os.sep)
    return os.path.join(natives_root, "natives", bp, rel.replace("/", os.sep))


class Row:
    """One (scheme, part, slot).  *filepath* is the first of the slot's paths
    found in the mod ("" when none is); *present* says whether there was one."""

    __slots__ = ("scheme", "character_id", "group", "entry_id", "slot", "filepath",
                 "present", "md5", "kind", "dup_of", "enabled", "is_blank")

    def __init__(self, scheme, character_id, group, entry_id, slot, filepath):
        self.scheme = scheme
        self.character_id = character_id
        self.group = group
        self.entry_id = entry_id
        self.slot = slot
        self.filepath = filepath
        self.present = bool(filepath)
        self.md5 = ""
        self.kind = ""          # mesh only: mesh_blank.BLANK / REAL / UNKNOWN
        self.dup_of = -1        # index of the row whose import this one shares
        self.enabled = False
        self.is_blank = False

    @property
    def part(self):
        return (self.scheme, self.entry_id)


def scan(natives_root, schemes, slots=IMPORT_SLOTS, md5_of=mesh_blank.file_md5,
         classify=None):
    """The rows for *schemes* (``[(filename, scheme dict)]``) against the mod at
    *natives_root*.  *classify(path, md5)* -> BLANK / REAL / UNKNOWN for a mesh.
    A scheme with no file in the mod contributes no rows."""
    rows = []
    for filename, scheme in schemes:
        cid = scheme.get("character_id", "")
        base = scheme.get("base_path", "")
        mine = []
        for group in scheme.get("groups", ()):
            gbase = group.get("base_path") or base
            for entry in group.get("entries", ()):
                for slot in slots:
                    rels = as_list(entry.get(slot))
                    if not rels:
                        continue
                    found = next((p for p in (full_path(natives_root, gbase, r) for r in rels)
                                  if os.path.isfile(p)), "")
                    mine.append(Row(filename, cid, group.get("name", ""), entry["id"], slot, found))
        if any(r.present for r in mine):
            rows.extend(mine)

    for r in rows:
        if r.present:
            try:
                r.md5 = md5_of(r.filepath)
            except OSError:
                r.present, r.filepath = False, ""

    # Blanks, decided once per distinct mesh.
    if classify is not None:
        kinds = {}
        for r in rows:
            if r.slot == "mesh" and r.present:
                if r.md5 not in kinds:
                    kinds[r.md5] = classify(r.filepath, r.md5)
                r.kind = kinds[r.md5]
    blank_parts = {r.part for r in rows if r.slot == "mesh" and r.kind == mesh_blank.BLANK}

    # Duplicates: the first row of a real part with the same slot type and bytes
    # owns the import.  A blank part never owns one: it is not imported.
    first = {}
    for i, r in enumerate(rows):
        if not r.present or r.part in blank_parts:
            continue
        key = (r.slot, r.md5)
        if key in first:
            r.dup_of = first[key]
        else:
            first[key] = i

    for r in rows:
        r.is_blank = r.present and r.part in blank_parts
        r.enabled = r.present and not r.is_blank and r.dup_of < 0
    return rows


def export_state(rows, imported):
    """What the import leaves the exporter: ``(bindings, enabled, any_blank)``.

    *imported*: row index -> collection name, for the rows whose own import (or
    whose ``dup_of`` row's import) produced one.  *bindings*: ``{(character_id,
    entry_id, slot): collection}``; *enabled*: ``{(character_id, entry_id, slot):
    bool}``.  A row neither imported nor blank nor absent -- a real file the user
    left unticked, or one whose import failed -- gets no entry in either: its
    export state stays what it was."""
    bindings, enabled = {}, {}
    for i, r in enumerate(rows):
        key = (r.character_id, r.entry_id, r.slot)
        col = imported.get(i)
        if col is None and r.dup_of >= 0:
            col = imported.get(r.dup_of)
        if not r.present:
            enabled[key] = False
        elif col:                       # imported -- a blank the user ticked too
            enabled[key] = True
            bindings[key] = col
        elif r.is_blank:
            enabled[key] = True
            bindings[key] = ""
    return bindings, enabled, any(r.is_blank for r in rows)


def main_scheme(rows):
    """The scheme with the most files found, for the export panel to show."""
    counts = {}
    for r in rows:
        if r.present:
            counts[r.scheme] = counts.get(r.scheme, 0) + 1
    return max(counts, key=lambda s: (counts[s], -list(counts).index(s))) if counts else ""
