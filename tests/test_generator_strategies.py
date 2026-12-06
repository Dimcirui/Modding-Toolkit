"""Run the real analyze_material_strategies against packed-shader materials.

Loads core/mdf_generator_base for real rather than stubbing it, so the strategy
decisions are the ones the addon actually makes. Its texture pipeline is only
touched at call time, not on import, so this works under fake_bpy.

The question this answers: does a converted material's normal always end up on
the BAKE path? It used to -- the group was invisible, so the leftover
disconnected Principled got analysed instead, and its normal comes from a
multi-image blend that genuinely cannot be reduced.
"""

import sys

import _harness


def _load_generator(ns):
    _harness.load("mtk.core.slot_resolver", "core/slot_resolver.py", "mtk.core")
    _harness.load("mtk.core.slot_sources", "core/slot_sources.py", "mtk.core")
    _harness.load("mtk.core.mdf_tex_processor_base",
                  "core/mdf_tex_processor_base.py", "mtk.core")
    gen = _harness.load("mtk.core.mdf_generator_base",
                        "core/mdf_generator_base.py", "mtk.core")
    for name in ("slot_resolver", "slot_sources", "mdf_tex_processor_base",
                 "mdf_generator_base"):
        setattr(sys.modules["mtk.core"], name, sys.modules[f"mtk.core.{name}"])
    return gen


def _converted_like(bpy, shader_pack, SPEC, tmpdir):
    """A material shaped like one convert_material produces.

    Group wired to Material Output, plus the disconnected remains of the
    upstream flat tree -- including a Principled whose normal comes from two
    blended images.
    """
    import os
    mat = bpy.data.materials.new("converted")
    nt = mat.node_tree

    grp = nt.nodes.new('ShaderNodeGroup')
    grp.node_tree = shader_pack.ensure_group(SPEC)
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(grp.outputs['BSDF'], out.inputs['Surface'])

    # leftovers: a Principled with an irreducible normal chain, disconnected
    old = nt.nodes.new('ShaderNodeBsdfPrincipled')

    def img(name):
        p = os.path.join(tmpdir, name)
        open(p, "wb").write(b"x")
        return bpy.data.images.new(name, filepath=p)

    a, b = nt.nodes.new('ShaderNodeTexImage'), nt.nodes.new('ShaderNodeTexImage')
    a.image, b.image = img("n1.png"), img("n2.png")
    mix = nt.nodes.new('ShaderNodeMixRGB')
    nt.links.new(a.outputs['Color'], mix.inputs['Color1'])
    nt.links.new(b.outputs['Color'], mix.inputs['Color2'])
    nmap = nt.nodes.new('ShaderNodeNormalMap')
    nt.links.new(mix.outputs['Color'], nmap.inputs['Color'])
    nt.links.new(nmap.outputs['Normal'], old.inputs['Normal'])

    return mat, nt, grp, img


def run():
    import tempfile
    tmpdir = tempfile.mkdtemp(prefix="mtk_strat_")
    bpy, ns = _harness.setup(version=(4, 3, 0))
    shader_pack = _harness.load_shader_pack(ns)
    defs = _harness.load_mhwi_shader_defs(ns)
    SPEC = defs.SPEC
    gen = _load_generator(ns)
    ss = sys.modules["mtk.core.slot_sources"]
    print("  real generator loaded       OK")

    mat, nt, grp, img = _converted_like(bpy, shader_pack, SPEC, tmpdir)

    # the group must win over the leftover Principled
    node, kind = gen._find_connected_shader(mat)
    assert kind == gen.SHADER_MTK_PACK, f"resolved {kind}, expected the packed shader"
    assert node is grp
    print("  connected shader            OK ->", kind)

    strat = gen.analyze_material_strategies(mat)
    # Nothing is plugged into the group, so every quantity is a typed value.
    for q in ('color', 'roughness', 'metallic', 'alpha', 'normal', 'emissive'):
        assert strat[q][0] == 'SOLID', f"{q} -> {strat[q][0]}, expected SOLID"
    assert strat['normal'][0] != 'BAKE', \
        "normal must not bake just because a disconnected Principled has a blend"
    print("  untouched group             OK -> all SOLID, normal not baked")

    # typed values must survive, not be replaced by a neutral default
    grp.inputs['Base Color'].default_value = (1.0, 0.0, 0.0, 1.0)
    grp.inputs['Roughness'].default_value = 0.3
    strat = gen.analyze_material_strategies(mat)
    assert strat['color'][0] == 'SOLID'
    assert tuple(strat['color'][1])[:3] == (1.0, 0.0, 0.0), strat['color']
    assert abs(strat['roughness'][1] - 0.3) < 1e-6, strat['roughness']
    print("  typed values                OK -> red albedo, roughness 0.3 reach the generator")

    # an NM plugged straight into the colour socket is DIRECT, not BAKE
    nm = nt.nodes.new('ShaderNodeTexImage')
    nm.image = img("nm_direct.png")
    nt.links.new(nm.outputs['Color'], grp.inputs['Normal'])
    strat = gen.analyze_material_strategies(mat)
    assert strat['normal'][0] == 'DIRECT', \
        f"a plain NM texture should be DIRECT, got {strat['normal']}"
    print("  NM into Normal              OK -> DIRECT")

    # through a Normal Map node too, which is what habit produces
    mat2, nt2, grp2, img2 = _converted_like(bpy, shader_pack, SPEC, tmpdir)
    nm2 = nt2.nodes.new('ShaderNodeTexImage')
    nm2.image = img2("nm_via.png")
    nmap2 = nt2.nodes.new('ShaderNodeNormalMap')
    nt2.links.new(nm2.outputs['Color'], nmap2.inputs['Color'])
    nt2.links.new(nmap2.outputs['Normal'], grp2.inputs['Normal'])
    s2 = gen.analyze_material_strategies(mat2)
    assert s2['normal'][0] == 'DIRECT', \
        f"a Normal Map node should be penetrated, got {s2['normal']}"
    print("  NM via Normal Map node      OK -> DIRECT (penetrated)")

    # ── contested slots: both panels filled -> PBR wins by default ────────────
    mat3 = bpy.data.materials.new("contested")
    nt3 = mat3.node_tree
    grp3 = nt3.nodes.new('ShaderNodeGroup')
    grp3.node_tree = shader_pack.ensure_group(SPEC)
    o3 = nt3.nodes.new('ShaderNodeOutputMaterial')
    nt3.links.new(grp3.outputs['BSDF'], o3.inputs['Surface'])

    def mkimg(name):
        import os
        p = os.path.join(tmpdir, name)
        open(p, "wb").write(b"x")
        return bpy.data.images.new(name, filepath=p)

    slot_tex = nt3.nodes.new('ShaderNodeTexImage')
    slot_tex.image = mkimg("slot_rmt.png")
    nt3.links.new(slot_tex.outputs['Color'], grp3.inputs['RMTMap'])

    supplies = ss.find_shader_slot_supplies(mat3)
    assert supplies.get('RMTMap') == ['roughness', 'metallic'], supplies
    # only the slot is filled so far -> nothing contested
    assert ss.shader_pbr_contributions(mat3) == {}, \
        "an untouched PBR panel must contribute nothing"
    print("  supplies + contributions    OK ->", supplies.get('RMTMap'))

    # now type a roughness as well: that is the ambiguous case
    grp3.inputs['Roughness'].default_value = 0.2
    given = ss.shader_pbr_contributions(mat3)
    assert given.get('roughness') == 'VALUE', given
    contested = {s for s, qs in supplies.items() if any(q in given for q in qs)}
    assert contested == {'RMTMap'}, contested
    print("  contested detection         OK ->", contested)

    # an image on the PBR side reads as IMAGE, not VALUE
    rt = nt3.nodes.new('ShaderNodeTexImage')
    rt.image = mkimg("pbr_rough.png")
    nt3.links.new(rt.outputs['Color'], grp3.inputs['Roughness'])
    assert ss.shader_pbr_contributions(mat3).get('roughness') == 'IMAGE'
    print("  linked socket               OK -> IMAGE")


if __name__ == "__main__":
    run()
    print("PASS")
