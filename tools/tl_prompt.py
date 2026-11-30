"""Build a self-contained translation prompt for one batch (for any translator: model or human).

usage: tl_prompt.py <batch.json> <translation dir> > prompt.md
"""
import json
import os
import re
import sys

batch_path, tr_dir = sys.argv[1:3]
batch = json.load(open(batch_path, encoding="utf-8"))
style = open(os.path.join(tr_dir, "STYLE.md"), encoding="utf-8").read()
gloss = {k: v for k, v in json.load(open(os.path.join(tr_dir, "glossary.json"), encoding="utf-8")).items()
         if not k.startswith("_")}
names = json.load(open(os.path.join(tr_dir, "names.json"), encoding="utf-8"))

text = " ".join(u["en"] + " " + u["prev"] + " " + u["next"] for u in batch["units"]).lower()
terms = {k: v for k, v in gloss.items() if re.search(r"\b" + re.escape(k.lower().split(" /")[0]) + r"", text)}
used_names = {k: v for k, v in names.items() if len(k) > 2 and k.lower() in text}

out = [style, "", "## Глоссарий (термины из этой пачки)", ""]
out += [f"- {k} → {v[0]}" + (f" — {v[1]}" if v[1] else "") for k, v in terms.items()]
out += ["", "## Имена (значения переменных уже переведены; литеральные имена в тексте — так)", ""]
out += [f"- {k} → {v}" for k, v in used_names.items()]
out += ["", "## Пачка " + batch["batch"] + " — сцены: " + ", ".join(batch["knots"][:12]), "",
        "Каждая строка: `k` — ключ, `en` — оригинал, `g` — пол говорящего (m/f/?/пусто), `spk` — кто говорит, "
        "`kind` — content/choice, `prev`/`next` — соседние строки для контекста (не переводить).", "",
        "```jsonl"]
for u in batch["units"]:
    out.append(json.dumps({k: u[k] for k in ("k", "en", "g", "spk", "kind", "prev", "next")}, ensure_ascii=False))
out += ["```", "",
        "## Ответ", "",
        "Верни ОДИН JSON-объект `{\"<k>\": \"<перевод>\", ...}` со всеми ключами этой пачки, без комментариев. "
        "Пробелы в начале/конце строк, переменные, теги и служебные хвосты сохраняй точно."]
print("\n".join(out))
