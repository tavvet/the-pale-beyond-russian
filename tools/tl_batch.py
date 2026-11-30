"""Split translation units into batches for translators, in story order, cut at scene (knot) borders.

usage: tl_batch.py <work/tl dir> <translation dir> [--chars 5000] [--seed poc_ru.json]

Reads  <tl>/units.json, <translation>/names.json
Writes <tl>/batches/bNNNN.json  {"batch", "knots", "units": [unit...]}
       <tl>/done/seed.json      {unit key: russian}  -- already known translations (names, seed TM)
Dev/debug units go into the last batches.
"""
import json
import os
import sys

tl_dir, tr_dir = sys.argv[1:3]
chars = int(sys.argv[sys.argv.index("--chars") + 1]) if "--chars" in sys.argv else 5000
# --keep-through bNNNN: keep batch files up to bNNNN (already translated) untouched, re-cut everything
# not yet translated into new batches numbered after it
keep_through = int(sys.argv[sys.argv.index("--keep-through") + 1][1:]) if "--keep-through" in sys.argv else 0
seed_tm = json.load(open(sys.argv[sys.argv.index("--seed") + 1], encoding="utf-8")) if "--seed" in sys.argv else {}

units = json.load(open(os.path.join(tl_dir, "units.json"), encoding="utf-8"))
names = json.load(open(os.path.join(tr_dir, "names.json"), encoding="utf-8"))
os.makedirs(os.path.join(tl_dir, "batches"), exist_ok=True)
os.makedirs(os.path.join(tl_dir, "done"), exist_ok=True)

seed = {}
for u in units:
    if u["en"] in names:
        seed[u["k"]] = names[u["en"]]
    elif u["en"] in seed_tm and u["g"] in ("", "m"):  # seed translations were written for player/narration/captain
        seed[u["k"]] = seed_tm[u["en"]]
if keep_through:
    old_seed = json.load(open(os.path.join(tl_dir, "done", "seed.json"), encoding="utf-8"))
    seed = {**seed, **old_seed}
json.dump(seed, open(os.path.join(tl_dir, "done", "seed.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)

translated = set(seed)
if keep_through:
    import glob
    for p in glob.glob(os.path.join(tl_dir, "done", "b*.json")):
        translated |= set(json.load(open(p, encoding="utf-8")))
    for p in glob.glob(os.path.join(tl_dir, "batches", "b*.json")):
        if int(os.path.basename(p)[1:5]) > keep_through:
            os.remove(p)
todo = [u for u in units if u["k"] not in translated]
ordered = [u for u in todo if not u["dev"]] + [u for u in todo if u["dev"]]

batches, cur, size, last_knot = [], [], 0, None
for u in ordered:
    # cut at a knot border once the batch is big enough, or hard-cut at 1.6x
    if cur and ((u["knot"] != last_knot and size >= chars) or size >= chars * 1.6):
        batches.append(cur)
        cur, size = [], 0
    cur.append(u)
    size += len(u["en"])
    last_knot = u["knot"]
if cur:
    batches.append(cur)

for i, b in enumerate(batches, keep_through + 1):
    name = f"b{i:04d}"
    knots = list(dict.fromkeys(u["knot"] for u in b))
    json.dump({"batch": name, "knots": knots, "units": b},
              open(os.path.join(tl_dir, "batches", name + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)

print(f"seeded: {len(seed)}  to translate: {len(todo)}  batches: {len(batches)}  "
      f"(avg {sum(len(u['en']) for u in todo) // max(1, len(batches))} chars)  dev batches start at "
      f"b{next((i for i, b in enumerate(batches, keep_through + 1) if b[0]['dev']), 0):04d}")
