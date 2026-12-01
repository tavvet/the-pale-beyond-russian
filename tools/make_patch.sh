#!/bin/zsh
# Build the Russian patch from your own copy of The Pale Beyond (Steam, macOS) and install it.
#   tools/make_patch.sh               build and install
#   tools/make_patch.sh --no-install  build into work/patched only
# Env: PYTHON (default python3, needs requirements.txt), PALE_DATA (the game's .app/Contents/Resources/Data).
set -euo pipefail
ROOT=${0:A:h:h}
cd "$ROOT"
PY=${PYTHON:-python3}
DATA=${PALE_DATA:-"$HOME/Library/Application Support/Steam/steamapps/common/The Pale Beyond/The Pale Beyond.app/Contents/Resources/Data"}
AA="$DATA/StreamingAssets/aa/StandaloneOSX"
BK="$ROOT/backup/original"

[[ -d "$DATA" ]] || { echo "game data not found: $DATA (set PALE_DATA)" >&2; exit 1; }

# 1. keep pristine copies of every file the patch touches; the patch is made for one game version
if [[ ! -f "$BK/SHA256SUMS" ]]; then
  echo "== backing up original game files"
  mkdir -p "$BK/aa"
  while read -r sum name; do
    mkdir -p "$BK/${name:h}"
    if [[ $name == aa/* ]]; then cp "$AA/${name#aa/}" "$BK/$name"; else cp "$DATA/$name" "$BK/$name"; fi
  done < tools/original.sha256
  cp tools/original.sha256 "$BK/SHA256SUMS"
fi
(cd "$BK" && shasum -a 256 -c SHA256SUMS >/dev/null) || {
  echo "backup/original does not match the game version this patch was made for (tools/original.sha256)." >&2
  echo "If the game was patched before, restore it in Steam (Verify integrity) and delete backup/." >&2
  exit 1; }

# 2. the Ink story from the original game files
echo "== extracting the story"
mkdir -p work/ink
"$PY" -I - "$BK/sharedassets0.assets" work/ink/original.json <<'EOF'
import sys, UnityPy
env = UnityPy.load(sys.argv[1])
ta = [o.read() for o in env.objects if o.type.name == "TextAsset" and o.read().m_Name == "ThePaleBeyondAlphaScript"][0]
open(sys.argv[2], "w", encoding="utf-8").write(ta.m_Script.lstrip("﻿"))
EOF

# 3. translation units (English text comes from your copy, see tools/tl_units.py), then the Russian story
[[ -f work/tl/units.json ]] || "$PY" -I tools/tl_units.py rehydrate work/ink/original.json work/tl
echo "== building the Russian story"
"$PY" -I tools/tl_build.py work/ink/original.json work/tl work/tl/ru_build.json

# 4. fonts with Cyrillic, then the story into sharedassets0.assets (always from pristine originals)
echo "== patching fonts"
rm -rf work/patched
mkdir -p work/patched
"$PY" -I tools/patch_fonts.py "$DATA" "$BK" work/patched \
  fonts/EBGaramond-Medium.ttf fonts/Kurale-Regular.ttf 1.0 0.9
echo "== patching the story"
"$PY" -I tools/patch_ink_asset.py work/patched/sharedassets0.assets work/tl/ru_build.json work/patched/sharedassets0.assets.new
mv work/patched/sharedassets0.assets.new work/patched/sharedassets0.assets

# 5. interface outside the story: TextMeshPro texts and achievements, then strings in the game code
echo "== patching interface texts"
"$PY" -I tools/patch_ui.py apply "$DATA" "$BK" work/patched translation/ui.json
echo "== patching strings in Assembly-CSharp.dll"
command -v dotnet >/dev/null || { echo "dotnet SDK not found (needed for tools/csstrings)" >&2; exit 1; }
dotnet build tools/csstrings -c Release -o work/csstrings-bin >/dev/null
mkdir -p work/patched/Managed
dotnet work/csstrings-bin/csstrings.dll patch "$BK/Managed/Assembly-CSharp.dll" translation/ui_code.json \
  work/patched/Managed/Assembly-CSharp.dll "$DATA/Managed"
# text the code builds at run time from game data (crew badges, time of day): translated where it is displayed
dotnet work/csstrings-bin/csstrings.dll wrap work/patched/Managed/Assembly-CSharp.dll translation/ui_wrap.json \
  work/patched/Managed/Assembly-CSharp.dll "$DATA/Managed"

# 6. install
[[ "${1:-}" == "--no-install" ]] && { echo "built into work/patched (not installed)"; exit 0; }
zsh tools/install.sh
