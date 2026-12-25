"""Teach MHW Model Editor the dual MatCap materials, in memory only.

Its exporter skips a material whose mmtr is missing from its dictionary, without an
error, so a ``PL_Mt_*Dual`` material would vanish from the exported mrl3.  ``ensure``
adds the entries to what the editor loads (``assets/mhwi/matcap/dicts.json``); no file
of the editor changes.  Anforthy's own extension adds the same entries: both can run.
"""

import json
import os
import struct
import sys

import bpy

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                      "assets", "mhwi", "matcap")
#: the dual materials store their own local block under the hash of PL_Mt's
_LOCAL_HASH = 73912
_LOCAL_CODES = ("692522", "655515")

_tables = None
_undo = []


def tables():
    global _tables
    if _tables is None:
        with open(os.path.join(ASSETS, "dicts.json"), encoding="utf-8") as f:
            _tables = json.load(f)
    return _tables


def _find(leaf):
    for name, mod in list(sys.modules.items()):
        if name.endswith(".modules.mrl3." + leaf) and "MHW_Model_Editor" in name:
            return mod
    return None


def _patch(mod, name, make):
    old = getattr(mod, name)
    new = make(old)
    new._mtk_matcap = True
    setattr(mod, name, new)
    _undo.append((mod, name, old, new))


def _loader(original):
    def load_json_data(json_name):
        data = original(json_name)
        for key, value in tables().get(json_name, {}).items():
            data.setdefault(key, value)
        return data
    return load_json_data


def _reader(original):
    def ReadResourceBuffers(res_buffer, count, res_dict, tex_list):
        code = next((c for c in _LOCAL_CODES if c in res_dict), None)
        if code is not None:
            res_buffer = bytearray(res_buffer)
            for i in range(count):
                if struct.unpack_from("<I", res_buffer, i * 16 + 4)[0] >> 12 == _LOCAL_HASH:
                    struct.pack_into("<I", res_buffer, i * 16 + 4, int(code) << 12)
        return original(res_buffer, count, res_dict, tex_list)
    return ReadResourceBuffers


def ensure():
    """Patch the running editor once; False when it is not there."""
    dicts, files = _find("mrl3_dicts"), _find("file_mrl3")
    if dicts is None or files is None:
        return False
    if not getattr(dicts.load_json_data, "_mtk_matcap", False):
        _undo.clear()                                # the editor was reloaded: old patches are gone
        _patch(dicts, "load_json_data", _loader)
        _patch(files, "ReadResourceBuffers", _reader)
        dicts.clear_all_caches()
    return True


@bpy.app.handlers.persistent
def _on_load(*_args):
    ensure()


def _first():
    ensure()                                         # once the other addons are up
    return None


def register():
    bpy.app.handlers.load_post.append(_on_load)
    bpy.app.timers.register(_first, first_interval=1.0)


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    if bpy.app.timers.is_registered(_first):
        bpy.app.timers.unregister(_first)
    for mod, name, old, new in reversed(_undo):
        if getattr(mod, name, None) is new:
            setattr(mod, name, old)
            if name == "load_json_data":
                mod.clear_all_caches()
    _undo.clear()
