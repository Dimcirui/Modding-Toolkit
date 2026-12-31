"""Monster Hunter Wilds' fixed facts (core/game_profile.py)."""

from ...core.game_profile import GameProfile, NativesLayout, RE_ENGINE, register

PROFILE = register(GameProfile(
    code="MHWS",
    engine=RE_ENGINE,
    file_versions={"mesh": 241111606, "mdf2": 45, "tex": 241106027,
                   "chain2": 14, "clsp": 3},
    chain_format="chain2+clsp",
    # chain-skill 06's recommended set, what tools/chain2_check.py checks for.
    chain2_header={
        "calculateMode": 3,
        "chainAttrFlags": 4,
        "highFPSCalculateMode": 2,
        "modelCollisionSearch": 1,
        "calculateStepTime": 2.0,
        "wilds_unkn1": 1,
        "wilds_unkn2": 1,
    },
    # chain v52+ / chain2 colliderFilterInfoPath; the only game that uses one.
    collider_filter="System/Collision/Filter/Character/Character_Chain.cfil",
    # 6 plus RE Mesh Editor's extended weight buffer.
    max_weights_per_vertex=12,
    weight_widths=(6, 12),
    max_deform_bones=1024,
    role_family="re_classic",
    bone_axes="A",
    bone_preset="mhws.json",
    # Shared names first, then the slots whose own vanilla textures are sRGB.
    srgb_slots=frozenset({
        "BaseDielectricMap", "BaseAlphaMap", "EmissiveMap", "Emissive_ColorMap", "BaseShiftMap", "SkinMap",
        "BaseDielectricMap_Age", "BaseMap", "BaseMap_Detail", "BaseMap_FaceBlend", "Blend_ALBA_ch90_156",
        "Detail_ALBD_A", "Detail_ALBD_B", "Detail_ALBD_G", "Detail_ALBD_R", "Detail_ALBD_TriPlanar",
        "Detail_ALBD_TriPlanar_Top", "FallMap", "FoamMap", "GpuWind_MaskMap", "HairOverMap", "IceALBA",
        "InnerICE_ALBMap", "RGBA_Emit_MaskMap", "Secondary_BaseDielectricMap", "SelfWind_MaskMap",
        "StampMap",
    }),
    # NormalRoughnessTranlucentMap is the engine's own misspelling, kept beside
    # the correct one as every slot table does.
    octahedral_slots=frozenset({"NormalRoughnessOcclusionMap", "NormalRoughnessTranslucentMap",
                                "NormalRoughnessTranlucentMap"}),
    natives=NativesLayout(root_key="mhws_natives_root", natives_dir="natives",
                          platform="STM", tex_prefix=""),
    null_table_key="MHWILDS",
    autofix_items="all",
    ui_tools=frozenset({"batch_import", "pre_export_check", "facial", "shape_keys", "pose_check",
                        "packed_shader", "mdf_generator", "mdf_convert", "fit_colliders",
                        "auto_chain", "port_source"}),
))
