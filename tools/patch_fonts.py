"""Swap the TTF inside dynamic TMP fonts for Cyrillic-capable ones.

For every Unity Font whose name is in FONT_MAP, replace m_FontData with the new font.
For every TMP_FontAsset built from such a font (matched by FaceInfo family name):
recompute FaceInfo from the new font, clear glyph/character tables and the atlas,
so TextMeshPro regenerates every glyph (Latin included) from the new font at runtime.

usage: patch_fonts.py <Data dir (for Managed/)> <original files dir> <out dir> <body.ttf> <display.ttf>
                      [body scale] [display scale]
Original files dir mirrors Data/: *.assets at top level, bundles under aa/.
Scale goes to FaceInfo.m_Scale, which TMP multiplies into the font size: < 1 shrinks a font that
is wider than the original so translated text keeps fitting fixed UI boxes.
"""
import os
import sys

import UnityPy
from UnityPy.helpers import TypeTreeHelper
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont
from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator

data_dir, src_dir, out_dir, body_ttf, display_ttf = sys.argv[1:6]
body_scale = float(sys.argv[6]) if len(sys.argv) > 6 else 1.0
display_scale = float(sys.argv[7]) if len(sys.argv) > 7 else 1.0

# Unity Font object name -> (replacement font path, TMP FaceInfo family name of the original)
FONT_MAP = {
    "libre-bodoni.regular": (body_ttf, "Libre Bodoni"),
    "DOMINICA": (display_ttf, "Dominican"),
}
FAMILY_TO_TTF = {fam: path for path, fam in FONT_MAP.values()}
FAMILY_TO_SCALE = {"Libre Bodoni": body_scale, "Dominican": display_scale}

FILES = [
    "resources.assets",
    "sharedassets0.assets",
    "aa/da4b04aefd9be4b6912bd30b8a26d54e.bundle",
    "aa/duplicateassetisolation5_assets_all_6e640a1a4cecb065363cff34fc01a718.bundle",
]

gen = TypeTreeGenerator("2021.3.45f2")
gen.load_local_dll_folder(os.path.join(data_dir, "Managed"))
TMP_NODES = gen.get_nodes_up("Unity.TextMeshPro", "TMPro.TMP_FontAsset")
# UnityPy's generated base MonoBehaviour nodes miss the 4-byte alignment after m_Enabled;
# without it m_Script is read/written 3 bytes off and 64-bit PathIDs (bundles) get truncated.
for _n in TMP_NODES.m_Children:
    if _n.m_Name == "m_Enabled":
        _n.m_MetaFlag = (_n.m_MetaFlag or 0) | 0x4000
# the C-accelerated reader ignores the patched flag; use the pure-Python reader
TypeTreeHelper.read_typetree_boost = None


def face_info(ttf_path, point_size, old):
    """TMP FaceInfo in pixels at point_size, using the same rules FreeType/TMP use."""
    f = TTFont(ttf_path)
    sc = point_size / f["head"].unitsPerEm
    hh, post = f["hhea"], f["post"]
    gs, cmap = f.getGlyphSet(), f.getBestCmap()

    def top(ch):
        bp = BoundsPen(gs)
        gs[cmap[ord(ch)]].draw(bp)
        return bp.bounds[3] * sc

    asc, desc = hh.ascent * sc, hh.descent * sc
    mean = round(top("x"))
    ul_thick = post.underlineThickness * sc
    fi = dict(old)
    names = f["name"]
    fi.update({
        "m_FamilyName": names.getDebugName(1) or old["m_FamilyName"],
        "m_StyleName": names.getDebugName(2) or old["m_StyleName"],
        "m_LineHeight": (hh.ascent - hh.descent + hh.lineGap) * sc,
        "m_AscentLine": asc,
        "m_CapLine": float(round(top("H"))),
        "m_MeanLine": float(mean),
        "m_DescentLine": desc,
        "m_SuperscriptOffset": asc,
        "m_SubscriptOffset": desc,
        "m_UnderlineOffset": (post.underlinePosition - post.underlineThickness / 2) * sc,
        "m_UnderlineThickness": ul_thick,
        "m_StrikethroughOffset": mean / 2.5,
        "m_StrikethroughThickness": ul_thick,
        "m_TabWidth": float(round(gs[cmap[32]].width * sc)),
    })
    return fi


def blank_texture(obj):
    tree = obj.read_typetree()
    w, h = tree["m_Width"], tree["m_Height"]
    assert tree["m_TextureFormat"] == 1, f"atlas is not Alpha8: {tree['m_TextureFormat']}"
    tree["image data"] = bytes(w * h)
    tree["m_CompleteImageSize"] = w * h
    tree["m_StreamData"] = {"offset": 0, "size": 0, "path": ""}
    obj.save_typetree(tree)


for rel in FILES:
    src = os.path.join(src_dir, rel)
    is_bundle = rel.endswith(".bundle")
    # plain .assets reference MonoScripts in globalgamemanagers.assets: load it (read-only) to resolve them
    env = UnityPy.load(src) if is_bundle else UnityPy.load(src, os.path.join(data_dir, "globalgamemanagers.assets"))
    target = env.file if is_bundle else next(
        f for k, f in env.files.items() if os.path.basename(k) == os.path.basename(src))
    by_pid = {}
    for o in env.objects:
        by_pid.setdefault(id(o.assets_file), {})[o.path_id] = o
    changed = []
    for o in env.objects:
        if not is_bundle and o.assets_file is not target:
            continue
        if o.type.name == "Font":
            tree = o.read_typetree()
            if tree["m_Name"] in FONT_MAP:
                new = open(FONT_MAP[tree["m_Name"]][0], "rb").read()
                tree["m_FontData"] = new
                o.save_typetree(tree)
                changed.append(f"Font {tree['m_Name']} -> {os.path.basename(FONT_MAP[tree['m_Name']][0])}")
        elif o.type.name == "MonoBehaviour":
            try:
                if o.read(check_read=False).m_Script.read().m_ClassName != "TMP_FontAsset":
                    continue
            except Exception:
                continue
            tree = o.read_typetree(TMP_NODES, check_read=False)
            fam = tree["m_FaceInfo"]["m_FamilyName"]
            if fam not in FAMILY_TO_TTF or tree["m_AtlasPopulationMode"] != 1:
                continue
            tree["m_FaceInfo"] = face_info(FAMILY_TO_TTF[fam], tree["m_FaceInfo"]["m_PointSize"], tree["m_FaceInfo"])
            tree["m_FaceInfo"]["m_Scale"] = FAMILY_TO_SCALE[fam]
            tree["m_GlyphTable"] = []
            tree["m_CharacterTable"] = []
            tree["m_UsedGlyphRects"] = []
            raster_bitmap = (tree["m_AtlasRenderMode"] & 0x1) == 0x1
            pm = 0 if raster_bitmap else 1
            tree["m_FreeGlyphRects"] = [{"m_X": 0, "m_Y": 0,
                                         "m_Width": tree["m_AtlasWidth"] - pm,
                                         "m_Height": tree["m_AtlasHeight"] - pm}]
            tree["m_FontFeatureTable"] = {"m_GlyphPairAdjustmentRecords": []}
            tree["m_KerningTable"] = {"kerningPairs": []}
            tree["m_AtlasTextureIndex"] = 0
            o.save_typetree(tree, TMP_NODES)
            for ref in tree["m_AtlasTextures"]:
                assert ref["m_FileID"] == 0, "atlas texture in another file"
                blank_texture(by_pid[id(o.assets_file)][ref["m_PathID"]])
            changed.append(f"TMP {tree['m_Name']} ({fam}) cleared")
    out = os.path.join(out_dir, rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    data = target.save(packer="lz4") if is_bundle else target.save()
    with open(out, "wb") as fh:
        fh.write(data)
    print(f"{rel}: {len(changed)} changes, {os.path.getsize(src)} -> {len(data)} bytes")
    for c in changed:
        print("   ", c)

    # verify: every MonoBehaviour header (m_GameObject/m_Enabled/m_Script/m_Name) is unchanged
    def headers(path):
        e = UnityPy.load(path)
        out_h = {}
        for ob in e.objects:
            if ob.type.name == "MonoBehaviour":
                mb = ob.read(check_read=False)
                out_h[(os.path.basename(ob.assets_file.name), ob.path_id)] = (
                    mb.m_Script.m_FileID, mb.m_Script.m_PathID, mb.m_Name, mb.m_Enabled)
        return out_h
    h_src, h_out = headers(src), headers(out)
    bad = [k for k in h_src if h_src[k] != h_out.get(k)]
    assert not bad, f"MonoBehaviour headers changed in {rel}: {bad[:5]}"
    print(f"    verified {len(h_src)} MonoBehaviour headers unchanged")
