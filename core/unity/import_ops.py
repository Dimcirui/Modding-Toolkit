"""Quick make's first step for Unity models: import what the avatar shows.

Inputs, from the mod workspace: the Unity sources (unitypackages or folders), the
avatar prefab (or the one found in them) and any outfit prefabs (an outfit
package's prefab, put on the avatar with Modular Avatar).  Every mesh those
prefabs show is imported with the settings the VRChat port needs (binary FBX,
the importer's bone axes and leaf bones kept), then:

* only the meshes ticked in the workspace's list are kept.  The list holds every
  mesh of the avatar and the outfits, the ones shown by default ticked (a prop
  switched off, another variant's piece start unticked).  The avatar's own
  clothes under an outfit are for a person to untick: Unity users switch them off
  by hand and nothing in the prefab says so;
* blend shape weights the prefabs set go on the shape keys, and Modular Avatar
  Blendshape Sync copies the body's values to the outfit;
* every other armature is merged into the avatar's (``armature_merge``);
* optionally, physics chains no kept mesh is weighted to are removed (``chain_cull``).

The armature records where it came from (``mtk_unity_source``) for later steps.
"""

import json
import os
import re
from contextlib import contextmanager

import bpy

from ..i18n import T
from . import armature_merge, chain_cull, fbx_tree, prefab_scene

#: VRC Avatar Descriptor's script (SDK3); marks the avatar prefab among the others
AVATAR_DESCRIPTOR = "67cc4cb7839cd3741b63733d5adf0442"
KEY_SOURCE = "mtk_unity_source"
KEY_BASIS = "mtk_unity_basis"
KEY_OWNER = "mtk_unity_instance"
KEY_RENDERER = "mtk_unity_renderer"
KEY_MESH = "mtk_unity_mesh"
_SUFFIX = re.compile(r"\.\d{3,}$")


class UnityMeshToggle(bpy.types.PropertyGroup):
    """One mesh in the workspace's list: imported or not."""
    name: bpy.props.StringProperty()
    key: bpy.props.StringProperty()          # "<FBX path>|<mesh node>"
    source: bpy.props.StringProperty()       # the prefab it comes from, for the list's headings
    prefab: bpy.props.StringProperty()       # full identity even when two headings match
    keep: bpy.props.BoolProperty(default=True)


# ── sources and prefab lists ────────────────────────────────────────────────

_cache = {}


def sources_of(ws):
    """The workspace's opened sources, kept while the list and the files are unchanged."""
    from ..liltoon.ops import source_paths
    from ..liltoon.pipeline import open_sources, bpy_path
    paths = tuple(source_paths(ws))
    key = tuple((p, os.path.getmtime(bpy_path(p)) if os.path.exists(bpy_path(p)) else 0) for p in paths)
    hit = _cache.get("sources")
    if hit is None or hit[0] != key:
        _cache.clear()
        _cache["sources"] = (key, open_sources(paths))
    return _cache["sources"][1]


def _prefabs_with(sources, marker):
    out = []
    for p in sources.prefabs():
        try:
            with open(p, encoding="utf-8", errors="ignore") as f:
                if marker in f.read():
                    out.append(p)
        except OSError:
            continue
    return out


def avatar_prefabs(sources):
    return _prefabs_with(sources, AVATAR_DESCRIPTOR)


def outfit_prefabs(sources):
    """Prefabs carrying Modular Avatar's Merge Armature."""
    return _prefabs_with(sources, "\n  mergeTarget:")


def label(sources, path):
    """``Assets/...`` path of a prefab inside the sources, for lists."""
    for r in sources.roots:
        try:
            rel = os.path.relpath(path, r)
        except ValueError:
            continue
        if not rel.startswith(".."):
            return rel.replace("\\", "/")
    return os.path.basename(path)


# ── import ──────────────────────────────────────────────────────────────────

def _asset_path(guids):
    def get(guid):
        hit = guids.get(guid)
        if hit is None:
            return None
        return hit[0] if isinstance(hit, tuple) else hit
    return get


def _layer_of(layer, collection):
    if layer.collection == collection:
        return layer
    for child in layer.children:
        hit = _layer_of(child, collection)
        if hit is not None:
            return hit
    return None


@contextmanager
def _preserve_skin_roots(path):
    """Adapt just this import, keeping Blender's normal paths and FBX settings."""
    try:
        from io_scene_fbx import parse_fbx
    except ImportError:  # another implementation of the import operator
        yield
        return

    # The legacy operator parses internally, with no tree callback. Limit the
    # hook to this path and restore it even on cancellation or an import error.
    original = parse_fbx.parse
    expected = os.path.normcase(os.path.abspath(path))

    def parse(filepath, *args, **kwargs):
        root, version = original(filepath, *args, **kwargs)
        if os.path.normcase(os.path.abspath(filepath)) == expected:
            fbx_tree.restore_skin_roots(root)
        return root, version

    parse_fbx.parse = parse
    try:
        yield
    finally:
        parse_fbx.parse = original


def _import_fbx(context, path, collection):
    """Objects the importer made, imported into *collection*."""
    view = context.view_layer
    before = set(bpy.data.objects)
    prev = view.active_layer_collection
    layer = _layer_of(view.layer_collection, collection)
    if layer is not None:
        view.active_layer_collection = layer
    try:
        with _preserve_skin_roots(path):
            result = bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=False,
                                              ignore_leaf_bones=False)
    finally:
        view.active_layer_collection = prev
    made = [o for o in bpy.data.objects if o not in before]
    if 'FINISHED' not in result or not made:
        raise ValueError(T("core.unity.fbx_failed").format(path=path))
    return made


def _by_node(objects, nodes):
    """``{mesh node name: object}`` (Blender's ``.001`` ignored); names several nodes share are left out."""
    names = [n.name for n in nodes if n.is_mesh]
    unique = {n for n in names if names.count(n) == 1}
    out, dup = {}, sorted(set(names) - unique)
    for ob in objects:
        if ob.type != 'MESH':
            continue
        name = ob.name if ob.name in unique else _SUFFIX.sub("", ob.name)
        if name in unique:
            out[name] = ob
    return out, dup


def _set_weights(ob, weights):
    keys = ob.data.shape_keys
    if keys is None:
        return 0
    n = 0
    for i, w in weights.items():
        if i + 1 < len(keys.key_blocks):
            kb = keys.key_blocks[i + 1]
            v = w / 100.0
            if v > kb.slider_max:
                kb.slider_max = v
            kb.value = v
            n += 1
    return n


def _remove(ob):
    data = ob.data
    bpy.data.objects.remove(ob, do_unlink=True)
    if data is not None and data.users == 0:
        bpy.data.meshes.remove(data)


def _unused_outfit_bones(arm, scope):
    """Bones whose entire subtree is absent from the unpacked prefab and skin."""
    present = {go.name for go in scope.objects.values()}
    absent = set(arm.data.bones.keys()) - present
    if absent:
        present.update(chain_cull.weighted_bones(arm))
        for bone in arm.data.bones:
            if bone.name in present:
                absent.discard(bone.name)
                absent.difference_update(p.name for p in bone.parent_recursive)
    return absent


def mesh_key(path, node):
    return os.path.normcase(os.path.abspath(path)) + "|" + node


def mesh_entries(sources, avatar, outfits=(), *, shared_keys=None):
    """Mesh key, display name, prefab label, default visibility and source prefab."""
    reader = prefab_scene.Reader(_asset_path(sources.guids))
    out, seen = [], set()
    for p in [avatar] + list(outfits):
        sc = reader.read(p)
        label = sc.roots[0].name if sc.roots else os.path.splitext(os.path.basename(p))[0]
        for path, node, _c, live in prefab_scene.all_meshes(sc, reader):
            key = mesh_key(path, node)
            if key not in seen:
                seen.add(key)
                out.append((key, node, label, live, p))
            elif shared_keys is not None:
                # The importer has only one tick per (FBX, node) across all prefabs.
                shared_keys.add(key)
    return out


def resolve_avatar(ws, sources):
    """The workspace's avatar prefab, or the one avatar prefab in the sources; else None."""
    if ws.liltoon_prefab.strip():
        return bpy.path.abspath(ws.liltoon_prefab)
    found = avatar_prefabs(sources)
    return found[0] if len(found) == 1 else None


def outfit_paths(ws):
    return [bpy.path.abspath(o.path) for o in ws.unity_outfits if o.path.strip()]


def fill_mesh_list(ws, sources):
    """Refill the workspace's mesh list from its avatar and outfits, keeping the ticks
    of meshes already listed.  Empties it when there is no avatar to read."""
    avatar = resolve_avatar(ws, sources)
    entries = mesh_entries(sources, avatar, outfit_paths(ws)) if avatar is not None else []
    set_mesh_entries(ws, entries)


def set_mesh_entries(ws, entries):
    """Commit a complete scan only after all source prefabs were read successfully."""
    old = {m.key: m.keep for m in ws.unity_meshes}
    ws.unity_meshes.clear()
    for key, name, label, live, prefab in entries:
        m = ws.unity_meshes.add()
        m.key, m.name, m.source, m.keep = key, name, label, old.get(key, live)
        m.prefab = prefab


def refresh_mesh_list(op, ws):
    """``fill_mesh_list`` after a change of avatar or outfits; problems become a warning."""
    try:
        fill_mesh_list(ws, sources_of(ws))
    except Exception as e:                           # unreadable prefab or source: the import reports it
        ws.unity_meshes.clear()
        op.report({'WARNING'}, str(e))


def import_unity(context, sources, avatar, outfits=(), ticks=None, cull=False, require_armature=False,
                 *, base=None, mhwi=False):
    """Import the meshes of *avatar* and *outfits* (prefab paths) that are ticked:
    *ticks* maps ``mesh_key`` to a bool; a mesh it does not list (or no *ticks*)
    follows its default.  *cull*: remove the physics chains left without weight.
    Returns a report dict."""
    rep = dict(models=[], unticked=[], weights=0, synced=0, ambiguous=[], ascii=[], notes={},
               merged=[], armature=None, collection=None, culled=([], 0, []))
    # An error can occur even after the body received its source record.
    # Do not let a retry resume a half-imported avatar.
    before = set(bpy.data.objects)
    selected, active = list(context.selected_objects), context.view_layer.objects.active
    try:
        _import_models(context, sources, avatar, outfits, ticks, cull, require_armature, rep, base, mhwi)
        if require_armature and rep["models"] and rep["armature"] is None:
            raise ValueError(T("core.unity_flow.no_armature"))
    except Exception:
        coll = rep["collection"]
        if coll is not None:
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            for ob in list(coll.all_objects):
                if ob not in before:
                    bpy.data.objects.remove(ob, do_unlink=True)
            bpy.data.collections.remove(coll)
            for ob in selected:
                ob.select_set(True)
            context.view_layer.objects.active = active
        raise
    return rep


def _import_models(context, sources, avatar, outfits, ticks, cull, require_armature, rep, base, mhwi=False):
    notes = rep["notes"]
    reader = prefab_scene.Reader(_asset_path(sources.guids), notes, keep_cloth=mhwi)
    # Scope numbers are permanent instance IDs. On append leave the old
    # entries in place without reading their prefabs or importing their FBXs.
    previous = read_source(base)
    start = 1 + len(previous["outfits"]) if previous else 0
    scopes = [(p, prefab_scene.Scope() if k < start else reader.read(p))
              for k, p in enumerate([avatar, *outfits])]
    wanted = {}                                     # FBX path -> {node: renderer}
    owner_of = {}                                   # FBX path -> index in scopes that first showed it
    obj_of = {}                                     # id(renderer) -> (FBX path, node)
    for k, (_p, sc) in enumerate(scopes):
        for path, node, rend, live in prefab_scene.all_meshes(sc, reader):
            if (path, node) in obj_of.values():
                continue                             # listed by an earlier prefab
            obj_of[id(rend)] = (path, node)
            if not (ticks or {}).get(mesh_key(path, node), live):
                continue
            wanted.setdefault(path, {}).setdefault(node, rend)
            owner_of.setdefault(path, k)
    av_paths = [p for p in wanted if owner_of[p] == 0]
    if not av_paths and not previous:
        return
    if previous:
        for k, (path, _) in enumerate(scopes[start:], start):
            if k not in owner_of.values():
                raise ValueError(T("core.unity_flow.empty_outfit").format(path=path))
    if require_armature:
        ascii_files = [os.path.basename(p) for p in wanted if not fbx_tree.is_binary_fbx(p)]
        if ascii_files:
            raise ValueError(T("core.unity.ascii_fbx").format(names=", ".join(ascii_files)))
    root_models = {o.fbx.path for o in scopes[0][1].roots if o.fbx is not None}
    primary = previous["fbx"] if previous else max(av_paths, key=lambda p: (p in root_models, len(wanted[p])))
    root = scopes[0][1].roots[0].name if scopes[0][1].roots else os.path.splitext(os.path.basename(avatar))[0]
    coll = rep["collection"] = bpy.data.collections.new(root)
    context.scene.collection.children.link(coll)
    objects, arms = {}, {}                          # (path, node) -> mesh object; path -> armatures
    ids = {}
    for k, (_, sc) in enumerate(scopes):
        for fid, comp in sc.comps.items():
            ids.setdefault(comp, f"{k}:{fid}")
    for path in sorted(wanted, key=lambda p: (p != primary, owner_of[p])):
        if not fbx_tree.is_binary_fbx(path):
            rep["ascii"].append(os.path.basename(path))
            continue
        made = _import_fbx(context, path, coll)
        if mhwi and owner_of[path] and len(arms.get(primary, ())) == 1:
            from .mhwi_fit import outfit_transform
            outfit_transform(context, scopes[owner_of[path]][1], made, arms[primary][0])
        rep["models"].append(os.path.basename(path))
        nodes = reader._load(path)[0]
        by_node, dup = _by_node(made, nodes)
        rep["ambiguous"] += dup
        for node, ob in by_node.items():
            rend = wanted[path].get(node)
            if rend is None:
                rep["unticked"].append(ob.name)
                _remove(ob)
                continue
            objects[(path, node)] = ob
            ob[KEY_OWNER] = owner_of[path]
            ob[KEY_MESH] = mesh_key(path, node)
            ob[KEY_RENDERER] = ids.get(rend, f"{owner_of[path]}:{ob[KEY_MESH]}")
            if mhwi and rend.owner is not None:
                cloth = next((c for c in rend.owner.comps
                              if c.kind == "Cloth" and c.enabled and not c.removed), None)
                if cloth is not None:
                    ob["mtk_unity_cloth"] = cloth.text
            if require_armature and ob.data.polygons and not ob.data.uv_layers:
                # Some MatCap accessories never had UVs. RE requires UV0
                # even when the material only samples the view normal.
                ob.data.uv_layers.new(name="UVMap", do_init=False)
                notes[T("core.unity_flow.empty_uv").format(name=node)] = 1
            if rend.weights:
                rep["weights"] += _set_weights(ob, rend.weights)
        arms[path] = [o for o in made if _alive(o) and o.type == 'ARMATURE']
    # A multi-part prop can outnumber the avatar's visible meshes. Only
    # consider actual skeletons from the avatar, never an added outfit.
    candidates = [(p, arm) for p in av_paths for arm in arms.get(p, ()) if arm.data.bones]
    if not candidates and not previous:
        return

    # Resolve rules before choosing the body. In an unpacked avatar a coat
    # can have the same humanoid joints as the body plus many more bones.
    renderers, rules = {}, {}
    for path, found in arms.items():
        k = owner_of[path]
        for arm in found:
            renderers[arm] = [c for node, c in wanted[path].items()
                              if (ob := objects.get((path, node))) is not None and ob.find_armature() == arm]
            rules[arm] = prefab_scene.merge_armature_for(scopes[k][1], renderers[arm], outfit=k > 0)

    def rank(item):
        path, arm = item
        names = {b.name.casefold() for b in arm.data.bones}
        core = len(names.intersection(("hips", "spine", "chest", "neck", "head")))
        return path in root_models, core, rules[arm] is None, len(names), len(wanted[path])

    reserved = set()
    if previous:
        from mathutils import Matrix
        from .. import quick_make as qm
        body = bpy.data.objects.new("Unity outfit", base[KEY_BASIS].copy())
        coll.objects.link(body)
        body.matrix_world = Matrix(previous["basis_matrix"])
        body["mtk_unity_fit"] = list(base["mtk_unity_fit"])
        reserved.update(base.data.bones.keys())
        reserved.update(base[qm.KEY_REF].data.bones.keys())
        context.view_layer.update()
    else:
        primary, body = max(candidates, key=rank)
        if require_armature:
            # A linked data-block survives save/reopen without adding a second
            # visible rig. Never use the merged or retargeted rig as a template.
            body[KEY_BASIS] = body.data.copy()
            body[KEY_BASIS].name = body.name + " (Unity rest)"
    basis_matrix = [list(row) for row in body.matrix_world]
    rep["armature"] = body
    # Blendshape Sync: outfit shape keys follow the body's
    body_meshes = {node: ob for (path, node), ob in objects.items() if path == primary}
    if mhwi and not previous:
        from .mhwi_fit import clothing_defaults
        clothing_defaults(body_meshes, scopes, obj_of, objects)
    if previous:
        for ob in qm.mesh_collection_of(base[qm.KEY_REF]).all_objects:
            key = ob.get(KEY_MESH, "")
            if key.startswith(mesh_key(primary, "")) and ob.data.shape_keys:
                body_meshes[key.rsplit("|", 1)[-1]] = ob
    for _p, sc in scopes:
        for owner, binds in prefab_scene.blendshape_syncs(sc):
            rend = next((c for c in owner.comps if c.kind.endswith("Renderer")), None)
            ob = objects.get(obj_of.get(id(rend))) if rend is not None else None
            if ob is None or ob.data.shape_keys is None:
                continue
            for ref, shape, local in binds:
                src = body_meshes.get(ref.rsplit("/", 1)[-1])
                skb = src.data.shape_keys.key_blocks.get(shape) if src and src.data.shape_keys else None
                kb = ob.data.shape_keys.key_blocks.get(local)
                if skb is not None and kb is not None and kb.value != skb.value:
                    kb.slider_max = max(kb.slider_max, skb.value)
                    kb.value = skb.value
                    rep["synced"] += 1
    # Reserve names in stable FBX order, without changing the user's prefab
    # order or the scope IDs used by the PhysBone and collider references.
    options = {}
    for path in sorted(arms, key=os.path.normcase):
        k = owner_of[path]
        sc = scopes[k][1]
        tag = sc.roots[0].name if k and sc.roots else os.path.splitext(os.path.basename(path))[0]
        for x in arms[path]:
            if x == body:
                continue
            ma = rules[x]
            opts = options[x] = dict(tag=tag)
            if ma is not None:
                opts.update(mode="ma", target=ma[1].rsplit("/", 1)[-1], prefix=ma[2], suffix=ma[3])
            elif not k and path != primary:
                parents = {b.name: b.parent.name if b.parent else None for b in x.data.bones}
                opts["attach"] = prefab_scene.skin_attachment(sc, renderers[x], primary, parents)
    plans = armature_merge.plan_merges(body, options, reserved=reserved)

    names_map = {}                                  # FBX path -> {its bone: body bone}
    merge_roots = {}
    attachments = {}
    unused_branches = set()
    for path, found in arms.items():
        for x in found:
            if x == body:
                continue
            ma = rules[x]
            unused = set()
            if ma is not None and ma[0].fbx is None:
                sc = scopes[owner_of[path]][1]
                fid = next(fid for fid, go in sc.objects.items() if go is ma[0])
                merge_roots.setdefault(path, []).append(fid)
                unused = _unused_outfit_bones(x, sc)
            r = armature_merge.merge(context, body, x, plan=plans[x])
            # Only whole newly attached branches, never individual
            # zero-weight tips or the body's own joints.
            unused_branches.update(r["names"][n] for n in r["branches"] if n in unused)
            if ma is not None:
                for name in r["branches"]:
                    attachments.setdefault(name, {})[r["names"][name]] = os.path.normcase(path)
            rep["merged"].append(r)
            names_map.setdefault(path, {}).update(r["names"])
    # A PhysBone on a shared parent must not acquire both outfits' private
    # extensions just because its Blender subtree now contains both.
    private = {n: p for copies in attachments.values() if len(copies) > 1 for n, p in copies.items()}
    _record_source(body, avatar, primary, outfits, names_map, owner_of, merge_roots, unused_branches, private)
    if require_armature:
        record = read_source(body)
        paths = {os.path.normcase(p): k for k, (p, _) in enumerate(scopes)}
        guids = [""] * len(scopes)
        for guid, hit in sources.guids.items():
            index = paths.get(os.path.normcase(hit[0] if isinstance(hit, tuple) else hit))
            if index is not None:
                guids[index] = guid
        record.update(basis_matrix=basis_matrix, guids=guids,
                      renderers={ob[KEY_RENDERER]: ob[KEY_MESH] for ob in objects.values()},
                      cull=cull, append_from=start)
        body[KEY_SOURCE] = json.dumps(record, ensure_ascii=False)
    from . import preview_materials
    from ..liltoon.pipeline import LilToonError
    try:
        preview_materials.bind_slots(objects, wanted, sources)
        rep["preview"] = preview_materials.apply(list(objects.values()), sources, [p for p, _ in scopes[start:]])
    except LilToonError as e:                       # the material step reports the same clash
        notes["preview: " + str(e).splitlines()[0]] = 1
    if cull:
        before = set(body.data.bones.keys()) if mhwi else set()
        rep["culled"] = _cull(context, body, scopes)
        removed = before.difference(body.data.bones.keys())
        if removed:
            record = read_source(body)
            record["culled_bones"] = sorted(removed.union(record.get("culled_bones", ())))
            body[KEY_SOURCE] = json.dumps(record, ensure_ascii=False)


def _record_source(body, avatar, primary, outfits, names_map, owner_of, merge_roots, unused_branches, private):
    """Where the armature came from, for the steps after the import: the prefabs, the
    outfit bones' names in the body (merging renames some), and the height of the
    highest bone head as imported (the physics step's scale reference)."""
    top = max(body.data.bones, key=lambda b: (body.matrix_world @ b.head_local).z, default=None)
    body[KEY_SOURCE] = json.dumps({
        "prefab": avatar, "fbx": primary, "outfits": list(outfits),
        "names": {os.path.normcase(p): m for p, m in names_map.items()},
        "owners": {os.path.normcase(p): k for p, k in owner_of.items()},
        "merge_roots": {os.path.normcase(p): ids for p, ids in merge_roots.items()},
        "private_branches": private,
        "unused_branches": sorted(unused_branches),
        "ref_bone": top.name if top else "",
        "ref_z": (body.matrix_world @ top.head_local).z if top else 0.0,
    }, ensure_ascii=False)


def read_source(arm):
    """The armature's ``mtk_unity_source`` record, or None."""
    raw = arm.get(KEY_SOURCE) if arm is not None else None
    try:
        record = json.loads(raw) if raw else None
    except (TypeError, ValueError):
        return None
    if (not isinstance(record, dict) or not isinstance(record.get("prefab"), str)
            or not record["prefab"].strip() or not isinstance(record.get("fbx", ""), str)):
        return None
    outfits = record.get("outfits", [])
    if not isinstance(outfits, list) or not all(isinstance(p, str) and p.strip() for p in outfits):
        return None
    if "guids" in record:
        guids, matrix = record["guids"], record.get("basis_matrix")
        first = record.get("append_from", 0)
        renderers = record.get("renderers")
        if (not isinstance(guids, list) or len(guids) != len(outfits) + 1
                or not all(isinstance(guid, str) for guid in guids)
                or not isinstance(matrix, list) or len(matrix) != 4
                or not all(isinstance(row, list) and len(row) == 4
                           and all(isinstance(n, (float, int)) for n in row) for row in matrix)
                or not isinstance(renderers, dict) or not all(isinstance(v, str) for v in renderers.values())
                or not isinstance(first, int) or not 0 <= first < len(guids)):
            return None
    owners, names = record.get("owners", {}), record.get("names", {})
    if not isinstance(owners, dict) or not isinstance(names, dict):
        return None
    if any(not isinstance(m, dict) or not all(isinstance(v, str) for v in m.values())
           for m in names.values()):
        return None
    roots = record.get("merge_roots", {})
    if not isinstance(roots, dict) or any(not isinstance(ids, list) or not all(isinstance(i, int) for i in ids)
                                          for ids in roots.values()):
        return None
    unused = record.get("unused_branches", [])
    if not isinstance(unused, list) or not all(isinstance(n, str) for n in unused):
        return None
    private = record.get("private_branches", {})
    if not isinstance(private, dict) or not all(isinstance(p, str) for p in private.values()):
        return None
    return record


def _merge_owners(record, k, scope):
    """Prefab-local IDs identify the owner of an unpacked armature."""
    branches = {}
    for path, ids in record.get("merge_roots", {}).items():
        if record.get("owners", {}).get(path) == k:
            for fid in ids:
                if fid in scope.objects:
                    branches.setdefault(scope.objects[fid], set()).add(path)
    return branches


def foreign_branches(record, k, scope, root):
    """Exclude other outfits' duplicated branches when walking a shared bone."""
    private = record.get("private_branches")
    if not private:
        return set()
    branches = _merge_owners(record, k, scope)
    for go in prefab_scene.ancestors(root):
        if go in branches:
            own = branches[go]
            break
        if go.fbx is not None:
            own = {os.path.normcase(go.fbx.path)}
            break
    else:
        own = {p for p, owner in record.get("owners", {}).items() if owner == k} if k else set()
    return {name for name, path in private.items() if path not in own}


def bone_resolver(record, k, scope, bones):
    """Same FBX/merged-name lookup for both culling and PhysBone planning."""
    primary = os.path.normcase(record.get("fbx", ""))
    names = record.get("names", {})
    if "owners" in record:
        own = [p for p, owner in record["owners"].items() if owner == k]
    else:  # scenes saved before the owning prefab was recorded
        paths = {os.path.normcase(m.path) for m in scope.models}
        own = [p for p in names if p in paths] or list(names)
        if not k:
            own.insert(0, primary)

    # Prefab-local IDs disambiguate two unpacked outfits with the same bone
    # names. Keep legacy name lookup outside those branches and for old files.
    branches = _merge_owners(record, k, scope)

    def resolve(go):
        if go.fbx is not None and go.node >= 0:
            p, n = os.path.normcase(go.fbx.path), go.fbx.nodes[go.node].name
            hit = n if p == primary else names.get(p, {}).get(n)
            return hit if hit in bones else None
        if branches:
            for parent in prefab_scene.ancestors(go):
                if parent in branches:
                    hits = {names.get(p, {}).get(go.name) for p in branches[parent]} & bones
                    return next(iter(hits)) if len(hits) == 1 else None
        for p in own:  # unpacked prefab, named as its bone
            hit = go.name if p == primary else names.get(p, {}).get(go.name)
            if hit in bones:
                return hit
        return go.name if go.name in bones else None

    return resolve


def _cull(context, body, scopes):
    """Protect the nearest imported anchor, including non-bone collider offsets."""
    record = read_source(body)
    chains, protected = [], set()
    bones = set(body.data.bones.keys())
    for k, (_p, sc) in enumerate(scopes):
        bone_of = bone_resolver(record, k, sc, bones)
        for root, ignored in prefab_scene.physbones(sc):
            r = bone_of(root)
            if r is not None:
                skip = {n for n in (bone_of(i) for i in ignored) if n}
                skip.update(foreign_branches(record, k, sc, root))
                chains.append((r, skip))
        for go in prefab_scene.colliders(sc):
            seen = set()
            while go is not None and go not in seen:
                seen.add(go)
                n = bone_of(go)
                if n:
                    protected.add(n)
                    break
                go = go.parent
    return chain_cull.cull(context, body, chains, protected)


def _alive(ob):
    try:
        ob.name
        return True
    except ReferenceError:
        return False


# ── operators ───────────────────────────────────────────────────────────────

class MT_OT_UnityImport(bpy.types.Operator):
    bl_idname = "mt.unity_import"
    bl_label = "Import from Unity Sources"
    bl_options = {'REGISTER', 'UNDO'}

    ws_attr: bpy.props.StringProperty(options={'HIDDEN'})
    require_armature: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T("core.unity.import_desc")

    def execute(self, context):
        from ..liltoon.ops import source_paths
        from ..liltoon.pipeline import LilToonError
        ws = getattr(context.scene, self.ws_attr, None)
        if ws is None:
            return {'CANCELLED'}
        if not source_paths(ws):
            self.report({'ERROR'}, T("core.unity.need_sources"))
            return {'CANCELLED'}
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        try:
            sources = sources_of(ws)
        except LilToonError as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        prefab = bpy.path.abspath(ws.liltoon_prefab).strip() if ws.liltoon_prefab.strip() else ""
        if not prefab:
            found = avatar_prefabs(sources)
            if len(found) != 1:
                names = ", ".join(os.path.basename(p) for p in found[:8]) or "-"
                self.report({'ERROR'}, T("core.unity.pick_prefab").format(n=len(found), names=names))
                return {'CANCELLED'}
            prefab = found[0]
            ws.liltoon_prefab = prefab
        outfits = outfit_paths(ws)
        for p in [prefab] + outfits:
            if not os.path.isfile(p):
                self.report({'ERROR'}, T("core.unity.no_prefab").format(path=p))
                return {'CANCELLED'}
        ticks = {m.key: m.keep for m in ws.unity_meshes} or None
        try:
            rep = import_unity(context, sources, prefab, outfits, ticks, cull=ws.unity_cull_chains,
                               require_armature=self.require_armature, mhwi=self.ws_attr == "mhwi_quick_ws")
        except (OSError, ValueError, RuntimeError, fbx_tree.FbxError) as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        for msg in rep["notes"]:
            self.report({'WARNING'}, T("core.unity.note").format(msg=msg))
        if rep["ascii"]:
            self.report({'ERROR'}, T("core.unity.ascii_fbx").format(names=", ".join(rep["ascii"])))
        if not rep["models"]:
            if not rep["ascii"]:
                self.report({'ERROR'}, T("core.unity.no_models"))
            return {'CANCELLED'}
        if rep["unticked"]:
            self.report({'INFO'}, T("core.unity.unticked").format(names=", ".join(rep["unticked"])))
        if rep["ambiguous"]:
            self.report({'WARNING'}, T("core.unity.ambiguous").format(names=", ".join(rep["ambiguous"])))
        for r in rep["merged"]:
            self.report({'INFO'}, T("core.unity.merged").format(
                name=r["armature"], merged=r["merged"], added=r["added"]))
            if r["renamed"]:
                pairs = list(r["renamed"].items())
                summary = ", ".join("%s -> %s" % kv for kv in pairs[:6])
                if len(pairs) > 6:
                    summary += " … (+%d)" % (len(pairs) - 6)
                self.report({'WARNING'}, T("core.unity.renamed").format(
                    names=summary))
        roots, n, kept = rep["culled"]
        if n:
            self.report({'INFO'}, T("core.unity.culled").format(chains=len(roots), bones=n))
        if kept:
            self.report({'INFO'}, T("core.unity.cull_kept").format(names=", ".join(kept)))
        pv = rep.get("preview")
        if pv is not None:
            self.report({'INFO'}, T("core.unity.preview_done").format(n=pv["made"]))
            if pv["untextured"]:
                self.report({'WARNING'}, T("core.unity.preview_untextured").format(
                    n=len(pv["untextured"]), names=", ".join(pv["untextured"][:8])))
            if pv["unpaired"]:
                self.report({'WARNING'}, T("core.unity.preview_unpaired").format(
                    n=len(pv["unpaired"]), names=", ".join(pv["unpaired"][:8])))
        body = rep["armature"]
        if body is not None:
            for ob in context.selected_objects:
                ob.select_set(False)
            body.select_set(True)
            context.view_layer.objects.active = body
        self.report({'INFO'}, T("core.unity.done").format(
            n=len(rep["models"]), prefab=os.path.basename(prefab), keys=rep["weights"] + rep["synced"]))
        return {'FINISHED'}


def _prefab_items(self, context):
    ws = getattr(context.scene, self.ws_attr, None)
    items = []
    if ws is not None:
        try:
            sources = sources_of(ws)
        except Exception:                            # bad source path: an empty list, the import reports it
            sources = None
        if sources is not None:
            found = avatar_prefabs(sources) if self.role == 'AVATAR' else outfit_prefabs(sources)
            items = [(p, label(sources, p), "") for p in found]
    _cache["items"] = items                         # Blender needs the strings kept alive
    return items or [("", "-", "")]


class MT_OT_UnityPickPrefab(bpy.types.Operator):
    bl_idname = "mt.unity_pick_prefab"
    bl_label = "Pick Prefab"
    bl_options = {'REGISTER', 'UNDO'}
    bl_property = "prefab"

    ws_attr: bpy.props.StringProperty(options={'HIDDEN'})
    role: bpy.props.EnumProperty(items=(('AVATAR', "Avatar", ""), ('OUTFIT', "Outfit", "")),
                                 options={'HIDDEN'})
    prefab: bpy.props.EnumProperty(items=_prefab_items)

    @classmethod
    def description(cls, context, properties):
        return T("core.unity.pick_avatar_desc" if properties.role == 'AVATAR' else "core.unity.add_outfit_desc")

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        ws = getattr(context.scene, self.ws_attr, None)
        if ws is None or not self.prefab:
            return {'CANCELLED'}
        if self.role == 'AVATAR':
            ws.liltoon_prefab = self.prefab
        elif self.prefab not in [o.path for o in ws.unity_outfits]:
            ws.unity_outfits.add().path = self.prefab
        refresh_mesh_list(self, ws)
        return {'FINISHED'}


class MT_OT_UnityRemoveOutfit(bpy.types.Operator):
    bl_idname = "mt.unity_remove_outfit"
    bl_label = "Remove Outfit"
    bl_options = {'REGISTER', 'UNDO'}

    ws_attr: bpy.props.StringProperty(options={'HIDDEN'})
    index: bpy.props.IntProperty(options={'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        return T("core.unity.remove_outfit_desc")

    def execute(self, context):
        ws = getattr(context.scene, self.ws_attr, None)
        if ws is None or not 0 <= self.index < len(ws.unity_outfits):
            return {'CANCELLED'}
        ws.unity_outfits.remove(self.index)
        refresh_mesh_list(self, ws)
        return {'FINISHED'}


def draw_prefabs(layout, ws, ws_attr):
    """Avatar prefab and outfit prefabs, below the source list."""
    from . import workspace
    states = workspace.stage_status(bpy.context, ws)

    def progress(row, path):
        if states:
            for done in states.get(workspace.key(path), (False,) * 3):
                row.label(text="", icon='CHECKMARK' if done else 'RADIOBUT_OFF')

    col = layout.column(align=True)
    if states:
        col.label(text=T("core.unity_flow.stages"), icon='INFO')
    row = col.row(align=True)
    name = os.path.basename(ws.liltoon_prefab) if ws.liltoon_prefab.strip() else T("core.unity.avatar_auto")
    row.label(text=T("core.unity.avatar"))
    op = row.operator("mt.unity_pick_prefab", text=name, icon='OUTLINER_OB_ARMATURE')
    op.ws_attr, op.role = ws_attr, 'AVATAR'
    progress(row, ws.liltoon_prefab)
    if ws.liltoon_prefab.strip():
        row.operator("mt.unity_clear_avatar", text="", icon='X').ws_attr = ws_attr
    col.label(text=T("core.unity.outfits"))
    for i, o in enumerate(ws.unity_outfits):
        row = col.row(align=True)
        row.label(text=os.path.basename(o.path), icon='MATCLOTH')
        progress(row, o.path)
        if workspace.key(o.path) not in states:
            op = row.operator("mt.unity_remove_outfit", text="", icon='X')
            op.ws_attr, op.index = ws_attr, i
    op = col.operator("mt.unity_pick_prefab", text=T("core.unity.add_outfit"), icon='ADD')
    op.ws_attr, op.role = ws_attr, 'OUTFIT'
    col = layout.column(align=True)
    row = col.row(align=True)
    row.label(text=T("core.unity.meshes"))
    row.operator("mt.unity_list_meshes", text="", icon='FILE_REFRESH').ws_attr = ws_attr
    hint = col.row()
    hint.active = False
    hint.label(text=T("core.unity_flow.append_hint" if states else
                      "core.unity.meshes_hint" if ws.unity_meshes else "core.unity.meshes_empty"))
    col.prop(ws, "unity_cull_chains", text=T("core.unity.cull_chains"))
    if ws_attr == "mhwi_quick_ws":
        row = col.row(align=True)
        row.enabled = not states and bool(ws.liltoon_sources)
        for group, label in (('CLOTHES', 'remove_clothes'), ('HAIR', 'remove_hair')):
            row.operator("mhwi.filter_avatar_meshes", text=T("mhwi.quick." + label)).group = group
        if states:
            col.label(text=T("mhwi.quick.filter_locked"), icon='INFO')
    grid, source = None, None
    for m in ws.unity_meshes:
        if (m.prefab or m.source) != source:
            source = m.prefab or m.source
            col.label(text=m.source, icon='OUTLINER_COLLECTION')
            grid = col.grid_flow(columns=2, even_columns=True, align=True)
            grid.enabled = not m.prefab or workspace.key(m.prefab) not in states
        grid.prop(m, "keep", text=m.name)


class MT_OT_UnityListMeshes(bpy.types.Operator):
    bl_idname = "mt.unity_list_meshes"
    bl_label = "List Avatar Meshes"
    bl_options = {'REGISTER', 'UNDO'}

    ws_attr: bpy.props.StringProperty(options={'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        return T("core.unity.list_meshes_desc")

    def execute(self, context):
        from ..liltoon.pipeline import LilToonError
        ws = getattr(context.scene, self.ws_attr, None)
        if ws is None:
            return {'CANCELLED'}
        try:
            sources = sources_of(ws)
            if resolve_avatar(ws, sources) is None:
                found = avatar_prefabs(sources)
                names = ", ".join(os.path.basename(p) for p in found[:8]) or "-"
                self.report({'ERROR'}, T("core.unity.pick_prefab").format(n=len(found), names=names))
                return {'CANCELLED'}
            fill_mesh_list(ws, sources)
        except (LilToonError, OSError, ValueError, fbx_tree.FbxError) as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        return {'FINISHED'}


class MT_OT_UnityClearAvatar(bpy.types.Operator):
    bl_idname = "mt.unity_clear_avatar"
    bl_label = "Clear Avatar Prefab"
    bl_options = {'REGISTER', 'UNDO'}

    ws_attr: bpy.props.StringProperty(options={'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        return T("core.unity.clear_avatar_desc")

    def execute(self, context):
        ws = getattr(context.scene, self.ws_attr, None)
        if ws is None:
            return {'CANCELLED'}
        ws.liltoon_prefab = ""
        refresh_mesh_list(self, ws)
        return {'FINISHED'}


classes = (UnityMeshToggle, MT_OT_UnityImport, MT_OT_UnityPickPrefab, MT_OT_UnityRemoveOutfit,
           MT_OT_UnityListMeshes, MT_OT_UnityClearAvatar)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
