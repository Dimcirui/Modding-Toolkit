"""Old vs new generator loops on the same inputs: every binding, every write.

Pinned baseline: the generator code as of 947beb9 (2026-10-13), the last
commit before the per-material pipeline was split into prepare / plan / write
/ output. The refactor is only allowed to move code, not change what a
generation writes, and real generation runs are not part of the workflow --
so this is the proof.

Everything that touches Blender data or files is stubbed and *recorded*: the
node analysis returns the scenario's strategies, bakes return a fixed path (or
nothing), composition / solid / staging return tagged strings, and the .tex
writer only logs its arguments. Both versions run the same scenario sequence
against one shared composition cache each, so cache hits are compared too.

Deliberate behaviour changes made after the refactor are listed in
EXPECTED_CHANGES and applied to the old side's record before comparing.
"""

import itertools
import json
import os
import subprocess
import sys
import tempfile
import types

import _harness

BASELINE = os.environ.get("GEN_DIFF_BASELINE", "947beb9")


def _setattr_in(mods, name, value):
    for m in mods:
        if m is not None and name in vars(m):
            setattr(m, name, value)


class Recorder:
    def __init__(self):
        self.log = []

    def rec(self, *item):
        self.log.append(item)


#: Modules the refactor may touch. The old side loads each one's baseline copy
#: under a private name, with imports among them rewritten to point at those
#: copies -- otherwise a baseline loop would pick up the *current* planner or
#: helpers through its relative imports and compare the new code with itself.
#: Dependency order. A module missing at the baseline is skipped.
OLD_MODULES = [
    ("mtk.core", "slot_resolver", "core/slot_resolver.py"),
    ("mtk.core", "mdf_tex_processor_base", "core/mdf_tex_processor_base.py"),
    ("mtk.core", "gen_slot_plan", "core/gen_slot_plan.py"),
    ("mtk.core", "mdf_generator_base", "core/mdf_generator_base.py"),
    ("mtk.games.mhwi", "mrl3_tex_processor", "games/mhwi/mrl3_tex_processor.py"),
    ("mtk.games.mhwi", "mrl3_generator", "games/mhwi/mrl3_generator.py"),
]


def _load_old(tmp):
    import re
    names = [n for _, n, _ in OLD_MODULES]
    pat = re.compile(r"(from \.+(?:core\.)?)(" + "|".join(names) + r")\b")
    out = {}
    for pkg, name, rel in OLD_MODULES:
        try:
            src = subprocess.run(["git", "show", f"{BASELINE}:{rel}"], cwd=_harness.ROOT,
                                 capture_output=True, check=True).stdout.decode("utf-8")
        except subprocess.CalledProcessError:
            continue
        src = pat.sub(r"\1_old_\2", src)
        path = os.path.join(tmp, f"_old_{name}.py")
        open(path, "w", encoding="utf-8").write(src)
        out[name] = _harness.load(f"{pkg}._old_{name}", path, pkg)
    return out


def _load_all(tmp):
    bpy, ns = _harness.setup()
    for name, rel in (("slot_resolver", "core/slot_resolver.py"),
                      ("slot_sources", "core/slot_sources.py"),
                      ("mdf_tex_processor_base", "core/mdf_tex_processor_base.py"),
                      ("mdf_generator_base", "core/mdf_generator_base.py")):
        m = _harness.load(f"mtk.core.{name}", rel, "mtk.core")
        setattr(sys.modules["mtk.core"], name, m)
    new_gen = sys.modules["mtk.core.mdf_generator_base"]

    _harness._pkg("mtk.games.mhws", os.path.join(_harness.ROOT, "games", "mhws"))
    _harness.load("mtk.games.mhws.mdf_tex_processor", "games/mhws/mdf_tex_processor.py",
                  "mtk.games.mhws")
    gen_mhws = _harness.load("mtk.games.mhws.mdf_generator", "games/mhws/mdf_generator.py",
                             "mtk.games.mhws")
    _harness.load("mtk.games.mhwi.mrl3_coef_rules", "games/mhwi/mrl3_coef_rules.py",
                  "mtk.games.mhwi")
    _harness.load("mtk.games.mhwi.mrl3_tex_processor", "games/mhwi/mrl3_tex_processor.py",
                  "mtk.games.mhwi")
    new_mrl3 = _harness.load("mtk.games.mhwi.mrl3_generator", "games/mhwi/mrl3_generator.py",
                             "mtk.games.mhwi")
    old = _load_old(tmp)
    new_mods = [m for n, m in sys.modules.items()
                if (n.startswith("mtk.core.") or n.startswith("mtk.games.mhwi."))
                and "._old_" not in n]
    return bpy, new_gen, old["mdf_generator_base"], gen_mhws, new_mrl3,         old["mrl3_generator"], new_mods, list(old.values())


# ── Scenarios ────────────────────────────────────────────────────────────────

def _strategy_sets(tmp):
    def f(name):
        p = os.path.join(tmp, name)
        open(p, "wb").write(b"x")
        return p
    alb, nrm, rgh, emi, ao = (f(n) for n in ("alb.png", "nrm.png", "rgh.png", "emi.png", "ao.png"))
    return {
        "images": {"color": ('DIRECT', alb, 'R'), "alpha": ('DIRECT', alb, 'A'),
                   "normal": ('DIRECT', nrm, 'R'), "roughness": ('DIRECT', rgh, 'G', True),
                   "metallic": ('SOLID', 0.0), "emissive": ('DIRECT', emi, 'R')},
        "defaults": {"color": ('SOLID', (1.0, 1.0, 1.0, 1.0)), "alpha": ('SOLID', 1.0),
                     "normal": ('SOLID', (0.5, 0.5, 1.0, 1.0)), "roughness": ('SOLID', 0.5),
                     "metallic": ('SOLID', 0.0), "emissive": ('SOLID', (0.0, 0.0, 0.0, 1.0))},
        "tinted": {"color": ('SOLID', (0.8, 0.2, 0.2, 1.0)), "alpha": ('SOLID', 1.0),
                   "normal": ('SOLID', (0.5, 0.5, 1.0, 1.0)), "roughness": ('SOLID', 0.3),
                   "metallic": ('SOLID', 1.0), "emissive": ('SOLID', (0.0, 0.0, 0.0, 1.0))},
        "bakes": {"color": ('BAKE', None), "alpha": ('SOLID', 1.0),
                  "normal": ('BAKE', None), "roughness": ('DIRECT', rgh, 'R'),
                  "metallic": ('SOLID', 0.0), "emissive": ('BAKE', None)},
    }, {"ao": ao, "fx": f("fx.png"), "albd_slot": f("albd_slot.png"), "skin": f("skin.png")}


RE_SLOTS = ["BaseDielectricMap", "NormalRoughnessOcclusionMap", "EmissiveMap",
            "FxMap", "SkinMap", "AlphaTranslucentOcclusionSSSMap", "noisemap", "UnknownMap"]
MRL3_SLOTS = ["AlbedoMap", "NormalMap", "RMTMap", "EmissiveMap", "ColorMaskMap", "FxMap",
              "AlbedoBlendMap"]


def _write_presets(tmp):
    re_path = os.path.join(tmp, "re_preset.json")
    binds = [{"Texture Type": st, "Texture Path": p} for st, p in zip(RE_SLOTS, [
        "MK_MODS/x_ALBD.tex", "MK_MODS/x_NRRO.tex",
        "systems/rendering/NullBlack.tex", "MK_MODS/x_FX.tex",
        "MK_MODS/Eku/Public/skin.tex", "systems/rendering/NullATOS.tex",
        "Art/Model/Character/ch00/CommonTextures/bluenoise_msk1.tex", "MK_MODS/x_unknown.tex"])]
    json.dump({"Material Header": {"Master Material Path": "Master/ch_Master.mmtr"},
               "Texture Bindings": binds}, open(re_path, "w"))
    mrl3_path = os.path.join(tmp, "mrl3_preset.json")
    json.dump({"Material Header": {"mmtrName": "ChrHair"},
               "Map List": [{"name": st} for st in MRL3_SLOTS]}, open(mrl3_path, "w"))
    return re_path, mrl3_path


def _scenarios():
    keys = ("strat", "use_toon", "skip", "emi_zero", "source", "slot_direct", "ao", "globals")
    for combo in itertools.product(
            ("images", "defaults", "tinted", "bakes"), (False, True), (False, True),
            (False, True), ("PBR", "SLOT"), ("none", "some"), ("none", "user", "shader"),
            ("plain", "global_toon_nomip_grade")):
        yield dict(zip(keys, combo))


# ── Running one side ─────────────────────────────────────────────────────────

def _entry(i, sc, preset, files):
    e = types.SimpleNamespace(
        blender_material=f"mat{i % 7}", material_preset=preset, preset_locked=False,
        preset_path_override="", shader_source=sc["source"], use_toon=sc["use_toon"],
        generate_mipmaps=bool(i % 3), skip_textures=sc["skip"], use_ao=sc["ao"] == "user",
        ao_image=files["ao"] if sc["ao"] == "user" else "", ao_ch='B', ao_inv=bool(i % 2),
        ao_strength=0.5, hide_snow_overlay=bool(i % 2))
    for pt in ("color", "normal", "roughness", "metallic", "alpha", "emissive"):
        setattr(e, f"bake_size_{pt}", 2048 if pt == "normal" and i % 4 == 0 else 0)
    return e


def _settings(sc):
    g = sc["globals"] != "plain"
    return types.SimpleNamespace(flip_normal_g=g, octahedral_normals=g,
                                 global_use_toon=g, global_disable_mipmaps=g,
                                 global_color_grade='WARM' if g else 'NONE')


def _install_stubs(mods, rec, strategies, files, sc_holder):
    def strategies_for(mat, source):
        return dict(strategies[sc_holder["sc"]["strat"]])

    def get_pbr_paths(mat, strats, tmp_dir, bake_size, context, mesh_obj,
                      channel_sizes=None, mesh_objects=None):
        rec.rec("bake_sizes", bake_size, tuple(sorted((channel_sizes or {}).items())))
        out = {}
        for pt, sv in strats.items():
            if sv[0] == 'DIRECT':
                out[pt] = sv[1]
            elif sv[0] == 'BAKE':
                # normal "fails" to bake -> exercises the no-source path
                out[pt] = None if pt == "normal" else f"BAKED:{pt}"
            else:
                out[pt] = f"SOLIDPNG:{pt}"
        return out

    def slot_sources(mat, slot_types):
        if sc_holder["sc"]["slot_direct"] == "none":
            return {}
        return {st: (files["fx"] if "Fx" in st else files["albd_slot"], "name")
                for st in slot_types if st in ("FxMap", "BaseDielectricMap", "AlbedoMap")}

    def shader_image(mat, socket):
        return files["ao"] if sc_holder["sc"]["ao"] == "shader" and socket == 'AO' else None

    def write(src, disk, temp_dir, **kw):
        rec.rec("write", os.path.basename(str(src)), os.path.relpath(disk, sc_holder["root"]),
                kw.get("dds_fmt"), kw.get("generate_mipmaps"), kw.get("mip_quality", "FAST"),
                kw.get("grade_mode"))

    def compose(slot_type, pbr_paths, pbr_channels, temp_dir, tex_name, pbr_inv=None, **kw):
        rec.rec("compose", slot_type, tex_name, tuple(sorted((k, str(v)) for k, v in pbr_paths.items() if v)),
                tuple(sorted(pbr_channels.items())), tuple(sorted((pbr_inv or {}).items())),
                tuple(sorted((k, str(v)) for k, v in kw.items() if k != "channel_maps")))
        if "BAKED:normal" in str(pbr_paths) or (pbr_paths.get("normal") is None
                                                 and slot_type.startswith("Normal")):
            return None
        return f"COMPOSED_{slot_type}_{tex_name}.png"

    def solid(rgba, tmp_dir, name_hint, size=256):
        rec.rec("solid", tuple(round(float(c), 5) for c in rgba), name_hint, size)
        return f"SOLID_{name_hint}.png"

    def stage(src, temp_dir, tex_name, slot_type):
        rec.rec("stage", os.path.basename(src), tex_name, slot_type)
        return f"STAGED_{tex_name}_{slot_type}{os.path.splitext(src)[1]}"

    def placeholder(slot_type, tex_name, natives_root, base_path, temp_dir, abbrev, ver, art,
                    i2d, d2t, cache, platform_segment='STM'):
        rec.rec("placeholder", slot_type, tex_name)
        return f"Art/{base_path}/{tex_name}_{slot_type}.tex"

    stubs = dict(
        packed_shader_strategies=strategies_for, _get_pbr_paths=get_pbr_paths,
        find_slot_sources=slot_sources, find_shader_socket_image=shader_image,
        find_shader_socket_value=lambda mat, s, d=1.0: 0.75,
        find_shader_slot_supplies=lambda mat: {}, shader_pbr_contributions=lambda mat: set(),
        _emissive_strength_is_zero=lambda mat: sc_holder["sc"]["emi_zero"],
        _detect_max_tex_size=lambda mat: 1024,
        _find_meshes_by_material=lambda col, name: [],
        _mhwi_find_meshes_by_material=lambda col, name: [],
        write_slot_tex=write, _compose_channels=compose,
        _generate_solid_texture_path=solid, stage_source_file=stage,
        _resolve_placeholder_slot=placeholder,
        _albedo_alpha_is_white=lambda p: "albd_slot" not in str(p),
    )
    for name, fn in stubs.items():
        _setattr_in(mods, name, fn)


def _re_reader(rec, preset_path):
    def read(path, col):
        data = json.load(open(path))
        b = [types.SimpleNamespace(textureType=x["Texture Type"], path=x["Texture Path"])
             for x in data["Texture Bindings"]]
        obj = types.SimpleNamespace(re_mdf_material=types.SimpleNamespace(
            materialName="", textureBindingList_items=b))
        rec.objs.append(obj)
        return obj
    return read


def _mrl3_reader(rec):
    def read(path, col):
        data = json.load(open(path))
        m = types.SimpleNamespace(
            materialName="", mmtrName=data["Material Header"]["mmtrName"],
            surfaceCoef=(0,), alphaCoef=(0,),
            mapList_items=[types.SimpleNamespace(name=x["name"], value="") for x in data["Map List"]])
        obj = types.SimpleNamespace(mhw_mrl3_material=m)
        rec.objs.append(obj)
        return obj
    return read


def _run_side(side, bpy, gen_mod, mrl3_mod, cls, mods, tmp, presets, strategies, files):
    rec = Recorder()
    rec.objs = []
    natives = os.path.join(tmp, f"natives_{side}")
    os.makedirs(natives, exist_ok=True)
    holder = {"root": natives}
    _install_stubs(mods, rec, strategies, files, holder)
    for i in range(7):
        if f"mat{i}" not in bpy.data.materials:
            bpy.data.materials.new(f"mat{i}")

    i2d = lambda lst, out, mips, *a: rec.rec("i2d", tuple(os.path.basename(p) for p, _ in lst), mips)
    d2t = lambda lst, out: rec.rec("d2t", len(lst))
    re_read = _re_reader(rec, presets[0])
    mrl3_read = _mrl3_reader(rec)
    re_cache, mrl3_cache = {}, {}
    runner = types.SimpleNamespace(_unresolved_channels=[])
    mrl3_self = types.SimpleNamespace(_unresolved_channels=[], _log_tag="MRL3 Gen", _bake_size=1024)
    mrl3_proc = mrl3_mod.MHWI_OT_Mrl3GenProcess
    for i, sc in enumerate(_scenarios()):
        holder["sc"] = sc
        rec.rec("--", i)
        if i % 3 == 0:
            # Fresh caches now and then: a cache shared across all 768 runs
            # would answer nearly every write from the first hit.
            re_cache.clear()
            mrl3_cache.clear()
        ent = _entry(i, sc, presets[0], files)
        try:
            gen_mod.MdfGenProcessBase._process_one_material(
                runner, None, ent, _settings(sc), None, natives, "Author/Char", tmp,
                i2d, d2t, re_read, cls, None, re_cache)
        except Exception as err:
            rec.rec("RE raised", type(err).__name__, str(err))
        rec.rec("re_bind", tuple((b.textureType, b.path) for b in
                                 rec.objs[-1].re_mdf_material.textureBindingList_items),
                rec.objs[-1].re_mdf_material.materialName)
        ent = _entry(i, sc, presets[1], files)
        _setattr_in([mrl3_mod], "_call_mhwi_read_preset", mrl3_read)
        bound = types.MethodType(mrl3_proc._process_one_material, mrl3_self)
        try:
            bound(None, ent, _settings(sc), None, natives, "pl/f_equip/x/tex", tmp,
                  i2d, d2t, None, mrl3_cache)
        except Exception as err:
            rec.rec("MRL3 raised", type(err).__name__, str(err))
        m = rec.objs[-1].mhw_mrl3_material
        rec.rec("mrl3_bind", tuple((x.name, x.value) for x in m.mapList_items), m.materialName,
                tuple(m.surfaceCoef), tuple(m.alphaCoef))
    rec.rec("unresolved", tuple((a, tuple(b)) for a, b in runner._unresolved_channels),
            tuple((a, tuple(b)) for a, b in mrl3_self._unresolved_channels))
    return rec.log


def _mhwi_bake_sizes(log):
    """MHWI now passes the per-channel bake sizes its dialog offers (the RE
    loop always did): in each scenario, the second bake call is MHWI's."""
    out, seen, i = [], 0, -1
    for e in log:
        if e[0] == "--":
            i, seen = e[1], 0
        elif e[0] == "bake_sizes":
            seen += 1
            if seen == 2:
                e = (e[0], e[1], (("normal", 2048),) if i % 4 == 0 else ())
        out.append(e)
    return out


def _octahedral_per_game(log):
    """The toggle no longer reaches _compose_channels as a bool: what goes is
    the slot types the generator's game declares (octahedral_slots), or none
    with the toggle off.  Only the MHWS loop passes it."""
    octa = sys.modules["mtk.games.mhws.mdf_generator"].MHWS_OT_MdfGenProcess._octahedral_slot_types
    now = {'True': str(frozenset(octa)), 'False': str(frozenset())}
    out = []
    for e in log:
        if e[0] == "compose":
            e = e[:-1] + (tuple((k, now.get(v, v) if k == 'octahedral' else v)
                                for k, v in e[-1]),)
        out.append(e)
    return out


#: (description, function(old_log) -> expected new log) for deliberate changes.
EXPECTED_CHANGES = [
    ("MHWI honours per-channel bake sizes", _mhwi_bake_sizes),
    ("octahedral packing is the game's slot table, not a bool", _octahedral_per_game),
]


def _legacy_null_rule(new_mods, mhwi_maps):
    """Put the pre-2026-10-13 "constant slot -> null" rule back into the new
    code, so the rest of the refactor is still compared call for call.

    Old rule: RE replaced a constant slot with its null when it equalled the
    all-PBR-defaults material; MHWI never did. New rule (tested on its own in
    test_gen_slot_plan.py): only when it equals the null's measured pixel.
    """
    base = sys.modules["mtk.core.mdf_tex_processor_base"]
    defaults = {pt: ('SOLID', tuple(v)) for pt, v in base.PBR_DEFAULTS.items()}
    for m in new_mods:
        real = vars(m).get("plan_slots")
        if real is None or getattr(real, "_legacy", False):
            continue
        down = vars(m).get("_try_downgrade_slot") or \
            sys.modules["mtk.core.mdf_generator_base"]._try_downgrade_slot

        def legacy(slot_types, channel_maps, _real=real, _down=down, **kw):
            kw["null_rgba"] = None if channel_maps is mhwi_maps else (
                lambda st: _down(st, defaults, {}, channel_maps))
            return _real(slot_types, channel_maps, **kw)
        legacy._legacy = True
        m.plan_slots = legacy


def run():
    tmp = tempfile.mkdtemp(prefix="gen_diff_")
    bpy, new_gen, old_gen, gen_mhws, new_mrl3, old_mrl3, new_mods, old_mods = _load_all(tmp)
    strategies, files = _strategy_sets(tmp)
    presets = _write_presets(tmp)
    cls = gen_mhws.MHWS_OT_MdfGenProcess

    old = _run_side("old", bpy, old_gen, old_mrl3, cls, old_mods, tmp, presets, strategies, files)
    _legacy_null_rule(new_mods, sys.modules["mtk.games.mhwi.mrl3_tex_processor"].MHWI_SLOT_CHANNEL_MAPS)
    # The generators' cache keys gained the encode settings (2026-10-13); with
    # that off, everything else must still match call for call. The new keys
    # are covered by test_processor_export.py's writer check.
    sys.modules["mtk.core.gen_pipeline"].SlotWriter._encode_in_key = False
    # Same for the composition inputs added to the key on 2026-10-15 (resized
    # sources, inverts, AO, the normal G flip / octahedral packing): the old key
    # shared e.g. an unflipped NormalMap with a material that asked for the flip.
    # Covered by test_composition_cache_key.py.
    sys.modules["mtk.core.gen_pipeline"].INPUTS_IN_KEY = False
    new = _run_side("new", bpy, new_gen, new_mrl3, cls, new_mods, tmp, presets, strategies, files)
    for why, fix in EXPECTED_CHANGES:
        old = fix(old)
        print(f"  expected change applied      -> {why}")

    old = [tuple(str(x).replace("natives_old", "natives_X") for x in e) for e in old]
    new = [tuple(str(x).replace("natives_new", "natives_X") for x in e) for e in new]
    n_sc = sum(1 for e in old if e[0] == "--")
    if old != new:
        for k, (a, b) in enumerate(zip(old, new)):
            if a != b:
                ctx = [e for e in old[:k] if e[0] == "--"][-1:]
                raise AssertionError(f"first difference at record {k} (scenario {ctx}):\n"
                                     f"  old: {a}\n  new: {b}")
        raise AssertionError(f"length differs: old {len(old)} vs new {len(new)}")
    writes = sum(1 for e in old if e[0] == "write")
    print(f"  old == new                   OK -> {n_sc} scenarios x 2 games, "
          f"{len(old)} records, {writes} writes")


if __name__ == "__main__":
    run()
    print("PASS")
