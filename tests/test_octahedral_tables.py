"""Which slots get the hemi-octahedral normal encode is the game's own table
(``_octahedral_slot_types`` on its processor and generator), not a global switch.

The NRR? family (NRRO/NRRC/NRRT) is octahedral across RE Engine (hub mmtr-skill
06 section 3); NRMR is a plain normal.  A game that declares nothing -- DMC5's
processor in NLboom0258's fork, which calls octahedral_normals_prop() and whose
NRMR is plain -- must encode nothing, whatever the toggle says.
"""

import os
import sys
import types

import _harness

GAMES = {"mhws": "MHWS", "re4": "RE4", "re9": "RE9", "mhrs": "MHRS"}


def run():
    _harness.setup()
    for name in ("slot_resolver", "slot_sources", "mdf_tex_processor_base", "mdf_generator_base"):
        m = _harness.load(f"mtk.core.{name}", f"core/{name}.py", "mtk.core")
        setattr(sys.modules["mtk.core"], name, m)
    base = sys.modules["mtk.core.mdf_tex_processor_base"]
    genb = sys.modules["mtk.core.mdf_generator_base"]

    on = types.SimpleNamespace(octahedral_normals=True)
    off = types.SimpleNamespace(octahedral_normals=False)

    # The base classes declare nothing: an undeclared game encodes no slot.
    assert base.MdfTexProcessBase._octahedral_slot_types == frozenset()
    assert genb.octahedral_slots is base.octahedral_slots
    class Undeclared(base.MdfTexProcessBase):
        pass
    assert base.octahedral_slots(Undeclared, on) == frozenset()

    vocab = base.NORMAL_OCTAHEDRAL_SLOT_TYPES
    plain = {"NormalRoughnessMap", "NormalRoughness", "NRMR_NRRTMap"}
    tables = {}
    for g, code in GAMES.items():
        _harness._pkg(f"mtk.games.{g}", os.path.join(_harness.ROOT, "games", g))
        proc = _harness.load(f"mtk.games.{g}.mdf_tex_processor",
                             f"games/{g}/mdf_tex_processor.py", f"mtk.games.{g}")
        gen = _harness.load(f"mtk.games.{g}.mdf_generator",
                            f"games/{g}/mdf_generator.py", f"mtk.games.{g}")
        table = getattr(proc, f"{code}_OCTAHEDRAL_SLOT_TYPES")
        tables[code] = table
        procs = [c for c in vars(proc).values()
                 if isinstance(c, type) and issubclass(c, base.MdfTexProcessBase)
                 and c.__module__ == proc.__name__]
        gens = [c for c in vars(gen).values()
                if isinstance(c, type) and "_channel_maps" in vars(c)
                and c.__module__ == gen.__name__]
        assert procs and gens, (g, procs, gens)
        for c in procs + gens:
            assert base.octahedral_slots(c, on) == table, (g, c.__name__)
            assert base.octahedral_slots(c, off) == frozenset(), (g, c.__name__)
        assert table <= vocab, (g, table - vocab)
        assert not table & plain, g
        # every declared slot the game can compose is one its channel maps know
        maps = vars(procs[0]).get("_channel_maps") or {}
        assert any(st in maps for st in table), (g, sorted(table))

    assert tables["MHWS"] >= {"NormalRoughnessOcclusionMap", base.NRRT_SLOT_TYPO}
    assert tables["RE4"] == tables["RE9"] == {"NormalRoughnessCavityMap"}

    # _compose_channels' flag: a set is taken as is, True is the vocabulary (the
    # MDF port, which goes by what the shader decodes), False/None nothing.
    assert base._octahedral_set(True) is vocab
    assert not base._octahedral_set(False) and not base._octahedral_set(None)
    s = frozenset({"NormalRoughnessCavityMap"})
    assert base._octahedral_set(s) is s
    print("test_octahedral_tables: PASS")


if __name__ == "__main__":
    run()
