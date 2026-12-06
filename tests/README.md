# tests

Runs outside Blender, against `fake_bpy.py` — a `bpy` stand-in covering just
the parts these modules touch (node groups, nodes, links, and the 4.x node tree
interface).

```bash
python tests/run_all.py
```

Each test also runs standalone: `python tests/test_shader_pack.py`.

## What this can and cannot check

It **can** catch socket-name typos, duplicate names, wrong panel assignment,
defaults that break the shader's combiner identities, drift between a shader
spec and the exporter's slot tables, and any `wire()` that references an input
its spec never declared.

It **cannot** check that Blender accepts a `socket_type` string, a node
`bl_idname`, or the interface API — `fake_bpy` will happily accept a typo that
real Blender rejects. For that, run `scripts/verify_shader_pack.py` from
Blender's Text Editor; it builds the same group for real and instances it into
a material.

Neither covers the exporters end to end. Whether a generated `.tex` is
byte-identical to a previous run has to be checked by generating a real
material twice and comparing output.

## Conventions

- No test framework: plain `assert` and a `run()` per module, so there is
  nothing to install.
- `_harness.py` loads addon modules from their file paths into a synthetic
  `mtk.*` package tree, avoiding `__init__.py` (which registers operators and
  imports everything).
- `core.i18n` is stubbed, because the real one reads and writes a config file
  in Blender's user config dir. The real `STRINGS` table *is* loaded, so a
  missing translation key still fails a test.
- Cross-checks read the exporter's tables with `_harness.read_literal()` (an
  `ast` literal lookup) rather than keeping a second copy of the data, so a
  table edit surfaces here instead of drifting silently.
- `run_all.py` uses a subprocess per test: each installs its own `fake_bpy` and
  populates `sys.modules`, so a shared interpreter would leak state.
- Paths are relative to the repo root (`_harness.ROOT`). Companion checkouts
  (RE-Chain-Editor, RE-Mesh-Editor, ...) are looked up next to the repo, in
  `_harness.CHECKOUTS` -- the main checkout's parent, also from a linked
  worktree; set `MTK_CHECKOUTS` to point elsewhere. A test whose checkout is
  missing skips that part.
- No test reads git history. Fixed reference data lives in `tests/data/`.
- tests/ and scripts/ are tracked but `export-ignore`d (`.gitattributes`), so
  neither the release zip nor the updater's zipball carries them.
