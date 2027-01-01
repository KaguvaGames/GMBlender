#!/bin/bash
# Films the little game with Lantern Harbour, from the saved files and without Blender. The hero walks by himself; every
# picture is 1/60 s of the game, so the film is not made in real time.
#     bash tests/play.sh <game.ios> <film.mp4> [pictures] [every how many] [ffmpeg]
set -u
DATA="$1"; FILM="$2"; N="${3:-690}"; EVERY="${4:-1}"; FF="${5:-ffmpeg}"
RT=$(ls -d /Users/Shared/GameMakerStudio2/Cache/runtimes/runtime-* | sort -V | tail -1)
SAVED="$HOME/Library/Application Support/com.yoyogames.macyoyorunner/gmblender_play"
rm -rf "$SAVED"
open -n -a "$RT/mac/YoYo Runner.app" --env "GMBLENDER_PLAY=$N:$EVERY" --stdout "$FILM.log" --stderr "$FILM.log" --args -game "$DATA"
for _ in $(seq 1200); do sleep 1; pgrep -f "game $DATA" > /dev/null || break; done
cat "$SAVED"/*.raw | "$FF" -y -loglevel error -f rawvideo -pix_fmt rgba -s 1920x1080 -framerate $((60 / EVERY)) -i - -vf format=yuv420p -c:v libx264 -preset slow -crf 16 \
    -movflags +faststart -color_primaries bt709 -color_trc bt709 -colorspace bt709 "$FILM"
rm -rf "$SAVED"
