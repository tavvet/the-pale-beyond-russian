"""Validate a translated batch against its source batch.

usage: tl_validate.py <batch.json> <done.json> [--quiet]
Exit code 1 if any ERROR. WARN lines are for review, not blocking.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
import ink_lines  # noqa: E402

batch = json.load(open(sys.argv[1], encoding="utf-8"))
done = json.load(open(sys.argv[2], encoding="utf-8"))
quiet = "--quiet" in sys.argv
# slot patterns of every unit's Ink runs (V = variable, T = text slot); a translation must fit them
_pp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[1]))), "patterns.json")
PATTERNS = json.load(open(_pp)) if os.path.exists(_pp) else {}


class _Pat:
    def __init__(self, p):
        self.p = p

    def pattern(self):
        return self.p

VAR = re.compile(r"\{[A-Za-z0-9_]+\}")
# English glue that has no Russian counterpart and may legitimately translate to "" (plural suffix, "and" in numbers)
ALLOW_EMPTY = {"s", "es", "and"}
TAG = re.compile(r"<[^>]+>")
FORBIDDEN = set("#;$@^£")
GENDERED_ADJ = re.compile(
    r"\b(готов|рад|уверен|согласен|должен|благодарен|виноват|счастлив|"
    r"готова|рада|уверена|согласна|должна|благодарна|виновата|счастлива)\b", re.I)
# words ending like past-tense verbs that are not verbs (false positives seen in batches)
NOT_VERB = {"дела", "сначала", "начала", "тела", "сила", "мгла", "игла", "скала", "стекла", "числа", "угла",
            "стола", "зла", "крыла", "весла", "масла", "дотла", "догола",
            "мол", "стол", "пол", "угол", "котел", "котёл", "орел", "орёл", "пепел", "посол", "вол", "дол"}


def past_after_ja(text, fem, subjects=("я",)):
    """True if a past-tense-looking word of the given gender follows 'я' (or 'меня') in the same sentence."""
    ends = ("ла", "лась") if fem else ("л", "лся")
    for m in re.finditer(r"\b(?:%s)\b" % "|".join(subjects), text, re.I):
        sentence = re.split(r"[.!?]", text[m.end():])[0]
        for wm in re.finditer(r"\w+", sentence):
            if wm.start() > 25:  # only words that start close to the pronoun; whole words, never cut
                break
            lw = wm.group().lower()
            if lw.endswith(ends) and lw not in NOT_VERB and len(lw) > 2:
                return True
    return False


class _GenderedSelf:
    @staticmethod
    def search(text):
        # only "я" as subject: after "меня" the verb agrees with another subject ("надежда меня не покидала")
        return adj_about_self(text) or past_after_ja(text, False) or past_after_ja(text, True)


def adj_about_self(text):
    """A gendered short adjective ('готов', 'должна'…) right after 'я' or opening a sentence ('Готов!');
    not when another subject precedes it ('отец должен', 'он рад')."""
    for m in GENDERED_ADJ.finditer(text):
        before = re.split(r"[.!?…]", text[:m.start()])[-1]
        if re.search(r"\bя\b[^;:—]{0,20}$", before, re.I) or not re.search(r"\w", re.sub(r"^\s*Player:", "", before)):
            return True
    return False


class _Past:
    def __init__(self, fem):
        self.fem = fem

    def search(self, text):
        return past_after_ja(text, self.fem)


GENDERED_SELF = _GenderedSelf()
FEM_PAST = _Past(True)
MASC_PAST = _Past(False)


def latin_words(s):
    s = VAR.sub(" ", TAG.sub(" ", s))
    s = re.sub(r"^\s*Player:", " ", s)
    s = re.sub(r"£\S+", " ", s)
    return re.findall(r"[A-Za-z]{2,}", s)


errors = warns = 0
for u in batch["units"]:
    k, en = u["k"], u["en"]
    ru = done.get(k)
    probs = []
    if ru is None:
        probs.append(("ERROR", "missing"))
    else:
        for e in ink_lines.check_translation(en, ru):
            probs.append(("ERROR", e))
        if not any(p[0] == "ERROR" for p in probs):
            for pat in PATTERNS.get(k, []):
                try:
                    ink_lines.fit(_Pat(pat), ru)
                except ValueError as e:
                    probs.append(("ERROR", f"does not fit the line's slots: {e}. Text can only go where the "
                                           f"original has text: e.g. if the English starts with a {{VARIABLE}}, "
                                           f"the Russian must start with it too"))
        en_disp, _ = ink_lines.split_meta(en)
        ru_disp, _ = ink_lines.split_meta(ru)
        bad = (set(ru_disp) & FORBIDDEN) - set(en_disp)
        if bad:
            probs.append(("ERROR", f"forbidden chars {''.join(sorted(bad))}"))
        if en.count("\\n") != ru.count("\\n"):
            probs.append(("ERROR", "\\n count differs"))
        if en_disp.strip() and not ru_disp.strip() and en_disp.strip() not in ALLOW_EMPTY:
            probs.append(("ERROR", "empty translation"))
        if (en[:1].isspace()) != (ru[:1].isspace()) or (en[-1:].isspace()) != (ru[-1:].isspace()):
            probs.append(("WARN", "leading/trailing space differs"))
        lat = [w for w in latin_words(ru_disp) if w not in ("Player",)]
        if len(lat) > 2:
            probs.append(("WARN", f"latin left: {' '.join(lat[:5])}"))
        if len(en_disp.strip()) > 20 and len(ru_disp) > 1.6 * len(en_disp):
            probs.append(("WARN", f"long: {len(ru_disp) / len(en_disp):.2f}x"))
        is_player = en.lstrip().startswith("Player:") or (u["kind"] == "choice" and not u["g"])
        if is_player and GENDERED_SELF.search(ru_disp):
            probs.append(("WARN", "player line may be gendered"))
        if u["g"] == "m" and FEM_PAST.search(ru_disp):
            probs.append(("WARN", "feminine form for male speaker?"))
        if u["g"] == "f" and MASC_PAST.search(ru_disp) and not FEM_PAST.search(ru_disp):
            probs.append(("WARN", "masculine form for female speaker?"))
    for level, msg in probs:
        if level == "ERROR":
            errors += 1
        else:
            warns += 1
        if not quiet or level == "ERROR":
            print(f"{level} {k} [{u['spk'] or '-'}/{u['g'] or '-'}] {msg}\n   EN: {en[:120]}\n   RU: {(ru or '')[:120]}")
extra = set(done) - {u["k"] for u in batch["units"]}
print(f"{batch['batch']}: {len(batch['units'])} units, {errors} errors, {warns} warnings"
      + (f", {len(extra)} unknown keys" if extra else ""))
sys.exit(1 if errors else 0)
