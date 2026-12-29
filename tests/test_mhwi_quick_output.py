"""Check transactional MHWI direct exports in disposable directories."""
import os
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch
from types import SimpleNamespace
import zipfile

import _harness


_harness.setup()
q = _harness.load("mtk.games.mhwi.quick_output", "games/mhwi/quick_output.py")

ARM = "nativePC/pl/f_equip/pl026_0000/arm/mod/f_arm026_0000."
BODY = ARM.replace("arm", "body")
CFG = "nativePC/plugins/MHWI-ExtendedBones/arm.json"
TEX = "nativePC/A/B/M_CAP.tex"


def snapshot(root):
    return {f.relative_to(root).as_posix(): f.read_bytes() for f in root.rglob("*") if f.is_file()}


def emit(root, version, blank=False, bad=False):
    with q.session(root) as out:
        for k in [BODY + "mod3", BODY + "mrl3", ARM + "mod3", TEX]:
            p = out.stage / k
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"MHWKEYS" + version)
        if not blank:
            for k in [ARM + "ctc", ARM + "mrl3", ARM + "ccl", CFG]:
                p = out.stage / k
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(version)
        assert len(out.requirements([1], True)) == 3
        with q.session(root) as nested:
            assert nested is out
            assert q.material_folder(root) == str(out.stage)
            assert q.texture_paths([out.stage / TEX]) == [str(root / TEX)]
            out.textures([root / TEX])
        z = shutil.make_archive(str(out.stage.parent / "release"), "zip", out.stage.parent, root.name)
        if bad:
            with zipfile.ZipFile(z, "a") as f:
                f.writestr("foreign", b"old")
        return out.commit(z)


def run():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory).resolve()
        root = base / "Sølv"
        root.mkdir()
        (root / "notes.txt").write_bytes(b"private")
        z = emit(root, b"old")
        before = snapshot(base)
        try:
            emit(root, b"new", True, True)
        except ValueError:
            pass
        else:
            raise AssertionError("bad ZIP accepted")
        assert before == snapshot(base)
        original = os.replace
        for fail in [root / (BODY + "mod3"), z, base / ('.' + root.name + '.mhwi-files.json')]:
            def flaky(s, t):
                if t == fail and not s.name.startswith("old-"):
                    raise PermissionError(str(t))
                return original(s, t)
            with patch.object(os, 'replace', flaky):
                try:
                    emit(root, b"new", True)
                except PermissionError:
                    pass
                else:
                    raise AssertionError("replace failure ignored")
            assert before == snapshot(base), fail
        (root / CFG).write_bytes(b"user")
        saved = snapshot(base)
        try:
            emit(root, b"new", True)
        except ValueError:
            pass
        else:
            raise AssertionError("changed JSON dropped")
        assert saved == snapshot(base)
        (root / CFG).write_bytes(b"old")
        z = emit(root, b"new", True)
        assert not any((root / k).exists() for k in [CFG, ARM + "ctc", ARM + "ccl", ARM + "mrl3"])
        assert (root / "notes.txt").read_bytes() == b"private"
        with zipfile.ZipFile(z) as f:
            assert set(i.filename for i in f.infolist() if not i.is_dir()) == {
                root.name + "/" + k for k in (BODY + "mod3", BODY + "mrl3", ARM + "mod3", TEX)}
        print("PASS publication, stale ARM, manual changes, ZIP validation, nested TEX, rollback at three steps")


    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve() / "new"
        root.mkdir()
        original = {"sig": "old", "tex": "retained", "collection": "edited"}
        state = original.copy()
        materials = SimpleNamespace(all_objects=[])
        with q.session(root):
            q.material_folder(root)
            with q.material_changes(state, materials, (*state, "fallback")):
                state.update(sig="new", tex="new", collection="generated", fallback="missing")
        assert state == original
        with q.session(root):
            with q.material_changes(state, materials, state):
                state.update(sig="published")
            emit(root, b"published")
        assert state["sig"] == "published"

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve() / "new"
        authored = root / (BODY + "mrl3")
        authored.parent.mkdir(parents=True)
        authored.write_bytes(b"artist")
        try:
            emit(root, b"new")
        except ValueError:
            pass
        else:
            raise AssertionError("first-run overwrite")
        assert authored.read_bytes() == b"artist"
        print("PASS cached texture abort and initial manual-file protection")

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve() / "repair"
        root.mkdir()
        folder = root / TEX
        folder.parent.mkdir(parents=True)
        folder.write_bytes(b"original")
        with q.session(root) as out:
            q.material_folder(root)
            q.retain_textures([folder])
            assert (out.stage / TEX).read_bytes() == b"original"
            (out.stage / TEX).write_bytes(b"different")
            try:
                q.retain_textures([folder])
            except ValueError:
                pass
            else:
                raise AssertionError("changed TEX replaced")
        print("PASS targeted material texture repair")


if __name__ == "__main__":
    run()
    print("PASS")
