"""core/liltoon/vendor holds REE-lilToon's converter unchanged.

VENDOR.json records each file's sha256 (of the text with LF line ends) at the
upstream commit scripts/sync_liltoon.py copied. A mismatch means a vendored file
was edited here: make the change upstream and sync instead.
"""

import hashlib
import json
import os

import _harness


def run():
    vendor = os.path.join(_harness.ROOT, "core", "liltoon", "vendor")
    with open(os.path.join(vendor, "VENDOR.json"), encoding="utf-8") as f:
        meta = json.load(f)
    assert meta["files"], "VENDOR.json lists no files"
    for name, digest in meta["files"].items():
        with open(os.path.join(vendor, name), "rb") as f:
            got = hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
        assert got == digest, f"{name} differs from upstream {meta['commit'][:10]}: edit REE-lilToon and run scripts/sync_liltoon.py"
    extra = sorted(f for f in os.listdir(vendor) if f.endswith(".py") and f != "__init__.py" and f not in meta["files"])
    assert not extra, f"vendored files missing from VENDOR.json: {extra}"
    print(f"  vendor                          OK -> {len(meta['files'])} files match {meta['commit'][:10]}")


if __name__ == "__main__":
    run()
