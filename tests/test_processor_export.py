"""Both processors' export loops, end to end with the texture I/O stubbed.

Since 2026-10-13 they write through core/gen_pipeline.SlotWriter with one
cache per run: a slot whose inputs equal an earlier material's reuses that
texture instead of composing and encoding it again. What must hold:

  * equal inputs -> the second material's binding is the first one's texture,
    and nothing is composed or written for it;
  * different encode settings (mips on/off, mip quality) -> no sharing;
  * "materials only" writes binding paths and no texture;
  * the material's mip quality reaches the writer -- on MHWI too, whose old
    inline write dropped it.
"""

import os
import sys
import tempfile
import types

import _harness


def _load():
    bpy, ns = _harness.setup()
    for name, rel in (("slot_resolver", "core/slot_resolver.py"),
                      ("slot_sources", "core/slot_sources.py"),
                      ("mdf_tex_processor_base", "core/mdf_tex_processor_base.py")):
        setattr(sys.modules["mtk.core"], name, _harness.load(f"mtk.core.{name}", rel, "mtk.core"))
    _harness._pkg("mtk.games.mhws", os.path.join(_harness.ROOT, "games", "mhws"))
    mhws = _harness.load("mtk.games.mhws.mdf_tex_processor", "games/mhws/mdf_tex_processor.py",
                         "mtk.games.mhws")
    mhwi = _harness.load("mtk.games.mhwi.mrl3_tex_processor", "games/mhwi/mrl3_tex_processor.py",
                         "mtk.games.mhwi")
    return bpy, sys.modules["mtk.core.mdf_tex_processor_base"], mhws, mhwi


def _slot(st, mode="AUTO", direct=""):
    s = types.SimpleNamespace(texture_type=st, original_path="", mode=mode,
                              direct_image=direct, expanded=False,
                              format_override="AUTO")
    for c in "rgba":
        setattr(s, f"feat_{c}", "")
        setattr(s, f"feat_{c}_ch", "R")
        setattr(s, f"feat_{c}_inv", False)
    return s


def _mat(name, slots, files, mips=True, quality="FAST", skip=False):
    pbr = types.SimpleNamespace(normal_flip_g=False)
    for pt in sys.modules["mtk.core.mdf_tex_processor_base"].PBR_TYPES:
        setattr(pbr, pt, files.get(pt, ""))
        setattr(pbr, f"{pt}_ch", "R")
        setattr(pbr, f"{pt}_inv", False)
    return types.SimpleNamespace(material_obj_name=name, material_name=name,
                                 generate_mipmaps=mips, mipmap_strategy=quality,
                                 skip_textures=skip, pbr=pbr, slots=slots)


def _run(proc_cls, settings_attr, root_key, mats, objs, collection_attr, mods, tmp):
    log = []

    def write(src, disk, temp_dir, **kw):
        log.append(("write", os.path.basename(disk), kw.get("generate_mipmaps"),
                    kw.get("mip_quality", "<default>")))

    def compose(slot_type, pbr_paths, pbr_channels, temp_dir, tex_name, *a, **kw):
        log.append(("compose", slot_type, tex_name))
        return os.path.join(tmp, f"{tex_name}_{slot_type}.png")

    for m in mods:
        for name, fn in (("write_slot_tex", write), ("_compose_channels", compose),
                         ("_import_tex_utils", lambda: (lambda *a, **k: None, lambda *a, **k: None)),
                         ("_import_mhwtex_convert", lambda: (lambda *a, **k: None))):
            if name in vars(m):
                setattr(m, name, fn)

    col = types.SimpleNamespace(objects=objs, all_objects=objs)
    settings = types.SimpleNamespace(materials=mats, texture_base_path="Author/Char",
                                     global_disable_mipmaps=False, global_color_grade='NONE',
                                     octahedral_normals=False)
    setattr(settings, collection_attr, col)
    scene = {root_key: tmp}
    scene_ns = types.SimpleNamespace(get=scene.get)
    setattr(scene_ns, settings_attr, settings)
    op = proc_cls()
    op.report = lambda level, msg: log.append(("report", tuple(level), msg))
    result = op.execute(types.SimpleNamespace(scene=scene_ns))
    return result, log


def run():
    _writer_keys()
    bpy, base, mhws, mhwi = _load()
    tmp = tempfile.mkdtemp(prefix="proc_export_")

    def f(name):
        p = os.path.join(tmp, name)
        open(p, "wb").write(b"x")
        return p
    files = {"color": f("alb.png"), "normal": f("nrm.png"), "roughness": f("rgh.png")}
    other = dict(files, color=f("alb2.png"))

    # ── RE (MHWS) processor ───────────────────────────────────────────────────
    def re_obj(name):
        b = [types.SimpleNamespace(textureType=st, path="")
             for st in ("BaseDielectricMap", "NormalRoughnessOcclusionMap")]
        return types.SimpleNamespace(re_mdf_material=types.SimpleNamespace(
            textureBindingList_items=b, mmtrPath=""))

    def re_slots():
        return [_slot("BaseDielectricMap"), _slot("NormalRoughnessOcclusionMap")]

    mats = [_mat("A", re_slots(), files), _mat("B", re_slots(), files),
            _mat("C", re_slots(), other), _mat("D", re_slots(), files, mips=False),
            _mat("E", re_slots(), files, quality="QUALITY"),
            _mat("F", re_slots(), files, skip=True)]
    objs = {m.material_obj_name: re_obj(m.material_obj_name) for m in mats}
    res, log = _run(mhws.MHWS_OT_MdfTexProcess, "mdf_tex_processor", "mhws_natives_root",
                    mats, objs, "mdf_collection", [base, mhws], tmp)
    assert res == {'FINISHED'}, (res, [e for e in log if e[0] == "report"])
    bind = {n: {b.textureType: b.path for b in o.re_mdf_material.textureBindingList_items}
            for n, o in objs.items()}
    composed = [e[2] for e in log if e[0] == "compose"]
    writes = [e for e in log if e[0] == "write"]

    assert bind["B"] == bind["A"] and "A_" in bind["A"]["BaseDielectricMap"], bind
    assert "B" not in composed, "B's inputs equal A's -> nothing composed for B"
    # C differs only in colour: its albedo is its own, its NRRO is A's
    assert "C_" in bind["C"]["BaseDielectricMap"]
    assert bind["C"]["NormalRoughnessOcclusionMap"] == bind["A"]["NormalRoughnessOcclusionMap"]
    # different encode settings never share
    for n in ("D", "E"):
        assert all(f"/{n}_" in p or p.split("/")[-1].startswith(f"{n}_")
                   for p in bind[n].values()), (n, bind[n])
    assert ("write", "E_ALBD.tex.241106027", True, "QUALITY") in writes \
        or any(e[1].startswith("E_") and e[3] == "QUALITY" for e in writes), writes
    assert any(e[1].startswith("D_") and e[2] is False for e in writes)
    # materials only: paths, no texture
    assert all(p.split("/")[-1].startswith("F_") for p in bind["F"].values()), bind["F"]
    assert not any(e[1].startswith("F_") for e in writes) and "F" not in composed
    print(f"  RE processor                 OK -> {len(writes)} writes for 6 materials "
          f"(B shared, C half-shared, D/E own, F paths only)")

    # ── MHWI processor ────────────────────────────────────────────────────────
    def mrl3_obj():
        return types.SimpleNamespace(mhw_mrl3_material=types.SimpleNamespace(mapList_items=[
            types.SimpleNamespace(name=st, value="") for st in ("AlbedoMap", "NormalMap")]))

    def mrl3_slots():
        return [_slot("AlbedoMap"), _slot("NormalMap")]

    mats = [_mat("a", mrl3_slots(), files), _mat("b", mrl3_slots(), files),
            _mat("c", mrl3_slots(), files, quality="QUALITY")]
    objs = {m.material_obj_name: mrl3_obj() for m in mats}
    res, log = _run(mhwi.MHWI_OT_Mrl3TexProcess, "mhwi_mrl3_tex_processor", "mhwi_natives_root",
                    mats, objs, "mrl3_collection", [base, mhwi], tmp)
    assert res == {'FINISHED'}, (res, [e for e in log if e[0] == "report"])
    val = {n: {x.name: x.value for x in o.mhw_mrl3_material.mapList_items}
           for n, o in objs.items()}
    writes = [e for e in log if e[0] == "write"]
    assert val["b"] == val["a"] and val["a"]["AlbedoMap"], val
    assert val["c"]["AlbedoMap"] != val["a"]["AlbedoMap"]
    assert any(e[3] == "QUALITY" for e in writes), \
        "MHWI's write must carry the mip quality now"
    print(f"  MHWI processor               OK -> {len(writes)} writes for 3 materials "
          "(b shared, c own), mip quality passed")


def _writer_keys():
    """The encode settings are part of every SlotWriter cache key -- the
    generators' too, whose keys used to ignore them (2026-10-13)."""
    gp = _harness.load_standalone("gen_pipeline", "core/gen_pipeline.py")
    cache, writes = {}, []

    def writer(mips, quality=None):
        return gp.SlotWriter(
            cache=cache, temp_dir="t", disk_path=lambda st: f"/d/{st}_{mips}_{quality}.tex",
            binding=lambda st: f"{st}_{mips}_{quality}", srgb_slots=set(),
            write_tex=lambda *a, **k: writes.append(k.get("generate_mipmaps")),
            resolve_format=lambda st, s: "BC7_UNORM", image_to_dds=None, dds_to_tex=None,
            mipmaps=mips, grade_mode="NONE", log_tag="t", mip_quality=quality)

    key = ("ALBD", (("color", "a.png"),), frozenset())
    a = writer(True)
    a.write("ALBD", "a.png", key, note=None)
    assert writer(True).cached(key) is not None, "same settings -> shared"
    assert writer(False).cached(key) is None, "mipmaps off must not reuse a mipmapped texture"
    assert writer(True, "QUALITY").cached(key) is None, "a different mip quality must not share"
    # Per-slot format override: an explicit format keys its own entry, and an
    # SRGB encode of a source must not be reused as its linear encode.
    key2 = ("ALBD", (("color", "b.png"),), frozenset())
    writer(True).write("ALBD", "b.png", key2, note=None, dds_fmt="BC7_UNORM_SRGB")
    assert writer(True).cached(key2, "BC7_UNORM_SRGB") is not None, "same override -> shared"
    assert writer(True).cached(key2, "BC7_UNORM") is None, "SRGB must not stand in for linear"
    assert writer(True).cached(key2) is None, "override entry must not answer an AUTO lookup"
    print("  writer cache keys            OK -> encode settings separate textures")


if __name__ == "__main__":
    run()
    print("PASS")
