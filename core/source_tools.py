"""Which conversion tools a source / target pair offers (phase 5 step 5).

The sidebar's conversion panels used to pick a source twice (the skeleton
converter's preset and the pose recorder's own) and showed every source's tools
whatever was picked.  Now the skeleton converter's two presets are the one
source and the one target (``import_preset_enum`` / ``target_preset_enum``), and
what the panels draw is filtered by them:

- a tool written for one source shows only when that source is picked, or when
  the source is left on Auto;
- a tool written for one target game (Endfield's face rename exists for MHWilds
  and for MHWorld) shows only for that target, or when the target is on Auto;
- a pose preset names the import preset it was recorded on (``import_preset``);
  one that names none -- a user's own recording from before this field -- shows
  for every source.

Auto on either side means "not chosen yet", so nothing is hidden on that side:
a user who never touches the presets sees what they saw before.

Free of bpy, so the table and the filters are tested offline
(tests/test_source_tools.py).
"""

import json
import os
from collections import namedtuple

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: Import presets ``modder.ree_to_tpose`` has a bone list for (its private
#: ``_REE_TPOSE_BONES``: MHWS / ONI share family A, RE4R / DMC5 the RE4 limbs).
REE_TPOSE_SOURCES = frozenset({"mhws.json", "oni.json", "re4.json", "re9.json",
                               "sf6.json", "mhwr.json", "dmc5.json"})

#: The fixed MMD A -> T tool matches against MMD.json internally.
#: One source-specific button.
#:   sources   import preset files it is for
#:   target    target game code it is for, or None for any
#:   op        operator idname
#:   text_key  i18n key of the button text
#:   icon      button icon
#:   personal  drawn only with the "Show Personal Tools" preference on: written
#:             for one asset pipeline, of no use to most people
#:   label_key i18n key of the label the button is grouped under
Tool = namedtuple("Tool", "sources target op text_key icon personal label_key")

_ENDFIELD = frozenset({"arknights.json"})

TOOLS = (
    Tool(_ENDFIELD, "MHWS", "mhws.endfield_face_rename", "ui.personal_tools.to_mhws",
         'GROUP_VERTEX', True, "mhws.operators.endfield_face_rename_label"),
    Tool(_ENDFIELD, "MHWI", "mhwi.endfield_face_rename", "ui.personal_tools.to_mhwi",
         'GROUP_VERTEX', True, "mhws.operators.endfield_face_rename_label"),
    # MHWI only: the other games take Endfield textures through their own shaders.
    Tool(_ENDFIELD, "MHWI", "mhwi.endfield_tex_dialog", "ui.personal_tools.to_mhwi",
         'TEXTURE', True, "mhwi.endfield_tex_ui.label"),
    # Its merge groups and 60% split are built on MHWilds' facial bone set, so
    # it is MHWilds-only (assets/facial_maps/README.md).
    Tool(_ENDFIELD, "MHWS", "mhws.face_weight_simplify",
         "mhws.operators.face_weight_simplify_label", 'MOD_SMOOTH', True, None),
)


def chosen(value):
    """A preset enum's value, or None when it is Auto / None / empty."""
    return value if value and value not in ("AUTO", "NONE") else None


_TARGET_GAME_CACHE = {}


def target_game(target_file):
    """The game code a target (bone) preset names in ``preset_info.game_code``,
    or None for Auto, a missing file or a preset naming none."""
    name = chosen(target_file)
    if name is None:
        return None
    path = os.path.join(_ROOT, "assets", "presets", "bone", os.path.basename(name))
    try:
        stamp = os.stat(path).st_mtime_ns
    except OSError:
        return None
    hit = _TARGET_GAME_CACHE.get(path)
    if hit and hit[0] == stamp:
        return hit[1]
    try:
        with open(path, encoding="utf-8") as f:
            code = (json.load(f).get("preset_info") or {}).get("game_code") or None
    except (OSError, ValueError):
        code = None
    _TARGET_GAME_CACHE[path] = (stamp, code)
    return code


def tools_for(source_file, target_code, personal):
    """The TOOLS entries to draw for this source / target, in table order."""
    src = chosen(source_file)
    out = []
    for tool in TOOLS:
        if tool.personal and not personal:
            continue
        if src is not None and src not in tool.sources:
            continue
        if target_code is not None and tool.target is not None and tool.target != target_code:
            continue
        out.append(tool)
    return out


def show_a_to_t(source_file):
    """A转Tpose (``level_arms`` on the source's arms) serves every non-RE source."""
    src = chosen(source_file)
    return src is None or src not in REE_TPOSE_SOURCES


def show_ree_to_t(source_file):
    src = chosen(source_file)
    return src is None or src in REE_TPOSE_SOURCES


def pose_preset_visible(pose_source, source_file):
    """Whether a pose preset recorded on *pose_source* (its ``import_preset``,
    None when it names none) is listed for the source *source_file*."""
    src = chosen(source_file)
    return src is None or not pose_source or pose_source == src
