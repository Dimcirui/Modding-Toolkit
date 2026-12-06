"""Every drawn label must go through T().

The addon owns its own translation table (core/i18n), so Blender's own
translation machinery is not in play. That means a label only gets translated if
it is passed explicitly:

  * ``layout.prop(x, "name")`` with no ``text=`` shows the property's static
    English ``name=`` and bypasses T() entirely
  * ``layout.operator(...)`` and ``layout.label(...)`` with no ``text=`` show
    the operator's bl_label / nothing

This is how "Clean Mesh Before Export" and "Anti-Plagiarism" stayed English in
the batch exporters after the i18n migration, across five games. Scanning for it
is cheap; noticing it by eye is not.
"""

import ast
import glob
import os
import re

import _harness

#: prop() draws that legitimately show no text.
_NO_TEXT_OK = ("icon_only=True",)

#: UI modules whose labels reach the user.
#:
#: ``core/*_ops.py`` is in here because operators draw too: an operator opened
#: with ``invoke_props_dialog`` has its own ``draw()``, and those labels reach
#: the user exactly like a panel's. core/mesh_ops.py alone holds 27 such draw
#: calls across six dialogs. They were scanned only incidentally while those
#: operators lived in ui/main_panel.py -- moving them to core/ would have
#: silently dropped the coverage, which is the failure this glob prevents.
_UI_GLOBS = ("ui/*.py", "games/*/*_ui.py", "core/*_ops.py")

_PROP = re.compile(r"\.prop\(\s*[^,]+?,\s*\"(\w+)\"((?:[^()]|\([^()]*\))*)\)", re.S)
_OPERATOR = re.compile(r"\.operator\(\s*\"([\w.]+)\"((?:[^()]|\([^()]*\))*)\)", re.S)


def _ui_files():
    out = []
    for pattern in _UI_GLOBS:
        out += glob.glob(os.path.join(_harness.ROOT, pattern))
    return sorted(f for f in out if os.path.basename(f) != "__init__.py")


#: Directories holding addon code. Deliberately not the whole repo: tests/ and
#: scripts/ are dev-only, and mdf_unique_material_collecter/ is a gitignored
#: scratch copy of another addon whose keys are not ours.
_ADDON_DIRS = ("core", "games", "ui")


def _all_addon_files():
    """Every addon .py file, for the T()-key check.

    The draw-site checks above only make sense for files that draw, but *any*
    file can call T() -- and most of them do. Scanning only the UI globs left
    440 of ~900 keys unchecked, including every key used by games/*/operators.py
    and core/tex_convert_base.py. A key deleted while a call site remains shows
    the user the raw key string, which is exactly what this check exists to
    catch, so it has to look everywhere T() is reachable.
    """
    out = [os.path.join(_harness.ROOT, "__init__.py")]
    for d in _ADDON_DIRS:
        for dirpath, dirnames, filenames in os.walk(os.path.join(_harness.ROOT, d)):
            dirnames[:] = [x for x in dirnames if x != "__pycache__"]
            out += [os.path.join(dirpath, f) for f in filenames if f.endswith(".py")]
    return sorted(out)


def run():
    _harness.setup()
    files = _ui_files()
    assert files, "no UI files found"

    bad_props, bad_ops = [], []
    for path in files:
        src = open(path, encoding="utf-8").read()
        rel = os.path.relpath(path, _harness.ROOT).replace(os.sep, "/")

        for m in _PROP.finditer(src):
            rest = m.group(2)
            if "text=" in rest or any(ok in rest for ok in _NO_TEXT_OK):
                continue
            bad_props.append(f"{rel}:{src[:m.start()].count(chr(10)) + 1} "
                             f"prop({m.group(1)!r})")

        for m in _OPERATOR.finditer(src):
            rest = m.group(2)
            if "text=" in rest:
                continue
            bad_ops.append(f"{rel}:{src[:m.start()].count(chr(10)) + 1} "
                           f"operator({m.group(1)!r})")

    assert not bad_props, (
        "prop() without text= shows the static English name= and skips T():\n  "
        + "\n  ".join(bad_props))
    print(f"  prop() labels               OK -> {len(files)} UI files scanned")

    # Operators without text= fall back to bl_label, which is a static English
    # class attribute. Reported rather than asserted: a few are deliberately
    # label-less, and this is not the commit that decides which.
    if bad_ops:
        print(f"  operator() without text=    {len(bad_ops)} site(s), by design or not:")
        for entry in bad_ops[:12]:
            print(f"      {entry}")
        if len(bad_ops) > 12:
            print(f"      ... and {len(bad_ops) - 12} more")
    else:
        print("  operator() labels           OK")

    # Every T("...") key used anywhere in the addon must resolve, or the raw key
    # is what the user sees.
    _, ns = _harness.setup()
    strings = ns.i18n_strings.STRINGS
    missing, seen = set(), set()
    scanned = _all_addon_files()
    for path in scanned:
        src = open(path, encoding="utf-8").read()
        for key in re.findall(r'T\(\s*"([^"]+)"\s*\)', src):
            seen.add(key)
            if key not in strings:
                missing.add((os.path.relpath(path, _harness.ROOT).replace(os.sep, "/"),
                             key))
    assert not missing, "T() keys with no entry:\n  " + "\n  ".join(
        f"{f}: {k}" for f, k in sorted(missing))
    print(f"  T() keys resolve            OK -> {len(seen)} key(s) used across "
          f"{len(scanned)} file(s), {len(strings)} in the table")

    # Unused entries are not an error -- a string may be added just ahead of the
    # code that shows it -- but a large gap usually means a call site was
    # renamed and its old key left behind, so it is worth surfacing.
    #
    # "Used" here means the key appears as a string literal *anywhere* in addon
    # source, not just inside a T() call. 171 keys are reached only through
    # dicts of key names (_STRAT_LABEL_KEYS, _GENERAL_TOOLS_ACTIONS,
    # core.mdf_tex_processor_base's pbr_* labels); counting only literal T()
    # calls would report those as dead and invite someone to delete them.
    blob = "\n".join(open(p, encoding="utf-8").read() for p in scanned)
    unused = sorted(k for k in strings if f'"{k}"' not in blob)
    if unused:
        print(f"  table entries never used    {len(unused)}, e.g. "
              + ", ".join(unused[:4]))

    # Keys assembled from a prefix constant, e.g. games/*/shader_defs.py's
    # `_K = "re9.shader_defs."` used as `_K + "pbr_ao_strength"`. The full key
    # never appears as a literal, so neither the check above nor a grep for the
    # key can see it -- when the shared-string collapse deleted those per-game
    # entries, 50 references across five files were left dangling and only one
    # of them surfaced (through test_shader_pack.py reading the mhwi spec).
    dangling = []
    for path in scanned:
        src = open(path, encoding="utf-8").read()
        rel = os.path.relpath(path, _harness.ROOT).replace(os.sep, "/")
        for cname, prefix in re.findall(r'^(\w+)\s*=\s*"([\w.]+\.)"\s*$', src, re.M):
            for leaf in re.findall(rf'\b{re.escape(cname)}\s*\+\s*"([^"]+)"', src):
                if prefix + leaf not in strings:
                    dangling.append(f"{rel}: {cname} + {leaf!r} -> {prefix + leaf}")
    assert not dangling, (
        "i18n key(s) built by concatenation with no table entry:\n  "
        + "\n  ".join(dangling))
    print("  concatenated keys resolve   OK")

    # Keys that never pass through T() at the call site: shader specs take a
    # `label_key` string, _STRAT_LABEL_KEYS and _GENERAL_TOOLS_ACTIONS hold keys
    # in dicts and tuples, and T() is applied later somewhere else. Checking only
    # T("literal") missed all of them.
    #
    # Anything shaped like an i18n key is required to be one. That is a strong
    # claim, so it was measured first: of 1016 such literals in addon source,
    # the only non-keys are the five `_K = "<game>.shader_defs."` prefixes, which
    # end in a dot and are excluded. Two-segment strings are excluded too --
    # that is the shape of an operator idname ("re9.pick_binding").
    _AREAS = ("core", "ui", "mhwi", "mhws", "mhrs", "re4", "re9")
    _KEYISH = re.compile(rf'^(?:{"|".join(_AREAS)})\.[\w.]+$')
    unknown = []
    for path in scanned:
        rel = os.path.relpath(path, _harness.ROOT).replace(os.sep, "/")
        tree = ast.parse(open(path, encoding="utf-8").read())
        # docstrings are prose and may legitimately name a key
        docs = {id(n.body[0].value) for n in ast.walk(tree)
                if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef))
                and n.body and isinstance(n.body[0], ast.Expr)
                and isinstance(n.body[0].value, ast.Constant)
                and isinstance(n.body[0].value.value, str)}
        for n in ast.walk(tree):
            if not (isinstance(n, ast.Constant) and isinstance(n.value, str)):
                continue
            if id(n) in docs:
                continue
            v = n.value
            if v.endswith(".") or len(v.split(".")) < 3 or not _KEYISH.match(v):
                continue
            if v not in strings:
                unknown.append(f"{rel}:{n.lineno}: {v}")
    assert not unknown, (
        "string(s) shaped like an i18n key with no table entry -- either a "
        "renamed/deleted key left a reference behind, or this literal is not a "
        "key and the check needs narrowing:\n  " + "\n  ".join(unknown))
    print("  key-shaped literals resolve OK")


if __name__ == "__main__":
    run()
    print("PASS")
