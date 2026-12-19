#!/bin/bash
# The live test on Linux. Run it on the Linux computer, in (or over SSH beside) a logged-in desktop session:
#     bash tools/linux/run_linux.sh <folder of the built game> [steps,comma]
# The folder is what GameMaker makes for Linux: the program GMBlender with its assets/ beside it.
#
# Blender on this computer:        BLENDER=<path to blender> bash tools/linux/run_linux.sh ...
# Blender on another one:          start tests/scenario.py there with "-- 47800 1" (it lets other devices in), then here
#     GMBLENDER_HOST=<its address> GMBLENDER_CODE=<a wrong code>,<the code> bash tools/linux/run_linux.sh ...
#   The test's code is 246810; the wrong one before it checks that it is refused.
# RUNNER_LIBS: a folder with libraries the runner needs and a newer system no longer has.
# In a VirtualBox machine set LIBGL_ALWAYS_SOFTWARE=1: its imitation graphics card (SVGA3D) leaves out many of the small
#   objects when thousands are drawn, a different half each time. Mesa's software renderer draws them all.
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
GAME="$(cd "${1:?folder of the built game}" && pwd)"
WORK="${WORK:-/tmp/gmblender_test}"
mkdir -p "$WORK/out"
export DISPLAY="${DISPLAY:-:0}" XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
[ -z "${XAUTHORITY:-}" ] && [ -f "$XDG_RUNTIME_DIR/gdm/Xauthority" ] && export XAUTHORITY="$XDG_RUNTIME_DIR/gdm/Xauthority"
SERVER=
if [ -n "${BLENDER:-}" ]; then
    BLENDER_USER_RESOURCES="$WORK/blender_user" GMBLENDER_OUT="$WORK/out" GMBLENDER_ONLY="${2:-}" \
        "$BLENDER" --background --factory-startup --python "$ROOT/tests/scenario.py" -- 47800 > "$WORK/server.log" 2>&1 &
    SERVER=$!
fi
cd "$GAME" || exit 2
GMBLENDER_TEST=1 LD_LIBRARY_PATH="$GAME/assets:${RUNNER_LIBS:-}:${LD_LIBRARY_PATH:-}" timeout -k 5 "${SECONDS_MAX:-600}" ./GMBlender > "$WORK/game.log" 2>&1 < /dev/null
echo "the game ended with $?"
if [ -n "$SERVER" ]; then
    for _ in 1 2 3 4 5 6 7 8; do kill -0 $SERVER 2>/dev/null && sleep 1; done
    kill $SERVER 2>/dev/null
    grep -v "^$\|^Fra:\|INFO\|Saved:\|Deprec\|use_nodes\|Time:\|^[0-9:. ]*|" "$WORK/server.log" | tail -80
fi
