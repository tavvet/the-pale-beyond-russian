"""Extract translatable lines from compiled Ink JSON and apply translations back.

The compiled story addresses content by index inside containers (e.g. {"->": ".^.^.4"}),
so the number of elements in every container must stay the same. A "line" is a run of
consecutive text slots ("^text") and simple variable outputs (ev, {"VAR?": X}, out, /ev).
A translation is written back into the same slots; variables may be reordered by
renaming the variable inside a slot. Text that does not fit the slot pattern is rejected.

Line template: text with variables as {VAR_NAME}, e.g. "<i>You grab {FORENAME_COOK} before ..."

  extract <ink.json> <out.json> [--knots K1,K2,...]
  apply   <ink.json> <translations.json> <out ink.json>

translations.json: {"<english template>": "<russian template>", ...} (applied to every
run with that template), and/or {"#<line id>": "<russian template>"} for a single run.
"""
import json
import re
import sys

DEBUG_FLAGS = {"SHOW_STUB_CONTENT", "SHOW_STRUCTURAL_CONTENT"}
# string variables whose values are only displayed (safe to translate)
DISPLAY_VARS = re.compile(
    r"^(FORENAME_|SURNAME_|FULLNAME|NICKNAME_|REALNAME_|NAME_|FC_.*_(Forename|Surname|Nickname|Fullname)$"
    r"|RESOURCE_.*_NAME$|FACTION_.*_NAME$|TERRITORY_\d_CAMPNAME$|CampName$|playerForename|playerSurname"
    r"|Item_[A-Za-z]+$)")
# characters the game treats as markup in displayed lines (see DialogueLineUX / StoryFlow)
META_CHARS = "@;$#^"
VAR_RE = re.compile(r"\{([A-Za-z0-9_]+)\}")


def is_var_slot(lst, i):
    return (i + 3 < len(lst) and lst[i] == "ev" and isinstance(lst[i + 1], dict)
            and list(lst[i + 1].keys()) == ["VAR?"] and lst[i + 2] == "out" and lst[i + 3] == "/ev")


class Run:
    __slots__ = ("id", "lst", "slots", "kind", "debug", "var")

    def __init__(self, rid, lst, slots, debug):
        self.id, self.lst, self.slots, self.debug = rid, lst, slots, debug
        self.kind, self.var = "content", None

    def pattern(self):
        return "".join("V" if k == "V" else "T" for k, _ in self.slots)

    def template(self):
        out = []
        for kind, i in self.slots:
            out.append("{" + self.lst[i + 1]["VAR?"] + "}" if kind == "V" else self.lst[i][1:])
        return "".join(out)


def collect(root_obj, knot_filter=None):
    runs = []

    def walk(lst, path, debug):
        in_tag = False
        str_runs = None        # runs inside the current str ... /str block
        cur = []
        local_runs = []
        debug_next = False

        def flush():
            nonlocal cur
            if cur:
                r = Run(f"{path}@{cur[0][1]}", lst, cur, debug)
                runs.append(r)
                local_runs.append(r)
                if str_runs is not None:
                    str_runs.append(r)
            cur = []

        i = 0
        n = len(lst)
        while i < n:
            x = lst[i]
            if x == "#":
                flush(); in_tag = True; i += 1; continue
            if x == "/#":
                in_tag = False; i += 1; continue
            if in_tag:
                i += 1; continue
            if is_var_slot(lst, i):
                cur.append(("V", i)); i += 4; continue
            if isinstance(x, str) and x.startswith("^"):
                cur.append(("T", i)); i += 1; continue
            flush()
            if x == "str":
                str_runs = []
            elif x == "/str":
                kind, var = "logic", None
                nxt = lst[i + 1] if i + 1 < n else None
                if nxt == "/ev" and i + 2 < n:
                    nxt = lst[i + 2]
                if isinstance(nxt, dict):
                    if "*" in nxt:
                        kind = "choice"
                    elif "VAR=" in nxt or "temp=" in nxt:
                        var = nxt.get("VAR=") or nxt.get("temp=")
                        kind = "value" if DISPLAY_VARS.match(var) else "logic"
                for r in str_runs or []:
                    r.kind, r.var = kind, var
                str_runs = None
            elif isinstance(x, dict) and x.get("VAR?") in DEBUG_FLAGS and i + 1 < n and lst[i + 1] == "/ev":
                debug_next = True
            elif isinstance(x, list):
                walk(x, f"{path}/{i}", debug or debug_next)
                debug_next = False
            i += 1
        flush()
        # Choice text whose choice has a display condition: the compiler emits
        #   ev [str <start content ref> /str] [str <choice-only text> /str] <condition...> /ev {"*":…, "flg": f}
        # so the "/str" is followed by the condition, not by the choice point. Locate the choice-only
        # block from the choice point's flags (0x2 = has start content, 0x4 = has choice-only content).
        for c, x in enumerate(lst):
            if not (isinstance(x, dict) and "*" in x and c >= 1 and lst[c - 1] == "/ev"):
                continue
            flg = x.get("flg", 0)
            if not flg & 4:
                continue
            # find the "ev" opening this choice's eval block, skipping balanced ev…/ev pairs that the
            # choice text itself contains (variable outputs)
            s, depth = c - 2, 0
            while s >= 0:
                if lst[s] == "/ev":
                    depth += 1
                elif lst[s] == "ev":
                    if depth == 0:
                        break
                    depth -= 1
                s -= 1
            # top-level str…/str blocks; str blocks can nest (an inline condition inside the choice text
            # compares a string literal), so track depth and remember the nested (operand) ranges
            blocks, j = [], s + 1
            while j < c - 1:
                if lst[j] == "str":
                    e, d, inner, open_at = j + 1, 1, [], None
                    while e < c - 1:
                        if lst[e] == "str":
                            d += 1
                            if d == 2:
                                open_at = e
                        elif lst[e] == "/str":
                            d -= 1
                            if d == 1:
                                inner.append((open_at, e))
                            if d == 0:
                                break
                        e += 1
                    blocks.append((j, e, inner))
                    j = e + 1
                else:
                    j += 1
            idx = 1 if flg & 2 else 0
            if idx < len(blocks):
                a, b, inner = blocks[idx]
                for r in local_runs:
                    p = r.slots[0][1]
                    if a < p < b and r.kind == "logic" and not any(x0 < p < x1 for x0, x1 in inner):
                        r.kind = "choice"
        tail = lst[-1] if lst else None
        if isinstance(tail, dict):
            for k, v in tail.items():
                if isinstance(v, list):
                    walk(v, f"{path}/{k}", debug)

    root = root_obj["root"]
    named = root[-1]
    for k, v in named.items():
        if k == "global decl":
            walk(v, k, False)  # string initial values
        elif isinstance(v, list) and (knot_filter is None or any(k == f or k.startswith(f + ".") for f in knot_filter)):
            walk(v, k, False)
    if knot_filter is None:
        walk(root[:-1], "root", False)
    return runs


def split_meta(text):
    """Split a template into (display text, protected meta tail)."""
    pos = min([text.find(c) for c in META_CHARS if c in text] or [len(text)])
    return text[:pos], text[pos:]


def check_translation(src, dst, meta=True):
    """meta=False: the code shows the whole string as is (no tail after @;$#^ to protect)"""
    errs = []
    if sorted(VAR_RE.findall(src)) != sorted(VAR_RE.findall(dst)):
        errs.append("variables differ")
    s_disp, s_meta = split_meta(src) if meta else (src, "")
    d_disp, d_meta = split_meta(dst) if meta else (dst, "")
    if s_meta != d_meta:
        errs.append(f"meta tail changed: {s_meta!r} -> {d_meta!r}")
    if re.findall(r"£\S+", s_disp) != re.findall(r"£\S+", d_disp):
        errs.append("£ resource tokens differ")
    if sorted(re.findall(r"<[^>]+>", s_disp)) != sorted(re.findall(r"<[^>]+>", d_disp)):
        errs.append("rich-text/icon tags differ")
    if d_disp.count(":") != s_disp.count(":"):
        errs.append("colon count differs (speaker parsing splits on ':')")
    return errs


def fit(run, dst):
    """Map a translated template onto the run's fixed slot pattern. Returns new slot values or raises."""
    parts = VAR_RE.split(dst)          # text, var, text, var, ..., text
    texts, vars_ = parts[0::2], parts[1::2]
    pat = run.pattern()
    # group pattern into: optional T before each V, and optional trailing T
    values = []
    ti = 0
    for k in range(len(vars_) + 1):
        # text segment k must go into the T slot right before V #k (or the trailing T)
        seg = texts[k]
        # find slots between previous V and next V
        start = ti
        while ti < len(pat) and pat[ti] == "T":
            ti += 1
        tslots = ti - start
        if tslots == 0:
            if seg:
                raise ValueError(f"no text slot for {seg!r} (pattern {pat})")
        else:
            values.extend([("T", seg)] + [("T", "")] * (tslots - 1))
        if k < len(vars_):
            if ti >= len(pat) or pat[ti] != "V":
                raise ValueError(f"variable order does not fit pattern {pat}")
            values.append(("V", vars_[k]))
            ti += 1
    if ti != len(pat):
        raise ValueError(f"pattern {pat} not fully used")
    return values


def apply(story, mapping, plain_ids=frozenset()):
    """plain_ids: run ids whose text the game shows without meta parsing (see check_translation)"""
    runs = collect(story)
    by_id = {k[1:]: v for k, v in mapping.items() if k.startswith("#")}
    by_tpl = {k: v for k, v in mapping.items() if not k.startswith("#")}
    stats = {"applied": 0, "errors": 0}
    errors = []
    for r in runs:
        # "logic" strings (compared, used as keys) are never translated by template; a few of them are
        # display text built by Ink functions (week logs, item descriptions) and are translated only
        # when listed explicitly by run id (work/tl/ink_logic.json via tl_build.py)
        if r.kind == "logic" and r.id not in by_id:
            continue
        src = r.template()
        dst = by_id.get(r.id, by_tpl.get(src))
        if dst is None or dst == src:
            continue
        errs = check_translation(src, dst, meta=r.id not in plain_ids)
        if not errs:
            try:
                vals = fit(r, dst)
            except ValueError as e:
                errs = [str(e)]
        if errs:
            stats["errors"] += 1
            errors.append({"id": r.id, "src": src, "dst": dst, "errors": errs})
            continue
        for (kind, i), (_, v) in zip(r.slots, vals):
            if kind == "V":
                r.lst[i + 1] = {"VAR?": v}
            else:
                r.lst[i] = "^" + v
        stats["applied"] += 1
    return stats, errors


def main():
    cmd = sys.argv[1]
    if cmd == "extract":
        story = json.load(open(sys.argv[2], encoding="utf-8-sig"))
        knots = None
        if "--knots" in sys.argv:
            knots = sys.argv[sys.argv.index("--knots") + 1].split(",")
        runs = collect(story, knots)
        out = []
        for r in runs:
            t = r.template()
            disp, _ = split_meta(t)
            if r.kind == "logic" or r.debug or not re.search(r"[A-Za-z]", disp):
                continue
            out.append({"id": r.id, "kind": r.kind, "var": r.var, "pattern": r.pattern(), "text": t})
        json.dump(out, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"{len(out)} lines, {len({o['text'] for o in out})} unique")
    elif cmd == "apply":
        raw = open(sys.argv[2], encoding="utf-8-sig").read()
        story = json.loads(raw)
        mapping = json.load(open(sys.argv[3], encoding="utf-8"))
        stats, errors = apply(story, mapping)
        with open(sys.argv[4], "w", encoding="utf-8") as f:
            f.write(json.dumps(story, ensure_ascii=False, separators=(",", ":")))
        print(stats)
        for e in errors[:50]:
            print("ERR", e["id"], e["errors"], "|", e["src"][:80], "=>", e["dst"][:80])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
