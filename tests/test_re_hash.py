"""core.re_hash — bone-name hashing, checked against shipped game data.

The truth vectors below are not self-consistency checks.  They were recovered
by parsing real MHWilds chain2 files (``ch03_039_0012.chain2.14`` and
siblings, version 13/14) with RE-Chain-Editor's own parser, then resolving the
``jointNameHash``/``pairJointNameHash`` of every collision against the bone
names in ``assets/reference_skeletons/mhws/MHWilds_Female.fbx``.  All 21
collision entries resolved, and the resulting pairs form an anatomically
coherent skeleton (Neck_0 -> L_UpperArm, L_Forearm -> L_Hand, L_Thigh ->
L_Knee, L_Foot -> L_Toe), which pins the hash function against data the game
itself ships.

Also asserts bit-exact agreement with RE-Chain-Editor's modules/pymmh3.py when
that checkout is present: this addon keeps its own copy so the primitive works
with no companion addon enabled, and that copy must not drift.
"""

import os
import random
import string
import sys

import _harness

#: bone name -> hash, read out of shipped MHWilds chain2 collision records.
GAME_VECTORS = {
    "Hip_HJ_00": 453036690,
    "Spine_0": 3992101857,
    "Spine_1": 1091167843,
    "Spine_2": 1951860438,
    "Neck_0": 3276980779,
    "Head": 935285574,
    "L_UpperArm": 1345121450,
    "R_UpperArm": 2725057162,
    "L_Forearm": 581854075,
    "R_Forearm": 608343916,
    "L_Hand": 682134405,
    "R_Hand": 315581468,
    "L_MiddleF1": 2746278887,
    "R_MiddleF1": 1579020745,
    "L_Thigh": 71627664,
    "R_Thigh": 2743772797,
    "L_Knee": 316196982,
    "R_Knee": 2172515899,
    "L_Shin": 198352382,
    "R_Shin": 2925717275,
    "L_Foot": 1292767429,
    "R_Foot": 549260636,
    "L_Toe": 2280731798,
    "R_Toe": 829768755,
}

RE_CHAIN_CHECKOUT = os.path.join(_harness.CHECKOUTS, "RE-Chain-Editor")


def run():
    re_hash = _harness.load_standalone("re_hash", "core/re_hash.py")

    # 1. Shipped-game truth vectors.
    bad = {n: (h, re_hash.hash_wide(n))
           for n, h in GAME_VECTORS.items() if re_hash.hash_wide(n) != h}
    assert not bad, f"hash mismatch vs shipped chain2 data: {bad}"
    print(f"  game truth vectors          OK -> {len(GAME_VECTORS)} bones")

    # 2. The "no joint" sentinel is the empty string's hash.  RE-Chain-Editor
    #    hardcodes 2180083513 as Chain2NodeData.jointHash's default; every node
    #    in the sampled files carries it.
    assert re_hash.hash_wide("") == re_hash.NONE_HASH == 2180083513, \
        f"NONE_HASH drifted: {re_hash.NONE_HASH} vs {re_hash.hash_wide('')}"
    print(f"  NONE_HASH == hash_wide('')  OK -> {re_hash.NONE_HASH}")

    # 3. Output must be an unsigned 32-bit int.  pymmh3 has a signed->unsigned
    #    wraparound branch that is algebraically a no-op; dropping it must not
    #    let a negative or oversized value through.
    rng = random.Random(0xC4A1)
    alphabet = string.ascii_letters + string.digits + "_"
    names = ["".join(rng.choice(alphabet) for _ in range(rng.randint(1, 40)))
             for _ in range(20000)]
    out_of_range = [n for n in names
                    if not 0 <= re_hash.hash_wide(n) <= 0xFFFFFFFF]
    assert not out_of_range, f"hash outside uint32: {out_of_range[:4]}"
    signed_branch = sum(1 for n in names if re_hash.hash_wide(n) & 0x80000000)
    print(f"  uint32 range                OK -> {len(names)} names, "
          f"{signed_branch} with MSB set")

    # 4. Bit-exact agreement with RE-Chain-Editor's pymmh3 over ASCII names.
    pymmh3 = _load_pymmh3()
    if pymmh3 is None:
        print("  pymmh3 agreement            SKIP -> no RE-Chain-Editor checkout "
              f"at {RE_CHAIN_CHECKOUT}")
    else:
        probes = names + list(GAME_VECTORS) + ["", "root", "Hip", "L_Arm_Clavicle"]
        diff = [n for n in probes
                if pymmh3.hash_wide(n) != re_hash.hash_wide(n)]
        assert not diff, f"drifted from pymmh3 on {len(diff)} names: {diff[:4]}"
        print(f"  pymmh3 agreement            OK -> {len(probes)} ASCII names")

        # ...and a pinned, deliberate divergence above U+007F, where pymmh3's
        # fake wide-encoding (insert \x00, then encode UTF-8) stops being
        # UTF-16LE.  No shipped asset has a non-ASCII bone name, so this is
        # latent either way -- but it must not flip silently.
        wide = "\u9aea_01"  # 髪_01
        assert re_hash.hash_wide(wide) != pymmh3.hash_wide(wide), \
            "non-ASCII divergence vanished: pymmh3 changed its encoding, or " \
            "re_hash stopped using real UTF-16LE -- re-check which is correct"
        print("  non-ASCII divergence        OK -> pinned "
              f"(re_hash={re_hash.hash_wide(wide)}, pymmh3={pymmh3.hash_wide(wide)})")

    # 5. murmur3_32 rejects str, so a caller can't silently hash UTF-8 bytes
    #    and get a wrong-but-plausible value.
    try:
        re_hash.murmur3_32("Hip")
    except TypeError:
        print("  murmur3_32 rejects str      OK")
    else:
        raise AssertionError("murmur3_32 accepted a str")


def _load_pymmh3():
    path = os.path.join(RE_CHAIN_CHECKOUT, "modules", "pymmh3.py")
    if not os.path.isfile(path):
        return None
    import importlib.util
    spec = importlib.util.spec_from_file_location("_upstream_pymmh3", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_upstream_pymmh3"] = mod
    spec.loader.exec_module(mod)
    return mod


if __name__ == "__main__":
    run()
    print("PASS")
