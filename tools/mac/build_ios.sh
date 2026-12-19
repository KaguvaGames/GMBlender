#!/bin/bash
# Builds the demo for a real iPhone (arm64, iOS 15 or newer), NOT signed. Run it on a Mac with GameMaker and Xcode:
#     bash tools/mac/build_ios.sh [work folder]
# Result: <work>/GMBlender.app. Sign it with your own team before you install it. Works on a copy of the project.
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
W="${1:-/tmp/gmblender_ios}"; N=GMBlender
RT=$(ls -d /Users/Shared/GameMakerStudio2/Cache/runtimes/runtime-* | sort -V | tail -1)
UF=$(dirname "$(ls -t "$HOME/Library/Application Support/GameMakerStudio2"/*/licence.plist | head -1)")
rm -rf "${W:?}/proj" "${W:?}/cache" "${W:?}/temp" "${W:?}/bin" "${W:?}/dd" "${W:?}/$N.app"; mkdir -p "$W/proj"
cp -R "$ROOT/source/GMBlender_gml/." "$W/proj/"

(cd "$W" && "$RT/bin/igor/osx/arm64/Igor" -j=8 "--project=$W/proj/$N.yyp" --config=Default "--rp=$RT" "--uf=$UF" "--cache=$W/cache" \
    "--temp=$W/temp" "--of=$W/bin/game.ios" "--tf=$W/bin/$N.ipa" -r=VM -- ios Package > "$W/igor.log" 2>&1)
X="$W/bin/$N"
[ -d "$X/$N.xcodeproj" ] || { echo "NO XCODE PROJECT"; grep -i error "$W/igor.log" | head; exit 1; }
for z in "$W"/proj/extensions/*/iOSSourceFromMac/*.zip; do [ -f "$z" ] && unzip -q -o "$z" -d "$X/Fw"; done
(cd "$X" && xcodebuild -project "$N.xcodeproj" -scheme "$N" -configuration Release -sdk iphoneos -destination "generic/platform=iOS" \
    -derivedDataPath "$W/dd" CODE_SIGNING_ALLOWED=NO IPHONEOS_DEPLOYMENT_TARGET=15.0 ARCHS=arm64 build > "$W/xcodebuild.log" 2>&1)
grep -q "BUILD SUCCEEDED" "$W/xcodebuild.log" || { echo "XCODEBUILD FAILED"; grep -E "error:|Undefined|referenced from" "$W/xcodebuild.log" | sort -u | head -20; exit 1; }
cp -R "$W/dd/Build/Products/Release-iphoneos/$N.app" "$W/"
# GameMaker 2024.14 has no UIScene support, and iOS 27 stops apps linked with its SDK that lack it: for test builds, say SDK 18
B="$W/$N.app/$N"; vtool -set-build-version 2 15.0 18.0 -replace -output "$B.t" "$B" 2> /dev/null && mv "$B.t" "$B" && chmod +x "$B"
otool -l "$W/$N.app/$N" | grep -A4 LC_BUILD_VERSION | grep "minos\|sdk"
for k in CFBundleIdentifier MinimumOSVersion NSLocalNetworkUsageDescription; do echo "$k: $(/usr/libexec/PlistBuddy -c "Print :$k" "$W/$N.app/Info.plist" 2>&1)"; done
du -sh "$W/$N.app"; echo "APP OK"
