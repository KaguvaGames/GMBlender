// GMBlender_scene: what is in the scene, whether it came over the live link or from saved files.
//
// Everything is in GameMaker's axes already (Blender's Y is mirrored, Z points up): nothing here converts axes.
// A matrix is a GameMaker matrix array (16 numbers). Distances are in Blender's units, metres normally.

/// @func blender_find(name)
/// @desc The object with this name in Blender, or undefined.
/// @returns {Struct.BlenderObject|Undefined}
function blender_find(_name)
{
    var _o = __blender().scene.names[? _name];
    return _o == undefined ? undefined : _o;
}

/// @func blender_objects([kind])
/// @desc Every object, or those of one kind: "mesh", "light", "camera", "empty", "armature", "other".
/// @returns {Array<Struct.BlenderObject>}
function blender_objects(_kind = undefined)
{
    var _all = __blender().scene.ordered(), _out = [];
    for (var _i = 0; _i < array_length(_all); _i++) if (_kind == undefined || _all[_i].kind == _kind) array_push(_out, _all[_i]);
    return _out;
}

/// @func blender_objects_with(property, [value])
/// @desc The objects that have a custom property, in the order of their names. With a value: only those where it is equal.
/// @returns {Array<Struct.BlenderObject>}
function blender_objects_with(_property, _value = undefined)
{
    var _all = __blender().scene.ordered(), _out = [];
    for (var _i = 0; _i < array_length(_all); _i++)
    {
        var _v = _all[_i].props[$ "p:" + _property];
        if (_v == undefined) continue;
        if (_value == undefined || (typeof(_v) == typeof(_value) && _v == _value) || (is_numeric(_v) && is_numeric(_value) && _v == _value)) array_push(_out, _all[_i]);
    }
    return _out;
}

/// @func blender_property(object, property, [default])
/// @desc A custom property of an object (undefined: of the scene). Numbers, texts, true / false, arrays and structs.
function blender_property(_object, _property, _default = undefined)
{
    var _from = is_struct(_object) ? _object.props : __blender().scene.info.props;
    var _v = _from[$ "p:" + _property];
    return _v == undefined ? _default : _v;
}

/// @func blender_property_names(object)
/// @returns {Array<String>}
function blender_property_names(_object)
{
    var _names = variable_struct_get_names(is_struct(_object) ? _object.props : __blender().scene.info.props);
    for (var _i = 0; _i < array_length(_names); _i++) _names[_i] = string_delete(_names[_i], 1, 2);
    array_sort(_names, true);
    return _names;
}

/// @func blender_matrix(object)
/// @desc Where an object is, as a GameMaker matrix for matrix_set(matrix_world, ...). Read it, don't change it.
/// @returns {Array<Real>}
function blender_matrix(_object)
{
    return __blender().scene.world_of(_object);
}

/// @func blender_position(object)
/// @returns {Array<Real>} [x, y, z]
function blender_position(_object)
{
    var _m = __blender().scene.world_of(_object);
    return [_m[12], _m[13], _m[14]];
}

/// @func blender_direction(object)
/// @desc Where the object's green arrow (Blender's +Y axis, "forward") points on the ground, in GameMaker's degrees.
function blender_direction(_object)
{
    var _m = __blender().scene.world_of(_object);
    // the mirror turned the arrow around: the matrix' second row is Blender's -Y
    return point_direction(0, 0, -_m[4], -_m[5]);
}

/// @func blender_box(object)
/// @desc The box around an object's mesh, along the world's axes: [x1, y1, z1, x2, y2, z2]. An empty or anything else
///       without a mesh: its size around its position. Poses and shape keys aren't counted.
/// @returns {Array<Real>}
function blender_box(_object)
{
    var _scene = __blender().scene, _m = _scene.world_of(_object), _b;
    var _mesh = _scene.meshes[? _object.mesh];
    if (_mesh != undefined) _b = _mesh.box;
    else
    {
        var _s = _object.size;
        _b = [-_s, -_s, -_s, _s, _s, _s];
    }
    var _out = [infinity, infinity, infinity, -infinity, -infinity, -infinity];
    for (var _i = 0; _i < 8; _i++)
    {
        var _x = _b[(_i & 1) ? 3 : 0], _y = _b[(_i & 2) ? 4 : 1], _z = _b[(_i & 4) ? 5 : 2];
        for (var _k = 0; _k < 3; _k++)
        {
            var _v = _x * _m[_k] + _y * _m[4 + _k] + _z * _m[8 + _k] + _m[12 + _k];
            _out[_k] = min(_out[_k], _v);
            _out[3 + _k] = max(_out[3 + _k], _v);
        }
    }
    return _out;
}

/// @func blender_place(object, matrix)
/// @desc The game moves an object (with everything attached to it). From then on it doesn't follow Blender any more.
///       undefined gives it back to Blender.
/// @param {Struct.BlenderObject} object
/// @param {Array<Real>|Undefined} matrix in the world, as matrix_build makes it
function blender_place(_object, _matrix)
{
    _object.placed = _matrix;
    __blender().scene.touch(_object);
}

/// @func blender_show(object, shown)
/// @desc Shows or hides an object in the game only. undefined: as in Blender.
function blender_show(_object, _shown)
{
    _object.shown_here = _shown;
    __blender().scene.list_dirty = true;
}

/// @func blender_is_shown(object)
function blender_is_shown(_object)
{
    return _object.shown_here == undefined ? _object.shown : _object.shown_here;
}

/// @func blender_children(object)
/// @returns {Array<Struct.BlenderObject>}
function blender_children(_object)
{
    var _scene = __blender().scene, _ids = _scene.kids[? _object.uid], _out = [];
    if (_ids == undefined) return _out;
    for (var _i = 0; _i < array_length(_ids); _i++)
    {
        var _o = _scene.objects[? _ids[_i]];
        if (_o != undefined) array_push(_out, _o);
    }
    return _out;
}

/// @func blender_selected()
/// @desc What is selected in Blender right now (live link only).
/// @returns {Array<Struct.BlenderObject>}
function blender_selected()
{
    var _scene = __blender().scene, _out = [];
    for (var _i = 0; _i < array_length(_scene.selected); _i++)
    {
        var _o = _scene.objects[? _scene.selected[_i]];
        if (_o != undefined) array_push(_out, _o);
    }
    return _out;
}

/// @func blender_scene_info()
/// @desc About the scene: name, file, rate (frames per second), frames, sky (linear colour), camera (its object's uid), look, props.
/// @returns {Struct}
function blender_scene_info()
{
    return __blender().scene.info;
}

/// @func blender_scene_clear()
/// @desc Removes everything and frees its memory.
function blender_scene_clear()
{
    __blender().scene.clear();
}

// --------------------------------------------------------------------------------------------------------------------
// Animation
// --------------------------------------------------------------------------------------------------------------------

/// @func blender_clips([object])
/// @desc The names of the animations (Blender's actions) an object can play, or all of them.
/// @returns {Array<String>}
function blender_clips(_object = undefined)
{
    var _scene = __blender().scene, _out = [], _k = ds_map_find_first(_scene.clips);
    repeat (ds_map_size(_scene.clips))
    {
        var _c = _scene.clips[? _k];
        if ((_object == undefined || _c.owner == _object.uid) && !array_contains(_out, _c.name)) array_push(_out, _c.name);
        _k = ds_map_find_next(_scene.clips, _k);
    }
    array_sort(_out, true);
    return _out;
}

/// @func blender_play(object, clip, [loop], [speed], [fade])
/// @desc Plays an animation in the game, whatever Blender shows. For a character, object is its armature.
/// @param {Struct.BlenderObject} object
/// @param {String} clip the action's name
/// @param {Bool} [loop] default true
/// @param {Real} [speed] default 1
/// @param {Real} [fade] seconds to cross over from the pose it is in (default 0)
/// @returns {Bool} false when the object has no such animation
function blender_play(_object, _clip, _loop = true, _speed = 1, _fade = 0)
{
    var _scene = __blender().scene, _found = [], _k = ds_map_find_first(_scene.clips);
    repeat (ds_map_size(_scene.clips))
    {
        var _c = _scene.clips[? _k];
        if (_c.owner == _object.uid && _c.name == _clip) array_push(_found, _k);
        _k = ds_map_find_next(_scene.clips, _k);
    }
    if (array_length(_found) == 0) return false;
    if (_fade > 0 && _object.pose != -1)
    {
        if (_object.pose_from != -1) buffer_delete(_object.pose_from);
        var _size = buffer_get_size(_object.pose);
        _object.pose_from = buffer_create(_size, buffer_fixed, 4);
        __blender_buffer_copy(_object.pose, 0, _size, _object.pose_from, 0);
    }
    _object.play = { keys: _found, clip: _clip, at: 0, rate: _speed, again: _loop, fade: _fade, faded: 0, done: false };
    if (!array_contains(_scene.playing, _object)) array_push(_scene.playing, _object);
    _scene.animate(_object, 0);
    return true;
}

/// @func blender_animation_stop(object)
/// @desc Stops blender_play: the object follows Blender again.
function blender_animation_stop(_object)
{
    var _scene = __blender().scene;
    _object.play = undefined;
    var _i = array_get_index(_scene.playing, _object);
    if (_i >= 0) array_delete(_scene.playing, _i, 1);
    _object.clip_place = undefined;
    _object.clip_weights = undefined;
    if (_object.pose != -1 && _object.pose_live != -1)
        __blender_buffer_copy(_object.pose_live, 0, buffer_get_size(_object.pose_live), _object.pose, 0);
    _scene.touch(_object);
    _scene.touch_bones(_object);
}

/// @func blender_animation_time(object, [seconds])
/// @desc Where the animation is, in seconds; with a value, jumps there at once.
function blender_animation_time(_object, _seconds = undefined)
{
    if (_object.play == undefined) return 0;
    if (_seconds != undefined)
    {
        _object.play.at = _seconds;
        _object.play.faded = _object.play.fade;
        __blender().scene.animate(_object, 0);
    }
    return _object.play.at;
}

/// @func blender_animation_length(object, clip)
/// @returns {Real} seconds, 0 when it has no such animation
function blender_animation_length(_object, _clip)
{
    var _scene = __blender().scene, _k = ds_map_find_first(_scene.clips), _out = 0;
    repeat (ds_map_size(_scene.clips))
    {
        var _c = _scene.clips[? _k];
        if (_c.owner == _object.uid && _c.name == _clip) _out = max(_out, (_c.frames - 1) / _c.rate);
        _k = ds_map_find_next(_scene.clips, _k);
    }
    return _out;
}

/// @func blender_animation_done(object)
/// @desc true when an animation without loop has reached its end.
function blender_animation_done(_object)
{
    return _object.play == undefined || _object.play.done;
}

// --------------------------------------------------------------------------------------------------------------------
// The scene itself
// --------------------------------------------------------------------------------------------------------------------

/// @func BlenderObject(uid)
/// @desc One object of the scene. Useful fields (read only): name, kind, parent (uid or 0), groups (the names of its
///       collections), size (of an empty), empty (its shape), body (a rigid body's settings, or undefined), shown.
function BlenderObject(_uid) constructor
{
    uid = _uid;
    name = "";
    kind = "other";
    parent = 0;
    shown = false;
    shown_here = undefined;
    source = false;
    bone = -1;
    mesh = "";
    mats = [];
    rig = 0;
    bind = undefined;       // 12 floats, row by row
    data = 0;
    empty = "";
    size = 0;
    props = {};
    groups = [];
    body = undefined;
    place = undefined;      // 16: in its parent's space, from Blender
    clip_place = undefined; // the same, from blender_play
    placed = undefined;     // 16: in the world, from blender_place
    world = matrix_build_identity();
    flip = false;           // mirrored: its triangles turn the other way
    stretch = 1;
    dirty = true;
    stamp = 0;
    weights = [];
    clip_weights = undefined;
    copies = [];            // instances: { of, rel, world, flip, stretch, stamp }
    pose = -1;              // armatures: 12 floats per bone, row by row
    pose_live = -1;
    pose_from = -1;
    play = undefined;
    entries = [];
    near = 0;
}

/// @ignore
function BlenderScene() constructor
{
    objects = ds_map_create();      // uid -> BlenderObject
    names = ds_map_create();        // name -> BlenderObject
    kids = ds_map_create();         // uid -> [uid]
    places = ds_map_create();       // uid -> 16 floats: moves may come before their object
    copied = ds_map_create();       // uid -> the instances it makes: they may come before it as well
    poses = ds_map_create();        // uid -> buffer: the same for poses
    weights = ds_map_create();
    meshes = ds_map_create();
    materials = ds_map_create();
    images = ds_map_create();
    lights = ds_map_create();
    cameras = ds_map_create();
    rigs = ds_map_create();
    clips = ds_map_create();
    blobs = ds_map_create();        // number -> { b, size, v }
    info = undefined;
    look = undefined;               // { size, tex, data }
    view = undefined;
    selected = [];
    playing = [];
    revision = 0;
    list_dirty = true;
    list = [];
    list_clear = [];
    sorted = undefined;
    lamps = [];
    model = undefined;              // saved files
    last_view = undefined;          // of the last blender_draw, for blender_pick
    last_proj = undefined;
    last_reach = 1000;

    static build_list = function()
    {
        if (list_dirty) __blender_build(self);
    }

    static blank = function()
    {
        info = { name: "", file: "", sky: [0.05, 0.05, 0.05], rate: 24, frames: [1, 250], camera: 0, unit: 1, look: "", props: {} };
        view = undefined;
        selected = [];
        playing = [];
        revision = 0;
        list_dirty = true;
        list = [];
        list_clear = [];
        sorted = undefined;
        lamps = [];
    }
    blank();

    static clear = function()
    {
        var _k = ds_map_find_first(objects);
        repeat (ds_map_size(objects)) { free_object(objects[? _k]); _k = ds_map_find_next(objects, _k); }
        _k = ds_map_find_first(meshes);
        repeat (ds_map_size(meshes)) { free_mesh(meshes[? _k]); _k = ds_map_find_next(meshes, _k); }
        _k = ds_map_find_first(images);
        repeat (ds_map_size(images)) { free_picture(images[? _k]); _k = ds_map_find_next(images, _k); }
        _k = ds_map_find_first(poses);
        repeat (ds_map_size(poses)) { buffer_delete(poses[? _k]); _k = ds_map_find_next(poses, _k); }
        _k = ds_map_find_first(clips);
        repeat (ds_map_size(clips)) { if (clips[? _k].f != -1) buffer_delete(clips[? _k].f); _k = ds_map_find_next(clips, _k); }
        _k = ds_map_find_first(blobs);
        repeat (ds_map_size(blobs)) { buffer_delete(blobs[? _k].b); _k = ds_map_find_next(blobs, _k); }
        if (look != undefined) { free_picture(look); look = undefined; }
        var _maps = [objects, names, kids, places, copied, poses, weights, meshes, materials, images, lights, cameras, rigs, clips, blobs];
        for (var _i = 0; _i < array_length(_maps); _i++) ds_map_clear(_maps[_i]);
        if (model != undefined) { __blender_model_free(model); model = undefined; }
        blank();
    }

    static free_object = function(_o)
    {
        if (_o.pose != -1) buffer_delete(_o.pose);
        if (_o.pose_from != -1) buffer_delete(_o.pose_from);
        _o.pose = -1;
        _o.pose_from = -1;
        _o.pose_live = -1;       // belongs to the map of poses
    }

    static free_part = function(_p)
    {
        if (_p.vb != -1) vertex_delete_buffer(_p.vb);
        if (_p.morph_vb != -1) vertex_delete_buffer(_p.morph_vb);
        _p.vb = -1;
        _p.morph_vb = -1;
    }

    static free_mesh = function(_m)
    {
        for (var _i = 0; _i < array_length(_m.parts); _i++) free_part(_m.parts[_i]);
        _m.parts = [];
    }

    static free_picture = function(_p)
    {
        if (_p.spr != -1 && sprite_exists(_p.spr)) sprite_delete(_p.spr);
        if (_p.surf != -1 && surface_exists(_p.surf)) surface_free(_p.surf);
        if (_p.data != -1 && buffer_exists(_p.data)) buffer_delete(_p.data);
        _p.spr = -1;
        _p.surf = -1;
        _p.data = -1;
    }

    /// Objects in the order of their names
    static ordered = function()
    {
        if (sorted != undefined) return sorted;
        var _n = ds_map_size(objects), _k = ds_map_find_first(objects);
        sorted = [];
        repeat (_n)
        {
            if (!objects[? _k].source) array_push(sorted, objects[? _k]);
            _k = ds_map_find_next(objects, _k);
        }
        array_sort(sorted, function(_a, _b) { return _a.name < _b.name ? -1 : (_a.name > _b.name ? 1 : 0); });
        return sorted;
    }

    // -- places ------------------------------------------------------------------------------------------------------
    static touch = function(_o)
    {
        if (_o.dirty) return;
        _o.dirty = true;
        var _kids = kids[? _o.uid];
        if (_kids == undefined) return;
        for (var _i = 0; _i < array_length(_kids); _i++)
        {
            var _c = objects[? _kids[_i]];
            if (_c != undefined) touch(_c);
        }
    }

    /// Everything that hangs from a bone of this armature
    static touch_bones = function(_o)
    {
        var _kids = kids[? _o.uid];
        if (_kids == undefined) return;
        for (var _i = 0; _i < array_length(_kids); _i++)
        {
            var _c = objects[? _kids[_i]];
            if (_c != undefined && _c.bone >= 0) touch(_c);
        }
    }

    static world_of = function(_o)
    {
        if (!_o.dirty) return _o.world;
        _o.dirty = false;
        var _m = _o.placed;
        if (_m == undefined)
        {
            _m = _o.clip_place != undefined ? _o.clip_place : _o.place;
            if (_m == undefined) _m = matrix_build_identity();
            var _p = _o.parent == 0 ? undefined : objects[? _o.parent];
            if (_p != undefined)
            {
                if (_o.bone >= 0) _m = matrix_multiply(_m, bone_matrix(_p, _o.bone));
                _m = matrix_multiply(_m, world_of(_p));
            }
        }
        _o.world = _m;
        _o.stamp++;
        measure_matrix(_o, _m);
        return _m;
    }

    /// Mirrored or not, and the longest axis
    static measure_matrix = function(_to, _m)
    {
        var _x = _m[0], _y = _m[1], _z = _m[2], _a = _m[4], _b = _m[5], _c = _m[6], _u = _m[8], _v = _m[9], _w = _m[10];
        _to.flip = _x * (_b * _w - _c * _v) - _y * (_a * _w - _c * _u) + _z * (_a * _v - _b * _u) < 0;
        _to.stretch = sqrt(max(_x * _x + _y * _y + _z * _z, _a * _a + _b * _b + _c * _c, _u * _u + _v * _v + _w * _w));
    }

    /// A bone in its armature's space, in the current pose
    static bone_matrix = function(_arm, _bone)
    {
        var _rig = rigs[? _arm.uid];
        if (_rig == undefined || _arm.pose == -1 || _bone >= array_length(_rig.bones)) return matrix_build_identity();
        var _r = _rig.rest, _i = _bone * 12, _at = _bone * 48, _p = _arm.pose;
        var _m = array_create(16, 0);
        for (var _row = 0; _row < 3; _row++)
            for (var _col = 0; _col < 4; _col++) _m[_col * 4 + _row] = buffer_peek(_p, _at + (_row * 4 + _col) * 4, buffer_f32);
        _m[15] = 1;
        return matrix_multiply([_r[_i], _r[_i + 1], _r[_i + 2], 0, _r[_i + 3], _r[_i + 4], _r[_i + 5], 0, _r[_i + 6], _r[_i + 7], _r[_i + 8], 0,
                                _r[_i + 9], _r[_i + 10], _r[_i + 11], 1], _m);
    }

    // -- binary messages ---------------------------------------------------------------------------------------------
    static read_matrix = function(_buf)
    {
        var _m = array_create(16, 0);
        for (var _i = 0; _i < 16; _i++) if ((_i & 3) != 3) _m[_i] = buffer_read(_buf, buffer_f32);
        _m[15] = 1;
        return _m;
    }

    static __moves = function(_buf)
    {
        var _n = buffer_peek(_buf, 2, buffer_u16);
        buffer_seek(_buf, buffer_seek_start, 4);
        repeat (_n)
        {
            var _uid = real(buffer_read(_buf, buffer_u32)), _m = read_matrix(_buf);
            places[? _uid] = _m;
            var _o = objects[? _uid];
            if (_o != undefined) { _o.place = _m; touch(_o); }
        }
    }

    static __pose = function(_buf)
    {
        // up to 84 bones in one message
        var _n = buffer_peek(_buf, 2, buffer_u16), _uid = real(buffer_peek(_buf, 4, buffer_u32)), _first = buffer_peek(_buf, 8, buffer_u16);
        var _size = max(1, buffer_peek(_buf, 10, buffer_u16)) * 48, _to = poses[? _uid];
        if (_to == undefined || buffer_get_size(_to) != _size)
        {
            if (_to != undefined) buffer_delete(_to);
            _to = buffer_create(_size, buffer_fixed, 4);
            poses[? _uid] = _to;
        }
        __blender_buffer_copy(_buf, 12, _n * 48, _to, _first * 48);
        if (buffer_peek(_buf, 1, buffer_u8) & 1) return;        // the rest follows
        var _o = objects[? _uid];
        if (_o != undefined) live_pose(_o);
    }

    /// Takes Blender's pose, unless the game plays a clip
    static live_pose = function(_o)
    {
        var _from = poses[? _o.uid];
        if (_from == undefined) return;
        _o.pose_live = _from;
        var _size = buffer_get_size(_from);
        if (_o.pose == -1 || buffer_get_size(_o.pose) != _size)
        {
            if (_o.pose != -1) buffer_delete(_o.pose);
            _o.pose = buffer_create(_size, buffer_fixed, 4);
        }
        else if (_o.play != undefined) return;
        __blender_buffer_copy(_from, 0, _size, _o.pose, 0);
        touch_bones(_o);
    }

    static __weights = function(_buf)
    {
        var _n = buffer_peek(_buf, 2, buffer_u16), _uid = real(buffer_peek(_buf, 4, buffer_u32)), _w = array_create(_n);
        for (var _i = 0; _i < _n; _i++) _w[_i] = buffer_peek(_buf, 8 + _i * 4, buffer_f32);
        weights[? _uid] = _w;
        var _o = objects[? _uid];
        if (_o != undefined) _o.weights = _w;
    }

    static __view = function(_buf)
    {
        var _flags = buffer_peek(_buf, 1, buffer_u8);
        buffer_seek(_buf, buffer_seek_start, 4);
        var _m = read_matrix(_buf);
        var _tall = buffer_read(_buf, buffer_f32);
        var _near = buffer_read(_buf, buffer_f32);
        var _far = buffer_read(_buf, buffer_f32);
        view = { place: _m, tall: _tall, near: _near, far: _far, ortho: (_flags & 1) != 0 };
    }

    // -- items -------------------------------------------------------------------------------------------------------
    /// [[name, value], ...] as a struct whose field names can't clash with anything
    static properties = function(_list)
    {
        var _out = {};
        if (!is_array(_list)) return _out;
        for (var _i = 0; _i < array_length(_list); _i++) _out[$ "p:" + string(_list[_i][0])] = _list[_i][1];
        return _out;
    }

    static __item = function(_key, _v)
    {
        var _at = string_pos(":", _key), _kind = string_copy(_key, 1, _at - 1), _id = string_delete(_key, 1, _at);
        switch (_kind)
        {
            case "object": item_object(real(_id), _v); break;
            case "copies": item_copies(real(_id), _v); break;
            case "mesh": item_mesh(_id, _v); break;
            case "material": item_material(real(_id), _v); break;
            case "image": item_image(real(_id), _v); break;
            case "light": lights[? real(_id)] = _v; __blender_changed("light", _v.name); break;
            case "camera": cameras[? real(_id)] = _v; __blender_changed("camera", _v.name); break;
            case "rig": rigs[? real(_id)] = _v; break;
            case "clip": item_clip(_id, _v); break;
            case "look": item_look(_v); break;
            case "scene":
                if (_id == "selection") { selected = _v.on; break; }
                _v.props = properties(_v[$ "props"]);
                info = _v;
                __blender_changed("scene", _v.name);
                break;
        }
    }

    static item_object = function(_uid, _v)
    {
        var _o = objects[? _uid], _new = _o == undefined;
        if (_new)
        {
            _o = new BlenderObject(_uid);
            objects[? _uid] = _o;
            _o.place = places[? _uid];
            var _w = weights[? _uid];
            if (_w != undefined) _o.weights = _w;
            take_copies(_o);
        }
        if (_o.name != _v.name)
        {
            if (names[? _o.name] == _o) ds_map_delete(names, _o.name);
            _o.name = _v.name;
            names[? _o.name] = _o;
            sorted = undefined;
        }
        _o.kind = _v.kind;
        if (_o.parent != _v.parent || _new)
        {
            unlink(_o);
            _o.parent = _v.parent;
            if (_o.parent != 0)
            {
                var _kids = kids[? _o.parent];
                if (_kids == undefined) kids[? _o.parent] = [_uid];
                else array_push(_kids, _uid);
            }
        }
        _o.shown = _v.shown;
        _o.source = __blender_option(_v, "source", false);
        _o.bone = __blender_option(_v, "bone", -1);
        _o.mesh = __blender_option(_v, "mesh", "");
        _o.mats = __blender_option(_v, "mats", []);
        _o.rig = __blender_option(_v, "rig", 0);
        var _b = _v[$ "bind"];
        _o.bind = _b == undefined ? undefined : [_b[0], _b[3], _b[6], _b[9], _b[1], _b[4], _b[7], _b[10], _b[2], _b[5], _b[8], _b[11]];
        _o.data = __blender_option(_v, "data", 0);
        _o.empty = __blender_option(_v, "empty", "");
        _o.size = __blender_option(_v, "size", 0);
        _o.props = properties(_v[$ "props"]);
        _o.groups = _v.groups;
        _o.body = _v[$ "body"];
        touch(_o);
        _o.dirty = true;
        if (_new && _o.kind == "armature") live_pose(_o);
        list_dirty = true;
        __blender_changed("object", _o.name);
    }

    static unlink = function(_o)
    {
        var _kids = kids[? _o.parent];
        if (_kids == undefined) return;
        var _i = array_get_index(_kids, _o.uid);
        if (_i >= 0) array_delete(_kids, _i, 1);
    }

    static item_copies = function(_uid, _v)
    {
        copied[? _uid] = _v;
        var _o = objects[? _uid];
        if (_o != undefined) take_copies(_o);
    }

    static take_copies = function(_o)
    {
        var _v = copied[? _o.uid];
        if (_v == undefined) return;
        var _n = array_length(_v.copies);
        _o.copies = array_create(_n);
        for (var _i = 0; _i < _n; _i++)
        {
            var _c = _v.copies[_i];
            _o.copies[_i] = { of: _c[0], rel: [_c[1], _c[2], _c[3], 0, _c[4], _c[5], _c[6], 0, _c[7], _c[8], _c[9], 0, _c[10], _c[11], _c[12], 1],
                              world: undefined, flip: false, stretch: 1, stamp: -1 };
        }
        list_dirty = true;
    }

    /// Forgets the blobs an item had and has no more
    static release_blobs = function(_old, _new)
    {
        if (!is_struct(_old)) return;
        var _slots = variable_struct_get_names(_old);
        for (var _i = 0; _i < array_length(_slots); _i++)
        {
            var _id = _old[$ _slots[_i]];
            if (is_struct(_new) && _new[$ _slots[_i]] == _id) continue;
            var _b = blobs[? _id];
            if (_b != undefined) { buffer_delete(_b.b); ds_map_delete(blobs, _id); }
        }
    }

    /// Makes a mesh's new vertex buffers, a few per frame: a million triangles at once would be a visible hiccup. The
    /// old mesh stays until all of them are there. Returns true when they are.
    static prepare = function(_v, _until)
    {
        if (_v[$ "made"] == undefined) { _v.made = array_create(array_length(_v.parts), -1); _v.next = 0; }
        while (_v.next < array_length(_v.parts))
        {
            var _i = _v.next, _d = _v.parts[_i], _blob = blobs[? _v.blobs[$ _d.b]];
            _v.next = _i + 1;
            if (!array_contains(_v.dirty, _d.b)) continue;
            // a newer version with another size may be on its way already: its description follows
            if (_blob == undefined || _blob.size != _d.n * (_v.skin != 0 ? 72 : 52)) continue;
            _v.made[_i] = vertex_create_buffer_from_buffer_ext(_blob.b, __blender_format(_v.skin != 0, false), 0, _d.n);
            vertex_freeze(_v.made[_i]);
            if (get_timer() > _until) break;
        }
        return _v.next >= array_length(_v.parts);
    }

    static item_mesh = function(_key, _v)
    {
        prepare(_v, infinity);
        var _m = meshes[? _key], _have = _v[$ "blobs"], _b = _v.box;
        if (_m == undefined)
        {
            _m = { parts: [], skin: false, keys: [], box: undefined, cx: 0, cy: 0, cz: 0, r: 0, blobs: undefined, tris: 0 };
            meshes[? _key] = _m;
        }
        release_blobs(_m.blobs, _have);
        var _other = _m.skin != (_v.skin != 0);
        _m.blobs = _have;
        _m.skin = _v.skin != 0;
        _m.keys = _v.keys;
        _m.tris = _v.tris;
        mesh_box(_m, _b);
        var _n = array_length(_v.parts), _old = array_length(_m.parts);
        for (var _i = _n; _i < _old; _i++) free_part(_m.parts[_i]);
        if (_old > _n) array_resize(_m.parts, _n);
        for (var _i = 0; _i < _n; _i++)
        {
            var _d = _v.parts[_i], _p = _i < _old ? _m.parts[_i] : undefined;
            var _fresh = _p == undefined || _other || array_contains(_v.dirty, _d.b);
            if (_p == undefined)
            {
                _p = new __BlenderPart();
                _m.parts[_i] = _p;
            }
            _p.slot = _d.slot;
            _p.n = _d.n;
            _p.set_bones(_d[$ "bones"]);
            _p.blob = _have[$ _d.b];
            _p.keys = array_create(array_length(_m.keys));
            for (var _k = 0; _k < array_length(_m.keys); _k++)
            {
                var _slot = "k" + string(_i) + "_" + string(_k);
                _p.keys[_k] = _have[$ _slot];
                if (array_contains(_v.dirty, _slot)) _p.morph_of = undefined;
            }
            if (!_fresh) continue;
            _p.morph_of = undefined;
            if (_p.vb != -1) vertex_delete_buffer(_p.vb);
            _p.vb = _v.made[_i];
        }
        __blender().stats.meshes++;
        list_dirty = true;
        __blender_changed("mesh", _key);
    }

    static mesh_box = function(_m, _b)
    {
        _m.box = _b;
        _m.cx = (_b[0] + _b[3]) / 2;
        _m.cy = (_b[1] + _b[4]) / 2;
        _m.cz = (_b[2] + _b[5]) / 2;
        _m.r = point_distance_3d(_b[0], _b[1], _b[2], _b[3], _b[4], _b[5]) / 2;
    }

    static item_material = function(_uid, _v)
    {
        materials[? _uid] = __blender_material(_v);
        list_dirty = true;
        __blender_changed("material", _v.name);
    }

    static item_image = function(_uid, _v)
    {
        var _p = images[? _uid];
        if (_p != undefined) { release_blobs(_p.blobs, _v.blobs); free_picture(_p); }
        var _blob = blobs[? _v.blobs.px];
        if (_blob != undefined && _blob.size == _v.w * _v.h * 4) _p = __blender_picture(_blob.b, _v.w, _v.h);
        else _p = { spr: -1, surf: -1, data: -1 };
        _p.blobs = _v.blobs;
        _p.w = _v.w;
        _p.h = _v.h;
        images[? _uid] = _p;
        __blender_changed("image", _v.name);
    }

    static item_look = function(_v)
    {
        var _blob = blobs[? _v.blobs.px], _n = _v.size;
        if (look != undefined) release_blobs(look[$ "blobs"], _v.blobs);
        if (_blob == undefined || _blob.size != _n * _n * _n * 4) return;
        set_look(_blob.b, _n);
        look.blobs = _v.blobs;
    }

    /// The colour table: also kept as bytes, for blender_colour
    static set_look = function(_buf, _n)
    {
        if (look != undefined) free_picture(look);
        look = __blender_picture(_buf, _n * _n, _n);
        look.size = _n;
        if (look.data == -1)
        {
            look.data = buffer_create(_n * _n * _n * 4, buffer_fixed, 1);
            __blender_buffer_copy(_buf, 0, _n * _n * _n * 4, look.data, 0);
        }
    }

    static item_clip = function(_key, _v)
    {
        var _old = clips[? _key], _blob = blobs[? _v.blobs.f], _bytes = _v.frames * _v.size * 4;
        if (_old != undefined) { release_blobs(_old.blobs, _v.blobs); buffer_delete(_old.f); ds_map_delete(clips, _key); }
        if (_blob == undefined || _blob.size != _bytes || _bytes <= 0) return;
        _v.f = buffer_create(_bytes, buffer_fixed, 4);
        __blender_buffer_copy(_blob.b, 0, _bytes, _v.f, 0);
        clips[? _key] = _v;
        __blender_changed("clip", _v.name);
    }

    static __gone = function(_key)
    {
        var _at = string_pos(":", _key), _kind = string_copy(_key, 1, _at - 1), _id = string_delete(_key, 1, _at), _name = "";
        switch (_kind)
        {
            case "object":
                var _o = objects[? real(_id)];
                if (_o == undefined) break;
                _name = _o.name;
                touch(_o);
                unlink(_o);
                if (names[? _o.name] == _o) ds_map_delete(names, _o.name);
                var _i = array_get_index(playing, _o);
                if (_i >= 0) array_delete(playing, _i, 1);
                free_object(_o);
                ds_map_delete(objects, _o.uid);
                sorted = undefined;
                break;
            case "copies":
                ds_map_delete(copied, real(_id));
                var _owner = objects[? real(_id)];
                if (_owner != undefined) _owner.copies = [];
                break;
            case "move": ds_map_delete(places, real(_id)); break;
            case "weights": ds_map_delete(weights, real(_id)); break;
            case "pose":
                var _p = poses[? real(_id)], _arm = objects[? real(_id)];
                if (_arm != undefined) _arm.pose_live = -1;
                if (_p != undefined) { buffer_delete(_p); ds_map_delete(poses, real(_id)); }
                break;
            case "rig": ds_map_delete(rigs, real(_id)); break;
            case "light": ds_map_delete(lights, real(_id)); break;
            case "camera": ds_map_delete(cameras, real(_id)); break;
            case "material": ds_map_delete(materials, real(_id)); break;
            case "mesh":
                var _m = meshes[? _id];
                if (_m != undefined) { release_blobs(_m.blobs, undefined); free_mesh(_m); ds_map_delete(meshes, _id); }
                break;
            case "image":
                var _img = images[? real(_id)];
                if (_img != undefined) { release_blobs(_img.blobs, undefined); free_picture(_img); ds_map_delete(images, real(_id)); }
                break;
            case "clip":
                var _c = clips[? _id];
                if (_c != undefined) { release_blobs(_c.blobs, undefined); buffer_delete(_c.f); ds_map_delete(clips, _id); }
                break;
            case "look": if (look != undefined) { release_blobs(look[$ "blobs"], undefined); free_picture(look); look = undefined; } break;
        }
        list_dirty = true;
        __blender_changed("gone", _name == "" ? _key : _name);
    }

    // -- animation ---------------------------------------------------------------------------------------------------
    static update = function(_seconds)
    {
        for (var _i = array_length(playing) - 1; _i >= 0; _i--) animate(playing[_i], _seconds);
    }

    /// Moves an object's animation on and applies it
    static animate = function(_o, _seconds)
    {
        var _p = _o.play;
        if (_p == undefined) return;
        _p.at += _seconds * _p.rate;
        _p.faded += _seconds;
        for (var _i = 0; _i < array_length(_p.keys); _i++)
        {
            var _c = clips[? _p.keys[_i]];
            if (_c == undefined) continue;
            if (_c.f == -1) __blender_file_clip(self, _c);      // saved files: the first time it is played
            var _last = _c.frames - 1, _f = _p.at * _c.rate;
            if (_p.again) { if (_last > 0) { _f = _f mod _last; if (_f < 0) _f += _last; } else _f = 0; }
            else { _p.done = _p.rate >= 0 ? _f >= _last : _f <= 0; _f = clamp(_f, 0, _last); }
            var _a = floor(_f), _k = _f - _a, _b = min(_a + 1, _last), _n = _c.size;
            var _pa = _a * _n * 4, _pb = _b * _n * 4, _buf = _c.f;
            switch (_c.kind)
            {
                case "pose":
                    if (_o.pose == -1 || buffer_get_size(_o.pose) != _n * 4)
                    {
                        if (_o.pose != -1) buffer_delete(_o.pose);
                        _o.pose = buffer_create(_n * 4, buffer_fixed, 4);
                    }
                    var _to = _o.pose, _fade = _p.fade > 0 ? clamp(_p.faded / _p.fade, 0, 1) : 1, _from = _o.pose_from;
                    if (_fade < 1 && _from != -1 && buffer_get_size(_from) == _n * 4)
                    {
                        for (var _j = 0; _j < _n; _j++)
                        {
                            var _v = lerp(buffer_peek(_buf, _pa + _j * 4, buffer_f32), buffer_peek(_buf, _pb + _j * 4, buffer_f32), _k);
                            buffer_poke(_to, _j * 4, buffer_f32, lerp(buffer_peek(_from, _j * 4, buffer_f32), _v, _fade));
                        }
                    }
                    else if (_k == 0) __blender_buffer_copy(_buf, _pa, _n * 4, _to, 0);
                    else
                    {
                        for (var _j = 0; _j < _n; _j++)
                            buffer_poke(_to, _j * 4, buffer_f32, lerp(buffer_peek(_buf, _pa + _j * 4, buffer_f32), buffer_peek(_buf, _pb + _j * 4, buffer_f32), _k));
                    }
                    touch_bones(_o);
                    break;
                case "object":
                    var _m = array_create(16, 0), _at = 0;
                    for (var _j = 0; _j < 16; _j++)
                    {
                        if ((_j & 3) == 3) continue;
                        _m[_j] = lerp(buffer_peek(_buf, _pa + _at, buffer_f32), buffer_peek(_buf, _pb + _at, buffer_f32), _k);
                        _at += 4;
                    }
                    _m[15] = 1;
                    _o.clip_place = _m;
                    touch(_o);
                    break;
                case "shape":
                    var _w = array_create(_n);
                    for (var _j = 0; _j < _n; _j++) _w[_j] = lerp(buffer_peek(_buf, _pa + _j * 4, buffer_f32), buffer_peek(_buf, _pb + _j * 4, buffer_f32), _k);
                    _o.clip_weights = _w;
                    break;
            }
        }
    }
}

/// @ignore One piece of a mesh: one material, at most 63,000 corners and 64 bones
function __BlenderPart() constructor
{
    slot = 0;
    n = 0;
    vb = -1;
    blob = undefined;
    keys = [];
    bones = undefined;
    plain = true;            // its bones are the armature's, in order: the pose can be sent as it is
    morph_vb = -1;
    morph_of = undefined;    // the shape keys in morph_vb
    write = undefined;       // saved files: function(part, weights) that makes the vertices with shape keys applied

    static set_bones = function(_bones)
    {
        bones = _bones;
        plain = true;
        if (_bones == undefined) return;
        for (var _i = 0; _i < array_length(_bones); _i++) if (_bones[_i] != _i) { plain = false; break; }
    }
}

/// @ignore The vertex formats (made once): position, normal, colour, uv, tangent, [bones, weights], [4 shape keys]
function __blender_format(_skin, _morph)
{
    static _made = [undefined, undefined, undefined, undefined];
    var _i = (_skin ? 1 : 0) + (_morph ? 2 : 0);
    if (_made[_i] != undefined) return _made[_i];
    vertex_format_begin();
    vertex_format_add_position_3d();
    vertex_format_add_normal();
    vertex_format_add_colour();
    vertex_format_add_texcoord();
    vertex_format_add_custom(vertex_type_float4, vertex_usage_texcoord);
    if (_skin)
    {
        vertex_format_add_custom(vertex_type_colour, vertex_usage_colour);
        vertex_format_add_custom(vertex_type_float4, vertex_usage_texcoord);
    }
    if (_morph)
    {
        repeat (4)
        {
            vertex_format_add_custom(vertex_type_float3, vertex_usage_texcoord);
            vertex_format_add_custom(vertex_type_colour, vertex_usage_colour);
        }
    }
    _made[_i] = vertex_format_end();
    return _made[_i];
}

/// @ignore A picture from RGBA bytes (top row first). In a browser the surface itself is the texture: GameMaker reads the
/// buffer later there, and copying a surface drops every texel whose alpha is 0.
function __blender_picture(_buf, _w, _h)
{
    var _p = { spr: -1, surf: -1, data: -1 };
    var _surf = surface_create(_w, _h);
    if (__blender_in_browser())
    {
        _p.data = buffer_create(_w * _h * 4, buffer_fixed, 1);
        __blender_buffer_copy(_buf, 0, _w * _h * 4, _p.data, 0);
        buffer_set_surface(_p.data, _surf, 0);
        _p.surf = _surf;
        return _p;
    }
    buffer_set_surface(_buf, _surf, 0);
    _p.spr = sprite_create_from_surface(_surf, 0, 0, _w, _h, false, false, 0, 0);
    surface_free(_surf);
    return _p;
}

/// @ignore
function __blender_texture(_picture)
{
    if (_picture == undefined) return -1;
    if (_picture.spr != -1) return sprite_get_texture(_picture.spr, 0);
    if (_picture.surf != -1 && surface_exists(_picture.surf)) return surface_get_texture(_picture.surf);
    return -1;
}

/// @ignore A material as the shader wants it
function __blender_material(_v)
{
    static _numbers = 0;
    static _channels = { rgb: [1, 0, 0, 0], r: [1, 0, 0, 0], g: [0, 1, 0, 0], b: [0, 0, 1, 0], a: [0, 0, 0, 1], grey: [0.2126, 0.7152, 0.0722, 0] };
    var _m = {
        number: _numbers++, tex: -1, name: _v.name, base: _v.base, glow: _v.glow, surface: [_v.metal, _v.rough, _v.spec, _v.bump],
        mode: [_v.vcol ? 1 : 0, _v.unlit ? 1 : 0, _v.alpha == "MASK" ? _v.cutoff : -1,
               __blender_option(_v, "onlyalpha", false) ? 2 : (__blender_option(_v, "texalpha", false) ? 1 : 0)],
        blend: _v.alpha == "BLEND", two: _v.two, nearest: _v.nearest, clamped: _v.edge,
        pics: [undefined, undefined, undefined, undefined, undefined], rough_from: [1, 0, 0, 0], metal_from: [1, 0, 0, 0],
        uv0: [1, 0, 0, 0], uv1: [0, 1, 0, 0], props: __blender().scene.properties(_v[$ "props"]),
    };
    var _list = __blender_option(_v, "images", []);
    for (var _i = 0; _i < array_length(_list); _i++)
    {
        var _use = _list[_i][0], _id = _list[_i][1], _from = _channels[$ _list[_i][2]];
        if (_from == undefined) _from = [1, 0, 0, 0];
        switch (_use)
        {
            case "base": _m.pics[0] = _id; break;
            case "normal": _m.pics[1] = _id; break;
            case "rough": _m.pics[2] = _id; _m.rough_from = _from; break;
            case "metal": _m.pics[3] = _id; _m.metal_from = _from; break;
            case "glow": _m.pics[4] = _id; break;
        }
    }
    var _t = _v[$ "uv"];
    if (_t != undefined)
    {
        // Blender's Mapping node (scale, turn, move) with v upwards, written for v downwards
        var _c = cos(_t[4]), _s = sin(_t[4]);
        _m.uv0 = [_c * _t[0], _s * _t[1], _t[2] - _s * _t[1], 0];
        _m.uv1 = [-_s * _t[0], _c * _t[1], 1 - _t[3] - _c * _t[1], 0];
    }
    return _m;
}
