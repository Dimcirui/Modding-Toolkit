"""Regenerate assets/reference_skeletons/<game>/<stem>.bones.json from each .fbx.

    blender.exe -b --factory-startup -noaudio --python tests/blender_dump_reference_bones.py

The sidecar is what the port's preflight reads, so the dialog can show the same bone
mapping and loss list the run will produce without importing the reference into the
user's scene.  Imported the way core.ref_skeleton.import_reference_armature does
(plain bpy.ops.import_scene.fbx); heads are world space, metres, in the frame the
run sees.  The run checks the imported reference against the sidecar and refuses on
a mismatch, so regenerate after replacing an .fbx.
"""
import json
import os

import bpy

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "assets", "reference_skeletons")
for game in sorted(os.listdir(ROOT)):
    folder = os.path.join(ROOT, game)
    for fname in sorted(os.listdir(folder)):
        if not fname.lower().endswith(".fbx"):
            continue
        before = set(bpy.data.objects)
        bpy.ops.import_scene.fbx(filepath=os.path.join(folder, fname))
        new = [o for o in bpy.data.objects if o not in before]
        arm = next(o for o in new if o.type == 'ARMATURE')
        bpy.context.view_layer.update()
        mw = arm.matrix_world
        bones = [[b.name, b.parent.name if b.parent else "",
                  [round(v, 6) for v in (mw @ b.head_local)]] for b in arm.data.bones]
        out = {"format": "mtk-reference-bones", "version": 1, "source": fname,
               "frame": "world space after import_scene.fbx, metres",
               "bones": bones}
        path = os.path.join(folder, os.path.splitext(fname)[0] + ".bones.json")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
            f.write("\n")
        for o in new:
            bpy.data.objects.remove(o, do_unlink=True)
        print("WROTE", path, len(bones))
