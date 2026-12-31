"""Resident Evil Requiem (RE9)'s fixed facts (core/game_profile.py)."""

from ...core.game_profile import GameProfile, NativesLayout, RE_ENGINE, register

PROFILE = register(GameProfile(
    code="RE9",
    engine=RE_ENGINE,
    file_versions={"mesh": 250925211, "mdf2": 51, "tex": 250813143,
                   "chain2": 15, "clsp": 3},
    chain_format="chain2+clsp",
    # No recommended header measured for RE9: chain_convert writes none.
    chain2_header=None,
    collider_filter="",
    max_weights_per_vertex=8,
    weight_widths=(8,),
    max_deform_bones=256,
    role_family="re_dd2",
    bone_axes="RE9",
    bone_preset="re9.json",
    # Shared names first, then the slots whose own vanilla textures are sRGB.
    srgb_slots=frozenset({
        "BaseDielectricMap", "BaseAlphaMap", "EmissiveMap", "Emissive_ColorMap", "BaseShiftMap", "SkinMap",
        "AmpouleExplosion_ALBA", "BaseBlend_ALBD", "BaseDielectricMap1", "BaseDielectricMap2",
        "BaseDielectricMap_CoverMat", "BaseDielectricMapBase", "BaseLayer_BRDFColorMap", "BaseMap",
        "BaseMetalMap", "BloodTexture_ALBA", "BRDFColorMap", "BurntMap_ALBM", "CarDamage_BaseDielectricMap",
        "CarDirt_BaseDielectricMap", "Color_Map", "ColorGradient_A", "ColorGradient_B", "ColorGradient_C",
        "ColorMap", "Deflate_Skin_ALBA", "DetailAlbedoMap", "DetailAlbedoMap2", "dirtyBubble_BaseMap",
        "FlowMeatMap_ALBM", "Gch_Foam_BaseMap", "GradientColor_GradientAsset", "HeavyDamage_ALBD",
        "InjuryMap_ALBA", "IrisBaseMap", "Layer_BaseDielectricMap", "LightDamage_ALBD",
        "LightdamageMap_ALBA", "LinesALBH", "MudBaseMap", "ParallaxBlend_BaseMap", "ProjectionALBH",
        "RTReflectionBaseMap", "ScreenImageMap", "SecondaryBaseColorMap", "StampedStrandColorGradient",
        "SubinteriorALBD", "Tex2D_0", "WrinkleDiffuseMap1", "WrinkleDiffuseMap2", "WrinkleDiffuseMap3",
    }),
    octahedral_slots=frozenset({"NormalRoughnessCavityMap"}),
    natives=NativesLayout(root_key="re9_natives_root", natives_dir="natives",
                          platform="STM", tex_prefix=""),
    null_table_key="RE9",
    autofix_items="portable",
    ui_tools=frozenset({"batch_import", "pre_export_check", "facial", "shape_keys", "pose_check", "packed_shader",
                        "mdf_generator", "mdf_convert", "fit_colliders", "auto_chain",
                        "port_source"}),
))
