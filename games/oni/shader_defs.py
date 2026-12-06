"""Onimusha: Way of the Sword (MDF2) packed shader specs -- five archetypes.

One spec per bundled prefab in assets/mdf_presets/oni/, each prefab a vanilla
material, so each spec's slot list is that preset's own Texture Bindings (core
slots first, the rest in the preset's order) -- the same rule
games/mhws/shader_defs.py follows: never add a binding the compiled shader
does not carry.

    standard  V_Chara_PL_Cloth_ALP.mmtr     ALBD  NRRO  STCM  AlphaMap
    hair      V_Chara_PL_Hair.mmtr          ALBD  NRRO        AlphaMap
    skin      V_Chara_PL_Skin.mmtr          ALBD  NRRO  STCM
    emissive  V_Chara_EM_Bone.mmtr          ALBD  NRRO  STCM            EmissiveMap
    weapon    V_Chara_WEP_EM_Alpha_3.mmtr   ALBD  NRRO        AlphaMap  EmissiveMap

The core slots pack the same way as MHWilds' (games/oni/tex_config.py, checked
on vanilla textures): BaseDielectricMap is RGB colour with A inverted
metallic, NormalRoughnessOcclusionMap is R roughness / G,A hemi-octahedral
normal / B AO.  Where ONI differs from MHWilds:

  * alpha has a slot of its own, AlphaMap (BC4, read from R), instead of
    riding in ATOS.R -- unlike MHWilds, ONI hair keeps BaseDielectricMap too;
  * SSSTranslucentCavityDetailMaskMap replaces ATOS: R SSS, G translucency,
    B cavity, A detail mask (written 0, see tex_config.py).  Cavity darkens
    the preview the way RE9's does; SSS and translucency are export-only.

Every other binding (mud, oil, blood, the VFX_* family, detail normals ...)
has no composition recipe and is carried as a display=False socket so an
image on it survives the round trip to the exporter.
"""

from ...core.shader_pack import (
    octahedral_normal_nodes,
    ShaderPackSpec, SlotSocket, PBRSocket, ALPHA_SUFFIX,
)

_K = "oni.shader_defs."

# ── Core slots ───────────────────────────────────────────────────────────────

_ALBD = SlotSocket("BaseDielectricMap", "core.shader_pack.albd",
                   default_color=(1.0, 1.0, 1.0, 1.0), alpha=True, default_alpha=1.0,
                   supplies=('color', 'metallic'), non_color=False)

# G=0.5/A=0.5 decodes to a flat normal, the neutral the combiner rule wants.
_NRRO = SlotSocket("NormalRoughnessOcclusionMap", _K + "nrro",
                   default_color=(1.0, 0.5, 1.0, 1.0), alpha=True, default_alpha=0.5,
                   supplies=('roughness', 'normal', 'ao'))

_ALPHA = SlotSocket("AlphaMap", _K + "alpha",
                    default_color=(1.0, 1.0, 1.0, 1.0),
                    supplies=('alpha',))

# R SSS, G translucency, B cavity; A (detail mask) is not supplied.  Default
# B = 1 so an empty socket does not darken the preview.
_STCM = SlotSocket("SSSTranslucentCavityDetailMaskMap", _K + "stcm",
                   default_color=(0.0, 0.0, 1.0, 1.0),
                   supplies=('sss', 'translucency', 'cavity'))

_EMI = SlotSocket("EmissiveMap", "core.shader_pack.emissive",
                  default_color=(0.0, 0.0, 0.0, 1.0), alpha=True, default_alpha=1.0,
                  supplies=('emissive',), non_color=False)


# ── Secondary slots (display=False: carried for export, not previewed) ──────

def _inert(name, default_color=(1.0, 1.0, 1.0, 1.0), non_color=True):
    return SlotSocket(name, _K + "inert", default_color=default_color,
                      non_color=non_color, display=False)

_BLACK = (0.0, 0.0, 0.0, 1.0)
_GRAY = (0.5, 0.5, 0.5, 1.0)
_NRRO_FLAT = (1.0, 0.5, 1.0, 1.0)
_NRM_FLAT = (0.5, 0.5, 1.0, 1.0)

_S = {s.name: s for s in (
    _inert("MudNRRMMap", _NRRO_FLAT),
    _inert("MudMaskMap", _BLACK),
    _inert("OilMaskMap"),
    _inert("OilGradientMap", non_color=False),
    _inert("noisemap", _GRAY),
    _inert("RenderTargetTexture", _BLACK),
    _inert("VFX_Texture2D"),
    _inert("VFX_Texture3D"),
    _inert("VFX_EnemyMaskTexture"),
    _inert("VFX_EMRikido_CrackTexture", _BLACK),
    _inert("VFX_HitScar_ALBD", non_color=False),
    _inert("VFX_HitScar_NRRH", _NRRO_FLAT),
    _inert("VFX_EMSoulRelease_GradientMap", non_color=False),
    _inert("VFX_PLBurn_DetailNoiseTexture"),
    _inert("VFX_PLBurn_FlameColorTexture", non_color=False),
    _inert("VFX_PLRikido_CrackTexture", _BLACK),
    _inert("VFX_PLRikido_TilingCrackTexture", _BLACK),
    _inert("VFX_OniMorph_MorphMap", _BLACK),
    _inert("VFX_OniMorph_NoiseMap"),
    _inert("VFX_OniMorph_NormalMap", _NRM_FLAT),
    _inert("Detail_NRRC", _NRRO_FLAT),
    _inert("Detail_2nd_NRRC", _NRRO_FLAT),
    _inert("DetailMaskMap", _BLACK),
    _inert("SweatMaskMap", _BLACK),
    _inert("Sonar_Mask", _BLACK),
    _inert("BloodMaskMap", _BLACK),
    _inert("Blood_OFFMask"),
    _inert("Blood_Gradient", non_color=False),
    _inert("FadeAlphaMap"),
    _inert("OverMap", _GRAY, non_color=False),
    _inert("HairFlowMap"),
    _inert("Hair_Height_SpecMask_Shift_Map"),
    _inert("VolumeMap"),
    _inert("WrinkleBlend_ALBDMap", _GRAY, non_color=False),
    _inert("WrinkleBlend_NRROMap", _NRRO_FLAT),
    _inert("Velvet_MaskMap"),
    _inert("FilmMap", _BLACK),
)}


def _slots(core, *names):
    return tuple(core) + tuple(_S[n] for n in names)


# ── Scattered PBR inputs (shared by all five specs) ──────────────────────────
# Defaults are each quantity's neutral, so filling in only this panel gives
# exactly the typed value.

PBR = (
    PBRSocket("Base Color", 'NodeSocketColor', (1.0, 1.0, 1.0, 1.0),
              _K + "pbr_base_color", pbr_type='color', non_color=False),
    PBRSocket("Alpha", 'NodeSocketFloat', 1.0, _K + "pbr_alpha",
              min_value=0.0, max_value=1.0, subtype='FACTOR', pbr_type='alpha'),
    PBRSocket("Roughness", 'NodeSocketFloat', 1.0, _K + "pbr_roughness",
              min_value=0.0, max_value=1.0, subtype='FACTOR', pbr_type='roughness'),
    PBRSocket("Metallic", 'NodeSocketFloat', 0.0, _K + "pbr_metallic",
              min_value=0.0, max_value=1.0, subtype='FACTOR', pbr_type='metallic'),
    PBRSocket("AO", 'NodeSocketColor', (1.0, 1.0, 1.0, 1.0),
              _K + "pbr_ao", pbr_type='ao'),
    PBRSocket("Cavity", 'NodeSocketFloat', 1.0, _K + "pbr_cavity",
              min_value=0.0, max_value=1.0, subtype='FACTOR', pbr_type='cavity'),
    PBRSocket("Emission", 'NodeSocketColor', (0.0, 0.0, 0.0, 1.0),
              _K + "pbr_emission", pbr_type='emissive', non_color=False),
    PBRSocket("Emission Strength", 'NodeSocketFloat', 1.0,
              "core.shader_pack.pbr_emission_strength", min_value=0.0, max_value=9999.0),
    # A colour, not a vector: the reader hands over the image behind a Normal
    # Map node, not a decoded vector.
    PBRSocket("Normal", 'NodeSocketColor', (0.5, 0.5, 1.0, 1.0),
              _K + "pbr_normal", pbr_type='normal'),
    # Export-only: Principled has no input that means the same thing.
    PBRSocket("Translucency", 'NodeSocketFloat', 0.0, _K + "pbr_translucency",
              min_value=0.0, max_value=1.0, subtype='FACTOR', pbr_type='translucency'),
)


# ── Wiring ───────────────────────────────────────────────────────────────────

def _plain_real(b, socket, row):
    """Plain tangent-space normal colour (0..1) -> real (x, y) in -1..1."""
    sep = b.separate(socket, col=2, row=row)
    x = b.math('MULTIPLY_ADD', sep.outputs[0], 2.0, col=3, row=row)
    x.inputs[2].default_value = -1.0
    y = b.math('MULTIPLY_ADD', sep.outputs[1], 2.0, col=3, row=row + 1)
    y.inputs[2].default_value = -1.0
    return x.outputs['Value'], y.outputs['Value']


def _wire_normal(b, nrro_sep, row=7):
    """NRRO's octahedral normal plus the PBR panel's plain one, Z rebuilt once,
    into a real Normal Map node.  Same graph as MHWilds' (same slot)."""
    slot_x, slot_y = octahedral_normal_nodes(
        b, nrro_sep.outputs[1], b.inp('NormalRoughnessOcclusionMap' + ALPHA_SUFFIX), row)
    pbr_x, pbr_y = _plain_real(b, b.inp('Normal'), row=row + 4)

    sum_x = b.math('ADD', slot_x, pbr_x, col=8, row=row)
    sum_y = b.math('ADD', slot_y, pbr_y, col=8, row=row + 1)

    xx = b.math('MULTIPLY', sum_x.outputs['Value'], sum_x.outputs['Value'], col=9, row=row)
    yy = b.math('MULTIPLY', sum_y.outputs['Value'], sum_y.outputs['Value'], col=9, row=row + 1)
    xxyy = b.math('ADD', xx.outputs['Value'], yy.outputs['Value'], col=10, row=row)
    zsq = b.math('SUBTRACT', 1.0, xxyy.outputs['Value'], clamp=True, col=11, row=row)
    z = b.math('SQRT', zsq.outputs['Value'], col=12, row=row)

    xenc = b.math('MULTIPLY_ADD', sum_x.outputs['Value'], 0.5, col=13, row=row)
    xenc.inputs[2].default_value = 0.5
    yenc = b.math('MULTIPLY_ADD', sum_y.outputs['Value'], 0.5, col=13, row=row + 1)
    yenc.inputs[2].default_value = 0.5
    zenc = b.math('MULTIPLY_ADD', z.outputs['Value'], 0.5, col=13, row=row + 2)
    zenc.inputs[2].default_value = 0.5

    ncomb = b.combine(xenc.outputs['Value'], yenc.outputs['Value'],
                      zenc.outputs['Value'], col=14, row=row)
    nmap = b.node('ShaderNodeNormalMap', col=15, row=row)
    nmap.inputs['Strength'].default_value = 1.0
    b.link(ncomb.outputs[0], nmap.inputs['Color'])
    b.link(nmap.outputs['Normal'], b.bsdf_in('Normal'))


def _make_wire(has_alpha, has_stcm, has_emissive):
    def wire(b):
        b.column(1)
        base = b.mix('MULTIPLY', b.inp('BaseDielectricMap'), b.inp('Base Color'))
        nrro_sep = b.separate(b.inp('NormalRoughnessOcclusionMap'), col=1, row=1)

        # AO: NRRO.B, times STCM.B (cavity) where the archetype has it, times
        # the Cavity panel, then the AO panel.
        occ = nrro_sep.outputs[2]
        if has_stcm:
            stcm_sep = b.separate(b.inp('SSSTranslucentCavityDetailMaskMap'), col=1, row=2)
            occ = b.math('MULTIPLY', occ, stcm_sep.outputs[2], col=2, row=2).outputs['Value']
        occ = b.math('MULTIPLY', occ, b.inp('Cavity'), col=2, row=1).outputs['Value']
        ao_final = b.mix('MULTIPLY', occ, b.inp('AO'), col=3, row=1)
        shaded = b.mix('MULTIPLY', base.outputs['Color'], ao_final.outputs['Color'], col=4, row=0)
        b.link(shaded.outputs['Color'], b.bsdf_in('Base Color'))

        # Alpha: AlphaMap.R -- BaseDielectricMap's alpha is metallic.
        if has_alpha:
            alpha_sep = b.separate(b.inp('AlphaMap'), col=1, row=3)
            alpha = b.math('MULTIPLY', alpha_sep.outputs[0], b.inp('Alpha'),
                           clamp=True, col=2, row=3)
            b.link(alpha.outputs['Value'], b.bsdf_in('Alpha'))
        else:
            b.link(b.inp('Alpha'), b.bsdf_in('Alpha'))

        albd_metal = b.math('SUBTRACT', 1.0, b.inp('BaseDielectricMap' + ALPHA_SUFFIX),
                            clamp=True, col=1, row=4)
        metal = b.math('ADD', albd_metal.outputs['Value'], b.inp('Metallic'),
                       clamp=True, col=2, row=4)
        b.link(metal.outputs['Value'], b.bsdf_in('Metallic'))

        rough = b.math('MULTIPLY', nrro_sep.outputs[0], b.inp('Roughness'),
                       clamp=True, col=2, row=5)
        b.link(rough.outputs['Value'], b.bsdf_in('Roughness'))

        _wire_normal(b, nrro_sep)

        if has_emissive:
            emi = b.mix('ADD', b.inp('EmissiveMap'), b.inp('Emission'), col=1, row=14)
            b.link(emi.outputs['Color'], b.bsdf_in('Emission Color', 'Emission'))
        else:
            b.link(b.inp('Emission'), b.bsdf_in('Emission Color', 'Emission'))
        b.link(b.inp('Emission Strength'), b.bsdf_in('Emission Strength'))
    return wire


# ── Specs ────────────────────────────────────────────────────────────────────

_BLOOD = ("BloodMaskMap", "Blood_OFFMask", "Blood_Gradient")
_MORPH = ("VFX_OniMorph_MorphMap", "VFX_OniMorph_NoiseMap", "VFX_OniMorph_NormalMap")
_PL_VFX = ("VFX_PLRikido_CrackTexture", "VFX_PLRikido_TilingCrackTexture",
           "VFX_Texture2D", "VFX_Texture3D", "VFX_EMRikido_CrackTexture") + _MORPH

SPEC_STANDARD = ShaderPackSpec(
    group_name    = "MTK ONI Standard",
    shader_id     = "oni_standard_v1",
    pbr_panel_key = "core.shader_pack.panel_pbr",
    slot_panel_key= "core.shader_pack.panel_slots_standard",
    pbr           = PBR,
    slots         = _slots(
        (_ALBD, _NRRO, _STCM, _ALPHA),
        "WrinkleBlend_ALBDMap", "WrinkleBlend_NRROMap", "Velvet_MaskMap",
        "MudNRRMMap", "MudMaskMap", "OilMaskMap", "FilmMap", "OilGradientMap", "noisemap",
        *_PL_VFX, "Detail_NRRC",
        "VFX_PLBurn_DetailNoiseTexture", "VFX_PLBurn_FlameColorTexture", *_BLOOD),
    wire          = _make_wire(has_alpha=True, has_stcm=True, has_emissive=False),
    preset_filename = "standard.json",
)

SPEC_HAIR = ShaderPackSpec(
    group_name    = "MTK ONI Hair",
    shader_id     = "oni_hair_v1",
    pbr_panel_key = "core.shader_pack.panel_pbr",
    slot_panel_key= "core.shader_pack.panel_slots_hair",
    pbr           = PBR,
    slots         = _slots(
        (_ALBD, _NRRO, _ALPHA),
        "MudNRRMMap", "MudMaskMap", "OilMaskMap", "OilGradientMap", "noisemap",
        *_PL_VFX, "FadeAlphaMap", *_BLOOD,
        "OverMap", "HairFlowMap", "Hair_Height_SpecMask_Shift_Map", "VolumeMap"),
    wire          = _make_wire(has_alpha=True, has_stcm=False, has_emissive=False),
    preset_filename = "hair.json",
)

SPEC_SKIN = ShaderPackSpec(
    group_name    = "MTK ONI Skin",
    shader_id     = "oni_skin_v1",
    pbr_panel_key = "core.shader_pack.panel_pbr",
    slot_panel_key= "core.shader_pack.panel_slots_skin",
    pbr           = PBR,
    slots         = _slots(
        (_ALBD, _NRRO, _STCM),
        "Detail_2nd_NRRC", "SweatMaskMap",
        "MudNRRMMap", "MudMaskMap", "OilMaskMap", "OilGradientMap", "noisemap",
        *_PL_VFX, "Detail_NRRC", "DetailMaskMap", *_BLOOD),
    wire          = _make_wire(has_alpha=False, has_stcm=True, has_emissive=False),
    preset_filename = "skin.json",
)

SPEC_EMISSIVE = ShaderPackSpec(
    group_name    = "MTK ONI Emissive",
    shader_id     = "oni_emissive_v1",
    pbr_panel_key = "core.shader_pack.panel_pbr",
    slot_panel_key= "core.shader_pack.panel_slots_emissive",
    pbr           = PBR,
    slots         = _slots(
        (_ALBD, _NRRO, _STCM, _EMI),
        "MudNRRMMap", "MudMaskMap", "OilMaskMap", "OilGradientMap", "noisemap",
        "RenderTargetTexture", "VFX_Texture2D", "VFX_Texture3D", "VFX_EnemyMaskTexture",
        "VFX_EMRikido_CrackTexture", "VFX_HitScar_ALBD", "VFX_HitScar_NRRH",
        "VFX_EMSoulRelease_GradientMap", "Detail_NRRC",
        "VFX_PLBurn_DetailNoiseTexture", "VFX_PLBurn_FlameColorTexture",
        "Sonar_Mask", *_BLOOD),
    wire          = _make_wire(has_alpha=False, has_stcm=True, has_emissive=True),
    preset_filename = "emissive.json",
)

SPEC_WEAPON = ShaderPackSpec(
    group_name    = "MTK ONI Weapon",
    shader_id     = "oni_weapon_v1",
    pbr_panel_key = "core.shader_pack.panel_pbr",
    slot_panel_key= _K + "panel_slots_weapon",
    pbr           = PBR,
    slots         = _slots(
        (_ALBD, _NRRO, _ALPHA, _EMI),
        "MudNRRMMap", "MudMaskMap", "FilmMap", "noisemap",
        "VFX_Texture2D", "VFX_Texture3D", "VFX_EnemyMaskTexture", "Sonar_Mask",
        *_BLOOD, "VolumeMap"),
    wire          = _make_wire(has_alpha=True, has_stcm=False, has_emissive=True),
    preset_filename = "weapon.json",
)


#: Registry for core/shader_ops.py -- Standard first: the prefab dropdown's
#: default (index 0) and the classifier's fallback.
VARIANTS = {
    'ONI_STANDARD': SPEC_STANDARD,
    'ONI_HAIR':     SPEC_HAIR,
    'ONI_SKIN':     SPEC_SKIN,
    'ONI_EMISSIVE': SPEC_EMISSIVE,
    'ONI_WEAPON':   SPEC_WEAPON,
}
