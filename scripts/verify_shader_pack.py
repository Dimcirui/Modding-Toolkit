"""Build the packed shader group inside a real Blender and report on it.

tests/test_shader_pack.py builds the same group against a fake bpy, which checks
its *shape* but cannot check that Blender accepts the socket_type strings, the
node idnames, or the interface panel API.  This does.

Loads the modules from **this working tree**, not from the installed addon, so
there is no need to reinstall between edits.  It says so in the output, and
warns when the installed copy is missing files — because until you reinstall,
nothing here is visible to the addon's own UI.

Run it from Blender's Python Console:

    import runpy; _ = runpy.run_path(r"<repo>/scripts/verify_shader_pack.py")

Assign the result: run_path returns the script's globals dict, and the console
echoes any bare expression — which means several screens of builtins after the
report.  Binding it to _ makes the line a statement, so nothing is echoed.

runpy is what makes __file__ available; plain exec(open(...).read()) does not
set it, and this script needs it to find the working tree.  Opening the file in
Blender's Text Editor and pressing Run Script works too.

Output goes to the system console (Window > Toggle System Console).  Nothing is
saved; the group is left in the file so you can inspect it in the Shader Editor
under Add > Group.
"""

import importlib.util
import os
import sys
import types

import bpy

# A namespace of our own, so nothing here can disturb the installed addon's
# already-imported modules.
_NS = "mtk_verify"


def _repo_root():
    try:
        here = os.path.dirname(os.path.abspath(__file__))
    except NameError:
        raise RuntimeError(
            "__file__ is not set — run this with runpy, not exec():\n"
            "    import runpy; runpy.run_path(r'<path to this file>')")
    return os.path.dirname(here)


def _pkg(name, path):
    m = types.ModuleType(name)
    m.__path__ = [path]
    m.__package__ = name
    sys.modules[name] = m
    return m


def _load(mod_name, full_path):
    is_pkg = os.path.basename(full_path) == "__init__.py"
    spec = importlib.util.spec_from_file_location(
        mod_name, full_path,
        submodule_search_locations=[os.path.dirname(full_path)] if is_pkg else None)
    m = importlib.util.module_from_spec(spec)
    # A package's relative imports resolve against itself, not its parent.
    m.__package__ = mod_name if is_pkg else mod_name.rpartition('.')[0]
    sys.modules[mod_name] = m
    spec.loader.exec_module(m)
    return m


def _installed_addon_dir():
    """Where Blender is loading the enabled addon from, if it is enabled."""
    import addon_utils
    for mod in addon_utils.modules():
        info = getattr(mod, 'bl_info', None) or {}
        if info.get('name') == 'Modding Toolkit':
            return os.path.dirname(mod.__file__)
    return None


def _check_apply_ir(repo, bpy, shader_pack, spec, mat, node):
    """Drive apply_ir on a synthetic IR, in real Blender.

    The offline test covers the same ground, but only here do real Image
    datablocks, real socket assignment and alpha_mode actually get exercised.
    """
    ir_mod = _load(f"{_NS}.core.shader_ir",
                   os.path.join(repo, "core", "shader_ir.py"))

    img = bpy.data.images.new("MTK_verify_img", 8, 8)
    try:
        ir = ir_mod.MaterialIR(source='verify')
        # AlbedoMap supplies colour+alpha; RMTMap supplies roughness+metallic.
        ir.slots['AlbedoMap'] = ir_mod.ImageRef(img, 'R')
        ir.slots['RMTMap'] = ir_mod.ImageRef(img, 'R')
        # These must be ignored, because those slots already supply them.
        ir.pbr['color'] = (1.0, 0.0, 0.0, 1.0)
        ir.pbr['roughness'] = 0.123
        # Nothing supplies emission, so this one must land.
        ir.pbr['emissive'] = (0.0, 1.0, 0.0, 1.0)
        ir.params['Emission Strength'] = 2.5
        ir.warn("verify: synthetic warning")

        before = tuple(node.inputs['Base Color'].default_value)
        created = shader_pack.apply_ir(node, spec, ir, node_tree=mat.node_tree)

        ok = True
        for q, sock in (('color', 'Base Color'), ('alpha', 'Alpha'),
                        ('roughness', 'Roughness'), ('metallic', 'Metallic')):
            if node.inputs[sock].is_linked:
                print(f"[verify]   !! {sock} wired though a slot supplies {q}")
                ok = False
        if tuple(node.inputs['Base Color'].default_value) != before:
            print(f"[verify]   !! Base Color default changed though AlbedoMap "
                  f"supplies colour")
            ok = False
        if not node.inputs['Emission'].default_value[1] > 0.9:
            print(f"[verify]   !! Emission was not applied")
            ok = False
        if abs(node.inputs['Emission Strength'].default_value - 2.5) > 1e-5:
            print(f"[verify]   !! ir.params did not reach Emission Strength")
            ok = False
        if node.get("mtk_warnings") != ["verify: synthetic warning"]:
            print(f"[verify]   !! warnings not stored on the node")
            ok = False
        if ok:
            print(f"[verify]   apply_ir OK: {len(created)} image node(s); slots "
                  f"win for colour/alpha/roughness/metallic; emission + params "
                  f"applied; warnings stored")
        for n in created:
            print(f"[verify]     created {n.name!r} label={n.label!r} "
                  f"alpha_mode={n.image.alpha_mode}")
    finally:
        bpy.data.images.remove(img)


def main():
    repo = _repo_root()
    print(f"[verify] Blender {'.'.join(str(v) for v in bpy.app.version)}")
    print(f"[verify] loading from working tree: {repo}")

    # Build a private package tree rooted at the repo.
    _pkg(_NS, repo)
    _pkg(f"{_NS}.core", os.path.join(repo, "core"))
    _pkg(f"{_NS}.games", os.path.join(repo, "games"))
    _pkg(f"{_NS}.games.mhwi", os.path.join(repo, "games", "mhwi"))

    _load(f"{_NS}.core.i18n_strings",
          os.path.join(repo, "core", "i18n_strings", "__init__.py"))
    i18n = _load(f"{_NS}.core.i18n", os.path.join(repo, "core", "i18n.py"))
    # This is a second, unregistered copy of i18n, so its language global starts
    # at the default. Sync it to the user's saved choice or every socket
    # description comes out in the wrong language.
    try:
        i18n.set_lang(i18n.load_lang())
    except Exception as e:
        print(f"[verify] (could not sync language, using default: {e})")
    print(f"[verify] language: {i18n.get_lang()}")

    compat = _load(f"{_NS}.core.compat", os.path.join(repo, "core", "compat.py"))
    print(f"[verify] MTK_SHADER_AVAILABLE = {compat.MTK_SHADER_AVAILABLE}")
    if not compat.MTK_SHADER_AVAILABLE:
        need = '.'.join(str(v) for v in compat.MIN_VERSION['MTK_SHADER'])
        print(f"[verify] gated off; needs Blender {need}+. On 3.x this is the "
              f"expected path and nothing should crash.")
        return

    shader_pack = _load(f"{_NS}.core.shader_pack",
                        os.path.join(repo, "core", "shader_pack.py"))
    shader_defs = _load(f"{_NS}.games.mhwi.shader_defs",
                        os.path.join(repo, "games", "mhwi", "shader_defs.py"))

    spec = shader_defs.SPEC
    group = shader_pack.ensure_group(spec)

    print(f"[verify] built '{group.name}'  tag={group.get(shader_pack.TAG)!r}")
    print(f"[verify]   {len(group.nodes)} nodes, {len(group.links)} links")

    panels, socks = [], []
    for item in group.interface.items_tree:
        (panels if item.item_type == 'PANEL' else socks).append(item)
    for p in panels:
        print(f"[verify]   panel {p.name!r} default_closed={p.default_closed}")
    for s in socks:
        if s.in_out != 'INPUT':
            continue
        parent = s.parent.name if s.parent else '-'
        try:
            dv = tuple(round(float(v), 3) for v in s.default_value)
        except TypeError:
            dv = round(float(s.default_value), 3)
        # subtype is applied best-effort after creation, so show what stuck
        sub = getattr(s, 'subtype', None)
        rng = ''
        if sub not in (None, 'NONE', 'DEFAULT'):
            rng = f"  subtype={sub} [{s.min_value}, {s.max_value}]"
        print(f"[verify]     [{parent}] {s.name:<20} {s.socket_type:<20} = {dv}{rng}")

    # Instancing into a real material is the only way to find out that a socket
    # type or node idname was quietly wrong at build time.
    mat = bpy.data.materials.new("MTK_verify_tmp")
    mat.use_nodes = True
    try:
        node = shader_pack.add_group_node(mat.node_tree, spec, location=(0, 0))
        out = next((n for n in mat.node_tree.nodes
                    if n.type == 'OUTPUT_MATERIAL'), None)
        mat.node_tree.links.new(node.outputs['BSDF'], out.inputs['Surface'])
        print(f"[verify]   instanced OK: {len(node.inputs)} inputs, "
              f"{len(node.outputs)} outputs")

        missing = [s.name for s in spec.slots if s.name not in node.inputs]
        if missing:
            print(f"[verify]   !! slot sockets absent on the instance: {missing}")
        else:
            print(f"[verify]   all {len(spec.slots)} game slot sockets present "
                  f"on the instance (the exporter's lookup contract)")

        _check_apply_ir(repo, bpy, shader_pack, spec, mat, node)
    finally:
        bpy.data.materials.remove(mat)

    # The group above came from the working tree. Say plainly whether the
    # installed addon has caught up, since that is what the UI will load.
    inst = _installed_addon_dir()
    if inst and os.path.normcase(inst) != os.path.normcase(repo):
        absent = [rel for rel in ("core/compat.py", "core/slot_sources.py",
                                  "core/slot_resolver.py", "core/shader_pack.py",
                                  "games/mhwi/shader_defs.py")
                  if not os.path.isfile(os.path.join(inst, *rel.split('/')))]
        print(f"[verify] installed addon: {inst}")
        if absent:
            print(f"[verify]   !! missing there: {', '.join(absent)}")
            print(f"[verify]   the group above is valid, but the installed addon "
                  f"cannot use it until you reinstall/copy the working tree.")
        else:
            print(f"[verify]   up to date with these modules")

    print("[verify] done. Group left in the file; see Add > Group in the "
          "Shader Editor.")


main()
