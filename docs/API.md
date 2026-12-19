# Functions

Made by `tools/make_api.py` from the comments in the scripts. Objects are structs: read `name`, `uid`, `kind`, `groups`
and `shown` from them, and use the functions for the rest. Positions are GameMaker's: Blender's (x, y, z) is (x, -y, z).

## The link

### `blender_start([options])`

Looks for Blender and keeps the scene up to date from then on. It keeps trying, also after Blender was closed.

- `[options]` (Struct) All optional:
  - `host`: "127.0.0.1", this computer. For a phone: the address that Blender's panel shows
  - `port`: 47800
  - `code`: the pairing code, if you already know it
  - `game`: the name Blender's panel shows (default: game_display_name)
  - `on_status`: function(status): the link's BlenderStatus changed
  - `on_change`: function(kind, name): something of the scene changed. kind is "object", "mesh", "material", "image",
  "light", "camera", "scene", "clip", "gone" or "synced" (everything that was changed has arrived)
  - `budget`: milliseconds per frame for building meshes and pictures (default 6)

### `blender_stop()`

Closes the link. The scene stays as it is: blender_scene_clear() empties it.

### `blender_status()`

Returns: (Real) a BlenderStatus

### `blender_is_live()`

true while the game has everything Blender has.

### `blender_status_text()`

The status in words, for a small label on the screen.

### `blender_code(code)`

Gives the pairing code that Blender's panel shows. Needed once per device; Blender remembers it afterwards.

### `blender_select(object, [add])`

Selects an object in Blender (undefined: selects nothing).

- `object` (Struct.BlenderObject or Undefined) 
- `[add]` (Bool) keep what is already selected

### `blender_send(name, value)`

Sends something to the Python scripts in Blender that listen: gmblender_link.session.listeners.append(function).
For tools of your own: a level editor in the game, a test that answers...

- `name` (String) 
- `value` (Any) anything JSON can hold, up to 1 MB

### `blender_stats()`

Numbers about the link, for a debug overlay: received (bytes), rate (bytes in the last second), messages,
pieces (messages that came in several parts and were put together), waiting (messages not used yet), meshes (meshes built), build_ms and take_ms (the longest time lately that one
frame spent on building meshes and pictures, and on reading what arrived).

## The saved scene

### `blender_load(name, [callback])`

Loads a saved scene and replaces the one that is there. It works everywhere: the game goes on meanwhile.

- `name` (String) of the files without their ending: "levels/one" loads levels/one.json and levels/one.glb, both
  among the Included Files
- `[callback]` (Function) function(ok, message)

## The scene

### `blender_find(name)`

The object with this name in Blender, or undefined.

Returns: (Struct.BlenderObject|Undefined)

### `blender_objects([kind])`

Every object, or those of one kind: "mesh", "light", "camera", "empty", "armature", "other".

Returns: (Array<Struct.BlenderObject>)

### `blender_objects_with(property, [value])`

The objects that have a custom property, in the order of their names. With a value: only those where it is equal.

Returns: (Array<Struct.BlenderObject>)

### `blender_property(object, property, [default])`

A custom property of an object (undefined: of the scene). Numbers, texts, true / false, arrays and structs.

### `blender_property_names(object)`

Returns: (Array<String>)

### `blender_matrix(object)`

Where an object is, as a GameMaker matrix for matrix_set(matrix_world, ...). Read it, don't change it.

Returns: (Array<Real>)

### `blender_position(object)`

Returns: (Array<Real>) [x, y, z]

### `blender_direction(object)`

Where the object's green arrow (Blender's +Y axis, "forward") points on the ground, in GameMaker's degrees.

### `blender_box(object)`

The box around an object's mesh, along the world's axes: [x1, y1, z1, x2, y2, z2]. An empty or anything else
without a mesh: its size around its position. Poses and shape keys aren't counted.

Returns: (Array<Real>)

### `blender_place(object, matrix)`

The game moves an object (with everything attached to it). From then on it doesn't follow Blender any more.
undefined gives it back to Blender.

- `object` (Struct.BlenderObject) 
- `matrix` (Array<Real> or Undefined) in the world, as matrix_build makes it

### `blender_show(object, shown)`

Shows or hides an object in the game only. undefined: as in Blender.

### `blender_is_shown(object)`


### `blender_children(object)`

Returns: (Array<Struct.BlenderObject>)

### `blender_selected()`

What is selected in Blender right now (live link only).

Returns: (Array<Struct.BlenderObject>)

### `blender_scene_info()`

About the scene: name, file, rate (frames per second), frames, sky (linear colour), camera (its object's uid), look, props.

Returns: (Struct)

### `blender_scene_clear()`

Removes everything and frees its memory.

### `blender_clips([object])`

The names of the animations (Blender's actions) an object can play, or all of them.

Returns: (Array<String>)

### `blender_play(object, clip, [loop], [speed], [fade])`

Plays an animation in the game, whatever Blender shows. For a character, object is its armature.

- `object` (Struct.BlenderObject) 
- `clip` (String) the action's name
- `[loop]` (Bool) default true
- `[speed]` (Real) default 1
- `[fade]` (Real) seconds to cross over from the pose it is in (default 0)

Returns: (Bool) false when the object has no such animation

### `blender_animation_stop(object)`

Stops blender_play: the object follows Blender again.

### `blender_animation_time(object, [seconds])`

Where the animation is, in seconds; with a value, jumps there at once.

### `blender_animation_length(object, clip)`

Returns: (Real) seconds, 0 when it has no such animation

### `blender_animation_done(object)`

true when an animation without loop has reached its end.

## Drawing

### `blender_draw()`

Draws the whole scene with the current view and projection (blender_camera_apply, blender_view_apply or your own
camera). It changes no setting of yours.

### `blender_draw_object(object, [matrix])`

Draws one object and everything attached to it, also when it is hidden in Blender, at another place if you give a
matrix: the way to draw many copies of a model (blender_show(object, false) hides the original).

- `object` (Struct.BlenderObject) 
- `[matrix]` (Array<Real>) in the world, as matrix_build makes it

### `blender_clear()`

Fills the screen (or the surface) with the colour of Blender's sky, and forgets the depth drawn before.

### `blender_sky()`

Returns: (Constant.Color) the sky as Blender shows it

### `blender_colour(linear)`

A light colour [red, green, blue] as it looks on the screen with Blender's colour management.

Returns: (Constant.Color)

### `blender_camera_apply([object], [aspect])`

Looks through a camera of the scene: sets the view and the projection, until you set them again.

- `[object]` (Struct.BlenderObject) a camera (default: Blender's active camera)
- `[aspect]` (Real) width / height of what you draw on (default: the current view or surface). When the shape differs
  from Blender's picture, everything the camera sees stays visible.

Returns: (Bool) false when there is no camera

### `blender_view_apply([aspect])`

Looks from where Blender's 3D view looks (live link only).

Returns: (Bool) false when Blender hasn't said where that is

### `blender_matrices_apply(view, projection)`

A camera of your own, without the usual minus signs: matrix_build_lookat(...) and
matrix_build_projection_perspective_fov(angle, width / height, near, far) give a picture the right way up.
(matrix_set would turn it upside down on macOS, Linux and phones: a GameMaker camera knows what each needs.)

- `view` (Array<Real>) 
- `projection` (Array<Real>) 

### `blender_pick(x, y, width, height)`

What blender_draw() drew last at a point of the picture: exactly, also for bent and half-transparent things.
It draws the scene twice into a tiny surface: call it on a click, not every frame.

- `x, y` (Real) the point, in pixels of the picture
- `width, height` (Real) the size of the picture blender_draw() drew on

Returns: (Struct|Undefined) { object, x, y, z, distance }, or undefined when there is nothing

### `blender_to_screen(x, y, z, width, height)`

Where a point of the world was in the last blender_draw(): for names and icons over things.

Returns: (Array<Real>|Undefined) [x, y], or undefined when it is behind the camera
