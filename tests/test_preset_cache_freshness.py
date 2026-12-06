"""core.mdf_generator_base -- preset caches must notice the user editing presets.

These caches sit in front of RE Mesh Editor's own ``Presets/<game>/`` folder, which
is **the user's** folder: they add a preset and they edit one, mid-session, precisely
when they are unhappy with what the current one produces. A cache keyed only on the
game name keeps answering from before that edit until Blender restarts, and nothing
on screen says so -- the dropdown simply does not list the file they just saved.

That was the live bug: ``invalidate_preset_cache()`` existed from the start and was
never called from anywhere in the addon, so the first scan of a session was the only
one.

Two different freshness rules are pinned here, because they are not the same problem:

* the **items list** is rescanned on every call and the cached list returned only
  when the names match. The folder's own mtime is not usable as a shortcut --
  measured on this filesystem, a second create and a delete both left it unchanged --
  and at 57 us against 87 us for the whole scan it would not be worth it anyway.
* the **per-file content** answers turn over on ``(mtime_ns, size)``. That is a
  heuristic and is meant to be: mtime alone missed 169 of 199 consecutive rewrites
  here. It is only allowed to gate an extra row in the generator panel; nothing that
  reaches an export is answered from it.
"""

import json
import os
import shutil
import sys
import tempfile

import _harness


def _load_generator(ns):
    _harness.load("mtk.core.slot_resolver", "core/slot_resolver.py", "mtk.core")
    _harness.load("mtk.core.slot_sources", "core/slot_sources.py", "mtk.core")
    _harness.load("mtk.core.mdf_tex_processor_base",
                  "core/mdf_tex_processor_base.py", "mtk.core")
    gen = _harness.load("mtk.core.mdf_generator_base",
                        "core/mdf_generator_base.py", "mtk.core")
    for name in ("slot_resolver", "slot_sources", "mdf_tex_processor_base",
                 "mdf_generator_base"):
        setattr(sys.modules["mtk.core"], name, sys.modules[f"mtk.core.{name}"])
    return gen


def _write_mdf(path, slots):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"Texture Bindings": [{"Texture Type": t} for t in slots]}, f)


def _write_mrl3(path, slots):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"Map List": [{"name": t} for t in slots]}, f)


def run():
    bpy, ns = _harness.setup()
    gen = _load_generator(ns)

    tmp = tempfile.mkdtemp(prefix="preset_cache_")
    try:
        # get_preset_dir_for_game reaches for the real RE Mesh Editor install; the
        # directory is injected into its own cache so this exercises the items cache
        # rather than addon discovery.
        gen._preset_dir_cache["TESTGAME"] = tmp

        # ── 1. The list follows create / rename / delete ─────────────────────
        _write_mdf(os.path.join(tmp, "alpha.json"), ["BaseDielectricMap"])
        assert [i[1] for i in gen.load_preset_enum_items("TESTGAME")] == ["alpha"]

        _write_mdf(os.path.join(tmp, "beta.json"), ["EmissiveMap"])
        assert [i[1] for i in gen.load_preset_enum_items("TESTGAME")] == \
            ["alpha", "beta"], "a preset added mid-session stayed invisible"
        print("  new preset appears          OK -> shows without restarting Blender")

        os.rename(os.path.join(tmp, "beta.json"), os.path.join(tmp, "gamma.json"))
        assert [i[1] for i in gen.load_preset_enum_items("TESTGAME")] == \
            ["alpha", "gamma"]
        os.remove(os.path.join(tmp, "gamma.json"))
        assert [i[1] for i in gen.load_preset_enum_items("TESTGAME")] == ["alpha"]
        print("  rename / delete             OK -> list follows the folder")

        # Rename and delete are the two the folder's mtime is measurably bad at, so
        # they are the reason this rescans rather than checking a timestamp.
        assert [i[0] for i in gen.load_preset_enum_items("TESTGAME")] == \
            [os.path.join(tmp, "alpha.json")]
        print("  item value is a full path   OK -> what readPresetJSON is handed")

        # An unchanged folder must hand back the *same list object*: Blender's C side
        # keeps the pointers a dynamic items= callback returns.
        first = gen.load_preset_enum_items("TESTGAME")
        assert gen.load_preset_enum_items("TESTGAME") is first
        print("  unchanged folder            OK -> same list object, not a copy")

        # ── 2. Per-file answers follow an in-place edit ──────────────────────
        # A folder's mtime does not move when a file inside it is rewritten, so this
        # is the case the items rescan cannot cover on its own.
        p = os.path.join(tmp, "alpha.json")
        dir_before = os.stat(tmp).st_mtime_ns
        assert gen.preset_has_emissive_slots(p) is False
        _write_mdf(p, ["BaseDielectricMap", "EmissiveMap"])
        assert os.stat(tmp).st_mtime_ns == dir_before, \
            "folder mtime moved on an in-place edit -- this would pass for the " \
            "wrong reason"
        assert gen.preset_has_emissive_slots(p) is True, \
            "edited preset still answering from its pre-edit contents"
        _write_mdf(p, ["BaseDielectricMap"])
        assert gen.preset_has_emissive_slots(p) is False
        print("  edited preset content       OK -> re-read, folder mtime unmoved")

        # The MRL3-side probe reads a different key and has its own cache.
        q = os.path.join(tmp, "mrl3.json")
        _write_mrl3(q, ["AlbedoMap"])
        assert gen.preset_has_albedo_blend_map(q) is False
        _write_mrl3(q, ["AlbedoMap", "AlbedoBlendMap"])
        assert gen.preset_has_albedo_blend_map(q) is True
        print("  albedo blend probe          OK -> same rule, separate cache")

        # ── 3. A vanished folder is reported, not remembered ────────────────
        gen._preset_dir_cache["GONE"] = os.path.join(tmp, "nope")
        items = gen.load_preset_enum_items("GONE")
        assert items and items[0][0] == 'NONE', items
        print("  missing folder              OK -> reports rather than caching stale")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        gen._preset_dir_cache.pop("TESTGAME", None)
        gen._preset_dir_cache.pop("GONE", None)
        gen.invalidate_preset_cache()


if __name__ == "__main__":
    run()
    print("PASS")
