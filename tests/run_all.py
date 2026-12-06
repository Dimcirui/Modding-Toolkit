"""Run every tests/test_*.py in a fresh subprocess.

Separate processes because each test installs its own fake_bpy and loads addon
modules into sys.modules; sharing an interpreter would leak state between them.

    python tests/run_all.py
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    names = sorted(f for f in os.listdir(HERE)
                   if f.startswith("test_") and f.endswith(".py"))
    if not names:
        print("no tests found")
        return 1

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    failed = []
    for name in names:
        # flush before handing stdout to the child, or headers land out of order
        print(f"\n=== {name} " + "=" * (56 - len(name)), flush=True)
        r = subprocess.run([sys.executable, os.path.join(HERE, name)],
                           cwd=HERE, env=env)
        if r.returncode != 0:
            failed.append(name)

    print("\n" + "=" * 62)
    if failed:
        print(f"FAILED: {', '.join(failed)}  ({len(names) - len(failed)}/{len(names)} passed)")
        return 1
    print(f"ALL PASS  ({len(names)}/{len(names)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
