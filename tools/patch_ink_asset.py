"""Replace the Ink story TextAsset inside an assets file.

usage: patch_ink_asset.py <in .assets> <story.json> <out .assets> [TextAsset name]
"""
import json
import sys

import UnityPy

src, story_path, out = sys.argv[1:4]
name = sys.argv[4] if len(sys.argv) > 4 else "ThePaleBeyondAlphaScript"

story = open(story_path, encoding="utf-8-sig").read()
json.loads(story)  # must be valid JSON

env = UnityPy.load(src)
hits = [o for o in env.objects if o.type.name == "TextAsset" and o.read().m_Name == name]
assert len(hits) == 1, f"expected one TextAsset {name!r}, found {len(hits)}"
ta = hits[0].read()
had_bom = ta.m_Script.startswith("﻿")
ta.m_Script = ("﻿" if had_bom else "") + story
ta.save()
with open(out, "wb") as f:
    f.write(env.file.save())

check = [o for o in UnityPy.load(out).objects if o.type.name == "TextAsset" and o.read().m_Name == name][0].read().m_Script
assert check.lstrip("﻿") == story
print(f"{name}: written to {out} ({len(story.encode('utf-8'))} bytes of JSON, BOM={had_bom})")
