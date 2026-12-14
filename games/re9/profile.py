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
    srgb_slots=frozenset({"BaseDielectricMap", "BaseAlphaMap", "EmissiveMap",
                          "Emissive_ColorMap", "BaseShiftMap", "SkinMap"}),
    octahedral_slots=frozenset({"NormalRoughnessCavityMap"}),
    natives=NativesLayout(root_key="re9_natives_root", natives_dir="natives",
                          platform="STM", tex_prefix=""),
    null_table_key="RE9",
    autofix_items="portable",
    ui_tools=frozenset({"batch_import", "pre_export_check", "facial", "shape_keys", "pose_check", "packed_shader",
                        "mdf_generator", "mdf_convert", "fit_colliders", "auto_chain",
                        "port_source"}),
))
