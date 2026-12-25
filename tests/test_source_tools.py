"""core/source_tools.py: which conversion tools a source / target pair offers
(phase 5 step 5).

What this pins:
- every TOOLS entry names a real operator, an existing import preset and target
  game, and i18n keys that exist;
- Auto on a side hides nothing on that side, so the defaults show what the
  sidebar showed before; a chosen source / target filters;
- personal tools stay behind the preference;
- every shipped pose preset names the import preset it was recorded on, and the
  list filter keeps a record that names none;
- the fixed T-pose tools show for the sources they serve.
"""

import json
import os
import re

import _harness

ROOT = _harness.ROOT


def _bl_idnames():
    out = set()
    for d in ("core", "games", "ui"):
        for dirpath, _dirs, files in os.walk(os.path.join(ROOT, d)):
            for f in files:
                if f.endswith(".py"):
                    text = open(os.path.join(dirpath, f), encoding="utf-8").read()
                    out.update(re.findall(r'bl_idname\s*=\s*"([a-z0-9_]+\.[a-z0-9_]+)"', text))
    return out


def main():
    _harness.setup(version=(4, 3, 0))
    st = _harness.load_standalone("source_tools", "core/source_tools.py")
    strings = _harness.load_standalone("i18n_strings_ui", "core/i18n_strings/ui.py").STRINGS
    for mod in ("mhws", "mhwi"):
        strings = dict(strings, **_harness.load_standalone(
            "i18n_strings_" + mod, "core/i18n_strings/%s.py" % mod).STRINGS)
    import_dir = os.path.join(ROOT, "assets", "presets", "import")
    bone_dir = os.path.join(ROOT, "assets", "presets", "bone")
    games = {json.load(open(os.path.join(bone_dir, f), encoding="utf-8"))
             .get("preset_info", {}).get("game_code") for f in os.listdir(bone_dir)
             if f.endswith(".json")}

    # ── the table points at things that exist ───────────────────────────────
    ops = _bl_idnames()
    for tool in st.TOOLS:
        assert tool.op in ops, tool.op
        for src in tool.sources:
            assert os.path.isfile(os.path.join(import_dir, src)), src
        assert tool.target is None or tool.target in games, tool.target
        for key in (tool.text_key, tool.label_key):
            assert key is None or key in strings, key
    assert "ui.main_panel.source_tools_header" in strings
    for src in st.REE_TPOSE_SOURCES:
        assert os.path.isfile(os.path.join(import_dir, src)), src
    print("  table                        OK -> %d tools, operators / presets / keys exist"
          % len(st.TOOLS))

    # ── filters ─────────────────────────────────────────────────────────────
    ops_of = lambda *a: [t.op for t in st.tools_for(*a)]
    for auto in ("AUTO", "NONE", ""):
        assert st.chosen(auto) is None
    assert ops_of("AUTO", None, True) == [t.op for t in st.TOOLS], "Auto hid something"
    assert ops_of("AUTO", None, False) == [], "personal tools without the preference"
    assert ops_of("arknights.json", "MHWS", True) == ["mhws.endfield_face_rename",
                                                      "mhws.face_weight_simplify"]
    assert ops_of("arknights.json", "MHWI", True) == ["mhwi.endfield_face_rename",
                                                      "mhwi.endfield_tex_dialog"]
    assert ops_of("arknights.json", "RE9", True) == []
    assert ops_of("MMD.json", None, True) == []
    assert st.target_game("AUTO") is None and st.target_game("NONE") is None
    assert st.target_game("mhws.json") == "MHWS" and st.target_game("sf6.json") == "SF6"
    assert st.target_game("no_such_preset.json") is None
    print("  filters                      OK -> Auto hides nothing, source and target filter")

    # ── fixed T-pose tools ──────────────────────────────────────────────────
    # A转Tpose: every non-RE source (MMD, VRChat, Endfield ...), never an RE one
    for src in ("AUTO", "MMD.json", "VRChat.json", "arknights.json", "hd2.json"):
        assert st.show_a_to_t(src), src
    for src in st.REE_TPOSE_SOURCES:
        assert not st.show_a_to_t(src), src
    assert st.show_ree_to_t("AUTO") and st.show_ree_to_t("re9.json")
    assert not st.show_ree_to_t("MMD.json")
    print("  T-pose tools                 OK -> shown for their sources and for Auto")

    # ── pose presets name their source ──────────────────────────────────────
    pose_dir = os.path.join(ROOT, "assets", "presets", "pose")
    n = 0
    for f in sorted(os.listdir(pose_dir)):
        if not f.endswith(".json"):
            continue
        data = json.load(open(os.path.join(pose_dir, f), encoding="utf-8"))
        src = data.get("import_preset")
        assert src and os.path.isfile(os.path.join(import_dir, src)), (f, src)
        assert st.pose_preset_visible(src, "AUTO") and st.pose_preset_visible(src, src)
        n += 1
    assert not st.pose_preset_visible("MMD.json", "hd2.json")
    assert st.pose_preset_visible(None, "hd2.json"), "a record naming no source was hidden"
    print("  pose presets                 OK -> %d name their import preset" % n)

    print("test_source_tools: PASS")


if __name__ == "__main__":
    main()
