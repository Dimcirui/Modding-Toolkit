"""PhysBone -> CTC chain values (core/unity/physbone_ctc.py): direction of every
mapping, ranges, and the order of magnitude of the hand-tuned presets it follows.

    python tests/test_physbone_ctc.py
"""
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
pkg = types.ModuleType("u")
pkg.__path__ = [str(ROOT / "core" / "unity")]
sys.modules["u"] = pkg
ctc = importlib.import_module("u.physbone_ctc")

fails = []


def check(name, ok, detail=""):
    print("PASS" if ok else "FAIL", name, detail)
    if not ok:
        fails.append(name)


def pb(**kw):
    return dict(dict(pull=0.2, spring=0.2, stiffness=0.2, gravity=0.0, gravityFalloff=0.0,
                     immobile=0.0, integrationType=0), **kw)


def val(key, part=None, **kw):
    v = ctc.chain_values(pb(**kw), part)[key]
    return v[1] if key == "Gravity" else v


check("bouncier = less damping", val("Damping", spring=0.1) > val("Damping", spring=0.7))
check("more pull = stiffer", val("SpringCoef", pull=0.1) < val("SpringCoef", pull=0.4))
check("immobile passes on less movement", val("TransForceCoef", immobile=0.1) > val("TransForceCoef", immobile=0.8))
check("gravity points down", val("Gravity", gravity=0.5) < 0 < val("Gravity", gravity=-0.5))
check("full gravity is 1 g", abs(val("Gravity", gravity=1.0) + 9.8) < 1e-6)
check("falloff weakens gravity", val("Gravity", gravity=0.5) < val("Gravity", gravity=0.5, gravityFalloff=1.0) < 0)
check("body jiggle ignores wind", val("WindRate", "body_jiggle") == 0.0 < val("WindRate", "hair_long_wavy"))
check("stretch flag", ctc.chain_flags(pb()) == 7 and ctc.chain_flags(pb(maxStretch=0.1)) == 39)

for p in (0.0, 1.0):
    v = ctc.chain_values(pb(pull=p, spring=p, immobile=p, gravity=2 * p - 1, stiffness=p, integrationType=int(p)))
    check(f"ranges at {p}", 0 <= v["Damping"] <= 1 and 0 < v["SpringCoef"] <= 0.2
          and 0 < v["TransForceCoef"] <= 0.5 and abs(v["Gravity"][1]) <= 9.81, v)

# Shinano: PhysBone settings -> the MHWI presets tuned for the same chains (Damping, Spring Coef)
ANCHORS = {
    "hair": (dict(pull=0.18, spring=0.1, gravity=0.5, gravityFalloff=1.0, immobile=0.44), 0.30, 0.10),
    "dress": (dict(pull=0.1, spring=0.6, gravity=0.1, gravityFalloff=1.0, immobile=0.3), 0.05, 0.015),
    "tail": (dict(pull=0.2, spring=0.1, gravity=0.5, gravityFalloff=1.0, immobile=0.1), 0.30, 0.04),
    "jiggle": (dict(pull=0.17, spring=0.7, immobile=0.4), 0.10, 0.05),
    "ears": (dict(pull=0.36, spring=0.25, stiffness=0.7, immobile=0.7, integrationType=1), 0.09, 0.05),
}
for name, (fields, damping, spring) in ANCHORS.items():
    v = ctc.chain_values(pb(**fields))
    check(f"near the {name} preset", all(a / 2.5 <= b <= a * 2.5 for a, b in
          ((damping, v["Damping"]), (spring, v["SpringCoef"]))),
          f"Damping {v['Damping']:.3f}/{damping} SpringCoef {v['SpringCoef']:.3f}/{spring}")

print("ALL PASS" if not fails else f"FAILED: {fails}")
sys.exit(bool(fails))
