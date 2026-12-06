"""Write the armor packs' vanilla .chain2 / .clsp / .jcns / .gpuc slots, read off the games' pak lists.

Usage:
    python scripts/build_vanilla_slots.py [lists_dir]

A slot is a file the vanilla part ships: its prefab references it, so a mod's file of
that name is loaded and any other name is not.  The lists are REasy's
(resources/data/lists/<GAME>_STM.list, lower-case paths).

MHWS -- assets/mhws/armor_sets/mhws_armor_sets.json, per variant (male and female
models differ), under ``variants.<v>``:

    "chain2": ["2", "5"]          parts with <model id><part>.chain2.14
    "clsp": ["2"]                 parts with <model id><part>.clsp.3
    "gpuc": ["2"]                 parts with <model id><part>.gpuc.241111760
    "jcns": {"2": ["", "_BS"]}    each part's jcns names, <model id><part><suffix>.jcns.102

A variant whose model id the list does not know gets none of these keys, and the
exporter falls back to the armor set's own parts_file_types for its chain2 / clsp /
gpuc.  (The armor-level table was wrong for 512 parts' chain2: one armor's variants
differ, e.g. Doshaguma alpha female ships no chain2, its beta one per part.)
The list is lower case; a suffix's case is taken from dtlnor's older list where that has the file
(only cosmetic -- the game's paths are not case sensitive).

MHRS -- assets/mhrs/armor_sets/mhrs_armor_sets.json, per armor set:

    "jcns": {"f": {"wst": ["_drv"]}}    <g>_<part><id><suffix>.jcns.21

MHRS has no .gpuc.

RE9 / Onimusha / RE4 -- assets/vanilla_slots/<game>.json, read by the scheme
exporters (core/scheme_batch_export.py, games/re4/batch_export.py).  Their scheme
files stay as they are (RE4's are hand-formatted); this table maps a mesh's file
name to the .jcns / .gpuc beside it, natives-relative:

    {"ch0100_09_00": {"jcns": ["stm/character/ch/ch01/0100/09/00/ch0100_09_00.jcns.35"]}}

A file belongs to the mesh whose name it starts with (exactly, or followed by "_"),
the longest one when several do -- RE4 keeps them beside its chains, not its meshes.
"""
import collections
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# default: a REasy checkout one level above this repo's folder of checkouts
LISTS = (sys.argv[1] if len(sys.argv) > 1 else
         os.path.join(os.path.dirname(os.path.dirname(ROOT)), "REasy-src", "resources", "data", "lists"))
OLD_MHWS_LIST = r"E:\Data\MODTools\RE9\REE PAK\ree-pak-tools\filelist\MHWs_STM_Release_MOD.list"


def _lines(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            yield line.strip()


def _write(path, data, indent, trailing):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, indent=indent, ensure_ascii=False) + ("\n" if trailing else ""))


def build_mhws():
    pat = re.compile(r"natives/stm/art/model/character/ch0\d/\S*/(\d)/"
                     r"(ch0\d_\d{3}_\d{3})(\d)(\w*)\.(gpuc|jcns|chain2|clsp)\.(\d+)$", re.I)
    case = {}
    if os.path.isfile(OLD_MHWS_LIST):
        for line in _lines(OLD_MHWS_LIST):
            m = pat.match(line)
            if m and m.group(5).lower() == "jcns":
                case[(m.group(2).lower(), m.group(3), m.group(4).lower())] = m.group(4)
    known = set()
    model_pat = re.compile(r"natives/stm/art/model/character/ch0\d/\S*/(ch0\d_\d{3}_\d{3})\d\w*\.mesh\.\d+$")
    gpuc, jcns = set(), collections.defaultdict(set)
    phys = {"chain2": set(), "clsp": set()}
    for line in _lines(os.path.join(LISTS, "MHWS_STM.list")):
        m = model_pat.match(line)
        if m:
            known.add(m.group(1).lower())
        m = pat.match(line)
        if not m or m.group(1) != m.group(3):
            continue
        _f, model, part, suffix, kind, ver = m.groups()
        model = model.lower()
        if kind == "gpuc" and ver == "241111760" and not suffix:
            gpuc.add((model, part))
        elif kind in phys and ver == {"chain2": "14", "clsp": "3"}[kind] and not suffix:
            phys[kind].add((model, part))
        elif kind == "jcns" and ver == "102":
            jcns[(model, part)].add(case.get((model, part, suffix.lower()), suffix))

    path = os.path.join(ROOT, "assets", "mhws", "armor_sets", "mhws_armor_sets.json")
    data = json.load(open(path, encoding="utf-8"))
    n_c = n_g = n_j = unknown = 0
    for armor in data["armor_sets"]:
        for vd in armor.get("variants", {}).values():
            for key in ("chain2", "clsp", "gpuc", "jcns"):
                vd.pop(key, None)
            model = vd["armor_id"].lower()
            if model not in known:
                unknown += 1
                continue
            for kind, have in phys.items():
                vd[kind] = [p for p in "12345" if (model, p) in have]
            vd["gpuc"] = [p for p in "12345" if (model, p) in gpuc]
            names = {p: sorted(jcns[(model, p)], key=lambda s: (s != "", s.lower()))
                     for p in "12345" if jcns.get((model, p))}
            if names:
                vd["jcns"] = names
            n_c += len(vd["chain2"])
            n_g += len(vd["gpuc"])
            n_j += sum(len(v) for v in names.values())
    _write(path, data, 4, False)
    print(f"MHWS: chain2 slots {n_c}, gpuc slots {n_g}, jcns slots {n_j}, variants not in the list {unknown}")


def build_mhrs():
    pat = re.compile(r"natives/stm/player/mod/([fm])/pl(\w+)/\1_([a-z]+)\2(\w*)\.jcns\.21$")
    jcns = collections.defaultdict(set)
    for line in _lines(os.path.join(LISTS, "MHR_STM.list")):
        m = pat.match(line)
        if m:
            g, code, part, suffix = m.groups()
            jcns[(code, g, part)].add(suffix)
    path = os.path.join(ROOT, "assets", "mhrs", "armor_sets", "mhrs_armor_sets.json")
    data = json.load(open(path, encoding="utf-8"))
    n = 0
    for armor in data["armor_sets"]:
        armor.pop("jcns", None)
        out = {}
        for (code, g, part), names in sorted(jcns.items()):
            if code == armor["id"]:
                out.setdefault(g, {})[part] = sorted(names, key=lambda s: (s != "", s))
                n += len(names)
        if out:
            armor["jcns"] = out
    _write(path, data, 2, True)
    print(f"MHRS: jcns slots {n} (of {sum(len(v) for v in jcns.values())} in the list)")


#: game -> (list, character root, jcns version, gpuc version)
SCHEME_GAMES = {
    "re9": ("RE9_STM.list", "natives/stm/character/", "35", "250925365"),
    "oni": ("ONIWOTS_STM.list", "natives/stm/art/model/character/", "36", "260209505"),
    "re4": ("RE4_STM.list", "natives/stm/_chainsaw/character/", "22", "221108868"),
}


def build_scheme_tables():
    out_dir = os.path.join(ROOT, "assets", "vanilla_slots")
    os.makedirs(out_dir, exist_ok=True)
    for game, (list_name, root, jcns_ver, gpuc_ver) in SCHEME_GAMES.items():
        stems, files = set(), []
        for line in _lines(os.path.join(LISTS, list_name)):
            if not line.startswith(root):
                continue
            parts = line.rsplit("/", 1)[1].split(".")
            if len(parts) < 3:
                continue
            stem, ext, ver = parts[0], parts[-2], parts[-1]
            if ext == "mesh":
                stems.add(stem)
            elif (ext, ver) in (("jcns", jcns_ver), ("gpuc", gpuc_ver)):
                files.append((stem, ext, line[len("natives/"):]))
        table = collections.defaultdict(lambda: collections.defaultdict(list))
        for stem, ext, path in files:
            owners = [s for s in stems if stem == s or stem.startswith(s + "_")]
            if owners:
                table[max(owners, key=len)][ext].append(path)
        data = {m: {k: sorted(v) for k, v in sorted(t.items())} for m, t in sorted(table.items())}
        _write(os.path.join(out_dir, f"{game}.json"), data, 2, True)
        print(f"{game}: {len(data)} meshes with jcns/gpuc, "
              f"{sum(len(v) for t in data.values() for v in t.values())} files")


if __name__ == "__main__":
    build_mhws()
    build_mhrs()
    build_scheme_tables()
