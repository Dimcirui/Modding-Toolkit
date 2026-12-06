"""Snapshot the untracked dev environment to a location outside the repo.

CLAUDE.md, .claude/, docs/ and scripts/oneoff/ are gitignored, so a
`git clean -xdf` or a manual tidy-up of the working directory takes them with it
and git cannot bring them back. tests/ and scripts/ are tracked (and kept out of
release zips by .gitattributes) but are captured too, so a snapshot also holds
whatever was not committed yet.

So: a plain zip, outside the repo, newest N kept.

    python scripts/backup_devenv.py              # write a snapshot
    python scripts/backup_devenv.py --list       # show what is stored
    python scripts/backup_devenv.py --dest D:/x  # somewhere else

Not a substitute for version control -- there is no history *within* a
snapshot. It only answers "the working directory got wiped, put it back".
"""

import argparse
import os
import sys
import zipfile
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_DEST = os.path.join(
    os.path.expanduser("~"), ".dev-env-backups", os.path.basename(ROOT))

KEEP = 10

#: Paths to capture, relative to the repo root. Missing ones are skipped.
INCLUDE = ["CLAUDE.md", ".claude", "tests", "scripts", "docs"]

#: Skipped anywhere in the tree. `.claude/worktrees` holds throwaway agent
#: worktrees -- whole snapshots of the addon, sometimes thousands of files and
#: often stale enough to be actively misleading. `settings.local.json` is
#: machine-local approval state, not configuration worth restoring.
EXCLUDE_DIRS = {"__pycache__", "worktrees", ".pytest_cache", ".ruff_cache"}
EXCLUDE_NAMES = {"settings.local.json"}
EXCLUDE_SUFFIXES = (".pyc", ".pyo")


def _walk():
    """Yield (absolute path, archive name) for every file to store."""
    for rel in INCLUDE:
        abs_path = os.path.join(ROOT, rel)
        if os.path.isfile(abs_path):
            yield abs_path, rel
            continue
        if not os.path.isdir(abs_path):
            continue
        for dirpath, dirnames, filenames in os.walk(abs_path):
            dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
            for fn in filenames:
                if fn in EXCLUDE_NAMES or fn.endswith(EXCLUDE_SUFFIXES):
                    continue
                full = os.path.join(dirpath, fn)
                yield full, os.path.relpath(full, ROOT).replace("\\", "/")


def _snapshots(dest):
    if not os.path.isdir(dest):
        return []
    names = [f for f in os.listdir(dest)
             if f.startswith("devenv-") and f.endswith(".zip")]
    return sorted(names, reverse=True)


def do_list(dest):
    snaps = _snapshots(dest)
    if not snaps:
        print(f"no snapshots in {dest}")
        return 0
    print(f"{len(snaps)} snapshot(s) in {dest}:")
    for name in snaps:
        path = os.path.join(dest, name)
        size = os.path.getsize(path) / 1024.0
        with zipfile.ZipFile(path) as z:
            n = len(z.namelist())
        print(f"  {name}  {size:8.0f} KB  {n} files")
    return 0


def do_backup(dest):
    os.makedirs(dest, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = os.path.join(dest, f"devenv-{stamp}.zip")

    files = list(_walk())
    if not files:
        print("nothing to back up -- is this the right repo root?", file=sys.stderr)
        return 1

    # Write to a temp name and rename, so an interrupted run cannot leave a
    # truncated zip looking like a good snapshot.
    tmp = out + ".part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for full, arc in files:
            z.write(full, arc)
    os.replace(tmp, out)

    per_top = {}
    for _full, arc in files:
        per_top[arc.split("/")[0]] = per_top.get(arc.split("/")[0], 0) + 1
    size = os.path.getsize(out) / 1024.0
    print(f"wrote {out}  ({size:.0f} KB, {len(files)} files)")
    for top in sorted(per_top):
        print(f"    {top:12} {per_top[top]:5d}")

    stale = _snapshots(dest)[KEEP:]
    for name in stale:
        os.remove(os.path.join(dest, name))
    if stale:
        print(f"pruned {len(stale)} old snapshot(s), keeping newest {KEEP}")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dest", default=DEFAULT_DEST,
                    help=f"where snapshots live (default: {DEFAULT_DEST})")
    ap.add_argument("--list", action="store_true",
                    help="list existing snapshots and exit")
    args = ap.parse_args()
    return do_list(args.dest) if args.list else do_backup(args.dest)


if __name__ == "__main__":
    sys.exit(main())
