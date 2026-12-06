"""core.mdf_tex_slot_status -- the AUTO slot rule the dialog and export share.

The point of AUTO is the trap it removes (inputs filled, slots left at their
default, nothing composed); the point of the fallback is that a material
nobody configured exports exactly as it did before AUTO existed.
"""

import _harness

CH = {
    'BaseDielectricMap': {'R': ('color', 0), 'G': ('color', 1), 'B': ('color', 2),
                          'A': ('metallic', 0, True)},
    'AlphaTranslucentOcclusionSSSMap': {'R': ('alpha', 0), 'G': ('translucency', 0),
                                        'B': ('ao', 0), 'A': ('sss', 0)},
}
NULLS = {'BaseDielectricMap': 'systems/rendering/NullBlack.tex',
         'AlphaTranslucentOcclusionSSSMap': 'systems/rendering/NullATOS.tex'}
FILES = {'/t/albedo.png', '/t/ao.png', '/t/packed.png'}


def is_null(p):
    return p.lower() in {v.lower() for v in NULLS.values()}


def run():
    st = _harness.load_standalone("mdf_tex_slot_status", "core/mdf_tex_slot_status.py")

    def res(slot, mode, direct='', orig='Art/x/real_ALBD.tex', pbr=None):
        return st.resolve_slot(slot, mode, direct, orig, pbr or {}, CH, NULLS, is_null,
                               exists=FILES.__contains__)

    # ── 1. AUTO: direct > compose > old default ──────────────────────────────
    r = res('BaseDielectricMap', 'AUTO', pbr={'color': '/t/albedo.png'})
    assert (r.mode, r.sources, r.problem) == ('COMPOSE', ('color',), ''), r
    r = res('BaseDielectricMap', 'AUTO', direct='/t/packed.png', pbr={'color': '/t/albedo.png'})
    assert r.mode == 'DIRECT' and not r.problem, r
    # Only inputs this slot reads count -- AO alone does not make ALBD compose.
    assert res('BaseDielectricMap', 'AUTO', pbr={'ao': '/t/ao.png'}).mode == 'SKIP'
    # A path that is set but not on disk is not an input (same test as compose).
    assert res('BaseDielectricMap', 'AUTO', pbr={'color': '/t/gone.png'}).mode == 'SKIP'
    r = res('AlphaTranslucentOcclusionSSSMap', 'AUTO', pbr={'ao': '/t/ao.png'})
    assert r.mode == 'COMPOSE' and r.sources == ('ao',), r
    print("  AUTO precedence              OK -> direct, then recipe inputs on disk")

    # ── 2. AUTO with nothing set == the old untouched default ────────────────
    assert res('BaseDielectricMap', 'AUTO', orig='systems/rendering/NullBlack.tex').mode == 'DEFAULT'
    assert res('BaseDielectricMap', 'AUTO').mode == 'SKIP'
    # No recipe, no null for the type -> unchanged, even on a null-looking path.
    assert res('MP_noise', 'AUTO', orig='systems/rendering/NullBlack.tex').mode == 'SKIP'
    r = res('BaseDielectricMap', 'AUTO', direct='/t/gone.png')
    assert (r.mode, r.problem) == ('DIRECT', 'missing_file'), r
    print("  AUTO fallback                OK -> unconfigured slots behave as before")

    # ── 3. explicit modes are honoured, with their problems named ────────────
    assert res('BaseDielectricMap', 'SKIP', pbr={'color': '/t/albedo.png'}).mode == 'SKIP'
    assert res('BaseDielectricMap', 'COMPOSE').problem == 'no_inputs'
    assert res('MP_noise', 'COMPOSE').problem == 'no_recipe'
    assert res('MP_noise', 'DEFAULT').problem == 'no_null'
    assert res('BaseDielectricMap', 'DIRECT').problem == 'missing_file'
    assert all(not res('BaseDielectricMap', m).auto for m in st.MODES if m != 'AUTO')
    print("  explicit overrides           OK -> kept, problems reported")

    # ── 4. migration only rewrites what the old refresh filled in itself ─────
    m = st.migrate_saved_mode
    assert m('SKIP', 'Art/x/real.tex', is_null) == 'AUTO'
    assert m('DEFAULT', 'systems/rendering/NullBlack.tex', is_null) == 'AUTO'
    assert m('SKIP', 'systems/rendering/NullBlack.tex', is_null) == 'SKIP'      # chosen
    assert m('DEFAULT', 'Art/x/real.tex', is_null) == 'DEFAULT'                 # chosen
    assert m('COMPOSE', 'Art/x/real.tex', is_null) == 'COMPOSE'
    assert m('DIRECT', 'Art/x/real.tex', is_null) == 'DIRECT'
    print("  saved-state migration        OK -> auto-filled defaults only")


if __name__ == "__main__":
    run()
    print("PASS")
