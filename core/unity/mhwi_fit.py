"""MHWI full-avatar import: Modular Avatar transforms and explicitly bound clothing."""
import math
import re


def outfit_transform(context, scope, made, body):
    """Place the imported FBX under its unpacked prefab wrapper exactly once."""
    from mathutils import Matrix, Quaternion, Vector
    from . import prefab_scene
    if len(scope.roots) != 1 or not prefab_scene.merge_armatures(scope):
        return
    root = scope.roots[0]
    if root.fbx is not None or not root.tf:
        return
    location, xyzw, scale = root.tf
    if not all(math.isfinite(x) for x in (*location, *xyzw, *scale)) or min(scale) <= 0:
        return
    # Merge constructs the new bones using a single uniform length scale.
    if max(scale) - min(scale) > 1e-5:
        return
    # Left-handed Y-up, as in unity.physics.Cm. Conjugate the rotation too.
    cm = Matrix(((-1, 0, 0), (0, 0, -1), (0, 1, 0))).to_4x4()
    local = Matrix.LocRotScale(Vector(location), Quaternion((xyzw[3], *xyzw[:3])), Vector(scale))
    fit = cm @ local @ cm.transposed()
    if max(abs(fit[i][j] - int(i == j)) for i in range(4) for j in range(4)) < 1e-6:
        return
    # An FBX already adapted to this avatar must not be moved a second time.
    # Only accept an offset which actually improves the shared head anchor.
    context.view_layer.update()
    anchors = []
    for arm in made:
        if arm.type != 'ARMATURE':
            continue
        for b in arm.data.bones:
            if b.name.lower() not in ("head", "頭"):
                continue
            parent = body.data.bones.get(b.name)
            if parent:
                a = arm.matrix_world @ b.head_local
                ref = body.matrix_world @ parent.head_local
                anchors.append(((a - ref).length, (fit @ a - ref).length))
    if not anchors or any(after + 1e-5 >= before for before, after in anchors):
        return
    for obj in made:
        if obj.parent not in made:
            obj.matrix_world = fit @ obj.matrix_world
    context.view_layer.update()


def clothing_defaults(body_meshes, scopes, obj_of, objects):
    """Neutralize old outfit morphs on a separate trunk, never on the face.

    A sync binding explicitly maps a clothing key to its body key. Restore
    a nonzero garment preset only if the active references agree. The caller
    then propagates the final body values through all the MA bindings.
    """
    from . import prefab_scene
    presets = {}
    outfits = set()
    for _, sc in scopes[1:]:
        for owner, binds in prefab_scene.blendshape_syncs(sc):
            renderer = next((c for c in owner.comps if c.kind.endswith("Renderer")), None)
            ob = objects.get(obj_of.get(id(renderer)))
            if ob is None or not ob.data.shape_keys:
                continue
            for ref, field, local in binds:
                src = body_meshes.get(ref.rsplit("/", 1)[-1])
                key = ob.data.shape_keys.key_blocks.get(local)
                if src is None or src is ob or not src.data.shape_keys or key is None:
                    continue
                if not src.data.shape_keys.key_blocks.get(field):
                    continue
                names = {g.name.lower() for g in src.vertex_groups}
                if not names.intersection(("hips", "pelvis", "下半身")) or not names.intersection(("spine", "chest", "上半身")):
                    continue
                if names.intersection(("lefteye", "righteye", "eye_l", "eye_r", "jaw", "左目", "右目")):
                    continue
                presets.setdefault(src, {}).setdefault(field, set()).add(float(key.value))
                outfits.add(ob)
    if not outfits:
        return
    selected = " ".join(node.lower() for (_, node), ob in objects.items() if ob not in body_meshes.values())
    garments = {"clothes": r"dress|coat|outer|shirt|tops?|corset|jacket|bodysuit|衣|裙",
                "sock": r"sock|stocking|tights|袜|靴下", "panty": r"pant[yie]|underwear|パンツ",
                "garters": r"garter|吊袜"}
    for src, links in presets.items():
        for key in list(src.data.shape_keys.key_blocks)[1:]:
            name = key.name.lower()
            match = re.fullmatch(r"(?:shrink_(\w+)_on|(\w+)_squeeze)", name)
            if match:
                label = match[1] or match[2]
                if label in garments and re.search(garments[label], selected):
                    continue
            values = links.get(key.name, set())
            value = next(iter(values)) if len(values) == 1 else 0.0
            key.slider_min = min(key.slider_min, value)
            key.slider_max = max(key.slider_max, value)
            key.value = value
