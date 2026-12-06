"""
Dev-only (scripts/ is not in release zips): turn survey_mdf_slots.py's records into the two
shipped tables for one game:

  assets/<game>/vanilla_slot_defaults.json
      Every slot type vanilla uses, how often, and its vanilla default texture --
      the most common systems/rendering/Null* or engine-library binding. Where a
      master material consistently picks a *different* default than the slot's
      overall one, that mmtr is listed under "by_mmtr" (measured on MHWS:
      per-mmtr majority covers 91-100% of default bindings, vs 83-100% for the
      slot-wide one -- e.g. EmissiveMap 87% -> 97%). "seen" lists every default
      the slot uses at least MMTR_MIN_N times.

  assets/<game>/suffix_slot_map.json
      Texture filename suffix -> the slot vanilla binds it to, kept only where
      the suffix is unambiguous (purity >= 0.75 over >= 20 asset bindings).
      Measured on what a mod resembles: character/equipment materials only
      (SUFFIX_SCOPE), library textures excluded. Over the whole game MHWS's
      _ALBD is only 43% BaseDielectricMap -- the shared Megascans detail sets are
      _ALBD too -- and 98.6% within that scope. Null/engine textures are
      excluded, they say nothing about naming.

Usage:
    python scripts/build_slot_survey.py <records.json> <game>
"""
import collections as C
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIN_SUFFIX_N, MIN_PURITY = 20, 0.75
MMTR_MIN_N = 3          # an mmtr override needs this many bindings behind it
SUFFIX_SCOPE = {        # mdf path prefixes (no natives/STM/) that a mod looks like
    "mhws": ("art/model/character", "art/model/item"),
    "mhrs": ("player/", "otomo/"),
    "re9":  ("character/",),
    "re4":  ("_chainsaw/character/",),
    "oni":  ("art/model/character",),
}

sys.path.insert(0, ROOT)
try:
    from core.tex_suffix import suffix   # noqa: E402 -- the addon's own lookup, so they agree
except ImportError:
    # core/tex_suffix.py lives on the parked feat/texture-recognition branch.
    # Same rule, inlined, so main can still rebuild vanilla_slot_defaults.json.
    def suffix(q):
        toks = re.sub(r"\.tex(\.\d+)?$", "", q.rsplit("/", 1)[-1].lower()).split("_")
        if len(toks) < 2:
            return None
        last = toks[-1]
        if re.fullmatch(r"msk\d?|\d+", last) and len(toks) >= 3 and not re.fullmatch(r"\d+", toks[-2]):
            return f"{toks[-2]}_{last}"
        return last


def is_default(q):
    # .tex only: a render target (.rtex) under MasterMaterial/ is not a texture
    # anything could write into a binding (MHRS's vfx/hamon.rtex).
    return q.endswith(".tex") and (q.startswith("systems/rendering/null") or q.startswith("mastermaterial/textures/")
            or q.startswith("re_engine_library/") or q.startswith("_chainsaw/mastermaterial/textures/")
            or q.startswith("materialshader/textures/")
            # ONI keeps its own nulls here (Null_STCM, Null_CVT, NullBlack_Alpha_MSK4 ...)
            or q.startswith("materialshader/texture/nulltexture/"))


def is_engine(q):
    return is_default(q) or q.startswith("systems/") or q.startswith("@") or q.endswith(".rtex")


def main(records_path, game):
    recs = json.load(open(records_path, encoding="utf-8"))["records"]
    uses = C.Counter()
    defaults = C.defaultdict(C.Counter)
    by_mmtr = C.defaultdict(lambda: C.defaultdict(C.Counter))
    sfx = C.defaultdict(C.Counter)
    case = {}                                       # lowercase -> as written in vanilla
    scope = SUFFIX_SCOPE.get(game, ("",))
    for r in recs:
        mm = r["mmtr"].lower()
        mdf = r["mdf"].lower().removeprefix("natives/stm/")
        in_scope = mdf.startswith(scope)
        for t, p in r["tex"]:
            q = p.lower()
            case.setdefault(q, p)
            uses[t] += 1
            if is_default(q):
                defaults[t][q] += 1
                by_mmtr[t][mm][q] += 1
            elif q and in_scope and not is_engine(q) and "library" not in q:
                s = suffix(q)
                if s:
                    sfx[s][t] += 1

    slots = {}
    for t, n in sorted(uses.items()):
        entry = {"uses": n}
        if defaults[t]:
            top, c = defaults[t].most_common(1)[0]
            entry["default"] = case[top]
            entry["default_share"] = round(c / sum(defaults[t].values()), 3)
            # Every default vanilla really uses here (>= MMTR_MIN_N times): a binding
            # already on one of these was a vanilla choice and is left alone.
            entry["seen"] = sorted(case[q] for q, n in defaults[t].items() if n >= MMTR_MIN_N)
            over = {}
            for mm, d in sorted(by_mmtr[t].items()):
                mtop, mc = d.most_common(1)[0]
                if mtop != top and mc >= MMTR_MIN_N and mc / sum(d.values()) > 0.5:
                    over[mm] = case[mtop]
            if over:
                entry["by_mmtr"] = over
        slots[t] = entry

    suffix_map = {}
    for s, d in sorted(sfx.items()):
        n = sum(d.values())
        t, c = d.most_common(1)[0]
        if n >= MIN_SUFFIX_N and c / n >= MIN_PURITY:
            suffix_map[s] = {"slot": t, "purity": round(c / n, 3), "n": n}

    out_dir = os.path.join(ROOT, "assets", game)
    meta = {"source": "vanilla .mdf2 survey", "materials": len(recs),
            "mmtrs": len({r["mmtr"].lower() for r in recs})}
    with open(os.path.join(out_dir, "vanilla_slot_defaults.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "slots": slots}, f, ensure_ascii=False, indent=1, sort_keys=True)
    with open(os.path.join(out_dir, "suffix_slot_map.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "suffixes": suffix_map}, f, ensure_ascii=False, indent=1, sort_keys=True)
    n_over = sum(len(v.get("by_mmtr", {})) for v in slots.values())
    print(f"{game}: {len(slots)} slot types ({sum(1 for v in slots.values() if 'default' in v)} with a "
          f"default, {n_over} mmtr overrides), {len(suffix_map)} unambiguous suffixes")


if __name__ == "__main__":
    main(*sys.argv[1:3])
