"""core/scheme_batch_export.py's DMC5 additions, run against fake bpy.

The scheme below has the shapes of NLboom0258's assets/export_schemes/dmc5/*.json:
a body with mdf2 list + .chain + its own fbxskel, wings with two .chain files,
an mdf2-only vfx part under its own group base_path, a weapon group shipped
``default_enabled: false`` and a gallery-viewer entry shipped ``enabled: false``.
Exporters are replaced by recorders; what is checked is which file each slot
writes and from what, not file contents.  The second half runs a spec with
every new field at its default, the way RE9/ONI construct theirs, and checks
the behaviours they relied on did not move.
"""

import contextlib
import os
import shutil
import sys
import tempfile
import types

import _harness


def _stub(name, **attrs):
    m = types.ModuleType(f"mtk.core.{name}")
    m.__dict__.update(attrs)
    sys.modules[f"mtk.core.{name}"] = m
    setattr(sys.modules["mtk.core"], name, m)
    return m


class Scene(dict):
    def __init__(self, settings):
        super().__init__()
        self.mhw_suite_settings = settings


class Cols(dict):
    """bpy.data.collections: iterates the collections, looks up by name."""
    def __iter__(self):
        return iter(list(self.values()))


class Col:
    def __init__(self, name, objects=()):
        self.name = name
        self.all_objects = list(objects)
        self.color_tag = "NONE"

    def get(self, key, default=None):
        return default


class Matrix:
    def __init__(self, tag):
        self.tag = tag

    def copy(self):
        return Matrix(self.tag)

    @staticmethod
    def Identity(n):
        return Matrix("I")


def run():
    bpy, _ns = _harness.setup()
    mathutils = types.ModuleType("mathutils")
    mathutils.Matrix = Matrix
    sys.modules["mathutils"] = mathutils

    calls = {"session": 0, "tri": []}

    @contextlib.contextmanager
    def _session(*a, **k):
        calls["session"] += 1
        yield None

    @contextlib.contextmanager
    def _filtered(_name):
        yield

    @contextlib.contextmanager
    def _triangulated(objects, game):
        calls["tri"].append((sorted(o for o in objects), game))
        yield list(objects)

    _stub("re_mesh_compat", call_re_mesh_op=lambda *a, **k: None,
          re_mesh_op_available=lambda op: True)
    _stub("bone_utils", align_armatures_by_name=lambda *a, **k: None,
          keep_unmatched_relative=lambda *a, **k: 0)
    _stub("console_export")
    _stub("export_verify", checked=lambda path, fn: fn())
    _stub("poll_msg", require=lambda *a: True)
    _stub("json_cache", load=lambda p: None)
    _stub("shapekey_export", GAMES={"RE9": {}, "ONI": {}}, session=_session, filtered=_filtered,
          export_kwargs=lambda: {}, write_presets=lambda *a, **k: ([], None),
          part_names=lambda c: [], draw=lambda *a, **k: None)
    _stub("optional_editors", EDITORS={}, EXPORTERS={}, entry_slots=lambda *a, **k: [],
          available=lambda ft: False, available_slots=lambda: set(),
          collection_type=lambda ft: "", slot_type=lambda s: s, slot_label=lambda s: s.upper())
    _stub("export_prep", triangulated_for_export=_triangulated)
    for name in ("mod_root", "ui_text_wrap"):
        m = _harness.load(f"mtk.core.{name}", f"core/{name}.py", "mtk.core")
        setattr(sys.modules["mtk.core"], name, m)
    sbe = _harness.load("mtk.core.scheme_batch_export", "core/scheme_batch_export.py", "mtk.core")
    wrap = sys.modules["mtk.core.ui_text_wrap"]

    tmp = tempfile.mkdtemp(prefix="mtk_sbe_")
    try:
        _run(bpy, sbe, wrap, calls, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("test_scheme_export_dmc5: PASS")


def _run(bpy, sbe, wrap, calls, tmp):
    addon = os.path.join(tmp, "addon")
    natives_root = os.path.join(tmp, "mod")
    os.makedirs(natives_root)
    sbe._addon_dir = lambda: addon

    written = []          # (kind, natives-relative path, target)

    def recorder(kind):
        def export(filepath, target):
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            open(filepath, "w").write(f"{kind}:{target}")
            written.append((kind, os.path.relpath(filepath, natives_root).replace(os.sep, "/"), target))
        export.__name__ = f"do_export_{kind}"
        return export

    for kind in ("mesh", "mdf2", "sfur", "chain2", "clsp", "chain"):
        setattr(sbe, f"do_export_{kind}", recorder(kind))

    # fbxskel: the real do_export_fbxskel, around a recording operator call.
    # rest_seen holds each call's pose tags and whether usePose=False was passed.
    rest_seen = []
    use_pose = {"has": False}

    class PB:
        def __init__(self, name):
            self.name = name
            self.matrix_basis = Matrix("posed")

    class Arm:
        type = 'ARMATURE'

        def __init__(self, name):
            self.name = name
            self.pose = types.SimpleNamespace(bones=[PB("root"), PB("spine")])

    rec_fbx = recorder("fbxskel")

    def fbx_watch(filepath, target, **kw):
        rest_seen.append([pb.matrix_basis.tag for pb in bpy.data.objects[target].pose.bones]
                         + (["usePose=False"] if kw == {"usePose": False} else []))
        rec_fbx(filepath, target)
    sbe._write_fbxskel = fbx_watch
    sbe._fbxskel_has_use_pose = lambda: use_pose["has"]

    bpy.data.collections = Cols({n: Col(n, [f"{n}_obj"]) for n in
                            ("body.mesh", "body.mdf2", "body.chain", "wing.chain", "vfx.mdf2",
                             "rebellion.mesh", "rebellion.mdf2")})
    arm = Arm("body_rig")
    bpy.data.objects = {"body_rig": arm}

    # mirrored blanks: the unbound head mesh has one, its mdf2 does not
    blank_head = os.path.join(addon, "assets", "blank_files", "dmc5", "character", "player",
                              "pl0100_dante", "pl0100_01_head", "pl0100_01.mesh.1808282334")
    os.makedirs(os.path.dirname(blank_head))
    open(blank_head, "w").write("BLANK_HEAD")

    spec = sbe.SchemeExportSpec(
        code="DMC5", op_prefix="dmc5", key_prefix="dmc5", title="DMC5 Batch Exporter",
        scheme_dir="dmc5", blank_dir="dmc5", natives_root_key="dmc5_natives_root",
        scheme_setting="dmc5_export_scheme", blank_setting="dmc5_use_blank_export",
        fbxskel_base="x64/character/player",
        slots=("mesh", "mdf2", "chain"), blank_layout="mirror", platform_segment="x64",
        no_blank_types=(), entry_toggles=True, wrap_notes=True, has_simplified=False,
        # DMC5's real spec triangulates through auto-fix; the toggle is the
        # framework's, exercised here under DMC5's old setting name.
        triangulate_setting="dmc5_triangulate_face", triangulate_game="dmc5",
        op_ids={"clear_normal_binding": "dmc5.clear_entry_binding"})
    exp = sbe.SchemeExporter(spec)
    cid = "dmc5_dante"
    scheme = {
        "character_id": cid, "base_path": "x64/character/player",
        "groups": [
            {"name": "body", "entries": [{
                "id": "pl0100_body", "mesh": "pl0100_dante/pl0100_body/pl0100.mesh.1808282334",
                "mdf2": ["pl0100_dante/pl0100_body/pl0100.mdf2.10",
                         "pl0100_dante/pl0100_body/pl0100_wet.mdf2.10"],
                "chain": "pl0100_dante/pl0100_body/pl0100.chain.21",
                "fbxskel": "pl0100_dante/pl0100_body/pl0100.fbxskel.3", "note": "body"}]},
            {"name": "head", "entries": [{
                "id": "pl0100_01_head", "mesh": "pl0100_dante/pl0100_01_head/pl0100_01.mesh.1808282334",
                "mdf2": ["pl0100_dante/pl0100_01_head/pl0100_01.mdf2.10"], "note": "head"}]},
            {"name": "wings", "entries": [{
                "id": "pl0120_04_wingopen",
                "chain": ["pl0120/pl0120_04_wingopen/pl0120_04.chain.21",
                          "pl0120/pl0120_04_wingopen/pl0120_05.chain.21"], "note": "wings"}]},
            {"name": "vfx", "base_path": "x64/vfx/mesh/mesh_character/pl0100", "entries": [{
                "id": "vfx_pl0100_charge", "mdf2": ["mesh_03_pl0100_charge_000_00_00.mdf2.10"],
                "note": "vfx"}]},
            {"name": "weapon", "base_path": "x64/character/weapon", "default_enabled": False, "entries": [{
                "id": "wp01_000", "mesh": "wp01_000/wp01_000.mesh.1808282334",
                "mdf2": ["wp01_000/wp01_000.mdf2.10"], "note": "Rebellion"}]},
            {"name": "viewer", "base_path": "x64/prefab/menu/gallery/viewer/chain", "default_enabled": True,
             "entries": [{"id": "viewer_pl0100", "chain": "pl0100_viewer.chain.21", "note": "viewer"},
                         {"id": "viewer_wp", "chain": "wp_viewer.chain.21", "enabled": False,
                          "note": "viewer weapon"}]},
        ],
    }
    settings = types.SimpleNamespace(dmc5_use_blank_export=True, dmc5_triangulate_face=True,
                                     dmc5_export_scheme="x.json")
    scene = Scene(settings)
    context = types.SimpleNamespace(scene=scene)
    reports = []
    op = types.SimpleNamespace(report=lambda kind, msg: reports.append((kind, msg)))

    B = "body"
    exp.set_binding(scene, cid, "pl0100_body", "mesh", "body.mesh")
    exp.set_binding(scene, cid, "pl0100_body", "mdf2", "body.mdf2")
    exp.set_binding(scene, cid, "pl0100_body", "chain", "body.chain")
    exp.set_binding(scene, cid, "pl0100_body", "fbxskel", "body_rig")
    exp.set_binding(scene, cid, "pl0120_04_wingopen", "chain", "wing.chain")
    exp.set_binding(scene, cid, "vfx_pl0100_charge", "mdf2", "vfx.mdf2")
    exp.set_binding(scene, cid, "wp01_000", "mesh", "rebellion.mesh")
    exp.set_binding(scene, cid, "wp01_000", "mdf2", "rebellion.mdf2")
    exp.set_binding(scene, cid, "viewer_wp", "chain", "body.chain")
    # a stray simplified-mode flag from an old file does nothing without simplified mode
    scene[exp.simplified_key] = True
    assert exp.use_simplified(scene) is False

    assert exp._export_with_shapekeys(op, context, scene, settings, natives_root, scheme, "x.json") \
        == {'FINISHED'}
    assert calls["session"] == 0, "DMC5 has no shape-key settings: no session"
    # triangulated around the export: the bound mesh collections' objects only
    assert calls["tri"] == [(["body.mesh_obj"], "dmc5")], calls["tri"]

    files = {path: (kind, target) for kind, path, target in written}
    P = "natives/x64/character/player/pl0100_dante/pl0100_body/"
    assert files[P + "pl0100.mesh.1808282334"] == ("mesh", "body.mesh")
    assert files[P + "pl0100.mdf2.10"] == ("mdf2", "body.mdf2")
    assert files[P + "pl0100.chain.21"] == ("chain", "body.chain")
    assert files[P + "pl0100.fbxskel.3"] == ("fbxskel", "body_rig")
    # the second mdf2 is the export cache's copy of the first
    assert os.path.isfile(os.path.join(natives_root, P.replace("/", os.sep) + "pl0100_wet.mdf2.10"))
    # fbxskel from the rest pose, pose put back afterwards
    assert rest_seen == [["I", "I"]], rest_seen
    assert [pb.matrix_basis.tag for pb in arm.pose.bones] == ["posed", "posed"]
    # both wing chains
    W = "natives/x64/character/player/pl0120/pl0120_04_wingopen/"
    assert files[W + "pl0120_04.chain.21"] == ("chain", "wing.chain")
    assert os.path.isfile(os.path.join(natives_root, (W + "pl0120_05.chain.21").replace("/", os.sep)))
    # vfx mdf2 under the group's own base_path
    assert files["natives/x64/vfx/mesh/mesh_character/pl0100/mesh_03_pl0100_charge_000_00_00.mdf2.10"] \
        == ("mdf2", "vfx.mdf2")
    # unbound head: the mirrored blank mesh, and no mdf2 (no blank shipped for it)
    head = os.path.join(natives_root, "natives", "x64", "character", "player", "pl0100_dante",
                        "pl0100_01_head", "pl0100_01.mesh.1808282334")
    assert open(head).read() == "BLANK_HEAD"
    assert not os.path.exists(head.replace("pl0100_01.mesh.1808282334", "pl0100_01.mdf2.10"))
    # weapon group shipped unticked: bound or not, nothing written, no blank
    assert not any("weapon" in p for p in files), files
    assert not os.path.isdir(os.path.join(natives_root, "natives", "x64", "character", "weapon"))
    # viewer: the ticked one has nothing bound and no blank; the unticked one is bound but off
    assert not any("viewer" in p for p in files), files
    assert reports and reports[-1][0] == {'INFO'}, reports

    # ticking the weapon's mesh exports it; its mdf2 stays off
    exp.set_enabled(scene, cid, "wp01_000", "mesh", True)
    written.clear()
    exp._export(op, context, scene, settings, natives_root, scheme)
    got = {p: t for _k, p, t in written}
    assert got.get("natives/x64/character/weapon/wp01_000/wp01_000.mesh.1808282334") == "rebellion.mesh"
    assert "natives/x64/character/weapon/wp01_000/wp01_000.mdf2.10" not in got
    # the check / auto-fix pairs see the same defaults
    pairs = exp.bound_pairs(scene, scheme, False)
    assert any(mesh is not None and mesh.name == "rebellion.mesh" for _g, _m, mesh in pairs)
    assert not any(mdf is not None and mdf.name == "rebellion.mdf2" for _g, mdf, _m in pairs)

    # ToggleEntry flips from the default it was drawn with
    classes = sbe.build_classes(exp)
    toggle = next(c for c in classes if getattr(c, "bl_idname", None) == "dmc5.toggle_entry")
    pick_arm = next(c for c in classes if getattr(c, "bl_idname", None) == "dmc5.pick_armature")
    assert toggle.__name__ == "DMC5_OT_ToggleEntry"
    # the fork's id for the clear button survives; every other id is <prefix>.<name>
    ids = {getattr(c, "bl_idname", None) for c in classes}
    assert "dmc5.clear_entry_binding" in ids and "dmc5.clear_normal_binding" not in ids, ids
    assert {"dmc5.batch_export", "dmc5.batch_export_dialog", "dmc5.pick_binding"} <= ids, ids
    me = types.SimpleNamespace(character_id=cid, entry_id="wp01_000", suffix="mdf2", default_enabled=False)
    toggle.execute(me, context)
    assert exp.get_enabled(scene, cid, "wp01_000", "mdf2", False) is True
    # PickArmature: per entry, and the scheme-level one by default
    me = types.SimpleNamespace(character_id=cid, entry_id="pl0100_01_head", armature_name="body_rig")
    pick_arm.execute(me, context)
    assert exp.get_binding(scene, cid, "pl0100_01_head", "fbxskel") == "body_rig"
    me = types.SimpleNamespace(character_id=cid, entry_id="", armature_name="body_rig")
    pick_arm.execute(me, context)
    assert exp.get_binding(scene, cid, "_fbxskel", "fbxskel") == "body_rig"
    # bindings land under the fork's own keys (dmc5ex_/dmc5en_), so its saved files read back
    assert scene["dmc5ex_dmc5_dante_pl0100_body_mesh"] == "body.mesh"
    assert scene["dmc5en_dmc5_dante_wp01_000_mesh"] is True

    # picker items: one list per kind, kept alive between calls
    bpy.data.collections = Cols({"x.chain": Col("x.chain")})
    a = sbe._get_filtered_collections("chain")
    b = sbe._get_filtered_collections("chain")
    assert a is b and [i[0] for i in a] == ["x.chain"]
    assert sbe._get_filtered_collections("mesh")[0][0] == "NONE"

    # ── spec validation ────────────────────────────────────────────────────
    base = dict(code="X", op_prefix="x", key_prefix="x", title="X", scheme_dir="x", blank_dir="x",
                natives_root_key="x_natives_root", scheme_setting="s", blank_setting="b",
                fbxskel_base="")
    for bad in ({"slots": ("mesh", "jcns")}, {"blank_layout": "folder"},
                {"blank_layout": "mirror"}, {"triangulate_setting": "t"},
                {"op_ids": {"clear_entry": "x.y"}}):
        try:
            sbe.SchemeExportSpec(**base, **bad)
            raise AssertionError(f"accepted {bad}")
        except ValueError:
            pass
    assert sbe.mirrored_blank_rel("x64/character/x64/a.mesh", "x64") == "character/x64/a.mesh"
    assert sbe.mirrored_blank_rel("STM/a.mesh", "x64") == "STM/a.mesh"

    # ── defaults: what RE9 / ONI construct ────────────────────────────────
    d = sbe.SchemeExportSpec(**base)
    assert d.slots == sbe.SLOTS and d.blank_layout == "type" and d.has_simplified
    assert d.no_blank_types == frozenset(sbe.NO_BLANK_FILE_TYPES)
    assert not (d.entry_toggles or d.wrap_notes or d.triangulate_setting)
    dexp = sbe.SchemeExporter(d)
    os.makedirs(os.path.join(addon, "assets", "blank_files", "x"))
    open(os.path.join(addon, "assets", "blank_files", "x", "blank.mesh"), "w").write("GENERIC")
    bpy.data.collections = Cols({"c.chain2": Col("c.chain2")})
    bpy.data.objects = {"body_rig": arm}
    s2 = types.SimpleNamespace(b=True)
    scene2 = Scene(s2)
    scheme2 = {"character_id": "c", "base_path": "stm/character", "fbxskel": "c.fbxskel.7", "groups": [
        {"name": "g", "entries": [{"id": "e", "mesh": "e/e.mesh.1", "mdf2": ["e/e.mdf2.51"],
                                   "chain2": ["e/e.chain2.15"], "chain": "e/e.chain.53"}]}]}
    dexp.set_binding(scene2, "c", "e", "chain2", "c.chain2")
    dexp.set_binding(scene2, "c", "_fbxskel", "fbxskel", "body_rig")
    written.clear(); rest_seen.clear(); calls["tri"].clear()
    dexp._export(op, types.SimpleNamespace(scene=scene2), scene2, s2, natives_root, scheme2)
    got = {p: (k, t) for k, p, t in written}
    # generic type blank for the unbound mesh; mdf2 has no blank here
    mesh_out = os.path.join(natives_root, "natives", "stm", "character", "e", "e.mesh.1")
    assert open(mesh_out).read() == "GENERIC"
    assert got["natives/stm/character/e/e.chain2.15"] == ("chain2", "c.chain2")
    # every game writes fbxskel from the rest pose now: an old REME has its
    # pose cleared for the call and put back ...
    assert rest_seen == [["I", "I"]], rest_seen
    assert [pb.matrix_basis.tag for pb in arm.pose.bones] == ["posed", "posed"]
    # ... and a REME with usePose is told instead, the pose left alone
    use_pose["has"] = True
    written.clear(); rest_seen.clear()
    dexp._export(op, types.SimpleNamespace(scene=scene2), scene2, s2, natives_root, scheme2)
    assert rest_seen == [["posed", "posed", "usePose=False"]], rest_seen
    use_pose["has"] = False
    # a "chain" key is only written for games that bind it -- unbound, no blank
    assert not os.path.exists(os.path.join(natives_root, "natives", "stm", "character", "e", "e.chain.53"))
    assert calls["tri"] == []
    # simplified mode still offered and honoured
    scene2[dexp.simplified_key] = True
    assert dexp.use_simplified(scene2) is True
    # a scheme with no enabled flags: every slot defaults to on, as before
    assert sbe.entry_default_enabled({}, {}) is True
    assert dexp.get_enabled(scene2, "c", "e", "mesh") is True

    # ── note wrapping ──────────────────────────────────────────────────────
    m = wrap.Metrics()
    note = "沾血状态身体(无网格; boss 用 enemy/todome 材质)" * 3
    lines = wrap.note_lines("pl0130_body", note, m)
    assert len(lines) > 1 and lines[0].startswith("pl0130_body  ")
    assert all(m.text(l) <= wrap.DETAIL_PX for l in lines), [m.text(l) for l in lines]
    # the note survives the wrap character for character (its own spaces included)
    body =[lines[0][len("pl0130_body  "):]] + [l[len(lines[1]) - len(lines[1].lstrip(" ")):] for l in lines[1:]]
    assert "".join(body) == note
    indent = len(lines[1]) - len(lines[1].lstrip(" "))
    assert abs(indent * m.char(" ") - m.text("pl0130_body  ")) < m.char(" ")
    assert wrap.note_lines("x", "", m) == ["x"]
    long_id = "a" * 70
    out = wrap.note_lines(long_id, "note", m)
    assert out[0] == long_id and out[1] == "note"
    # high DPI: less room in base pixels, more lines
    assert len(wrap.note_lines("pl0130_body", note, m, scale=2.0)) > len(lines)


if __name__ == "__main__":
    run()
