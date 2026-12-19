#!/bin/bash
# Copies the repo's sources (no build outputs) to a Windows test PC over SSH:  sync.sh <ssh name> [folder there]
H="${1:?ssh name of the PC}"; D="${2:-C:\\gmx\\gmblender\\repo}"
cd "$(dirname "$0")/../.."
ssh "$H" "(if exist $D rmdir /s /q $D) & mkdir $D" 2>/dev/null
tar cf - --exclude=.git --exclude=output --exclude=__pycache__ --exclude=iOSSourceFromMac --exclude=AndroidSource . | ssh "$H" "cd /d $D && tar xf -" 2>/dev/null
