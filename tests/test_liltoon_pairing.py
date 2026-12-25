"""Quick make's lilToon pairing reads the FBX importer remaps (externalObjects in the
.fbx.meta): FBX material Body drawn with lilToon_Body.mat pairs through it, since the
names differ.  Checks the pattern against the layout Unity writes."""

import ast
import os
import re
import tempfile
from types import SimpleNamespace
from pathlib import Path

import _harness

META = """ModelImporter:
  serializedVersion: 22200
  externalObjects:
  - first:
      type: UnityEngine:Material
      assembly: UnityEngine.CoreModule
      name: Body
    second: {fileID: 2100000, guid: 76faef9787f5f4c47925b0154d4b9cf9, type: 2}
  - first:
      type: UnityEngine:Material
      assembly: UnityEngine.CoreModule
      name: Body all
    second: {fileID: 2100000, guid: 62d27e6e434ffa14eaf1a6aaa1d875aa, type: 2}
  - first:
      type: UnityEngine:Texture2D
      assembly: UnityEngine.CoreModule
      name: Hair
    second: {fileID: 2800000, guid: 46dd403590333044181618adf4e44cf4, type: 3}
  materials:
"""


def _remap_pattern():
    path = os.path.join(_harness.ROOT, "core", "liltoon", "pipeline.py")
    tree = ast.parse(open(path, encoding="utf-8").read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "_REMAP":
            call = node.value
            return re.compile(*[ast.literal_eval(a) for a in call.args])
    raise AssertionError("_REMAP not found in core/liltoon/pipeline.py")


def _split_slots(lp):
    import importlib
    import fake_bpy
    fake_bpy.install()
    preview = importlib.import_module("pair_test.unity.preview_materials")

    class Material(dict):
        __hash__ = object.__hash__
        __eq__ = object.__eq__
        __ne__ = object.__ne__

        def __init__(self, name):
            super().__init__()
            self.name = name

        def copy(self):
            return Material(self.name + ".001")

    def mesh(order):
        return SimpleNamespace(material_slots=[SimpleNamespace(material=m) for m in mats],
                               data=SimpleNamespace(polygons=[SimpleNamespace(material_index=i) for i in order]))

    mats = [Material("UV2"), Material("UV6")]
    a, b = mesh([1, 1, 0]), mesh([0])
    wanted = {"file": {"A": SimpleNamespace(materials={0: "a", 1: "b"}),
                       "B": SimpleNamespace(materials={0: "c"})}}
    src = SimpleNamespace(guids={}, model_materials=lambda path: {})
    slotless = SimpleNamespace(material_slots=[], data=SimpleNamespace(polygons=[1], materials=[]))
    wanted["file"]["Clip"] = SimpleNamespace(materials={0: "a"})
    preview.bind_slots({("file", "Clip"): slotless, ("file", "A"): a, ("file", "B"): b}, wanted, src)
    assert slotless.data.materials[0] is mats[1]
    split = b.material_slots[0].material
    assert [m[lp.SLOT_GUID] for m in mats] == ["b", "a"]
    assert split[lp.SLOT_GUID] == "c" and split.name == "UV2_slot1"
    assert b.material_slots[1].material is mats[1]


def _slot_precedence():
    _harness._pkg("pair_test", os.path.join(_harness.ROOT, "core"))
    lp = _harness.load("pair_test.liltoon.pipeline", "core/liltoon/pipeline.py")
    _split_slots(lp)
    with tempfile.TemporaryDirectory() as root:
        for name, guid in (("UV2_Base", "a"), ("UV2_Base_Lace", "b"), ("UV2", "c")):
            p = Path(root) / (name + ".mat")
            p.write_text("Material:\n  m_Name: " + name +
                         "\n  m_Floats:\n  - _lilToonVersion: 44\n", encoding="utf8")
            Path(str(p) + ".meta").write_text("guid: " + guid * 32, encoding="utf8")
        src = lp.open_sources([root])
        src.renderer_remaps = lambda paths: {"UV2": {"a" * 32, "b" * 32}}
        src.prefab_assets = lambda p: (set(), {})
        src.model_remaps = lambda paths: {"UV2": {os.path.normcase(str(Path(root) / "UV2.mat"))}}
        bindings = {"UV2": "a" * 32, "UV2_slot1": "b" * 32, "Unknown": "d" * 32}
        pairs, report = lp.pair(list(bindings), src, ["outfit.prefab"], bindings)
        assert {k: v["name"] for k, v in pairs.items()} == {"UV2": "UV2_Base", "UV2_slot1": "UV2_Base_Lace"}
        assert report["unmatched"] == ["Unknown"]
        pairs, report = lp.pair(["UV2"], src, ["outfit.prefab"])
        assert not pairs and len(report["ambiguous"]["UV2"]) == 2


def run():
    _slot_precedence()
    got = _remap_pattern().findall(META)
    assert got == [("Body", "76faef9787f5f4c47925b0154d4b9cf9"),
                   ("Body all", "62d27e6e434ffa14eaf1a6aaa1d875aa")], got
    crlf = _remap_pattern().findall(META.replace("\n", "\r\n"))
    assert [(n.strip(), g) for n, g in crlf] == got, crlf
    print("  liltoon pairing remaps          OK")


if __name__ == "__main__":
    run()
