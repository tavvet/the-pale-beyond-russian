"""Dump UI text (TMP m_text) and English-looking string fields from game MonoBehaviours/ScriptableObjects."""
import sys, os, collections, json
import UnityPy
from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator

data_dir, out_path = sys.argv[1], sys.argv[2]
gen = TypeTreeGenerator("2021.3.45f2")
gen.load_local_dll_folder(os.path.join(data_dir, "Managed"))

paths = [os.path.join(data_dir, n) for n in
         ["globalgamemanagers", "globalgamemanagers.assets", "level0", "level1", "resources.assets",
          "sharedassets0.assets", "sharedassets1.assets"]]
aa = os.path.join(data_dir, "StreamingAssets", "aa", "StandaloneOSX")
paths += sorted(os.path.join(aa, f) for f in os.listdir(aa) if f.endswith(".bundle"))
env = UnityPy.load(*paths)

SKIP_NS = ("UnityEngine", "DG.", "FMOD", "Cinemachine", "TMPro")
TEXT_CLASSES = {"TextMeshProUGUI", "TextMeshPro", "Text"}
node_cache = {}
results, errors, seen_cls = [], collections.Counter(), collections.Counter()

def strings_in(node, prefix=""):
    if isinstance(node, str):
        yield prefix, node
    elif isinstance(node, dict):
        for k, v in node.items():
            if k in ("m_Script", "m_GameObject", "m_Name"):
                continue
            yield from strings_in(v, f"{prefix}.{k}" if prefix else k)
    elif isinstance(node, list):
        for i, v in enumerate(node[:2000]):
            yield from strings_in(v, f"{prefix}[{i}]")

for o in env.objects:
    if o.type.name != "MonoBehaviour":
        continue
    try:
        s = o.read(check_read=False).m_Script.read()
        cls, ns, asm = s.m_ClassName, s.m_Namespace, s.m_AssemblyName
    except Exception:
        errors["script"] += 1
        continue
    seen_cls[cls] += 1
    if cls not in TEXT_CLASSES and ns.startswith(SKIP_NS):
        continue
    full = f"{ns}.{cls}" if ns else cls
    key = (asm, full)
    if key not in node_cache:
        try:
            node_cache[key] = gen.get_nodes_up(asm.replace(".dll", ""), full)
        except Exception:
            node_cache[key] = None
    nodes = node_cache[key]
    if nodes is None:
        errors[f"nodes:{full}"] += 1
        continue
    try:
        tree = o.read_typetree(nodes, check_read=False)
    except Exception as e:
        errors[f"tree:{full}"] += 1
        continue
    fname = os.path.basename(o.assets_file.name)
    if cls in TEXT_CLASSES:
        t = tree.get("m_text", "")
        if t.strip():
            results.append((fname, cls, "", "m_text", t))
        continue
    for field, val in strings_in(tree):
        v = val.strip()
        if len(v) >= 2 and any(c.isalpha() for c in v):
            results.append((fname, cls, tree.get("m_Name", ""), field, val))

with open(out_path, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=0)
by_cls = collections.Counter(r[1] for r in results)
tmp = {r[4] for r in results if r[1] in TEXT_CLASSES}
print("TMP texts:", sum(1 for r in results if r[1] in TEXT_CLASSES), "unique:", len(tmp), "words:", sum(len(t.split()) for t in tmp))
print("string fields by class:", by_cls.most_common(40))
print("errors:", errors.most_common(15))
