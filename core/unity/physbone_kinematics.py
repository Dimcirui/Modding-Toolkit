"""VRC PhysBone settings as chain2 Chain Settings (MH Wilds).

A fitted approximation, not a translation: PhysBone's integrator is closed
source, so the mapping was calibrated by simulation.  Real PhysBones (VRChat SDK
3.10.4, Unity play mode at 60 fps) and the MH Wilds chain2 solver (an offline
port of the game's) moved the same chains through the same motion -- a side
step, a sway, a 90 degree turn and a bob -- and the coefficients below minimise
the gap in node positions over every PhysBone setting found in a library of 193
avatar and outfit packages (406 distinct settings) plus 100 sampled ones.

Only the fields with a PhysBone counterpart are written: Damping (all four
damping fields alike), Spring Force (Position spring), Gravity, Reduce Distance
and Motion Force.  Wind and everything else stay as the part preset set them.
Curves enter as their mean over the chain.

Measured on the calibration set (node position error / chain length, lower is
better): these settings 0.138, the part presets 0.280, a chain that does not
move at all 0.199; the best single chain2 setting per PhysBone, found by
search, 0.109.  It held on PhysBone settings and chains left out of the fit.
A fit on position error alone came out at 0.128 but moved half as much as the
PhysBone (it buys its error by swinging less), so Reduce Distance is scaled by
0.6 on top of it: the chains then swing as far as the PhysBones do (median
amplitude ratio 0.95).
Converting through Dynamic Bone (FACS01's formulas) came out at 0.150 and
through VRM SpringBone (esperecyan's) at 0.32, so the fit is direct.  The
Rotation spring (Spring Calc Type 1) could not be calibrated: the offline
solver has no port of it.

Damping is written at DAMPING_SCALE of the fitted value (the fit puts it near
0.95, far above what vanilla chains use; scaled, it lands near 0.2).  The figures
above are for the unscaled fit.
"""

import math

from . import physbone

#: Damping as written / Damping as fitted (2026-12-18, by the author's call)
DAMPING_SCALE = 0.21

#: Feature order of the weight rows (see ``features``)
FEATURES = ("one", "pull", "spring", "stiffness_adv", "gravity", "gravity_at_rest", "immobile",
            "advanced", "advanced_spring", "advanced_pull", "pull_spring")

#: Per Chain Settings field: (low, high, curve, weights).  value = low + (high - low) * s
#: with s = sigmoid(w . features) (``curve`` "sq": s squared, for a field whose useful
#: range sits near 0).  Gravity is negative: -value.
FIELDS = {
    "damping": (0.06, 0.97, "lin",
        (3.5097, -3.1170, 0.5923, 3.0597, -1.0030, -4.8186, 1.7487, 1.0024, -3.0006, -2.1380, -0.9250)),
    "springForce": (0.0, 1.0, "sq",
        (-4.3082, 11.3014, 1.0952, -1.6531, -0.4486, -51.3864, -0.2580, -2.3546, 5.7251, 1.2502, -2.5257)),
    "gravity": (0.0, 20.0, "lin",
        (-3.4091, -6.5734, -2.1751, 3.8120, -2.3561, 54.3142, 0.9589, 1.3472, -3.3177, -0.1960, 10.3973)),
    "reduceSelfDistanceRate": (0.18, 0.582, "lin",
        (-4.3053, 4.6130, -0.3772, 2.5095, -0.0597, 3.3324, 6.2112, -1.0699, 2.1063, 3.0617, -0.2861)),
    "motionForce": (0.0, 120.0, "lin",
        (0.2342, 0.7701, -0.2756, 0.2842, -0.3895, -4.7179, 0.2501, -0.2235, 0.1913, 0.3635, 0.5399)),
}


def _sig(x):
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, x))))


def _mean_curve(keys, n=8):
    if not keys:
        return 1.0
    return sum(physbone.curve_eval(keys, i / (n - 1)) for i in range(n)) / n


def features(f):
    """The fitted model's inputs from a PhysBone's fields (``physbone.read_physbone``)."""
    adv = 1.0 if int(f.get("integrationType", 0)) == 1 else 0.0
    pull = f.get("pull", 0.2) * _mean_curve(f.get("pullCurve"))
    spring = f.get("spring", 0.2) * _mean_curve(f.get("springCurve"))     # Momentum when Advanced
    stiff = f.get("stiffness", 0.2) * _mean_curve(f.get("stiffnessCurve")) * adv
    grav = f.get("gravity", 0.0) * _mean_curve(f.get("gravityCurve"))
    fall = f.get("gravityFalloff", 0.0)
    imm = f.get("immobile", 0.0) * _mean_curve(f.get("immobileCurve"))
    return (1.0, pull, spring, stiff, grav, grav * (1.0 - fall), imm, adv, adv * spring, adv * pull, pull * spring)


def chain2_settings(f):
    """{Chain Settings property: value} for a PhysBone, or None before calibration."""
    if FIELDS is None:
        return None
    x = features(f)
    v = {}
    for name, (lo, hi, curve, w) in FIELDS.items():
        s = _sig(sum(a * b for a, b in zip(w, x)))
        if curve == "sq":
            s *= s
        v[name] = lo + (hi - lo) * s
    d = v["damping"] * DAMPING_SCALE
    r = v["reduceSelfDistanceRate"]
    return {
        "damping": d, "minDamping": d, "secondDamping": d, "secondMinDamping": d, "dampingPow": 1.0,
        "secondDampingSpeed": 0.0,
        "springForce": v["springForce"], "springCalcType": "0",
        "gravity": (0.0, -v["gravity"], 0.0),
        "reduceSelfDistanceRate": r, "secondReduceDistanceRate": r, "secondReduceDistanceSpeed": 0.0,
        "motionForce": v["motionForce"], "hardness": 0.0,
    }


def settings_key(s):
    """Rounded values: PhysBones whose settings come out alike share one Chain Settings."""
    return (round(s["damping"], 2), round(s["springForce"], 3), round(s["gravity"][1], 1),
            round(s["reduceSelfDistanceRate"], 2), round(s["motionForce"]))
