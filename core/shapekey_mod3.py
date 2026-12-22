"""MHWI side of :mod:`core.shapekey_export`: shape keys inside the .mod3.

The MHW-Model-Editor-ShapeKeys fork writes them as an ``MHWKEYS`` block that
ShapeKeySystem-World reads in game.  Unlike the RE Mesh Editor fork it writes
every key, unticked and locked ones included, so muting a key does not keep it
out of the file.  :func:`swapped` therefore gives each object a private copy of
its mesh for the length of the export, with only the wanted keys left on it and
the locked ones baked in; the user's own mesh is never written to.

The keys' values travel in the file (the plugin takes them as the resting face),
so there is no preset or names table to write next to the mod.
"""

import json
from contextlib import contextmanager

import bpy
import numpy as np

from . import shapekey_utils

EDITOR_URL = "https://github.com/moon135246/MHW-Model-Editor-ShapeKeys/releases/latest"
PLUGIN_URL = "https://github.com/moon135246/ShapeKeySystem-World/releases/latest"

#: Toolkit mode (shapekey_export.MODES) -> the fork's ``shapeNormalMode``.
NORMAL_MODES = {"MODE1": "BLENDER", "KEEPNORMALS_SURFACE": "SURFACE"}

#: The fork's static-normals flags: a JSON list of key names on the Key datablock.
STATIC_PROP = "MHW_StaticNormals"


def available_modes(modes):
    """Those of *modes* the enabled MHW Model Editor can export.  Another fork
    also has an ``exportShapeKeys`` option but writes a different file, so the
    normal modes are what tells this one."""
    try:
        props = bpy.ops.mhw_mod3.export_mhw_mod3.get_rna_type().properties
        if "exportShapeKeys" not in props:
            return []
        ids = {i.identifier for i in props["shapeNormalMode"].enum_items}
    except (AttributeError, KeyError, RuntimeError):
        return []
    return [m for m in modes if NORMAL_MODES.get(m) in ids]


def export_kwargs(mode, no_mode):
    if mode == no_mode:
        return {"exportShapeKeys": False}
    return {"exportShapeKeys": True, "shapeNormalMode": NORMAL_MODES[mode]}


# ── Static normals flags ─────────────────────────────────────────────────────

def static_names(key_data):
    try:
        return set(json.loads(key_data.get(STATIC_PROP, "[]")))
    except (TypeError, ValueError):
        return set()


def write_static_names(key_data, names):
    if names:
        key_data[STATIC_PROP] = json.dumps(sorted(names), ensure_ascii=False)
    elif STATIC_PROP in key_data:
        del key_data[STATIC_PROP]


# ── The private mesh ─────────────────────────────────────────────────────────

def _co(items):
    a = np.empty(len(items) * 3, dtype=np.float32)
    items.foreach_get("co", a)
    return a.reshape(-1, 3)


def _corner_normals(mesh):
    a = np.empty(len(mesh.loops) * 3, dtype=np.float32)
    mesh.corner_normals.foreach_get("vector", a)
    return a.reshape(-1, 3).astype(np.float64)


def _geometric_normals(mesh, co):
    """Corner normals of *mesh* at positions *co* without its custom normals."""
    plain = mesh.copy()
    try:
        plain.vertices.foreach_set("co", co.astype(np.float32).ravel())
        custom = plain.attributes.get("custom_normal")
        if custom is not None:
            plain.attributes.remove(custom)
        elif plain.has_custom_normals:
            plain.normals_split_custom_set([(0.0, 0.0, 0.0)] * len(plain.loops))
        plain.update()
        return _corner_normals(plain)
    finally:
        bpy.data.meshes.remove(plain)


def _turn(n, a, b):
    """*n* turned by the shortest rotation that takes *a* to *b*."""
    axis = np.cross(a, b)
    dot = np.sum(a * b, axis=1, keepdims=True).clip(-1.0, 1.0)
    first = np.cross(axis, n)
    out = n + first + np.cross(axis, first) / np.maximum(1.0 + dot, 1e-6)
    flipped = dot[:, 0] < -0.99999      # no unique rotation: leave the normal
    out[flipped] = n[flipped]
    return out


def _mix(obj, names):
    """Positions of *obj* with only the keys *names* applied at their values."""
    blocks = obj.data.shape_keys.key_blocks
    muted = [(k, k.mute) for k in blocks]
    try:
        for k in blocks:
            k.mute = k.name not in names
        return shapekey_utils.shape_key_mix(obj).astype(np.float32)
    finally:
        for k, m in muted:
            k.mute = m


def _bake(obj, names, static):
    """Bake the keys *names* into every key of *obj*'s (private) mesh.  The
    authored normals turn with the surface, except under *static* keys, as the
    RE Mesh Editor fork does it: Blender alone would decode them against the new
    geometry and swing them."""
    mesh = obj.data
    blocks = mesh.shape_keys.key_blocks
    basis = _co(blocks[0].data)
    baked = _mix(obj, names)
    delta = baked - basis
    if not np.any(delta):
        return
    turned_names = names - static
    normals = None
    if hasattr(mesh, "corner_normals") and (mesh.has_custom_normals or names & static):
        mesh.vertices.foreach_set("co", basis.ravel())
        mesh.update()
        normals = _corner_normals(mesh)
        if turned_names:
            normals = _turn(normals, _geometric_normals(mesh, basis),
                            _geometric_normals(mesh, _mix(obj, turned_names)))
    for k in blocks:
        k.data.foreach_set("co", (_co(k.data) + delta).ravel())
    mesh.vertices.foreach_set("co", baked.ravel())
    mesh.update()
    if normals is not None:
        mesh.normals_split_custom_set(normals.tolist())


def _strip(obj, keep, static_add):
    """Leave only the keys *keep* on *obj*'s (private) mesh, ticked."""
    mesh = obj.data
    data = mesh.shape_keys
    data.animation_data_clear()
    blocks = data.key_blocks
    basis = blocks[0]
    static = static_names(data)
    baked = {k.name for k in blocks[1:] if k.lock_shape and not k.mute and k.name not in keep
             and k.value != 0.0}
    if baked:
        _bake(obj, baked, static)
    basis_co = _co(basis.data)
    for k in blocks[1:]:
        if k.name not in keep:
            continue
        rel = k.relative_key
        if rel is not None and rel != basis and rel.name not in keep:
            # Its reference goes away: keep the same displacement from the basis.
            k.data.foreach_set("co", (basis_co + _co(k.data) - _co(rel.data)).ravel())
            k.relative_key = basis
        if k.mute:
            k.value = 0.0       # an unticked key had no effect, whatever its value
            k.mute = False
    if not keep:
        obj.shape_key_clear()
        mesh.vertices.foreach_set("co", basis_co.ravel())
        mesh.update()
        return
    for name in [k.name for k in blocks[1:] if k.name not in keep]:
        obj.shape_key_remove(blocks[name])
    write_static_names(data, (static | static_add) & keep)


@contextmanager
def swapped(wanted):
    """Export scope.  *wanted*: ``[(object, key names to export, names among them
    to flag static)]``.  Absolute (time-based) keys go out as they are: they are
    frames of one motion, so none can be left out."""
    if bpy.context.mode != 'OBJECT' and bpy.context.view_layer.objects.active is not None:
        bpy.ops.object.mode_set(mode='OBJECT')
    originals = []      # (object, its mesh, active key index)
    copies = []
    try:
        for obj, keep, static in wanted:
            if not obj.data.shape_keys.use_relative:
                continue
            private = obj.data.copy()
            copies.append(private)
            originals.append((obj, obj.data, obj.active_shape_key_index))
            obj.data = private
            _strip(obj, set(keep), set(static))
        yield
    finally:
        for obj, mesh, index in reversed(originals):
            obj.data = mesh
            obj.active_shape_key_index = index
        for mesh in copies:
            bpy.data.meshes.remove(mesh)
