"""core/scheme_import_plan.py: what a scheme batch import finds and leaves behind.

A fake mod on disk for two schemes ("skins") that share files, plus a third
scheme the mod does not touch.  What this pins:
- a scheme with no file in the mod contributes nothing; the others all do;
- the first of an mdf2 list that exists is the one read;
- byte-identical files across parts and skins import once (dup_of), per slot type;
- a blank mesh unticks its whole part; a part the mod lacks is disabled for
  export, a blank part is enabled and unbound, an imported one bound and enabled;
- a real file left unticked or failed leaves its export state alone;
- the main scheme is the one with the most files.
"""

import os
import shutil
import tempfile

import _harness


def _write(root, rel, data):
    p = os.path.join(root, "natives", *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    return p


def main():
    plan = _harness.load_standalone("scheme_import_plan", "core/scheme_import_plan.py")
    mb = _harness.load_standalone("mesh_blank", "core/mesh_blank.py")
    BLANK, REAL = mb.BLANK, mb.REAL

    def scheme(cid, bp):
        return {"character_id": cid, "base_path": bp, "groups": [
            {"name": "Body", "entries": [
                {"id": "body", "mesh": "body/body.mesh.1",
                 "mdf2": ["body/body.mdf2.1", "body/body_a.mdf2.1"], "chain": "body.chain.1"}]},
            {"name": "Hair", "base_path": bp + "/hair", "entries": [
                {"id": "hair", "mesh": "hair.mesh.1", "mdf2": ["hair.mdf2.1"]}]},
            {"name": "Hat", "entries": [
                {"id": "hat", "mesh": "hat/hat.mesh.1", "mdf2": ["hat/hat.mdf2.1"]}]},
        ]}

    root = tempfile.mkdtemp()
    try:
        # Skin A: real body (second mdf2 of the list only), real hair, blank hat.
        _write(root, "stm/a/body/body.mesh.1", b"BODY")
        _write(root, "stm/a/body/body_a.mdf2.1", b"MAT-A")
        _write(root, "stm/a/body.chain.1", b"CHAIN")
        _write(root, "stm/a/hair/hair.mesh.1", b"HAIR")
        _write(root, "stm/a/hat/hat.mesh.1", b"BLANKMESH")
        _write(root, "stm/a/hat/hat.mdf2.1", b"BLANKMAT")
        # Skin B: same body mesh and chain, its own material; no hair, no hat.
        _write(root, "stm/b/body/body.mesh.1", b"BODY")
        _write(root, "stm/b/body/body.mdf2.1", b"MAT-B")
        _write(root, "stm/b/body.chain.1", b"CHAIN")

        schemes = [("a.json", scheme("A", "stm/a")), ("b.json", scheme("B", "stm/b")),
                   ("c.json", scheme("C", "stm/c"))]
        seen = []

        def classify(path, md5):
            seen.append(path)
            return BLANK if open(path, "rb").read() == b"BLANKMESH" else REAL

        rows = plan.scan(root, schemes, classify=classify)
        idx = {(r.scheme, r.entry_id, r.slot): i for i, r in enumerate(rows)}
        R = lambda s, e, t: rows[idx[(s, e, t)]]

        assert {r.scheme for r in rows} == {"a.json", "b.json"}, "untouched scheme listed"
        assert len(seen) == 3, seen   # body once (dup), hair, hat

        # mdf2 list: the first that exists.
        assert R("a.json", "body", "mdf2").filepath.endswith("body_a.mdf2.1")
        # Per-group base_path.
        assert R("a.json", "hair", "mesh").present
        # Duplicates across skins, per slot type; distinct materials stay distinct.
        body_a = idx[("a.json", "body", "mesh")]
        assert R("b.json", "body", "mesh").dup_of == body_a
        assert R("b.json", "body", "chain").dup_of == idx[("a.json", "body", "chain")]
        assert R("b.json", "body", "mdf2").dup_of == -1
        # Ticks: duplicates and blanks are not imported themselves.
        assert R("a.json", "body", "mesh").enabled
        assert not R("b.json", "body", "mesh").enabled
        assert R("b.json", "body", "mdf2").enabled
        assert R("a.json", "hat", "mesh").is_blank and not R("a.json", "hat", "mesh").enabled
        assert R("a.json", "hat", "mdf2").is_blank and not R("a.json", "hat", "mdf2").enabled
        # Absent parts are rows too (they are what gets disabled).
        assert not R("b.json", "hat", "mesh").present
        assert not R("b.json", "hair", "mdf2").present

        # Import: body A (mesh+mdf2+chain) and B's mdf2 succeed; hair A fails.
        imported = {body_a: "body.mesh", idx[("a.json", "body", "mdf2")]: "body_a.mdf2",
                    idx[("a.json", "body", "chain")]: "body.chain",
                    idx[("b.json", "body", "mdf2")]: "body.mdf2"}
        bindings, enabled, any_blank = plan.export_state(rows, imported)
        assert any_blank
        assert bindings[("A", "body", "mesh")] == "body.mesh"
        assert bindings[("B", "body", "mesh")] == "body.mesh"       # shared import
        assert bindings[("B", "body", "chain")] == "body.chain"
        assert bindings[("B", "body", "mdf2")] == "body.mdf2"
        assert enabled[("B", "body", "mesh")] is True
        # Blank: enabled, unbound.
        assert bindings[("A", "hat", "mesh")] == "" and enabled[("A", "hat", "mesh")] is True
        assert enabled[("A", "hat", "mdf2")] is True
        # Absent: disabled, binding untouched.
        assert enabled[("B", "hat", "mesh")] is False and ("B", "hat", "mesh") not in bindings
        assert enabled[("B", "hair", "mesh")] is False
        assert enabled[("A", "body", "mdf2")] is True
        # Failed / unticked real file: no state either way.
        assert ("A", "hair", "mesh") not in enabled and ("A", "hair", "mesh") not in bindings

        # A blank the user ticked and imported is bound like any import.
        hat = idx[("a.json", "hat", "mesh")]
        b2, e2, _ = plan.export_state(rows, {hat: "hat.mesh"})
        assert b2[("A", "hat", "mesh")] == "hat.mesh" and e2[("A", "hat", "mesh")] is True

        # A blank part never owns a duplicate: skin C ships the blank hat's
        # material on a real part, which must import itself.
        _write(root, "stm/c/hat/hat.mesh.1", b"REALHAT")
        _write(root, "stm/c/hat/hat.mdf2.1", b"BLANKMAT")
        rows3 = plan.scan(root, schemes, classify=classify)
        i3 = {(r.scheme, r.entry_id, r.slot): i for i, r in enumerate(rows3)}
        c_mat = rows3[i3[("c.json", "hat", "mdf2")]]
        assert c_mat.dup_of == -1 and c_mat.enabled, (c_mat.dup_of, c_mat.enabled)
        os.remove(os.path.join(root, "natives", "stm", "c", "hat", "hat.mesh.1"))
        os.remove(os.path.join(root, "natives", "stm", "c", "hat", "hat.mdf2.1"))

        assert plan.main_scheme(rows) == "a.json"
        assert plan.main_scheme([]) == ""
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("test_scheme_import_plan: OK")


if __name__ == "__main__":
    main()
