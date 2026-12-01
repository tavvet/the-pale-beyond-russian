"""Display text that Ink builds inside functions ("logic" runs: week logs, item descriptions, title cards).

Such strings sit in str…/str blocks that are returned or passed to functions, so ink_lines treats them
as logic (never translated by template). They are translated per run id instead.

  tl_logic.py check <ink.json> <en.json> <ru.json>
  tl_logic.py build <ink.json> <work/tl dir>                  -> <work/tl>/ink_logic.json
  tl_logic.py show  <ink.json> <work/tl dir>                  run id, English, Russian (tab-separated) for proofreading

To fix a translation without the local en/ru lists, edit work/tl/ink_logic.json directly; tl_build.py re-checks it.

en.json: [{"n": 1, "en": "...", "ids": ["<run id>", ...], ...}] — English, local only (work/tl/logic/, gitignored)
ru.json: {"<n>": "<русский>"}
ink_logic.json: {"#<run id>": "<русский>"} — committed; tl_build.py applies it on top of the batches
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
import ink_lines  # noqa: E402

# MIDWEEKLOG entries are joined with '%' and split by the game (EndOfWeekScoreCardManager.MidWeekLogs)
FORBIDDEN = "%\n"
# functions whose result the code shows as is (CrewManifestFrontEndManager.InspectItemInManifest /
# ItemResourceBenefitString: only ResourceIcons.ParseResources), so ';' etc. are plain text, not a meta tail
NO_META_FNS = {"GetItemFlavourText", "GetItemResourceBenefit"}


def plain_run(rid):
    """run id of a function in NO_META_FNS (ids look like GetItemFlavourText/12/b@4)"""
    return re.split(r"[/@.]", rid, 1)[0] in NO_META_FNS


def load_runs(ink_path):
    story = json.load(open(ink_path, encoding="utf-8-sig"))
    return {r.id: r for r in ink_lines.collect(story)}


def check(runs, en, ru):
    errors, warns = [], []
    for e in en:
        n = str(e["n"])
        if n not in ru:
            errors.append(f"{n}: missing")
            continue
        dst = ru[n]
        for c in FORBIDDEN:
            if c in dst:
                errors.append(f"{n}: forbidden character {c!r}")
        for rid in e["ids"]:
            r = runs.get(rid)
            if r is None:
                errors.append(f"{n}: unknown run {rid}")
                continue
            src = r.template()
            if src != e["en"]:
                errors.append(f"{n}: run {rid} text differs from en")
                continue
            errs = ink_lines.check_translation(src, dst, meta=not plain_run(rid))
            if not errs:
                try:
                    ink_lines.fit(r, dst)
                except ValueError as ex:
                    errs = [str(ex)]
            errors += [f"{n}: {x}" for x in errs]
        disp = re.sub(r"<[^>]+>|\{[A-Za-z0-9_]+\}", "", dst)
        if not any(plain_run(rid) for rid in e["ids"]):
            disp, _ = ink_lines.split_meta(disp)
        if re.search(r"[A-Za-z]{3,}", disp):
            warns.append(f"{n}: latin letters left: {dst[:80]!r}")
    extra = set(ru) - {str(e["n"]) for e in en}
    errors += [f"{k}: not in en.json" for k in sorted(extra)]
    return errors, warns


def main():
    cmd = sys.argv[1]
    if cmd == "check":
        runs = load_runs(sys.argv[2])
        en = json.load(open(sys.argv[3], encoding="utf-8"))
        ru = json.load(open(sys.argv[4], encoding="utf-8"))
        errors, warns = check(runs, en, ru)
        for w in warns:
            print("WARN", w)
        for x in errors:
            print("ERROR", x)
        print(f"{len(en)} strings, {len(errors)} errors, {len(warns)} warnings")
        sys.exit(1 if errors else 0)
    elif cmd == "build":
        runs = load_runs(sys.argv[2])
        tl = sys.argv[3]
        out, total_err = {}, 0
        for en_path in sorted(glob.glob(os.path.join(tl, "logic", "*_en.json"))):
            ru_path = en_path[:-len("_en.json")] + "_ru.json"
            if not os.path.exists(ru_path):
                print("skip (no translation):", ru_path)
                continue
            en = json.load(open(en_path, encoding="utf-8"))
            ru = json.load(open(ru_path, encoding="utf-8"))
            errors, _ = check(runs, en, ru)
            for x in errors:
                print("ERROR", os.path.basename(en_path), x)
            total_err += len(errors)
            for e in en:
                if str(e["n"]) in ru:
                    for rid in e["ids"]:
                        out["#" + rid] = ru[str(e["n"])]
        if total_err:
            sys.exit(1)
        path = os.path.join(tl, "ink_logic.json")
        json.dump(dict(sorted(out.items())), open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"{len(out)} runs -> {path}")
    elif cmd == "show":
        runs = load_runs(sys.argv[2])
        logic = json.load(open(os.path.join(sys.argv[3], "ink_logic.json"), encoding="utf-8"))
        for k, ru in logic.items():
            r = runs.get(k[1:])
            print(f"{k[1:]}\t{r.template() if r else '?'}\t{ru}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
