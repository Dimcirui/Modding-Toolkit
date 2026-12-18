"""Quick make's partial export: core/export_filter decides which files a batch
export writes.  Outside a filter everything goes; inside, only the ticked units,
with the files that follow the mesh (skeleton, gpuc blank) going with it."""

import _harness


def run():
    _harness.setup(version=(4, 3, 0))
    ef = _harness.load_standalone("export_filter", "core/export_filter.py")

    assert ef.file_type("C:/m/natives/STM/cha000_00.mesh.221108797") == "mesh"
    assert ef.file_type("ch03_003_0002.chain2.14") == "chain2"
    assert ef.file_type("cha000.skeleton.5") == "skeleton"
    assert ef.file_type("noext") == ""
    assert ef.allowed("mesh") and ef.allowed("x/a.clsp.3")
    print("  no filter: everything goes        OK")

    with ef.only(["chain"]):
        assert ef.allowed("chain") and ef.allowed("chain2")
        assert ef.allowed("D:/mod/cha000_00.chain.53")
        assert not ef.allowed("mesh") and not ef.allowed("a.mdf2.32")
        assert not ef.allowed("skeleton") and not ef.allowed("gpuc")
        assert not ef.units_allowed("mesh") and ef.units_allowed("chain")
        with ef.only(None):
            assert ef.allowed("mesh")
        assert not ef.allowed("mesh"), "the outer filter comes back"
    assert ef.allowed("mesh"), "leaving the block lifts the filter"
    print("  chain only: mesh/mdf2/skeleton kept OK")

    with ef.only(["mesh", "mdf2"]):
        assert ef.allowed("skeleton") and ef.allowed("fbxskel") and ef.allowed("gpuc")
        assert ef.allowed("mdf2") and not ef.allowed("clsp") and not ef.allowed("chain2")
    print("  mesh brings its skeleton and gpuc   OK")

    try:
        with ef.only(["clsp"]):
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    assert ef.allowed("mesh"), "an error inside still lifts the filter"
    print("export filter: OK")


if __name__ == "__main__":
    run()
