"""Map every TextMeshPro component to its font asset and report which UI texts cannot show Cyrillic.

usage: ui_fonts.py <Data dir> <out.json>
A font asset can show Cyrillic if its own glyphs do, or it is dynamic and its source TTF has Cyrillic,
or something in its fallback chain can (TMP_Settings global fallbacks are empty in this game).
Run it against the patched files to see the state after the font swap.
"""
import collections
import json
import os
import sys

import UnityPy
from fontTools.ttLib import TTFont
from io import BytesIO
from UnityPy.helpers import TypeTreeHelper
from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator

data_dir, out_path = sys.argv[1:3]
TypeTreeHelper.read_typetree_boost = None  # generated nodes need the m_Enabled alignment fix below

gen = TypeTreeGenerator("2021.3.45f2")
gen.load_local_dll_folder(os.path.join(data_dir, "Managed"))


def nodes(asm, full):
    n = gen.get_nodes_up(asm, full)
    for c in n.m_Children:
        if c.m_Name == "m_Enabled":
            c.m_MetaFlag = (c.m_MetaFlag or 0) | 0x4000
    return n


N_FONT = nodes("Unity.TextMeshPro", "TMPro.TMP_FontAsset")
N_UGUI = nodes("Unity.TextMeshPro", "TMPro.TextMeshProUGUI")
N_TMP3D = nodes("Unity.TextMeshPro", "TMPro.TextMeshPro")

paths = [os.path.join(data_dir, n) for n in
         ["globalgamemanagers.assets", "level0", "level1", "resources.assets", "sharedassets0.assets",
          "sharedassets1.assets"]]
aa = os.path.join(data_dir, "StreamingAssets", "aa", "StandaloneOSX")
paths += sorted(os.path.join(aa, f) for f in os.listdir(aa) if f.endswith(".bundle"))
env = UnityPy.load(*paths)


def deref(obj, pptr):
    if not pptr or pptr.get("m_PathID", 0) == 0:
        return None
    sf = obj.assets_file
    fid = pptr["m_FileID"]
    if fid != 0:
        name = os.path.basename(sf.externals[fid - 1].path).lower()
        sf = env.cabs.get(name)
        if sf is None:
            return None
    return sf.objects.get(pptr["m_PathID"]) if hasattr(sf, "objects") else None


font_cache = {}


def font_info(fobj):
    key = (id(fobj.assets_file), fobj.path_id)
    if key in font_cache:
        return font_cache[key]
    font_cache[key] = {"name": "?", "cyr": False}  # cycle guard
    t = fobj.read_typetree(N_FONT, check_read=False)
    own = any(0x410 <= c["m_Unicode"] <= 0x44F for c in t["m_CharacterTable"])
    dyn_ttf = False
    if t["m_AtlasPopulationMode"] == 1:
        src = deref(fobj, t.get("m_SourceFontFile"))
        if src is not None:
            fd = src.read_typetree().get("m_FontData")
            if fd:
                try:
                    cm = TTFont(BytesIO(bytes(fd))).getBestCmap()
                    dyn_ttf = all(u in cm for u in range(0x410, 0x450))
                except Exception:
                    pass
    fb = False
    fb_names = []
    for p in t.get("m_FallbackFontAssetTable", []):
        fo = deref(fobj, p)
        if fo is not None:
            fi = font_info(fo)
            fb_names.append(fi["name"])
            fb = fb or fi["cyr"]
    info = {"name": t["m_Name"], "cyr": own or dyn_ttf or fb, "dynamic": t["m_AtlasPopulationMode"] == 1,
            "own": own, "ttf": dyn_ttf, "fallbacks": fb_names}
    font_cache[key] = info
    return info


def go_path(obj, go_pptr):
    names = []
    go = deref(obj, go_pptr)
    guard = 0
    while go is not None and guard < 30:
        guard += 1
        g = go.read_typetree()
        names.append(g["m_Name"])
        tr = None
        for comp in g["m_Component"]:
            c = deref(go, comp["component"])
            if c is not None and c.type.name in ("Transform", "RectTransform"):
                tr = c
                break
        if tr is None:
            break
        father = tr.read_typetree().get("m_Father")
        ft = deref(tr, father)
        if ft is None:
            break
        go = deref(ft, ft.read_typetree()["m_GameObject"])
    return "/".join(reversed(names))


rows = []
for o in env.objects:
    if o.type.name != "MonoBehaviour":
        continue
    try:
        cls = o.read(check_read=False).m_Script.read().m_ClassName
    except Exception:
        continue
    if cls not in ("TextMeshProUGUI", "TextMeshPro"):
        continue
    t = o.read_typetree(N_UGUI if cls == "TextMeshProUGUI" else N_TMP3D, check_read=False)
    fo = deref(o, t.get("m_fontAsset"))
    fi = font_info(fo) if fo is not None else {"name": "(none)", "cyr": False}
    rows.append({"file": os.path.basename(o.assets_file.name), "font": fi["name"], "cyr": fi["cyr"],
                 "path": go_path(o, t["m_GameObject"]), "text": t.get("m_text", "")[:80]})

json.dump({"rows": rows, "fonts": list(font_cache.values())}, open(out_path, "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
by_font = collections.Counter((r["font"], r["cyr"]) for r in rows)
print("TMP components:", len(rows))
for (f, c), n in by_font.most_common():
    print(f"  {'OK ' if c else 'NO '} {n:5d}  {f}")
