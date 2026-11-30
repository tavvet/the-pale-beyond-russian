"""Regression: play knots in the original and translated story with the game's Ink runtime and
compare line counts and choice sequences (they must match: translation never changes logic).

usage: tl_regress.py <original.json> <ru.json> [--knots K1,K2 | --top N] [--seeds 3] [--steps 300]
"""
import json
import subprocess
import sys

orig, ru = sys.argv[1:3]
arg = lambda name, default: sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default
seeds = int(arg("--seeds", "3"))
steps = arg("--steps", "300")
RUNNER = "/Volumes/fury/projects/the-tale-beyond/work/inktest-bin/inktest.dll"

if "--knots" in sys.argv:
    knots = arg("--knots", "").split(",")
else:
    story = json.load(open(orig, encoding="utf-8-sig"))
    named = story["root"][-1]
    sized = sorted(((len(json.dumps(v)), k) for k, v in named.items() if isinstance(v, list)), reverse=True)
    knots = [k for _, k in sized[: int(arg("--top", "40"))]]


def play(path, knot, seed):
    p = subprocess.run(["dotnet", RUNNER, path, knot, steps, str(seed)], capture_output=True, text=True, timeout=120)
    lines = p.stdout.splitlines()
    errs = [l for l in lines if l.startswith("[Error]") or "Exception" in l] + ([p.stderr[:200]] if p.returncode else [])
    picks = [l for l in lines if l.strip().startswith(">>")]
    return len(lines), picks, errs


bad = 0
for knot in knots:
    for s in range(1, seeds + 1):
        a = play(orig, knot, s)
        b = play(ru, knot, s)
        ok = a[0] == b[0] and a[1] == b[1] and len(b[2]) <= len(a[2])
        if not ok:
            bad += 1
            print(f"MISMATCH {knot} seed {s}: lines {a[0]} vs {b[0]}, picks same={a[1] == b[1]}, errors {len(a[2])} vs {len(b[2])}")
            for e in b[2][:3]:
                print("   ", e[:160])
print(f"{len(knots)} knots x {seeds} seeds: {bad} mismatches")
sys.exit(1 if bad else 0)
