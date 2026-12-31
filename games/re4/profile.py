"""Resident Evil 4 (remake)'s fixed facts (core/game_profile.py)."""

from ...core.game_profile import GameProfile, NativesLayout, RE_ENGINE, register

PROFILE = register(GameProfile(
    code="RE4",
    engine=RE_ENGINE,
    file_versions={"mesh": 221108797, "mdf2": 32, "tex": 143221013, "chain": 53},
    chain_format="chain",
    chain2_header=None,
    collider_filter="",
    max_weights_per_vertex=8,
    weight_widths=(8,),
    max_deform_bones=256,
    role_family="re_classic",
    bone_axes="A",
    bone_preset="re4.json",
    # Shared names first, then the slots whose own vanilla textures are sRGB.
    srgb_slots=frozenset({
        "BaseDielectricMap", "BaseAlphaMap", "EmissiveMap", "Emissive_ColorMap", "BaseShiftMap", "SkinMap",
        "ALBD", "BaseDielectricMap1", "BaseDielectricMap2", "BaseDielectricMap_2", "BaseDielectricMapBase",
        "BaseDielectricMapDirt", "BaseMap", "BaseMetalMap", "BlendAlbedoMap", "Bubble_BaseMap",
        "Camouflage_ALBD_Array", "ColorMap", "FakeSphereMap", "Injury_Map_ALBA", "OilVfx_color",
        "Parallax_AlbedoMap", "ParallaxMap", "ScarDetail_Color", "SecondaryAlbedoMap", "Sewage_BaseMap",
        "TexBlend2_BaseDielectricMap", "TexBlend_BaseDielectricMap", "TVPicture_Map", "WrinkleDiffuseMap1",
        "WrinkleDiffuseMap2", "WrinkleDiffuseMap3",
    }),
    octahedral_slots=frozenset({"NormalRoughnessCavityMap"}),
    natives=NativesLayout(root_key="re4_natives_root", natives_dir="natives",
                          platform="STM", tex_prefix="_Chainsaw/Character/ch"),
    null_table_key="RE4",
    autofix_items="portable",
    ui_tools=frozenset({"batch_import", "pre_export_check", "facial", "shape_keys", "pose_check", "packed_shader",
                        "mdf_generator", "mdf_convert", "fit_colliders", "auto_chain", "port_source"}),
))
