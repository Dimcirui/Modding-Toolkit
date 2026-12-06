"""DMC5 scheme batch export -- the shared exporter in core/scheme_batch_export.py,
configured for DMC5.

Schemes live in assets/export_schemes/dmc5/ (NLboom0258's, from PR #29).  What DMC5
does differently, all spec fields:

- parts carry .chain (v21) instead of chain2 / clsp, and body and head each ship
  their own fbxskel, written from the rest pose of the armature bound to that part;
- every blank is that part's own file (``blank_files/dmc5/`` mirrors natives/x64),
  so a part without one is skipped rather than given a generic blank;
- weapon groups ship unticked, so an untouched weapon keeps the vanilla one;
- no simplified mode.

Operator ids and scene keys are the ones DMC5's own exporter used (``dmc5.*``,
``dmc5ex_`` / ``dmc5en_``), so bindings saved in existing .blend files read back.

Auto-fix offers the portable items and is off by default: DMC5's exporter never
changed meshes on export (its face-triangulation toggle had no switch in the
dialog), and nobody here can check DMC5 in game.
"""

from .profile import PROFILE
from ...core.scheme_batch_export import SchemeExportSpec, SchemeExporter

SPEC = SchemeExportSpec(
    code="DMC5", op_prefix="dmc5", key_prefix="dmc5", title="DMC5 Batch Exporter",
    scheme_dir="dmc5", blank_dir="dmc5",
    natives_root_key=PROFILE.natives.root_key,
    scheme_setting="dmc5_export_scheme", blank_setting="dmc5_use_blank_export",
    # Only read for a scheme-level fbxskel; DMC5's are per part.
    fbxskel_base="x64/character/player",
    check_game="DMC5", autofix_game="DMC5",
    slots=("mesh", "mdf2", "chain"),
    blank_layout="mirror", platform_segment=PROFILE.natives.platform, no_blank_types=(),
    entry_toggles=True, wrap_notes=True, has_simplified=False, fbxskel_rest_pose=True,
    op_ids={"clear_normal_binding": "dmc5.clear_entry_binding"},
)
EXPORTER = SchemeExporter(SPEC)

get_schemes_callback = EXPORTER.schemes_callback
