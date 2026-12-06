"""core.slot_sources — slot-named node discovery and staging."""

import os
import tempfile

import _harness

TMP = tempfile.mkdtemp(prefix="mtk_test_sources_")


def _mkfile(name, data=b'x'):
    p = os.path.join(TMP, name)
    with open(p, 'wb') as f:
        f.write(data)
    return p


class Img:
    def __init__(self, filepath='', source='FILE'):
        self.filepath, self.source = filepath, source


class Node:
    def __init__(self, name, ntype='TEX_IMAGE', image=None, label='',
                 node_tree=None):
        self.name, self.type, self.image, self.label = name, ntype, image, label
        # Real group nodes always carry this; without it the double would make
        # find_packed_shader_node look broken when it is not.
        self.node_tree = node_tree


class Tree:
    def __init__(self, nodes):
        self.nodes = nodes


class Mat:
    def __init__(self, nodes, use_nodes=True):
        self.use_nodes, self.node_tree = use_nodes, Tree(nodes)


def run():
    bpy, ns = _harness.setup()
    ss = _harness.load_standalone("mtk.core.slot_sources", "core/slot_sources.py")

    real_png = _mkfile("albedo.png")
    real_tga = _mkfile("nrro.tga")
    real_tex = _mkfile("packed.tex")
    shared   = _mkfile("shared.png")

    SLOTS = ["AlbedoMap", "NormalRoughnessOcclusionMap", "ColorMaskMap",
             "DetailMaskMap", "FxMap", "ArrayMap", "EmissiveMap"]

    mat = Mat([
        Node("AlbedoMap",                   image=Img(real_png)),
        Node("NormalRoughnessOcclusionMap", image=Img(real_tga)),
        # the 1x1 GENERATED placeholder both importers create for a missing file
        Node("ColorMaskMap",                image=Img('', source='GENERATED')),
        # Blender uniquified the name; label still carries the slot
        Node("DetailMaskMap.001",           image=Img(shared), label="DetailMaskMap"),
        # .tex is the game container, texconv cannot read it
        Node("FxMap",                       image=Img(real_tex)),
        # RE Mesh Editor array textures are a pass-through GROUP, no single file
        Node("ArrayMap", ntype='GROUP',     image=None),
        # image datablock with no filepath
        Node("EmissiveMap",                 image=Img('')),
    ])

    got = ss.find_slot_images(mat, SLOTS)
    exp = {"AlbedoMap": real_png,
           "NormalRoughnessOcclusionMap": real_tga,
           "DetailMaskMap": shared}
    assert got == exp, f"\n got={got}\n exp={exp}"
    print("  find_slot_images            OK ->", sorted(got))

    assert ss.find_slot_images(mat, ["AlbedoMap"]) == {"AlbedoMap": real_png}
    assert ss.find_slot_images(None, SLOTS) == {}
    assert ss.find_slot_images(Mat([], use_nodes=False), SLOTS) == {}
    assert ss.find_slot_images(mat, []) == {}
    print("  filtering / degenerate      OK")

    # Two slots sourcing the same basename must stage to distinct stems, or
    # texconv's output collides in temp_dir under different sRGB flags.
    s1 = ss.stage_source_file(shared, TMP, "helm", "DetailMaskMap")
    s2 = ss.stage_source_file(shared, TMP, "helm", "AlbedoMap")
    assert s1 != s2, (s1, s2)
    assert os.path.isfile(s1) and os.path.isfile(s2)
    assert os.path.basename(s1) == "helm_detailmaskmap_direct.png", s1
    # extension preserved, so write_slot_tex still routes .dds sources right
    s3 = ss.stage_source_file(_mkfile("packed2.dds"), TMP, "helm", "RMTMap")
    assert s3.endswith(".dds"), s3
    print("  stage_source_file           OK ->", os.path.basename(s1),
          "/", os.path.basename(s3))

    _shader_sources(bpy, ns, ss)


def _shader_sources(bpy, ns, ss):
    """Reading slots from the packed shader's own sockets."""
    import sys
    shader_pack = _harness.load_shader_pack(ns)
    sys.modules["mtk.core"].shader_pack = shader_pack
    defs = _harness.load_mhwi_shader_defs(ns)
    SPEC = defs.SPEC
    slot_types = [s.name for s in SPEC.slots]

    mat = bpy.data.materials.new("packed")
    nt = mat.node_tree
    grp = nt.nodes.new('ShaderNodeGroup')
    grp.node_tree = shader_pack.ensure_group(SPEC)

    # An image the user wired by hand: Blender names the node "Image Texture"
    # (or the localised equivalent), so a name-based search cannot find it.
    hand = nt.nodes.new('ShaderNodeTexImage')
    hand.image = bpy.data.images.new("hand", filepath=_mkfile("hand.png"))
    assert hand.name != "RMTMap", "test premise: the node is not named after a slot"
    nt.links.new(hand.outputs['Color'], grp.inputs['RMTMap'])

    # ...and one reached through a reroute, which should still resolve
    via = nt.nodes.new('ShaderNodeTexImage')
    via.image = bpy.data.images.new("via", filepath=_mkfile("via.png"))
    rr = nt.nodes.new('NodeReroute')
    nt.links.new(via.outputs['Color'], rr.inputs[0])
    nt.links.new(rr.outputs[0], grp.inputs['AlbedoMap'])

    got = ss.find_shader_slot_images(mat, slot_types)
    assert set(got) == {"RMTMap", "AlbedoMap"}, got
    assert os.path.basename(got["RMTMap"]) == "hand.png"
    assert os.path.basename(got["AlbedoMap"]) == "via.png", "reroute not followed"
    print("  find_shader_slot_images     OK ->", sorted(got),
          "(incl. one through a reroute)")

    assert ss.find_packed_shader_node(mat) is grp
    plain = bpy.data.materials.new("plain")
    assert ss.find_packed_shader_node(plain) is None,         "a material with no group must not match"

    # authority: a socket is explicit, a slot-named node is only a convention
    named = nt.nodes.new('ShaderNodeTexImage')
    named.image = bpy.data.images.new("nm2", filepath=_mkfile("nm2.png"))
    named.name = named.label = "NormalMap"
    src = ss.find_slot_sources(mat, slot_types)
    assert src["RMTMap"][1] == ss.AUTHORITY_SHADER
    assert src["NormalMap"][1] == ss.AUTHORITY_NAME
    print("  source authority            OK -> RMTMap=SHADER, NormalMap=NAME")

    # a socket wins over a same-slot node name
    clash = nt.nodes.new('ShaderNodeTexImage')
    clash.image = bpy.data.images.new("clash", filepath=_mkfile("clash.png"))
    clash.name = clash.label = "RMTMap"
    src2 = ss.find_slot_sources(mat, slot_types)
    assert os.path.basename(src2["RMTMap"][0]) == "hand.png",         "the socket should win over a slot-named node"
    assert src2["RMTMap"][1] == ss.AUTHORITY_SHADER
    print("  socket beats node name      OK")


if __name__ == "__main__":
    run()
    print("PASS")
