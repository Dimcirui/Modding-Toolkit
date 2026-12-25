"""core/sks_profiles.py against ShapeKeySystem's own Lua (differential test).

Runs SKS's Names.lua / Util.lua through lupa on every bundled profile and the
real face key lists in SKS's tests (VRChat faces, MMD models), and checks the
Python port selects the same slot for every name.  Also SKS's own ranking
expectations (each VRChat face picks its own profile).  Skips when lupa or the
SKS checkout is missing.
"""

import json
import os
import sys

import _harness

SKS = os.environ.get("SKS_REPO", os.path.join(_harness.CHECKOUTS, "..", "ShapeKeySystem"))
try:
    import lupa.lua54 as lupa
except ImportError:
    print("SKIP: lupa not installed")
    sys.exit(0)
if not os.path.isdir(os.path.join(SKS, "reframework")):
    print("SKIP: no SKS checkout at", SKS)
    sys.exit(0)

import importlib.util
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("sks_profiles", os.path.join(ROOT, "core", "sks_profiles.py"))
sp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sp)

fails = 0


def check(ok, msg):
    global fails
    if not ok:
        fails += 1
        print("FAIL", msg)


lua = lupa.LuaRuntime(unpack_returned_tuples=True)
autorun = os.path.join(SKS, "reframework", "autorun").replace("\\", "/")
lua.execute(f'package.path = "{autorun}/?.lua;" .. package.path')
lua.execute('fs = {}; json = {}; log = {}')
U = lua.eval("(require(\"ShapeKeySystem_Core.Util\"))")
N = lua.eval("(require(\"ShapeKeySystem_Core.Names\"))")
lua.globals().N_ = N
lua_keys_of = lua.eval("function(s) local b, n = N_.keys(s); local t = {}; for i = 1, n do t[i] = b[i] end; return t end")


def to_lua(v):
    if isinstance(v, dict):
        return lua.table_from({k: to_lua(x) for k, x in v.items()})
    if isinstance(v, list):
        return lua.table_from([to_lua(x) for x in v])
    return v


lib = sp.load_library("mhwilds", ())
check(len(lib.registry) >= 16, f"bundled profiles loaded: {len(lib.registry)}")

# norm on the awkward cases
for s in ["Eye_Left Blink", "ｳｨﾝｸ２右", "ウィンク2右", "ＡＢＣ－ｄ", "まばたき　", "ｶﾞｷﾞ", "ﾊﾟﾋﾟ", "ｳﾞ", "〜x",
          "Ä_é", "blendShape1_LOD1.JawOpen_LOD1"]:
    check(sp.norm(s) == U.norm(s), f"norm {s!r}: {sp.norm(s)!r} vs {U.norm(s)!r}")
for s in ["blendShape1_LOD1.JawOpen_LOD1", "a.b.c_LOD2", "plain", "x.", ".y"]:
    lk = lua_keys_of(s)
    lua_keys = [lk[i] for i in range(1, len(lk) + 1)]
    check(sp.keys(s) == lua_keys, f"keys {s!r}: {sp.keys(s)} vs {lua_keys}")

# alias sets into Lua the way N.load_aliases builds them
aliases = json.load(open(os.path.join(sp.BUNDLED_DIR, "aliases.json"), encoding="utf-8"))["sets"]
N.alias_sets = to_lua({s: {sp.norm(a): c for a, c in m.items()} for s, m in aliases.items()})

faces = json.load(open(os.path.join(SKS, "tests", "vrc_faces.json"), encoding="utf-8"))
mmd = json.load(open(os.path.join(SKS, "tests", "mmd_names.json"), encoding="utf-8"))
corpus = dict(faces)
corpus.update({"mmd:" + k: v for k, v in mmd.items()})

compared = matched = 0
for pid in lib.registry:
    r = lib.resolve(pid)
    names = [c["name"] for c in r["channels"]]
    idx = N.build_index(to_lua(names), to_lua(r["aliases"]), to_lua(r["channels"]))
    for face, keys in corpus.items():
        lsel = N.match_part(idx, to_lua(keys))
        want = [(lsel[i] - 1) if lsel[i] else None for i in range(1, len(keys) + 1)]
        got = sp.match_part(lib.index(pid), keys)
        compared += 1
        matched += sum(1 for w in want if w is not None)
        if got != want:
            bad = [(keys[i], got[i], want[i]) for i in range(len(keys)) if got[i] != want[i]][:5]
            check(False, f"{pid} on {face}: {bad}")

print(f"differential: {compared} profile x face pairs, {matched} matched names")
check(compared > 300 and matched > 1000, 'differential ran')
lua_alias_n = lua.eval('function() local n=0 for _ in pairs(N_.alias_sets.sranipal) do n=n+1 end return n end')()
print('lua alias sranipal entries', lua_alias_n)

# SKS tests_mmd.lua expectations
VRC_EXPECT = {"airi": "airi", "chocolat": "chocolat", "plum": "chocolat", "lime": "chocolat",
              "kaguya": "kaguya", "karin": "karin", "kipfel": "kipfel", "mafuyu": "mafuyu", "maya": "maya",
              "moko": "moko", "nitco": "nitco", "sairou": "sairou", "milltina": "milltina", "shinano": "shinano",
              "shinano_arkit": "arkit", "manuka": "manuka", "kumaly": "manuka", "rindo": "manuka",
              "selestia": "manuka", "mizuki": "mizuki"}
for face, want in VRC_EXPECT.items():
    if face not in faces:       # a checkout older than that face
        continue
    ranked = lib.rank(faces[face])
    # arkit may tie with a profile that extends it (Endfield); SKS gives it the tie
    check(ranked[0][0] == want and (ranked[0][2] > ranked[1][2] or want == "arkit"),
          f"rank {face}: {ranked[:2]} want {want}")
for model, keys in mmd.items():
    check(lib.match_count("mmd", keys) > lib.match_count("arkit", keys), f"mmd outranks arkit on {model}")

# expression split: below MIN_HITS nothing is driven
check(lib.expression_names("arkit", ["jawOpen", "eyeBlinkLeft", "Corset"]) == set(), "2 hits -> no target")
e = lib.expression_names("arkit", ["jawOpen", "eyeBlinkLeft", "eyeBlinkRight", "Corset"])
check(e == {"jawOpen", "eyeBlinkLeft", "eyeBlinkRight"}, f"3 hits -> target: {e}")

# local install merges with the bundled set instead of replacing it
import tempfile, shutil
tmp = tempfile.mkdtemp()
try:
    d = os.path.join(sp.sks_data_dir(tmp), "user", "profiles")
    os.makedirs(d)
    json.dump({"schema": "sks.profile/1", "id": "mine", "name": "Mine",
               "channels": [{"name": "Corset"}]}, open(os.path.join(d, "mine.json"), "w"))
    json.dump({"schema": "sks.profile/1", "id": "arkit", "name": "ARKit (edited)",
               "channels": [{"name": "jawOpen"}]}, open(os.path.join(d, "arkit.json"), "w"))
    merged = sp.load_library("mhwilds", (tmp,))
    check("mine" in merged.registry and "mmd" in merged.registry, "local + bundled merged")
    check(merged.registry["arkit"]["name"] == "ARKit (edited)", "local wins on the same id")
    check(len(merged.registry) == len(lib.registry) + 1, "deduplicated by id")

    paths = sp.write_presets(tmp, "ch03_032_501", "ch03_032_5012", "arkit", "Test", {"Corset": 0.5})
    b = json.load(open(paths[1], encoding="utf-8"))
    c = json.load(open(paths[0], encoding="utf-8"))
    check(paths[1].replace("\\", "/").endswith("ShapeKeySystem/mods/ch03_032_501/ch03_032_5012.json"), paths[1])
    check(paths[0].replace("\\", "/").endswith("mods/ch03_032_501/sculpt/Test.json"), paths[0])
    check(b == {"schema": "sks.binding/1", "part": "ch03_032_5012", "profile": "arkit", "sculpt": "Test"}, b)
    check(c["schema"] == "sks.sculpt/1" and c["values"] == {"Corset": 0.5}, c)
    check(sp.write_presets(tmp, "m", "m2", None, "X", {}) == [], "nothing to write")

    # a part-at-a-time export adds to the files instead of replacing them
    sp.write_presets(tmp, "leon", "leon", "shinano", "P", {"Front_Up_L": 0.4, "Big": 0.2}, "cha000_10")
    paths = sp.write_presets(tmp, "leon", "leon", None, "P", {"Big": 0.0, "Hip_big": 1.0}, "cha000_00")
    c = json.load(open(paths[0], encoding="utf-8"))
    b = json.load(open(paths[1], encoding="utf-8"))
    check(c["values"] == {"Front_Up_L": 0.4, "Big": 0.0, "Hip_big": 1.0}, c["values"])
    check(c["target"] == {"part": "cha000_10"}, c["target"])
    check(b == {"schema": "sks.binding/1", "part": "leon", "profile": "shinano", "sculpt": "P"}, b)
    sp.write_names(tmp, "leon_P", ["Heart", "Front_Up_L_LOD1"])
    p = sp.write_names(tmp, "leon_P", ["Hip_big", "Heart"])[0]
    n = json.load(open(p, encoding="utf-8"))["names"]
    check(n == ["Heart", "Front_Up_L", "Hip_big"], n)
finally:
    shutil.rmtree(tmp)

check(sp.key_of("BS_Face.Brow_L_LOD1") == "Brow_L", "key_of")

print("FAILS:", fails)
sys.exit(1 if fails else 0)
