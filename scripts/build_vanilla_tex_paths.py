"""
Dev-only maintenance script (not shipped with the addon: scripts/ is export-ignored).

Rebuilds assets/<game>/vanilla_tex_paths.txt from a community-maintained STM pak
file list (ree-pak-tools' *_STM_Release_MOD.list / REasy's *_STM.list format --
same "natives/stm/<path>.<ext>.<version>" line shape either way). Rerun this
manually whenever the source list gets updated for a new game patch.

Covers every .tex in the pak, not just Art/ -- vanilla textures also live
under systems/, MasterMaterial/, RE_ENGINE_LIBRARY/, GUI/, GameDesign/, etc.
(confirmed against the real list: e.g. systems/rendering/NullBlack.tex and
MasterMaterial/Textures/MP_noise_MSK4.tex, both already referenced as vanilla
null textures in core/mdf_tex_processor_base.py's BASE_NULL_TEX_BY_TYPE).
Restricting the scan to Art/ only would have misclassified those as custom.

Usage:
    python scripts/build_vanilla_tex_paths.py "E:/path/to/MHWs_STM_Release_MOD.list" mhws
    python scripts/build_vanilla_tex_paths.py "E:/path/to/RE4_STM.list" re4
    python scripts/build_vanilla_tex_paths.py "E:/path/to/RE9_STM.list" re9

The game argument is the assets/<game>/ subfolder name; defaults to mhws for
back-compat with the original single-game call.
"""
import os
import re
import sys

_LINE_RE = re.compile(r'^natives/STM/(?:streaming/)?(.*\.tex)\.\d+$', re.IGNORECASE)


def normalize_line(line):
    m = _LINE_RE.match(line.strip())
    if not m:
        return None
    return m.group(1).replace('\\', '/').lower()


def build(list_path, out_path):
    paths = set()
    with open(list_path, encoding='utf-8', errors='ignore') as f:
        for line in f:
            norm = normalize_line(line)
            if norm:
                paths.add(norm)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'w', encoding='utf-8', newline='\n') as f:
        for p in sorted(paths):
            f.write(p + '\n')

    print(f"Wrote {len(paths)} normalized vanilla .tex paths to {out_path}")


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    list_path = sys.argv[1]
    game = sys.argv[2] if len(sys.argv) > 2 else 'mhws'
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_path = os.path.join(repo_root, 'assets', game, 'vanilla_tex_paths.txt')
    build(list_path, out_path)
