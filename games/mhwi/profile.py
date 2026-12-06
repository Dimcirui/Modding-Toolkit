"""Monster Hunter World: Iceborne's fixed facts (core/game_profile.py).  Not read
by the code yet; tests/test_game_profiles.py holds it to the tables that still are."""

from ...core.game_profile import GameProfile, NativesLayout, MT_FRAMEWORK, register

PROFILE = register(GameProfile(
    code="MHWI",
    engine=MT_FRAMEWORK,
    # mod3 / mrl3 / tex / ctc / ccl carry no version in their extension.
    file_versions={},
    chain_format="ctc+ccl",
    chain2_header=None,
    collider_filter="",
    # What the old export_autofix default gave it; nothing MHWI-specific decided it.
    max_weights_per_vertex=8,
    weight_widths=(8,),
    max_deform_bones=None,
    role_family=None,
    bone_axes="MHWI",
    # Two presets (MhBone_ names, legacy bonefunction_ names), neither the game's.
    bone_preset=None,
    srgb_slots=frozenset({"AlbedoMap", "EmissiveMap"}),
    # MRL3 normals are plain; the processor composes with octahedral=False.
    octahedral_slots=frozenset(),
    natives=NativesLayout(root_key="mhwi_natives_root", natives_dir="nativePC",
                          platform=None, tex_prefix=""),
    null_table_key=None,
    autofix_items=None,
))
