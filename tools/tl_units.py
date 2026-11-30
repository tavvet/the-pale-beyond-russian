"""Publish translation units without the game's English text, and restore them from your own copy.

The repository must not contain the game script, so units.json (which holds every English line) is
kept out of git. Instead we publish units_meta.json — the same records without "en"/"prev"/"next" —
plus runs.json (Ink run id -> unit key). Every unit's English text is exactly the template of the
Ink runs mapped to it, so it can be rebuilt from the story file extracted from a legally owned game.

  tl_units.py strip     <work/tl dir>                    units.json -> units_meta.json
  tl_units.py rehydrate <original ink json> <work/tl dir>  units_meta.json + runs.json -> units.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import ink_lines  # noqa: E402

TEXT_FIELDS = ("en", "prev", "next")


def strip(tl_dir):
    units = json.load(open(os.path.join(tl_dir, "units.json"), encoding="utf-8"))
    meta = [{k: v for k, v in u.items() if k not in TEXT_FIELDS} for u in units]
    json.dump(meta, open(os.path.join(tl_dir, "units_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"units_meta.json: {len(meta)} units (English text removed)")


def rehydrate(story_path, tl_dir):
    meta = json.load(open(os.path.join(tl_dir, "units_meta.json"), encoding="utf-8"))
    run_map = json.load(open(os.path.join(tl_dir, "runs.json"), encoding="utf-8"))
    story = json.load(open(story_path, encoding="utf-8-sig"))
    # same run order as tl_extract.py: every non-logic run, prev/next taken from neighbours in that order
    runs = [r for r in ink_lines.collect(story) if r.kind != "logic"]
    first = {}
    for i, r in enumerate(runs):
        k = run_map.get(r.id)
        if k and k not in first:
            first[k] = (r.template(), runs[i - 1].template() if i else "",
                        runs[i + 1].template() if i + 1 < len(runs) else "")
    missing = [u["k"] for u in meta if u["k"] not in first]
    if missing:
        sys.exit(f"{len(missing)} units have no run in this story (different game version?), e.g. {missing[:5]}")
    units = []
    for u in meta:
        en, prev, nxt = first[u["k"]]
        units.append({"k": u["k"], "en": en, "g": u["g"], "spk": u["spk"], "kind": u["kind"], "knot": u["knot"],
                      "prev": prev[:160], "next": nxt[:160], "n": u["n"], "dev": u["dev"]})
    json.dump(units, open(os.path.join(tl_dir, "units.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"units.json: {len(units)} units restored from {story_path}")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "strip":
        strip(sys.argv[2])
    elif len(sys.argv) == 4 and sys.argv[1] == "rehydrate":
        rehydrate(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)
