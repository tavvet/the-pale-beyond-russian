"""Build translation units from the compiled Ink story.

usage: tl_extract.py <ink json> <glossary/speakers.json> <out dir>

A unit is one English line template + the grammatical gender of its speaker (Russian past tense
and short adjectives agree with the speaker: "I saw" = "я видел" / "я видела"). Every Ink run
(see ink_lines.py) maps to exactly one unit; identical lines with the same speaker gender share it.

Unit keys (u00000…) are positional: once translation has started, do NOT re-run this script
without migrating work/tl/done/*.json by (en, g) — fix speaker genders directly in units.json instead.

Writes:
  units.json   [{k, en, g, spk, kind, knot, prev, next, n, dev}]   in story order
  runs.json    {run id: unit key}  (used by tl_build.py to emit per-run translations)
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
import ink_lines  # noqa: E402

story_path, speakers_path, out_dir = sys.argv[1:4]
os.makedirs(out_dir, exist_ok=True)
speakers = {k: v for k, v in json.load(open(speakers_path, encoding="utf-8")).items() if isinstance(v, dict)}  # var/literal -> {"name":..., "g": "m"|"f"|"?"}

story = json.load(open(story_path, encoding="utf-8-sig"))
runs = [r for r in ink_lines.collect(story) if r.kind != "logic"]

SPK_VAR = re.compile(r"^\s*\{([A-Za-z0-9_]+)\}\s*:")
SPK_LIT = re.compile(r"^\s*([A-Z][A-Za-z'. -]{1,25}):")
SPK_ONLY = re.compile(r"^\s*(\{[A-Za-z0-9_]+\}|[A-Z][A-Za-z'. -]{1,25}):\s*$")
DEV_KNOT = re.compile(r"debug|test|stub|example|template|scratch|prefab", re.I)


def speaker_of(t):
    m = SPK_VAR.match(t)
    if m:
        return m.group(1)
    m = SPK_LIT.match(t)
    if m and m.group(1) != "Player":
        return m.group(1)
    if t.lstrip().startswith("Player:"):
        return "Player"
    return None


def translatable(r):
    disp, _ = ink_lines.split_meta(r.template())
    return bool(re.search(r"[A-Za-z]", disp))


units, by_key, run_map = [], {}, {}
prev_t = ""
for i, r in enumerate(runs):
    t = r.template()
    knot = r.id.split("/")[0].split("@")[0]
    spk = speaker_of(t)
    if spk is None and SPK_ONLY.match(prev_t):  # fragment continuing a "Name:   " run
        spk = speaker_of(prev_t)
    nxt = runs[i + 1].template() if i + 1 < len(runs) else ""
    this_prev = prev_t
    prev_t = t
    if r.debug or not translatable(r):
        continue
    info = speakers.get(spk, {}) if spk else {}
    g = info.get("g", "") if spk not in (None, "Player") else ""
    key = (t, g)
    if key not in by_key:
        u = {"k": f"u{len(units):05d}", "en": t, "g": g, "spk": info.get("name", spk or ""),
             "kind": r.kind, "knot": knot, "prev": this_prev[:160], "next": nxt[:160], "n": 0,
             "dev": bool(DEV_KNOT.search(knot)) or bool(re.match(r"^\s*(ERROR|DEBUG|TEST|Prefab Name|Editor)\b", t))}
        by_key[key] = u
        units.append(u)
    u = by_key[key]
    u["n"] += 1
    run_map[r.id] = u["k"]

if "--keep-keys" in sys.argv:
    # stable re-extraction: reuse keys of an earlier units.json by (en, g); new units get fresh keys
    # after the old maximum and go after the old units (story order among themselves)
    old = json.load(open(sys.argv[sys.argv.index("--keep-keys") + 1], encoding="utf-8"))
    old_key = {(u["en"], u["g"]): u["k"] for u in old}
    old_order = {u["k"]: i for i, u in enumerate(old)}
    nxt_num = max(int(u["k"][1:]) for u in old) + 1
    remap = {}
    for u in units:
        k = old_key.get((u["en"], u["g"]))
        if k is None:
            k = f"u{nxt_num:05d}"
            nxt_num += 1
        remap[u["k"]] = k
        u["k"] = k
    run_map = {rid: remap[k] for rid, k in run_map.items()}
    units.sort(key=lambda u: (u["k"] not in old_order, old_order.get(u["k"], 0)))
    lost = set(old_order) - {u["k"] for u in units}
    print(f"kept {len(units) - sum(1 for u in units if u['k'] not in old_order)} old keys, "
          f"{sum(1 for u in units if u['k'] not in old_order)} new units, {len(lost)} old keys no longer present")

json.dump(units, open(os.path.join(out_dir, "units.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
json.dump(run_map, open(os.path.join(out_dir, "runs.json"), "w", encoding="utf-8"), ensure_ascii=False)
words = sum(len(u["en"].split()) for u in units if not u["dev"])
print(f"runs: {len(run_map)}  units: {len(units)}  (dev: {sum(u['dev'] for u in units)})  words (non-dev): {words}")
print("by gender:", {g: sum(1 for u in units if u['g'] == g) for g in ('m', 'f', '?', '')})
unknown = sorted({u['spk'] for u in units if u['spk'] and u['spk'] not in [v.get('name') for v in speakers.values()] and u['spk'] != 'Player'})
print("speakers without entry:", unknown[:40])
