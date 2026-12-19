# The live link, protocol 1

What travels between Blender and the game. The two halves of GMBlender are separate programs with separate licences, and this
is all they share. Anyone may write another half from this page.

Blender is the server: a WebSocket (RFC 6455) on TCP port **47800**, at `127.0.0.1` unless the user lets other devices connect. It isn't
encrypted: it is meant for one computer or a home network, not for the internet.

All numbers are little-endian. Lengths are in bytes. Axes and matrices are GameMaker's, as [SCENE_FILES.md](SCENE_FILES.md)
describes them: Blender's (x, y, z) is (x, -y, z) here, and a matrix is 12 numbers.

## Getting in

1. The game opens the **main channel** and sends, as a text or binary message:
   `{"t": "hello", "protocol": 1, "game": "name", "platform": "Windows", "channels": 16, "blocks": 1, "deflate": true, "code": "", "token": ""}`
   - `channels`: how many data channels it wants (0 to 16). `blocks`: how many 4064-byte blocks fit in one blob message (1 to 8).
   - `deflate`: it can unpack zlib. `code`, `token`: see below.
2. Blender answers `welcome` or `refused`, and closes after `refused`.
   - `{"t": "welcome", "protocol": 1, "session": "...", "channels": 16, "token": "..."}` and facts about Blender, such as its version.
   - `{"t": "refused", "why": "...", "wait": 0}`: `protocol` (another version), `code` (a code is needed), `wrong_code`, or
     `wait` (too many wrong codes: try again after `wait` seconds).
3. For each data channel the game opens one more WebSocket and sends `{"t": "data", "session": "..."}`. Blender answers on it
   with plain JSON, `{"t": "channel", "n": 0}`: its number. After that the game sends nothing more on it.

**Who needs a code.** A game on the same computer doesn't. Any other device does, and so does a web page that this
computer didn't serve itself: every page open in a browser could try this port. The code is 6 digits, shown in Blender's panel. The answer to the
right code carries a `token`; the game keeps it and sends it next time instead. Blender keeps only its SHA-256. After 5 wrong codes
an address has to wait 60 seconds.

**Why so many channels.** GameMaker reads about 32 KB per frame from one WebSocket. Several together are faster. Each block of a
blob always uses the same channel (block number modulo channels), so an old version can't arrive after a newer one.

**Why short messages that say their length.** GameMaker reads messages over 4096 bytes slowly, so none is longer, except blob pieces when a
game asks for `blocks` above 1 (browsers do). The length follows from every header, so a game that gets a message in several parts, or two at once,
can still tell them apart. GameMaker was never seen doing that in the tests: it is a safeguard.

## From the game (JSON, one per message)

| `t` | What it says |
|---|---|
| `ack` | `{"n": bytes}`: it has dealt with this many bytes in all. See flow control |
| `select` | `{"ids": [numbers], "add": false}`: select these objects in Blender |
| `send` | `{"name": "...", "value": ...}`: for the user's own scripts in Blender |
| `bye` | It leaves |

The first message may have 64 KB, the others 1 MB. A game that is silent for 20 seconds is dropped.

## From Blender (binary; the first byte is the kind)

| Kind | Header | Then |
|---|---|---|
| 1 JSON | `u8 1, u8 flags, u16 length` | UTF-8 text. Flag 1: the rest follows in the next kind 1 message |
| 2 blob piece | `u8 2, u8 flags, u16 0, u32 id, u32 version, u32 total, u32 offset, u32 raw length, u32 length, 4 x 0` | `length` bytes: what belongs at `offset`, `raw length` of them once unpacked. Flag 1: packed with zlib |
| 3 moves | `u8 3, u8 0, u16 count` | Per object: `u32 id, 12 x f32` its matrix in its parent's space. At most 78 |
| 4 pose | `u8 4, u8 flags, u16 count, u32 id, u16 first, u16 total` | `count` bones from number `first`, 12 x f32 each, **row by row**. At most 84. Flag 1: more follow |
| 5 weights | `u8 5, u8 0, u16 count, u32 id` | `count` x f32: the values of an object's shape keys |
| 6 view | `u8 6, u8 flags, u16 0` | 15 x f32: the matrix of Blender's 3D view, how much it sees from top to bottom (at distance 1), near, far. Flag 1: no perspective |

JSON messages from Blender:

| `t` | What it says |
|---|---|
| `items` | `{"a": [{"k": "kind:key", "v": {...}}]}`: new or changed items |
| `gone` | `{"a": ["kind:key", ...]}`: these are no more |
| `synced` | The game has everything now |
| `beat` | Nothing new for 2 seconds, still here |

## Flow control

The game adds up the payload bytes of every message from `welcome` on, on all channels, and tells the sum with `ack`. The
`channel` answers don't count. Blender never has more than 3 MB on its way.

Moves, poses and weights go one round at a time: the next round is sent when the game has confirmed the last one. Whatever
changed meanwhile is sent once, with its newest values. So a slow game gets fewer steps, never a queue of old ones.

## Items

Everything in the scene is an item with a key. Only items that changed are sent, in this order: scene and look; objects; lights, cameras
and rigs; copies and materials; moves; poses and weights; meshes; images; clips. Ids are numbers that stay the same while Blender runs.

| Key | What it holds |
|---|---|
| `scene:scene` | The `scene` of the saved file; `camera` is an id |
| `scene:selection` | `{"on": [ids], "active": id}` |
| `look:look` | `{"name", "size": 32}` and the blob `px`: the colour table, not packed |
| `object:<id>` | An object of the saved file, with ids instead of names for `parent`, `rig` and `mats`, without `place` (a move brings it), `pose` and `weights`. Also `mesh` (a mesh item's key) and `bind` (the mesh's matrix in the armature's space) |
| `light:<id>`, `camera:<id>`, `material:<id>` | As in the saved file. A material also has `images`: `[[use, image id, channel], ...]`, where use is `base`, `normal`, `rough`, `metal` or `glow`, and channel `rgb`, `r`, `g`, `b` or `a` |
| `rig:<id>` | `bones` of the saved file; the id is the armature object's |
| `copies:<id>` | `{"copies": [[object id, 12 numbers], ...]}`: what an instancer shows, relative to it |
| `mesh:<key>` | Below |
| `image:<id>` | `{"name", "w", "h", "clear"}` and the blob `px`: RGBA, 8 bits, top row first. Sides are powers of two. `clear`: some alpha is below 255 |
| `clip:<key>` | `{"name", "owner", "kind", "rate", "loop", "frames", "size"}` and the blob `f`: `frames` x `size` f32. `pose`: 12 per bone, row by row; `object`: 12; `shape`: one per key |

### Blobs

An item with big data also has `blobs` (`{"slot": blob id}`), `dirty` (the slots that changed) and `need` (how many pieces each data
channel has carried in all when this item is complete). The item is ready when every channel has carried that many: pieces and
items travel on different channels, so either may come first. When a blob keeps its size, only its changed blocks are sent.

### Meshes

`{"skin": 0, "keys": [names], "parts": [...], "box": [x1, y1, z1, x2, y2, z2], "tris": number}`. Each part is a triangle list:
`{"slot": material slot, "n": vertices, "b": blob slot, "bones": [...]}`, with at most 21000 triangles and 64 bones.

| Vertex | Bytes |
|---|---|
| position 3 x f32, normal 3 x f32, colour 4 x u8 (linear), uv 2 x f32, tangent 4 x f32 | 52 |
| the same, then 4 x u8 bones (numbers in the part's `bones`) and 4 x f32 weights | 72, when `skin` is 1 |

Shape keys are blobs of their own, `k<part>_<key>`, 16 bytes per vertex: the position's offset 3 x f32 and the normal's 4 x u8
(`offset * 63.5 + 128`).
