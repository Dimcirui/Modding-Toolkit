"""Copy the lilToon converter modules from a REE-lilToon checkout into core/liltoon/vendor/.

    python scripts/sync_liltoon.py <REE-lilToon checkout>

The files are copied byte for byte; core/liltoon/vendor/VENDOR.json records the
upstream commit and each file's sha256, and tests/test_liltoon_vendor.py fails
when a vendored file no longer matches it (an edit made here instead of upstream).
Change the converter in REE-lilToon, commit there, then run this.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR = os.path.join(ROOT, "core", "liltoon", "vendor")
FILES = ("lil_mdf_params.py", "lil_base_textures.py", "unity_mat_merge.py", "lil_sources.py")
SUBDIR = os.path.join("lilToon", "converter")


def sha256(path):
    """Of the text with LF line ends, so a checkout that converts line ends still matches."""
    with open(path, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    repo = os.path.abspath(sys.argv[1])
    src = os.path.join(repo, SUBDIR)
    dirty = subprocess.run(["git", "-C", repo, "status", "--porcelain", "--", *(os.path.join(SUBDIR, f) for f in FILES)],
                           capture_output=True, text=True, check=True).stdout.strip()
    if dirty:
        raise SystemExit("commit the converter changes in REE-lilToon first:\n" + dirty)
    commit = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True,
                            check=True).stdout.strip()
    os.makedirs(VENDOR, exist_ok=True)
    files = {}
    for f in FILES:
        shutil.copyfile(os.path.join(src, f), os.path.join(VENDOR, f))
        files[f] = sha256(os.path.join(VENDOR, f))
    with open(os.path.join(VENDOR, "VENDOR.json"), "w", encoding="utf-8", newline="\n") as fp:
        json.dump({"upstream": "REE-lilToon/" + SUBDIR.replace(os.sep, "/"), "commit": commit, "files": files},
                  fp, indent=1)
        fp.write("\n")
    print("vendored", len(files), "files from", commit[:10])


if __name__ == "__main__":
    main()
