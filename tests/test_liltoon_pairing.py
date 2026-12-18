"""Quick make's lilToon pairing reads the FBX importer remaps (externalObjects in the
.fbx.meta): FBX material Body drawn with lilToon_Body.mat pairs through it, since the
names differ.  Checks the pattern against the layout Unity writes."""

import ast
import os
import re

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


def run():
    got = _remap_pattern().findall(META)
    assert got == [("Body", "76faef9787f5f4c47925b0154d4b9cf9"),
                   ("Body all", "62d27e6e434ffa14eaf1a6aaa1d875aa")], got
    crlf = _remap_pattern().findall(META.replace("\n", "\r\n"))
    assert [(n.strip(), g) for n, g in crlf] == got, crlf
    print("  liltoon pairing remaps          OK")


if __name__ == "__main__":
    run()
