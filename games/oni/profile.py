"""Onimusha: Way of the Sword's fixed facts (core/game_profile.py).  Not read by
the code yet; tests/test_game_profiles.py holds it to the tables that still are."""

from ...core.game_profile import GameProfile, NativesLayout, RE_ENGINE, register

PROFILE = register(GameProfile(
    code="ONI",
    engine=RE_ENGINE,
    file_versions={"mesh": 260209350, "mdf2": 51, "tex": 251111100,
                   "chain2": 17, "clsp": 3},
    chain_format="chain2+clsp",
    chain_header="ONI",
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
    # ONI has no processor of its own: these are what the MDF port, its only
    # texture writer, uses for a destination game.
    srgb_slots=frozenset({"BaseDielectricMap", "BaseAlphaMap", "EmissiveMap",
                          "Emissive_ColorMap", "BaseShiftMap", "SkinMap"}),
    octahedral_slots=frozenset({"NormalRoughnessOcclusionMap", "NormalRoughnessCavityMap",
                                "NormalRoughnessTranslucentMap", "NormalRoughnessTranlucentMap"}),
    natives=NativesLayout(root_key="oni_natives_root", natives_dir="natives",
                          platform="STM", tex_prefix=""),
))
