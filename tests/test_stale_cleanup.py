"""core.stale_cleanup -- finding what an older version left behind.

Runs against a synthetic install tree rather than the real addon folder: the point is
the rule (manifest = truth, two exemptions, no manifest = do nothing), and the real
folder's contents change with every commit.
"""
import os
import shutil
import tempfile

import _harness


def _write(root, rel, body="x"):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    return path


def run():
    bpy, ns = _harness.setup(version=(4, 3, 0))
    sc = _harness.load_standalone("stale_cleanup", "core/stale_cleanup.py")

    root = tempfile.mkdtemp(prefix="stale_test_")
    try:
        shipped = ["__init__.py", "core/mesh_ops.py",
                   "assets/presets/bone/mhws.json"]
        leftovers = ["translations.py", "core/math_utils.py",
                     "assets/reference_skeletons/re4/ada_face.fbx",
                     "tests/run_all.py"]
        shipped.append("assets/reference_skeletons/re4/leon.rest.json")
        exempt = ["assets/presets/bone/my_own_rig.json",
                  "assets/reference_skeletons/re4/leon.fbx",      # 参考模型包
                  "modding-toolkit_updater/update.json",
                  "modding-toolkit_updater/backup/core/mesh_ops.py"]
        for rel in shipped + leftovers + exempt:
            _write(root, rel)
        _write(root, "__init__.py", 'bl_info = {"name": "t", "version": (9, 9, 9)}\n')
        _write(root, "core/__pycache__/mesh_ops.cpython-311.pyc")
        assert sc.installed_version(root) == "9.9.9"

        # ── 1. no manifest -> refuse to do anything ──────────────────────────
        assert sc.read_manifest(root) is None
        assert sc.find_stale(root) == ([], [], [], 0)
        print("  no manifest -> no-op        OK -> a source checkout is not wiped")

        # ── 1b. a manifest for another version -> refuse too ─────────────────
        # The real case: zip-installed at one version, then updated through the
        # built-in updater, which installs the source zipball (no MANIFEST.txt) and
        # never deletes. The old list lacks every module added since, and trusting
        # it would delete them -- 2.7.3 -> 2.7.6 would have lost core/twist_chain.py.
        _write(root, "core/twist_chain.py")     # added after the manifest's version
        _write(root, sc.MANIFEST_NAME,
               "# Modding-Toolkit 9.9.8 release manifest\n" + "\n".join(shipped) + "\n")
        assert sc.manifest_status(root)[1] == ("stale", "9.9.8", "9.9.9")
        assert sc.read_manifest(root) is None
        assert sc.find_stale(root) == ([], [], [], 0)
        # Headerless / unparseable is not a match either.
        _write(root, sc.MANIFEST_NAME, "\n".join(shipped) + "\n")
        assert sc.manifest_status(root)[1] == ("stale", None, "9.9.9")
        assert sc.find_stale(root) == ([], [], [], 0)
        os.remove(os.path.join(root, "core", "twist_chain.py"))
        print("  manifest of another version OK -> refused, the newer module survives")

        # ── 2. with a manifest, the rule is "anything unlisted" ──────────────
        _write(root, sc.MANIFEST_NAME,
               "# Modding-Toolkit 9.9.9 release manifest\n" + "\n".join(shipped) + "\n")
        manifest = sc.read_manifest(root)
        assert manifest == set(shipped), manifest

        stale, kept, pycache, total = sc.find_stale(root)
        assert stale == sorted(leftovers), stale
        assert total > 0
        print(f"  unlisted -> stale           OK -> {len(stale)} found, "
              f"{len(shipped)} shipped files untouched")

        # The manifest names itself nowhere; it must not delete itself either.
        assert sc.MANIFEST_NAME not in stale

        # ── 3. the two exemptions ────────────────────────────────────────────
        assert kept == ["assets/presets/bone/my_own_rig.json"], kept
        assert not any("updater" in s for s in stale), stale
        assert pycache == ["core/__pycache__"], pycache
        print("  presets kept, updater kept  OK -> user presets and the backup survive")

        # ── 4. delete does exactly what the plan said ────────────────────────
        files, dirs, errors = sc.delete(stale, pycache, root)
        assert not errors, errors
        assert files == len(leftovers), files
        assert dirs >= 1, dirs

        left = set()
        for dirpath, _d, filenames in os.walk(root):
            rel = os.path.relpath(dirpath, root).replace("\\", "/")
            rel = "" if rel == "." else rel + "/"
            left |= {rel + n for n in filenames}
        assert left == set(shipped) | set(exempt) | {sc.MANIFEST_NAME}, sorted(left)
        # Directories the deletion emptied are gone, the ones still in use are not.
        assert not os.path.isdir(os.path.join(root, "tests"))
        assert os.path.isdir(os.path.join(root, "core"))
        print(f"  delete matches the plan     OK -> {files} file(s), {dirs} dir(s), "
              "empty dirs collapsed")

        # ── 5. idempotent: a clean install reports nothing ───────────────────
        stale2, _k, pyc2, _t = sc.find_stale(root)
        assert stale2 == [] and pyc2 == [], (stale2, pyc2)
        print("  second run finds nothing    OK -> idempotent")
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    run()
    print("PASS")
