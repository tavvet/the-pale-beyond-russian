"""Translate static UI text outside the Ink story: TextMeshPro texts in scenes/assets/bundles and
the in-game achievement list.

  patch_ui.py dump  <Data dir> <out.json>
      every non-empty TMP text and achievement field in FILES, with the GameObject name for context
  patch_ui.py apply <Data dir> <original files dir> <out dir> <translation/ui.json>
      ui.json: {"texts": {"English": "Русский", ...}} — exact m_text / achievement field -> Russian.
      Reads <out dir>/<file> if an earlier step (patch_fonts.py) already wrote it, else the original.

Files mirror Data/: *.assets and level* at top level, bundles under aa/.
"""
import json
import os
import sys

import UnityPy
from UnityPy.helpers import TypeTreeHelper
from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator

FILES = [
    "level0",
    "level1",
    "sharedassets1.assets",
    "aa/1fac30c2e6099957b0fcbe85a97b6574.bundle",
    "aa/3a053709c97b5facc1c3a56703ef106e.bundle",
    "aa/66e392571c9f2df1b346ac657742f3ea.bundle",
    "aa/addef6b0b126ddcaa7a3bc6b072588cc.bundle",
    "aa/da4b04aefd9be4b6912bd30b8a26d54e.bundle",
    "aa/duplicateassetisolation5_assets_all_6e640a1a4cecb065363cff34fc01a718.bundle",
]
TMP_CLASSES = {"TextMeshProUGUI": ("Unity.TextMeshPro", "TMPro.TextMeshProUGUI"),
               "TextMeshPro": ("Unity.TextMeshPro", "TMPro.TextMeshPro")}
ACH_FIELDS = ("achievementName", "achievementDescription")
# TMP objects set in static fonts without Cyrillic (FinalFrontierOldStyle, dTJakob — leftovers of the
# engine's demo template, see work/ui_fonts.json): leave them in English, Russian would render as boxes
NO_CYRILLIC = {("level1", 16085),                                         # "Pause" (dTJakob)
               ("aa/da4b04aefd9be4b6912bd30b8a26d54e.bundle", -7721396543965110404)}  # "GALACTIC IMPASSE"

TypeTreeHelper.read_typetree_boost = None  # the C reader ignores the alignment fix below
_gen, _nodes = None, {}


def nodes_for(data_dir, asm, full):
    global _gen
    if _gen is None:
        _gen = TypeTreeGenerator("2021.3.45f2")
        _gen.load_local_dll_folder(os.path.join(data_dir, "Managed"))
    if (asm, full) not in _nodes:
        n = _gen.get_nodes_up(asm, full)
        # UnityPy's generated base MonoBehaviour nodes miss the 4-byte alignment after m_Enabled
        for c in n.m_Children:
            if c.m_Name == "m_Enabled":
                c.m_MetaFlag = (c.m_MetaFlag or 0) | 0x4000
        _nodes[(asm, full)] = n
    return _nodes[(asm, full)]


def load(data_dir, path, rel):
    is_bundle = rel.endswith(".bundle")
    env = UnityPy.load(path) if is_bundle else UnityPy.load(path, os.path.join(data_dir, "globalgamemanagers.assets"))
    target = env.file if is_bundle else next(f for k, f in env.files.items()
                                             if os.path.basename(k) == os.path.basename(path))
    return env, target, is_bundle


def text_objects(data_dir, env, target, is_bundle):
    """yield (object, kind, nodes, tree) for TMP texts and achievements in the target file"""
    for o in env.objects:
        if o.type.name != "MonoBehaviour" or (not is_bundle and o.assets_file is not target):
            continue
        try:
            sc = o.read(check_read=False).m_Script.read()
        except Exception:
            continue
        if sc.m_ClassName in TMP_CLASSES:
            nodes = nodes_for(data_dir, *TMP_CLASSES[sc.m_ClassName])
            yield o, "tmp", nodes, o.read_typetree(nodes, check_read=False)
        elif sc.m_ClassName == "Achievement":
            full = f"{sc.m_Namespace}.{sc.m_ClassName}" if sc.m_Namespace else sc.m_ClassName
            nodes = nodes_for(data_dir, sc.m_AssemblyName.replace(".dll", ""), full)
            yield o, "ach", nodes, o.read_typetree(nodes, check_read=False)


def go_name(o):
    try:
        return o.read(check_read=False).m_GameObject.read().m_Name
    except Exception:
        return ""


def dump(data_dir, out_path):
    rows = []
    for rel in FILES:
        env, target, is_bundle = load(data_dir, os.path.join(data_dir, "StreamingAssets/aa/StandaloneOSX",
                                                            rel[3:]) if rel.startswith("aa/") else
                                      os.path.join(data_dir, rel), rel)
        for o, kind, _, tree in text_objects(data_dir, env, target, is_bundle):
            fields = ["m_text"] if kind == "tmp" else list(ACH_FIELDS)
            for fld in fields:
                if tree.get(fld, "").strip():
                    rows.append({"file": rel, "path_id": o.path_id, "kind": kind, "field": fld,
                                 "object": tree.get("m_Name") or go_name(o), "text": tree[fld]})
    json.dump(rows, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(rows)} texts ({len({r['text'] for r in rows})} unique) -> {out_path}")


def headers(path, data_dir, rel):
    env, target, is_bundle = load(data_dir, path, rel)
    h = {}
    for ob in env.objects:
        if ob.type.name == "MonoBehaviour" and (is_bundle or ob.assets_file is target):
            mb = ob.read(check_read=False)
            h[ob.path_id] = (mb.m_Script.m_FileID, mb.m_Script.m_PathID, mb.m_Name, mb.m_Enabled)
    return h


def apply(data_dir, src_dir, out_dir, ui_path):
    texts = json.load(open(ui_path, encoding="utf-8"))["texts"]
    used = set()
    for rel in FILES:
        prev = os.path.join(out_dir, rel)
        src = prev if os.path.exists(prev) else os.path.join(src_dir, rel)
        env, target, is_bundle = load(data_dir, src, rel)
        n = 0
        for o, kind, nodes, tree in text_objects(data_dir, env, target, is_bundle):
            if (rel, o.path_id) in NO_CYRILLIC:
                continue
            fields = ["m_text"] if kind == "tmp" else list(ACH_FIELDS)
            hit = False
            for fld in fields:
                if tree.get(fld) in texts:
                    used.add(tree[fld])
                    tree[fld] = texts[tree[fld]]
                    hit = True
            if hit:
                o.save_typetree(tree, nodes)
                n += 1
        if n == 0 and src != prev:
            print(f"{rel}: nothing to translate, left untouched")
            continue
        data = target.save(packer="lz4") if is_bundle else target.save()
        out = os.path.join(out_dir, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        # read the headers of the input before overwriting it
        h_src = headers(src, data_dir, rel)
        with open(out, "wb") as fh:
            fh.write(data)
        h_out = headers(out, data_dir, rel)
        bad = [k for k in h_src if h_src[k] != h_out.get(k)]
        assert not bad, f"MonoBehaviour headers changed in {rel}: {bad[:5]}"
        print(f"{rel}: {n} objects translated, {len(h_src)} MonoBehaviour headers verified")
    unused = sorted(set(texts) - used)
    print(f"{len(used)} of {len(texts)} translations used" + (f"; unused: {unused[:5]}" if unused else ""))


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "dump":
        dump(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 6 and sys.argv[1] == "apply":
        apply(*sys.argv[2:6])
    else:
        sys.exit(__doc__)
