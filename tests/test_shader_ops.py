"""core.shader_ops — i18n coverage, the version gate, and convert_material.

Operator registration and menus need a real Blender (scripts/verify_shader_pack.py
does that). What is checkable here: every T() key resolves, the 3.x gate makes
register() a no-op, and convert_material rewires without destroying anything.
"""

import os
import re
import sys
import types

import _harness


def _stub_bpy_types(bpy):
    """shader_ops subclasses bpy.types.Operator/Menu/Panel at import time."""
    class _Base:
        def __init_subclass__(cls, **kw):
            super().__init_subclass__(**kw)
    bpy.types.Operator = type('Operator', (_Base,), {})
    bpy.types.Menu = type('Menu', (_Base,), {})
    bpy.types.Panel = type('Panel', (_Base,), {})
    bpy.props.EnumProperty = lambda **kw: kw
    bpy.props.StringProperty = lambda **kw: kw
    bpy.ops = types.SimpleNamespace()


def _load_ops(version):
    """Fresh fake bpy + a fresh mtk.* tree, so 4.3 and 3.6 can both be loaded."""
    for name in list(sys.modules):
        if name.startswith("mtk.") or name == "mtk":
            del sys.modules[name]
    bpy, ns = _harness.setup(version=version)
    _stub_bpy_types(bpy)

    shader_pack = _harness.load_shader_pack(ns)
    ir_mod = _harness.load("mtk.core.shader_ir", "core/shader_ir.py", "mtk.core")
    sys.modules["mtk.core"].shader_ir = ir_mod
    gen = _harness.load_standalone("mtk.core.slot_sources", "core/slot_sources.py")
    sys.modules["mtk.core"].slot_sources = gen

    # shader_ops imports shader_readers, which imports mdf_generator_base.
    from test_shader_readers import _load_readers
    readers = _load_readers(ns, ir_mod, gen)
    sys.modules["mtk.core"].shader_readers = readers

    ops = _harness.load("mtk.core.shader_ops", "core/shader_ops.py", "mtk.core")
    return bpy, ns, ops, shader_pack, ir_mod, readers


def run():
    bpy, ns, ops, shader_pack, ir_mod, readers = _load_ops((4, 3, 0))

    # ── every T() key in the module must exist in the strings table ───────────
    src = open(_harness.os.path.join(_harness.ROOT, "core/shader_ops.py"),
               encoding="utf-8").read()
    keys = set(re.findall(r'T\(\s*"([^"]+)"\s*\)', src))
    assert keys, "no T() keys found — did the module stop using i18n?"
    strings = ns.i18n_strings.STRINGS
    missing = sorted(k for k in keys if k not in strings)
    assert not missing, f"i18n keys missing from the table: {missing}"
    print("  i18n keys present           OK ->", len(keys), "keys")

    # format placeholders must match what the call sites pass
    expected_fields = {
        "core.shader_ops.converted": {"done"},
        "core.shader_ops.converted_with_warnings": {"done", "warned"},
        "core.shader_ops.converted_with_fail": {"done", "failed"},
        "core.shader_ops.warnings_title": {"n"},
    }
    for key, fields in expected_fields.items():
        for lang in ("EN", "ZH"):
            text = strings[key][lang]
            found = set(re.findall(r'\{(\w+)\}', text))
            assert found == fields, \
                f"{key}[{lang}] has placeholders {found}, call site passes {fields}"
    print("  format placeholders match   OK")

    # panel must live in its own sidebar tab, not Blender's built-in "Item"
    assert ops.NODE_PT_mtk_packed_shader.bl_space_type == 'NODE_EDITOR'
    assert ops.NODE_PT_mtk_packed_shader.bl_region_type == 'UI'
    assert ops.NODE_PT_mtk_packed_shader.bl_category == "MOD Toolkit",         f"sidebar tab should be its own, got {ops.NODE_PT_mtk_packed_shader.bl_category!r}"
    print("  panel placement             OK ->",
          ops.NODE_PT_mtk_packed_shader.bl_category)

    # ── spec registry ────────────────────────────────────────────────────────
    # Asserted as invariants, not as a frozen list: GAME_ITEMS grows every time
    # a game or a material archetype is added, and a snapshot here only ever
    # goes stale (it did -- it still read ['MHWI'] long after MHWS/RE4/RE9/MHRS
    # landed). What must hold no matter how long the list gets:
    games = [ident for ident, _l, _d in ops.GAME_ITEMS]
    assert 'MHWI' in games, games
    assert len(games) == len(set(games)), \
        f"duplicate ident in GAME_ITEMS: {sorted(g for g in games if games.count(g) > 1)}"
    # spec_for() imports games.<g>.shader_defs lazily, so each game's module has
    # to be in the synthetic tree before the loop below can resolve it.
    for game in ("mhwi", "mhws", "mhrs", "re4", "re9", "oni"):
        _harness.load_shader_defs(game)
    for ident, label, desc in ops.GAME_ITEMS:
        assert label and desc, f"{ident} has an empty label/description"
        # every advertised ident must actually resolve to a spec, or the
        # dropdown offers a game the converter then refuses
        spec = ops.spec_for(ident)
        assert spec is not None, f"spec_for({ident!r}) returned None"
        assert spec.slots, f"spec_for({ident!r}) has no slots"
        # Every label key on the spec must resolve. Checked here rather than by
        # scanning source because some are derived at runtime -- shader_defs'
        # `_inert(name)` builds its key as `_K + name.lower()`, so the key never
        # appears in the file at all. Collapsing duplicate strings once deleted
        # three of those tables entries and no static check noticed; only
        # reading the built specs does.
        for key in ([spec.pbr_panel_key, spec.slot_panel_key]
                    + [s.label_key for s in spec.slots]
                    + [s.label_key for s in spec.pbr]):
            assert key in strings, \
                f"{ident}: label key {key!r} has no entry in the strings table"
    try:
        ops.spec_for('NOPE')
    except ValueError:
        pass
    else:
        raise AssertionError("spec_for must reject an unknown game")
    print("  spec registry               OK ->", len(games), "specs, all resolve")

    # ── ONI: each spec is its bundled vanilla prefab, slot for slot ───────────
    # A socket the compiled shader has no binding for, or a binding with no
    # socket, is exactly what games/oni/shader_defs.py promises not to do.
    import json
    for ident in ops._ONI_GAMES:
        spec = ops.spec_for(ident)
        path = ops._prefab_preset_path(spec, 'ONI')
        with open(path, encoding="utf-8") as f:
            bound = [b["Texture Type"] for b in json.load(f)["Texture Bindings"]]
        slots = [s.name for s in spec.slots]
        assert sorted(slots) == sorted(bound), \
            f"{ident}: sockets {sorted(set(slots) ^ set(bound))} differ from {os.path.basename(path)}"
        assert ops._classify_oni_preset_spec(path) == ident, \
            f"{os.path.basename(path)} classifies as {ops._classify_oni_preset_spec(path)}, not {ident}"
    print("  ONI specs = prefabs         OK ->", len(ops._ONI_GAMES), "specs, classifier round-trips")

    # ── _wrap: long reader warnings must not vanish or duplicate ──────────────
    long = "roughness: driven by a node chain that cannot be reduced to one image"
    lines = ops._wrap(long, 30)
    assert all(len(x) <= 30 for x in lines), lines
    assert " ".join(lines) == long, "wrapping lost or reordered words"
    assert ops._wrap("", 20) == [""], "must not return an empty list"
    print("  warning wrap                OK ->", len(lines), "lines")

    # ── convert_material: rewires, destroys nothing ──────────────────────────
    spec = ops.spec_for('MHWI')
    mat = bpy.data.materials.new("armour")
    nt = mat.node_tree
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    alb = nt.nodes.new('ShaderNodeTexImage')
    alb.image = bpy.data.images.new("alb", filepath="C:/t/alb.png")
    alb.name = alb.label = "AlbedoMap"
    nt.links.new(alb.outputs['Color'], bsdf.inputs['Base Color'])

    before = {n.name for n in nt.nodes}
    node, ir = ops.convert_material(mat, spec)

    assert node.node_tree is shader_pack.ensure_group(spec)
    # old nodes all still present
    assert before <= {n.name for n in nt.nodes}, \
        f"conversion deleted nodes: {before - {n.name for n in nt.nodes}}"
    # the group drives Surface now, and the old BSDF does not
    surf_sources = {l.from_node for l in out.inputs['Surface'].links}
    assert surf_sources == {node}, surf_sources
    assert not bsdf.outputs['BSDF'].links, "old shader should be disconnected"
    # the slot was picked up losslessly
    assert 'AlbedoMap' in ir.slots
    assert node.inputs['AlbedoMap'].links, "AlbedoMap slot not wired"
    print("  convert_material            OK ->", ir.summary())

    # Converting again must be refused, not stack a second group. A second run
    # would read nothing -- the first moved the source nodes off Material Output
    # -- and wire an empty shader over a working one.
    try:
        ops.convert_material(mat, spec)
    except ops.AlreadyConverted as e:
        assert e.node is node, "should point at the group already in place"
    else:
        raise AssertionError("a second conversion should have been refused")
    assert len([n for n in nt.nodes if n.type == 'GROUP']) == 1
    assert len(out.inputs['Surface'].links) == 1, "Surface must keep one link"
    assert {l.from_node for l in out.inputs['Surface'].links} == {node}
    print("  refuses a second group      OK -> one group, one Surface link")

    # a material with no Material Output at all must still work
    bare = bpy.data.materials.new("bare")
    for n in list(bare.node_tree.nodes):
        bare.node_tree.nodes.remove(n)
    n3, _ = ops.convert_material(bare, spec)
    out3 = ops._material_output(bare.node_tree)
    assert out3 is not None and out3.inputs['Surface'].links
    print("  missing Material Output     OK -> created one")

    # ── placement: nothing new may overlap what was already there ────────────
    wide = bpy.data.materials.new("wide")
    wnt = wide.node_tree
    wb = wnt.nodes.new('ShaderNodeBsdfPrincipled')
    wo = wnt.nodes.new('ShaderNodeOutputMaterial')
    wnt.links.new(wb.outputs['BSDF'], wo.inputs['Surface'])
    # a wide, tall flat tree like the upstream importers build
    placed = []
    for i in range(8):
        t = wnt.nodes.new('ShaderNodeTexImage')
        t.image = bpy.data.images.new(f"w{i}", filepath=f"C:/t/w{i}.png")
        t.name = t.label = ["AlbedoMap", "NormalMap", "RMTMap", "EmissiveMap",
                            "ColorMaskMap", "FxMap", "FurVelocityMap", "spare"][i]
        t.location = (-1800.0 + i * 260.0, -i * 300.0)
        placed.append(t)
    wb.location, wo.location = (400.0, 0.0), (700.0, 0.0)

    old_nodes = list(wnt.nodes)
    old_bottom = min(n.location[1] for n in old_nodes)
    gnode, gir = ops.convert_material(wide, spec)

    # by identity, not by position: conversion moves the old nodes now
    new_nodes = [n for n in wnt.nodes if n not in old_nodes]
    assert new_nodes, "conversion created nothing?"
    # The old tree is shifted up and the new cluster takes its place, so the
    # node the user now cares about is where they are already looking.
    moved = [n for n in wnt.nodes
             if n not in new_nodes and n.type != 'OUTPUT_MATERIAL']
    # Material Output is the fixed landmark every material ends at, and the new
    # group connects to it -- moving it would drag the thing the user navigates by.
    assert wo.location[1] == 0.0 and wo.location[0] == 700.0,         f"Material Output must not move, it is now at {tuple(wo.location)}"
    assert min(n.location[1] for n in moved) > old_bottom,         "the rest of the tree should have been shifted up out of the way"
    lowest_old = min(n.location[1] for n in moved)
    highest_new = max(n.location[1] for n in new_nodes)
    assert highest_new < lowest_old, (
        f"new nodes overlap the shifted tree: highest new y={highest_new}, "
        f"lowest old y={lowest_old}")
    print("  placement clear of tree     OK ->", len(new_nodes),
          "new nodes; old tree shifted up by",
          int(min(n.location[1] for n in moved) - old_bottom))

    # ── a slot-supplied quantity must not also produce a warning ──────────────
    # This is the MHW-Model-Editor case: the normal is built from several images
    # (so the reader cannot reduce it) but NormalMap supplies 'normal' anyway.
    noisy = bpy.data.materials.new("noisy")
    nnt = noisy.node_tree
    nb = nnt.nodes.new('ShaderNodeBsdfPrincipled')
    no = nnt.nodes.new('ShaderNodeOutputMaterial')
    nnt.links.new(nb.outputs['BSDF'], no.inputs['Surface'])
    nm = nnt.nodes.new('ShaderNodeTexImage')
    nm.image = bpy.data.images.new("nrm", filepath="C:/t/nrm.png")
    nm.name = nm.label = "NormalMap"
    extra = nnt.nodes.new('ShaderNodeTexImage')
    extra.image = bpy.data.images.new("detail", filepath="C:/t/detail.png")
    mix = nnt.nodes.new('ShaderNodeMixRGB')
    nnt.links.new(nm.outputs['Color'], mix.inputs['Color1'])
    nnt.links.new(extra.outputs['Color'], mix.inputs['Color2'])
    nmap = nnt.nodes.new('ShaderNodeNormalMap')
    nnt.links.new(mix.outputs['Color'], nmap.inputs['Color'])
    nnt.links.new(nmap.outputs['Normal'], nb.inputs['Normal'])

    raw = readers.read_material(noisy, ops.slot_types_for(spec))
    assert any('normal' in w for w in raw.warnings),         "the reader should still refuse a two-image normal chain"
    nnode, nir = ops.convert_material(noisy, spec)
    assert 'NormalMap' in nir.slots
    assert not any('normal' in w for w in nir.warnings),         f"warning kept although NormalMap supplies 'normal': {nir.warnings}"
    assert nnode.get("mtk_warnings") in (None, []),         f"noise stored on the node: {nnode.get('mtk_warnings')}"
    print("  slot-covered warning gone   OK -> reader warned, apply_ir dropped it")

    # ── sidebar add buttons cover every registered spec ──────────────────────
    assert 'at_cursor' in ops.MTK_OT_AddPackedShader.__annotations__,         "sidebar buttons need at_cursor to avoid a modal grab from the panel"
    panel_src = open(_harness.os.path.join(_harness.ROOT, "core/shader_ops.py"),
                     encoding="utf-8").read()
    assert "for ident, label, _desc in GAME_ITEMS" in panel_src,         "add buttons should be driven by GAME_ITEMS, not hardcoded per game"
    print("  sidebar add buttons         OK -> driven by GAME_ITEMS")

    # ── 3.x gate: register() is a no-op, nothing raises ──────────────────────
    _bpy36, _ns36, ops36, _sp, _ir, _rd = _load_ops((3, 6, 0))
    assert not ops36.MTK_SHADER_AVAILABLE
    registered = []
    sys.modules['bpy'].utils.register_class = lambda c: registered.append(c)
    ops36.register()
    assert registered == [], "register() must do nothing on 3.6"
    ops36.unregister()          # must not raise either
    print("  3.6 gate                    OK -> register/unregister are no-ops")


if __name__ == "__main__":
    run()
    print("PASS")
