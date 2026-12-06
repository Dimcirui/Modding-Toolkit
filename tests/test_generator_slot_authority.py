"""The rule that makes Phase 4 worth anything.

shader_source is a hard switch, not a tie-break: a slot socket overrides the
generator's channel composition only when the user picked the game-slot group
for that material, or the slot has no recipe to override at all (those used to
write a null texture regardless, so sourcing them cannot regress). Picking the
PBR group must produce the PBR panel's own result even when a slot with a
recipe is also filled in -- silently falling back to the slot just because it
happens to have data was the exact complaint that reversed this design.

Exercises the decision the two generator loops make, read out of their source so
the test cannot drift from the code it is describing.
"""

import ast
import os
import re

import _harness


def _decision(plan_mod, has_recipe, direct_src, prefer_direct):
    """Does the real planner send the slot to its direct source?"""
    maps = {"S": {"R": ("color", 0)}} if has_recipe else {}
    p = plan_mod.plan_slots(
        ["S"], maps, emissive_slots=set(), use_toon=False, emi_zero=False,
        slot_direct={"S": (direct_src, None)} if direct_src else {},
        prefer_direct=prefer_direct, skip_textures=False,
        null_for=lambda st: "null.tex", downgrade=lambda st: None)["S"]
    return p.kind == "DIRECT"


def run():
    bpy, ns = _harness.setup()
    ss = _harness.load_standalone("mtk.core.slot_sources", "core/slot_sources.py")
    AUTH_SHADER, AUTH_NAME = ss.AUTHORITY_SHADER, ss.AUTHORITY_NAME
    plan_mod = _harness.load_standalone("mtk.core.gen_slot_plan", "core/gen_slot_plan.py")

    # ── both loops take the decision from the one planner ────────────────────
    # (2026-10-13: the condition moved out of the two loops into
    # core/gen_slot_plan.py, which the generator dialog also draws.)
    # Since 2026-10-13 both loops run core/gen_pipeline.py through
    # run_generator_slots, which plans with gen_slot_plan.
    base = open(os.path.join(_harness.ROOT, "core/mdf_generator_base.py"), encoding="utf-8").read()
    assert "prefer_direct=job.prefer_slots" in base and "plan = plan_slots(" in base, \
        "the shared runner no longer plans with the hard switch"
    for relpath in ("core/mdf_generator_base.py", "games/mhwi/mrl3_generator.py"):
        g = open(os.path.join(_harness.ROOT, relpath), encoding="utf-8").read()
        assert "run_generator_slots(" in g, f"{relpath} no longer uses the shared runner"
        assert "direct_src is not None and" not in g, \
            f"{relpath} grew its own direct-source condition again"
    plan_src = open(os.path.join(_harness.ROOT, "core/gen_slot_plan.py"), encoding="utf-8").read()
    assert "AUTHORITY_SHADER" not in plan_src,         "an uncontested shader socket must not bypass shader_source"
    print("  both loops honour the hard switch  OK -> via gen_slot_plan")

    # ── the decision table, exhaustively, on the real planner ────────────────
    cases = [
        # (has recipe, prefer_direct) -> direct source used?  (authority no longer matters)
        (True,  False, False, "PBR picked: a socket/node name must NOT override composition"),
        (True,  True,  True,  "slots picked: the slot source wins"),
        (False, False, True,  "no recipe: used to be a null texture"),
        (False, True,  True,  "no recipe, slots picked"),
    ]
    for has_recipe, prefer, expected, why in cases:
        got = _decision(plan_mod, has_recipe, "C:/t/x.png", prefer)
        assert got is expected, f"{why}: expected {expected}, got {got}"
    # and no source at all is never used
    assert _decision(plan_mod, True, None, True) is False
    assert _decision(plan_mod, False, None, True) is False
    print(f"  decision table               OK -> {len(cases)} cases + no-source")

    # ── the processor must stay independent of Blender materials ─────────────
    # It reads an MDF/MRL3 collection and writes textures from file paths: it has
    # no link to a mesh or a material, and wiring one in means a per-material
    # cross-reference that duplicates the generator. The two tools depend on
    # different halves of a game asset on purpose; leave that alone.
    src = open(os.path.join(_harness.ROOT, "core/mdf_tex_processor_base.py"),
               encoding="utf-8").read()
    ui = open(os.path.join(_harness.ROOT, "core/mdf_tex_processor_ui_base.py"),
              encoding="utf-8").read()
    for name in ("FROM_SHADER", "shader_material", "find_shader_slot_images"):
        assert name not in src, f"the processor references {name} again"
        assert name not in ui, f"the processor UI references {name} again"

    m = re.search(r"def get_mdf_tex_slot_mode_items\(.*?\n    return ", src, re.S)
    assert m, "could not find get_mdf_tex_slot_mode_items"
    ids = re.findall(r"\('([A-Z_]+)',.*?,\s*(\d+)\),", m.group(0), re.S)
    order = {name: int(num) for name, num in ids}
    for name, num in (('COMPOSE', 0), ('DIRECT', 1), ('DEFAULT', 2), ('SKIP', 3)):
        assert order[name] == num, \
            f"{name} moved to {order[name]} — that rewrites saved .blend values"
    # AUTO (2026-10-12) is the one addition: it resolves from the processor's
    # own file paths (core/mdf_tex_slot_status.py), no material involved, and
    # takes a new number so the four above read back unchanged.
    assert order.get('AUTO') == 4, f"AUTO must be value 4: {order}"
    assert len(order) == 5, \
        f"the processor's slot modes should be the original four plus AUTO: {order}"
    print("  processor stays standalone   OK ->", order)


    _ao_bake(ns)
    _pbr_panel_visible_to_generator()
    _toggle_exposed()


def _toggle_exposed():
    """The PBR-vs-slots choice is per material, and every generator must offer it."""
    import glob
    prop_files = sorted(glob.glob(os.path.join(_harness.ROOT, "games", "*",
                                               "mdf_generator.py"))
                        + [os.path.join(_harness.ROOT, "games", "mhwi",
                                        "mrl3_generator.py")])
    assert len(prop_files) == 6, [os.path.basename(f) for f in prop_files]
    for f in prop_files:
        src = open(f, encoding="utf-8").read()
        assert "shader_source: bpy.props.EnumProperty" in src,             f"{os.path.relpath(f, _harness.ROOT)} has no per-material choice"
        assert "uses_packed_shader" in src,             f"{os.path.relpath(f, _harness.ROOT)} cannot tell the two states apart"
        assert "items=get_shader_source_items" in src,             "labels must go through the shared T() callback, not be hardcoded"
        # anchor on the declaration: the import line also contains "shader_source"
        decl = src.split("shader_source: bpy.props.EnumProperty")[1][:300]
        assert "default=0" in decl, "the PBR panel must remain the default"
    # The five dialogs are one shared base since 2026-10-13
    # (core/mdf_generator_ui_base.py); each game file only subclasses it.
    ui_files = [f.replace("generator.py", "generator_ui.py") for f in prop_files]
    for f in ui_files:
        src = open(f, encoding="utf-8").read()
        assert "(MdfGenDialogBase):" in src,             f"{os.path.relpath(f, _harness.ROOT)} no longer uses the shared dialog"
    src = open(os.path.join(_harness.ROOT, "core/mdf_generator_ui_base.py"), encoding="utf-8").read()
    # prop(expand=True) on this *dynamic* items= enum renders blank button
    # text in real Blender, so the choice is drawn as two explicit toggle
    # buttons instead (see mhw.set_shader_source in mdf_generator_base.py).
    assert '"mhw.set_shader_source"' in src and "('PBR', " in src and "('SLOT', " in src,         "the shared dialog never draws both source-toggle buttons"
    assert "depress=(entry.shader_source == value)" in src, "the active side is not depressed"
    # the packed-shader case must hide the options the shader supersedes
    branch = src.split("        if not packed:\n")[1].split("        self._draw_extra(")[0]
    for hidden in ('use_toon', 'use_ao', 'ao_image'):
        assert hidden in branch, f"{hidden} must only be drawn for non-packed materials"
    rest = src.replace(branch, "")
    for hidden in ('"use_toon"', '"use_ao"', '"ao_image"'):
        assert hidden not in rest, f"{hidden} is drawn outside the non-packed branch"
    for shown in ('"generate_mipmaps"', '"skip_textures"'):
        assert shown in rest, f"{shown} should stay visible"
    print("  per-material choice         OK -> 5 games, two states")


def _pbr_panel_visible_to_generator():
    """Typed PBR values must reach the generator, not just plugged-in images.

    Before this, a material driven by the packed shader had no Principled in its
    tree, so analyze_material_strategies found no shader at all and every channel
    fell back to a neutral default -- an albedo typed into the PBR panel exported
    as black.
    """
    src = open(os.path.join(_harness.ROOT, "core/mdf_generator_base.py"),
               encoding="utf-8").read()

    assert "SHADER_MTK_PACK" in src, "the generator does not recognise the group"
    # recognised both when wired to Material Output and in the fallback scan
    assert src.count("SHADER_MTK_PACK") >= 4,         "the packed shader must be detected on both resolution paths"
    assert "find_shader_pbr_map" in src,         "the group's PBR sockets are never analysed"
    # the group must be checked before Principled, or an idle Principled left
    # over from a conversion would shadow it
    assert src.index("SHADER_MTK_PACK and shader_node is not None")         < src.index("SHADER_PRINCIPLED and shader_node is not None"),         "the packed shader branch must come before the Principled one"

    # the map is read off the datablock, so core never imports games/*
    pack = open(os.path.join(_harness.ROOT, "core/shader_pack.py"),
                encoding="utf-8").read()
    assert "tree[PBR_MAP_KEY] = {s.pbr_type: s.name" in pack,         "the group does not record its own PBR socket map"
    gen = open(os.path.join(_harness.ROOT, "core/mdf_generator_base.py"),
               encoding="utf-8").read()
    assert "games" not in re.sub(r"#.*", "", gen),         "core must not import games/*"
    print("  packed shader PBR readable  OK -> group carries its own map")


def _ao_bake(ns):
    """AO must reach the albedo for a game with no AO slot, and only then."""
    src_path = os.path.join(_harness.ROOT, "core/mdf_tex_processor_base.py")
    src = open(src_path, encoding="utf-8").read()

    # Run the real channel_maps_consume_ao against the real tables, rather than
    # asserting on a description of them. Pulled out with ast so the test does
    # not depend on the function's formatting.
    tree = ast.parse(src)
    fn = next((n for n in tree.body
               if isinstance(n, ast.FunctionDef)
               and n.name == "channel_maps_consume_ao"), None)
    assert fn is not None, "channel_maps_consume_ao not found"
    scope = {}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), src_path, "exec"), scope)
    consume = scope["channel_maps_consume_ao"]

    re_maps = _harness.read_literal("core/mdf_tex_processor_base.py",
                                    "BASE_SLOT_CHANNEL_MAPS")
    mhwi_maps = _harness.read_literal("games/mhwi/mrl3_tex_processor.py",
                                      "MHWI_SLOT_CHANNEL_MAPS")
    assert consume(re_maps) is True, "the RE games store AO in NRRO.B"
    assert consume(mhwi_maps) is False, "MHWI has no AO slot"
    assert consume({}) is False and consume(None) is False
    print("  channel_maps_consume_ao     OK -> RE=True, MHWI=False")

    # the bake must be gated on that, in both generators
    # One shared preparation (analyse_entry / run_generator_slots) since 2026-10-13.
    g = open(os.path.join(_harness.ROOT, "core/mdf_generator_base.py"), encoding="utf-8").read()
    assert "channel_maps_consume_ao(" in g, "the AO bake is not gated"
    assert "bake_ao_into_color=bake_ao" in g, "the flag is never passed"
    assert "find_shader_socket_image(mat, 'AO')" in g, "the shader's AO is not adopted"
    # a hand-picked ao_image must win over the shader's
    assert "if shader_ao and not ao_image:" in g, "an explicitly chosen AO image would be clobbered"
    for relpath in ("core/mdf_generator_base.py", "games/mhwi/mrl3_generator.py"):
        gsrc = open(os.path.join(_harness.ROOT, relpath), encoding="utf-8").read()
        assert "analyse_entry(" in gsrc and "bake_entry(" in gsrc, \
            f"{relpath} does not use the shared preparation"
    print("  AO bake wiring              OK -> gated, both generators")

    # the multiply itself: lerp(white, ao, strength), colour channels only.
    # Matched by shape rather than by variable name -- the operand was renamed
    # ao_pix -> ao_data when channel-select/invert moved ahead of the multiply,
    # which broke this assertion without changing the curve.
    assert re.search(r'1\.0 - strength \* \(1\.0 - \w+\)', src), \
        "AO strength is not a lerp"
    assert "src[0] == 'color'" in src,         "the bake must touch colour channels only, not alpha"
    print("  AO multiply                 OK -> lerp, colour channels only")



if __name__ == "__main__":
    run()
    print("PASS")
