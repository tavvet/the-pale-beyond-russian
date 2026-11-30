"""Extract the Ink script TextAsset, raw TTF fonts and TMP font asset metadata."""
import sys, os, json
import UnityPy

data_dir, out_dir = sys.argv[1], sys.argv[2]
os.makedirs(os.path.join(out_dir, "fonts"), exist_ok=True)

for name in ["resources.assets", "sharedassets0.assets", "sharedassets1.assets"]:
    env = UnityPy.load(os.path.join(data_dir, name))
    for obj in env.objects:
        t = obj.type.name
        if t == "TextAsset":
            d = obj.read()
            raw = d.m_Script
            if isinstance(raw, str):
                raw = raw.encode("utf-8", "surrogateescape")
            with open(os.path.join(out_dir, d.m_Name + ".txt"), "wb") as f:
                f.write(raw)
        elif t == "Font":
            d = obj.read()
            fd = bytes(d.m_FontData) if d.m_FontData else b""
            if fd:
                ext = ".otf" if fd[:4] == b"OTTO" else ".ttf"
                with open(os.path.join(out_dir, "fonts", f"{name}__{d.m_Name}{ext}"), "wb") as f:
                    f.write(fd)
            print(f"Font {d.m_Name} [{name}] data={len(fd)}")
        elif t == "MonoBehaviour":
            try:
                tree = obj.read_typetree()
            except Exception:
                continue
            if "m_AtlasPopulationMode" in tree or "m_GlyphTable" in tree:
                chars = [c.get("m_Unicode") for c in tree.get("m_CharacterTable", [])]
                cyr = sum(1 for u in chars if u and 0x400 <= u <= 0x4FF)
                fallbacks = tree.get("m_FallbackFontAssetTable", [])
                print(f"TMP {tree.get('m_Name')!r} [{name}] pid={obj.path_id} "
                      f"popMode={tree.get('m_AtlasPopulationMode')} chars={len(chars)} cyrillic={cyr} "
                      f"fallbacks={len(fallbacks)} srcFontRef={tree.get('m_SourceFontFile') or tree.get('m_SourceFontFileGUID')}")
