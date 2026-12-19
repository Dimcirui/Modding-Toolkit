"""Merged Unity source warnings, without Blender or texture conversion."""

import importlib
import io
import os
import tarfile
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import _harness

_harness._pkg("source_test", os.path.join(_harness.ROOT, "core"))
check = importlib.import_module("source_test.liltoon.source_check").check_sources
with_hints = importlib.import_module("source_test.liltoon.source_check").check_with_hints
pipeline = importlib.import_module("source_test.liltoon.pipeline")
with patch.dict("sys.modules", bpy=SimpleNamespace(path=os.path)):
    preview = importlib.import_module("source_test.unity.preview_materials")

MAT, MAIN, MASK, UNUSED = (c * 32 for c in "abcd")


def package(path, guid, name, data):
    with tarfile.open(path, "w:gz") as archive:
        for part, blob in (("asset", data), ("pathname", name.encode())):
            info = tarfile.TarInfo(guid + "/" + part)
            info.size = len(blob)
            archive.addfile(info, io.BytesIO(blob))
    return str(path)


def material(main):
    return f"""Material:
  m_Name: Dress
  m_SavedProperties:
    m_TexEnvs:
    - _MainTex:
        m_Texture: {{fileID: 2800000, guid: {main}, type: 3}}
    - _BumpMap:
        m_Texture: {{fileID: 2800000, guid: {MASK}, type: 3}}
    - _AlphaMask:
        m_Texture: {{fileID: 2800000, guid: {UNUSED}, type: 3}}
    - _EmissionMap:
        m_Texture: {{fileID: 0}}
    m_Floats:
    - _AlphaMaskMode: 0
    - _UseBumpMap: 1
"""


def check_moved_image(root):
    old = SimpleNamespace(source="FILE", packed_file=None, size=(0, 0), filepath=str(root / "face.psd"))
    node = SimpleNamespace(type="TEX_IMAGE", image=old)
    mat = SimpleNamespace(node_tree=SimpleNamespace(nodes=[node]))
    found = SimpleNamespace(size=(4096, 4096))
    a, b = root / "A" / "face.psd", root / "B" / "face.psd"
    for path in (a, b):
        path.parent.mkdir()
        path.touch()
    src = SimpleNamespace(guids={MAIN: str(a), MASK: str(b)})
    with patch.object(preview, "_load", return_value=found) as load:
        preview._restore_images(mat, src, {})
        assert node.image is old and not load.called
        del src.guids[MASK]
        preview._restore_images(mat, src, {})
        load.assert_called_once_with(str(a))
        assert node.image is found


def run():
    with tempfile.TemporaryDirectory() as tmp, patch.object(pipeline, "cache_root", return_value=tmp):
        root = Path(tmp)
        check_moved_image(root)
        model, textures = root / "Model", root / "Textures"
        model.mkdir()
        textures.mkdir()
        prefab = model / "Dress.prefab"
        prefab.write_text(f"""%YAML 1.1
--- !u!137 &1
SkinnedMeshRenderer:
  m_Materials:
  - {{fileID: 2100000, guid: {MAT}, type: 2}}
  - {{fileID: 2100000, guid: {MAT}, type: 2}}
  - {{fileID: 0}}
""", encoding="utf8")
        mats = package(root / "Dress.unitypackage", MAT, "Assets/Dress.mat", material(MAIN).encode())
        main = package(root / "Albedo.unitypackage", MAIN, "Assets/main.png", b"pixels")
        mask = textures / "normal.png"
        Path(str(mask) + ".meta").write_text("guid: " + MASK, encoding="utf8")
        paths = [str(model)]
        assert check(paths) == {"material": {MAT: "Dress.prefab"}}
        assert with_hints(paths)["suggestions"] == {mats: 1}
        paths += [mats, str(textures)]
        assert set(check(paths)) == {"main", "aux"}  # metadata without the actual file
        normals = package(root / "Bump.unitypackage", MASK, "Normal.png", b"pixels")
        assert not check(paths + [main, normals])
        assert not with_hints(paths + [main, normals])
        mask.write_bytes(b"pixels")
        assert check(paths) == {"main": {MAIN: "Dress · _MainTex"}}
        assert not check(paths + [main])
        assert not check([main] + paths, [str(prefab)])
        assert not check([str(textures), main])
        assert "main" in check(paths)
        duplicate = package(root / "Copy.unitypackage", MAIN, "Copy.png", b"pixels")
        conflict = package(root / "Conflict.unitypackage", MAIN, "Conflict.png", b"different")
        assert not check(paths + [main, duplicate])
        assert set(check(paths + [main, conflict])) == {"conflict"}
        # A same-named material in an unused variant must not taint the selected one.
        (model / "Dress.mat").write_text(material(UNUSED), encoding="utf8")
        assert "main" in check(paths + [main])
        assert not check(paths + [main], [str(prefab)])
        project = root / "Project"
        assets = project / "Assets"
        (project / "ProjectSettings").mkdir(parents=True)
        (project / "Library").mkdir()
        (project / "Library" / prefab.name).write_bytes(prefab.read_bytes())
        deep = assets / "Renamed" / "Airi"
        deep.mkdir(parents=True)
        moved = deep / prefab.name
        moved.write_bytes(prefab.read_bytes())
        folder = deep.parent / "Shared"
        folder.mkdir()
        (folder / "Dress.mat.meta").write_text("guid: " + MAT)
        assert "suggestions" not in with_hints([str(deep)])
        (folder / "Dress.mat").write_text(material(MAIN))
        assert with_hints([str(deep)])["suggestions"] == {str(folder): 1}
        assert set(with_hints([str(deep), str(folder)])) == {"main", "aux"}
        src = pipeline.open_resolved_sources([str(project), str(assets)])
        assert src.roots == [str(assets)] and src.prefabs() == [str(moved)]
        assert not with_hints([str(project), main, normals])
        (folder / "Dress.mat").rename(deep.parent / "Dress.mat")
        (folder / "Dress.mat.meta").rename(deep.parent / "Dress.mat.meta")
        assert with_hints([str(deep)])["suggestions"] == {str(deep.parent): 1}
        assert pipeline.open_resolved_sources([str(deep), str(deep.parent)]).prefabs() == [str(moved)]
        print("  merged dependency check OK")


if __name__ == "__main__":
    run()
