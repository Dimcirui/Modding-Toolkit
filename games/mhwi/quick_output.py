"""MHWI quick exports only. Build a clean package and commit the generated files together."""
import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from ...core.i18n import T

_active = ContextVar("mhwi_quick_output", default=None)


def _digest(stream):
    sha = hashlib.sha256()
    for data in iter(lambda: stream.read(1024 * 1024), b""):
        sha.update(data)
    return sha.hexdigest()


def _hash(path):
    with path.open("rb") as stream:
        return _digest(stream)


def _inside(root, key):
    dest = root / key
    # A hand-edited manifest must not redirect a rename into a linked directory.
    if (not key or ":" in key or "\\" in key or any(k in ("", ".", "..") for k in key.split("/"))
            or dest.resolve() != dest or not dest.is_relative_to(root)):
        raise ValueError(T("mhwi.quick.path").format(path=key))
    return dest


def _managed(root, key):
    if key not in {"modinfo.ini", "MHWI-Physics.txt"} and not key.startswith("nativePC/"):
        raise ValueError(T("mhwi.quick.path").format(path=key))
    return _inside(root, key)


def _manifest(folder):
    out = {}
    for f in folder.rglob("*"):
        if f.is_file():
            name = f.relative_to(folder).as_posix()
            if not f.stat().st_size:
                raise ValueError(T("mhwi.quick.incomplete").format(path=name))
            out[name] = _hash(_managed(folder, name))
    if not any(k.endswith(".mod3") for k in out):
        raise ValueError(T("mhwi.quick.incomplete").format(path="MOD3"))
    return out


def _verify_zip(path, name, files):
    expected = {name + "/" + k: v for k, v in files.items()}
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            with archive.open(info) as stream:
                if expected.pop(info.filename, None) != _digest(stream):
                    raise ValueError(T("mhwi.quick.incomplete").format(path=info.filename))
    if expected:
        raise ValueError(T("mhwi.quick.incomplete").format(path=next(iter(expected))))


class Output:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.tmp = Path(tempfile.mkdtemp(prefix=".mt-", dir=self.root.parent)).resolve()
        self.stage = self.tmp / "new" / self.root.name
        self.stage.mkdir(parents=True)
        self.keep = False
        self.fresh_textures = False
        self.material_changes = []
        self.committed = False
        self.part_slots = set()
        self.extended_slots = set()

    def textures(self, paths):
        for text in paths:
            src = Path(text).resolve()
            if src.suffix.lower() != ".tex" or not src.is_relative_to(self.root / "nativePC"):
                raise ValueError(T("mhwi.quick.path").format(path=text))
            dest = self.stage / src.relative_to(self.root)
            if self.fresh_textures:
                if not dest.is_file():
                    raise ValueError(T("mhwi.quick.incomplete").format(path=text))
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)

    def requirements(self, wide, dual):
        import mmap
        names = ["MHWI-MatCap-Runtime"] if dual else []
        if wide:
            names.append("MHWI-ExtendedBones (DX12)")
        if self.part_slots:
            names.append("Remove Physics Limit (MHWI-PartPhysics)")
        for f in self.stage.rglob("*.mod3"):
            if f.stat().st_size:
                with f.open("rb") as src, mmap.mmap(src.fileno(), 0, access=mmap.ACCESS_READ) as buf:
                    if buf.find(b"MHWKEYS") != -1:
                        names.append("ShapeKeySystem-World")
                        break
        return names

    def check_physics(self, slot, model_path, wide):
        # Never infer IDs from the current preferences. A saved scene can
        # have been converted with very different settings.
        from ...core.mhwi_extended import unlock_ids, ExtendedError
        import struct
        path = model_path.with_suffix(".ctc")
        try:
            high = unlock_ids(path.read_bytes())
        except ExtendedError as exc:
            if exc.key == "chain_bone":
                raise ValueError(T("mhwi.quick.invalid_ctc_id").format(
                    slot=slot.upper(), n=exc.values["name"])) from exc
            raise ValueError(T("mhwi.quick.incomplete").format(path=path.name)) from exc
        except (ValueError, struct.error) as exc:
            raise ValueError(T("mhwi.quick.incomplete").format(path=path.name)) from exc
        if wide:
            self.extended_slots.add(slot)
        elif slot in {"arm", "wst", "leg"} and high:
            self.part_slots.add(slot)

    def write_physics_note(self):
        """Publish only when a runtime is needed. No local paths or player data."""
        if not (self.extended_slots or self.part_slots):
            return
        lines = [T("mhwi.quick.note_title"), ""]
        if self.part_slots:
            slots = ", ".join(s.upper() for s in sorted(self.part_slots))
            lines.extend([T("mhwi.quick.note_part").format(slots=slots), ""])
        if self.extended_slots:
            pairs = ", ".join(f"{s.upper()} ({s}.json)" for s in sorted(self.extended_slots))
            lines.extend([T("mhwi.quick.note_extended").format(slots=pairs),
                          T("mhwi.quick.note_restart"), ""])
        if self.extended_slots and self.part_slots:
            lines.append(T("mhwi.quick.note_both"))
        (self.stage / "MHWI-Physics.txt").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")

    def commit(self, archive=None):
        files = _manifest(self.stage)
        name = "." + self.root.name + ".mhwi-files.json"
        record = _inside(self.root.parent, name)
        prev, doc = {}, {}
        if record.exists():
            doc = json.loads(record.read_text(encoding="utf-8"))
            if doc.get("format") != 1 or doc.get("folder") != self.root.name or not isinstance(doc.get("files"), dict):
                raise ValueError(T("mhwi.quick.path").format(path=record))
            prev = doc["files"]
        # Old exports (before ownership was recorded) may carry an obsolete
        # rig or runtime profile even when the new export uses blank slots.
        for subtree in ("nativePC/pl", "nativePC/plugins/MHWI-ExtendedBones"):
            for f in (self.root / subtree).rglob("*"):
                if not f.is_file() or f.suffix.lower() not in {".mod3", ".ctc", ".ccl", ".mrl3", ".evhl", ".json"}:
                    continue
                key = f.relative_to(self.root).as_posix()
                if key not in prev and key not in files:
                    raise ValueError(T("mhwi.quick.edited").format(path=f))
        items = []
        for key in sorted(prev.keys() | files.keys()):
            target = _managed(self.root, key)
            if target.exists():
                actual = _hash(target)
                if actual == files.get(key):
                    continue
                if actual != prev.get(key):
                    raise ValueError(T("mhwi.quick.edited").format(path=target))
            elif key not in files:
                continue
            items.append((self.stage / key if key in files else None, target))
        archive_record = dict(doc.get("archives", {}))
        if archive:
            archive = Path(archive)
            target = _inside(self.root.parent, archive.name)
            if target.exists() and _hash(target) != doc.get("archives", {}).get(archive.name):
                raise ValueError(T("mhwi.quick.edited").format(path=target))
            archive_record[archive.name] = _hash(archive)
            _verify_zip(archive, self.root.name, files)
            items.append((archive, _inside(self.root.parent, archive.name)))
        pending = self.tmp / "files.json"
        pending.write_text(json.dumps(dict(format=1, folder=self.root.name, files=files, archives=archive_record),
                                      ensure_ascii=False, indent=2), encoding="utf-8")
        items.append((pending, record))
        undo = []
        try:
            for i, (src, dest) in enumerate(items):
                dest.parent.mkdir(parents=True, exist_ok=True)
                old = None
                if dest.exists():
                    if not dest.is_file():
                        raise IsADirectoryError(str(dest))
                    old = self.tmp / ("old-%d" % i)
                    os.replace(dest, old)
                undo.append((dest, old))
                if src is not None:
                    os.replace(src, dest)
            # Detect changes to the paired config or binaries during publication.
            for key, digest in files.items():
                if _hash(self.root / key) != digest:
                    raise ValueError(T("mhwi.quick.incomplete").format(path=key))
        except BaseException:
            for dest, old in reversed(undo):
                try:
                    if old is None:
                        dest.unlink(missing_ok=True)
                    else:
                        os.replace(old, dest)
                except OSError:
                    self.keep = True
            if self.keep:
                raise RuntimeError(T("mhwi.extended.err_rollback").format(folder=self.tmp))
            raise
        self.committed = True
        return self.root.parent / archive.name if archive else None


@contextmanager
def session(root):
    current = _active.get()
    if current is not None:
        if current.root != Path(root).resolve():
            raise ValueError(T("mhwi.quick.path").format(path=root))
        yield current
        return
    output = Output(root)
    token = _active.set(output)
    try:
        yield output
    finally:
        _active.reset(token)
        try:
            if not output.committed:
                _restore_materials(output.material_changes)
        finally:
            if not output.keep:
                shutil.rmtree(output.tmp, ignore_errors=True)


def _restore_materials(changes):
    import bpy
    for col, saved, created in reversed(changes):
        for obj in created:
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except ReferenceError:
                pass  # already removed by Blender
        try:
            for key, value in saved.items():
                if value is not None:
                    col[key] = value
                elif key in col:
                    del col[key]
        except ReferenceError:
            pass


@contextmanager
def material_changes(mesh_col, materials, keys):
    """Track only records created during generation, never later scene additions."""
    current = _active.get()
    if current is None:
        yield
        return
    saved = {key: mesh_col.get(key) for key in keys}
    before = set(materials.all_objects)
    try:
        yield
    finally:
        created = [obj for obj in materials.all_objects
                   if obj not in before and obj.get("~TYPE") == "MHW_MRL3_MATERIAL"]
        current.material_changes.append((mesh_col, saved, created))


def material_folder(root):
    current = _active.get()
    if current is None:
        return root
    if current.root != Path(root).resolve():
        raise ValueError(T("mhwi.quick.path").format(path=root))
    current.fresh_textures = True
    return str(current.stage)


def retain_textures(paths):
    """Reuse previously exported textures when restoring just the missing materials."""
    out = _active.get()
    if out is None:
        return
    for name in paths:
        src = Path(name).resolve()
        if not src.is_relative_to(out.root / "nativePC") or src.suffix.lower() != ".tex":
            raise ValueError(T("mhwi.quick.path").format(path=name))
        dest = out.stage / src.relative_to(out.root)
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
        elif _hash(src) != _hash(dest):
            raise ValueError(T("mhwi.quick.edited").format(path=name))


def texture_paths(paths):
    current = _active.get()
    if current is None:
        return paths
    return [str(current.root / Path(p).relative_to(current.stage)) for p in paths]


@contextmanager
def bindings(scene, entry, output):
    from . import batch_export as be
    root_key = be.PROFILE.natives.root_key
    model = entry["id"]
    keys = [root_key]
    for slot, _, _ in be.MHWI_PARTS:
        keys.extend((be._blank_key(model, slot), be._ccl_key(model, slot)))
        keys.extend(be._bkey(model, slot, ft) for ft in be.REGULAR_FILE_TYPES)
    extra = [be._bkey(entry[part + "_id"], part, ft)
             for part, types in (("face", be.SP_FACE_FILE_TYPES), ("hair", be.SP_HAIR_FILE_TYPES))
             if entry.get(part + "_id") for ft in types]
    saved = {k: scene.get(k) for k in keys + extra}
    try:
        scene[root_key] = str(output.stage)
        for slot, _, _ in be.MHWI_PARTS:
            be.set_export_ccl(scene, model, slot, True)
        for k in extra:
            scene[k] = ""
        yield
    finally:
        for k, v in saved.items():
            if v is not None:
                scene[k] = v
            elif k in scene:
                del scene[k]


def verify_parts(scene, entry, parts, output):
    from . import batch_export as be, extended_export as ex
    model = entry["id"]
    root = str(output.stage)
    cfg = scene.mhw_suite_settings
    sp = cfg.mhwi_rank_tab == 'SP'
    genders = [None] if sp else be._resolve_genders(cfg.mhwi_gender)
    mask = entry.get("mask", "11111").ljust(5, '0')
    for slot, _, i in be.MHWI_PARTS:
        blank = be.get_blank(scene, model, slot)
        if mask[i] != '1' or not (slot in parts or blank):
            continue
        wide = not blank and ex.is_extended(parts[slot])
        exts = ["mod3"]
        if blank and not sp and slot == be.HELM_PART:
            exts.append("evhl")
        if not blank:
            exts.append("mrl3")
            if wide or be.get_binding(scene, model, slot, "ctc"):
                exts.extend(("ctc", "ccl"))
        for gender in genders:
            model_path = Path(be._make_sp_armor_filepath(root, model, slot, "mod3") if sp else
                              be._make_filepath(root, model, gender, slot, "mod3"))
            for ext in exts:
                path = model_path.with_suffix("." + ext)
                if not path.is_file() or not path.stat().st_size:
                    raise ValueError(T("mhwi.quick.incomplete").format(path=path.name))
            if wide:
                ex.verify_config(root, str(model_path), slot)
            if "ctc" in exts:
                output.check_physics(slot, model_path, wide)
