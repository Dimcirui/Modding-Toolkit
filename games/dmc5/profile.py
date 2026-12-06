"""Devil May Cry 5's fixed facts (core/game_profile.py).  The cross-game mesh port
reads it as a target (weight limit); tests/test_game_profiles.py holds the rest to
the tables that are still the authority."""

from ...core.game_profile import GameProfile, NativesLayout, RE_ENGINE, register

PROFILE = register(GameProfile(
    code="DMC5",
    engine=RE_ENGINE,
    # The export schemes' paths (assets/export_schemes/dmc5/), DMC5_TEX_VERSION.
    file_versions={"mesh": 1808282334, "mdf2": 10, "tex": 11, "chain": 21},
    chain_format="chain",
    chain2_header=None,
    # Older than MHRS's 48, so no collider filter either.
    collider_filter="",
    max_weights_per_vertex=8,
    weight_widths=(8,),
    max_deform_bones=255,
    role_family="re_classic",
    bone_axes="A",
    bone_preset="dmc5.json",
    srgb_slots=frozenset({"BaseDielectricMap", "BaseAlphaMap", "EmissiveMap",
                          "Emissive_ColorMap", "BaseShiftMap", "SkinMap",
                          "BaseMetalMap", "TimeLock_EmissiveColor"}),
    # DMC5's normal maps are plain (NRMR); its processor declares no octahedral slot.
    octahedral_slots=frozenset(),
    natives=NativesLayout(root_key="dmc5_natives_root", natives_dir="natives",
                          platform="x64", tex_prefix=""),
    # Upstream has a "DMC5" key; unused while DMC5 has no auto-fix.
    null_table_key=None,
    autofix_items=None,
))
