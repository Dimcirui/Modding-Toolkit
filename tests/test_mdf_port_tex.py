"""core.mdf_port_tex -- cross-game slot correspondence, layout comparison, and the
.tex <-> DDS byte round trip the texture repack depends on.

The channel-math half (unpack_channels/repack_slot) needs bpy and texconv, so it is
out of scope here (see the blender-verify skill for that check); this covers the
pure-Python pieces: which destination slot a source texture lands on, whether two
slots' channel layouts already match (passthrough vs. real repack), and the .tex
reader/writer this all sits on top of.
"""

import os
import random
import sys
import types

import _harness


def _load_game_tex_processor(game):
    """games/<game>/mdf_tex_processor.py, into the synthetic mtk.games.<game>
    package -- mirrors _harness.load_shader_defs, generalized past shader_defs."""
    pkg_name = f"mtk.games.{game}"
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [os.path.join(_harness.ROOT, "games", game)]
        sys.modules[pkg_name] = pkg
        setattr(sys.modules["mtk.games"], game, pkg)
    return _harness.load(f"{pkg_name}.mdf_tex_processor",
                         f"games/{game}/mdf_tex_processor.py", pkg_name)


def run():
    bpy, ns = _harness.setup(version=(4, 3, 0))
    mpt = _harness.load_standalone("mdf_port_tex", "core/mdf_port_tex.py")

    # mdf_tex_processor_base + its own deps, into mtk.core -- games/*/mdf_tex_processor.py
    # imports it via "...core.mdf_tex_processor_base", so it has to already be
    # sys.modules["mtk.core.mdf_tex_processor_base"] before the games/ load below.
    _harness.load("mtk.core.slot_resolver", "core/slot_resolver.py", "mtk.core")
    _harness.load("mtk.core.re_normal_pack", "core/re_normal_pack.py", "mtk.core")
    mtpb = _harness.load("mtk.core.mdf_tex_processor_base", "core/mdf_tex_processor_base.py", "mtk.core")

    re4_tp = _load_game_tex_processor("re4")
    re9_tp = _load_game_tex_processor("re9")
    RE4_SLOT_CHANNEL_MAPS = re4_tp.RE4_SLOT_CHANNEL_MAPS
    RE9_SLOT_CHANNEL_MAPS = re9_tp.RE9_SLOT_CHANNEL_MAPS
    BASE_SLOT_CHANNEL_MAPS = mtpb.BASE_SLOT_CHANNEL_MAPS

    # ── 1. layout comparison is mechanical, not a maintained list ────────────
    # Same layout across games -> passthrough.
    assert mpt.layouts_equal('BaseDielectricMap', 'BaseDielectricMap',
                             BASE_SLOT_CHANNEL_MAPS, BASE_SLOT_CHANNEL_MAPS)
    assert mpt.layouts_equal('NormalRoughnessMap', 'NRMR_NRRTMap',
                             BASE_SLOT_CHANNEL_MAPS, BASE_SLOT_CHANNEL_MAPS)
    # MHWS's NRRO packs AO into B via the octahedral encode; RE4/RE9's plain
    # NormalRoughnessMap has no third channel at all -- genuinely different.
    assert not mpt.layouts_equal('NormalRoughnessOcclusionMap', 'NormalRoughnessMap',
                                 BASE_SLOT_CHANNEL_MAPS, RE4_SLOT_CHANNEL_MAPS)
    # Same fact, MHRS's own slot name: NRMR_NRRTMap is the plain-normal layout
    # (no AO), not NRRO's octahedral one -- pins the bug the MHWI -> MHRS mrl3
    # relay hit when it assumed these two were interchangeable (2026-09-05).
    assert not mpt.layouts_equal('NormalRoughnessOcclusionMap', 'NRMR_NRRTMap',
                                 BASE_SLOT_CHANNEL_MAPS, BASE_SLOT_CHANNEL_MAPS)
    print("  layouts_equal                OK -> passthrough vs. real repack, by table not by list")

    # ── 2. cross-game slot correspondence ────────────────────────────────────
    # Shared-vocabulary slots match by exact name.
    assert mpt.find_dst_slot_type('BaseDielectricMap', {'BaseDielectricMap', 'EmissiveMap'}) \
        == 'BaseDielectricMap'
    # MHWS's NRRO has no same-name counterpart in an RE4/RE9-shaped preset, but
    # exactly one same-family ("normal") slot does exist -- NormalRoughnessMap.
    assert mpt.find_dst_slot_type('NormalRoughnessOcclusionMap', {'NormalRoughnessMap', 'BaseDielectricMap'}) \
        == 'NormalRoughnessMap'
    # No family member on the destination at all -> unresolved, not guessed.
    assert mpt.find_dst_slot_type('EmissiveMap', {'BaseDielectricMap', 'NormalRoughnessMap'}) is None
    # Two same-family candidates would be ambiguous -- refuse rather than pick one.
    assert mpt.find_dst_slot_type('NormalRoughnessOcclusionMap',
                                  {'NormalRoughnessMap', 'NormalRoughnessCavityMap'}) is None
    print("  find_dst_slot_type           OK -> exact name, then unique same-family, else None")

    # ── 2b. the actual MHWS -> MHRS pair (assets/mdf_presets/mhrs/standard.json's
    # own binding list), which is what the mrl3 port's relay resolves against.
    MHRS_STANDARD_SLOTS = {
        'BaseDielectricMap', 'NRMR_NRRTMap', 'AlphaMap', 'UserColorchangeMap',
        'FurVelocityMap', 'FxMap', 'EmissiveMap', 'FurTex',
    }
    # MHWS's NRRO has no same-name slot in MHRS's own prefab, but exactly one
    # same-family ("normal") slot does -- NRMR_NRRTMap.
    assert mpt.find_dst_slot_type('NormalRoughnessOcclusionMap', MHRS_STANDARD_SLOTS) \
        == 'NRMR_NRRTMap'
    # MHWS's ATOS has no family member in MHRS's prefab at all -- MHRS's
    # 'standard' shader has no AO/translucency-carrying slot, period (see
    # games/mhrs/shader_defs.py's own docstring), so this must stay unresolved
    # rather than land on the unrelated 'AlphaMap'.
    assert mpt.find_dst_slot_type('AlphaTranslucentOcclusionSSSMap', MHRS_STANDARD_SLOTS) is None
    print("  find_dst_slot_type (MHRS)    OK -> NRRO -> NRMR_NRRTMap by family, ATOS unresolved")

    # ── 2c. MHWS -> ONI: the target splits alpha out of the packed slot ─────────
    pkg = "mtk.games.oni"
    if pkg not in sys.modules:
        m = types.ModuleType(pkg)
        m.__path__ = [os.path.join(_harness.ROOT, "games", "oni")]
        sys.modules[pkg] = m
    oni = _harness.load(f"{pkg}.tex_config", "games/oni/tex_config.py", pkg)
    import json

    def slots(arch):
        with open(os.path.join(_harness.ROOT, "assets", "mdf_presets", "oni", f"{arch}.json"),
                  encoding="utf-8") as f:
            return {b["Texture Type"] for b in json.load(f)["Texture Bindings"]}

    cloth, hair, em = slots("standard"), slots("hair"), slots("emissive")
    feeds = oni.ONI_SLOT_EXTRA_FEEDS
    # standard: ATOS -> STCM by family, and -> AlphaMap as the extra feed
    assert mpt.find_dst_slot_type('AlphaTranslucentOcclusionSSSMap', cloth) \
        == 'SSSTranslucentCavityDetailMaskMap'
    src = {'BaseDielectricMap': 'a', 'NormalRoughnessOcclusionMap': 'b',
           'AlphaTranslucentOcclusionSSSMap': 'c'}
    assert mpt.extra_feeds(src, cloth, feeds, {'SSSTranslucentCavityDetailMaskMap'}) == \
        [('AlphaTranslucentOcclusionSSSMap', 'AlphaMap')]
    # EM_Bone has no AlphaMap, so nothing is fed
    assert mpt.extra_feeds(src, em, feeds, set()) == []
    # hair: alpha comes from BaseAlphaMap even when ATOS is custom too
    hsrc = {'BaseAlphaMap': 'a', 'AlphaTranslucentOcclusionSSSMap': 'c'}
    assert mpt.find_dst_slot_type('BaseAlphaMap', hair) == 'BaseDielectricMap'
    assert mpt.extra_feeds(hsrc, hair, feeds, {'BaseDielectricMap'}) == \
        [('BaseAlphaMap', 'AlphaMap')]
    # a slot the source already fills by its own name is never fed twice
    assert mpt.extra_feeds({'AlphaMap': 'x', 'BaseAlphaMap': 'a'}, hair, feeds, {'AlphaMap'}) == []
    # same-named slots are the same layout -> plain container rewrite
    for name in ('BaseDielectricMap', 'NormalRoughnessOcclusionMap', 'EmissiveMap'):
        assert mpt.layouts_equal(name, name, BASE_SLOT_CHANNEL_MAPS, oni.ONI_SLOT_CHANNEL_MAPS), name
    assert not mpt.layouts_equal('AlphaTranslucentOcclusionSSSMap', 'SSSTranslucentCavityDetailMaskMap',
                                 BASE_SLOT_CHANNEL_MAPS, oni.ONI_SLOT_CHANNEL_MAPS)
    stcm = oni.ONI_SLOT_CHANNEL_MAPS['SSSTranslucentCavityDetailMaskMap']
    assert [stcm[c][0] for c in 'RGB'] == ['sss', 'translucency', 'cavity'], stcm
    print("  MHWS -> ONI slots            OK -> ATOS -> STCM + AlphaMap, BaseAlpha -> ALBD + AlphaMap")

    # RE4 and RE9's own OcclusionMap override is additive over the base table, not
    # a replacement -- confirms the per-game registration in mdf_tex_processor.py
    # didn't silently drop the shared entries.
    for name in ('BaseDielectricMap', 'NormalRoughnessCavityMap'):
        assert RE4_SLOT_CHANNEL_MAPS[name] == BASE_SLOT_CHANNEL_MAPS[name]
        assert RE9_SLOT_CHANNEL_MAPS[name] == BASE_SLOT_CHANNEL_MAPS[name]
    print("  per-game channel map overrides are additive over BASE_SLOT_CHANNEL_MAPS  OK")

    # ── 3. .tex <-> DDS byte round trip (dds_file.write_dds + tex_file.read_tex_to_dds) ──
    dxgi = _harness.load("mtk.core.dxgi_format", "core/dxgi_format.py", "mtk.core")
    dds_file = _harness.load("mtk.core.dds_file", "core/dds_file.py", "mtk.core")
    _harness.load("mtk.core.gdeflate_native", "core/gdeflate_native.py", "mtk.core")
    tex_file = _harness.load("mtk.core.tex_file", "core/tex_file.py", "mtk.core")

    d = dds_file.DDSFile()
    d.width, d.height = 4, 4
    d.dxgi_format = dxgi.DXGI_FORMAT['BC7_UNORM']
    d.mips = [bytes(range(16))]

    tmp_dds = os.path.join(os.path.dirname(__file__), "_scratch_roundtrip.dds")
    dds_file.write_dds(d, tmp_dds)
    d2 = dds_file.read_dds(tmp_dds)
    os.remove(tmp_dds)
    assert (d2.width, d2.height, d2.dxgi_format, d2.mips[0]) == (d.width, d.height, d.dxgi_format, d.mips[0])
    print("  dds_file.write_dds/read_dds   OK -> byte-exact round trip")

    random.seed(1)
    d3 = dds_file.DDSFile()
    d3.width, d3.height = 64, 64
    d3.dxgi_format = dxgi.DXGI_FORMAT['BC7_UNORM']
    d3.mips = [bytes(random.getrandbits(8) for _ in range(dxgi.get_image_size(d3.dxgi_format, 64, 64)))]

    tmp_tex = os.path.join(os.path.dirname(__file__), "_scratch_roundtrip.tex")
    for version in (241106027, 99999999):  # GDeflate (MHWILDS) and plain
        data = tex_file.build_tex_from_dds(d3, version)
        with open(tmp_tex, 'wb') as f:
            f.write(data)
        d4 = tex_file.read_tex_to_dds(tmp_tex)
        assert (d4.width, d4.height, d4.dxgi_format, d4.mips[0]) == \
               (d3.width, d3.height, d3.dxgi_format, d3.mips[0]), version
    os.remove(tmp_tex)
    print("  tex_file.build_tex_from_dds/read_tex_to_dds  OK -> plain and GDeflate mip 0, byte-exact")

    # read_tex_size answers from the header alone -- the pre-export check runs it
    # over every texture a mod ships, so it must not decompress anything, and it
    # must return None (not raise) for a file that is not a .tex at all.
    with open(tmp_tex, 'wb') as f:
        f.write(tex_file.build_tex_from_dds(d3, 241106027))
    assert tex_file.read_tex_size(tmp_tex) == (64, 64)
    with open(tmp_tex, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + bytes(64))       # a renamed .png
    assert tex_file.read_tex_size(tmp_tex) is None
    with open(tmp_tex, 'wb') as f:
        f.write(b'TEX')                                     # truncated header
    assert tex_file.read_tex_size(tmp_tex) is None
    os.remove(tmp_tex)
    assert tex_file.read_tex_size(tmp_tex) is None           # gone entirely
    print("  tex_file.read_tex_size  OK -> header only; None for non-tex, short, missing")

    # all_mips carries the whole chain, which is what a passthrough port needs:
    # re-deriving mips from mip 0 would replace the ones the author shipped.
    random.seed(3)
    dm = dds_file.DDSFile()
    dm.width, dm.height = 64, 64
    dm.dxgi_format = dxgi.DXGI_FORMAT['BC7_UNORM']
    dm.mips = [bytes(random.getrandbits(8) for _ in range(dxgi.get_image_size(dm.dxgi_format, w, h)))
               for w, h in ((64, 64), (32, 32), (16, 16), (8, 8))]
    for version in (241106027, 99999999):   # GDeflate and plain
        with open(tmp_tex, 'wb') as f:
            f.write(tex_file.build_tex_from_dds(dm, version))
        full = tex_file.read_tex_to_dds(tmp_tex, all_mips=True)
        assert full.mips == dm.mips, (version, len(full.mips), len(dm.mips))
        assert tex_file.read_tex_to_dds(tmp_tex).mips == dm.mips[:1], version   # default stays mip 0
    os.remove(tmp_tex)
    print("  read_tex_to_dds(all_mips)    OK -> 4-mip chain byte-exact, default still mip 0 only")

    # ── 4. resolve_source_disk_path falls back across a version-suffix drift ──
    tmp_root = os.path.join(os.path.dirname(__file__), "_scratch_natives_root")
    tmp_sub = os.path.join(tmp_root, "natives", "STM", "Author", "Name")
    os.makedirs(tmp_sub, exist_ok=True)
    try:
        # Exact match wins when it's actually there.
        exact_path = os.path.join(tmp_sub, "Body_ALBD.tex.241106027")
        open(exact_path, 'wb').close()
        got = mpt.resolve_source_disk_path(tmp_root, "Author/Name/Body_ALBD.tex", 241106027)
        assert got == exact_path
        os.remove(exact_path)

        # A patch bumped the version, or the file was written by a different
        # tool -- the addon's own hardcoded constant no longer matches, but
        # the texture is right there under a different suffix.
        drifted_path = os.path.join(tmp_sub, "Body_ALBD.tex.250813143")
        open(drifted_path, 'wb').close()
        got = mpt.resolve_source_disk_path(tmp_root, "Author/Name/Body_ALBD.tex", 241106027)
        assert got == drifted_path
        os.remove(drifted_path)

        # Nothing on disk at all -- falls back to the (non-existent) exact
        # guess, same as before, so the caller's os.path.isfile check still
        # correctly reports "not found".
        got = mpt.resolve_source_disk_path(tmp_root, "Author/Name/Body_ALBD.tex", 241106027)
        assert got == exact_path and not os.path.isfile(got)
    finally:
        import shutil
        shutil.rmtree(tmp_root, ignore_errors=True)
    print("  resolve_source_disk_path     OK -> exact version wins, else falls back to what's on disk")

    # ── 5. the game's own fixed path segment is really applied ───────────────
    # RE4 keeps character textures under _Chainsaw/Character/ch/, which the user
    # never types.  Reading it only to draw the label (and not to build the path)
    # is exactly the bug this pins: the dialog promised one directory and the
    # files landed in another.
    re4_cfg = {"path_fixed_prefix": "_Chainsaw/Character/ch"}
    mhws_cfg = {"path_fixed_prefix": ""}
    assert mpt.full_base_path(re4_cfg, "Author/Name") == "_Chainsaw/Character/ch/Author/Name"
    assert mpt.full_base_path(re4_cfg, "/Author/Name/") == "_Chainsaw/Character/ch/Author/Name"
    assert mpt.full_base_path(mhws_cfg, "Author/Name") == "Author/Name"
    assert mpt.full_base_path({}, "Author/Name") == "Author/Name"
    assert mpt.full_base_path(re4_cfg, "") == "_Chainsaw/Character/ch"
    print("  full_base_path               OK -> RE4's fixed segment reaches the written path")


if __name__ == "__main__":
    run()
    print("PASS")
