"""Scheme batch-export collection pickers: the parameterised operator's contract.

`re4.pick_binding` and the shared `<game>.pick_binding` (RE9 / ONI, from
core/scheme_batch_export.py) replaced nine and fifteen near-identical per-slot
operator classes. What used to be encoded in the class you picked -- which
binding setter to call, and which collection suffix to offer -- now arrives as
two operator properties, so the failure modes moved from "does not compile" to
"silently does the wrong thing":

  * a call site that sets `slot` but forgets `scope` writes an ENTRY binding
    (the default) where a GROUP one was meant
  * a typo'd `slot` reaches _get_filtered_collections(), which has no entry for
    it, returns the "No matching collections" placeholder, and the picker simply
    looks empty

Neither raises. Both are cheap to check statically, so they are checked here.
"""

import ast
import re
import os

import _harness

#: (label, source file, how a call site names the operator)
SOURCES = (
    ("re4", os.path.join("games", "re4", "batch_export_ui.py"), r'"re4\.pick_binding"'),
    ("scheme", os.path.join("core", "scheme_batch_export.py"), r'OPS\.pick_binding'),
)

#: Scopes the operator's execute() dispatches on. Anything else reports an error
#: at runtime rather than falling through, but a call site should never produce
#: one in the first place.
SCOPES = {"ENTRY", "GROUP", "EMPTY"}


def _source(rel):
    return open(os.path.join(_harness.ROOT, rel), encoding="utf-8").read()


def _known_slots(src, label):
    """Suffixes _get_filtered_collections() actually recognises.

    Read out of its own literal dicts rather than duplicated here, so adding a
    slot upstream cannot leave this test asserting a stale set.
    """
    fn = re.search(r"def _get_filtered_collections\(.*?\n(?=\n?\S)", src, re.S)
    assert fn, f"{label}: _get_filtered_collections not found"
    body = fn.group(0)
    slots = set()
    for m in re.finditer(r"\{[^{}]*\}", body):
        try:
            d = ast.literal_eval(m.group(0))
        except (ValueError, SyntaxError):
            continue
        if isinstance(d, dict):
            slots |= {k for k in d if isinstance(k, str)}
    assert slots, f"{label}: could not read any slot names out of the type maps"
    return slots


def _call_sites(src, op_pattern):
    """[(line, var, {'scope':..., 'slot':...})] for every pick_binding call.
    A slot assigned from a variable is recorded as ``'<var>'``."""
    lines = src.splitlines()
    out = []
    for i, line in enumerate(lines):
        m = re.search(rf'(\w+)\s*=\s*\w+\.operator\(\s*{op_pattern}', line)
        if not m:
            continue
        var = m.group(1)
        props = {}
        for follow in lines[i + 1:i + 8]:
            if ".operator(" in follow or not follow.strip():
                break
            for pm in re.finditer(rf'{re.escape(var)}\.(\w+)\s*=\s*"([^"]*)"', follow):
                props[pm.group(1)] = pm.group(2)
            for pm in re.finditer(rf'{re.escape(var)}\.(slot)\s*=\s*([A-Za-z_]\w*)\s*$', follow):
                props[pm.group(1)] = "<var>"
        out.append((i + 1, var, props))
    return out


def _table_slots(src):
    """Slot names the shared module feeds its pickers from a literal table:
    ``slot_row("mesh", ...)`` calls and the ``("mesh", "MESH", ...)`` tuples."""
    found = set(re.findall(r'slot_row\("(\w+)"', src))
    found |= set(re.findall(r'\(\s*"(\w+)",\s*(?:"[^"]*"|f"[^"]*"),\s*\'[A-Z_]+\'\)', src))
    # The optional editors' slots ("jcns", "jcns:_hj", "gpuc") come from
    # core/optional_editors.entry_slots; the picker filters on their file type.
    if "optional_editors.entry_slots(" in src:
        editors = _source(os.path.join("core", "optional_editors.py"))
        table = re.search(r"^EDITORS = \{(.*?)^\}", editors, re.S | re.M)
        assert table, "core/optional_editors.py: EDITORS not found"
        found |= set(re.findall(r'^\s*"(\w+)":', table.group(1), re.M))
    return found


def run():
    total = 0
    for label, rel, op_pattern in SOURCES:
        src = _source(rel)
        known = _known_slots(src, label)
        sites = _call_sites(src, op_pattern)
        assert sites, f"{label}: no pick_binding call sites found"

        for lineno, var, props in sites:
            where = f"{rel}:{lineno}"
            assert "scope" in props, \
                f"{where}: {var}.scope never set -- silently defaults to ENTRY"
            assert "slot" in props, \
                f"{where}: {var}.slot never set -- the picker would list nothing"
            assert props["scope"] in SCOPES, \
                f"{where}: scope {props['scope']!r} is not one of {sorted(SCOPES)}"
            if props["slot"] != "<var>":
                assert props["slot"] in known, \
                    f"{where}: slot {props['slot']!r} is not recognised by " \
                    f"_get_filtered_collections ({sorted(known)})"
        if any(p.get("slot") == "<var>" for _l, _v, p in sites):
            table = _table_slots(src)
            assert table, f"{label}: slots come from a variable but no slot table was found"
            assert table <= known, \
                f"{label}: slot table has {sorted(table - known)} that " \
                f"_get_filtered_collections does not recognise"
        total += len(sites)
        print(f"  {label}: {len(sites)} call site(s)   OK -> scopes "
              f"{sorted({p['scope'] for _l, _v, p in sites})}")

    # The per-slot classes must be gone, or both paths exist and drift.
    for label, rel, _p in SOURCES:
        src = _source(rel)
        stale = re.findall(r'bl_idname\s*=\s*"\w+\.(pick_(?:sg|se)_\w+|pick_\w+_collection)"', src)
        assert not stale, f"{label}: per-slot picker(s) still defined: {stale}"
    print(f"  per-slot classes removed    OK -> {total} sites on one operator each")

    # pick_armature is deliberately NOT folded in: its items come from
    # _get_armatures(), and it writes a fixed "_fbxskel" entry id.
    assert 'bl_idname = "re4.pick_armature"' in _source(SOURCES[0][1])
    assert "bl_idname = OPS.pick_armature" in _source(SOURCES[1][1])
    print("  pick_armature still separate OK -> different items source")


if __name__ == "__main__":
    run()
    print("PASS")
