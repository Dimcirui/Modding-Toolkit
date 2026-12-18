"""Limit a batch export to some file types, leaving every other file as it is.

Quick make's Export re-exports only what changed (say, the chains after a
physics tweak): the batch exporters ask :func:`allowed` before writing or
blanking a file, and a type outside the set is neither exported nor blanked.

The unit is what quick make shows: mesh, mdf2, chain (chain / chain2) and
clsp.  The files that follow the mesh go with it -- the skeleton files, the
blank gpuc a replaced mesh needs, a jcns, a sfur.
"""

from contextlib import contextmanager

#: quick-make unit -> the file types it stands for
UNITS = {
    "mesh": frozenset({"mesh", "skeleton", "fbxskel", "gpuc", "sfur", "jcns"}),
    "mdf2": frozenset({"mdf2"}),
    "chain": frozenset({"chain", "chain2"}),
    "clsp": frozenset({"clsp"}),
}

_only = None    # frozenset of file types, or None = everything


def file_type(path):
    """``cha000_00.mesh.221108797`` -> ``mesh``; ``""`` when there is no type."""
    import os
    parts = os.path.basename(path).split(".")
    return parts[1].lower() if len(parts) > 1 else ""


def allowed(kind):
    """Whether a file of *kind* (a type, or a path to read the type from) is
    exported in the current run."""
    if _only is None:
        return True
    kind = kind.lower()
    if "." in kind or "/" in kind or "\\" in kind:
        kind = file_type(kind)
    return kind in _only


def units_allowed(unit):
    return _only is None or bool(UNITS.get(unit, frozenset()) & _only)


@contextmanager
def only(units):
    """Within the block, export only the files of these quick-make *units*.
    ``None`` lifts the limit."""
    global _only
    prev = _only
    _only = None if units is None else frozenset().union(*(UNITS[u] for u in units))
    try:
        yield
    finally:
        _only = prev


#: Files that failed in the last batch export (None before any).  The exporters
#: report failures and still finish; a caller that runs them unattended (quick
#: make's Make Mod) reads this to know the mod is incomplete.
last_failures = None


def note_failures(n):
    global last_failures
    last_failures = n
