"""core.mhws_batch_port -- the MHWS end of the MHWS -> MHRS batch port.

The orchestration itself needs a live session (it drives three operators), but the
decisions it makes *before* driving anything are plain data, and they are the ones
that go wrong quietly:

* **the variant rule**, which decides whose body gets ported. Pick the wrong letter
  and the run silently ports the male set into the female slot -- both are real
  armour, both export cleanly, and only the game shows it.
* **the part mapping**, where MHWS numbers and MHRS names. An off-by-one here puts
  the waist geometry in the leg file.
* **the output names**, which are how every step's result is found. They are built
  in three other modules and restated here, so they are checked against those
  modules' own source rather than against a remembered string.
"""

import json
import os

import _harness

bpy, ns = _harness.setup()
mb = _harness.load("mtk.core.mhws_batch_port", "core/mhws_batch_port.py", "mtk.core")

SCHEME = os.path.join(_harness.ROOT, "assets", "mhws", "armor_sets",
                      "mhws_armor_sets.json")


def run():
    _part_checks()
    _variant_checks()
    _ported_name_checks()
    _plan_checks()


def _part_checks():
    # MHWS' five ids, MHRS' five names, one total mapping -- no id may be missing
    # and no MHRS part may be claimed twice.
    assert set(mb.PART_MAP) == {"1", "2", "3", "4", "5"}, mb.PART_MAP
    assert sorted(mb.PART_MAP.values()) == ["arm", "body", "helm", "leg", "wst"]
    assert len(set(mb.PART_MAP.values())) == 5

    # Every id the shipped scheme actually uses must be mapped, or that part of a
    # real set would have nowhere to go.
    scheme = json.load(open(SCHEME, encoding="utf-8"))
    used = {p for s in scheme["armor_sets"]
            for p in s.get("parts_file_types", {})}
    assert used <= set(mb.PART_MAP), sorted(used - set(mb.PART_MAP))

    # Body first: it is the physics donor and the preferred shadow-alignment rig,
    # so everything that may ask for it must run after it.
    assert set(mb.PART_ORDER) == set(mb.PART_MAP)
    assert mb.PART_MAP[mb.PART_ORDER[0]] == "body", mb.PART_ORDER
    print(f"  part mapping                OK -> 5 ids, body first, {len(used)} used in scheme")

    assert mb.skip_reason(True, True) is None
    assert mb.skip_reason(False, True) == mb.SKIP_NO_MESH
    assert mb.skip_reason(True, False) == mb.SKIP_NO_MDF2


def _variant_checks():
    """The measured rule: first letter = body, second = armour style."""
    scheme = json.load(open(SCHEME, encoding="utf-8"))
    n = 0
    for armor_set in scheme["armor_sets"]:
        for variant, data in armor_set.get("variants", {}).items():
            n += 1
            # m* is always ch02 and f* always ch03 -- this is what
            # variant_gender() reads, so if it ever stops holding, the default
            # pick starts sending bodies to the wrong gender's slot.
            expect = "ch02" if variant[0] == "m" else "ch03"
            assert data["armor_id"].startswith(expect), (variant, data["armor_id"])
            assert mb.variant_gender(variant) == variant[0]
            # second letter is the style, m -> ...0, f -> ...1
            assert data["armor_id"].endswith("0" if variant[1] == "m" else "1")
    print(f"  variant rule                OK -> {n} variants, body/style letters hold")

    four = {"variants": {v: {} for v in ("mm", "mf", "fm", "ff")}}
    # Matching style first: ff is the female-styled armour on the female body.
    assert mb.variants_for(four, "f") == ["ff", "fm"]
    assert mb.variants_for(four, "m") == ["mm", "mf"]
    assert mb.default_variant(four, "f") == "ff"

    # The 35 shipped sets that only have the ...0 style must still offer a female
    # entry, or those sets could never be ported for her at all.
    two = {"variants": {"mm": {}, "fm": {}}}
    assert mb.variants_for(two, "f") == ["fm"], mb.variants_for(two, "f")
    assert mb.default_variant(two, "f") == "fm"
    assert mb.default_variant(two, "m") == "mm"

    # A body the set does not have is None, not a wrong-gender fallback.
    assert mb.default_variant({"variants": {"mm": {}}}, "f") is None
    assert mb.default_variant({"variants": {}}, "m") is None
    print("  variant selection           OK -> style preferred, no cross-gender fallback")

    # The scheme must actually contain both shapes this branches on.
    shapes = {tuple(sorted(s.get("variants", {}))) for s in scheme["armor_sets"]}
    assert ("ff", "fm", "mf", "mm") in shapes and ("fm", "mm") in shapes, shapes


def _ported_name_checks():
    """The names must match what the three ports actually produce.

    Checked against those modules' own source, not against a string typed here:
    a rename there would otherwise leave this flow looking for a collection that
    no longer exists, and the only symptom is every part reporting "produced
    nothing".
    """
    assert mb._ported_name("ch02_001_0001.mesh", ".mesh") == "ch02_001_0001_MHRS.mesh"
    assert mb._ported_name("x.mdf2", ".mdf2") == "x_MHRS.mdf2"
    # No extension to strip: the suffix still goes on the end, never inside.
    assert mb._ported_name("plain", ".mesh") == "plain_MHRS.mesh"

    def source(rel):
        return open(os.path.join(_harness.ROOT, rel), encoding="utf-8").read()

    # mesh_port_ops.duplicate_mesh_collection and mdf_port_ops._new_port_collection
    # both build "<stem>_<suffix><ext>"; find their format strings and confirm.
    mesh_src = source("core/mesh_port_ops.py")
    mdf_src = source("core/mdf_port_ops.py")
    assert 'f"{stem}_{suffix}.mesh"' in mesh_src, "mesh port renamed its output"
    assert 'f"{stem}_{suffix}.mdf2"' in mdf_src, "mdf port renamed its output"

    # The chain port's own helper is public, so that one is called rather than
    # restated -- and its extension comes from the *target*, which is the whole
    # reason a .chain2 becomes a .chain here.
    cc = _harness.load("mtk.core.chain_convert", "core/chain_convert.py", "mtk.core")
    got = cc.ported_chain_collection_name("ch02_001_0001.chain2", mb.TARGET_GAME)
    assert got == "ch02_001_0001_MHRS.chain", got
    print("  ported names                OK -> agree with all three ports' own rules")


def _plan_checks():
    """What the dialog will show, given what the scan found.

    ``scan`` itself is not reachable here -- it reads its path rules out of
    ``games/mhws/batch_export``, which pulls in ``mathutils`` through the games
    package, the same boundary ``_harness.load_shader_defs`` documents. So this
    starts from a scan result rather than producing one; the scan is verified live.
    """
    entry = {
        "armor_id": "pl001",
        "variants": {"ff": {"armor_id": "ch03_001_001", "parts": {
            "2": {"mesh": "/x/body.mesh", "mdf2": "/x/body.mdf2",
                  "chain2": "/x/body.chain2"},
            "4": {"mesh": "/x/leg.mesh"},                 # no mdf2 -> skipped
            "5": {"mesh": "/x/wst.mesh", "mdf2": "/x/wst.mdf2"},
        }}},
    }
    planned = mb.plan_parts(entry, "ff")

    # PART_ORDER, not the order the scan happened to produce: body has to run
    # first because the others may inherit its physics.
    assert [p["part"] for p in planned] == ["2", "5", "4"], planned
    assert [p["mhrs_part"] for p in planned] == ["body", "wst", "leg"]

    # An incomplete part is planned as a skip, not dropped -- the dialog is
    # supposed to show that it was found and passed over.
    by_part = {p["part"]: p for p in planned}
    assert by_part["2"]["skip"] is None
    assert by_part["5"]["skip"] is None
    assert by_part["4"]["skip"] == mb.SKIP_NO_MDF2, by_part["4"]

    # A variant the set does not have plans nothing, rather than raising.
    assert mb.plan_parts(entry, "mm") == []
    print("  plan_parts                  OK -> PART_ORDER kept, incomplete parts skipped")


if __name__ == "__main__":
    run()
    print("PASS")
