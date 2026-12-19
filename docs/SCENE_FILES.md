# The saved scene: `<name>.glb` and `<name>.json`

**Save for the Game** in Blender's panel writes two files. This page describes them well enough to read them with another
engine or renderer, without any of GMBlender's code.

- `<name>.glb` is a standard glTF 2.0 binary file, written by Blender's own exporter. Any glTF reader loads it by itself:
  meshes, materials, pictures, skins, shape keys, animations, and simple versions of the cameras and lights
  (`KHR_lights_punctual`).
- `<name>.json` is UTF-8 JSON. It holds what glTF has no place for, or keeps differently: custom properties, the light
  values as Blender has them, the sky, camera details, hidden objects, collections, rigid bodies and Blender's colour
  management. **Nothing in the .glb depends on it**: a reader may take only the parts it wants.

## Axes: the two files differ

| | Right | Forward | Up | Handed |
|---|---|---|---|---|
| Blender | +X | +Y | +Z | right |
| `.glb` (the glTF standard) | +X | -Z | +Y | right |
| `.json` (GameMaker) | +X | -Y | +Z | left |

A point of the `.json` (x, y, z) is the `.glb`'s point **(x, z, y)**, and the other way round. Both use metres (Blender's units).

`place` and `rest` hold matrices as 12 numbers: the x axis, the y axis, the z axis, the position. With
`p' = p.x * X + p.y * Y + p.z * Z + T`:

```
[Xx, Xy, Xz,  Yx, Yy, Yz,  Zx, Zy, Zz,  Tx, Ty, Tz]
```

To get the same matrix in the `.glb`'s axes, swap the Y and Z **axes** with each other, and swap the second and third
number **inside each** axis and the position:

```
X' = (Xx, Xz, Xy)    Y' = (Zx, Zz, Zy)    Z' = (Yx, Yz, Yy)    T' = (Tx, Tz, Ty)
```

A camera or a light looks along the **-Z axis of its own matrix**, in the `.json` as in Blender. The swap above moves that
direction to -Y' of the converted matrix. Blender's exporter turns camera and light nodes so that they look along -Z, as
glTF wants. So for the look direction of a `.json` camera or light in the `.glb`'s axes, use `(-Zx, -Zz, -Zy)`.

Angles in the `.json` are in degrees. Colours are **linear light** (Rec. 709 primaries), not sRGB, and may be above 1.

## How the two files are matched

By **name**. `objects[].name` is the name of the `.glb`'s node, and material names are the same in both files. Blender's
names are unique among objects. Nodes of the `.glb` that the `.json` doesn't list are bones or copies made by instances.

## The top of the `.json`

| Field | What it is |
|---|---|
| `gmblender` | The version of this format: `1`. A reader should refuse other numbers |
| `blender` | The Blender that wrote it, such as `"5.2.5 LTS"` |
| `scene` | The scene, below |
| `objects` | A list, in no special order: a parent may come after its children |
| `lights`, `cameras` | `{"<number>": {...}}`. An object's `data` is the number. Objects can share one |
| `materials` | `{"<name>": {...}}` |
| `look` | Blender's colour management as a table. May be missing |
| `clips` | The animations, below. An empty list when they weren't saved |

Readers should ignore fields they don't know.

## `scene`

| Field | What it is |
|---|---|
| `name`, `file` | The scene's name, and the .blend file's name without its folder |
| `sky` | `[r, g, b]` linear: the world's background colour times its strength. One colour: pictures and sky textures aren't saved |
| `camera` | The name of the active camera object, or `""` |
| `rate`, `frames` | Frames per second, and `[first, last]` |
| `unit` | Blender's unit scale: metres per unit, for information only |
| `look` | The view transform's name: `"AgX"`, `"Filmic"`, `"Standard"`... |
| `props` | The scene's custom properties, below |

## `objects[]`

| Field | When | What it is |
|---|---|---|
| `name` | always | The name of the node in the `.glb` |
| `kind` | always | `"mesh"` (also curves, texts and surfaces), `"light"`, `"camera"`, `"empty"`, `"armature"` or `"other"` |
| `parent` | always | The parent object's name, or `""` |
| `place` | always | 12 numbers: the matrix **in its parent's space**; in the world when it has no parent |
| `bone` | child of a bone | The bone's number in the parent's `bones`. Then `place` is relative to the posed bone, not to the armature |
| `shown` | always | `false`: hidden in Blender's 3D view. Hidden objects are in both files |
| `source` | instances | `true`: this object is only the original of copies |
| `props` | it has some | Custom properties, below |
| `groups` | always | The names of the collections it is in |
| `mats` | meshes | Its material names, one per slot (`""`: an empty slot) |
| `rig` | skinned meshes | The name of the armature |
| `weights` | shape keys | Their values from 0 to 1, without the basis, in the `.glb`'s target order |
| `bones`, `pose` | armatures | Below |
| `data` | lights, cameras | The key in `lights` or `cameras` |
| `empty`, `size` | empties | The way Blender draws it (`"plain_axes"`, `"cube"`, `"sphere"`...) and its size |
| `body` | rigid bodies | `type` (`"active"`, `"passive"`), `shape` (`"box"`, `"sphere"`, `"capsule"`, `"convex_hull"`, `"mesh"`...), `mass` (kg), `grip` (friction), `bounce` (restitution), `kinematic` |

`bones` is `{"bones": [[name, parent's number or -1, length], ...], "rest": [12 numbers per bone]}`, where `rest` is in the
armature's space. `pose` holds 12 numbers per bone, **row by row** (Xx, Yx, Zx, Tx, then Xy..., then Xz...): how far the bone
was from its rest place when the file was saved. A `.glb` reader with its own skinning needs neither.

### Custom properties: `props`

A list of `[name, value]` pairs, in no special order: look for the name. A value is a number, a text, `true` / `false`, a list
or an object. Vectors and colours are lists of numbers. The properties of an object's data (its mesh, light or camera) are
merged in, and the object's own wins when both have the same name. They are copied as they are, so a **position or direction in a property is
still in Blender's axes**.

## `lights`

| Field | What it is |
|---|---|
| `name`, `type` | `"sun"`, `"point"`, `"spot"` or `"area"` |
| `colour` | `[r, g, b]` linear, the colour temperature already multiplied in |
| `energy` | Blender's strength with its exposure applied: **watts** of radiant power, or for a sun **W/m²** |
| `radius` | The lamp's size in metres: how soft its light is |
| `angle`, `blend` | Spots: the whole cone in degrees, and the soft part of its edge (0 to 1) |
| `size` | Areas: `[width, height]` in metres |

GMBlender turns the energy into light this way, and its pictures match Blender's:

- **Sun:** the irradiance on a surface facing it is `energy * colour`.
- **Point:** the irradiance at distance d is `energy * colour / (4 * pi * d^2)`.
- **Spot:** like a point light with the same energy. The cone only cuts it.
- **Area:** the irradiance straight in front, far away, is `energy * colour / (pi * d^2)`, and it falls off with the angle.

Light reflected by a matt white surface is that irradiance divided by pi, and `sky` is already in the same units as
reflected light. For a renderer in lumens or candelas, multiply all the lights **and** the sky by one number and
set the exposure to match. The `.glb` has lights in candela and lux by the exporter's own rules, so **use one file's lights,
never both**.

## `cameras`

| Field | What it is |
|---|---|
| `name` | The camera data's name |
| `ortho` | `true`: no perspective |
| `tall`, `wide` | How much it sees from top to bottom and from side to side: **at distance 1**, or in metres when `ortho`. The vertical angle is `2 * atan(tall / 2)` |
| `near`, `far` | The clipping distances |
| `shift` | `[x, y]`: how far the picture is moved sideways and up, as a part of its width and height |

`tall` and `wide` are for the shape of Blender's own picture. When the game's is different, GMBlender keeps all of it visible.

## `materials`

Every value is multiplied by its picture, which is in the `.glb`.

| Field | What it is |
|---|---|
| `base` | `[r, g, b, alpha]` linear |
| `metal`, `rough` | 0 to 1 |
| `spec` | Blender's *Specular IOR Level*: 0.5 is the usual 4% reflection |
| `glow` | `[r, g, b]` linear light it gives off, the strength multiplied in |
| `alpha` | `"OPAQUE"`, `"MASK"` (cut at `cutoff`) or `"BLEND"` |
| `two` | Both sides are visible |
| `unlit` | Shown as it is, without light |
| `bump` | The normal map's strength |
| `vcol` | The mesh's vertex colours are multiplied in (they are linear) |
| `nearest`, `edge` | The picture isn't smoothed; it isn't repeated |
| `texalpha`, `onlyalpha` | The picture's alpha counts; only its alpha counts, not its colours |
| `uv` | Moves the texture coordinates: 6 numbers, two rows of 2 x 3. May be missing |
| `warn` | What of the Blender material couldn't be described |
| `props` | Custom properties |

## `look`

`{"size": 32, "px": "<base64>"}`. The base64 text holds zlib-compressed bytes: a picture of 1024 x 32 RGBA pixels, 8 bits each. It
is a 32 x 32 x 32 table: 32 squares side by side, one per step of **blue**. In each, **red** goes to the right and **green** down.

Step `i` of a channel stands for the linear light `(2^(14 * i / 31) - 1) / 256`, from 0 to 64. So for light `c` the step is
`i = 31 / 14 * log2(256 * c + 1)`; mix between neighbours. What comes out is the colour for the screen (sRGB): exposure, look
and gamma are already in it. A renderer with its own tone mapping can leave the table out; its picture then
won't match Blender's.

## `clips`

`{"name", "owner", "kind", "first", "frames", "rate", "loop"}`: the object `owner` plays the `.glb`'s animation called
`name`. `kind` is `"object"` (it moves), `"pose"` (an armature's bones) or `"shape"` (shape keys). `first` is the Blender frame it starts
on, `frames` how many there are. Its length in seconds is `(frames - 1) / rate`.

## What isn't saved

Pictures or textures of the sky, shadows, volumes, particles, node set-ups that can't be described as basic PBR (see
`warn`), constraints and drivers as such (the exporter samples what they do), and sounds.
