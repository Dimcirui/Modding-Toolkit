"""core.shader_pack + games.mhwi.shader_defs — build the group and check its shape.

Cannot verify that Blender *accepts* the socket_type strings; only a real
Blender can, via scripts/verify_shader_pack.py.  This does catch socket-name
typos, duplicate names, wrong panel assignment, defaults that break the
combiner identities, drift from the exporter's slot table, and any wire() that
references an input the spec never declared.
"""

import _harness


def run():
    bpy, ns = _harness.setup(version=(4, 3, 0))
    assert ns.compat.MTK_SHADER_AVAILABLE, "4.3 must be supported"

    shader_pack = _harness.load_shader_pack(ns)
    defs = _harness.load_mhwi_shader_defs(ns)
    SPEC = defs.SPEC
    print("  spec loaded                 OK ->", SPEC.group_name, SPEC.shader_id)

    # Every label key must resolve, or tooltips silently render the raw key.
    keys = ([SPEC.pbr_panel_key, SPEC.slot_panel_key]
            + [s.label_key for s in SPEC.slots]
            + [s.label_key for s in SPEC.pbr])
    missing = [k for k in keys if k not in ns.i18n_strings.STRINGS]
    assert not missing, f"i18n keys missing: {missing}"
    print("  i18n keys present           OK ->", len(keys), "keys")

    group = shader_pack.ensure_group(SPEC)
    print("  ensure_group built          OK ->", len(list(group.nodes)),
          "nodes,", len(group.links), "links")

    assert group.get(shader_pack.TAG) == SPEC.shader_id
    assert shader_pack.ensure_group(SPEC) is group, "must reuse a matching group"
    assert len(bpy.data.node_groups) == 1, list(bpy.data.node_groups.keys())
    print("  idempotent reuse            OK")

    items = group.interface.items_tree
    sockets = [i for i in items if i.item_type == 'SOCKET']
    names = [i.name for i in sockets]
    dupes = sorted({n for n in names if names.count(n) > 1})
    assert not dupes, f"duplicate socket names: {dupes}"

    # Cross-check against the exporter's authoritative table rather than a copy.
    slot_defs = _harness.read_literal("games/mhwi/mrl3_tex_processor.py",
                                      "MHWI_MRL3_SLOT_DEFS")
    real = [s for s, _label, _pbr in slot_defs]
    for slot in real:
        assert slot in names, f"no socket for game slot {slot}"
    assert [s.name for s in SPEC.slots] == real, (
        f"slot set/order drifted from MHWI_MRL3_SLOT_DEFS\n"
        f"  spec: {[s.name for s in SPEC.slots]}\n  real: {real}")
    # the slots we preview are exactly the ones with a composition recipe
    recipe = {s for s, _l, pbr in slot_defs if pbr}
    assert {s.name for s in SPEC.slots if s.display} == recipe, (
        f"display flags disagree with composable slots: "
        f"{ {s.name for s in SPEC.slots if s.display} } vs {recipe}")
    print("  slot contract               OK -> read", len(real),
          "slots from MHWI_MRL3_SLOT_DEFS")

    panels = [i for i in items if i.item_type == 'PANEL']
    assert len(panels) == 2, panels
    pbr_panel, slot_panel = panels
    assert pbr_panel.default_closed is False, "PBR panel must open by default"
    assert slot_panel.default_closed is True, "slot panel must be closed"
    by_name = {i.name: i for i in sockets}
    for s in SPEC.pbr:
        assert by_name[s.name].parent is pbr_panel, f"{s.name} outside PBR panel"
    for s in SPEC.slots:
        assert by_name[s.name].parent is slot_panel, f"{s.name} outside slot panel"
    print("  panel layout                OK ->", pbr_panel.name, "/", slot_panel.name)

    # Combiner identities: filling only one panel must yield the typed value.
    assert by_name['AlbedoMap'].default_value == (1.0, 1.0, 1.0, 1.0)
    assert by_name['AlbedoMap Alpha'].default_value == 1.0
    assert by_name['RMTMap'].default_value[0] == 1.0, "RMT.R neutral must be 1.0 (multiply)"
    assert by_name['RMTMap'].default_value[1] == 0.0, "RMT.G neutral must be 0.0 (add)"
    assert by_name['EmissiveMap'].default_value[:3] == (0.0, 0.0, 0.0)
    assert by_name['NormalMap'].default_value == (0.5, 0.5, 1.0, 1.0), "flat tangent normal"
    assert by_name['Roughness'].default_value == 1.0
    assert by_name['Alpha'].default_value == 1.0
    assert by_name['Metallic'].default_value == 0.0
    assert by_name['Emission'].default_value == (0.0, 0.0, 0.0, 1.0)
    # Normal is a *colour* now: you plug the NM image in directly. Flat
    # (0.5, 0.5, 1.0) is the identity for the deviation blend, so connecting
    # only one of the two normal inputs passes it through untouched.
    assert by_name['Normal'].socket_type == 'NodeSocketColor', \
        "PBR Normal should take an NM texture directly, not a vector"
    assert by_name['Normal'].default_value == (0.5, 0.5, 1.0, 1.0), \
        "PBR Normal must default to flat, the deviation-blend identity"
    # AO is multiplied into base colour, so white is its identity.
    assert by_name['AO'].default_value == (1.0, 1.0, 1.0, 1.0), \
        "AO is multiplied in, so white must be the identity"
    assert by_name['AO Strength'].default_value == 0.5, "AO Strength default is 0.5"
    # Base Color must be the multiplicative identity, or plugging into
    # AlbedoMap alone comes out darkened by the PBR default.
    assert by_name['Base Color'].default_value == (1.0, 1.0, 1.0, 1.0), \
        "Base Color must be white: it is multiplied with AlbedoMap"
    # non_color mirrors MHWI_SRGB_SLOT_TYPES; a normal map decoded as
    # sRGB is already mangled before the group sees it.
    srgb = {s.name for s in list(SPEC.slots) + list(SPEC.pbr)
            if not s.non_color}
    assert srgb == {'AlbedoMap', 'EmissiveMap', 'Base Color', 'Emission'}, srgb
    print("  combiner identities         OK")

    # Only the six base socket types are valid arguments to new_socket();
    # fake_bpy enforces this, so reaching here means none slipped through.
    for s in sockets:
        assert s.socket_type in _harness.fake_bpy.VALID_SOCKET_TYPES, \
            f"{s.name}: {s.socket_type} is not a base socket type"

    # Numeric ranges must be explicit: NodeTreeInterfaceSocketFloat documents
    # min and max as both defaulting to 0.0, which would clamp to zero.
    for n in ('Alpha', 'Roughness', 'Metallic', 'AO Strength',
              'AlbedoMap Alpha'):
        s = by_name[n]
        assert (s.min_value, s.max_value) == (0.0, 1.0), \
            f"{n} range not set explicitly: {(s.min_value, s.max_value)}"
        assert s.subtype == 'FACTOR', f"{n} should be a 0..1 slider, got {s.subtype}"
    assert by_name['Emission Strength'].min_value == 0.0, "emission must not go negative"
    print("  socket types / ranges       OK")

    # The minimum a preview has to support.
    for required in ('Base Color', 'Emission', 'Roughness', 'Metallic',
                     'Alpha', 'Normal', 'AO', 'AO Strength'):
        assert required in by_name, f"PBR panel is missing {required}"
    print("  minimum PBR set present     OK")

    bsdf = next(n for n in group.nodes if n.bl_idname == 'ShaderNodeBsdfPrincipled')
    driven = {b.name for a, b in group.links if b.node is bsdf}
    for expected in ('Base Color', 'Alpha', 'Roughness', 'Metallic', 'Normal',
                     'Emission Color', 'Emission Strength'):
        assert expected in driven, f"Principled.{expected} left unconnected"
    out = next(n for n in group.nodes if n.bl_idname == 'NodeGroupOutput')
    assert any(b.node is out and a.node is bsdf for a, b in group.links), \
        "BSDF not connected to the group output"
    print("  principled tail             OK ->", len(driven), "inputs driven")

    # AO and both normal inputs must be consumed, not just declared.
    gin0 = next(n for n in group.nodes if n.bl_idname == 'NodeGroupInput')
    driven_from = {a.name for a, _b in group.links if a.node is gin0}
    for required in ('AO', 'AO Strength', 'Normal', 'NormalMap'):
        assert required in driven_from, f"{required} declared but never used"
    # one Normal Map node only: the two normal inputs are blended as
    # colours before a single tangent-space decode
    nmaps = [n for n in group.nodes if n.bl_idname == 'ShaderNodeNormalMap']
    assert len(nmaps) == 1, f"expected one Normal Map node, got {len(nmaps)}"
    assert abs(nmaps[0].inputs['Strength'].default_value - 1.0) < 1e-6, \
        "with z reconstructed there is nothing to compensate for"
    # z must be solved for, not forced: a SQRT means the real
    # sqrt(1 - x^2 - y^2) is being computed.
    ops_used = {getattr(n, 'operation', None) for n in group.nodes}
    assert "SQRT" in ops_used, "blue channel is not being reconstructed"
    print("  AO + normal wiring          OK -> one decode, z solved, strength 1.0")

    # display=False slots must be declared but genuinely unwired.
    gin = next(n for n in group.nodes if n.bl_idname == 'NodeGroupInput')
    used = {a.name for a, b in group.links if a.node is gin}
    for s in SPEC.slots:
        if s.display:
            assert s.name in used, f"{s.name} is display=True but never wired"
        else:
            assert s.name not in used, f"{s.name} is display=False but was wired"
    print("  display flags honoured      OK -> wired:",
          sorted(used & {s.name for s in SPEC.slots}))

    # 3.x must gate off rather than crash.
    _harness.fake_bpy.install(version=(3, 6, 0))
    c36 = _harness.load("mtk.core.compat36", "core/compat.py", "mtk.core")
    assert not c36.MTK_SHADER_AVAILABLE, "3.6 must not be supported"
    assert c36.MIN_VERSION['MTK_SHADER'] == (4, 0, 0)
    print("  3.6 gate                    OK -> MTK_SHADER_AVAILABLE = False")


if __name__ == "__main__":
    run()
    print("PASS")
