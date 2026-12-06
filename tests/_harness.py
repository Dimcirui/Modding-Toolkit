"""Load addon modules outside Blender, against tests/fake_bpy.

The addon is a Blender package: importing it normally would execute
``__init__.py``, which registers operators and pulls in the whole tree.  These
tests want individual modules, so each is loaded from its file path into a
synthetic ``mtk.*`` package tree instead.

``core.i18n`` is stubbed rather than loaded — the real one reads and writes a
config file in Blender's user config dir, which a test has no business touching.
The real STRINGS table *is* loaded, so missing translation keys still fail.
"""

import os
import sys
import types
import importlib.util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _checkouts_dir():
    """The folder the companion checkouts sit in, next to this repo.

    ``MTK_CHECKOUTS`` wins. Otherwise the main checkout's parent -- found through
    git's common dir, so a linked worktree (``.claude/worktrees/x``) resolves to
    the same place as the main checkout instead of to ``.claude/worktrees``.
    """
    env = os.environ.get("MTK_CHECKOUTS")
    if env:
        return env
    common = os.path.join(ROOT, ".git")
    if os.path.isfile(common):  # linked worktree: ".git" is a "gitdir: ..." file
        with open(common, encoding="utf-8") as f:
            gitdir = f.read().split("gitdir:", 1)[-1].strip()
        # <main>/.git/worktrees/<name> -> <main>
        return os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.normpath(os.path.join(ROOT, gitdir))))))
    return os.path.dirname(ROOT)


#: Companion checkouts (RE-Chain-Editor, RE-Mesh-Editor, ...) live here.
CHECKOUTS = _checkouts_dir()

import fake_bpy  # noqa: E402


def load(mod_name, relpath, package=None):
    """Execute ``relpath`` as module ``mod_name`` and return it."""
    full   = os.path.join(ROOT, relpath)
    is_pkg = os.path.basename(full) == "__init__.py"
    spec = importlib.util.spec_from_file_location(
        mod_name, full,
        submodule_search_locations=[os.path.dirname(full)] if is_pkg else None)
    m = importlib.util.module_from_spec(spec)
    # A package's relative imports resolve against itself, not its parent.
    m.__package__ = mod_name if is_pkg else (package or mod_name.rpartition('.')[0])
    sys.modules[mod_name] = m
    spec.loader.exec_module(m)
    return m


def _pkg(name, path):
    m = types.ModuleType(name)
    m.__path__ = [path]
    sys.modules[name] = m
    return m


def setup(version=(4, 3, 0)):
    """Install fake_bpy and the synthetic package tree.

    Returns (bpy, namespace) where namespace exposes the loaded addon modules.
    """
    bpy = fake_bpy.install(version=version)

    root = _pkg("mtk", ROOT)
    core = _pkg("mtk.core", os.path.join(ROOT, "core"))
    games = _pkg("mtk.games", os.path.join(ROOT, "games"))
    mhwi = _pkg("mtk.games.mhwi", os.path.join(ROOT, "games", "mhwi"))
    root.core, root.games, games.mhwi = core, games, mhwi

    ns = types.SimpleNamespace(bpy=bpy)
    ns.compat = load("mtk.core.compat", "core/compat.py", "mtk.core")
    core.compat = ns.compat

    ns.i18n_strings = load("mtk.core.i18n_strings",
                           "core/i18n_strings/__init__.py", "mtk.core")
    # core/i18n.py merges tables added outside i18n_strings/__init__.py; mirror it.
    for extra in ("port_mapping",):
        if os.path.isfile(os.path.join(ROOT, "core", "i18n_strings", extra + ".py")):
            ns.i18n_strings.STRINGS.update(
                load(f"mtk.core.i18n_strings.{extra}",
                     f"core/i18n_strings/{extra}.py", "mtk.core.i18n_strings").STRINGS)
    stub = types.ModuleType("mtk.core.i18n")
    stub.STRINGS = ns.i18n_strings.STRINGS
    stub.T = lambda k: (ns.i18n_strings.STRINGS.get(k, {}).get("ZH") or k)
    stub.get_lang = lambda: "ZH"
    sys.modules["mtk.core.i18n"] = stub
    core.i18n = stub
    ns.i18n = stub

    return bpy, ns


def load_shader_pack(ns):
    ns.shader_pack = load("mtk.core.shader_pack", "core/shader_pack.py", "mtk.core")
    sys.modules["mtk.core"].shader_pack = ns.shader_pack
    return ns.shader_pack


def load_shader_defs(game):
    """Load one game's shader_defs into the synthetic tree, and return it.

    Every games/<game>/shader_defs.py imports only core.shader_pack (plus math),
    which is what makes this possible: going through the real
    games/<game>/__init__.py instead would pull in operators.py and, through it,
    mathutils -- which fake_bpy does not provide.
    """
    pkg_name = f"mtk.games.{game}"
    if pkg_name not in sys.modules:
        pkg = _pkg(pkg_name, os.path.join(ROOT, "games", game))
        setattr(sys.modules["mtk.games"], game, pkg)
    return load(f"{pkg_name}.shader_defs",
                f"games/{game}/shader_defs.py", pkg_name)


def load_mhwi_shader_defs(ns):
    ns.shader_defs = load_shader_defs("mhwi")
    return ns.shader_defs


def load_standalone(mod_name, relpath):
    """Load a module that needs no bpy (slot_sources, ...).

    A core/ module is loaded inside the synthetic ``mtk.core`` package, so its
    relative imports of other bpy-free core modules (tex_size, ...) resolve."""
    norm = relpath.replace("\\", "/")
    if norm.startswith("core/") and norm.count("/") == 1:
        if "mtk" not in sys.modules:
            _pkg("mtk", ROOT)
        if "mtk.core" not in sys.modules:
            _pkg("mtk.core", os.path.join(ROOT, "core"))
        full = "mtk.core." + os.path.splitext(os.path.basename(norm))[0]
        m = load(full, relpath, "mtk.core")
        sys.modules[mod_name] = m
        return m
    return load(mod_name, relpath)


def read_literal(relpath, const_name):
    """Return a module-level literal without importing the module.

    Used to cross-check specs against the exporter's authoritative tables:
    importing e.g. mrl3_tex_processor would drag in the whole addon, but the
    test must not keep its own copy of the data either.
    """
    import ast
    # A table wrapped in a builtin container call -- frozenset({...}), tuple([...])
    # -- is still a literal for our purposes, but literal_eval rejects the Call.
    # Unwrap those rather than making tables declare themselves differently just to
    # be testable.
    wrappers = {'frozenset': frozenset, 'set': set,
                'tuple': tuple, 'list': list, 'dict': dict}
    src = open(os.path.join(ROOT, relpath), encoding="utf-8").read()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Assign) and any(
                getattr(t, 'id', None) == const_name for t in node.targets):
            value = node.value
            if (isinstance(value, ast.Call)
                    and isinstance(value.func, ast.Name)
                    and value.func.id in wrappers
                    and len(value.args) == 1 and not value.keywords):
                return wrappers[value.func.id](ast.literal_eval(value.args[0]))
            return ast.literal_eval(value)
    raise AssertionError(f"{const_name} not found in {relpath}")
