"""Devil May Cry 5's fixed facts (core/game_profile.py)."""

from ...core.game_profile import GameProfile, NativesLayout, RE_ENGINE, register

PROFILE = register(GameProfile(
    code="DMC5",
    engine=RE_ENGINE,
    # The export schemes' paths (assets/export_schemes/dmc5/), DMC5_TEX_VERSION.
    file_versions={"mesh": 1808282334, "mdf2": 10, "tex": 11, "chain": 21},
    chain_format="chain",
    chain2_header=None,
    # RE-Chain-Editor's "DMC5 Character CFIL" (re_chain.set_cfil_path).
    collider_filter="Collision/CollisionFilter/Chain/ChainCloth.cfil",
    max_weights_per_vertex=8,
    weight_widths=(8,),
    max_deform_bones=255,
    role_family="re_classic",
    bone_axes="A",
    bone_preset="dmc5.json",
    # Shared names first, then the slots whose own vanilla textures are sRGB.
    srgb_slots=frozenset({
        "BaseDielectricMap", "BaseAlphaMap", "EmissiveMap", "Emissive_ColorMap", "BaseShiftMap", "SkinMap",
        "BaseMetalMap", "TimeLock_EmissiveColor",
        "AppearBaseMetalMap", "BaseMetalMapArray", "EmissiveColorMap", "Fire_BaseAlphaMap",
        "Ice_BaseMetalMap", "InnerColorEmissiveMap", "Parallax_ALBA", "Trans_BaseMetalMap",
        "TransBaseMetalMap", "WrinkleDiffuseMap1", "WrinkleDiffuseMap2", "WrinkleDiffuseMap3",
    }),
    # DMC5's normal maps are plain (NRMR); its processor declares no octahedral slot.
    octahedral_slots=frozenset(),
    natives=NativesLayout(root_key="dmc5_natives_root", natives_dir="natives",
                          platform="x64", tex_prefix=""),
    # RE Mesh Editor's tex_bindings_null.json has a "DMC5" column.
    null_table_key="DMC5",
    autofix_items="portable",
    # No generator or packed shader yet: no bundled presets.
    ui_tools=frozenset({"batch_import", "pre_export_check", "fit_colliders", "auto_chain", "port_source"}),
))
