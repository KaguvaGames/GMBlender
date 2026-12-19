#!/bin/bash
# The live test on an Android emulator, with a Blender without a window on the same Mac (the emulator sees it as 10.0.2.2):
#     bash tools/mac/run_emulator.sh <apk of tools/windows/apk.ps1 -Autotest> [work folder] [steps,comma]
# An emulator must be running. SERIAL: which one (default emulator-5554).
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APK="${1:?apk}"; WORK="${2:-/tmp/gmblender_emulator}"; P=com.kaguva.gmblender
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
A="$ANDROID_HOME/platform-tools/adb -s ${SERIAL:-emulator-5554}"
BLENDER="${BLENDER:-$HOME/gmblender/Blender.app/Contents/MacOS/Blender}"
rm -rf "${WORK:?}/out"; mkdir -p "$WORK/out"
export BLENDER_USER_RESOURCES="$WORK/blender_user"     # nothing of this Mac's own Blender is read or written
$A uninstall $P > /dev/null 2>&1; $A install -r -g "$APK" 2>&1 | tail -1
GMBLENDER_LEAN=1 GMBLENDER_OUT="$WORK/out" GMBLENDER_ONLY="${3:-}" "$BLENDER" --background --factory-startup --python "$ROOT/tests/scenario.py" -- 47800 > "$WORK/server.log" 2>&1 &
SERVER=$!
$A logcat -c
ACT=$($A shell cmd package resolve-activity --brief $P | tr -d '\r' | tail -1)
$A shell am start -W -n "$ACT" 2>&1 | grep -E "Status|Error"
SECS=0
while kill -0 $SERVER 2>/dev/null && [ $SECS -lt "${SECONDS_MAX:-900}" ]; do
    sleep 3; SECS=$((SECS + 3))
    $A shell pidof $P > /dev/null || { [ $SECS -gt 15 ] && echo "the game has gone after $SECS s" && sleep 5 && break; }
done
kill $SERVER 2>/dev/null && echo "BLENDER WAS STOPPED"
PID=$($A shell pidof $P | tr -d '\r')
$A logcat -d ${PID:+--pid=$PID} > "$WORK/logcat.txt"; $A exec-out screencap -p > "$WORK/screen.png"
$A shell am force-stop $P; $A uninstall $P > /dev/null
grep -E "FATAL|signal [0-9]+ \(SIG|UnsatisfiedLink|dlopen failed" "$WORK/logcat.txt" | head -8
grep -v "^$\|^Fra:\|INFO\|Saved:\|Deprec\|use_nodes\|Time:\|^[0-9:. ]*|" "$WORK/server.log" | tail -90
