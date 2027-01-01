# GMBlender

Change a model, a material, a light or a camera in Blender, and the running GameMaker game changes at once. No export, no
restart. When the level is finished, one button saves it as files that the game loads without Blender.

![The same island in Blender and in the running game, after a hill, a new roof and 13 new objects were added in Blender](docs/pictures/both.jpg)

- **Live:** meshes, materials and pictures, lights, cameras, parents, instances, armatures, shape keys, animations, and custom
  properties as game data. Only what changed is sent.
- **Back to Blender:** what you click in the game is selected in Blender, and the game's camera can follow Blender's 3D view.
- **The same picture:** GMBlender's shader follows Blender's lights, materials and colour management (AgX, Filmic, Standard).
- **The finished game** needs neither Blender nor the add-on: it loads a standard `.glb` and a `.json`.

GMBlender isn't made or endorsed by the Blender Foundation or by YoYo Games.

## When to use it

**A good choice for:**

- Building a 3D level in Blender while the game shows every change at once, without exporting.
- Using Blender as a level editor: custom properties mark where coins, enemies and starts go.
- Checking a scene on a real phone while you edit it on the computer.

**Better with something else:**

- Scenes that need shadows or reflections: it draws neither, but GMRender3D can draw the scenes you save with it.
- Only loading finished models: GMglTF is enough, reads FBX and OBJ too, and needs no add-on in Blender.
- People who don't use Blender: GMTrenchBroom's editor is made for building rooms and doors.

## Two parts, two licences

| Part | Folder | Licence |
|---|---|---|
| The GameMaker side | `source/` | Free to use, also in games you sell, with the credit line **"Uses GMBlender by Kaguva"**: see [LICENSE](LICENSE) |
| The Blender add-on, *GMBlender Link* | `blender_addon/` | GNU GPL 3 or later, because it runs inside Blender and uses its Python interface: see [its LICENSE](blender_addon/gmblender_link/LICENSE) |

They are two separate programs. They share no code and only talk over a local connection that
[docs/PROTOCOL.md](docs/PROTOCOL.md) describes. Your game contains only the first part, so the GPL doesn't reach it, and what you make with
Blender is yours. (This is how we understand the licences, not legal advice.)

## Start

**In Blender** (5.0 or newer; tested with 5.2.5 LTS):

1. Make the add-on's zip with `python tools/make_addon.py` (it appears in `output/`), or download it if you were given one.
2. *Edit > Preferences > Get Extensions*, the arrow at the top right, *Install from Disk...*, and choose the zip.
3. Open `samples/island.blend`, `samples/harbour.blend` or a scene of yours. In the 3D view press **N**, choose the **GameMaker** tab, then **Start the Link**.

**In GameMaker:** open `source/GMBlender_gml/GMBlender.yyp` and run it, or bring these into your project: the scripts
`GMBlender`, `GMBlender_scene`, `GMBlender_draw` and `GMBlender_files`, the object `obj_gmblender`, the shaders `sh_blender_*`, and the
extensions `GMglTF` and `ExtensionCore` with their scripts (for saved scenes), and
`GMBlenderLink` if you test on an iPhone (it only adds the text iOS shows when the game looks for your computer).

```gml
// Create
blender_start();

// Draw
blender_clear();
if (!blender_view_apply()) blender_camera_apply();     // Blender's 3D view, or the scene's camera
blender_draw();

// a click selects the same thing in Blender
if (mouse_check_button_pressed(mb_left))
{
    var _hit = blender_pick(window_mouse_get_x(), window_mouse_get_y(), window_get_width(), window_get_height());
    blender_select(_hit == undefined ? undefined : _hit.object);
}
```

Custom properties are game data: give an empty the property `spawn` in Blender, and the game finds it.

```gml
var _spawns = blender_objects_with("spawn", "coin");
for (var _i = 0; _i < array_length(_spawns); _i++)
{
    var _p = blender_position(_spawns[_i]);
    instance_create_depth(_p[0], _p[1], 0, obj_coin, { z: _p[2], worth: blender_property(_spawns[_i], "worth", 1) });
}
```

**For the finished game**, press **Save for the Game** and choose your project's `datafiles` folder. Add both files as Included Files:

```gml
blender_load("level", function(_ok, _message) { if (!_ok) show_debug_message(_message); });
```

Everything else stays the same: `blender_find`, `blender_play`, `blender_draw`... All functions: [docs/API.md](docs/API.md).

**In the demo:** the live page, the saved scene and a little game (walk, collect, see what happens at the end). A button changes between the
sample island and **Lantern Harbour**, a larger evening scene with a lighthouse, lamps and boats. Keys, mouse and touch work on all pages. Both
scenes are made by scripts in `tools/`, so you may take them apart.

![Lantern Harbour: Blender's window on the left, the running game on the right, while a house is being moved](docs/pictures/harbour.jpg)

**Axes:** Blender's (x, y, z) is (x, -y, z) in the game, with Z up.

## A phone or another computer

1. In the panel, turn on **Let other devices connect** before you start the link. It shows an address and a 6-digit code.
2. In the game: `blender_start({ host: "<the address>", code: "<the code>" })`. Blender remembers the device afterwards.

Without that switch the link listens on your own computer only. The connection isn't encrypted: use it at home, not in
a café's network. Turn the link off in the game you publish: leave `blender_start` out.

## What was really tested

The live test edits scenes with a script in Blender 5.2.5 LTS. The running game answers what it has and sends its picture, which is
compared with Blender's own render. All results are from 2026-12-18; on Windows and macOS the live test ran again on 2026-12-31, after the harbour was added to the demo.

| Where | Result | What ran |
|---|---|---|
| Windows | 142 passed, 0 failed | The live test, Blender on the same PC, 2026-12-31 |
| macOS (Apple silicon) | 142 passed, 0 failed | The same, 2026-12-31 |
| Linux (Ubuntu 24.04) | 144 passed, 0 failed | The same across a real network, paired by code. In a VirtualBox machine with the software renderer; never on a Linux computer with a graphics card |
| Browser (HTML5) | 142 passed, 0 failed | Edge without a window, with smaller loads |
| Android | 142 passed, 0 failed | Android 15 emulator, with smaller loads |
| Pixel 9 (Android 17) | 144 passed, 0 failed | A real phone, with Blender on a Mac in the same home network, paired by code (a wrong code refused first); smaller loads (2026-12-23). A mesh of 100,352 triangles in 4.0 s, the game's longest frame 26 ms. The saved scene and the little game also alone, without Blender: 5 checks passed, 59 fps in 2424 x 1080 |
| iPhone 13 | 144 passed, 0 failed | A real phone, with Blender on a Mac in the same home network, paired by code; smaller loads |
| The add-on in Blender without a window | 153 passed, 0 failed | Windows |
| The add-on in Blender with a window | 33 passed, 0 failed | Windows, with simulated keys and a real game connected; after the last change again without a game (30 passed, 0 failed). Not on macOS or Linux |
| The saved `.glb` in GMOzz | 6 of 6 moments right, every bone within 0.7 mm | Windows: the hero of the sample island, clips idle, walk and wave |

Pictures: the average difference from Blender's render is 1.2% or less. Larger ones: a scene lit only by the sky (4.4%) and the sample island (3.7%),
because Blender shades by how much sky each spot sees and the game does not, and 3000 small stones (2.4%).

The demo's pages were also walked through and looked at on Windows, macOS, Linux, in the browser, on the Android emulator, on the iPhone and on the Pixel 9 (saved scene and little game only): the
saved scene, the little game and the live page (this one not connected on Linux and in the browser). The iPhone 13 draws the sample island at 57 to 59 fps in 2532 x 1170.

Speed on an Apple silicon Mac: a mesh of 1 million triangles (156 MB) is in the game after 3.5 s, and 3000 new objects after 0.2 s. Moving 3000
objects at once takes Blender 12 ms a step. The game's longest frame was 69 ms.

One change with the harbour open, from Blender to the game and its answer back (`tests/delay.py`, Mac mini M1, busy with other work, 2026-12-31): half of them
within 0.32 s; 95 of 100 within 0.38 s for a moved object, 0.40 s for a material, 0.43 s for a lamp and 0.54 s for a mesh of 24,960 triangles.

**Nobody has tried yet:** a person working with it on a real scene, and a browser on another computer than Blender's.

## Good to know

- **No shadows and no reflections of the scene.** The sky is one colour. Transparent objects are drawn after the others, sorted by distance.
- **8 lights at once**, the strongest ones for the camera. A shape-keyed mesh shows its 4 strongest keys.
- **Materials:** a Principled BSDF with pictures, vertex colours, a normal map and multiplications. What can't be shown is
  listed in the panel and in the material's `warn`. No mipmaps: very fine patterns flicker far away.
- **Animations live** are sampled from the keys. If a rig has constraints or drivers, select it and press **Bake Clips**. Saved files always include
  them.
- **Modifiers on a mesh with shape keys** can't be shown live, and the panel says so.
- Pictures are sent with power-of-two sides of at most 2048 (you can choose up to 4096 in the preferences).
- **Giving your `.blend` away:** the add-on keeps no full path in it, and none in the `.glb` and `.json`. Blender itself does: it stores the
  folder its file browsers last showed, often with your account's name. `python tools/check_files.py yours.blend` finds such paths.
- **Other engines:** the `.glb` is standard glTF 2.0, and [docs/SCENE_FILES.md](docs/SCENE_FILES.md) describes the `.json`.

## Tests

[docs/TESTING.md](docs/TESTING.md) says how to run them, and what still needs a person.

## Support

GMBlender is free, also in games that you sell (see the licence). If it helps your game, you can support Kaguva
on Ko-fi: https://ko-fi.com/kaguva. Tips pay for new extensions and test devices. They are never required.
