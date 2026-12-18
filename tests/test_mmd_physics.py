"""MMD physics -> chain settings: the bounded factors of core/mmd_physics.py.

The direction the user asked for: a soft PMX must not come out stiff.  So the
damping factor lowers freely for a lively body, raises at most to DAMP_MAX and
never pushes a value past max(itself, DAMP_CEIL); MMD's usual 0.99 keeps the
preset; springs only ever raise Spring Force.
"""
import types

import _harness


def run():
    _harness.setup(version=(4, 3, 0))
    mp = _harness.load_standalone("mmd_physics", "core/mmd_physics.py")

    df = mp.damping_factor
    assert abs(df(0.99) - 1.0) < 1e-9, df(0.99)
    assert df(0.5) < 0.6 and df(0.5) >= mp.DAMP_MIN
    assert df(0.0) == mp.DAMP_MIN
    assert df(1.0) == mp.DAMP_MAX and df(0.999) <= mp.DAMP_MAX
    assert df(0.9) < df(0.99) < df(0.999)

    sf = mp.spring_factor
    assert sf(0.0) == 1.0 and sf(-1.0) == 1.0
    assert 1.0 < sf(10.0) < sf(400.0) <= mp.SPRING_MAX

    assert mp.settings_factors([], []) == (1.0, 1.0)

    def pg(d, md, spr):
        return types.SimpleNamespace(damping=d, secondDamping=d, minDamping=md,
                                     secondMinDamping=md, springForce=spr)
    hood = pg(0.78, 0.07, 0.0002)
    mp.scale_settings(hood, mp.DAMP_MAX, 1.0)
    assert hood.damping == 0.78, hood.damping            # heavy preset not pushed further
    assert abs(hood.minDamping - 0.07 * mp.DAMP_MAX) < 1e-9
    jig = pg(0.45, 0.45, 0.08)
    mp.scale_settings(jig, mp.DAMP_MAX, 1.5)
    assert jig.damping == mp.DAMP_CEIL and abs(jig.springForce - 0.12) < 1e-9
    soft = pg(0.1, 0.1, 0.01)
    mp.scale_settings(soft, 0.5, 1.0)
    assert abs(soft.damping - 0.05) < 1e-9 and soft.springForce == 0.01
    print("  mmd_physics: factors bounded, soft stays soft")
