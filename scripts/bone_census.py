"""Bone census (phase 5 step 3-0): classify every bone of the bundled RE Engine
reference skeletons by the evidence the games themselves give for it, and write
assets/skeleton_specs/<game>_bones.json.

Dev-only (scripts/ is not in release zips).  Three stages, each resumable:

    python scripts/bone_census.py extract [GAME ...]   pull a capped sample of each
                                                       character's files from the paks
    python scripts/bone_census.py scan    [GAME ...]   gather evidence into the cache
    python scripts/bone_census.py build                classify, write the assets

The cache (``BONE_CENSUS_CACHE``, default E:/Data/Modding/bone_census) holds the
extracted files and ``evidence/<GAME>.json``; only the classification is shipped.

Evidence per bone (a-f follow docs/phase5-design.md step 3-0):

    exe_name      the exact name as a UTF-16 or ASCII string literal in the exe
    exe_hash      its murmur3 (UTF-16LE, the joint-name hash) as the imm32 of a
                  mov r32 / cmp in the exe; the fake-name control gives the noise
                  Both split by density: ``*_table`` when TABLE_MIN distinct bones
                  sit within TABLE_WINDOW bytes (a table or initialiser listing the
                  skeleton -- RE9 and ONI list nearly every bone), recorded but not
                  deciding; isolated hits count as a lookup.
    pfb / gpuc    the name (UTF-16) or the hash (4-aligned) in a sampled pfb / gpuc
                  (recorded; a gpuc is authored per mod)
    pfb_attach    a sampled pfb's component field hangs something vanilla on it
                  (PFB_ATTACH: parent joint, effect joint, attacher, wind follow)
    pfb_constraint  a via.motion.ConstraintTargetJoint names it: a constraint,
                  regenerable like a jcns output
    pfb_other     any other pfb field naming it (cloth / strands / skirt, AO,
                  raytrace optimiser, coincidental hashes): recorded, not deciding;
                  ``pfb_fields`` lists every Type.field seen
    fbxskel       listed in a sampled fbxskel (recorded, not deciding)
    motion        a channel in a sampled motion; ``animated`` = a rotation, translation
                  or scale track with more than one key
    jcns_out      a jcns constraint writes it; ``jcns_read`` = one reads it;
                  ``jcns_ref`` = the hash anywhere in a jcns (the only jcns evidence
                  for versions REasy does not read: MHWS v29, MHRise v21)
    chain         a chain / chain2 node (terminal + node count up the parents);
                  ``collider`` = a chain / clsp collider is attached to it
    spec_part     the bone preset's part for it (core = a body-chain part)
    chars         which of the game's reference characters have it
    parent        its parent in the first reference skeleton that has it

DMC5 and MHRise have neither paks nor exe on the census machine: their evidence
is the spec part and presence alone (plus MHRise's few loose extracted files).
"""

import contextlib
import importlib.util
import io
import json
import os
import re
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.environ.get("BONE_CENSUS_CACHE", r"E:\Data\Modding\bone_census")
REASY = os.environ.get("REASY_SRC", r"E:\Data\Github\REasy-src")
# the DimFork reads ONI's chain2 v17, which upstream does not
RECE = os.environ.get("RE_CHAIN_EDITOR", next(
    (p for p in (os.path.join(os.environ.get("APPDATA", ""), "Blender Foundation", "Blender",
                              "5.1", "scripts", "addons", "RE-Chain-Editor-DimFork"),
                 r"E:\Data\Github\Python\RE-Chain-Editor") if os.path.isdir(p)), ""))
STEAM = r"E:\Program\Steam\steamapps\common"
LISTS = os.path.join(REASY, "resources", "data", "lists")

#: game code -> reference dir, reference files -> character id in the game's paths
GAMES = {
    "MHWS": {"ref": "mhws", "chars": {"MHWilds_Female.fbx": "ch03"},
             "dir": "MonsterHunterWilds", "exe": "MonsterHunterWilds.exe",
             "list": "MHWS_STM.list", "enums": "MHWilds", "rsz": "rszmhwilds.json"},
    "RE4": {"ref": "re4", "chars": {"leon.fbx": "cha000", "ashley.fbx": "cha100",
                                    "ada.fbx": "cha200"},
            "dir": "RESIDENT EVIL 4  BIOHAZARD RE4", "exe": "re4.exe",
            "list": "RE4_STM.list", "enums": "RE4", "rsz": "rszre4.json"},
    "RE9": {"ref": "re9", "chars": {"leon.fbx": "ch0100", "grace.fbx": "ch0200"},
            "dir": "RESIDENT EVIL requiem BIOHAZARD requiem", "exe": "re9.exe",
            "list": "RE9_STM.list", "enums": "RE9", "rsz": "rszre9.json"},
    "ONI": {"ref": "oni", "chars": {"musashi.fbx": "ch001_"},
            "dir": "OnimushaWotS", "exe": "OnimushaWotS.exe",
            "list": "ONIWOTS_STM.list", "enums": "OnimushaWOTS", "rsz": "rszoniwots.json"},
    "DMC5": {"ref": "dmc5", "chars": {"nero.fbx": "pl0000", "dante.fbx": "pl0100",
                                      "v.fbx": "pl0200", "vergil.fbx": "pl0300"},
             "dir": None, "exe": None, "list": "DMC5_STM.list", "enums": "DMC5", "rsz": "rszdmc5.json"},
    "MHRS": {"ref": "mhrs", "chars": {"f_shadow.fbx": "f", "m_shadow.fbx": "m"},
             "dir": None, "exe": None, "list": "MHR_STM.list", "enums": "MHRise", "rsz": "rszmhrise.json",
             "loose": os.path.join(STEAM, "MonsterHunterRise", "MHRSB_EXTRACT",
                                    "natives", "stm", "player")},
}

#: pfb fields ("Type.field") that hang something vanilla on the bone; the
#: author's call (2026-12-06): cloth / strands / skirt fields are authored per mod
#: like a gpuc, so they are recorded only
PFB_ATTACH = (r"^via\.Transform\.ParentJoint$", r"EPV.*\.JointName$",
              r"Attacher\._ParentObjectName$", r"WindPushRegistrar\._FollowJointName$")
PFB_CONSTRAINT = (r"^via\.motion\.ConstraintTargetJoint\.",)

RES_EXT = r"\.(pfb|jcns|chain|chain2|clsp|gpuc|fbxskel)\.\d+$"
MOT_EXT = r"\.motlist\.\d+$"

#: (path regex, cap) per game: the characters' own files, then a few weapon /
#: effect / player-system samples.  Caps keep each game to a sample, sampled
#: evenly over the sorted matches so a rerun picks the same files.
SAMPLES = {
    "MHWS": [(r"/ch03/.*" + RES_EXT, 400), (r"/ch03_.*" + RES_EXT, 200),
             (r"gamedesign/player/.*\.pfb\.\d+$", 60),
             (r"art/vfx/effectprovider/player/.*\.pfb\.\d+$", 30),
             (r"/wp11/.*\.pfb\.\d+$", 20),
             (r"motion/player/(common|wp11|wp03)/.*" + MOT_EXT, 60),
             (r"motion/facial/(player|common)/.*" + MOT_EXT, 30),
             (r"\.jcns\.\d+$", 600)],
    "RE4": [(r"(cha000|cha100|cha200).*" + RES_EXT, 300),
            (r"epv_gmactorweapon/.*\.pfb\.\d+$", 20),
            (r"_chainsaw/.*weapon.*\.pfb\.\d+$", 30),
            (r"cha000.*" + MOT_EXT, 50), (r"cha100.*" + MOT_EXT, 30),
            (r"cha200.*" + MOT_EXT, 20), (r"\.jcns\.\d+$", 1000)],
    "RE9": [(r"(ch0100|ch0200).*" + RES_EXT, 300),
            (r"/wp\d+.*\.pfb\.\d+$", 30),
            (r"ch0100.*" + MOT_EXT, 50), (r"ch0200.*" + MOT_EXT, 50),
            (r"(ch0100|ch0200)/facial/.*" + MOT_EXT, 16), (r"\.jcns\.\d+$", 1000)],
    "ONI": [(r"ch001_.*" + RES_EXT, 300),
            (r"it000_0170.*\.pfb\.\d+$", 10),
            (r"gamedesign/action/player/.*\.pfb\.\d+$", 40),
            (r"motion/player/.*" + MOT_EXT, 60), (r"\.jcns\.\d+$", 1000)],
}


def _say(*a):
    print(*a, flush=True)


def _even(items, cap):
    items = sorted(items)
    if len(items) <= cap:
        return items
    step = len(items) / cap
    return [items[int(i * step)] for i in range(cap)]


# ── names, hashes, presence ───────────────────────────────────────────────────

def murmur3_utf16(text, seed=0xFFFFFFFF):
    """The RE Engine joint-name hash: murmur3 x86 32-bit of the UTF-16LE name."""
    return murmur3(text.encode("utf-16le"), seed)


def murmur3(data, seed=0):
    """murmur3 x86 32-bit."""
    c1, c2, h, n = 0xCC9E2D51, 0x1B873593, seed, len(data)
    for k in range(0, n - n % 4, 4):
        x = int.from_bytes(data[k:k + 4], "little")
        x = (x * c1) & 0xFFFFFFFF
        x = ((x << 15) | (x >> 17)) & 0xFFFFFFFF
        x = (x * c2) & 0xFFFFFFFF
        h ^= x
        h = ((h << 13) | (h >> 19)) & 0xFFFFFFFF
        h = (h * 5 + 0xE6546B64) & 0xFFFFFFFF
    tail = data[n - n % 4:]
    if tail:
        x = int.from_bytes(tail, "little")
        x = (x * c1) & 0xFFFFFFFF
        x = ((x << 15) | (x >> 17)) & 0xFFFFFFFF
        h ^= (x * c2) & 0xFFFFFFFF
    h ^= n
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & 0xFFFFFFFF
    return h ^ (h >> 16)


def reference_bones(code):
    """{file: [(name, parent)]} of the game's reference skeletons."""
    d = os.path.join(ROOT, "assets", "reference_skeletons", GAMES[code]["ref"])
    out = {}
    for f in sorted(GAMES[code]["chars"]):
        side = os.path.join(d, os.path.splitext(f)[0] + ".bones.json")
        data = json.load(open(side, encoding="utf-8"))
        out[f] = [(b[0], b[1]) for b in data["bones"]]
    return out


def _skeleton_spec():
    """core/skeleton_spec.py (and its game_profile), loaded the way the offline tests
    load addon modules."""
    if "_census_ss" not in globals():
        sys.path.insert(0, os.path.join(ROOT, "tests"))
        import _harness
        _harness.setup(version=(4, 3, 0))
        globals()["_census_ss"] = _harness.load_standalone("skeleton_spec", "core/skeleton_spec.py")
    return globals()["_census_ss"]


def spec_parts(code):
    """{bone: part} from the game's bone preset, every ``main`` candidate; an
    auxiliary part is prefixed ``aux:``."""
    ss = _skeleton_spec()
    preset = ss.game_profile.get(code).bone_preset
    mappings = json.load(open(os.path.join(ROOT, "assets", "presets", "bone", preset),
                              encoding="utf-8"))["mappings"]
    out = {}
    for part, entry in mappings.items():
        for name in entry.get("main", []):
            out.setdefault(name, part if part in ss.CORE_PARTS else "aux:" + part)
    return out


# ── extract ───────────────────────────────────────────────────────────────────

def extract(code):
    g = GAMES[code]
    if code not in SAMPLES:
        _say(code, ": no paks on this machine, nothing to extract")
        return
    paths = [l.strip() for l in open(os.path.join(LISTS, g["list"]), encoding="utf-8",
                                     errors="replace") if l.strip() and not l.startswith("#")]
    chosen = []
    for rx, cap in SAMPLES[code]:
        r = re.compile(rx, re.I)
        hits = _even([p for p in paths if r.search(p)], cap)
        _say(f"  {code} {rx!r}: {len(hits)}")
        chosen += hits
    chosen = sorted(set(chosen))
    out = os.path.join(CACHE, "files", code)
    todo = [p for p in chosen if not os.path.isfile(os.path.join(out, p))]
    json.dump(chosen, open(os.path.join(CACHE, f"sample_{code}.json"), "w"), indent=0)
    if not todo:
        _say(code, ": all", len(chosen), "files already extracted")
        return
    lst = os.path.join(CACHE, f"todo_{code}.list")
    open(lst, "w", encoding="utf-8").write("\n".join(todo) + "\n")
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import re_pak_extract
    re_pak_extract.main(os.path.join(STEAM, g["dir"]), lst, r".", out)


def _files(code):
    g = GAMES[code]
    roots = [os.path.join(CACHE, "files", code)]
    if g.get("loose"):
        roots.append(g["loose"])
    out = []
    for r in roots:
        for dp, _dn, fn in os.walk(r):
            out += [os.path.join(dp, f) for f in fn]
    return sorted(out)


def _kind(path):
    m = re.search(r"\.(pfb|jcns|chain2|chain|clsp|gpuc|fbxskel|motlist)\.\d+$", path, re.I)
    return m.group(1).lower() if m else None


# ── scan ──────────────────────────────────────────────────────────────────────

_U16 = re.compile(rb"(?:[\x20-\x7e]\x00){2,80}")
_A8 = re.compile(rb"[\x20-\x7e]{2,80}")


def _strings(data, ascii_too=False):
    out = {m.group().decode("utf-16le") for m in _U16.finditer(data)}
    if ascii_too:
        out |= {m.group().decode("ascii") for m in _A8.finditer(data)}
    return out


def _u32_hits(np, data, wanted, aligned):
    """{value: count} of the wanted uint32 values in *data* (every offset, or 4-aligned)."""
    arr = np.frombuffer(data, dtype=np.uint8)
    hits = {}
    for off in ((0,) if aligned else range(4)):
        n = (len(arr) - off) // 4
        v = np.frombuffer(data, dtype="<u4", count=n, offset=off)
        m = np.isin(v, wanted)
        for x in v[m]:
            hits[int(x)] = hits.get(int(x), 0) + 1
    return hits


def _code_hash_hits(np, data, wanted):
    """[(offset, value)] of wanted imm32 values whose preceding bytes read as
    mov r32,imm32 (B8+r), cmp eax,imm32 (3D) or cmp r32,imm32 (81 F8+r)."""
    arr = np.frombuffer(data, dtype=np.uint8)
    hits = []
    for off in range(4):
        n = (len(arr) - off) // 4
        v = np.frombuffer(data, dtype="<u4", count=n, offset=off)
        idx = np.nonzero(np.isin(v, wanted))[0]
        for i in idx:
            pos = off + 4 * int(i)
            if pos < 2:
                continue
            p1, p2 = arr[pos - 1], arr[pos - 2]
            if 0xB8 <= p1 <= 0xBF or p1 == 0x3D or (p2 == 0x81 and p1 >= 0xF8):
                hits.append((pos, int(v[i])))
    return hits


def _name_hits(data, names):
    """[(offset, name)] of every exact bone name as a UTF-16 or ASCII string."""
    out = []
    for rx, enc in ((_U16, "utf-16le"), (_A8, "ascii")):
        for m in rx.finditer(data):
            t = m.group().decode(enc)
            if t in names:
                out.append((m.start(), t))
    return out


#: A hit is part of a table when this many distinct bones are hit within
#: TABLE_WINDOW bytes of it: a name / hash table or an initialiser that lists
#: the skeleton, not code that looks one joint up.
TABLE_WINDOW = 1 << 16
TABLE_MIN = 12


def _split_tables(hits):
    """(isolated, table): [(offset, name)] split by the density around each hit."""
    hits = sorted(hits)
    iso, tab = [], []
    lo = hi = 0
    from collections import Counter
    window = Counter()
    for pos, n in hits:
        while hi < len(hits) and hits[hi][0] <= pos + TABLE_WINDOW:
            window[hits[hi][1]] += 1
            hi += 1
        while hits[lo][0] < pos - TABLE_WINDOW:
            window[hits[lo][1]] -= 1
            if not window[hits[lo][1]]:
                del window[hits[lo][1]]
            lo += 1
        (tab if len(window) >= TABLE_MIN else iso).append((pos, n))
    return iso, tab


def _load_rece():
    pkg = types.ModuleType("rece_modules")
    pkg.__path__ = [os.path.join(RECE, "modules")]
    sys.modules["rece_modules"] = pkg
    mods = {}
    for name in ("file_re_chain", "file_re_chain2", "file_re_clsp"):
        spec = importlib.util.spec_from_file_location(
            "rece_modules." + name, os.path.join(RECE, "modules", name + ".py"))
        m = importlib.util.module_from_spec(spec)
        sys.modules["rece_modules." + name] = m
        spec.loader.exec_module(m)
        mods[name] = m
    return mods


def _names(code):
    refs = reference_bones(code)
    names = sorted({n for bones in refs.values() for n, _p in bones})
    parents = {}
    for bones in refs.values():
        for n, p in bones:
            parents.setdefault(n, p)
    return refs, names, {murmur3_utf16(n): n for n in names}, parents


def scan(code):
    """Byte-level evidence (exe, pfb, gpuc, fbxskel) and chains here; motions and
    jcns through REasy in a Python 3.15 subprocess (REasy needs 3.15; numpy is
    only installed for this interpreter)."""
    import subprocess
    import numpy as np
    g = GAMES[code]
    refs, names, hashes, parents = _names(code)
    # control: names that are not bones, same shape, for the exe noise floor
    fake = {murmur3_utf16(n + "_zq" + str(i)): n for i, n in enumerate(names)}
    wanted = np.array(sorted(hashes), dtype="<u4")
    wanted_fake = np.array(sorted(fake), dtype="<u4")
    ev = {n: {} for n in names}
    meta = {"game": code, "files": {}, "exe": None}

    def add(name, key, value=1):
        ev[name][key] = ev[name].get(key, 0) + value

    # a. exe
    if g["exe"]:
        exe = os.path.join(STEAM, g["dir"], g["exe"])
        _say(f"  {code}: reading {exe}")
        data = open(exe, "rb").read()
        name_hits = _name_hits(data, set(names))
        hash_hits = [(o, hashes[x]) for o, x in _code_hash_hits(np, data, wanted)]
        cf = _code_hash_hits(np, data, wanted_fake)
        summary = {}
        for key, hits in (("exe_name", name_hits), ("exe_hash", hash_hits)):
            iso, tab = _split_tables(hits)
            for _o, n in iso:
                add(n, key)
            for _o, n in tab:
                add(n, key + "_table")
            summary[key] = {"bones": len({n for _o, n in hits}),
                            "isolated_bones": len({n for _o, n in iso}),
                            "table_bones": len({n for _o, n in tab})}
        meta["exe"] = {"path": g["exe"], "size": len(data), **summary,
                       "control_hashes_hit": len({x for _o, x in cf}),
                       "control_of": len(fake)}
        del data
        _say(f"  {code}: exe {meta['exe']}")

    # b, e. resources read as bytes / by RE Chain Editor's parsers
    rece = _load_rece()
    counts, errors = {}, {}
    for path in _files(code):
        kind = _kind(path)
        if kind is None:
            continue
        counts[kind] = counts.get(kind, 0) + 1
        if kind == "motlist":
            continue
        try:
            if kind == "jcns":
                # inputs and outputs together; the parsed pass separates them where
                # REasy reads the version (MHRise's v21 it does not)
                data = open(path, "rb").read()
                for x in _u32_hits(np, data, wanted, aligned=True):
                    add(hashes[x], "jcns_ref")
            elif kind in ("pfb", "gpuc", "fbxskel"):
                data = open(path, "rb").read()
                strs = _strings(data)
                found = {n for n in names if n in strs}
                found |= {hashes[x] for x in _u32_hits(np, data, wanted, aligned=True)}
                for n in found:
                    add(n, kind)
            else:
                with contextlib.redirect_stdout(io.StringIO()):
                    _chain_evidence(rece, kind, path, hashes, parents, add)
        except Exception as e:                      # noqa: BLE001 - record and go on
            errors[kind] = errors.get(kind, 0) + 1
            meta.setdefault("error_samples", []).append(
                f"{os.path.basename(path)}: {type(e).__name__}: {str(e)[:120]}")

    # c, d. motions and jcns
    parsed_path = os.path.join(CACHE, "evidence", code + ".parsed.json")
    os.makedirs(os.path.dirname(parsed_path), exist_ok=True)
    r = subprocess.run(["py", "-3.15", os.path.abspath(__file__), "scan-parsed", code],
                       capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"scan-parsed {code} failed:\n{r.stdout}\n{r.stderr}")
    parsed = json.load(open(parsed_path))
    for n, e in parsed["bones"].items():
        for k, v in e.items():
            if isinstance(v, list):
                ev[n][k] = sorted(set(ev[n].get(k, [])) | set(v))
            else:
                add(n, k, v)
    meta["motions"] = parsed["meta"]["motions"]
    for k, v in parsed["meta"]["errors"].items():
        errors[k] = errors.get(k, 0) + v
    meta["error_samples"] = (meta.get("error_samples", []) + parsed["meta"]["error_samples"])[:12]
    meta["files"] = counts
    meta["errors"] = errors

    spec = spec_parts(code)
    chars = {f: {n for n, _p in bones} for f, bones in refs.items()}
    out = {"meta": meta, "bones": {}}
    for n in names:
        e = dict(ev[n])
        if n in spec:
            e["spec_part"] = spec[n]
        e["chars"] = sorted(f for f, s in chars.items() if n in s)
        e["parent"] = parents.get(n, "")
        out["bones"][n] = e
    json.dump(out, open(os.path.join(CACHE, "evidence", code + ".json"), "w"), indent=1)
    _say(f"  {code}: {len(names)} bones, files {counts}, motions {meta['motions']}, errors {errors}")


def scan_parsed(code):
    """Motions, jcns and pfb fields through REasy (Python 3.15):
    evidence/<GAME>.parsed.json."""
    g = GAMES[code]
    _refs, names, hashes, _parents = _names(code)
    sys.path.insert(0, REASY)
    if "mmh3" not in sys.modules:
        try:
            import mmh3  # noqa: F401
        except ImportError:                         # REasy's hash_util wants it
            shim = types.ModuleType("mmh3")

            def _hash(key, seed=0, signed=True):
                v = murmur3(key.encode("utf-8") if isinstance(key, str) else bytes(key), seed)
                return v - (1 << 32) if signed and v >= 1 << 31 else v
            shim.hash = _hash
            shim.mmh3_32_uintdigest = lambda key, seed=0: murmur3(bytes(key), seed)
            sys.modules["mmh3"] = shim
    with contextlib.redirect_stdout(io.StringIO()):
        from file_handlers.motion.decode import read_motlist
        from file_handlers.motion.model import Motion
        from file_handlers.jcns.decode import read_jcns
        from file_handlers.jcns.joints import JointView
        from file_handlers.jcns.rules import Enums
        from utils.type_registry import TypeRegistry
        from file_handlers.rsz.rsz_file import RszFile
        from file_handlers.rsz.plain_values import plain_value
        enums = Enums.of_game(g["enums"])
        reg = TypeRegistry(os.path.join(REASY, "resources", "data", "dumps", g["rsz"]))
    name_set = set(names)
    attach = [re.compile(x) for x in PFB_ATTACH]
    constraint = [re.compile(x) for x in PFB_CONSTRAINT]

    def walk(v):
        if isinstance(v, (str, int)) and not isinstance(v, bool):
            yield v
        elif isinstance(v, (list, tuple)):
            for x in v:
                yield from walk(x)
        elif isinstance(v, dict):
            for x in v.values():
                yield from walk(x)

    def pfb_fields(path, data):
        rsz = RszFile()
        rsz.filepath, rsz.game_version, rsz.type_registry = path, g["enums"], reg
        with contextlib.redirect_stdout(io.StringIO()):
            rsz.read(data)
        for idx, fields in rsz.parsed_elements.items():
            if not isinstance(fields, dict):
                continue
            try:
                tname = reg.get_type_info(rsz.instance_infos[idx].type_id).get("name", "?")
            except Exception:                       # noqa: BLE001
                tname = "?"
            for fname, value in fields.items():
                try:
                    pv = plain_value(value, None)
                except Exception:                   # noqa: BLE001
                    continue
                for x in walk(pv):
                    n = (x if isinstance(x, str) and x in name_set else
                         hashes.get(x & 0xFFFFFFFF) if isinstance(x, int) else None)
                    if n:
                        yield n, f"{tname}.{fname}"

    ev = {}
    meta = {"motions": 0, "errors": {}, "error_samples": []}

    def add(name, key):
        e = ev.setdefault(name, {})
        e[key] = e.get(key, 0) + 1

    for path in _files(code):
        kind = _kind(path)
        if kind not in ("motlist", "jcns", "pfb"):
            continue
        try:
            data = open(path, "rb").read()
            if kind == "pfb":
                seen = set()
                for n, field in pfb_fields(path, data):
                    if (n, field) in seen:
                        continue
                    seen.add((n, field))
                    e = ev.setdefault(n, {})
                    e.setdefault("pfb_fields", [])
                    if field not in e["pfb_fields"]:
                        e["pfb_fields"].append(field)
                    k = ("pfb_attach" if any(r.search(field) for r in attach) else
                         "pfb_constraint" if any(r.search(field) for r in constraint) else
                         "pfb_other")
                    add(n, k)
                continue
            with contextlib.redirect_stdout(io.StringIO()):
                if kind == "motlist":
                    ml = read_motlist(data)
                else:
                    view = JointView(read_jcns(data), enums)
            if kind == "jcns":
                for t in view.by_target:
                    if t[0] == "joint" and t[1] in hashes:
                        add(hashes[t[1]], "jcns_out")
                for x in view.readers:
                    if x in hashes:
                        add(hashes[x], "jcns_read")
                continue
            for e in ml.entries:
                m = e.item
                if not isinstance(m, Motion):
                    continue
                meta["motions"] += 1
                keyed, present = set(), set()
                for c in m.channels:
                    n = hashes.get(c.name_hash)
                    if n is None:
                        continue
                    present.add(n)
                    if any(t is not None and t.key_count > 1 for t in (c.rotation, c.translation, c.scale)):
                        keyed.add(n)
                if m.gpu is not None:
                    for x in m.gpu.joint_hashes:
                        if x in hashes:
                            present.add(hashes[x])
                            keyed.add(hashes[x])
                for n in present:
                    add(n, "motion")
                for n in keyed:
                    add(n, "animated")
        except Exception as e:                      # noqa: BLE001 - record and go on
            meta["errors"][kind] = meta["errors"].get(kind, 0) + 1
            meta["error_samples"].append(f"{os.path.basename(path)}: {type(e).__name__}: {str(e)[:120]}")
    meta["error_samples"] = meta["error_samples"][:6]
    json.dump({"meta": meta, "bones": ev},
              open(os.path.join(CACHE, "evidence", code + ".parsed.json"), "w"))


def _chain_evidence(rece, kind, path, hashes, parents, add):
    by_name = {v: k for k, v in hashes.items()}
    if kind == "clsp":
        f = rece["file_re_clsp"].readRECLSP(path)
        cols = getattr(f, "CollisionList", None) or getattr(f, "entryList", None) or []
        for c in cols:
            for x in (getattr(c, "jointNameHash", 0), getattr(c, "pairJointNameHash", 0)):
                if x in hashes:
                    add(hashes[x], "collider")
        return
    f = (rece["file_re_chain"].readREChain(path) if kind == "chain"
         else rece["file_re_chain2"].readREChain2(path))
    for c in f.ChainCollisionList:
        for x in (c.jointNameHash, c.pairJointNameHash):
            if x in hashes:
                add(hashes[x], "collider")
    for grp in f.ChainGroupList:
        term = hashes.get(grp.terminateNodeNameHash) or (
            grp.terminateNodeName if grp.terminateNodeName in by_name else None)
        n, k = term, grp.nodeCount
        while n and k > 0:
            add(n, "chain")
            n = parents.get(n) or None
            k -= 1


# ── build ─────────────────────────────────────────────────────────────────────

def classify(e, n_chars):
    """(category, deciding evidence), first rule that holds:

    required            an isolated exe hit, or a pfb attachment field (gpuc and
                        cloth / strands / skirt fields are authored per mod, so
                        they are recorded, not deciding)
    required            a body-chain part the motions animate
    regenerable         a jcns or a pfb constraint writes it and every character
                        has it
    physics             a chain node
    required            the motions animate it
    required            a body-chain part, in a game with no body motions sampled
    character_specific  no references and one character has it (or only a jcns
                        writes it and one character has it)
    unknown             the rest: no evidence found here, which does not
                        make a bone deletable

    build() then makes a bone with no evidence whose children are all regenerable
    regenerable (a helper's rest frame), applies the author's labels (assets/skeleton_specs/
    bone_labels.json) and makes every ancestor of a required bone required.
    """
    # a gpuc is authored per mod like a chain: recorded, not deciding
    hard = [k for k in ("exe_name", "exe_hash", "pfb_attach") if e.get(k)]
    if hard:
        return "required", hard
    part = e.get("spec_part", "")
    core = bool(part) and not part.startswith("aux:")
    if core and e.get("animated"):
        # a body-chain bone the motions drive, even where a jcns also writes it
        # (RE9's Spine_1)
        return "required", ["animated", "spec_part"]
    written = [k for k in ("jcns_out", "pfb_constraint") if e.get(k)]
    if written and len(e["chars"]) == n_chars:
        return "regenerable", written + ["all_chars"]
    if e.get("chain"):
        return "physics", ["chain"]
    if e.get("animated"):
        return "required", ["animated"]
    if core and not e.get("_motion_data"):
        return "required", ["spec_part (no motion data)"]
    # fbxskel and the exe tables only list the skeleton: recorded, not references
    refs = [k for k in ("jcns_out", "jcns_read", "jcns_ref", "pfb_constraint", "collider",
                        "motion") if e.get(k)]
    if not refs and len(e["chars"]) == 1 and n_chars > 1:
        return "character_specific", ["no_refs", "one_char"]
    if e.get("jcns_out") and len(e["chars"]) == 1 and n_chars > 1:
        return "character_specific", ["jcns_out", "one_char"]
    return "unknown", refs


_HINTS = (("physics-like name", r"chain|cloth|hair|skirt|coat|_end$|^Ribbon|^Cape|Mant|Tail"),
          ("face", r"Eye|Lid|Lip|Mouth|Jaw|Brow|Cheek|Nose|Tongue|Teeth|Facial|Face|Ear"),
          ("twist", r"Twist|_T$|_W$|Roll"),
          ("helper", r"_HJ|Offset|Driver|_SCL|_SCH|Const|Prop|Wep|Weapon|IK|Cam|LookAt"))


def hint(name):
    """A name-pattern hint for a bone the evidence left unknown: for the author's
    triage only, never used to classify."""
    return [label for label, rx in _HINTS if re.search(rx, name)]


def _labels(code, bones):
    """[(bone, label)] of assets/skeleton_specs/bone_labels.json's entries that
    apply to *code*'s bones: the author's word, over the evidence."""
    path = os.path.join(ROOT, "assets", "skeleton_specs", "bone_labels.json")
    out = []
    for lab in json.load(open(path, encoding="utf-8"))["labels"]:
        if lab["games"] and code not in lab["games"]:
            continue
        rx = re.compile(lab["pattern"])
        blocked = lab.get("unless_evidence", ())
        for n in sorted(bones):
            if not rx.search(n):
                continue
            hit = [k for k in blocked if bones[n]["evidence"].get(k)]
            if hit:
                bones[n]["label_overruled"] = {"role": lab["role"], "by": hit}
                continue
            out.append((n, lab))
    return out


def build():
    summary = {}
    for code in GAMES:
        p = os.path.join(CACHE, "evidence", code + ".json")
        if not os.path.isfile(p):
            _say(code, ": no evidence yet")
            continue
        data = json.load(open(p))
        meta = data["meta"]
        n_chars = len(GAMES[code]["chars"])
        # motion data counts when the sampled motions drive the body (MHRise's
        # local motions are facial only)
        has_motion = any(e.get("motion") and e.get("spec_part", "aux:").split(":")[0] != "aux"
                         for e in data["bones"].values())
        bones = {}
        for n, e in sorted(data["bones"].items()):
            e = dict(e)
            e["_motion_data"] = has_motion
            cat, why = classify(e, n_chars)
            ev = {k: v for k, v in e.items() if k != "_motion_data"}
            bones[n] = {"category": cat, "because": why, "evidence": ev}
        # A helper's rest frame: RE9's `X_Offset` has the jcns-driven `X` as its only
        # child and is never in a jcns itself -- the constraint moves the child
        # against it.  A bone with no evidence of its own whose children are all
        # regenerable is part of that helper.
        children = {}
        for n, e in data["bones"].items():
            children.setdefault(e.get("parent", ""), []).append(n)
        changed = True
        while changed:                              # deepest first, however nested
            changed = False
            for n in sorted(bones):
                kids = children.get(n, [])
                if (bones[n]["category"] in ("unknown", "character_specific") and kids
                        and all(bones[k]["category"] == "regenerable" for k in kids)):
                    bones[n]["category"] = "regenerable"
                    bones[n]["because"] = ["rest_frame_of_regenerable"]
                    changed = True
        for n, lab in _labels(code, bones):
            bones[n]["category"] = lab["category"]
            bones[n]["because"] = ["author: " + lab["role"]]
            bones[n]["note"] = lab["note"]
        # A bone the skeleton needs keeps its parents: deleting one breaks the
        # child's hierarchy (DMC5's and MHRise's root and Cog have no evidence).
        parents = {n: e.get("parent", "") for n, e in data["bones"].items()}
        for n in sorted(bones):
            if bones[n]["category"] != "required":
                continue
            p = parents.get(n)
            while p in bones:
                if bones[p]["category"] in ("unknown", "character_specific", "regenerable"):
                    b = bones[p]["because"]
                    if b and b[0].startswith("author: "):
                        bones[p]["label_overruled"] = {"role": bones[p]["because"][0][8:],
                                                       "by": ["ancestor_of_required"]}
                    bones[p]["category"] = "required"
                    bones[p]["because"] = ["ancestor_of_required"]
                p = parents.get(p)
        for n, b in bones.items():
            if b["category"] == "unknown" and hint(n):
                b["hint"] = hint(n)
        cats = {}
        for b in bones.values():
            cats[b["category"]] = cats.get(b["category"], 0) + 1
        summary[code] = cats
        out = {"format": 1, "note": "generated by scripts/bone_census.py; see its docstring",
               "game": code,
               "sources": {"exe": meta.get("exe") or "no exe on the census machine",
                           "files": meta.get("files", {}), "motions": meta.get("motions", 0),
                           "parse_errors": meta.get("errors", {})},
               "counts": cats, "bones": bones}
        path = os.path.join(ROOT, "assets", "skeleton_specs", code.lower() + "_bones.json")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(out, fh, indent=1, sort_keys=True, ensure_ascii=False)
            fh.write("\n")
        _say(f"{code}: {cats}")
    return summary


def main(argv):
    if not argv:
        raise SystemExit(__doc__)
    stage, games = argv[0], [g.upper() for g in argv[1:]] or list(GAMES)
    os.makedirs(CACHE, exist_ok=True)
    if stage == "extract":
        for g in games:
            extract(g)
    elif stage == "scan":
        for g in games:
            scan(g)
    elif stage == "scan-parsed":
        for g in games:
            scan_parsed(g)
    elif stage == "build":
        build()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
