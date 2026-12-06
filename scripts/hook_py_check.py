"""PostToolUse hook: syntax-check the edited .py, then run the test suite.

Wired up in .claude/settings.json on Edit|Write|MultiEdit. Reads the hook
payload as JSON on stdin, and exits 2 (blocking, stderr fed back to Claude) if
the edit broke either check.

Why a script instead of an inline command: `jq` is not installed on this
machine, and the logic has real branches (non-Python edits, files outside the
repo, deleted files). Python is guaranteed present — it's what the project is.

Two checks, cheapest first:

  1. `compile()` the edited file. ~125 ms. Uses compile() rather than
     py_compile so no __pycache__ is written as a side effect of a lint.
  2. `python tests/run_all.py`. ~870 ms for all 9 tests, which is fast enough
     to afford on every Python edit rather than deferring to a Stop hook.

Escape hatch, for when a deliberately-red intermediate state is expected:

    MTK_SKIP_PY_HOOK=1        (env var)
    .claude/.skip-py-hook     (sentinel file)

Manual run:

    echo '{"tool_input":{"file_path":"core/i18n.py"}}' | python scripts/hook_py_check.py
"""

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TEST_TIMEOUT = 180  # generous: the suite runs in ~0.9s


def _edited_path(payload):
    """The file this tool call touched, or None if it wasn't a file edit."""
    for src in (payload.get("tool_input") or {}, payload.get("tool_response") or {}):
        if not isinstance(src, dict):
            continue
        for key in ("file_path", "filePath"):
            val = src.get(key)
            if isinstance(val, str) and val:
                return val
    return None


def _relevant(path):
    """True if `path` is a .py file inside this repo that still exists.

    Anything else -- a .json asset, a file in another checkout, a path the edit
    subsequently removed -- is not this hook's business.
    """
    if not path.endswith(".py"):
        return False
    try:
        real = os.path.realpath(path)
        if os.path.commonpath([real, os.path.realpath(ROOT)]) != os.path.realpath(ROOT):
            return False
    except ValueError:      # different drives on Windows
        return False
    return os.path.isfile(real)


def _syntax_error(path):
    """Return a formatted SyntaxError for `path`, or None if it compiles."""
    try:
        with open(path, "rb") as f:
            src = f.read()
        compile(src, path, "exec")
    except SyntaxError as e:
        where = f"{os.path.relpath(e.filename or path, ROOT)}:{e.lineno}"
        detail = f"    {e.text.rstrip()}" if e.text else ""
        return f"{where}: {e.msg}\n{detail}".rstrip()
    except (OSError, ValueError) as e:
        return f"{os.path.relpath(path, ROOT)}: could not read/compile ({e})"
    return None


def _tests_failed():
    """Return run_all.py's tail output if it failed, else None."""
    try:
        r = subprocess.run(
            [sys.executable, os.path.join(ROOT, "tests", "run_all.py")],
            cwd=ROOT, capture_output=True, timeout=TEST_TIMEOUT,
            # The suite prints Chinese i18n strings and '->' arrows as UTF-8.
            # text=True alone would decode with the locale codec (gbk here) and
            # blow up in subprocess's reader thread, losing the failure report.
            encoding="utf-8", errors="replace",
            env=dict(os.environ, PYTHONIOENCODING="utf-8"),
        )
    except subprocess.TimeoutExpired:
        return f"tests/run_all.py exceeded {TEST_TIMEOUT}s and was killed"
    except OSError as e:
        return f"could not run tests/run_all.py ({e})"
    if r.returncode == 0:
        return None
    out = (r.stdout or "") + (r.stderr or "")
    # The runner's own summary line names the failures; fall back to a tail.
    for line in out.splitlines():
        if line.startswith("FAILED:"):
            return line
    return "\n".join(out.splitlines()[-15:]) or "run_all.py exited non-zero"


def main():
    if os.environ.get("MTK_SKIP_PY_HOOK") == "1":
        return 0
    if os.path.exists(os.path.join(ROOT, ".claude", ".skip-py-hook")):
        return 0

    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return 0                      # not a payload we understand; stay silent

    path = _edited_path(payload)
    if not path or not _relevant(path):
        return 0

    rel = os.path.relpath(os.path.realpath(path), ROOT).replace("\\", "/")

    err = _syntax_error(path)
    if err:
        print(f"SyntaxError introduced in {rel}:\n{err}\n\n"
              "Fix this before continuing -- nothing else will import.",
              file=sys.stderr)
        return 2

    failed = _tests_failed()
    if failed:
        print(f"{rel} compiles, but tests/run_all.py is now red:\n  {failed}\n\n"
              "If this is a deliberate intermediate state in a multi-file change, "
              "say so and keep going. Otherwise fix it before moving on. "
              "Reproduce with: python tests/run_all.py",
              file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
