"""core.mrl3_port_tex -- unpacking MHWI's packed slots into PBR planes.

The routing this module performs is invisible once it is wrong: a channel sent to the
wrong plane still produces a complete, plausible-looking texture set, and the mistake
only shows as "the model looks a bit like chrome" or "the skin lost its glow" much
later.  So the two corrections the port depends on are pinned by round-tripping them
through the *encoder's* own table rather than by restating them.
"""

import numpy as np

import _harness

pt = _harness.load("mtk.core.mrl3_port_tex", "core/mrl3_port_tex.py")


def const(h, w, rgba):
    a = np.empty((h, w, 4), dtype=np.float32)
    a[:] = rgba
    return a


def run():
    # ── 1. The four packed slots land on the right planes ────────────────────
    slots = {
        'AlbedoMap':   const(4, 4, (0.1, 0.2, 0.3, 0.4)),
        'NormalMap':   const(4, 4, (0.6, 0.7, 0.0, 1.0)),
        'RMTMap':      const(4, 4, (0.11, 0.22, 0.33, 1.0)),
        'EmissiveMap': const(4, 4, (0.5, 0.6, 0.7, 0.8)),
    }
    pbr, notes = pt.decompose(slots)
    assert notes == [], notes
    assert np.allclose(pbr['color'][..., :3], [0.1, 0.2, 0.3])
    # Albedo's alpha is opacity and must become its own plane, never ride along
    # with the colour -- MHWilds' BaseDielectricMap.A is inverted metallic.
    assert np.allclose(pbr['alpha'][..., 0], 0.4)
    assert np.allclose(pbr['normal'][..., 0], 0.6)
    assert np.allclose(pbr['normal'][..., 1], 0.7)
    assert np.allclose(pbr['roughness'][..., 0], 0.11)
    assert np.allclose(pbr['metallic'][..., 0], 0.22)
    # RMT's B is translucency, not padding and not occlusion.
    assert np.allclose(pbr['translucency'][..., 0], 0.33)
    # Emissive is RGB only -- the source's 0.8 alpha is dropped, A is neutral 1.
    assert np.allclose(pbr['emissive'], [0.5, 0.6, 0.7, 1.0])
    print("  channel routing             OK -> 4 slots, alpha and translucency split out")

    # ── 2. No AO plane is invented; white is the encoder's own default ───────
    assert 'ao' not in pbr
    print("  no AO plane                 OK -> absent means white, as intended")

    # ── 3. Untouched channels keep their quantity's neutral value ────────────
    # NormalMap writes only R and G; B/A must stay at the normal default rather
    # than at zero, which would read as a normal pointing into the surface.
    assert np.allclose(pbr['normal'][..., 2], 1.0)
    # Roughness comes from one channel; the rest of its plane is the 1.0 default.
    assert np.allclose(pbr['roughness'][..., 1], 1.0)
    print("  neutral defaults            OK -> partial slots do not zero the rest")

    # ── 4. Every plane comes out at the largest size ─────────────────────────
    # The encoder scales mismatched planes too, so this is belt and braces -- but
    # it is the only layer that still knows which *slot* was rescaled, which is
    # what the note has to say for the report to be actionable.
    mixed = {
        'AlbedoMap': const(8, 8, (1.0, 1.0, 1.0, 1.0)),
        'RMTMap':    const(2, 2, (0.25, 0.75, 0.5, 1.0)),
    }
    pbr2, notes2 = pt.decompose(mixed)
    shapes = {k: v.shape for k, v in pbr2.items()}
    assert set(s[:2] for s in shapes.values()) == {(8, 8)}, shapes
    assert np.allclose(pbr2['roughness'][..., 0], 0.25)
    assert np.allclose(pbr2['metallic'][..., 0], 0.75)
    assert any("RMTMap" in n for n in notes2), notes2
    print("  size normalisation          OK -> smaller slots upscaled and reported")

    # ── 5. Decode table only mentions channels that carry data ───────────────
    # A constant or None on the encode side is padding; reading it back would
    # invent a plane out of nothing.
    for slot, chans in pt.DECODE_MAP.items():
        for ch, (pbr_type, idx) in chans.items():
            assert ch in ('R', 'G', 'B', 'A'), (slot, ch)
            assert pbr_type in pt.PBR_DEFAULTS, (slot, pbr_type)
            assert 0 <= idx < 4, (slot, ch, idx)
    assert 'B' not in pt.DECODE_MAP['NormalMap']    # MHWI packs nothing there
    assert 'A' not in pt.DECODE_MAP['RMTMap']
    print("  decode table shape          OK -> padding channels excluded")

    # ── 6. Empty and unportable inputs ───────────────────────────────────────
    assert pt.decompose({}) == ({}, [])
    assert pt.decompose({'FurVelocityMap': const(2, 2, (1, 1, 1, 1))}) == ({}, [])
    assert pt.unportable({'FurVelocityMap': const(2, 2, (1, 1, 1, 1)),
                          'AlbedoMap': const(2, 2, (1, 1, 1, 1))}) == ['FurVelocityMap']
    print("  unportable slots            OK -> reported, not decomposed")

    # ── 7. Defaults agree with the encoder's, which is the other half ────────
    src = open(_harness.ROOT + "/core/mdf_tex_processor_base.py", encoding="utf-8").read()
    block = src.split("PBR_DEFAULTS = {", 1)[1].split("}", 1)[0]
    theirs = {}
    for line in block.splitlines():
        if ":" not in line or "[" not in line:
            continue
        key = line.split("'")[1]
        vals = line.split("[", 1)[1].split("]", 1)[0]
        theirs[key] = tuple(float(v) for v in vals.split(","))
    assert theirs == dict(pt.PBR_DEFAULTS), (theirs, pt.PBR_DEFAULTS)
    print(f"  defaults match encoder      OK -> {len(theirs)} quantities in step")

    _flat_texture_checks()


def _flat_texture_checks():
    """The pixel half of the MHRS Nuki_Dissolve rule.

    What it has to get right is the *rejections*: a material whose albedo carries
    real colour, or whose alpha is a genuine cutout mask, must not be collapsed into
    one dissolve number, because that silently replaces the mask with a flat sheet.
    """
    # A white albedo with a constant 0.4 alpha -- the case the rule is for.
    # Compared with a tolerance because the planes are float32: 0.4 does not survive
    # the round trip exactly, and pinning the exact repr would test numpy, not this.
    assert abs(pt.albedo_alpha_strength(const(4, 4, (1, 1, 1, 0.4))) - 0.4) < 1e-6
    assert pt.albedo_alpha_strength(const(4, 4, (1, 1, 1, 1))) == 1.0

    # Block compression means white decodes just under 1.0, and never identically
    # across the image -- exact equality would reject every real texture.
    lossy = const(4, 4, (1, 1, 1, 0.4))
    lossy[0, 0, :3] = 0.9975
    lossy[1, 1, 3] = 0.4 + 0.003
    assert pt.albedo_alpha_strength(lossy) is not None
    print("  flat albedo                 OK -> constant alpha read, BC drift tolerated")

    # Rejections.
    assert pt.albedo_alpha_strength(const(4, 4, (0.8, 0.2, 0.2, 1))) is None
    gradient = const(4, 4, (1, 1, 1, 1))
    gradient[..., 3] = np.linspace(0, 1, 16).reshape(4, 4)   # a real cutout mask
    assert pt.albedo_alpha_strength(gradient) is None
    assert pt.albedo_alpha_strength(None) is None
    print("  albedo rejections           OK -> coloured and masked albedos left alone")

    # Emissive: flat either way is "no pattern"; anything else blocks the rule.
    assert pt.is_flat_emissive(const(4, 4, (1, 1, 1, 1)))
    assert pt.is_flat_emissive(const(4, 4, (0, 0, 0, 1)))
    assert pt.is_flat_emissive(const(4, 4, (0, 0, 0, 0.5)))   # alpha is not looked at
    assert not pt.is_flat_emissive(const(4, 4, (0, 0.6, 0.9, 1)))
    patterned = const(4, 4, (0, 0, 0, 1))
    patterned[2, 2, :3] = 1.0
    assert not pt.is_flat_emissive(patterned)
    assert not pt.is_flat_emissive(None)
    print("  flat emissive               OK -> white/black pass, pattern blocks")

    # flat_value reads the midpoint, not a corner.
    band = const(2, 2, (1, 1, 1, 0.5))
    band[0, 0, 3] = 0.5 - pt.FLAT_TOL / 4
    band[1, 1, 3] = 0.5 + pt.FLAT_TOL / 4
    assert abs(pt.flat_value(band, 3) - 0.5) < 1e-6
    assert pt.flat_value(gradient, 3) is None
    print("  flat_value                  OK -> midpoint of the observed range")

    _plane_derivation_checks()


def _plane_derivation_checks():
    """Which planes exist follows from the bound slots alone, not from the pixels.

    ``mrl3_port_ops.port_texture_paths`` -- the batch's "skip textures" mode -- picks
    destination slots without decoding anything, by reading the same planes out of
    ``DECODE_MAP`` that ``decompose`` would have produced.  If those two ever
    disagree, a skipped-texture run writes a different set of binding paths than a
    full run did, and the mdf2 points at files that are not there.

    Checked over every subset of the decodable slots rather than a chosen few, since
    the disagreement would be per-combination.
    """
    from itertools import combinations

    slots = sorted(pt.DECODE_MAP)
    for size in range(len(slots) + 1):
        for subset in combinations(slots, size):
            decoded, _notes = pt.decompose({s: const(2, 2, (0.5, 0.5, 0.5, 0.5))
                                            for s in subset})
            derived = {pbr for s in subset
                       for pbr, _index in pt.DECODE_MAP[s].values()}
            assert set(decoded) == derived, (subset, sorted(decoded), sorted(derived))
    print(f"  planes from slots alone     OK -> {2 ** len(slots)} slot combinations")


if __name__ == "__main__":
    run()
    print("PASS")
