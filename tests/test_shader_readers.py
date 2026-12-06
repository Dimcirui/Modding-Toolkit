"""core.shader_readers + shader_pack.apply_ir.

The case that matters most: a material imported by one of the upstream addons has
*both* slot-named Image nodes and a Principled BSDF. The group combines its two
panels, so filling both would apply a quantity twice — base colour would come out
as image x image. apply_ir must leave a PBR socket neutral whenever a populated
slot already supplies that quantity.
"""

import _harness


def _mat(bpy, name="M"):
    """A material with a Principled wired to a Material Output."""
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat, nt, bsdf


def _tex(bpy, nt, image_name, slot_name=None, source='FILE'):
    img = bpy.data.images.new(image_name, filepath=f"C:/t/{image_name}.png",
                              source=source)
    n = nt.nodes.new('ShaderNodeTexImage')
    n.image = img
    if slot_name:
        n.name = slot_name
        n.label = slot_name
    return n, img


def run():
    bpy, ns = _harness.setup(version=(4, 3, 0))
    shader_pack = _harness.load_shader_pack(ns)
    defs = _harness.load_mhwi_shader_defs(ns)
    SPEC = defs.SPEC

    ir_mod = _harness.load("mtk.core.shader_ir", "core/shader_ir.py", "mtk.core")
    import sys
    sys.modules["mtk.core"].shader_ir = ir_mod

    # shader_readers imports mdf_generator_base, which drags in the texture
    # pipeline (ctypes DLL wrappers). Stub the two helpers it actually needs
    # from there plus slot_sources, rather than loading that whole tree.
    gen = _harness.load_standalone("mtk.core.slot_sources", "core/slot_sources.py")
    sys.modules["mtk.core"].slot_sources = gen
    readers = _load_readers(ns, ir_mod, gen)

    slot_types = [s.name for s in SPEC.slots]

    # ── read_principled: each recognised node shape ───────────────────────────
    mat, nt, bsdf = _mat(bpy, "principled")
    alb, alb_img = _tex(bpy, nt, "albedo")
    nt.links.new(alb.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(alb.outputs['Alpha'], bsdf.inputs['Alpha'])

    nrm, nrm_img = _tex(bpy, nt, "normal")
    nmap = nt.nodes.new('ShaderNodeNormalMap')
    nt.links.new(nrm.outputs['Color'], nmap.inputs['Color'])
    nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])

    rmt, rmt_img = _tex(bpy, nt, "rmt")
    sep = nt.nodes.new('ShaderNodeSeparateColor')
    nt.links.new(rmt.outputs['Color'], sep.inputs['Color'])
    nt.links.new(sep.outputs['Green'], bsdf.inputs['Metallic'])

    bsdf.inputs['Roughness'].default_value = 0.35

    ir = readers.read_principled(mat)
    assert ir.source == ir_mod.SRC_PRINCIPLED
    assert ir.pbr['color'].image is alb_img
    assert ir.pbr['color'].channel == 'R'
    assert ir.pbr['alpha'].image is alb_img and ir.pbr['alpha'].channel == 'A'
    assert ir.pbr['normal'].image is nrm_img, "should penetrate the Normal Map node"
    assert ir.pbr['metallic'].image is rmt_img
    assert ir.pbr['metallic'].channel == 'G', "Separate Color channel lost"
    assert abs(ir.pbr['roughness'] - 0.35) < 1e-6, "unlinked socket constant lost"
    assert any('channel G' in w for w in ir.warnings), ir.warnings
    print("  read_principled             OK ->", ir.summary())

    # a genuine multi-image chain cannot be reduced: warn, do not guess
    mat2, nt2, bsdf2 = _mat(bpy, "mixed")
    a, _ = _tex(bpy, nt2, "a")
    b, _ = _tex(bpy, nt2, "b")
    mix = nt2.nodes.new('ShaderNodeMixRGB')
    nt2.links.new(a.outputs['Color'], mix.inputs['Color1'])
    nt2.links.new(b.outputs['Color'], mix.inputs['Color2'])
    nt2.links.new(mix.outputs['Color'], bsdf2.inputs['Base Color'])
    ir2 = readers.read_principled(mat2)
    assert 'color' not in ir2.pbr, "a two-image mix must not be reduced to one"
    assert any('node chain' in w for w in ir2.warnings), ir2.warnings
    print("  multi-image chain warns     OK")

    # ── read_flat_slots ───────────────────────────────────────────────────────
    mat3, nt3, bsdf3 = _mat(bpy, "imported")
    _, a_img = _tex(bpy, nt3, "pl_alb", slot_name="AlbedoMap")
    _, r_img = _tex(bpy, nt3, "pl_rmt", slot_name="RMTMap")
    _tex(bpy, nt3, "missing", slot_name="FxMap", source='GENERATED')
    flat = readers.read_flat_slots(mat3, slot_types)
    assert set(flat.slots) == {"AlbedoMap", "RMTMap"}, flat.slots
    assert flat.slots["AlbedoMap"].image is a_img
    assert "FxMap" not in flat.slots, "1x1 GENERATED placeholder must be skipped"
    print("  read_flat_slots             OK ->", sorted(flat.slots))

    # ── read_material: slots layered under the shader read ────────────────────
    # Wire the albedo slot node into Principled as well, which is exactly what
    # the upstream importers produce: slot-named nodes *and* a live Principled.
    nt3.links.new(nt3.nodes["AlbedoMap"].outputs['Color'],
                  bsdf3.inputs['Base Color'])
    merged = readers.read_material(mat3, slot_types)
    assert merged.source == ir_mod.SRC_PRINCIPLED
    assert set(merged.slots) == {"AlbedoMap", "RMTMap"}, \
        "flat slots must survive the merge"
    assert 'color' in merged.pbr, "the Principled read should still be present"
    print("  read_material merge         OK ->", merged.summary())

    # ── apply_ir: no double application ───────────────────────────────────────
    target, tnt, _ = _mat(bpy, "target")
    node = tnt.nodes.new('ShaderNodeGroup')
    node.bind_group(shader_pack.ensure_group(SPEC))

    before = {s.name: node.inputs[s.name].default_value for s in SPEC.pbr}
    created = shader_pack.apply_ir(node, SPEC, merged, node_tree=tnt)

    linked_slots = {s.name for s in SPEC.slots if node.inputs[s.name].links}
    assert linked_slots == {"AlbedoMap", "RMTMap"}, linked_slots
    assert node.inputs["AlbedoMap Alpha"].links, "slot alpha must be wired too"

    # AlbedoMap supplies color+alpha, RMTMap supplies roughness+metallic.
    # None of those four PBR sockets may be touched, or the value applies twice.
    for q, sock in (('color', 'Base Color'), ('alpha', 'Alpha'),
                    ('roughness', 'Roughness'), ('metallic', 'Metallic')):
        assert not node.inputs[sock].links, \
            f"{sock} was wired even though a slot supplies {q}"
        assert node.inputs[sock].default_value == before[sock], \
            f"{sock} default changed though a slot supplies {q} " \
            f"({before[sock]} -> {node.inputs[sock].default_value})"
    print("  apply_ir no double-apply    OK -> slots win for",
          "color/alpha/roughness/metallic")

    # every created node is an Image Texture, channel-packed
    assert created and all(n.type == 'TEX_IMAGE' for n in created), created
    assert all(n.image.alpha_mode == 'CHANNEL_PACKED' for n in created), \
        "channel-packed is required: the games store unrelated data per channel"
    # Slot nodes must carry the slot type as their *name*, not only their label:
    # Blender localises a new node's name from the UI language, so relying on the
    # label alone would make the round-trip depend on a fallback.
    assert {n.name for n in created} == {"AlbedoMap", "RMTMap"}, \
        f"slot nodes should be named after their slot: {[n.name for n in created]}"
    # and the round trip must actually find them again by name
    reread = readers.read_flat_slots(target, slot_types)
    assert set(reread.slots) == {"AlbedoMap", "RMTMap"}, reread.slots
    print("  apply_ir image nodes        OK ->", len(created),
          "created, re-read by name")

    # ── apply_ir with PBR only: the socket must actually be filled ────────────
    t2, t2nt, _ = _mat(bpy, "pbr_only")
    n2 = t2nt.nodes.new('ShaderNodeGroup')
    n2.bind_group(shader_pack.ensure_group(SPEC))
    pbr_ir = ir_mod.MaterialIR(source=ir_mod.SRC_PRINCIPLED)
    pbr_ir.pbr['roughness'] = 0.25
    pbr_ir.pbr['color'] = ir_mod.ImageRef(bpy.data.images.new("c2"), 'R')
    pbr_ir.params['Emission Strength'] = 3.0
    shader_pack.apply_ir(n2, SPEC, pbr_ir, node_tree=t2nt)
    assert abs(n2.inputs['Roughness'].default_value - 0.25) < 1e-6
    assert n2.inputs['Base Color'].links, "an ImageRef must be wired, not assigned"
    assert abs(n2.inputs['Emission Strength'].default_value - 3.0) < 1e-6, \
        "ir.params should fill non-PBR sockets"
    print("  apply_ir pbr-only path      OK")

    # ── warnings are surfaced, never swallowed ────────────────────────────────
    warn_ir = ir_mod.MaterialIR(source=ir_mod.SRC_MMD_DEV)
    warn_ir.warn("something was approximated")
    t3, t3nt, _ = _mat(bpy, "warned")
    n3 = t3nt.nodes.new('ShaderNodeGroup')
    n3.bind_group(shader_pack.ensure_group(SPEC))
    shader_pack.apply_ir(n3, SPEC, warn_ir, node_tree=t3nt)
    assert n3["mtk_warnings"] == ["something was approximated"]
    assert ir_mod.SRC_MMD_DEV in n3.label, n3.label
    print("  warnings on the node        OK ->", n3.label)

    # ── every slot's `supplies` must name real PBR sockets ────────────────────
    pbr_types = {s.pbr_type for s in SPEC.pbr if s.pbr_type}
    for s in SPEC.slots:
        unknown = set(s.supplies) - pbr_types
        assert not unknown, f"{s.name}.supplies names non-existent sockets: {unknown}"
    # and the composable slots should all declare something
    for s in SPEC.slots:
        if s.display:
            assert s.supplies, f"{s.name} previews but declares no supplies"
    print("  supplies consistency        OK")


def _load_readers(ns, ir_mod, slot_sources):
    """Load shader_readers with mdf_generator_base's helpers stubbed.

    mdf_generator_base pulls in the ctypes texture pipeline, which has no place
    in a unit test. Only the node-walk helpers and shader constants are needed,
    and they are small and stable enough to mirror here — the real ones are
    exercised by the addon itself.
    """
    import sys, types

    stub = types.ModuleType("mtk.core.mdf_generator_base")

    def _collect_tex_images(node, found, visited):
        if id(node) in visited:
            return
        visited.add(id(node))
        if node.type == 'TEX_IMAGE':
            found.append(node)
            return
        for inp in node.inputs:
            if inp.is_linked:
                _collect_tex_images(inp.links[0].from_node, found, visited)

    def _find(material, ntype):
        if not material or not material.use_nodes:
            return None
        for n in material.node_tree.nodes:
            if n.type == ntype:
                return n
        return None

    stub._collect_tex_images = _collect_tex_images
    stub._find_principled_bsdf = lambda m: _find(m, 'BSDF_PRINCIPLED')
    stub._find_emission_shader = lambda m: _find(m, 'EMISSION')
    stub._find_mmd_shader_dev = lambda m: None
    stub.SHADER_PRINCIPLED = 'principled'
    stub.SHADER_EMISSION = 'emission'
    stub.SHADER_MMD_DEV = 'mmd_shader_dev'
    stub.PRINCIPLED_INPUT_MAP = {
        'color': 'Base Color', 'metallic': 'Metallic', 'roughness': 'Roughness',
        'normal': 'Normal', 'alpha': 'Alpha', 'emissive': 'Emission Color',
    }

    def detect_shader_type(m):
        if _find(m, 'BSDF_PRINCIPLED'):
            return 'principled'
        if _find(m, 'EMISSION'):
            return 'emission'
        return 'unknown'

    stub.detect_shader_type = detect_shader_type
    sys.modules["mtk.core.mdf_generator_base"] = stub
    sys.modules["mtk.core"].mdf_generator_base = stub

    return _harness.load("mtk.core.shader_readers", "core/shader_readers.py",
                         "mtk.core")


if __name__ == "__main__":
    run()
    print("PASS")
