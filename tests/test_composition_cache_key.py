"""core/gen_pipeline.composition_cache_key: the shared cross-material cache key.

The cache is shared across every material in a run, so anything composition
reads that is left out of the key hands one material's texture to the next one
that differs only there.  2026-10-15 added: the actual DIRECT files (a size
override composes a resized copy), the inverts, the AO multiplied into the
colour, and the normal channel's G flip / octahedral packing.  What must *not*
be in the key is anything that would stop identical materials sharing.
"""

import _harness


def run():
    gp = _harness.load_standalone("gen_pipeline", "core/gen_pipeline.py")
    maps = {"ALBD": {"R": ("color", 0), "A": ("metallic", 0)},
            "NRM":  {"R": ("normal", 0), "G": ("normal", 1)}}
    strat = {"color": ('DIRECT', "alb.png"), "metallic": ('SOLID', 0.0),
             "normal": ('DIRECT', "nrm.png")}

    def sid(sv):
        return (sv[0], sv[1])

    def key(slot, **inputs):
        base = dict(paths={"color": "alb.png", "metallic": "_solid_matA_metallic.tga",
                           "normal": "nrm.png"},
                    inv={}, ao=None, flags=(False, ()))
        base.update(inputs)
        return gp.composition_cache_key(slot, maps, strat, {}, sid, inputs=base)

    # identical materials still share -- even though each SOLID has its own file
    assert key("ALBD") == key("ALBD", paths={"color": "alb.png", "normal": "nrm.png",
                                             "metallic": "_solid_matB_metallic.tga"})
    print("  identical materials share    OK -> per-material SOLID files ignored")

    # a resized DIRECT source does not
    assert key("ALBD") != key("ALBD", paths={"color": "alb_512.png", "normal": "nrm.png"})
    # AO in the colour: source and strength both count, and only for colour slots
    ao = ("ao.png", False, 0.5)
    assert key("ALBD") != key("ALBD", ao=ao)
    assert key("ALBD", ao=ao) != key("ALBD", ao=("ao.png", False, 1.0))
    assert key("ALBD", ao=ao) != key("ALBD", ao=("ao.png", True, 0.5))
    assert key("NRM") == key("NRM", ao=ao)
    print("  resize / AO                  OK -> distinct, AO only on colour slots")

    # an invert counts only for the channels the slot reads
    assert key("ALBD") != key("ALBD", inv={"metallic": True})
    assert key("ALBD") == key("ALBD", inv={"normal": True})
    # the G flip / octahedral packing count only where the normal is read
    assert key("NRM") != key("NRM", flags=(True, ()))
    assert key("NRM") != key("NRM", flags=(False, (("octahedral", True),)))
    assert key("ALBD") == key("ALBD", flags=(True, (("octahedral", True),)))
    print("  inverts / normal flags       OK -> only where the slot reads them")

    # a bake is never cached; no inputs keeps the pre-2026-10-15 key
    assert gp.composition_cache_key("ALBD", maps, dict(strat, color=('BAKE', None)), {},
                                    lambda sv: None if sv[0] == 'BAKE' else sid(sv)) is None
    assert gp.composition_cache_key("ALBD", maps, strat, {}, sid) == \
        ("ALBD", (("color", ('DIRECT', "alb.png")), ("metallic", ('SOLID', 0.0))), frozenset())
    print("  bake / legacy                OK")


if __name__ == "__main__":
    run()
    print("PASS")
