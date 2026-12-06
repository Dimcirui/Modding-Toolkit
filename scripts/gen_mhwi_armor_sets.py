"""Generate assets/mhwi/armor_sets/mhwi_armor_sets.json from armor_list_summary.md"""
import json
import os

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MD_PATH   = os.path.join(REPO_ROOT, "armor_list_summary.md")
OUT_PATH  = os.path.join(REPO_ROOT, "assets", "mhwi", "armor_sets", "mhwi_armor_sets.json")


def classify_rank(variants_str):
    variants = [v.strip() for v in variants_str.split('/')]
    return "MR" if all(v.upper().startswith('MR') for v in variants) else "HR"


def variant_label(variants_str):
    variants = [v.strip() for v in variants_str.split('/')]
    labels = [v for v in variants if v.lower() != 'base']
    return "/".join(labels) if labels else ""


def main():
    armor_sets = []
    with open(MD_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line.startswith('|') or line.startswith('| :') or '模型编码' in line:
                continue
            parts = [p.strip() for p in line.strip('|').split('|')]
            if len(parts) < 4:
                continue
            model_id, mask, variants_str, name = parts[0], parts[1], parts[2], parts[3]
            armor_sets.append({
                "id":            model_id,
                "name":          name,
                "variant_label": variant_label(variants_str),
                "rank":          classify_rank(variants_str),
                "mask":          mask,
            })

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump({"armor_sets": armor_sets}, f, ensure_ascii=False, indent=2)
    print(f"Generated {len(armor_sets)} entries -> {OUT_PATH}")


if __name__ == "__main__":
    main()
