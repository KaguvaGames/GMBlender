// The test run: a script in Blender (tests/scenario.py) changes a scene and asks this game what it has. The questions come
// as a custom property of the scene, the answers go back with blender_send: both are tested along the way.

function demo_test_number(_v) { return round(_v * 10000) / 10000; }

function demo_test_list(_a)
{
    var _out = array_create(array_length(_a));
    for (var _i = 0; _i < array_length(_a); _i++) _out[_i] = demo_test_number(_a[_i]);
    return _out;
}

/// Answers one question: ["what", ...]
function demo_test_answer(_q)
{
    var _scene = __blender().scene, _o = array_length(_q) > 1 && is_string(_q[1]) ? blender_find(_q[1]) : undefined;
    switch (_q[0])
    {
        case "object":
            if (_o == undefined) return 0;
            var _parent = _o.parent == 0 ? undefined : _scene.objects[? _o.parent];
            return { kind: _o.kind, shown: blender_is_shown(_o), parent: _parent == undefined ? "" : _parent.name, matrix: demo_test_list(blender_matrix(_o)),
                     box: demo_test_list(blender_box(_o)), groups: _o.groups, copies: array_length(_o.copies), direction: blender_direction(_o) };
        case "names": return array_map(blender_objects(_q[1] == "" ? undefined : _q[1]), function(_e) { return _e.name; });
        case "with": return array_map(array_length(_q) > 2 ? blender_objects_with(_q[1], _q[2]) : blender_objects_with(_q[1]), function(_e) { return _e.name; });
        case "property": return blender_property(_q[1] == "" ? undefined : _o, _q[2], "(none)");
        case "properties": return blender_property_names(_o);
        case "mesh":
            var _m = _o == undefined ? undefined : _scene.meshes[? _o.mesh];
            if (_m == undefined) return 0;
            var _n = 0;
            for (var _i = 0; _i < array_length(_m.parts); _i++) _n += _m.parts[_i].vb == -1 ? -1000000 : _m.parts[_i].n;
            return { corners: _n, parts: array_length(_m.parts), skin: _m.skin, keys: array_length(_m.keys), key: _o.mesh };
        case "material":
            var _k = ds_map_find_first(_scene.materials);
            repeat (ds_map_size(_scene.materials))
            {
                var _t = _scene.materials[? _k];
                if (_t.name == _q[1]) return { base: demo_test_list(_t.base), surface: demo_test_list(_t.surface), glow: demo_test_list(_t.glow), mode: demo_test_list(_t.mode), blend: _t.blend, two: _t.two, pictures: array_length(array_filter(_t.pics, function(_p) { return _p != undefined; })) };
                _k = ds_map_find_next(_scene.materials, _k);
            }
            return 0;
        case "light": return _o == undefined ? 0 : _scene.lights[? _o.data];
        case "camera": return _o == undefined ? 0 : _scene.cameras[? _o.data];
        case "weights": return _o == undefined ? 0 : demo_test_list(_o.clip_weights != undefined ? _o.clip_weights : _o.weights);
        case "selected": return array_map(blender_selected(), function(_e) { return _e.name; });
        case "clips": return blender_clips(_o);
        case "length": return blender_animation_length(_o, _q[2]);
        case "play":
            var _ok = blender_play(_o, _q[2], array_length(_q) > 4 ? _q[4] : true, 0);
            if (_ok) blender_animation_time(_o, _q[3]);
            return _ok;
        case "stop": blender_animation_stop(_o); return true;
        case "done": blender_animation_time(_o, _q[2]); return blender_animation_done(_o);
        case "place": blender_place(_o, _q[2] == 0 ? undefined : matrix_build(_q[2][0], _q[2][1], _q[2][2], 0, 0, _q[2][3], 1, 1, 1)); return true;
        case "show": blender_show(_o, _q[2] == 2 ? undefined : _q[2] == 1); return true;
        case "select": blender_select(_o); return true;
        case "colour": var _c = blender_colour(_q[1]); return [colour_get_red(_c), colour_get_green(_c), colour_get_blue(_c)];
        case "stats": var _s = blender_stats(); return { pieces: _s.pieces, received: _s.received, rate: _s.rate, meshes: _s.meshes, build: _s.build_ms, take: _s.take_ms, fps: fps, script: fps_real };
        case "stats_reset": blender_stats().build_ms = 0; blender_stats().take_ms = 0; return true;
        case "pick":    // picture size, then points
            demo_test_picture(_q[1], _q[2], "", false);
            var _out = [];
            for (var _i = 3; _i < array_length(_q); _i++)
            {
                var _hit = blender_pick(_q[_i][0], _q[_i][1], _q[1], _q[2]);
                array_push(_out, _hit == undefined ? 0 : [_hit.object.name, demo_test_number(_hit.x), demo_test_number(_hit.y), demo_test_number(_hit.z)]);
            }
            return _out;
        case "picture": return demo_test_picture(_q[1], _q[2], _q[3], true);
        case "film": return demo_test_picture(_q[1], _q[2], "view", true, _q[3], array_length(_q) > 4 ? _q[4] : 1, array_length(_q) > 5 ? _q[5] : "");     // tests/film.py, tests/promo.py: a big picture of Blender's view, to a file
        case "route":   // the matrices of GameMaker's own cameras, on a surface and on the screen
            var _cam = camera_create(), _sf = surface_create(64, 64);
            camera_set_view_mat(_cam, matrix_build_lookat(0, -5, 0, 0, 0, 0, 0, 0, 1));
            camera_set_proj_mat(_cam, matrix_build_projection_perspective_fov(-50, -1, 1, 10));
            surface_set_target(_sf);
            camera_apply(_cam);
            var _pm = matrix_get(matrix_projection);
            surface_reset_target();
            surface_free(_sf);
            camera_destroy(_cam);
            return demo_test_list(_pm);
        case "screen": var _at = blender_to_screen(_q[1], _q[2], _q[3], _q[4], _q[5]); return _at == undefined ? 0 : demo_test_list(_at);
        case "pose":    // every bone's 12 numbers
            var _arm = blender_find(_q[1]), _all = [];
            if (_arm == undefined || _arm.pose == -1) return 0;
            for (var _i = 0; _i < buffer_get_size(_arm.pose); _i += 4) array_push(_all, buffer_peek(_arm.pose, _i, buffer_f32));
            return demo_test_list(_all);
        case "bytes":   // what a mesh got from Blender: name, slot, from, how many
            var _bb = _scene.blobs[? _scene.meshes[? blender_find(_q[1]).mesh].blobs[$ _q[2]]].b;
            return buffer_base64_encode(_bb, _q[3], min(_q[4], buffer_get_size(_bb) - _q[3]));
        case "unplaced":    // objects whose place never came
            var _none = 0, _every = blender_objects();
            for (var _i = 0; _i < array_length(_every); _i++) if (!ds_map_exists(_scene.places, _every[_i].uid)) _none++;
            return _none;
        case "torn":        // messages that come in parts, and two in one: [places moved to x = 1, 2, 3, how many came in pieces]
            var _link = __blender().link, _uid = _o.uid, _was = _scene.places[? _uid], _n = blender_stats().pieces, _got = [], _bytes = _link.received;
            var _msg = buffer_create(112, buffer_fixed, 1);
            for (var _i = 0; _i < 2; _i++)
            {
                buffer_seek(_msg, buffer_seek_start, _i * 56);
                buffer_write(_msg, buffer_u8, 3);
                buffer_write(_msg, buffer_u8, 0);
                buffer_write(_msg, buffer_u16, 1);
                buffer_write(_msg, buffer_u32, _uid);
                for (var _j = 0; _j < 12; _j++) buffer_write(_msg, buffer_f32, _j == 9 ? _i + 1 : (_j < 9 && _j mod 4 == 0));
            }
            var _cuts = [[0, 3, 30, 56], [56, 57, 112], [0, 112]];
            for (var _i = 0; _i < 3; _i++)
            {
                for (var _j = 1; _j < array_length(_cuts[_i]); _j++)
                {
                    var _from = _cuts[_i][_j - 1], _size = _cuts[_i][_j] - _from, _bit = buffer_create(_size, buffer_fixed, 1);
                    for (var _k = 0; _k < _size; _k++) buffer_poke(_bit, _k, buffer_u8, buffer_peek(_msg, _from + _k, buffer_u8));
                    _link.arrived(_link.sock, -1, _bit, _size);
                    buffer_delete(_bit);
                }
                array_push(_got, _scene.places[? _uid][12]);
            }
            buffer_delete(_msg);
            _link.received = _bytes;       // Blender never sent these
            _scene.places[? _uid] = _was;
            _o.place = _was;
            _scene.touch(_o);
            array_push(_got, blender_stats().pieces - _n, ds_map_size(_link.parts));
            return _got;
        case "early":       // what belongs to an object may come before it: [copies, its x, copies after they have gone]
            var _v = { name: "Early", kind: "empty", parent: 0, shown: true, groups: [] }, _uid = 2000000001, _got = [];
            _scene.__item("copies:2000000001", { copies: [[1, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0], [1, 1, 0, 0, 0, 1, 0, 0, 0, 1, 2, 0, 0]] });
            _scene.places[? _uid] = matrix_build(7, 0, 0, 0, 0, 0, 1, 1, 1);
            _scene.__item("object:2000000001", _v);
            _o = blender_find("Early");
            array_push(_got, array_length(_o.copies), _o.place[12]);
            _scene.__gone("copies:2000000001");
            array_push(_got, array_length(_o.copies));
            _scene.__gone("object:2000000001");
            _scene.__gone("move:2000000001");
            array_push(_got, blender_find("Early") == undefined ? 0 : 1, ds_map_exists(_scene.copied, _uid) ? 1 : 0);
            return _got;
        case "leaks":   // everything thrown away and nothing left
            return { objects: ds_map_size(_scene.objects), meshes: ds_map_size(_scene.meshes), images: ds_map_size(_scene.images), blobs: ds_map_size(_scene.blobs), clips: ds_map_size(_scene.clips), names: ds_map_size(_scene.names), places: ds_map_size(_scene.places) };
    }
    return "unknown question";
}

/// Draws the scene and returns its pixels: base64 of RGBA bytes, the top row first. _from: "" the scene's camera,
/// "view" Blender's 3D view, or the name of a camera. _more: so many times higher than Blender's view; _ring: draws a ring around this object
function demo_test_picture(_w, _h, _from, _read, _file = "", _more = 1, _ring = "")
{
    static _count = 0;
    var _s = surface_create(_w, _h);
    surface_set_target(_s);
    blender_clear();
    var _view = __blender().scene.view;
    if (_view != undefined) _view.tall *= _more;
    if (_from == "view") blender_view_apply(_w / _h); else blender_camera_apply(_from == "" ? undefined : blender_find(_from), _w / _h);
    blender_draw();
    if (_view != undefined) _view.tall /= _more;
    var _marked = _ring == "" ? undefined : blender_find(_ring), _at = undefined;
    if (_marked != undefined)
    {
        var _b = blender_box(_marked);
        _at = blender_to_screen((_b[0] + _b[3]) / 2, (_b[1] + _b[4]) / 2, (_b[2] + _b[5]) / 2, _w, _h);
    }
    matrix_set(matrix_world, matrix_build_identity());
    surface_reset_target();
    if (_at != undefined)
    {
        // what was clicked, as the demo's live page shows it
        surface_set_target(_s);
        gpu_set_blendmode_ext_sepalpha(bm_src_alpha, bm_inv_src_alpha, bm_zero, bm_one);
        draw_set_circle_precision(64);
        draw_set_colour(make_colour_rgb(255, 160, 60));
        for (var _i = 0; _i < 9; _i++) draw_circle(_at[0], _at[1], _w * 0.022 + _i, true);
        draw_set_colour(c_white);
        gpu_set_blendmode(bm_normal);
        surface_reset_target();
    }
    var _out = 0;
    if (_read)
    {
        var _b = buffer_create(_w * _h * 4, buffer_fixed, 1);
        buffer_get_surface(_b, _s, 0);
        if (_file != "") buffer_save_ext(_b, _file, 0, _w * _h * 4);
        else _out = buffer_base64_encode(_b, 0, _w * _h * 4);
        buffer_delete(_b);
        _count++;
        if (_file == "" && os_browser == browser_not_a_browser && os_type != os_android && os_type != os_ios) surface_save(_s, "gmblender_test_" + string(_count) + ".png");
    }
    surface_free(_s);
    return _out;
}

/// The film of the little game (GMBLENDER_PLAY=<how many pictures>:<every how many>): called by obj_demo_game. The hero walks from
/// lantern to lantern along the way below, with the game's own rules
function demo_film_walk()
{
    static _way = [[0.9, -9.4], [0.55, -7.2], [2.75, -7.65], [2.0, -6.2], [2.3, -3.6], [1.6, -1.2], [-0.4, -0.7], [-1.5, -2.0], [-1.6, -3.9], [-0.7, -5.3], [0.6, -5.5]];
    with (obj_demo_game)
    {
        if (going && point_distance(px, py, goal_x, goal_y) > 0.45) return;
        if (film_at >= array_length(_way)) return;
        goal_x = _way[film_at][0];
        goal_y = -_way[film_at][1];
        film_at++;
        going = true;
    }
}

function demo_film_draw()
{
    static _eye = undefined, _to = undefined, _big = -1, _small = -1;
    with (obj_demo_game)
    {
        if (!ready) return;
        var _set = string_split(film, ":"), _rise = clamp((won_for - 0.2) / 2.6, 0, 1), _go = clamp(time / 7, 0, 1);
        _rise = _rise * _rise * (3 - 2 * _rise);
        _go = _go * _go * (3 - 2 * _go);
        // the camera: close behind him on the pier, wider in the village, and up when the lanterns rise
        var _wish = [lerp(px, 0.6, 0.35) + lerp(1.5, 0.5, _go), py + lerp(4.2, 7.0, _go) + 2.9 * _rise, pz + lerp(1.7, 3.1, _go) - 0.7 * _rise], _aim = [lerp(px, 0.4, 0.3 + 0.6 * _rise), py - 1.6 - 1.4 * _rise, pz + lerp(1.35, 1.5, _go) + 2.35 * _rise];
        if (_eye == undefined) { _eye = _wish; _to = _aim; }
        for (var _i = 0; _i < 3; _i++) { _eye[_i] += (_wish[_i] - _eye[_i]) * 0.045; _to[_i] += (_aim[_i] - _to[_i]) * 0.05; }
        if (film_frame mod real(_set[1]) == 0)
        {
            if (!surface_exists(_big)) { _big = surface_create(3840, 2160); _small = surface_create(1920, 1080); }
            surface_set_target(_big);
            blender_clear();
            blender_matrices_apply(matrix_build_lookat(_eye[0], _eye[1], _eye[2], _to[0], _to[1], _to[2], 0, 0, 1), matrix_build_projection_perspective_fov(46, 1920 / 1080, 0.1, 400));
            blender_draw();
            draw_coins();
            matrix_set(matrix_world, matrix_build_identity());
            surface_reset_target();
            surface_set_target(_small);
            gpu_set_tex_filter(true);
            gpu_set_blendenable(false);
            draw_surface_stretched(_big, 0, 0, 1920, 1080);
            gpu_set_blendenable(true);
            gpu_set_tex_filter(false);
            surface_reset_target();
            var _b = buffer_create(1920 * 1080 * 4, buffer_fixed, 1);
            buffer_get_surface(_b, _small, 0);
            buffer_save(_b, "gmblender_play/" + string_replace_all(string_format(film_frame, 5, 0), " ", "0") + ".raw");
            buffer_delete(_b);
            draw_surface_stretched(_small, 0, 0, surface_get_width(application_surface), surface_get_height(application_surface));
        }
        film_frame++;
        if (film_frame >= real(_set[0])) game_end();
    }
}
