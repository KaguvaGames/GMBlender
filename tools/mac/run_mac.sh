#!/bin/bash
# Builds the demo for macOS with Igor (VM) and runs tests/scenario.py with it: a Blender without a window and the game in
# the logged-in desktop session.
#     BLENDER=~/gmblender/Blender.app/Contents/MacOS/Blender bash tools/mac/run_mac.sh [work folder] [steps,comma]
# Igor then makes and signs the .app, which fails over SSH (the keychain is locked), but the game data is done by then
# and the runner only needs that.
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="${1:-/tmp/gmx_gmblender}"
BLENDER="${BLENDER:-$HOME/gmblender/Blender.app/Contents/MacOS/Blender}"
RT=$(ls -d /Users/Shared/GameMakerStudio2/Cache/runtimes/runtime-* | sort -V | tail -1)
IGOR="$RT/bin/igor/osx/arm64/Igor"
UF=$(dirname "$(ls -t "$HOME/Library/Application Support/GameMakerStudio2"/*/licence.plist | head -1)")
YYP="$ROOT/source/GMBlender_gml/GMBlender.yyp"
BIN="$WORK/bin"; OUT="$WORK/out"
mkdir -p "$WORK"; rm -rf "$WORK/bin" "$WORK/out" "$WORK/cache" "$WORK/temp"; mkdir -p "$BIN" "$OUT"

echo "== igor ($(basename "$RT"))"
(cd "$WORK" && "$IGOR" -j=8 "--project=$YYP" --config=Default "--rp=$RT" "--uf=$UF" "--cache=$WORK/cache" "--temp=$WORK/temp" \
    "--of=$BIN/game.ios" "--tf=$BIN/game.zip" -r=VM -- mac PackageZip > "$OUT/igor.log" 2>&1)
if [ ! -f "$BIN/assets/game.ios" ]; then echo "COMPILE FAILED"; grep -E "Error|error" "$OUT/igor.log" | head -20; exit 1; fi
cp "$BIN/assets/game.ios" "$BIN/game.ios"; DATA="$BIN/game.ios"

echo "== run"
export BLENDER_USER_RESOURCES="$WORK/blender_user"     # nothing of this Mac's own Blender is read or written
GMBLENDER_OUT="$OUT" GMBLENDER_ONLY="${2:-}" "$BLENDER" --background --factory-startup --python "$ROOT/tests/scenario.py" -- 47800 > "$OUT/server.log" 2>&1 &
SERVER=$!
open -n -a "$RT/mac/YoYo Runner.app" --env GMBLENDER_TEST=1 --stdout "$OUT/runner.log" --stderr "$OUT/runner.log" --args -game "$DATA"
SECS=0
while kill -0 $SERVER 2>/dev/null && [ $SECS -lt "${SECONDS_MAX:-500}" ]; do sleep 1; SECS=$((SECS + 1)); done
kill $SERVER 2>/dev/null && echo "TIMED OUT"
sleep 2; pkill -f "game $DATA"
grep -v "^$\|^Fra:\|INFO\|Saved:\|Deprec\|use_nodes\|Time:\|^[0-9:. ]*|" "$OUT/server.log" | tail -80
