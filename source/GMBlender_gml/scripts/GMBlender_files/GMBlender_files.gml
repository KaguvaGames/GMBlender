// GMBlender_files: loads what the button "Save for the game" wrote in Blender, for the finished game. No Blender, no link.
//   level.glb    meshes, pictures, skins and animations: GMglTF reads it
//   level.json   everything else: names, places, custom properties, lights, cameras, materials' values, the sky, colours
// After loading, the same functions work as with the live link: blender_find, blender_play, blender_draw...

#macro __GMB_FILE_BONES 64

/// @func blender_load(name, [callback])
/// @desc Loads a saved scene and replaces the one that is there. It works everywhere: the game goes on meanwhile.
/// @param {String} name of the files without their ending: "levels/one" loads levels/one.json and levels/one.glb, both
///        among the Included Files
/// @param {Function} [callback] function(ok, message)
function blender_load(_name, _callback = undefined)
{
    blender_stop();
    blender_scene_clear();
    if (!instance_exists(obj_gmblender)) instance_create_depth(0, 0, 0, obj_gmblender);
    var _folder = __blender_in_browser() || os_type == os_android ? "" : working_directory;
    var _text = "", _buf = file_exists(_folder + _name + ".json") || __blender_in_browser() ? buffer_load(_folder + _name + ".json") : -1;
    if (_buf >= 0)
    {
        _text = buffer_read(_buf, buffer_text);
        buffer_delete(_buf);
    }
    var _fail = function(_callback, _why)
    {
        show_debug_message("GMBlender: " + _why);
        if (_callback != undefined) _callback(false, _why);
    }
    if (_text == "") { _fail(_callback, _name + ".json is missing"); return; }
    var _json;
    try { _json = json_parse(_text); }
    catch (_e) { _fail(_callback, _name + ".json is damaged"); return; }
    if (!is_struct(_json) || _json[$ "gmblender"] != 1) { _fail(_callback, _name + ".json wasn't saved by this version of GMBlender Link"); return; }
    var _ticket = { json: _json, cb: _callback, fail: _fail, name: _name };
    __blender().loading = _ticket;
    var _request = gltf_load_async(_folder + _name + ".glb", GltfAxes.ZUpLeftHanded, GltfLoad.GenerateTangents, method(_ticket, function(_r)
    {
        // another blender_load or blender_start came in between
        if (__blender().loading != self) { if (_r.model > 0) gltf_destroy(_r.model); return; }
        __blender().loading = undefined;
        if (_r.model <= 0) { fail(cb, name + ".glb: " + _r.message); return; }
        __blender_model_use(_r.model, json);
        if (cb != undefined) cb(true, "");
    }));
    if (_request <= 0) { __blender().loading = undefined; _fail(_callback, _name + ".glb: " + gltf_last_error()); }
}

/// @ignore Fills the scene from a loaded model and its .json
function __blender_model_use(_model, _json)
{
    var _scene = __blender().scene, _info = gltf_model_info(_model), _nodes = _info.nodes, _count = array_length(_nodes);
    var _m = { model: _model, info: _info, pose: gltf_pose_create(_model), node_of: ds_map_create(), rigs: ds_map_create(), rest: -1, now: -1,
               poses: [], meshes: ds_map_create() };
    _scene.model = _m;
    _m.rest = buffer_create(max(1, _count) * 64, buffer_fixed, 4);
    _m.now = buffer_create(max(1, _count) * 64, buffer_fixed, 4);
    gltf_pose_write_nodes(_m.pose, _m.rest);

    _json.scene.props = _scene.properties(_json.scene[$ "props"]);
    var _camera = _json.scene.camera;
    _scene.info = _json.scene;
    _scene.info.camera = 0;
    var _look = _json[$ "look"];
    if (_look != undefined)
    {
        var _packed = buffer_base64_decode(_look.px), _plain = buffer_decompress(_packed);
        buffer_delete(_packed);
        if (_plain >= 0)
        {
            if (buffer_get_size(_plain) >= _look.size * _look.size * _look.size * 4) _scene.set_look(_plain, _look.size);
            buffer_delete(_plain);
        }
    }
    __blender_file_ids(_scene.lights, _json.lights);
    __blender_file_ids(_scene.cameras, _json.cameras);

    // materials: the values as Blender has them, the pictures from the .glb
    for (var _i = 0; _i < array_length(_info.materials); _i++)
    {
        var _g = _info.materials[_i], _v = _json.materials[$ _g.name];
        if (_v == undefined)
            _v = { name: _g.name, base: _g.base_color, metal: _g.metallic, rough: _g.roughness, spec: 0.5, glow: _g.emissive, alpha: _g.alpha_mode,
                   cutoff: _g.alpha_cutoff, two: _g.double_sided, unlit: _g.unlit, bump: 1, vcol: true, nearest: false, edge: false, texalpha: _g.alpha_mode != "OPAQUE" };
        _v.images = [];
        var _of = [["base", _g.base_color_texture, "rgb"], ["normal", _g.normal_texture, "rgb"], ["rough", _g.metallic_roughness_texture, "g"],
                   ["metal", _g.metallic_roughness_texture, "b"], ["glow", _g.emissive_texture, "rgb"]];
        for (var _k = 0; _k < 5; _k++)
        {
            var _t = _of[_k][1];
            if (!is_struct(_t) || _t.image < 0) continue;
            if (!ds_map_exists(_scene.images, _t.image))
                _scene.images[? _t.image] = { spr: gltf_image_sprite(_model, _t.image), surf: -1, data: -1 };
            array_push(_v.images, [_of[_k][0], _t.image, _of[_k][2]]);
        }
        _scene.materials[? _i] = __blender_material(_v);
    }

    // objects: the .json knows them, the .glb's nodes with the same names have their meshes
    var _ids = ds_map_create(), _list = _json.objects, _n = array_length(_list);
    for (var _i = 0; _i < _n; _i++) _ids[? _list[_i].name] = _i + 1;
    var _bones = ds_map_create();
    for (var _i = 0; _i < array_length(_info.skins); _i++)
    {
        var _joints = _info.skins[_i].joints;
        for (var _k = 0; _k < array_length(_joints); _k++) _bones[? _joints[_k]] = true;
    }
    for (var _i = 0; _i < _count; _i++)
    {
        var _id = _ids[? _nodes[_i].name];
        if (_id != undefined && !ds_map_exists(_bones, _i) && !ds_map_exists(_m.node_of, _id)) _m.node_of[? _id] = _i;
    }
    // armatures first: the meshes ask for their bones
    for (var _i = 0; _i < _n; _i++)
    {
        var _v = _list[_i], _rig = _v[$ "bones"];
        if (_rig != undefined) __blender_file_rig(_scene, _m, _i + 1, _v, _rig);
    }
    for (var _i = 0; _i < _n; _i++)
    {
        var _v = _list[_i], _uid = _i + 1, _p = _v.place, _node = _m.node_of[? _uid], _w = _v[$ "weights"];
        _scene.places[? _uid] = [_p[0], _p[1], _p[2], 0, _p[3], _p[4], _p[5], 0, _p[6], _p[7], _p[8], 0, _p[9], _p[10], _p[11], 1];
        if (_w != undefined) _scene.weights[? _uid] = _w;
        var _parent = _ids[? _v.parent], _rig = _v[$ "rig"];
        _v.parent = _parent == undefined ? 0 : _parent;
        if (_rig != undefined) _v.rig = _ids[? _rig];
        _v.mats = [];
        if (_node != undefined && _nodes[_node].mesh >= 0) __blender_file_mesh(_scene, _m, _node, _v);
        _scene.item_object(_uid, _v);
        if (_v.name == _camera) _scene.info.camera = _uid;
    }
    // copies (instances) are nodes the .json doesn't know
    var _next = _n + 1, _owner_of = ds_map_create(), _k = ds_map_find_first(_m.node_of);
    repeat (ds_map_size(_m.node_of)) { _owner_of[? _m.node_of[? _k]] = _k; _k = ds_map_find_next(_m.node_of, _k); }
    for (var _i = 0; _i < _count; _i++)
    {
        if (_nodes[_i].mesh < 0 || ds_map_exists(_owner_of, _i)) continue;
        var _up = _nodes[_i].parent, _limit = _count;
        while (_up >= 0 && !ds_map_exists(_owner_of, _up) && _limit-- > 0) _up = _nodes[_up].parent;
        var _v = { name: _nodes[_i].name + " (copy " + string(_next) + ")", kind: "mesh", parent: _up >= 0 ? _owner_of[? _up] : 0, shown: true, mats: [], groups: [] };
        var _here = __blender_file_matrix(_m.rest, _i);
        _scene.places[? _next] = _up >= 0 ? matrix_multiply(_here, matrix_inverse(__blender_file_matrix(_m.rest, _up))) : _here;
        __blender_file_mesh(_scene, _m, _i, _v);
        _scene.item_object(_next, _v);
        _next++;
    }
    // Blender's exporter writes a skinned mesh where it stands in the world, not in its object's or its armature's space
    for (var _i = 0; _i < _n; _i++)
    {
        var _o = _scene.objects[? _i + 1], _mesh = _scene.meshes[? _o.mesh], _arm = _scene.objects[? _o.rig];
        if (_mesh == undefined || !_mesh.skin || _arm == undefined) continue;
        var _t = matrix_inverse(_scene.world_of(_arm));
        _o.bind = [_t[0], _t[4], _t[8], _t[12], _t[1], _t[5], _t[9], _t[13], _t[2], _t[6], _t[10], _t[14]];
        _scene.mesh_box(_mesh, __blender_box_moved(_mesh.box, matrix_inverse(_scene.world_of(_o))));
    }
    // animations: which object plays what. Their frames are worked out when one is played for the first time
    var _clips = _json.clips;
    for (var _i = 0; _i < array_length(_clips); _i++)
    {
        var _c = _clips[_i], _uid = _ids[? _c.owner], _anim = gltf_animation_find(_model, _c.name);
        if (_uid == undefined || _anim < 0) continue;
        _scene.clips[? "f" + string(_i)] = { name: _c.name, owner: _uid, kind: _c.kind, rate: _c.rate, frames: _c.frames, loop: _c.loop, first: _c.first,
                                             anim: _anim, size: 0, f: -1, blobs: undefined };
    }
    ds_map_destroy(_ids);
    ds_map_destroy(_bones);
    ds_map_destroy(_owner_of);
    __blender_changed("synced", "");
}

/// @ignore The box around a box that a matrix has moved
function __blender_box_moved(_b, _t)
{
    var _out = [infinity, infinity, infinity, -infinity, -infinity, -infinity];
    for (var _c = 0; _c < 8; _c++)
    {
        var _x = _c mod 2 == 0 ? _b[0] : _b[3], _y = (_c div 2) mod 2 == 0 ? _b[1] : _b[4], _z = _c < 4 ? _b[2] : _b[5];
        for (var _a = 0; _a < 3; _a++)
        {
            var _p = _x * _t[_a] + _y * _t[4 + _a] + _z * _t[8 + _a] + _t[12 + _a];
            _out[_a] = min(_out[_a], _p);
            _out[_a + 3] = max(_out[_a + 3], _p);
        }
    }
    return _out;
}

/// @ignore {"12": {...}} into a map with numbers
function __blender_file_ids(_map, _struct)
{
    var _names = variable_struct_get_names(_struct);
    for (var _i = 0; _i < array_length(_names); _i++) _map[? real(_names[_i])] = _struct[$ _names[_i]];
}

/// @ignore Matrix number _i of a buffer of matrices
function __blender_file_matrix(_buf, _i)
{
    var _m = array_create(16);
    for (var _k = 0; _k < 16; _k++) _m[_k] = buffer_peek(_buf, _i * 64 + _k * 4, buffer_f32);
    return _m;
}

/// @ignore The bones of an armature: their nodes in the .glb, their rest, the pose they were saved in
function __blender_file_rig(_scene, _m, _uid, _v, _rig)
{
    var _nodes = _m.info.nodes, _node = _m.node_of[? _uid], _n = array_length(_rig.bones), _of = array_create(_n, -1), _names = ds_map_create();
    for (var _i = 0; _i < _n; _i++) _names[? _rig.bones[_i][0]] = _i;
    if (_node != undefined)
    {
        for (var _i = 0; _i < array_length(_nodes); _i++)
        {
            var _b = _names[? _nodes[_i].name];
            if (_b == undefined || _of[_b] != -1 || _i == _node) continue;
            // below this armature?
            var _up = _nodes[_i].parent, _limit = array_length(_nodes);
            while (_up >= 0 && _up != _node && _limit-- > 0) _up = _nodes[_up].parent;
            if (_up == _node) _of[_b] = _i;
        }
    }
    ds_map_destroy(_names);
    var _back = _node == undefined ? matrix_build_identity() : matrix_inverse(__blender_file_matrix(_m.rest, _node)), _undo = array_create(_n);
    for (var _i = 0; _i < _n; _i++)
        _undo[_i] = _of[_i] < 0 ? matrix_build_identity() : matrix_inverse(matrix_multiply(__blender_file_matrix(_m.rest, _of[_i]), _back));
    _scene.rigs[? _uid] = _rig;
    _m.rigs[? _uid] = { nodes: _of, undo: _undo };
    var _p = _v[$ "pose"], _buf = buffer_create(max(1, _n) * 48, buffer_fixed, 4);
    for (var _i = 0; _i < _n * 12; _i++) buffer_poke(_buf, _i * 4, buffer_f32, _p[_i]);
    _scene.poses[? _uid] = _buf;
}

/// @ignore Gives an object the mesh of a node
function __blender_file_mesh(_scene, _m, _node, _v)
{
    var _d = _m.info.nodes[_node], _prims = _m.info.meshes[_d.mesh].primitives, _keys = 0, _rig = __blender_option(_v, "rig", 0);
    for (var _i = 0; _i < array_length(_prims); _i++) _keys = max(_keys, _prims[_i].targets);
    var _skin = _d.skin >= 0 && _rig != 0;
    var _key = "f" + string(_d.mesh) + (_skin || _keys > 0 ? "n" + string(_node) : "");
    _v.mesh = _key;
    for (var _i = 0; _i < array_length(_prims); _i++) _v.mats[_i] = _prims[_i].material;
    if (ds_map_exists(_scene.meshes, _key)) return;
    var _mesh = { parts: [], skin: _skin, keys: array_create(_keys, ""), box: undefined, cx: 0, cy: 0, cz: 0, r: 0, blobs: undefined, tris: 0 };
    var _box = [infinity, infinity, infinity, -infinity, -infinity, -infinity], _stride = _skin ? 72 : 52;
    var _flags = GltfVertex.Basic | GltfVertex.Tangent | (_skin ? GltfVertex.Joints | GltfVertex.Weights : 0);
    for (var _i = 0; _i < array_length(_prims); _i++)
    {
        var _n = _prims[_i].vertex_count;
        if (_n <= 0) continue;
        var _buf = buffer_create(_n * _stride, buffer_fixed, 4);
        if (gltf_primitive_write(_m.model, _d.mesh, _i, _flags, _buf) != _n * _stride) { buffer_delete(_buf); continue; }
        _mesh.tris += _n div 3;
        for (var _k = 0; _k < _n; _k++)
        {
            for (var _a = 0; _a < 3; _a++)
            {
                var _p = buffer_peek(_buf, _k * _stride + _a * 4, buffer_f32);
                if (_p < _box[_a]) _box[_a] = _p;
                if (_p > _box[_a + 3]) _box[_a + 3] = _p;
            }
        }
        var _bones = undefined;
        if (_skin)
        {
            // the skin's joints as numbers of the armature's bones
            var _joints = _m.info.skins[_d.skin].joints, _of = _m.rigs[? _rig].nodes;
            _bones = array_create(array_length(_joints));
            for (var _k = 0; _k < array_length(_joints); _k++) _bones[_k] = max(0, array_get_index(_of, _joints[_k]));
        }
        if (_skin && array_length(_bones) > __GMB_FILE_BONES) __blender_file_split(_mesh, _buf, _n, _bones, _i);
        else
        {
            var _part = new __BlenderPart();
            _part.slot = _i;
            _part.n = _n;
            _part.set_bones(_bones);
            _part.vb = vertex_create_buffer_from_buffer_ext(_buf, __blender_format(_skin, false), 0, _n);
            vertex_freeze(_part.vb);
            if (_keys > 0)
                _part.write = method({ m: _m, mesh: _d.mesh, prim: _i, node: _node, flags: _flags, skin: _skin, last: undefined, count: _keys }, __blender_file_morph);
            array_push(_mesh.parts, _part);
        }
        buffer_delete(_buf);
    }
    if (_box[0] > _box[3]) _box = [0, 0, 0, 0, 0, 0];
    _scene.mesh_box(_mesh, _box);
    _scene.meshes[? _key] = _mesh;
}

/// @ignore A mesh with more bones than the shader holds: several parts, each with the triangles of at most 64 bones
function __blender_file_split(_mesh, _buf, _n, _bones, _slot)
{
    var _tris = _n div 3, _groups = [], _of = array_create(_tris);
    for (var _t = 0; _t < _tris; _t++)
    {
        var _need = [];
        for (var _c = 0; _c < 3; _c++)
        {
            for (var _k = 0; _k < 4; _k++)
            {
                var _at = (_t * 3 + _c) * 72, _j = buffer_peek(_buf, _at + 52 + _k, buffer_u8);
                if (buffer_peek(_buf, _at + 56 + _k * 4, buffer_f32) > 0 && !array_contains(_need, _j)) array_push(_need, _j);
            }
        }
        var _found = -1;
        for (var _g = 0; _g < array_length(_groups) && _found < 0; _g++)
        {
            var _more = 0, _map = _groups[_g].place;
            for (var _k = 0; _k < array_length(_need); _k++) if (_map[_need[_k]] < 0) _more++;
            if (array_length(_groups[_g].bones) + _more <= __GMB_FILE_BONES) _found = _g;
        }
        if (_found < 0)
        {
            _found = array_length(_groups);
            array_push(_groups, { place: array_create(256, -1), bones: [], count: 0 });
        }
        var _to = _groups[_found];
        for (var _k = 0; _k < array_length(_need); _k++)
        {
            if (_to.place[_need[_k]] >= 0) continue;
            _to.place[_need[_k]] = array_length(_to.bones);
            array_push(_to.bones, _need[_k]);
        }
        _to.count++;
        _of[_t] = _found;
    }
    for (var _g = 0; _g < array_length(_groups); _g++)
    {
        var _to = _groups[_g], _out = buffer_create(_to.count * 216, buffer_fixed, 4), _at = 0;
        for (var _t = 0; _t < _tris; _t++)
        {
            if (_of[_t] != _g) continue;
            for (var _i = 0; _i < 216; _i += 4) buffer_poke(_out, _at + _i, buffer_u32, buffer_peek(_buf, _t * 216 + _i, buffer_u32));
            for (var _c = 0; _c < 3; _c++)
                for (var _k = 0; _k < 4; _k++)
                {
                    var _b = _at + _c * 72 + 52 + _k;
                    buffer_poke(_out, _b, buffer_u8, max(0, _to.place[buffer_peek(_out, _b, buffer_u8)]));
                }
            _at += 216;
        }
        var _part = new __BlenderPart(), _mine = array_create(array_length(_to.bones));
        for (var _k = 0; _k < array_length(_mine); _k++) _mine[_k] = _bones[_to.bones[_k]];
        _part.slot = _slot;
        _part.n = _to.count * 3;
        _part.set_bones(array_length(_mine) > 0 ? _mine : [0]);
        _part.vb = vertex_create_buffer_from_buffer_ext(_out, __blender_format(true, false), 0, _part.n);
        vertex_freeze(_part.vb);
        buffer_delete(_out);
        array_push(_mesh.parts, _part);
    }
}

/// @ignore Writes a part again when its shape keys' values changed. Returns undefined when none of them does anything.
function __blender_file_morph(_part, _weights)
{
    var _n = min(count, array_length(_weights)), _any = false, _same = last != undefined && array_length(last) == _n;
    for (var _i = 0; _i < _n; _i++)
    {
        if (abs(_weights[_i]) > 0.0001) _any = true;
        if (_same && last[_i] != _weights[_i]) _same = false;
    }
    if (!_any) return undefined;
    if (_same && _part.morph_vb != -1) return _weights;
    last = array_create(_n);
    for (var _i = 0; _i < _n; _i++)
    {
        last[_i] = _weights[_i];
        gltf_pose_set_weight(m.pose, node, _i, _weights[_i]);
    }
    if (_part.morph_vb != -1) vertex_delete_buffer(_part.morph_vb);
    _part.morph_vb = gltf_vertex_buffer_create(m.model, mesh, prim, flags, __blender_format(skin, false), m.pose, node, false, false);
    return _part.morph_vb == -1 ? undefined : _weights;
}

/// @ignore Works out the frames of an animation: the same numbers the live link sends
function __blender_file_clip(_scene, _c)
{
    var _m = _scene.model, _o = _scene.objects[? _c.owner], _pose = _m.pose, _now = _m.now, _rest = _m.rest;
    var _node = _o == undefined ? undefined : _m.node_of[? _o.uid], _frames = _c.frames;
    if (_node == undefined) { _c.size = 1; _c.f = buffer_create(_frames * 4, buffer_fixed, 4); return; }
    var _identity = matrix_build_identity(), _rig = _m.rigs[? _c.owner];
    switch (_c.kind)
    {
        case "pose": _c.size = array_length(_rig.nodes) * 12; break;
        case "object": _c.size = 12; break;
        case "shape": _c.size = max(1, array_length(_o.weights)); break;
    }
    _c.f = buffer_create(max(1, _frames * _c.size * 4), buffer_fixed, 4);
    var _before = _identity, _after = _identity, _up = -1;
    if (_c.kind == "object")
    {
        // cameras and lights are turned in a .glb, and bones have other axes there: two constant matrices take that back
        var _p = _o.parent == 0 ? undefined : _scene.objects[? _o.parent];
        if (_p != undefined)
        {
            _up = _m.node_of[? _p.uid];
            if (_up == undefined) _up = -1;
            else if (_o.bone >= 0)
            {
                var _arm = _up, _r = _scene.rigs[? _p.uid].rest, _b = _o.bone * 12;
                _up = _m.rigs[? _p.uid].nodes[_o.bone];
                if (_up >= 0)
                    _after = matrix_multiply(matrix_multiply(__blender_file_matrix(_rest, _up), matrix_inverse(__blender_file_matrix(_rest, _arm))),
                        matrix_inverse([_r[_b], _r[_b + 1], _r[_b + 2], 0, _r[_b + 3], _r[_b + 4], _r[_b + 5], 0, _r[_b + 6], _r[_b + 7], _r[_b + 8], 0,
                                        _r[_b + 9], _r[_b + 10], _r[_b + 11], 1]));
            }
        }
        var _here = __blender_file_matrix(_rest, _node);
        if (_up >= 0) _here = matrix_multiply(_here, matrix_inverse(__blender_file_matrix(_rest, _up)));
        _before = matrix_multiply(_o.place, matrix_inverse(matrix_multiply(_here, _after)));
    }
    for (var _f = 0; _f < _frames; _f++)
    {
        var _at = _f * _c.size * 4;
        gltf_pose_reset(_pose);
        gltf_pose_apply(_pose, _c.anim, (_c.first + _f) / _c.rate, 1, false);
        if (_c.kind == "shape")
        {
            for (var _i = 0; _i < _c.size; _i++) buffer_poke(_c.f, _at + _i * 4, buffer_f32, gltf_pose_get_weight(_pose, _node, _i));
            continue;
        }
        gltf_pose_write_nodes(_pose, _now);
        if (_c.kind == "object")
        {
            var _w = __blender_file_matrix(_now, _node);
            if (_up >= 0) _w = matrix_multiply(_w, matrix_inverse(__blender_file_matrix(_now, _up)));
            _w = matrix_multiply(_before, matrix_multiply(_w, _after));
            for (var _i = 0; _i < 4; _i++)
                for (var _k = 0; _k < 3; _k++) buffer_poke(_c.f, _at + (_i * 3 + _k) * 4, buffer_f32, _w[_i * 4 + _k]);
            continue;
        }
        var _back = matrix_inverse(__blender_file_matrix(_now, _node)), _n = array_length(_rig.nodes);
        for (var _i = 0; _i < _n; _i++)
        {
            var _w = _identity;
            if (_rig.nodes[_i] >= 0) _w = matrix_multiply(_rig.undo[_i], matrix_multiply(__blender_file_matrix(_now, _rig.nodes[_i]), _back));
            for (var _row = 0; _row < 3; _row++)
                for (var _col = 0; _col < 4; _col++) buffer_poke(_c.f, _at + (_i * 12 + _row * 4 + _col) * 4, buffer_f32, _w[_col * 4 + _row]);
        }
    }
    gltf_pose_reset(_pose);
}

/// @ignore
function __blender_model_free(_m)
{
    buffer_delete(_m.rest);
    buffer_delete(_m.now);
    ds_map_destroy(_m.node_of);
    ds_map_destroy(_m.rigs);
    ds_map_destroy(_m.meshes);
    gltf_destroy(_m.model);      // its pose too
}
