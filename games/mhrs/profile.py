"""Monster Hunter Rise: Sunbreak's fixed facts (core/game_profile.py)."""

from ...core.game_profile import GameProfile, NativesLayout, RE_ENGINE, register

PROFILE = register(GameProfile(
    code="MHRS",
    engine=RE_ENGINE,
    file_versions={"mesh": 2109148288, "mdf2": 23, "tex": 28, "chain": 48},
    chain_format="chain",
    chain2_header=None,
    # chain v1 gained clspFlags at version 52; MHRS writes 48, so no filter.
    collider_filter="",
    max_weights_per_vertex=8,
    weight_widths=(8,),
    max_deform_bones=256,
    role_family="re_mhr",
    bone_axes="A",
    # Not mhrs.json: the file keeps its old name for existing user presets.
    bone_preset="mhwr.json",
    srgb_slots=frozenset({"BaseDielectricMap", "BaseAlphaMap", "EmissiveMap",
                          "Emissive_ColorMap", "BaseShiftMap", "SkinMap"}),
    # The NRR? slots of the shared channel maps; not checked against vanilla.
    octahedral_slots=frozenset({"NormalRoughnessOcclusionMap", "NormalRoughnessCavityMap",
                                "NormalRoughnessTranslucentMap", "NormalRoughnessTranlucentMap"}),
    natives=NativesLayout(root_key="mhrs_natives_root", natives_dir="natives",
                          platform="STM", tex_prefix=""),
    null_table_key="MHRSB",
    autofix_items="portable",
    ui_tools=frozenset({"batch_import", "pre_export_check", "shape_keys", "packed_shader",
                        "mdf_generator", "fit_colliders", "auto_chain", "port_source"}),
))
