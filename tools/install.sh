#!/bin/zsh
# Install (default) or uninstall the Russian patch into the Steam copy of The Pale Beyond.
#   tools/install.sh            copy work/patched/* into the game
#   tools/install.sh uninstall  restore originals from backup/original (checksums verified)
set -euo pipefail
ROOT=${0:A:h:h}
DATA="$HOME/Library/Application Support/Steam/steamapps/common/The Pale Beyond/The Pale Beyond.app/Contents/Resources/Data"
AA="$DATA/StreamingAssets/aa/StandaloneOSX"

if pgrep -f "The Pale Beyond.app/Contents/MacOS" >/dev/null; then
  echo "The game is running, quit it first." >&2; exit 1
fi

if [[ "${1:-install}" == "uninstall" ]]; then
  SRC="$ROOT/backup/original"
  (cd "$SRC" && shasum -a 256 -c SHA256SUMS >/dev/null) || { echo "backup checksum mismatch" >&2; exit 1; }
else
  SRC="$ROOT/work/patched"
fi

for f in "$SRC"/*.assets "$SRC"/level0 "$SRC"/level1; do
  [[ -f "$f" ]] && cp "$f" "$DATA/" && echo "-> ${f:t}"
done
for f in "$SRC"/aa/*.bundle(N); do
  cp "$f" "$AA/" && echo "-> aa/${f:t}"
done
for f in "$SRC"/Managed/*.dll(N); do
  cp "$f" "$DATA/Managed/" && echo "-> Managed/${f:t}"
done
echo "done (${1:-install})"
