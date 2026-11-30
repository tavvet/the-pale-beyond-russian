"""Compare candidate fonts against the game's originals on real line pairs.

usage: font_metrics.py <role: body|display> <original font> <candidate font>...
Width ratio = width of the Russian translations set in the candidate / width of the English
originals set in the original font (same point size). 1.00 means the translated text takes as much
room as the English text did; >1 means it may overflow fixed boxes.
"""
import json
import statistics
import sys
from fontTools.ttLib import TTFont, TTCollection

ROOT = "/Volumes/fury/projects/the-tale-beyond"


def load(path):
    if "#" in path:
        p, i = path.split("#")
        return TTCollection(p).fonts[int(i)]
    return TTFont(path)


def pairs():
    src, ru = {}, {}
    for line in open(f"{ROOT}/work/ink/poc_src.txt", encoding="utf-8").read().splitlines()[1:]:
        i, t = line.split(" ", 1)
        src[int(i)] = json.loads(t)
    for line in open(f"{ROOT}/work/ink/poc_ru_lines.txt", encoding="utf-8").read().splitlines():
        if line.strip():
            i, t = line.split("\t", 1)
            ru[int(i)] = json.loads(t)
    import re
    clean = lambda s: re.sub(r"<[^>]+>|\{[A-Z_]+\}|@.*|\^.*|^Player:|^[^:]{0,30}:", "", s).strip()
    out = [(clean(src[i]), clean(ru[i])) for i in src]
    return [(e, r) for e, r in out if len(e) > 12 and len(r) > 12]


class Measure:
    def __init__(self, path):
        self.f = load(path)
        self.cmap = self.f.getBestCmap()
        self.hmtx = self.f["hmtx"]
        self.upem = self.f["head"].unitsPerEm
        os2 = self.f["OS/2"]
        self.name = self.f["name"].getDebugName(4)
        gs = self.f.getGlyphSet()
        from fontTools.pens.boundsPen import BoundsPen

        def top(ch):
            bp = BoundsPen(gs)
            if ord(ch) not in self.cmap:
                return 0
            gs[self.cmap[ord(ch)]].draw(bp)
            return bp.bounds[3] / self.upem if bp.bounds else 0
        self.xh = top("x")
        self.cap = top("H")
        self.xh_ru = top("о")
        self.cyr = all(u in self.cmap for u in range(0x410, 0x450)) and 0x401 in self.cmap

    def width(self, s):
        w = 0
        for ch in s:
            g = self.cmap.get(ord(ch)) or self.cmap.get(ord("?"))
            w += self.hmtx[g][0] if g else self.upem * 0.5
        return w / self.upem


role, orig_path, *cands = sys.argv[1:]
P = pairs()
orig = Measure(orig_path)
en_w = [orig.width(e) for e, _ in P]
print(f"{len(P)} line pairs; original {orig.name}: x-height {orig.xh:.3f} cap {orig.cap:.3f}")
print(f"{'font':38s} cyr  x-h   cap   RU/EN width (median, p90)   EN-in-font/EN")
for c in cands:
    m = Measure(c)
    if not m.cyr:
        print(f"{m.name[:38]:38s} NO")
        continue
    ratios = [m.width(r) / w for (_, r), w in zip(P, en_w)]
    same = statistics.median(m.width(e) / w for (e, _), w in zip(P, en_w))
    q = statistics.quantiles(ratios, n=10)
    print(f"{m.name[:38]:38s} yes {m.xh_ru:.3f} {m.cap:.3f}   {statistics.median(ratios):.2f}  {q[-1]:.2f}"
          f"                    {same:.2f}")
