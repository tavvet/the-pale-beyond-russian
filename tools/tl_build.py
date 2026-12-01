"""Assemble the Russian Ink story from all translated batches.

usage: tl_build.py <original ink json> <work/tl dir> <out ru.json>

Merges <tl>/done/*.json (seed.json first, then batches in name order; later wins), maps every
Ink run to its unit's translation, applies with ink_lines.apply (which re-validates each run and
fits it into the run's fixed slot pattern), then checks the result keeps the original structure.
Writes <tl>/build_report.json with apply errors and coverage.
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import ink_lines  # noqa: E402

orig_path, tl_dir, out_path = sys.argv[1:4]
units = {u["k"]: u for u in json.load(open(os.path.join(tl_dir, "units.json"), encoding="utf-8"))}
run_map = json.load(open(os.path.join(tl_dir, "runs.json"), encoding="utf-8"))

tm = {}
files = sorted(glob.glob(os.path.join(tl_dir, "done", "*.json")), key=lambda p: (not p.endswith("seed.json"), p))
for p in files:
    tm.update(json.load(open(p, encoding="utf-8")))

mapping = {"#" + rid: tm[k] for rid, k in run_map.items() if k in tm}
# per-run overrides for shared units whose correct Russian depends on the context
# (e.g. the glue words "is"/"was" after a feminine, neuter or masculine noun): {"#<run id>": "..."}
ov_path = os.path.join(tl_dir, "overrides.json")
if os.path.exists(ov_path):
    overrides = {k: v for k, v in json.load(open(ov_path, encoding="utf-8")).items() if k.startswith("#")}
    unknown = [k for k in overrides if k[1:] not in run_map]
    assert not unknown, f"overrides for unknown runs: {unknown}"
    mapping.update(overrides)
raw = open(orig_path, encoding="utf-8-sig").read()
story = json.loads(raw)
# display text built inside Ink functions (week logs, item descriptions…): "logic" runs, which are not
# translation units; translated per run id (tools/tl_logic.py build -> ink_logic.json)
logic_path = os.path.join(tl_dir, "ink_logic.json")
if os.path.exists(logic_path):
    logic = json.load(open(logic_path, encoding="utf-8"))
    kinds = {r.id: r.kind for r in ink_lines.collect(json.loads(raw))}
    bad = [k for k in logic if kinds.get(k[1:]) != "logic"]
    assert not bad, f"ink_logic.json: runs missing or not logic: {bad[:5]}"
    mapping.update(logic)
    import tl_logic  # noqa: E402
    plain = frozenset(k[1:] for k in logic if tl_logic.plain_run(k[1:]))
else:
    plain = frozenset()
stats, errors = ink_lines.apply(story, mapping, plain)


def same_structure(a, b):
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(same_structure(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        if list(a.keys()) == ["VAR?"]:
            return isinstance(b, dict) and list(b.keys()) == ["VAR?"]
        return isinstance(b, dict) and a.keys() == b.keys() and all(same_structure(a[k], b[k]) for k in a)
    if isinstance(a, str) and a.startswith("^"):
        return isinstance(b, str) and b.startswith("^")
    return a == b


assert same_structure(json.loads(raw), story), "structure changed!"
with open(out_path, "w", encoding="utf-8") as f:
    f.write(json.dumps(story, ensure_ascii=False, separators=(",", ":")))

total_units = sum(1 for u in units.values() if not u["dev"])
done_units = sum(1 for k, u in units.items() if not u["dev"] and k in tm)
words_total = sum(len(u["en"].split()) for u in units.values() if not u["dev"])
words_done = sum(len(u["en"].split()) for k, u in units.items() if not u["dev"] and k in tm)
report = {"units_done": done_units, "units_total": total_units, "words_done": words_done,
          "words_total": words_total, "runs_applied": stats["applied"], "apply_errors": errors}
json.dump(report, open(os.path.join(tl_dir, "build_report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"units {done_units}/{total_units} ({100 * words_done / words_total:.1f}% of words), runs applied "
      f"{stats['applied']}, apply errors {stats['errors']} -> {out_path}")
for e in errors[:20]:
    print("  ERR", e["id"][:60], e["errors"], "|", e["src"][:60], "=>", e["dst"][:60])
