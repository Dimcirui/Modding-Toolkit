"""Onimusha: Way of the Sword's fixed facts (core/game_profile.py)."""

from ...core.game_profile import GameProfile, NativesLayout, RE_ENGINE, register

PROFILE = register(GameProfile(
    code="ONI",
    engine=RE_ENGINE,
    file_versions={"mesh": 260209350, "mdf2": 51, "tex": 251111100,
                   "chain2": 17, "clsp": 3},
    chain_format="chain2+clsp",
    # Read off both vanilla files (ch001_00_00 / ch001_00_20 .chain2.17), identical
    # in them; the user arrived at the same table by hand and confirmed it in game
    # (2026-10-14).  rotationOrder is left out: the two files disagree (0 / 1), so
    # it belongs to the asset, not the game.
    chain2_header={
        "calculateMode": 3,
        "chainAttrFlags": 2,
        "highFPSCalculateMode": 2,
        "modelCollisionSearch": 1,
        "calculateStepTime": 1.0,
        "wilds_unkn1": 1,
        "wilds_unkn2": 1,
    },
    # Every settings entry of both vanilla ch001_00 chain2 files is empty.
    collider_filter="",
    # REasy: packed 10-bit, 6 or 12 per vertex.  Of the mesh exporters only the
    # RE-Mesh-Editor-BlendShape fork writes ONI at all, and it writes 6 plus the
    # extended buffer, so 12.
    max_weights_per_vertex=12,
    weight_widths=(6, 12),
    max_deform_bones=1024,
    role_family="re_classic",
    bone_axes="A",
    bone_preset="oni.json",
    # ONI has no processor of its own: these are what the MDF port, its only
    # texture writer, uses for a destination game.
    # Shared names first, then the slots whose own vanilla textures are sRGB.
    srgb_slots=frozenset({
        "BaseDielectricMap", "BaseAlphaMap", "EmissiveMap", "Emissive_ColorMap", "BaseShiftMap", "SkinMap",
        "BaseDielectricMap_Array", "BaseMap", "BaseMap_Texture", "BoostBlood_ALBA", "Detail_ALBD_A",
        "Detail_ALBD_B", "Detail_ALBD_G", "Detail_ALBD_R", "Detail_ALBD_TriPlanar_Top",
        "EmissiveLayer_B_EmiMap", "EmissiveLayer_G_EmiMap", "EmissiveLayer_R_EmiMap", "EyeAwake_Eyes_ALBD",
        "EyeAwake_Face_ColorGradient", "FilmMap", "FlipAnimation_ColorVariation", "FlowDepth_EmissiveMap",
        "FuzzMap", "KoteEye_ColorNoiseGradient", "KoteEye_ColorNoiseMap", "KoteEye_GradientColor",
        "ParallaxALBDMap", "TexChange_ALBD", "TexChange_EMI", "VFX_HitScar_ALBD", "Wrinkle_ALBMap01",
        "Wrinkle_ALBMap02", "WrinkleBlend_ALBDMap", "WrinkleBlend_ALBSMap",
    }),
    octahedral_slots=frozenset({"NormalRoughnessOcclusionMap", "NormalRoughnessCavityMap",
                                "NormalRoughnessTranslucentMap", "NormalRoughnessTranlucentMap"}),
    natives=NativesLayout(root_key="oni_natives_root", natives_dir="natives",
                          platform="STM", tex_prefix=""),
    # Upstream's table has an "ONI2" key, not confirmed to be this game: generic only.
    null_table_key=None,
    autofix_items=None,
    ui_tools=frozenset({"batch_import", "pre_export_check", "facial", "shape_keys", "pose_check", "packed_shader",
                        "mdf_generator", "mdf_convert", "auto_chain", "port_source"}),
))
