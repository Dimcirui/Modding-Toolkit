"""core.preset_guard + the addon_updater hook -- an update must not overwrite a
built-in preset the user edited.

Two layers.  The rule itself (canonical hashing, what counts as "ours") is checked
directly.  Then the real ``SingletonUpdater.deep_merge_directory`` is run over a
synthetic install + staged update, because the hook is only worth anything if the
updater actually consults it -- a correct rule wired into the wrong branch would pass
every unit check and still clobber the file.
"""
import json
import os
import shutil
import sys
import tempfile
import types

import _harness


def _write(root, rel, body):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(body if isinstance(body, bytes) else body.encode("utf-8"))
    return path


def _read(root, rel):
    with open(os.path.join(root, *rel.split("/")), "rb") as f:
        return f.read()


def _preset(mains):
    return json.dumps({"preset_info": {"name": "t", "type": "Y_PRESET"},
                       "mappings": {k: {"main": v, "aux": []} for k, v in mains.items()}},
                      indent=2, ensure_ascii=False)


def run():
    _harness.setup(version=(4, 3, 0))
    pg = _harness.load("mtk.core.preset_guard", "core/preset_guard.py", "mtk.core")
    sys.modules["mtk.core"].preset_guard = pg

    v1 = _preset({"hip": ["Hip"], "spine_01": ["Spine_0"]})
    v2 = _preset({"hip": ["Hip"], "spine_01": ["Spine_0"], "neck": ["Neck_0"]})
    edited = _preset({"hip": ["Hip"], "spine_01": ["Spine_0"], "breast_L": ["L_Bust"]})
    h = lambda s: pg.canonical_hash(s.encode("utf-8"))

    # ── 1. canonical hash: formatting-blind, content-sensitive ───────────────
    reformatted = json.dumps(json.loads(v1), indent=4, sort_keys=True)
    crlf_bom = b"\xef\xbb\xbf" + v1.replace("\n", "\r\n").encode("utf-8")
    assert h(reformatted) == h(v1)
    assert pg.canonical_hash(crlf_bom) == h(v1)
    print("  indent / key order / CRLF / BOM   OK -> same hash, a re-save is not an edit")

    swapped = _preset({"hip": ["Hip"], "spine_01": ["Spine_0"]}).replace(
        '"Spine_0"', '"Spine_0", "Spine_Alt"')
    assert h(swapped) != h(v1)
    reordered = v1.replace('"Hip"', '"Hip", "Pelvis"')
    assert h(reordered) != h(v1.replace('"Hip"', '"Pelvis", "Hip"'))
    assert h(edited) != h(v1)
    assert pg.canonical_hash(b'{"mappings": {') is None
    print("  added bone / main order / broken  OK -> all count as edits")

    # ── 2. the rule ──────────────────────────────────────────────────────────
    tmp = tempfile.mkdtemp(prefix="preset_guard_")
    try:
        rel = "assets/presets/bone/x.json"
        table = {rel: {h(v1), h(v2)}}
        for body, expect, why in [
                (v2, False, "current shipped version"),
                (v1, False, "older shipped version"),
                (reformatted, False, "shipped, re-saved"),
                (edited, True, "user added a bone"),
                ('{"mappings": {', True, "broken mid-edit, still theirs")]:
            p = _write(tmp, rel, body)
            assert pg.is_user_modified(rel, p, table) is expect, why
        p = _write(tmp, rel, edited)
        assert pg.is_user_modified(rel, p, None) is False            # no table: old behaviour
        assert pg.is_user_modified("core/x.json", p, table) is False  # not guarded
        other = "assets/presets/import/new.json"
        p = _write(tmp, other, v1)
        assert pg.is_user_modified(other, p, table) is True           # never shipped here
        print("  shipped/older/edited/unguarded    OK -> only user edits are protected")
    finally:
        shutil.rmtree(tmp)

    # ── 3. the real updater merge ────────────────────────────────────────────
    sys.modules.setdefault("addon_utils", types.ModuleType("addon_utils"))
    au = _harness.load("mtk.addon_updater", "addon_updater.py", "mtk")
    upd = au.Updater
    # The real overwrite rules, read from where addon_updater_ops sets them rather
    # than copied: the stock default is only *.py, under which no preset would ever
    # be overwritten and this whole test would pass vacuously.
    import ast
    with open(os.path.join(_harness.ROOT, "addon_updater_ops.py"), encoding="utf-8") as f:
        ops_tree = ast.parse(f.read())
    patterns = next(ast.literal_eval(n.value) for n in ast.walk(ops_tree)
                    if isinstance(n, ast.Assign)
                    and getattr(n.targets[0], "attr", "") == "overwrite_patterns")
    assert "*.json" in patterns, patterns
    upd.overwrite_patterns = patterns

    root = tempfile.mkdtemp(prefix="preset_merge_")
    try:
        base = os.path.join(root, "installed")
        merger = os.path.join(root, "staged")
        upd._updater_path = os.path.join(base, "mtk_updater")
        os.makedirs(upd._updater_path)

        A, B, C = ("assets/presets/bone/a.json", "assets/presets/bone/b.json",
                   "assets/presets/bone/c.json")
        NEW, MINE = "assets/presets/import/newname.json", "assets/presets/import/mine.json"
        official_new = _preset({"root": ["Root"]})

        def fresh_install():
            for d in (base, merger):
                for entry in os.listdir(d) if os.path.isdir(d) else ():
                    if entry != "mtk_updater":
                        p = os.path.join(d, entry)
                        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
            _write(base, A, v1)                                         # untouched
            _write(base, B, edited)                                     # user edited
            _write(base, C, reformatted.replace("\n", "\r\n"))          # re-saved only
            _write(base, NEW, edited)                                   # user's own file
            _write(base, MINE, edited)                                  # not in update
            _write(base, "core/x.py", "old")
            for rel in (A, B, C):
                _write(merger, rel, v2)
            _write(merger, NEW, official_new)
            _write(merger, "core/x.py", "new")
            _write(merger, "__init__.py", "")

        fresh_install()
        _write(merger, pg.HASHES_NAME, json.dumps({"presets": {
            A: [h(v1), h(v2)], B: [h(v1), h(v2)], C: [h(v1), h(v2)],
            NEW: [h(official_new)]}}))
        upd._json = {}
        upd.deep_merge_directory(base, merger)

        assert _read(base, A) == v2.encode()
        assert _read(base, C) == v2.encode()
        assert _read(base, B) == edited.encode()
        assert _read(base, NEW) == edited.encode()
        assert _read(base, MINE) == edited.encode()
        assert _read(base, "core/x.py") == b"new"
        assert sorted(upd._json.get("kept_presets", [])) == sorted([B, NEW])
        print("  real deep_merge_directory         OK -> 2 edited kept, 2 shipped "
              "updated, code overwritten")

        # A staged update without a table (a release older than this mechanism)
        # must fall back to the stock overwrite, not freeze every preset.
        fresh_install()
        upd._json = {}
        upd.deep_merge_directory(base, merger)
        assert _read(base, B) == v2.encode()
        assert "kept_presets" not in upd._json
        print("  no hash table anywhere            OK -> stock overwrite behaviour")
    finally:
        shutil.rmtree(root)

    # ── 4. the committed table covers every tracked preset ───────────────────
    with open(os.path.join(_harness.ROOT, pg.HASHES_NAME), encoding="utf-8") as f:
        committed = json.load(f)["presets"]
    # Untracked files in a dev checkout (a preset being drafted) are not shipped and
    # need no entry, so compare against git's list rather than the directory.
    # splitlines, not split: several preset names contain spaces.
    import subprocess
    shipped = subprocess.run(
        ["git", "-c", "core.quotepath=off", "ls-files", "assets/presets"],
        cwd=_harness.ROOT, capture_output=True, text=True,
        encoding="utf-8").stdout.splitlines()
    missing = [p for p in shipped if pg.is_guarded(p) and p not in committed]
    assert not missing, f"PRESET_HASHES.json lacks {missing} -- run build_release.py --write-preset-hashes"
    print(f"  committed table                   OK -> all {len(committed)} tracked presets listed")
    print("PASS")


if __name__ == "__main__":
    run()
