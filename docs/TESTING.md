# Testing GMBlender

All tests use a Blender you can simply unpack. Give it its own folder with the environment variable
`BLENDER_USER_RESOURCES`, so it neither reads nor changes the settings of your own Blender.

## The tests

| Test | What it checks | How |
|---|---|---|
| `tests/test_server.py` | The connection alone: pairing, what is sent and what isn't, slow games, lost connections | `python tests/test_server.py` (needs numpy) |
| `tests/blender_test.py` | The add-on in a real Blender without a window, with a small client in Python in the place of the game | `blender --background --factory-startup --python tests/blender_test.py` |
| `tests/scenario.py` | **Both sides.** A script edits scenes in Blender; the running game says what it has and sends its picture, which is compared with Blender's own render | the runners below |
| `tools/check_files.py` | That the files we hand out (sample, demo scene, add-on zip) hold no path of the computer they were made on, also inside a packed `.blend` | `python tools/check_files.py` |
| `tests/window_test.py` | The add-on in a Blender with a window, used with keys: install from the zip, panel, moving, undo and redo, edit mode, selecting, saving, disabling | `blender --factory-startup --enable-event-simulate --python tests/window_test.py -- <zip> <folder for pictures>` |
| `tests/film.py` | Not a test: films Blender and the game side by side, picture by picture (Windows) | `blender --factory-startup --python tests/film.py -- 47800`, with the demo beside it |
| `tests/promo.py` | Not a test: films Lantern Harbour in Blender beside the running game, one clip for each thing the live link does (move, paint, light, shape, animate, add, look). Tried on a Mac only | `GMBLENDER_CLIP=move blender --factory-startup -p 0 0 825 928 --python tests/promo.py -- 47800`, with the demo beside it |
| `tests/play.sh` | Not a test: films the little game with the saved harbour, without Blender (Mac) | `bash tests/play.sh <game.ios> <film.mp4>` |

The runners build the demo and start both programs:

- **Windows:** `tools/windows/run_windows.ps1`, or `run_task.ps1` from SSH.
- **Mac:** `tools/mac/run_mac.sh`.
- **Linux:** `tools/linux/run_linux.sh`. In a virtual machine use `LIBGL_ALWAYS_SOFTWARE=1`: VirtualBox's graphics card leaves out objects when
  thousands are drawn.
- **Browser:** `tools/web/run_web.ps1`. On one test PC the antivirus (Bitdefender) began refusing to let PowerShell read this script; there was
  no message, only "access is denied". Use another computer, or decide for yourself whether to allow it.
- **Android:** `tools/windows/apk.ps1 -Autotest` makes the APK; Blender runs on the emulator's computer.

Useful switches (environment variables): `GMBLENDER_ONLY=test_axes,end` runs some steps only; `GMBLENDER_LEAN=1` uses smaller loads, for
browsers and emulators.

## Linux in a virtual machine: stones that aren't drawn

With VirtualBox's graphics card (SVGA3D), a picture of 3000 small stones lacked about half of them, a different half each time. It is that card's driver:

- The game had all 3000 objects, each in its right place: 2963 were drawn and 37 were outside the view.
- The same build on the same machine with Mesa's software drawing (`LIBGL_ALWAYS_SOFTWARE=1`) shows them all, 5 times out of 5. The difference
  from Blender's render is then 0.0243, the same as on Windows and macOS.
- With it the complete live test passes there: 144 of 144. With the virtual card only this picture fails.

Not tried on a Linux computer with a real graphics card.

## Walking through the demo

The live test draws into a surface of its own, so it can't see a page that sets its camera wrongly. `GMBLENDER_SHOTS=1` walks through the
demo's pages, saves a picture of each (`gmblender_shot_*.png`) and writes `gmblender_shot_log.txt`: frames per second, whether the hero's red hat
is where it should be in the picture and above his feet, and whether a tap reaches the ground it points at. `RESULT: FAILED` when one is wrong.
`GMBLENDER_SHOTS=saved` walks only through the pages that need no Blender: passed on Windows and macOS on 2026-12-31. It found that the glow
around the harbour's lamps caught the taps; the demo now lets a tap go through it.
With `GMBLENDER_HOST` (and `GMBLENDER_CODE`) the live page waits up to 2 minutes for Blender on another device. Look at the pictures too.

On an iPhone the first connection asks for the local network, and somebody has to tap Allow. Deleting the app can make it ask again.

## False alarms the tests look for

- A refused, wrong or missing code, and too many wrong codes.
- Looking at an unchanged scene again must send nothing big; moving one object must not send its mesh.
- A slow game must not collect old changes, and a slow computer must still finish a big scene.
- Saving the scene must change nothing in the open file. Disabling the add-on must close the port.
- A new file must leave nothing behind in the game's memory.

## What needs a person

1. **Your own work in your own Blender.** Install the zip, start the link, and work for half an hour on a real scene. Watch the panel's warnings.
2. **Your eyes on the picture:** the same scene in Blender's *Rendered* view and in the game.
3. **A phone:** turn on *Let other devices connect*, open the demo, *Connect*, type the address and the code. On an iPhone, answer
   the question about the local network with yes.
4. **The finished game:** save a scene of yours into a project's `datafiles`, close Blender and run the game.
