"""Inventory Unity serialized files + addressable bundles: counts per type, TextAssets, fonts."""
import sys, os, collections
import UnityPy

data_dir = sys.argv[1]
out_dir = sys.argv[2]
os.makedirs(out_dir, exist_ok=True)

paths = []
for name in ["globalgamemanagers", "globalgamemanagers.assets", "level0", "level1",
             "resources.assets", "sharedassets0.assets", "sharedassets1.assets"]:
    paths.append(os.path.join(data_dir, name))
aa = os.path.join(data_dir, "StreamingAssets", "aa", "StandaloneOSX")
paths += sorted(os.path.join(aa, f) for f in os.listdir(aa) if f.endswith(".bundle"))

textassets = []
fonts = []
for p in paths:
    env = UnityPy.load(p)
    counts = collections.Counter()
    for obj in env.objects:
        t = obj.type.name
        counts[t] += 1
        if t == "TextAsset":
            d = obj.read()
            raw = d.m_Script
            if isinstance(raw, str):
                raw = raw.encode("utf-8", "surrogateescape")
            textassets.append((os.path.basename(p), obj.path_id, d.m_Name, len(raw)))
        elif t == "Font":
            d = obj.read()
            fonts.append((os.path.basename(p), "Font", d.m_Name))
        elif t == "MonoBehaviour":
            try:
                d = obj.read(check_read=False)
                scr = d.m_Script.read() if d.m_Script else None
                cls = scr.m_ClassName if scr else "?"
            except Exception:
                cls = "?"
            if cls == "TMP_FontAsset":
                fonts.append((os.path.basename(p), "TMP_FontAsset", d.m_Name))
    top = ", ".join(f"{k}:{v}" for k, v in counts.most_common(8))
    print(f"{os.path.basename(p)[:40]:40s} {top}")

print("\n== TextAssets ==")
for f, pid, n, sz in sorted(textassets, key=lambda x: -x[3]):
    print(f"{sz:>10}  {n}  [{f} #{pid}]")
print("\n== Fonts ==")
for f, kind, n in fonts:
    print(f"{kind:14s} {n}  [{f}]")
