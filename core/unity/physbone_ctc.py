"""VRC PhysBone settings as MHWI CTC chain values.

An estimate, unlike the MH Wilds mapping (``physbone_kinematics``), which was fitted
against a port of the game's solver: there is none for MHWI.  The chain2 values cannot
simply be carried back either.  In chain2 most of the pull towards the rest pose is
Motion Force, which CTC lacks; its Spring Coef alone has to do that work, so it comes
out several times the fitted chain2 Spring Force.

The coefficients follow six chain presets hand-tuned in MHWI for one avatar (Shinano:
hair, dress, tie, tail, ears, body jiggle), set against that avatar's own PhysBones:

* Damping falls as the PhysBone's Spring (its bounciness) rises;
* Spring Coef follows Pull;
* TransForce Coef, the share of the character's movement passed on, falls with Immobile;
* gravity that Gravity Falloff cancels at rest is only partly applied: CTC's gravity
  always pulls.

Values are in the editor's scene units (gravity in m/s2, Limit Force / 100).
Free of ``bpy``.
"""

from . import physbone_kinematics

G = 9.8
#: Share of the gravity that falloff removes at rest
FALLOFF_GRAVITY = 0.6
LIMIT_FORCE = 1.0
#: Wind by part type (``chain_classifier``), by the first matching prefix
WIND = (("body_jiggle", 0.0), ("flesh_jiggle", 0.0), ("ear", 0.2), ("fur_tail", 0.3), ("hair", 0.4), ("cloth", 0.4))
WIND_DEFAULT = 0.3

COLLIDE_MODEL, COLLIDE_GROUND = 4, 8
#: AngleLimit + AngleLimitRestitution + EndRotConstraint
CHAIN_FLAGS = 7
STRETCH_BOTH = 32


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def chain_values(fields, part_type=None):
    """{CTC chain property: value} for a PhysBone's fields."""
    _one, pull, spring, _stiff, grav, at_rest, immobile, adv, *_ = physbone_kinematics.features(fields)
    damping = 0.03 + 0.33 * (1.0 - _clamp(spring, 0.0, 1.0)) ** 2
    if adv:                                 # Momentum, not Spring: Advanced settles faster
        damping *= 0.5
    g = at_rest + FALLOFF_GRAVITY * (grav - at_rest)
    wind = next((w for prefix, w in WIND if (part_type or "").startswith(prefix)), WIND_DEFAULT)
    return {
        "Gravity": (0.0, -G * _clamp(g, -1.0, 1.0), 0.0),
        "Damping": _clamp(damping, 0.0, 1.0),
        "SpringCoef": _clamp(0.23 * pull, 0.005, 0.2),
        "TransForceCoef": _clamp(0.5 * (1.0 - immobile), 0.05, 0.5),
        "LimitForce": LIMIT_FORCE,
        "WindRate": wind,
    }


def chain_flags(fields):
    return CHAIN_FLAGS | (STRETCH_BOTH if fields.get("maxStretch", 0.0) > 0.0 else 0)
