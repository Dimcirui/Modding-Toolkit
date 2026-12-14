"""One declarative record per supported game: the per-game facts the code used to
spread over a dozen per-module tables.

``games/<g>/profile.py`` builds its game's :class:`GameProfile` and registers it.
:func:`get` / :func:`codes` load every ``games/*/profile.py`` the first time they
are asked about a game not registered yet, so a caller never imports a profile
module itself; a module inside ``games/<g>/`` may ``from .profile import PROFILE``.
The chain, auto-fix, face-lookup, axis-family, mod-root-key and slot-set tables
are now read from here.  A few copies remain (the batch exporters' extension
tables, the export schemes' paths, each processor's ``*_TEX_VERSION`` and its
``register_game_tex_config`` layout), and ``tests/test_game_profiles.py`` checks
them against the profile.  Where each value is read is listed on the field below.

Every field is required: a profile missing one fails at construction, and a code
that has no profile fails at lookup.  There is no default game and no fallback
value -- the tables this replaced fell back silently (``MAX_INFLUENCES.get(game,
8)``, ``CHAIN_EXT_BY_GAME.get(game, ".chain2")``), which is how a new game picked up
another game's numbers without anyone deciding it.

This module imports nothing from Blender, so profiles load anywhere.
"""

import importlib.util
import os
import sys
from dataclasses import dataclass
from types import MappingProxyType

#: ``engine`` values.
RE_ENGINE = "RE Engine"
MT_FRAMEWORK = "MT Framework"
ENGINES = (RE_ENGINE, MT_FRAMEWORK)

#: ``chain_format`` values: the physics container the game loads.
#: "chain" -- one .chain with its own colliders (RE4, MHRS, DMC5).
#: "chain2+clsp" -- .chain2, colliders in a separate .clsp (MHWS, RE9, ONI).
#: "ctc+ccl" -- MT Framework's .ctc with a .ccl (MHWI).
CHAIN_FORMATS = ("chain", "chain2+clsp", "ctc+ccl")

#: ``bone_axes`` values.  "A": the shared REE convention (core/mesh_port_ops.py
#: in_family_a; a port between two members needs no axis correction).  "RE9": RE9's
#: own, a signed permutation away from A.  "MHWI": MT Framework bones carry no
#: orientation at all (every bone the same rest frame).
BONE_AXES = ("A", "RE9", "MHWI")

#: ``autofix_items`` values: which of export_autofix's items the game offers.
#: "all", or "portable" -- the items whose rule does not depend on the game.
AUTOFIX_TIERS = ("all", "portable")

#: ``ui_tools`` values: the shared RE Engine buttons a game offers
#: (ui/game_sections.py COMMON).  The reference model, the batch export and the
#: texture processor are every RE Engine game's, so they are not listed.
#: "facial" is the MMD face weights and the facial-bone graft together.
#: "fit_colliders" fits a body collider set to the skin, into a CLSP / chain2
#: collection or, in a chain game, the .chain's own collection.
#: "pose_check" poses the rig with the game's standing frame: the
#: games with one in assets/validation_poses.
UI_TOOLS = ("batch_import", "pre_export_check", "facial", "shape_keys", "pose_check",
            "packed_shader", "mdf_generator", "mdf_convert", "fit_colliders",
            "auto_chain", "port_source")

#: Keys ``file_versions`` may hold: the extension, without the version number.
FILE_TYPES = ("mesh", "mdf2", "tex", "chain", "chain2", "clsp")


@dataclass(frozen=True)
class NativesLayout:
    """Where a game's files go under the mod root the user picks.

    *root_key*     scene custom property holding the mod root
                   (``<g>_natives_root``; read through core/mod_root.read).
    *natives_dir*  the folder under the root: ``natives`` (REE) or ``nativePC``.
    *platform*     the platform folder below it (``STM``; DMC5 ``x64``), None
                   where the game has none.
    *tex_prefix*   the fixed segment texture paths start with below the
                   platform folder (RE4's ``_Chainsaw/Character/ch``), "" for none
                   -- register_game_tex_config's ``path_fixed_prefix``.
    """
    root_key: str
    natives_dir: str
    platform: object
    tex_prefix: str

    def __post_init__(self):
        if not (isinstance(self.root_key, str) and self.root_key.endswith("_natives_root")):
            raise ValueError(f"root_key {self.root_key!r}: expected '<game>_natives_root'")
        if self.natives_dir not in ("natives", "nativePC"):
            raise ValueError(f"natives_dir {self.natives_dir!r}")
        if self.platform is not None and not (isinstance(self.platform, str) and self.platform):
            raise ValueError(f"platform {self.platform!r}: a folder name or None")
        if not isinstance(self.tex_prefix, str) or self.tex_prefix.strip("/") != self.tex_prefix:
            raise ValueError(f"tex_prefix {self.tex_prefix!r}: no leading or trailing '/'")


@dataclass(frozen=True, eq=False)
class GameProfile:
    """A game's fixed facts.  Read today from:

    *code*            the game code every table keys on (``MHWS``, ``RE4`` ...).
    *engine*          ``ENGINES``.
    *file_versions*   ``{file type: version}`` the exporters write
                      (games/<g>/batch_export.py ``*_EXTS``, the scheme files'
                      paths, ``*_TEX_VERSION``; chain_convert.chain_version reads it).
                      Empty for MHWI, whose files carry no version suffix.
    *chain_format*    ``CHAIN_FORMATS``; chain_convert.chain_ext derives the extension.
    *chain2_header*   ``{field: value}`` the game's recommended chain2 header, by
                      field name on RE-Chain-Editor's ``re_chain_header``
                      (chain_convert.chain2_header); None where there is none.
    *collider_filter* the chain ``colliderFilterInfoPath`` a port writes: a path
                      into the game's own files, so only ever right for the game
                      it names.  "" for none (RE4, RE9, MHRS, ONI).  A path that
                      does not resolve in the game stops the model loading.
    *max_weights_per_vertex*  export_autofix.max_influences: the limit the Toolkit
                      cuts to before export, and the cross-game port's target limit.
    *weight_widths*   the per-vertex influence counts the mesh format can store,
                      ascending -- REasy's ``skin_weight_influences_by_raw`` (MHWilds
                      and Onimusha 6 or 12, the BYTE8 games 8).  The limit above never
                      exceeds the widest.  MHWI: not surveyed (REasy has no MT
                      Framework profile), so just the limit.
    *max_deform_bones*  bones one mesh's weight palette can index: 256 for the 8-bit
                      index layout, 1024 for the packed 10-bit one (REasy
                      ``MeshGameProfile.max_deform_bones``).  None where unknown.
    *role_family*     the ``assets/skeleton_roles.json`` family the game's native rig
                      resolves to (``core.skeleton_roles``); None where none does.
    *bone_axes*       ``BONE_AXES`` (mesh_port_ops.in_family_a).
    *bone_preset*     the file under ``assets/presets/bone/`` naming the game's own
                      bones (export_prep reads its ``head`` entry).  Not always
                      the game code: MH Rise's is ``mhwr.json``, kept for existing
                      user presets.  None where no one preset is the game's.
    *srgb_slots*      texture slot types written as sRGB (the processor's
                      ``_srgb_slot_types``; mdf_tex_processor_base.SRGB_SLOT_TYPES
                      for the REE games; the games' own processors read this field).
    *octahedral_slots*  slot types whose normal is hemi-octahedral encoded (the
                      processor's ``_octahedral_slot_types``; for ONI, which has no
                      processor, what the MDF port encodes: the whole NRR? family).
    *natives*         :class:`NativesLayout`.
    *null_table_key*  the game's key in RE Mesh Editor's ``tex_bindings_null.json``
                      (export_autofix.null_path; MHWS is ``MHWILDS``, MHRS
                      ``MHRSB``).  None: only the ``generic`` entries apply.
    *autofix_items*   ``AUTOFIX_TIERS`` (export_autofix.offered_items); None for a
                      game whose exporter keeps its own toggles.
    *ui_tools*        frozenset of ``UI_TOOLS``: which shared buttons the game's
                      sidebar section draws (ui/game_sections.py COMMON).  Empty
                      for MHWI, whose section is its own table.
    """
    code: str
    engine: str
    file_versions: object
    chain_format: str
    chain2_header: object
    collider_filter: str
    max_weights_per_vertex: int
    weight_widths: tuple
    max_deform_bones: object
    role_family: object
    bone_axes: str
    bone_preset: object
    srgb_slots: frozenset
    octahedral_slots: frozenset
    natives: NativesLayout
    null_table_key: object
    autofix_items: object
    ui_tools: frozenset

    def __post_init__(self):
        where = f"profile {self.code!r}"
        if not (isinstance(self.code, str) and self.code.isupper() and self.code.isalnum()):
            raise ValueError(f"{where}: code must be an upper-case game code")
        if self.engine not in ENGINES:
            raise ValueError(f"{where}: engine {self.engine!r} not in {ENGINES}")
        if self.chain_format not in CHAIN_FORMATS:
            raise ValueError(f"{where}: chain_format {self.chain_format!r} not in {CHAIN_FORMATS}")
        if self.bone_axes not in BONE_AXES:
            raise ValueError(f"{where}: bone_axes {self.bone_axes!r} not in {BONE_AXES}")
        if (self.engine == MT_FRAMEWORK) != (self.chain_format == "ctc+ccl"):
            raise ValueError(f"{where}: ctc+ccl is MT Framework's and only its")
        header = self.chain2_header
        if header is not None:
            if self.chain_format != "chain2+clsp":
                raise ValueError(f"{where}: a chain2 header table for a {self.chain_format} game")
            if (not header or not all(isinstance(k, str) for k in header)
                    or not all(isinstance(v, (int, float)) and not isinstance(v, bool)
                               for v in header.values())):
                raise ValueError(f"{where}: chain2_header {header!r}: field name -> number")
        if not isinstance(self.collider_filter, str) or self.collider_filter.startswith("/"):
            raise ValueError(f"{where}: collider_filter {self.collider_filter!r}: a game path or ''")
        if self.collider_filter and self.chain_format == "ctc+ccl":
            raise ValueError(f"{where}: a collider filter for a ctc game")
        if not isinstance(self.max_weights_per_vertex, int) or self.max_weights_per_vertex < 1:
            raise ValueError(f"{where}: max_weights_per_vertex {self.max_weights_per_vertex!r}")
        widths = self.weight_widths
        if (not isinstance(widths, tuple) or not widths
                or not all(isinstance(w, int) and w > 0 for w in widths)
                or list(widths) != sorted(set(widths))):
            raise ValueError(f"{where}: weight_widths {widths!r}: ascending positive ints")
        if self.max_weights_per_vertex > widths[-1]:
            raise ValueError(f"{where}: limit {self.max_weights_per_vertex} is wider than "
                             f"the format's {widths[-1]}")
        if self.max_deform_bones is not None and not (
                isinstance(self.max_deform_bones, int) and self.max_deform_bones > 0):
            raise ValueError(f"{where}: max_deform_bones {self.max_deform_bones!r}")
        if self.bone_preset is not None and not (
                isinstance(self.bone_preset, str) and self.bone_preset.endswith(".json")
                and os.path.basename(self.bone_preset) == self.bone_preset):
            raise ValueError(f"{where}: bone_preset {self.bone_preset!r}: a file name or None")
        if self.role_family is not None and not (
                isinstance(self.role_family, str) and self.role_family):
            raise ValueError(f"{where}: role_family {self.role_family!r}")
        for name in ("srgb_slots", "octahedral_slots"):
            value = getattr(self, name)
            if not isinstance(value, frozenset) or not all(isinstance(s, str) for s in value):
                raise ValueError(f"{where}: {name} must be a frozenset of slot type names")
        if self.srgb_slots & self.octahedral_slots:
            raise ValueError(f"{where}: slots both sRGB and octahedral: "
                             f"{sorted(self.srgb_slots & self.octahedral_slots)}")
        if self.null_table_key is not None and not (
                isinstance(self.null_table_key, str) and self.null_table_key):
            raise ValueError(f"{where}: null_table_key {self.null_table_key!r}")
        if self.autofix_items is not None and self.autofix_items not in AUTOFIX_TIERS:
            raise ValueError(f"{where}: autofix_items {self.autofix_items!r} not in {AUTOFIX_TIERS}")
        if (not isinstance(self.ui_tools, frozenset)
                or not self.ui_tools <= set(UI_TOOLS)):
            raise ValueError(f"{where}: ui_tools {self.ui_tools!r}: a frozenset of {UI_TOOLS}")
        if self.engine == MT_FRAMEWORK and self.ui_tools:
            raise ValueError(f"{where}: the shared buttons are RE Engine's")
        if not isinstance(self.natives, NativesLayout):
            raise ValueError(f"{where}: natives must be a NativesLayout")
        versions = dict(self.file_versions)
        unknown = set(versions) - set(FILE_TYPES)
        if unknown:
            raise ValueError(f"{where}: unknown file types {sorted(unknown)}")
        if not all(isinstance(v, int) and v > 0 for v in versions.values()):
            raise ValueError(f"{where}: file versions must be positive ints")
        if self.engine == RE_ENGINE:
            physics = {"chain"} if self.chain_format == "chain" else {"chain2", "clsp"}
            missing = ({"mesh", "mdf2", "tex"} | physics) - set(versions)
            if missing:
                raise ValueError(f"{where}: no version for {sorted(missing)}")
            wrong = ({"chain", "chain2", "clsp"} - physics) & set(versions)
            if wrong:
                raise ValueError(f"{where}: {sorted(wrong)} is not this game's chain format")
        elif versions:
            raise ValueError(f"{where}: MT Framework files carry no version suffix")
        # Read-only, like the rest of the record.
        object.__setattr__(self, "file_versions", MappingProxyType(versions))
        if header is not None:
            object.__setattr__(self, "chain2_header", MappingProxyType(dict(header)))

    def ext(self, file_type):
        """``"<type>.<version>"``, the way exporters spell an extension
        (``mesh.241111606``).  KeyError for a type the game has no version for."""
        return f"{file_type}.{self.file_versions[file_type]}"


_REGISTRY = {}


def register(profile):
    """Add *profile*; a second profile for the same code is an error.  Returns it,
    so a module can write ``PROFILE = register(GameProfile(...))``."""
    if not isinstance(profile, GameProfile):
        raise TypeError(f"not a GameProfile: {profile!r}")
    if profile.code in _REGISTRY and _REGISTRY[profile.code] is not profile:
        raise ValueError(f"profile {profile.code!r} registered twice")
    _REGISTRY[profile.code] = profile
    return profile


def unregister(code):
    _REGISTRY.pop(code, None)


def _games_dir():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "games")


def _import_profile(name):
    """Execute ``games/<name>/profile.py`` as ``<addon>.games.<name>.profile``
    without importing ``games/<name>/__init__.py``.

    The game package pulls in its operators and panels, and through them half of
    core/; a module that reads a profile while it is itself being imported would
    otherwise re-enter that import.  profile.py imports only this module, so it
    can run on its own; a later ``from .profile import PROFILE`` inside the game
    package finds it in sys.modules and does not run it twice.
    """
    full = f"{__package__.rpartition('.')[0]}.games.{name}.profile"
    if full in sys.modules:
        return sys.modules[full]
    path = os.path.join(_games_dir(), name, "profile.py")
    spec = importlib.util.spec_from_file_location(full, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[full] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        del sys.modules[full]
        raise
    return module


def _load_all():
    """Load ``games/<g>/profile.py`` for every game not registered yet.

    A profile's code is its folder name upper-cased (``games/dmc5`` -> ``DMC5``);
    one that registers under any other code is an error, not a silent miss.
    Profiles already registered are not loaded again -- which is also what lets
    the tests load them by file path, outside the addon package.
    """
    root = _games_dir()
    for name in sorted(os.listdir(root)):
        if not os.path.isfile(os.path.join(root, name, "profile.py")):
            continue
        if name.upper() in _REGISTRY:
            continue
        _import_profile(name)
        if name.upper() not in _REGISTRY:
            raise ValueError(f"games/{name}/profile.py did not register {name.upper()!r}")


def get(code):
    """The profile for *code*.  KeyError for a game without one -- never another
    game's profile in its place."""
    if code not in _REGISTRY:
        _load_all()
    try:
        return _REGISTRY[code]
    except KeyError:
        raise KeyError(f"no game profile for {code!r} (registered: {sorted(_REGISTRY)})") from None


def root_key(code):
    """The scene property holding *code*'s mod root (``<g>_natives_root``)."""
    return get(code).natives.root_key


def codes():
    """Every game with a profile."""
    _load_all()
    return tuple(sorted(_REGISTRY))


def bone_presets():
    """``{code: bone preset file name}`` for every game whose profile names one.

    The cross-game ports pick their games and their bone tables from here, not by
    scanning ``assets/presets/bone/``: for an RE Engine game the file is only the
    user's override layer over ``assets/skeleton_specs/<game>_mapping.json``.
    """
    return {code: get(code).bone_preset for code in codes() if get(code).bone_preset}
