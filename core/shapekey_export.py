"""Shape keys in batch export: the export mode, which keys go out, and the SKS
preset written next to the mod.

Shape-key (blendshape) export exists only in the RE-Mesh-Editor-BlendShape fork.
The fork announces it per game in its module-level ``REME_FEATURES`` and takes the
mode as ``exportfile``'s ``shapeKeyExportMode``; on any other REME the option is
greyed out and nothing extra is passed, so the export is what it always was.

Which keys go out is done without touching the fork: its exporter already skips
muted keys (and ``DUMMY_`` names and locked keys, which it bakes instead), so a
filter mutes the keys it leaves out for the length of one mesh export and puts
the flags back afterwards; the filters that force expression keys out unmute and
unlock them for that time too.  The split between expression (表情) and sculpt
(捏脸) keys is ShapeKeySystem's own, see :mod:`core.sks_profiles`.

For the games SKS supports, the export can also write an SKS preset into the mod
(``reframework/data/ShapeKeySystem/mods/<model>/``): a sculpt preset holding the
current values of the exported sculpt keys, and the model's binding naming the
expression profile and that preset.  Where the engine keeps only channel-name
hashes (Rise, Onimusha, RE4) it also writes a names table
(``mods/names/``) with the exported key names, without which SKS shows a mod's
own keys as ``#XXXXXXXX``.

MHWI goes through the same settings with another exporter behind them: the
MHW-Model-Editor-ShapeKeys fork, whose keys and values live inside the .mod3 for
ShapeKeySystem-World.  What differs is in :mod:`core.shapekey_mod3`.

The batch exporters wrap their run in :func:`session`; the mesh export helpers
call :func:`filtered` and :func:`export_kwargs`, which do nothing outside one.
"""

import sys
from contextlib import contextmanager

import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, StringProperty

from .i18n import T
from . import shapekey_mod3, sks_profiles
from .re_mesh_compat import get_re_mesh_category

#: game code -> the fork's feature key, the settings attribute on
#: ``scene.mhw_suite_settings``, and for SKS games the adapter id, the Steam
#: folder, how SKS names the model (None = from the export), and whether SKS
#: reads channel names back from their hashes only (the adapter's
#: ``hash_names``: no getBlendShapeChannelName), so the mod needs a names table.
#: ``mod3``: exported by the MHW Model Editor fork, with nothing written for SKS
#: beside the model.  Its plugin matches the same profiles.
GAMES = {
    "MHWS": {"feature": "wilds_blendshape_export", "prop": "mhws_shapekeys",
             "sks": "mhwilds", "steam": "MonsterHunterWilds"},
    "ONI":  {"feature": "oniwots_blendshape_export", "prop": "oni_shapekeys",
             "sks": "onimusha_wots", "steam": "OnimushaWotS", "model": "musashi",
             "hash_names": True},
    "RE4":  {"feature": "re4_blendshape_export", "prop": "re4_shapekeys",
             "sks": "re4", "steam": "RESIDENT EVIL 4  BIOHAZARD RE4", "hash_names": True},
    "RE9":  {"feature": "re9_blendshape_export", "prop": "re9_shapekeys"},
    "MHRS": {"feature": "mhrise_blendshape_export", "prop": "mhrs_shapekeys",
             "sks": "mhrise", "steam": "MonsterHunterRise", "hash_names": True},
    "MHWI": {"mod3": True, "prop": "mhwi_shapekeys", "sks": "mhworld"},
}

#: The fork's shapeKeyExportMode values offered, with their enum numbers (kept
#: from when NO and KEEPNORMALS were offered too, so saved choices still read).
#: "Don't export" is the ``export`` checkbox, passed as NO.  MODE0 is the fork's
#: broken legacy mode and is never passed.
MODES = (("MODE1", 1), ("KEEPNORMALS_SURFACE", 3))
DEFAULT_MODE = "KEEPNORMALS_SURFACE"    # the fork's own default
NO_MODE = "NO"
#: Key filters with their enum numbers (FOLLOW was ALL; EXPR_SCULPT is new).
FILTERS = (("FOLLOW", 0), ("EXPR_SCULPT", 3), ("EXPRESSION", 1), ("SCULPT", 2))
#: Filters that need an expression profile; without one they act as FOLLOW.
#: SCULPT needs one too while it is scoped to meshes with expression keys.
NEEDS_PROFILE = ("EXPR_SCULPT", "EXPRESSION")
DUMMY_PREFIX = "DUMMY_"
#: Sculpt keys at this value or below count as 0 (left out by the sculpt filters).
ZERO = 1e-6
#: SKS clamps sculpt values to its slider cap, which goes up to 5 (Sculpt.lua).
SCULPT_MAX = 5.0
#: A key that moves no vertex further than this has no effect: the fork's
#: EDIT_DELTA_THRESHOLD, below which it drops the channel itself (MHWS, ONI, RE9,
#: RE4; MHRS keeps empty channels so later indices don't shift).
EMPTY_DELTA = 1e-5


# ── What the installed REME can do ───────────────────────────────────────────

def reme_features():
    """The fork's ``REME_FEATURES`` from whichever enabled addon carries it."""
    for name in bpy.context.preferences.addons.keys():
        feats = getattr(sys.modules.get(name), "REME_FEATURES", None)
        if isinstance(feats, dict):
            return feats
    return {}


def is_mod3(game):
    return bool(GAMES.get(game, {}).get("mod3"))


def has_static_normals(game=None):
    """Whether the game's installed exporter reads static-normals flags."""
    if is_mod3(game):
        return bool(available_modes(game))
    return reme_features().get("static_normals", 0) >= 1


#: The fork's Static Normals flags: a dict on the Key datablock, key name -> 1.
#: A flagged key exports the authored normals instead of normals turned by its
#: deformation, so a toon face's shading stays put while the mouth moves.
STATIC_NORMALS_PROP = "RE_StaticNormals"


def is_static(k, game=None):
    if is_mod3(game):
        return k.name in shapekey_mod3.static_names(k.id_data)
    flagged = k.id_data.get(STATIC_NORMALS_PROP)
    return flagged is not None and k.name in flagged


def set_static(k, static, game=None):
    keys = k.id_data
    if is_mod3(game):
        names = shapekey_mod3.static_names(keys)
        shapekey_mod3.write_static_names(keys, names | {k.name} if static else names - {k.name})
        return
    flagged = keys.get(STATIC_NORMALS_PROP)
    if static:
        if flagged is None:
            keys[STATIC_NORMALS_PROP] = {}
            flagged = keys[STATIC_NORMALS_PROP]
        flagged[k.name] = 1
    elif flagged is not None and k.name in flagged:
        del flagged[k.name]
        if not flagged:
            del keys[STATIC_NORMALS_PROP]


def _snapshot_static_names():
    """Let the fork's rename tracking see flags written here, so renaming a key
    afterwards moves its flag.  Without the fork module nothing reads them anyway."""
    for name in bpy.context.preferences.addons.keys():
        if isinstance(getattr(sys.modules.get(name), "REME_FEATURES", None), dict):
            mod = sys.modules.get(name + ".modules.mesh.re_mesh_operators")
            fn = getattr(mod, "snapshotShapeKeyNames", None)
            if fn is not None:
                try:
                    fn()
                except Exception:
                    pass
            return


def available_modes(game):
    """Modes the installed exporter takes for *game* (from :data:`MODES`); []
    when it exports none or cannot be told not to."""
    if is_mod3(game):
        return shapekey_mod3.available_modes([m for m, _n in MODES])
    if reme_features().get(GAMES[game]["feature"], 0) < 1:
        return []
    cat = get_re_mesh_category()
    if cat is None:
        return []
    try:
        props = getattr(bpy.ops, cat).exportfile.get_rna_type().properties
        ids = {i.identifier for i in props["shapeKeyExportMode"].enum_items}
    except (AttributeError, KeyError, RuntimeError):
        return []
    if NO_MODE not in ids:
        return []
    return [m for m, _n in MODES if m in ids]


def is_sks_game(game):
    return bool(GAMES.get(game, {}).get("sks"))


def local_roots(game, mod_root=None):
    """Folders whose ``reframework/data/ShapeKeySystem`` profiles count: the
    game install, then the mod being exported (a mod may ship its own)."""
    g = GAMES[game]
    roots = [sks_profiles.find_game_dir(g["steam"])] if g.get("steam") else []
    if mod_root:
        roots.append(mod_root)
    return [r for r in roots if r]


def library(game, mod_root=None):
    return sks_profiles.library(GAMES[game]["sks"], local_roots(game, mod_root))


# ── Settings ─────────────────────────────────────────────────────────────────

# Dynamic enum items live at module level: Blender keeps pointers into them, and
# a local list's strings can be freed while it still reads them (CJK breaks first).
_MODE_ITEMS = []
_MOD3_MODE_ITEMS = []
_FILTER_ITEMS = []


_MODE_LABELS = {
    "MODE1": ("core.shapekey_export.mode_mode1", "core.shapekey_export.mode_mode1_desc"),
    "KEEPNORMALS_SURFACE": ("core.shapekey_export.mode_keepnormals_surface",
                            "core.shapekey_export.mode_keepnormals_surface_desc"),
}
_FILTER_LABELS = {
    "FOLLOW": ("core.shapekey_export.filter_follow", "core.shapekey_export.filter_follow_desc"),
    "EXPR_SCULPT": ("core.shapekey_export.filter_expr_sculpt",
                    "core.shapekey_export.filter_expr_sculpt_desc"),
    "EXPRESSION": ("core.shapekey_export.filter_expression",
                   "core.shapekey_export.filter_expression_desc"),
    "SCULPT": ("core.shapekey_export.filter_sculpt", "core.shapekey_export.filter_sculpt_desc"),
}


_MOD3_MODE_LABELS = {
    "MODE1": ("core.shapekey_export.mod3_mode1", "core.shapekey_export.mod3_mode1_desc"),
    "KEEPNORMALS_SURFACE": ("core.shapekey_export.mode_keepnormals_surface",
                            "core.shapekey_export.mod3_keepnormals_surface_desc"),
}


def _mode_items(self, context):
    if GAMES["MHWI"]["prop"] in repr(self):
        _MOD3_MODE_ITEMS[:] = [(m, T(_MOD3_MODE_LABELS[m][0]), T(_MOD3_MODE_LABELS[m][1]), n)
                               for m, n in MODES]
        return _MOD3_MODE_ITEMS
    _MODE_ITEMS[:] = [(m, T(_MODE_LABELS[m][0]), T(_MODE_LABELS[m][1]), n) for m, n in MODES]
    return _MODE_ITEMS


def _filter_items(self, context):
    _FILTER_ITEMS[:] = [(f, T(_FILTER_LABELS[f][0]), T(_FILTER_LABELS[f][1]), n)
                        for f, n in FILTERS]
    return _FILTER_ITEMS


class MT_ShapeKeyExportSettings(bpy.types.PropertyGroup):
    export: BoolProperty(
        name="Export Shape Keys", description="Export the meshes' shape keys as blendshapes",
        default=True)
    mode: EnumProperty(
        name="Normal Format", description="How the shape keys' normals are exported",
        items=_mode_items, default=dict(MODES)[DEFAULT_MODE])
    use_sks: BoolProperty(
        name="Use ShapeKeySystem",
        description="Sort keys into expression / sculpt by an SKS expression profile and write an "
                    "SKS preset; off = keys export as ticked / locked",
        default=True)
    # Expression keys only, profile = the best match, on every mesh: a model
    # straight from MMD / VRChat carries hundreds of other keys that only slow
    # the export.  Without a matching profile nothing goes out (effective_filter).
    key_filter: EnumProperty(
        name="Keys", description="Which shape keys are exported",
        items=_filter_items, default=dict(FILTERS)["EXPRESSION"])
    profile: StringProperty(
        name="Expression Profile",
        description="SKS expression profile that decides which keys are expression keys; "
                    "empty = the best match")
    write_preset: BoolProperty(
        name="Write SKS Preset",
        description="Also write an SKS sculpt preset with the current values and a binding into the mod",
        default=True)
    only_expression_meshes: BoolProperty(
        name="Only Meshes with Expression Keys",
        description="On: the key option applies only to meshes with an expression key; the others "
                    "export as ticked / locked.  Off: it applies to every mesh",
        default=False)
    empty_as_sections: BoolProperty(
        name="Empty Keys as Sections",
        description="Shape keys that move nothing on every object of a mesh (separators such as "
                    "=====EYE=====) are left out of the mesh and written as section titles in the "
                    "SKS names table, before the next exported key",
        default=True)
    static_normals: BoolProperty(
        name="Static Normals on Expression Keys",
        description="Export the expression keys with REME's Static Normals, so a stylised face "
                    "keeps its authored shading while it moves",
        default=True)
    preset_name: StringProperty(
        name="Preset Name",
        description="Name of the sculpt preset; empty = the Bonesystem FBXSkel name when that "
                    "is in use, else the body part's export ID")


def settings_of(scene, game):
    s = getattr(scene, "mhw_suite_settings", None)
    return getattr(s, GAMES[game]["prop"], None) if s is not None else None


# ── Keys ─────────────────────────────────────────────────────────────────────

def _mesh_objects(collection):
    return [o for o in collection.all_objects
            if o.type == 'MESH' and not o.get("MeshExportExclude")
            and o.data.shape_keys is not None and len(o.data.shape_keys.key_blocks) > 1]


def candidate_keys(obj):
    """The keys a filter can send out of *obj*: not the basis, not DUMMY_.
    Whether they are muted (unticked) or locked is up to the filter."""
    blocks = obj.data.shape_keys.key_blocks
    basis = blocks.get("Basis") or blocks[0]
    return [k for k in blocks if k != basis and not k.name.startswith(DUMMY_PREFIX)]


def is_active(k):
    """Ticked and unlocked: what the fork exports as a blendshape (it bakes
    locked keys into the base instead)."""
    return not k.mute and not k.lock_shape


def _moves(k):
    """Whether key *k* moves any vertex away from its relative key."""
    rel = k.relative_key
    n = len(k.data)
    if rel is None or rel == k or n == 0:
        return False
    a = np.empty(n * 3, dtype=np.float32)
    b = np.empty(n * 3, dtype=np.float32)
    k.data.foreach_get("co", a)
    rel.data.foreach_get("co", b)
    return float(np.max(np.abs(a - b))) > EMPTY_DELTA


def moving_names(collection):
    """Names of the candidate keys that move something on at least one object
    of *collection* (= one exported mesh).  A name empty on one object and
    moving on another is a real key, as in the fork's own empty-channel test."""
    out = set()
    for obj in _mesh_objects(collection):
        for k in candidate_keys(obj):
            if k.name not in out and _moves(k):
                out.add(k.name)
    return out


def section_title(name):
    """A section title from an empty key's name: ``=====EYE=====`` -> ``EYE``
    (SKS Labels.separator_title), any other name as it is."""
    if name.startswith("="):
        return name.strip("= \t") or name
    return name


def part_names(collection):
    """Candidate key names of one exported mesh (= one SKS part), in order.
    Unticked and locked keys count, so a forcing filter classifies them too."""
    seen, out = set(), []
    for obj in _mesh_objects(collection):
        for k in candidate_keys(obj):
            if k.name not in seen:
                seen.add(k.name)
                out.append(k.name)
    return out


def ranked_profiles(game, collections, mod_root=None):
    """``[(id, name, hits, channels, source)]`` over every key of every mesh,
    the way SKS ranks profiles for a character."""
    names = []
    for col in collections:
        names.extend(part_names(col))
    return library(game, mod_root).rank(names)


def pick_profile(pg, ranked):
    """The profile in effect: the chosen one while it still exists, else the
    best match with at least one hit, else None."""
    ids = {r[0] for r in ranked}
    if pg.profile and pg.profile in ids:
        return pg.profile
    return ranked[0][0] if ranked and ranked[0][2] > 0 else None


def split_keys(lib, profile_id, collection):
    """(expression names, sculpt names) of one mesh."""
    names = part_names(collection)
    expr = lib.expression_names(profile_id, names) if profile_id else set()
    return [n for n in names if n in expr], [n for n in names if n not in expr]


def effective_filter(key_filter, profile_id, scoped=False):
    """The filter in effect: the ones that need a profile fall back to FOLLOW --
    except EXPRESSION, which without a profile exports nothing (no profile, no
    expression keys) rather than every ticked key."""
    needs = ("EXPR_SCULPT",) + (("SCULPT",) if scoped else ())
    if not key_filter or (key_filter in needs and not profile_id):
        return "FOLLOW"
    return key_filter


def exports(k, is_expr, key_filter):
    """Whether *key_filter* sends key *k* out."""
    if key_filter == "FOLLOW":
        return is_active(k)
    if is_expr:     # forced out, ticked or not, locked or not
        return key_filter in ("EXPR_SCULPT", "EXPRESSION")
    if key_filter == "EXPRESSION":
        return False
    return is_active(k) and abs(k.value) > ZERO


def object_rows(obj, expr, key_filter, scoped=False):
    """``[(key, is_expr, exported)]`` for one object.  *scoped*: the filter
    applies only to an object with at least one expression key, and any other
    object exports as ticked / locked, so clothing that shares a part with the
    face keeps its keys."""
    keys = candidate_keys(obj)
    if scoped and not any(k.name in expr for k in keys):
        key_filter = "FOLLOW"
    return [(k, k.name in expr, exports(k, k.name in expr, key_filter)) for k in keys]


def plan(lib, profile_id, collection, key_filter, scoped=False):
    """``[(obj, key, is_expr, exported)]`` for every candidate key of one mesh."""
    expr = set(split_keys(lib, profile_id, collection)[0]) if lib is not None and profile_id else set()
    return [(obj, k, is_expr, out) for obj in _mesh_objects(collection)
            for k, is_expr, out in object_rows(obj, expr, key_filter, scoped)]


def inactive_expression_keys(lib, profile_id, collections):
    """``[(object name, key name, muted, locked)]``: expression keys that a
    FOLLOW export leaves out because they are unticked or locked."""
    out = []
    for col in collections:
        for obj, k, is_expr, _out in plan(lib, profile_id, col, "FOLLOW"):
            if is_expr and not is_active(k):
                out.append((obj.name, k.name, k.mute, k.lock_shape))
    return out


def resting_expressions(lib, profile_id, collections, key_filter, scoped=False):
    """Expression keys a mod3 export would send out with a value other than 0,
    by name: they stay on the face as part of its resting look."""
    return sorted({k.name for col in collections
                   for _obj, k, is_expr, out in plan(lib, profile_id, col, key_filter, scoped)
                   if is_expr and out and not k.mute and abs(k.value) > ZERO})


def count_keys(lib, profile_id, collections, key_filter, scoped=False):
    """(exported, expression, used sculpt, unused sculpt) key counts, by name
    per mesh.  A sculpt key is used when it is ticked, unlocked and not 0."""
    n_out = n_expr = n_used = n_unused = 0
    for col in collections:
        out, expr, used, unused = set(), set(), set(), set()
        for _obj, k, is_expr, exported in plan(lib, profile_id, col, key_filter, scoped):
            if exported:
                out.add(k.name)
            if is_expr:
                expr.add(k.name)
            elif is_active(k) and abs(k.value) > ZERO:
                used.add(k.name)
            else:
                unused.add(k.name)
        unused -= used      # a name used on one object of the mesh is used
        n_out += len(out)
        n_expr += len(expr)
        n_used += len(used)
        n_unused += len(unused)
    return n_out, n_expr, n_used, n_unused


def effective_mode(pg, modes):
    """The shapeKeyExportMode to pass: NO when unticked, the chosen mode, else
    the default, else None (pass nothing)."""
    if not pg.export:
        return NO_MODE
    if pg.mode in modes:
        return pg.mode
    return DEFAULT_MODE if DEFAULT_MODE in modes else None


# ── The export run ───────────────────────────────────────────────────────────

class _Session:
    def __init__(self, game, pg, mode, key_filter, profile_id, lib, scoped=False,
                 empty_sections=False, static_normals=False):
        self.game = game
        self.static_normals = static_normals    # flag exported expression keys static
        self.empty_sections = empty_sections    # empty sculpt keys -> section titles
        self.sections = {}              # SKS key the section goes before -> title
        self.scoped = scoped            # filter only meshes with expression keys
        self.pg = pg
        self.mode = mode                # None = pass nothing (REME default)
        self.key_filter = key_filter
        self.profile_id = profile_id
        self.lib = lib
        self.values = {}                # sculpt key -> value, across all meshes
        self.names = []                 # exported key names, first seen first
        self.expression_exported = False
        self.exported_keys = 0


_ACTIVE = None


@contextmanager
def session(context, game, collections=(), mod_root=None):
    """Batch-export scope: the mesh exports inside it take this game's shape-key
    settings.  Yields the session (or None when nothing applies)."""
    global _ACTIVE
    pg = settings_of(context.scene, game)
    s = None
    modes = available_modes(game) if pg is not None else []
    if modes:
        mode = effective_mode(pg, modes)
        key_filter, profile_id, lib, scoped, empty = "FOLLOW", None, None, False, False
        if is_sks_game(game) and pg.use_sks and mode != NO_MODE:
            lib = library(game, mod_root)
            profile_id = pick_profile(pg, lib.rank(
                [n for c in collections for n in part_names(c)]))
            scoped = pg.only_expression_meshes
            key_filter = effective_filter(pg.key_filter, profile_id, scoped)
            empty = pg.empty_as_sections and not is_mod3(game)
        static = bool(profile_id) and pg.static_normals and has_static_normals(game)
        s = _Session(game, pg, mode, key_filter, profile_id, lib, scoped, empty, static)
        print(f"[{game}] shape keys: mode={mode or 'REME default'} filter={key_filter} "
              f"profile={profile_id or '-'} static_normals={static}")
    prev, _ACTIVE = _ACTIVE, s
    try:
        yield s
    finally:
        _ACTIVE = prev


def export_kwargs():
    """Extra mesh export kwargs for the current session."""
    s = _ACTIVE
    if s is not None and is_mod3(s.game):
        return shapekey_mod3.export_kwargs(s.mode, NO_MODE) if s.mode else {}
    return {"shapeKeyExportMode": s.mode} if s is not None and s.mode else {}


@contextmanager
def _filtered_mod3(s, col):
    wanted = []
    n_out = n_all = 0
    rows = {}
    for obj, k, is_expr, out in plan(s.lib, s.profile_id, col, s.key_filter, s.scoped):
        rows.setdefault(obj.name, []).append((k.name, is_expr, out))
    for obj in _mesh_objects(col):
        mine = rows.get(obj.name, [])
        keep = [n for n, _e, out in mine if out]
        static = [n for n, is_expr, out in mine if out and is_expr] if s.static_normals else []
        wanted.append((obj, keep, static))
        n_out += len(keep)
        n_all += len(mine)
    s.exported_keys += n_out
    if n_all:
        print(f"[{s.game}] {col.name}: {n_out} of {n_all} shape keys exported ({s.key_filter})")
    with shapekey_mod3.swapped(wanted):
        yield


@contextmanager
def filtered(collection_name):
    """For the length of this mesh's export, mute the keys the session's filter
    leaves out and unmute / unlock the expression keys it forces out; note the
    sculpt values it exports.  Every flag goes back afterwards.

    With the session's ``static_normals``, the expression keys it exports carry
    the fork's Static Normals flag for the export (and lose it again afterwards
    where they did not have it).

    With the session's ``empty_sections``, a ticked, unlocked sculpt key that
    moves nothing on any object of the mesh is left out too and becomes the
    section title of the next key that goes out after it on the same object
    (the last of several in a row wins, as with SKS's separator channels)."""
    s = _ACTIVE
    col = bpy.data.collections.get(collection_name) if collection_name else None
    if s is None or col is None or s.mode == NO_MODE:
        yield
        return
    if is_mod3(s.game):
        with _filtered_mod3(s, col):
            yield
        return
    changed = []        # (key, mute, lock_shape) as they were
    made_static = []    # keys flagged Static Normals for this export only
    left_out = forced = n_sections = 0
    moving = moving_names(col) if s.empty_sections else None
    try:
        cur_obj, title = None, None
        for obj, k, is_expr, out in plan(s.lib, s.profile_id, col, s.key_filter, s.scoped):
            if obj != cur_obj:
                cur_obj, title = obj, None
            if moving is not None and not is_expr and is_active(k) and k.name not in moving:
                changed.append((k, k.mute, k.lock_shape))
                k.mute = True
                title = section_title(k.name)
                n_sections += 1
                continue
            if out and title is not None:
                s.sections.setdefault(sks_profiles.key_of(k.name), title)
                title = None
            if not out:
                if is_active(k):        # inactive keys are already left out (or baked)
                    changed.append((k, k.mute, k.lock_shape))
                    k.mute = True
                    left_out += 1
                continue
            if not is_active(k):
                changed.append((k, k.mute, k.lock_shape))
                k.mute = False
                k.lock_shape = False
                forced += 1
            s.exported_keys += 1
            if k.name not in s.names:
                s.names.append(k.name)
            if is_expr:
                s.expression_exported = True
                if s.static_normals and not is_static(k):
                    set_static(k, True)
                    made_static.append(k)
            else:
                key = sks_profiles.key_of(k.name)
                v = min(max(float(k.value), 0.0), SCULPT_MAX)
                s.values[key] = max(v, s.values.get(key, 0.0))
        if left_out or forced or n_sections or made_static:
            print(f"[{s.game}] {collection_name}: {left_out} shape keys left out, "
                  f"{forced} forced out ({s.key_filter}), {n_sections} empty -> sections, "
                  f"{len(made_static)} expression keys static normals")
        yield
    finally:
        for k in made_static:
            set_static(k, False)
        for k, mute, lock in reversed(changed):
            k.mute = mute
            k.lock_shape = lock


def writes_sks_files(s):
    """Whether the session writes anything for SKS (a preset or a names table)."""
    return (s is not None and is_sks_game(s.game) and not is_mod3(s.game) and s.mode not in (None, NO_MODE)
            and s.pg.use_sks and (s.pg.write_preset or GAMES[s.game].get("hash_names", False)
                                  or bool(s.sections)))


def write_presets(s, mod_root, model, rep_part, default_name, target_part=None):
    """Write the session's SKS preset into *mod_root*, and for a hash-names game
    the names table of the exported keys (that one even with the preset off).
    Returns (paths, message key) -- no paths when there was nothing to write or
    it is switched off.  *default_name* names the preset when the user left the
    name empty; *target_part* is the part the sculpt preset targets (default
    *rep_part*, see :func:`core.sks_profiles.write_presets`)."""
    if not writes_sks_files(s):
        return [], None
    nothing = "core.shapekey_export.preset_nothing" if s.pg.write_preset else None
    if s.exported_keys == 0:
        return [], nothing
    name = s.pg.preset_name.strip() or default_name
    paths = []
    if s.pg.write_preset:
        values = {k: round(v, 4) for k, v in sorted(s.values.items())}
        profile = s.profile_id if s.expression_exported else None
        paths = sks_profiles.write_presets(mod_root, model, rep_part, profile, name, values,
                                           target_part)
        for p in paths:
            print(f"[{s.game}] SKS preset -> {p}")
    names = []
    hash_names = GAMES[s.game].get("hash_names", False)
    if hash_names or s.sections:
        # one table per preset, so two mods for the same model don't overwrite each other's;
        # where the engine keeps channel names (MHWS) it carries only the sections
        names = sks_profiles.write_names(mod_root, f"{model}_{name}",
                                         s.names if hash_names else [], s.sections)
        for p in names:
            print(f"[{s.game}] SKS names -> {p}")
    if paths:
        return paths + names, "core.shapekey_export.preset_written"
    return names, "core.shapekey_export.names_written" if names else nothing


# ── UI ───────────────────────────────────────────────────────────────────────

_rank_cache = {}        # game -> ranked list from the last draw (for the picker)
_inactive_cache = {}    # game -> inactive expression keys from the last draw
_PROFILE_ITEMS = []


def _draw_link(box, key, url, icon='INFO'):
    row = box.row()
    row.label(text=T(key), icon=icon)
    link = row.row()
    link.alignment = 'RIGHT'
    link.operator("wm.url_open", text=T("core.liltoon.get_pack"), icon='URL').url = url


def draw(layout, scene, game, collections, mod_root=None):
    """The shape-key box of a batch export dialog.  *collections* are the mesh
    collections the export would write."""
    pg = settings_of(scene, game)
    if pg is None:
        return
    box = layout.box()
    modes = available_modes(game)
    row = box.row(align=True)
    row.enabled = bool(modes)
    row.prop(pg, "export", text=T("core.shapekey_export.export_toggle"), icon='SHAPEKEY_DATA')
    mod3 = is_mod3(game)
    if not modes:
        if mod3:
            _draw_link(box, "core.shapekey_export.need_mod3_fork", shapekey_mod3.EDITOR_URL)
        else:
            box.label(text=T("core.shapekey_export.need_fork"), icon='INFO')
        return
    if not pg.export:
        return
    if mod3:
        _draw_link(box, "core.shapekey_export.mod3_needs_plugin", shapekey_mod3.PLUGIN_URL)
    box.prop(pg, "mode", text=T("core.shapekey_export.mode_label"))
    if pg.mode not in modes:
        box.label(text=T("core.shapekey_export.mode_unsupported"), icon='ERROR')
    if not is_sks_game(game):
        return
    box.prop(pg, "use_sks", text=T("core.shapekey_export.mod3_use_sks" if mod3
                                   else "core.shapekey_export.use_sks"))
    if not pg.use_sks:
        return
    box = box.box()     # everything below needs ShapeKeySystem

    lib = library(game, mod_root)
    ranked = ranked_profiles(game, collections, mod_root)
    _rank_cache[game] = ranked
    profile_id = pick_profile(pg, ranked)
    scoped = pg.only_expression_meshes
    key_filter = effective_filter(pg.key_filter, profile_id, scoped)

    box.prop(pg, "key_filter", text=T("core.shapekey_export.filter_label"))
    if pg.key_filter != "FOLLOW":
        box.prop(pg, "only_expression_meshes",
                 text=T("core.shapekey_export.only_expression_meshes"))
    if pg.key_filter == "SCULPT":
        box.label(text=T("core.shapekey_export.sculpt_only_hint"), icon='INFO')
    hit = next((r for r in ranked if r[0] == profile_id), None)
    row = box.row(align=True)
    row.label(text=T("core.shapekey_export.profile_label"))
    if hit is None:
        text = T("core.shapekey_export.profile_none")
    else:
        text = T("core.shapekey_export.profile_entry").format(
            name=hit[1], hits=hit[2], total=hit[3])
        if not pg.profile:
            text = T("core.shapekey_export.profile_auto").format(entry=text)
    op = row.operator("mt.sks_pick_profile", text=text, icon='DOWNARROW_HLT')
    op.game = game

    if key_filter == "FOLLOW" and profile_id:
        inactive = inactive_expression_keys(lib, profile_id, collections)
        _inactive_cache[game] = inactive
        if inactive:
            row = box.row(align=True)
            row.alert = True
            row.label(text=T("core.shapekey_export.inactive_expr").format(n=len(inactive)),
                      icon='ERROR')
            op = row.operator("mt.sks_inactive_expression_keys",
                              text=T("core.shapekey_export.inactive_details"))
            op.game = game

    n_out, n_expr, n_used, n_unused = count_keys(lib, profile_id, collections, key_filter, scoped)
    box.label(text=T("core.shapekey_export.count").format(
        out=n_out, expr=n_expr, used=n_used, unused=n_unused), icon='INFO')
    if key_filter != pg.key_filter:
        box.label(text=T("core.shapekey_export.filter_needs_profile"), icon='ERROR')
    elif key_filter == "EXPRESSION" and not profile_id:
        box.label(text=T("core.shapekey_export.expression_no_profile"), icon='ERROR')

    if mod3:
        resting = resting_expressions(lib, profile_id, collections, key_filter, scoped)
        if resting:
            box.label(text=T("core.shapekey_export.mod3_resting").format(
                n=len(resting), names=", ".join(resting[:3])), icon='ERROR')
    else:
        box.prop(pg, "empty_as_sections", text=T("core.shapekey_export.empty_as_sections"))
    if has_static_normals(game):
        box.prop(pg, "static_normals", text=T("core.shapekey_export.static_normals"))
    if mod3:
        return      # the values are in the mod3: no preset to write
    row = box.row(align=True)
    row.prop(pg, "write_preset", text=T("core.shapekey_export.write_preset"))
    sub = row.row(align=True)
    sub.enabled = pg.write_preset
    sub.prop(pg, "preset_name", text=T("core.shapekey_export.preset_name"))


def _profile_items(self, context):
    items = [("__AUTO__", T("core.shapekey_export.profile_auto_item"), "")]
    for pid, name, hits, total, source in _rank_cache.get(self.game, []):
        items.append((pid, T("core.shapekey_export.profile_entry").format(
            name=name, hits=hits, total=total), source))
    _PROFILE_ITEMS[:] = [(a, b, c, i) for i, (a, b, c) in enumerate(items)]
    return _PROFILE_ITEMS


class MT_OT_SKSPickProfile(bpy.types.Operator):
    bl_idname = "mt.sks_pick_profile"
    bl_label = "Pick Expression Profile"
    bl_options = {'REGISTER', 'INTERNAL'}
    bl_property = "profile"

    game: StringProperty(options={'HIDDEN'})
    profile: EnumProperty(items=_profile_items)

    @classmethod
    def description(cls, context, properties):
        return T("core.shapekey_export.pick_profile_desc")

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        pg = settings_of(context.scene, self.game) if self.game in GAMES else None
        if pg is None:
            return {'CANCELLED'}
        pg.profile = "" if self.profile == "__AUTO__" else self.profile
        for area in context.screen.areas if context.screen else ():
            area.tag_redraw()
        return {'FINISHED'}


_STATE_KEYS = {(True, False): "core.shapekey_export.state_muted",
               (False, True): "core.shapekey_export.state_locked",
               (True, True): "core.shapekey_export.state_both"}
_DETAIL_ROWS = 30


class MT_OT_SKSInactiveExpressionKeys(bpy.types.Operator):
    """The expression keys an "as ticked / locked" export leaves out, and a
    button that ticks and unlocks them all."""
    bl_idname = "mt.sks_inactive_expression_keys"
    bl_label = "Unticked / Locked Expression Keys"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    game: StringProperty(options={'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        return T("core.shapekey_export.inactive_details_desc")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(
            self, width=420, title=T("core.shapekey_export.inactive_title"),
            confirm_text=T("core.shapekey_export.activate_all"))

    def draw(self, context):
        col = self.layout.column(align=True)
        rows = _inactive_cache.get(self.game, [])
        for obj, key, muted, locked in rows[:_DETAIL_ROWS]:
            r = col.row(align=True)
            r.label(text=T("core.shapekey_export.inactive_row").format(obj=obj, key=key),
                    icon='SHAPEKEY_DATA')
            r.label(text=T(_STATE_KEYS[(bool(muted), bool(locked))]))
        if len(rows) > _DETAIL_ROWS:
            col.label(text=T("core.shapekey_export.inactive_more").format(n=len(rows) - _DETAIL_ROWS))

    def execute(self, context):
        n = 0
        for obj_name, key_name, _m, _l in _inactive_cache.get(self.game, []):
            obj = bpy.data.objects.get(obj_name)
            keys = obj.data.shape_keys if obj is not None and obj.type == 'MESH' else None
            k = keys.key_blocks.get(key_name) if keys is not None else None
            if k is not None and not is_active(k):
                k.mute = False
                k.lock_shape = False
                n += 1
        _inactive_cache.pop(self.game, None)
        self.report({'INFO'}, T("core.shapekey_export.activated").format(n=n))
        return {'FINISHED'}


# ── Configuring the keys ahead of export ─────────────────────────────────────
#
# The forcing filters only change the flags for the length of one export.  This
# writes the same changes into the selected meshes for good, so the user can
# start from what a filter would export and then tick more keys by hand, and
# export "as ticked / locked".

#: The filters the configure dialog offers: every one except FOLLOW.
CONFIGURE_FILTERS = ("EXPR_SCULPT", "EXPRESSION", "SCULPT")


def configure_library(game):
    """The profile library for *game*: its SKS one, or for a game SKS doesn't
    support the shared profiles alone (key names, not the game, decide a match)."""
    if is_sks_game(game):
        return library(game)
    return sks_profiles.library(None)


def configure_groups(objects):
    """``[(part key names, [objects])]``: the selected meshes with shape keys,
    grouped by their collection, which stands for one exported mesh (= one SKS
    part).  Names come from every mesh in that collection, as the export sees
    them; a mesh that sits only in the scene's root collection is its own part."""
    groups = {}
    for obj in objects:
        if (obj.type != 'MESH' or obj.data.shape_keys is None
                or len(obj.data.shape_keys.key_blocks) < 2):
            continue
        col = next((c for c in obj.users_collection
                    if bpy.data.collections.get(c.name) == c), None)
        groups.setdefault(col.name if col is not None else "\0" + obj.name, (col, []))[1].append(obj)
    out = []
    for col, objs in groups.values():
        seen, names = set(), []
        for o in (_mesh_objects(col) if col is not None else []) + objs:
            for k in candidate_keys(o):
                if k.name not in seen:
                    seen.add(k.name)
                    names.append(k.name)
        out.append((names, objs))
    return out


def configure_plan(lib, profile_id, groups, key_filter):
    """``[(key, is_expr, exported)]`` over every candidate key of the grouped meshes.
    Never scoped: the user picks the meshes by selecting them."""
    out = []
    for names, objs in groups:
        expr = lib.expression_names(profile_id, names) if profile_id else set()
        for obj in objs:
            out.extend(object_rows(obj, expr, key_filter))
    return out


def static_targets(plan_rows):
    """Expression keys the configure run exports, which get Static Normals."""
    return [k for k, is_expr, out in plan_rows if is_expr and out]


def configure_changes(plan_rows):
    """(keys to tick / unlock, keys to untick): what :func:`filtered` would change."""
    on = [k for k, _e, out in plan_rows if out and not is_active(k)]
    off = [k for k, _e, out in plan_rows if not out and is_active(k)]
    return on, off


_CONF_FILTER_ITEMS = []
_CONF_PROFILE_ITEMS = []
_conf_rank_cache = {}   # game -> ranked list for the open dialog


def _conf_filter_items(self, context):
    _CONF_FILTER_ITEMS[:] = [(f, T(_FILTER_LABELS[f][0]), T(_FILTER_LABELS[f][1]), i)
                             for i, f in enumerate(CONFIGURE_FILTERS)]
    return _CONF_FILTER_ITEMS


def _conf_profile_items(self, context):
    items = [("__AUTO__", T("core.shapekey_export.profile_auto_item"), "")]
    for pid, name, hits, total, source in _conf_rank_cache.get(self.game, []):
        items.append((pid, T("core.shapekey_export.profile_entry").format(
            name=name, hits=hits, total=total), source))
    _CONF_PROFILE_ITEMS[:] = [(a, b, c, i) for i, (a, b, c) in enumerate(items)]
    return _CONF_PROFILE_ITEMS


class MT_OT_SKSConfigureShapeKeys(bpy.types.Operator):
    """Tick, untick and unlock the selected meshes' shape keys the way one of
    the batch export's key filters would export them."""
    bl_idname = "mt.sks_configure_shape_keys"
    bl_label = "Configure Selected Meshes' Shape Keys"
    bl_options = {'REGISTER', 'UNDO'}

    game: StringProperty(options={'HIDDEN'})
    key_filter: EnumProperty(name="Keys", items=_conf_filter_items)
    profile: EnumProperty(name="Expression Profile", items=_conf_profile_items)
    # Quick make: no meshes selected = the converted model's; the choice is also
    # written into the export's shape key settings, so its export follows it.
    quick: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    static_normals: BoolProperty(
        name="Static Normals on Expression Keys",
        description="Also flag the expression keys Static Normals (REME), so a stylised face "
                    "keeps its authored shading while it moves",
        default=True)

    @classmethod
    def description(cls, context, properties):
        return T("core.shapekey_export.configure_desc")

    @classmethod
    def poll(cls, context):
        if any(o.type == 'MESH' for o in context.selected_objects):
            return True
        from .quick_chain_ops import chain_armature
        return chain_armature(context) is not None

    def _objects(self, context):
        picked = [o for o in context.selected_objects if o.type == 'MESH']
        if picked or not self.quick:
            return picked
        from .quick_chain_ops import chain_armature
        from .collider_fit import deformed_meshes
        arm = chain_armature(context)
        return deformed_meshes(arm) if arm is not None else []

    def _flags_static(self):
        return self.static_normals and has_static_normals(self.game)

    def _state(self, context):
        lib = configure_library(self.game)
        groups = configure_groups(self._objects(context))
        profile_id = None
        ranked = _conf_rank_cache.get(self.game, [])
        ids = {r[0] for r in ranked}
        if self.profile != "__AUTO__" and self.profile in ids:
            profile_id = self.profile
        elif ranked and ranked[0][2] > 0:
            profile_id = ranked[0][0]
        rows = configure_plan(lib, profile_id, groups, self.key_filter)
        return lib, groups, profile_id, rows

    def invoke(self, context, event):
        if self.game not in GAMES:
            return {'CANCELLED'}
        groups = configure_groups(self._objects(context))
        if not groups:
            self.report({'WARNING'}, T("core.shapekey_export.configure_none"))
            return {'CANCELLED'}
        _conf_rank_cache[self.game] = configure_library(self.game).rank(
            [n for names, _o in groups for n in names])
        pg = settings_of(context.scene, self.game)
        if pg is not None:
            if pg.key_filter in CONFIGURE_FILTERS:
                self.key_filter = pg.key_filter
            ids = {r[0] for r in _conf_rank_cache[self.game]}
            self.profile = pg.profile if pg.profile in ids else "__AUTO__"
            self.static_normals = pg.static_normals
        return context.window_manager.invoke_props_dialog(
            self, width=420, title=T("core.shapekey_export.configure_title"),
            confirm_text=T("core.shapekey_export.configure_apply"))

    def draw(self, context):
        col = self.layout.column()
        col.prop(self, "key_filter", text=T("core.shapekey_export.filter_label"))
        col.prop(self, "profile", text=T("core.shapekey_export.profile_label"))
        if has_static_normals(self.game):
            col.prop(self, "static_normals", text=T("core.shapekey_export.static_normals"))
        _lib, groups, profile_id, rows = self._state(context)
        if profile_id is None and self.key_filter in NEEDS_PROFILE:
            col.label(text=T("core.shapekey_export.configure_no_profile"), icon='ERROR')
        on, off = configure_changes(rows)
        n_expr = sum(1 for _k, e, _o in rows if e)
        box = col.box()
        box.label(text=T("core.shapekey_export.configure_summary").format(
            meshes=sum(len(o) for _n, o in groups), keys=len(rows), expr=n_expr),
            icon='INFO')
        box.label(text=T("core.shapekey_export.configure_changes").format(
            on=len(on), off=len(off)), icon='SHAPEKEY_DATA')
        if self._flags_static():
            box.label(text=T("core.shapekey_export.configure_static").format(
                n=len(static_targets(rows))), icon='NORMALS_FACE')
        box.label(text=T("core.shapekey_export.configure_hint"))

    def execute(self, context):
        if self.game not in GAMES:
            return {'CANCELLED'}
        if self.game not in _conf_rank_cache:     # run without the dialog (redo / script)
            groups = configure_groups(self._objects(context))
            _conf_rank_cache[self.game] = configure_library(self.game).rank(
                [n for names, _o in groups for n in names])
        _lib, _groups, profile_id, rows = self._state(context)
        if profile_id is None and self.key_filter in NEEDS_PROFILE:
            self.report({'WARNING'}, T("core.shapekey_export.configure_no_profile"))
            return {'CANCELLED'}
        on, off = configure_changes(rows)
        for k in on:
            k.mute = False
            k.lock_shape = False
        for k in off:
            k.mute = True
        n_static = 0
        if self._flags_static():
            targets = static_targets(rows)
            for k in targets:
                set_static(k, True, self.game)
            n_static = len(targets)
            if not is_mod3(self.game):
                _snapshot_static_names()
        pg = settings_of(context.scene, self.game) if self.quick else None
        if pg is not None:
            pg.export = True
            pg.use_sks = True
            pg.key_filter = self.key_filter
            pg.profile = profile_id or ""
            pg.static_normals = self.static_normals
        msg = T("core.shapekey_export.configure_done").format(on=len(on), off=len(off))
        if n_static:
            msg += T("core.shapekey_export.configure_static_done").format(n=n_static)
        self.report({'INFO'}, msg)
        return {'FINISHED'}


classes = [MT_OT_SKSPickProfile, MT_OT_SKSInactiveExpressionKeys, MT_OT_SKSConfigureShapeKeys]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
