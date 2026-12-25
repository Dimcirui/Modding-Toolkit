"""The companion addons this one calls into, and what it assumes about them.

This addon is not standalone. It drives three other Blender addons:

    MHW Model Editor    mhw_mod3, mhw_ctc, mhw_mrl3   (+ mhw_tex, probed only)
    RE Mesh Editor      re_mesh / re_mesh_cm, re_mdf, re_sfur, re_fbxskel
    RE Chain Editor     re_chain, re_chain2, re_clsp

plus two optional ones, whose batch-export slots exist only while they are
installed (core/optional_editors.py):

    REE JCNS Editor     jcns      (export through its wd_api.export_bytes)
    RE GPUC Editor      ree_gpuc  (likewise)
    mmd_tools           mmd_tools (quick make's MMD path: PMX import)

and reaches past their operators into three private module paths, one function
symbol each, plus one scene property on MHW Model Editor's PropertyGroup. None
of that is a published API. All of it is wrapped in `except Exception: continue`
or an `hasattr` guard, so when an upstream rename breaks an assumption the
feature silently returns None instead of raising -- there is no signal until a
user reports that a button does nothing.

Both RE Mesh Editor and RE Chain Editor are archived at an "End Of Support"
commit, so drift no longer comes from upstream: it comes from forks. That has
already happened twice -- REME renames the whole mesh operator category to
`re_mesh_cm` (see core/re_mesh_compat.py), and MHWildsChainEditor re-registers
`re_chain`/`re_chain2`/`re_clsp` under the *same* names as RE Chain Editor, so
which implementation answers depends on which one is enabled.

What this test does: derive the contract from *this* repo's source, then check it
against the companion addons actually installed on disk. Deriving rather than
hardcoding is the point -- a newly added `bpy.ops.<external>` call shows up here
without anyone remembering to update a list.

It SKIPS (exit 0) when a companion addon is not installed. A machine without
them is a valid state; failing there would just train people to ignore the
suite.
"""

import os
import re
import sys

import _harness

# ── Which namespaces belong to whom ───────────────────────────────────────────

#: Operator namespaces this addon registers itself.
OURS = {"mhwi", "mhws", "mhrs", "re4", "re9", "dmc5", "oni", "modder", "mhw", "mt", "mtk"}

#: Blender's own, as actually used in this repo.
BLENDER = {"object", "pose", "wm", "mesh", "preferences", "transform",
           "view3d", "import_scene", "export_scene", "ed", "screen", "outliner",
           "armature", "node", "image", "file", "paint", "uv", "material"}

#: external namespace -> the addon directory name that must provide it.
#: `re_mesh` is deliberately absent: core/re_mesh_compat.py resolves it to
#: either `re_mesh` or `re_mesh_cm` at call time, so it is checked separately.
EXTERNAL = {
    "mhw_mod3":  "MHW_Model_Editor-main",
    "mhw_ctc":   "MHW_Model_Editor-main",
    "mhw_mrl3":  "MHW_Model_Editor-main",
    "mhw_tex":   "MHW_Model_Editor-main",
    "re_mdf":    "RE-Mesh-Editor",
    "re_sfur":   "RE-Mesh-Editor",
    "re_fbxskel": "RE-Mesh-Editor",
    "re_mesh":   "RE-Mesh-Editor",
    # RE Chain Editor and its MHWilds fork both register these under the same
    # names; either satisfies the contract.
    "re_chain":  ("RE-Chain-Editor", "RE-Chain-Editor-DimFork", "MHWilds_Chain_Editor-main"),
    "re_chain2": ("RE-Chain-Editor", "RE-Chain-Editor-DimFork", "MHWilds_Chain_Editor-main"),
    "re_clsp":   ("RE-Chain-Editor", "RE-Chain-Editor-DimFork", "MHWilds_Chain_Editor-main"),
    # Optional editors (core/optional_editors.py), Blender extensions: the
    # installed id first, then the source checkout's folder name.
    "jcns":      ("ree_jcns_editor", "RE-JCNS-Editor"),
    "ree_gpuc":  ("ree_gpuc_editor", "ree-gpuc-editor"),
    # Quick make's MMD path imports the PMX through it (core/mmd_flow.py) and reads
    # the physics objects it builds by their mmd_rigid / mmd_joint properties
    # (core/mmd_physics.py, getattr-guarded).
    "mmd_tools": ("mmd_tools",),
}

#: Private module paths reached with importlib, and the symbol pulled from each.
#: `pkg` is discovered at runtime by walking addon_utils.modules(), so the path
#: below is relative to whichever addon root turns out to define it.
PRIVATE_MODULES = [
    ("RE-Mesh-Editor",        "modules/mdf/re_mdf_presets.py",  "readPresetJSON"),
    ("RE-Mesh-Editor",        "modules/mdf/blender_re_mdf.py",  "createMDFCollection"),
    # core/mesh_blank.py reads a mesh header with these two classes (blank detection
    # before batch import); without them every mesh reads as UNKNOWN = real.
    ("RE-Mesh-Editor",        "modules/mesh/file_re_mesh.py",   "FileHeader"),
    ("RE-Mesh-Editor",        "modules/mesh/file_re_mesh.py",   "MainMeshHeader"),
    ("MHW_Model_Editor-main", "modules/mrl3/mrl3_presets.py",   "readPresetJSON"),
    # core/unity/physics_ctc.py builds chains and colliders with these.
    # games/mhwi/matcap_editor.py patches these two in memory.
    ("MHW_Model_Editor-main", "modules/mrl3/mrl3_dicts.py",     "load_json_data"),
    ("MHW_Model_Editor-main", "modules/mrl3/file_mrl3.py",      "ReadResourceBuffers"),
    ("MHW_Model_Editor-main", "modules/ctc/file_ctc.py",        "Chain"),
    ("MHW_Model_Editor-main", "modules/ctc/file_ctc.py",        "Node"),
    ("MHW_Model_Editor-main", "modules/ctc/ctc_functions.py",   "importChains"),
    ("MHW_Model_Editor-main", "modules/ccl/file_ccl.py",        "Collision"),
    ("MHW_Model_Editor-main", "modules/ccl/ccl_functions.py",   "importCollisions"),
]

#: Scene property this addon writes through to drive MHW Model Editor's preset
#: reader (see _call_mhwi_read_preset -- readPresetJSON reads the collection
#: from the scene rather than taking an argument, so the pointer is swapped
#: around the call).
SCENE_PROPS = [
    ("MHW_Model_Editor-main", "mhw_mrl3_toolpanel", "mrl3Collection"),
]

#: Blender versions to look in, most authoritative first. 4.3 is the primary
#: target; 5.1 exists only because the Blender MCP server requires >= 5.0.
BLENDER_VERSIONS = ("4.3", "5.1", "5.0", "4.4", "4.2")

#: Fallback: source checkouts, used when nothing is installed.
SOURCE_ROOT = _harness.CHECKOUTS


def _addon_roots():
    """Directories that may contain companion addons, best first."""
    roots = []
    base = os.path.join(os.path.expanduser("~"), "AppData", "Roaming",
                        "Blender Foundation", "Blender")
    for v in BLENDER_VERSIONS:
        for sub in (("scripts", "addons"), ("extensions", "user_default")):
            d = os.path.join(base, v, *sub)
            if os.path.isdir(d):
                roots.append(d)
    if os.path.isdir(SOURCE_ROOT):
        roots.append(SOURCE_ROOT)
    return roots


def _find_addon(name, roots):
    for r in roots:
        d = os.path.join(r, name)
        if os.path.isdir(d):
            return d
    return None


def _py_sources(addon_dir):
    """Every .py under an addon, skipping caches."""
    for dirpath, dirnames, filenames in os.walk(addon_dir):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for fn in filenames:
            if fn.endswith(".py"):
                yield os.path.join(dirpath, fn)


def _registered_idnames(addon_dir, _cache={}):
    """Every bl_idname string literal an addon declares."""
    if addon_dir in _cache:
        return _cache[addon_dir]
    found = set()
    pat = re.compile(r"""bl_idname\s*=\s*["']([\w.]+)["']""")
    for path in _py_sources(addon_dir):
        try:
            found |= set(pat.findall(open(path, encoding="utf-8",
                                          errors="replace").read()))
        except OSError:
            continue
    _cache[addon_dir] = found
    return found


def _our_external_calls():
    """{namespace: {op, ...}} for every bpy.ops.<external> call in this repo."""
    calls = {}
    unknown = set()
    pat = re.compile(r"bpy\.ops\.([a-z_0-9]+)\.([a-z_0-9]+)")
    for sub in ("core", "games", "ui"):
        for dirpath, dirnames, filenames in os.walk(
                os.path.join(_harness.ROOT, sub)):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for fn in filenames:
                if not fn.endswith(".py"):
                    continue
                src = open(os.path.join(dirpath, fn), encoding="utf-8").read()
                for ns, op in pat.findall(src):
                    if ns in OURS or ns in BLENDER:
                        continue
                    if ns in EXTERNAL:
                        calls.setdefault(ns, set()).add(op)
                    else:
                        unknown.add(f"{ns}.{op}")
    # Probes by name: op_available('cat', 'op') guards, and the optional
    # editors' Export operators, which gate their batch-export slots.
    probe = re.compile(r"""\bop_available\(\s*["']([a-z_0-9]+)["']\s*,\s*["']([a-z_0-9]+)["']""")
    for sub in ("core", "games", "ui"):
        for dirpath, dirnames, filenames in os.walk(
                os.path.join(_harness.ROOT, sub)):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for fn in filenames:
                if fn.endswith(".py"):
                    src = open(os.path.join(dirpath, fn), encoding="utf-8").read()
                    for ns, op in probe.findall(src):
                        (calls.setdefault(ns, set()).add(op) if ns in EXTERNAL
                         else unknown.add(f"{ns}.{op}"))
    for _slot, ns, exp, imp, _type in _optional_editors()[0]:
        for op in (exp, imp):
            (calls.setdefault(ns, set()).add(op) if ns in EXTERNAL
             else unknown.add(f"{ns}.{op}"))
    for fn in ("__init__.py",):
        src = open(os.path.join(_harness.ROOT, fn), encoding="utf-8").read()
        for ns, op in pat.findall(src):
            if ns not in OURS and ns not in BLENDER:
                (calls.setdefault(ns, set()).add(op) if ns in EXTERNAL
                 else unknown.add(f"{ns}.{op}"))
    return calls, unknown


def _optional_editors():
    """[(slot, category, export op, import op, collection type)] from core/optional_editors.py's EDITORS."""
    src = open(os.path.join(_harness.ROOT, "core", "optional_editors.py"),
               encoding="utf-8").read()
    rows = re.findall(r"""["'](\w+)["']\s*:\s*\(\s*["'](\w+)["']\s*,\s*["'](\w+)["']"""
                      r"""\s*,\s*["'](\w+)["']\s*,\s*["'](\w+)["']\s*\)""", src)
    assert rows, "core/optional_editors.py: EDITORS table not found"
    block = re.search(r"^API_VERSIONS\s*=\s*\{(.*?)^\}", src, re.M | re.S)
    assert block, "core/optional_editors.py: API_VERSIONS not found"
    versions = {slot: {int(v) for v in re.findall(r"\d+", vs)}
                for slot, vs in re.findall(r"""["'](\w+)["']\s*:\s*\(([^)]*)\)""", block.group(1))}
    return rows, versions


def _compat_indirect_ops():
    """Op names passed to core/re_mesh_compat's helpers, resolved at call time."""
    ops = set()
    pat = re.compile(r"""(?:call_re_mesh_op|re_mesh_op_available)\(\s*["'](\w+)["']""")
    for sub in ("core", "games", "ui"):
        for dirpath, dirnames, filenames in os.walk(
                os.path.join(_harness.ROOT, sub)):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for fn in filenames:
                if fn.endswith(".py"):
                    ops |= set(pat.findall(open(os.path.join(dirpath, fn),
                                                encoding="utf-8").read()))
    return ops


def run():
    roots = _addon_roots()
    assert roots, "no Blender addons directory and no source checkout found"
    print("  addon roots                 OK ->", len(roots), "searched, first:",
          os.path.basename(os.path.dirname(os.path.dirname(roots[0]))) or roots[0])

    # ── our side of the contract, derived from source ─────────────────────────
    calls, unknown = _our_external_calls()
    assert not unknown, (
        "bpy.ops call into a namespace that is neither ours, Blender's, nor a "
        f"declared companion addon: {sorted(unknown)}\n"
        "Add it to EXTERNAL (with its owning addon) or to OURS/BLENDER.")
    total = sum(len(v) for v in calls.values())
    print(f"  external calls in source    OK -> {total} ops across "
          f"{len(calls)} namespaces, all declared")

    indirect = _compat_indirect_ops()
    print("  via re_mesh_compat          OK ->", len(indirect), "op(s):",
          ", ".join(sorted(indirect)))

    # ── locate the companion addons ──────────────────────────────────────────
    wanted = set()
    for owner in EXTERNAL.values():
        wanted |= set(owner) if isinstance(owner, tuple) else {owner}
    located, missing = {}, []
    for name in sorted(wanted):
        d = _find_addon(name, roots)
        (located.__setitem__(name, d) if d else missing.append(name))
    # Which addon came from where matters for the preset check below: the source
    # checkouts next to this repo are pristine upstream copies, while the *installed*
    # copies also carry presets the user added by hand. Reading Presets/ or
    # MaterialPresets/ from a checkout says nothing about what the addon will
    # find at runtime -- that mistake produced two phantom bugs once already.
    from_checkout = {n for n, d in located.items()
                     if os.path.normcase(os.path.abspath(d)).startswith(
                         os.path.normcase(os.path.abspath(SOURCE_ROOT)))}

    if not located:
        print("  SKIP: no companion addon found in any root; "
              "nothing external to verify")
        return
    print("  companion addons            OK ->", len(located), "found",
          f"({len(missing)} absent: {', '.join(missing)})" if missing else "")

    # ── operator idnames ─────────────────────────────────────────────────────
    broken, skipped = [], []
    for ns, ops in sorted(calls.items()):
        owners = EXTERNAL[ns]
        owners = owners if isinstance(owners, tuple) else (owners,)
        dirs = [located[o] for o in owners if o in located]
        if not dirs:
            skipped.append(ns)
            continue
        declared = set()
        for d in dirs:
            declared |= _registered_idnames(d)
        for op in sorted(ops):
            # re_mesh is resolved to re_mesh / re_mesh_cm at call time
            candidates = ({f"{ns}.{op}", f"re_mesh_cm.{op}"} if ns == "re_mesh"
                          else {f"{ns}.{op}"})
            if not (candidates & declared):
                broken.append(f"{ns}.{op} (looked in {', '.join(owners)})")
    assert not broken, (
        "operator(s) this addon calls are not registered by the installed "
        "companion addon:\n  " + "\n  ".join(broken) +
        "\nEither the companion was updated/forked and renamed them, or the "
        "call site has a typo. Both fail silently at runtime.")
    print("  operator idnames            OK -> all resolve"
          + (f" ({len(skipped)} ns skipped, owner absent)" if skipped else ""))

    # ── re_mesh_compat's categories still cover a real install ───────────────
    rm = located.get("RE-Mesh-Editor")
    if rm:
        declared = _registered_idnames(rm)
        cats = {i.split(".", 1)[0] for i in declared
                if i.split(".", 1)[0] in ("re_mesh", "re_mesh_cm")}
        compat = open(os.path.join(_harness.ROOT, "core/re_mesh_compat.py"),
                      encoding="utf-8").read()
        for cat in cats:
            assert f'"{cat}"' in compat, \
                f"installed RE Mesh Editor registers {cat!r} but " \
                "core/re_mesh_compat.py's _MESH_CATEGORIES does not list it"
        for op in sorted(indirect):
            assert any(f"{c}.{op}" in declared for c in cats), \
                f"re_mesh_compat is asked for {op!r} but no installed mesh " \
                f"category ({', '.join(sorted(cats))}) registers it"
        print("  re_mesh category resolve    OK ->", ", ".join(sorted(cats)))

    # ── private module paths + symbols ───────────────────────────────────────
    bad = []
    for owner, relpath, symbol in PRIVATE_MODULES:
        d = located.get(owner)
        if not d:
            continue
        hits = [p for p in _py_sources(d)
                if p.replace("\\", "/").endswith(relpath)]
        if not hits:
            bad.append(f"{owner}/{relpath} does not exist")
            continue
        src = open(hits[0], encoding="utf-8", errors="replace").read()
        if not re.search(rf"^\s*(def|class)\s+{re.escape(symbol)}\s*[(:]", src, re.M):
            bad.append(f"{owner}/{relpath} exists but defines no {symbol}")
    assert not bad, (
        "private module path(s) this addon imports with importlib have moved "
        "or been renamed:\n  " + "\n  ".join(bad) +
        "\nThese are wrapped in `except Exception: continue`, so the feature "
        "returns None instead of raising -- no runtime error to notice.")
    checked = sum(1 for o, _, _ in PRIVATE_MODULES if o in located)
    print(f"  private module paths        OK -> {checked}/{len(PRIVATE_MODULES)} "
          "checked, symbols present")

    # ── optional editors' wd_api ─────────────────────────────────────────────
    # core/optional_editors.export() calls <editor>/wd_api.py's export_bytes()
    # and finds the module by the collection type in its COLLECTION_TYPES.
    # Unlike the private paths above, a mismatch raises at export time (a
    # failed file in the summary); this catches it before a user does.
    bad, checked = [], 0
    rows, api_version = _optional_editors()
    for slot, ns, _exp, _imp, ctype in rows:
        owners = EXTERNAL[ns]
        d = next((located[o] for o in owners if o in located), None)
        if not d:
            continue
        checked += 1
        api = os.path.join(d, "wd_api.py")
        if not os.path.isfile(api):
            bad.append(f"{slot}: {os.path.basename(d)} has no wd_api.py")
            continue
        src = open(api, encoding="utf-8", errors="replace").read()
        if not re.search(r"^def\s+export_bytes\s*\(\s*collection\s*,\s*version", src, re.M):
            bad.append(f"{slot}: wd_api.py defines no export_bytes(collection, version)")
        m = re.search(r"^API_VERSION\s*=\s*(\d+)", src, re.M)
        if not m or int(m.group(1)) not in api_version.get(slot, ()):
            bad.append(f"{slot}: wd_api.API_VERSION is {m and m.group(1)}, "
                       f"core/optional_editors.py accepts {sorted(api_version.get(slot, ()))}")
        if "COLLECTION_TYPES" not in src:
            bad.append(f"{slot}: wd_api.py has no COLLECTION_TYPES")
        blob = "".join(open(p, encoding="utf-8", errors="replace").read()
                       for p in _py_sources(d))
        if f'"{ctype}"' not in blob and f"'{ctype}'" not in blob:
            bad.append(f"{slot}: {os.path.basename(d)} never names collection type {ctype}")
    assert not bad, "optional editor API contract broken:\n  " + "\n  ".join(bad)
    print(f"  optional editors' wd_api    OK -> {checked}/{len(rows)} checked"
          + (" (others not installed)" if checked < len(rows) else ""))

    # ── scene properties written through ─────────────────────────────────────
    bad = []
    for owner, scene_attr, sub_attr in SCENE_PROPS:
        d = located.get(owner)
        if not d:
            continue
        blob = "".join(open(p, encoding="utf-8", errors="replace").read()
                       for p in _py_sources(d))
        if f"Scene.{scene_attr}" not in blob:
            bad.append(f"{owner} no longer registers bpy.types.Scene.{scene_attr}")
        elif not re.search(rf"\b{re.escape(sub_attr)}\s*:", blob):
            bad.append(f"{owner}: {scene_attr} exists but has no {sub_attr} property")
    assert not bad, (
        "scene property contract broken:\n  " + "\n  ".join(bad) +
        "\ncore/mdf_generator_base.py's _call_mhwi_read_preset swaps this "
        "pointer around readPresetJSON(); an AttributeError there is raised "
        "inside an operator, so it surfaces as a failed export.")
    print("  scene property contract     OK ->",
          ", ".join(f"{a}.{b}" for _o, a, b in SCENE_PROPS))

    # ── informational: preset directories ────────────────────────────────────
    # NOT assertions. Upstream RE Mesh Editor ships Presets/ for 8 of its 13
    # supported games -- MHRSB (MH Rise) is not among them -- and upstream MHW
    # Model Editor ships no MaterialPresets/ at all. Both gaps are routinely
    # filled by hand in the installed copy, so an empty result here is a
    # statement about this machine, never about the code.
    if rm and "RE-Mesh-Editor" in from_checkout:
        print("  preset dirs (info)          skipped -- RE-Mesh-Editor resolved "
              "to the source checkout, whose Presets/ is upstream-pristine")
    elif rm:
        pdir = os.path.join(rm, "Presets")
        have = sorted(os.listdir(pdir)) if os.path.isdir(pdir) else []
        want = {}
        for g in ("mhws", "mhrs", "re4", "re9"):
            f = os.path.join(_harness.ROOT, "games", g, "mdf_generator.py")
            if os.path.isfile(f):
                m = re.search(r"_GEN_GAME\s*=\s*[\"'](\w+)[\"']",
                              open(f, encoding="utf-8").read())
                if m:
                    want[g] = m.group(1)
        absent = {g: c for g, c in want.items() if c not in have}
        print(f"  preset dirs (info)          {len(want) - len(absent)}/{len(want)} "
              f"present" + (f"; no presets shipped for {absent}" if absent else ""))


if __name__ == "__main__":
    run()
    print("PASS")
