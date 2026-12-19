// GMBlender_draw: draws the scene with light and colours like Blender's, looks through its cameras, and finds what is under
// the mouse. Call these in a Draw event.

#macro __GMB_LAMPS 8

/// @func blender_draw()
/// @desc Draws the whole scene with the current view and projection (blender_camera_apply, blender_view_apply or your own
///       camera). It changes no setting of yours.
function blender_draw()
{
    var _scene = __blender().scene;
    _scene.build_list();
    __blender_draw_lists(_scene, _scene.list, _scene.list_clear, undefined, true);
}

/// @func blender_draw_object(object, [matrix])
/// @desc Draws one object and everything attached to it, also when it is hidden in Blender, at another place if you give a
///       matrix: the way to draw many copies of a model (blender_show(object, false) hides the original).
/// @param {Struct.BlenderObject} object
/// @param {Array<Real>} [matrix] in the world, as matrix_build makes it
function blender_draw_object(_object, _matrix = undefined)
{
    var _scene = __blender().scene, _before = _object.placed;
    _scene.build_list();
    if (_matrix != undefined) { _object.placed = _matrix; _scene.touch(_object); }
    var _list = [], _clear = [];
    __blender_collect(_scene, _object, _list, _clear, 0);
    __blender_draw_lists(_scene, _list, _clear, undefined, true);
    if (_matrix != undefined) { _object.placed = _before; _scene.touch(_object); }
}

/// @func blender_clear()
/// @desc Fills the screen (or the surface) with the colour of Blender's sky, and forgets the depth drawn before.
function blender_clear()
{
    draw_clear(blender_sky());
}

/// @func blender_sky()
/// @returns {Constant.Color} the sky as Blender shows it
function blender_sky()
{
    return blender_colour(__blender().scene.info.sky);
}

/// @func blender_colour(linear)
/// @desc A light colour [red, green, blue] as it looks on the screen with Blender's colour management.
/// @returns {Constant.Color}
function blender_colour(_c)
{
    var _look = __blender().scene.look, _out = [0, 0, 0];
    if (_look == undefined)
    {
        for (var _i = 0; _i < 3; _i++)
        {
            var _v = clamp(_c[_i], 0, 1);
            _out[_i] = 255 * (_v <= 0.0031308 ? _v * 12.92 : 1.055 * power(_v, 1 / 2.4) - 0.055);
        }
        return make_colour_rgb(round(_out[0]), round(_out[1]), round(_out[2]));
    }
    var _n = _look.size, _at = [0, 0, 0], _k = [0, 0, 0];
    for (var _i = 0; _i < 3; _i++)
    {
        var _t = clamp(log2(1 + 256 * max(0, _c[_i])) / 14, 0, 1) * (_n - 1);
        _at[_i] = min(floor(_t), _n - 2);
        _k[_i] = _t - _at[_i];
    }
    for (var _j = 0; _j < 8; _j++)
    {
        var _r = (_j & 1) != 0 ? 1 : 0, _g = (_j & 2) != 0 ? 1 : 0, _b = (_j & 4) != 0 ? 1 : 0;
        var _w = (_r ? _k[0] : 1 - _k[0]) * (_g ? _k[1] : 1 - _k[1]) * (_b ? _k[2] : 1 - _k[2]);
        var _p = ((_at[1] + _g) * _n * _n + (_at[2] + _b) * _n + _at[0] + _r) * 4;
        for (var _i = 0; _i < 3; _i++) _out[_i] += _w * buffer_peek(_look.data, _p + _i, buffer_u8);
    }
    return make_colour_rgb(round(_out[0]), round(_out[1]), round(_out[2]));
}

// --------------------------------------------------------------------------------------------------------------------
// Cameras
// --------------------------------------------------------------------------------------------------------------------

/// @func blender_camera_apply([object], [aspect])
/// @desc Looks through a camera of the scene: sets the view and the projection, until you set them again.
/// @param {Struct.BlenderObject} [object] a camera (default: Blender's active camera)
/// @param {Real} [aspect] width / height of what you draw on (default: the current view or surface). When the shape differs
///        from Blender's picture, everything the camera sees stays visible.
/// @returns {Bool} false when there is no camera
function blender_camera_apply(_object = undefined, _aspect = undefined)
{
    var _scene = __blender().scene;
    if (_object == undefined) _object = _scene.objects[? _scene.info.camera];
    if (_object == undefined) return false;
    var _c = _scene.cameras[? _object.data];
    if (_c == undefined) return false;
    __blender_look_from(_scene.world_of(_object), _c.tall, _c.wide, _c.near, _c.far, _c.ortho, _c.shift[0], _c.shift[1], _aspect);
    return true;
}

/// @func blender_view_apply([aspect])
/// @desc Looks from where Blender's 3D view looks (live link only).
/// @returns {Bool} false when Blender hasn't said where that is
function blender_view_apply(_aspect = undefined)
{
    var _v = __blender().scene.view;
    if (_v == undefined) return false;
    __blender_look_from(_v.place, _v.tall, 0, _v.near, _v.far, _v.ortho, 0, 0, _aspect);
    return true;
}

/// @ignore
function __blender_look_from(_m, _tall, _wide, _near, _far, _ortho, _shift_x, _shift_y, _aspect)
{
    if (_aspect == undefined)
    {
        var _s = surface_get_target();
        _aspect = _s != -1 && surface_exists(_s) ? surface_get_width(_s) / surface_get_height(_s) : window_get_width() / max(1, window_get_height());
    }
    if (_aspect <= 0) _aspect = 1;
    var _see = max(_tall, _wide / _aspect);      // the height that is seen: the whole picture fits
    // a camera looks along its -Z; its "up" is -Y here, because the axes were mirrored
    var _x = _m[12], _y = _m[13], _z = _m[14];
    var _v = matrix_build_lookat(_x, _y, _z, _x - _m[8], _y - _m[9], _z - _m[10], -_m[4], -_m[5], -_m[6]), _p;
    if (_ortho)
    {
        _p = matrix_build_projection_ortho(_see * _aspect, _see, _near, _far);
        _p[12] -= 2 * _shift_x * _wide / (_see * _aspect);
        _p[13] -= 2 * _shift_y * _tall / _see;
    }
    else
    {
        _p = matrix_build_projection_perspective_fov(2 * darctan(_see / 2), _aspect, _near, _far);
        _p[8] -= 2 * _shift_x * _wide / (_see * _aspect);
        _p[9] -= 2 * _shift_y * _tall / _see;
    }
    blender_matrices_apply(_v, _p);
}

/// @func blender_matrices_apply(view, projection)
/// @desc A camera of your own, without the usual minus signs: matrix_build_lookat(...) and
///       matrix_build_projection_perspective_fov(angle, width / height, near, far) give a picture the right way up.
///       (matrix_set would turn it upside down on macOS, Linux and phones: a GameMaker camera knows what each needs.)
/// @param {Array<Real>} view
/// @param {Array<Real>} projection
function blender_matrices_apply(_view, _projection)
{
    static _camera = camera_create();
    camera_set_view_mat(_camera, _view);
    camera_set_proj_mat(_camera, __blender_upside_down(_projection));
    camera_apply(_camera);
}

/// @ignore
function __blender_upside_down(_p)
{
    return [_p[0], -_p[1], _p[2], _p[3], _p[4], -_p[5], _p[6], _p[7], _p[8], -_p[9], _p[10], _p[11], _p[12], -_p[13], _p[14], _p[15]];
}

/// @ignore Is the first row of a surface the bottom of the picture here (OpenGL)? Asked once, of a GameMaker camera
function __blender_opengl()
{
    static _is = undefined;
    if (_is != undefined) return _is;
    var _view = matrix_get(matrix_view), _proj = matrix_get(matrix_projection), _s = surface_create(4, 4);
    surface_set_target(_s);
    blender_matrices_apply(matrix_build_lookat(0, -5, 0, 0, 0, 0, 0, 0, 1), matrix_build_projection_perspective_fov(50, 1, 1, 10));
    var _now = matrix_get(matrix_projection);
    surface_reset_target();
    surface_free(_s);
    matrix_set(matrix_view, _view);
    matrix_set(matrix_projection, _proj);
    _is = _now[5] < 0;
    return _is;
}

// --------------------------------------------------------------------------------------------------------------------
// What is under the mouse
// --------------------------------------------------------------------------------------------------------------------

/// @func blender_pick(x, y, width, height)
/// @desc What blender_draw() drew last at a point of the picture: exactly, also for bent and half-transparent things.
///       It draws the scene twice into a tiny surface: call it on a click, not every frame.
/// @param {Real} x, y the point, in pixels of the picture
/// @param {Real} width, height the size of the picture blender_draw() drew on
/// @returns {Struct|Undefined} { object, x, y, z, distance }, or undefined when there is nothing
function blender_pick(_x, _y, _width, _height)
{
    var _scene = __blender().scene;
    if (_scene.last_view == undefined) return undefined;
    var _size = 3, _surf = surface_create(_size, _size), _found = undefined;
    var _nx = 2 * (_x + 0.5) / _width - 1, _ny = 1 - 2 * (_y + 0.5) / _height;
    var _sx = _width / _size, _sy = _height / _size;
    var _old_view = matrix_get(matrix_view), _old_proj = matrix_get(matrix_projection), _old_world = matrix_get(matrix_world);
    surface_set_target(_surf);
    draw_clear_alpha(c_black, 1);
    var _proj = matrix_multiply(_scene.last_proj, [_sx, 0, 0, 0, 0, _sy, 0, 0, 0, 0, 1, 0, -_nx * _sx, -_ny * _sy, 0, 1]);
    blender_matrices_apply(_scene.last_view, _proj);
    _scene.build_list();
    var _state = { mode: 1, reach: 1, drawn: [] };
    __blender_draw_lists(_scene, _scene.list, _scene.list_clear, _state, false);
    surface_reset_target();
    var _c = surface_getpixel(_surf, _size div 2, _size div 2);
    var _n = colour_get_red(_c) + colour_get_green(_c) * 256 + colour_get_blue(_c) * 65536;
    if (_n > 0 && _n <= array_length(_state.drawn))
    {
        surface_set_target(_surf);
        draw_clear_alpha(c_black, 1);
        blender_matrices_apply(_scene.last_view, _proj);
        var _entry = _state.drawn[_n - 1];
        _state.mode = 2;
        _state.reach = _scene.last_reach;
        __blender_draw_lists(_scene, [_entry], [], _state, false);
        surface_reset_target();
        _c = surface_getpixel(_surf, _size div 2, _size div 2);
        var _d = (colour_get_red(_c) / 255 + colour_get_green(_c) / 65025 + colour_get_blue(_c) / 16581375) * _scene.last_reach;
        var _ray = __blender_ray(_scene.last_view, _scene.last_proj, _nx, _ny);
        _found = { object: _entry.copy != undefined ? _entry.owner : _entry.o, distance: _d, x: _ray[0] + _ray[3] * _d, y: _ray[1] + _ray[4] * _d, z: _ray[2] + _ray[5] * _d };
        if (_ray[6])
        {
            // without perspective the distance is counted from the camera's centre: along the ray it is shorter
            var _e = __blender_eye(_scene.last_view), _ox = _ray[0] - _e[0], _oy = _ray[1] - _e[1], _oz = _ray[2] - _e[2];
            _d = sqrt(max(0, _d * _d - (_ox * _ox + _oy * _oy + _oz * _oz)));
            _found.x = _ray[0] + _ray[3] * _d;
            _found.y = _ray[1] + _ray[4] * _d;
            _found.z = _ray[2] + _ray[5] * _d;
            _found.distance = _d;
        }
    }
    matrix_set(matrix_view, _old_view);
    matrix_set(matrix_projection, _old_proj);
    matrix_set(matrix_world, _old_world);
    surface_free(_surf);
    return _found;
}

/// @func blender_to_screen(x, y, z, width, height)
/// @desc Where a point of the world was in the last blender_draw(): for names and icons over things.
/// @returns {Array<Real>|Undefined} [x, y], or undefined when it is behind the camera
function blender_to_screen(_x, _y, _z, _width, _height)
{
    var _scene = __blender().scene;
    if (_scene.last_view == undefined) return undefined;
    var _m = matrix_multiply(_scene.last_view, _scene.last_proj);
    var _w = _x * _m[3] + _y * _m[7] + _z * _m[11] + _m[15];
    if (_w <= 0) return undefined;
    return [(_x * _m[0] + _y * _m[4] + _z * _m[8] + _m[12]) / _w * _width / 2 + _width / 2,
            (_x * _m[1] + _y * _m[5] + _z * _m[9] + _m[13]) / _w * -_height / 2 + _height / 2];
}

/// @ignore The camera's position, from a view matrix
function __blender_eye(_v)
{
    return [-(_v[12] * _v[0] + _v[13] * _v[1] + _v[14] * _v[2]), -(_v[12] * _v[4] + _v[13] * _v[5] + _v[14] * _v[6]),
            -(_v[12] * _v[8] + _v[13] * _v[9] + _v[14] * _v[10])];
}

/// @ignore [x, y, z, direction x, y, z, without perspective]
function __blender_ray(_v, _p, _nx, _ny)
{
    var _e = __blender_eye(_v), _dx, _dy, _dz, _ortho = _p[15] > 0.5;
    if (_ortho)
    {
        var _a = (_nx - _p[12]) / _p[0], _b = (_ny - _p[13]) / _p[5];
        return [_e[0] + _v[0] * _a + _v[1] * _b, _e[1] + _v[4] * _a + _v[5] * _b, _e[2] + _v[8] * _a + _v[9] * _b, _v[2], _v[6], _v[10], true];
    }
    _dx = (_nx - _p[8]) / _p[0];
    _dy = (_ny - _p[9]) / _p[5];
    _dz = sqrt(_dx * _dx + _dy * _dy + 1);
    _dx /= _dz;
    _dy /= _dz;
    _dz = 1 / _dz;
    return [_e[0], _e[1], _e[2], _v[0] * _dx + _v[1] * _dy + _v[2] * _dz, _v[4] * _dx + _v[5] * _dy + _v[6] * _dz, _v[8] * _dx + _v[9] * _dy + _v[10] * _dz, false];
}

// --------------------------------------------------------------------------------------------------------------------
// Internal
// --------------------------------------------------------------------------------------------------------------------

/// @ignore One thing to draw: a part of an object's mesh (or of an instance of it)
function __BlenderEntry(_o, _owner, _copy, _mesh, _part, _material) constructor
{
    o = _o;                  // whose mesh, materials, shape keys
    owner = _owner;          // whose place (an instancer, for a copy)
    copy = _copy;
    mesh = _mesh;
    part = _part;
    material = _material;
    kind = (_mesh.skin && _o.rig != 0 ? 1 : 0) + (array_length(_mesh.keys) > 0 ? 2 : 0);
    far = 0;
}

/// @ignore The shaders' uniforms, once
function __blender_shaders()
{
    static _made = undefined;
    if (_made != undefined) return _made;
    var _list = [sh_blender_static, sh_blender_skinned, sh_blender_morph, sh_blender_morph_skinned];
    _made = array_create(4);
    for (var _i = 0; _i < 4; _i++)
    {
        var _s = _list[_i];
        _made[_i] = {
            sh: _s, base: shader_get_uniform(_s, "u_base"), glow: shader_get_uniform(_s, "u_glow"), surface: shader_get_uniform(_s, "u_surface"),
            mode: shader_get_uniform(_s, "u_mode"), has: shader_get_uniform(_s, "u_has"), has2: shader_get_uniform(_s, "u_has2"),
            rough_from: shader_get_uniform(_s, "u_rough_from"), metal_from: shader_get_uniform(_s, "u_metal_from"), sky: shader_get_uniform(_s, "u_sky"),
            eye: shader_get_uniform(_s, "u_eye"), look: shader_get_uniform(_s, "u_look"), flat: shader_get_uniform(_s, "u_flat"),
            lamp_at: shader_get_uniform(_s, "u_lamp_at"), lamp_to: shader_get_uniform(_s, "u_lamp_to"), lamp_is: shader_get_uniform(_s, "u_lamp_is"),
            uv0: shader_get_uniform(_s, "u_uv0"), uv1: shader_get_uniform(_s, "u_uv1"), joints: shader_get_uniform(_s, "u_joints"),
            bind: shader_get_uniform(_s, "u_bind"), morph: shader_get_uniform(_s, "u_morph"),
            maps: [-1, shader_get_sampler_index(_s, "u_normal_map"), shader_get_sampler_index(_s, "u_rough_map"),
                   shader_get_sampler_index(_s, "u_metal_map"), shader_get_sampler_index(_s, "u_glow_map")],
            look_map: shader_get_sampler_index(_s, "u_look_map"),
        };
    }
    return _made;
}

/// @ignore Grey, for objects without a material: the same as Blender's
function __blender_no_material()
{
    static _m = undefined;
    if (_m == undefined)
        _m = __blender_material({ name: "", base: [0.8, 0.8, 0.8, 1], metal: 0, rough: 0.5, spec: 0.5, glow: [0, 0, 0], alpha: "OPAQUE", cutoff: 0.5,
                                  two: true, unlit: false, bump: 1, vcol: false, nearest: false, edge: false });
    return _m;
}

/// @ignore Every object's entries, and the two lists of the scene. Only made again when something was added or changed.
function __blender_build(_scene)
{
    _scene.list_dirty = false;
    var _solid = [], _clear = [], _all = [], _k = ds_map_find_first(_scene.objects);
    _scene.lamps = [];
    repeat (ds_map_size(_scene.objects))
    {
        array_push(_all, _scene.objects[? _k]);
        _k = ds_map_find_next(_scene.objects, _k);
    }
    for (var _i = 0; _i < array_length(_all); _i++)
    {
        var _o = _all[_i], _shown = blender_is_shown(_o);
        _o.entries = [];
        if (_o.kind == "light") { if (_shown) array_push(_scene.lamps, _o); continue; }
        __blender_entries(_scene, _o, _o, undefined);
        if (!_shown || _o.source) continue;
        for (var _j = 0; _j < array_length(_o.entries); _j++) array_push(_o.entries[_j].material.blend ? _clear : _solid, _o.entries[_j]);
    }
    for (var _i = 0; _i < array_length(_all); _i++)
    {
        var _o = _all[_i], _n = array_length(_o.copies);
        if (_n == 0) continue;
        var _first = array_length(_o.entries), _shown = blender_is_shown(_o) || _o.shown_here == undefined;
        for (var _c = 0; _c < _n; _c++)
        {
            var _of = _scene.objects[? _o.copies[_c].of];
            if (_of != undefined) __blender_entries(_scene, _of, _o, _o.copies[_c]);
        }
        if (!_shown) continue;
        for (var _j = _first; _j < array_length(_o.entries); _j++) array_push(_o.entries[_j].material.blend ? _clear : _solid, _o.entries[_j]);
    }
    // the same shader and the same material one after the other: fewer changes while drawing
    array_sort(_solid, function(_a, _b)
    {
        if (_a.kind != _b.kind) return _a.kind - _b.kind;
        return _a.material.number - _b.material.number;
    });
    _scene.list = _solid;
    _scene.list_clear = _clear;
}

/// @ignore Adds the entries of _o's mesh to _owner
function __blender_entries(_scene, _o, _owner, _copy)
{
    var _mesh = _scene.meshes[? _o.mesh];
    if (_mesh == undefined) return;
    for (var _i = 0; _i < array_length(_mesh.parts); _i++)
    {
        var _p = _mesh.parts[_i], _mat = _p.slot < array_length(_o.mats) ? _scene.materials[? _o.mats[_p.slot]] : undefined;
        if (_mat == undefined) _mat = __blender_no_material();
        array_push(_owner.entries, new __BlenderEntry(_o, _owner, _copy, _mesh, _p, _mat));
    }
}

/// @ignore The entries of an object and of everything attached to it
function __blender_collect(_scene, _o, _list, _clear, _level)
{
    for (var _i = 0; _i < array_length(_o.entries); _i++) array_push(_o.entries[_i].material.blend ? _clear : _list, _o.entries[_i]);
    var _kids = _scene.kids[? _o.uid];
    if (_kids == undefined || _level > 100) return;
    for (var _i = 0; _i < array_length(_kids); _i++)
    {
        var _c = _scene.objects[? _kids[_i]];
        if (_c != undefined) __blender_collect(_scene, _c, _list, _clear, _level + 1);
    }
}

/// @ignore The lamps that matter most at the camera, as three arrays for the shader
function __blender_lamps(_scene, _eye)
{
    static _at = array_create(__GMB_LAMPS * 4, 0);
    static _to = array_create(__GMB_LAMPS * 4, 0);
    static _is = array_create(__GMB_LAMPS * 4, 0);
    static _out = [_at, _to, _is];
    var _list = _scene.lamps, _n = array_length(_list);
    if (_n > __GMB_LAMPS)
    {
        for (var _i = 0; _i < _n; _i++)
        {
            var _o = _list[_i], _l = _scene.lights[? _o.data], _m = _scene.world_of(_o);
            _o.near = _l == undefined ? -1 : (_l.type == "sun" ? infinity
                : _l.energy / max(1, sqr(_m[12] - _eye[0]) + sqr(_m[13] - _eye[1]) + sqr(_m[14] - _eye[2])));
        }
        array_sort(_list, function(_a, _b) { return _a.near > _b.near ? -1 : (_a.near < _b.near ? 1 : 0); });
    }
    for (var _i = 0; _i < __GMB_LAMPS; _i++)
    {
        var _k = _i * 4, _l = _i < _n ? _scene.lights[? _list[_i].data] : undefined;
        _at[_k + 3] = 0;
        if (_l == undefined) continue;
        var _m = _scene.world_of(_list[_i]), _s = sqrt(sqr(_m[8]) + sqr(_m[9]) + sqr(_m[10])), _e = _l.energy, _kind = 1;
        switch (_l.type)
        {
            case "point": _kind = 2; _e /= 4 * pi; break;
            case "spot":
                _kind = 3;
                _e /= 4 * pi;
                var _cos = dcos(_l.angle / 2);
                _to[_k + 3] = _cos;
                _is[_k + 3] = 1 / max((1 - _cos) * _l.blend, 0.00001);
                break;
            case "area": _kind = 4; _e /= pi; break;
        }
        _at[_k] = _m[12];
        _at[_k + 1] = _m[13];
        _at[_k + 2] = _m[14];
        _at[_k + 3] = _kind;
        _to[_k] = -_m[8] / _s;
        _to[_k + 1] = -_m[9] / _s;
        _to[_k + 2] = -_m[10] / _s;
        _is[_k] = _l.colour[0] * _e;
        _is[_k + 1] = _l.colour[1] * _e;
        _is[_k + 2] = _l.colour[2] * _e;
    }
    return _out;
}

/// @ignore The six sides of what the camera sees: [a, b, c, d] each, pointing inwards
function __blender_sides(_view, _proj)
{
    var _m = matrix_multiply(_view, _proj), _out = array_create(20);
    for (var _i = 0; _i < 5; _i++)
    {
        // left, right, top, bottom, far
        var _axis = _i div 2, _sign = (_i & 1) != 0 ? -1 : 1;
        if (_i == 4) _sign = -1;
        var _a = _m[3] + _sign * _m[_axis], _b = _m[7] + _sign * _m[4 + _axis], _c = _m[11] + _sign * _m[8 + _axis], _d = _m[15] + _sign * _m[12 + _axis];
        var _l = sqrt(_a * _a + _b * _b + _c * _c);
        if (_l < 0.0000001) _l = 1;
        _out[_i * 4] = _a / _l;
        _out[_i * 4 + 1] = _b / _l;
        _out[_i * 4 + 2] = _c / _l;
        _out[_i * 4 + 3] = _d / _l;
    }
    return _out;
}

/// @ignore The matrix of an entry. Sets flip and stretch of what it belongs to.
function __blender_entry_world(_scene, _e)
{
    var _c = _e.copy;
    if (_c == undefined)
    {
        if ((_e.kind & 1) == 0) return _scene.world_of(_e.o);
        var _rig = _scene.objects[? _e.o.rig];
        return _rig == undefined ? _scene.world_of(_e.o) : _scene.world_of(_rig);
    }
    var _w = _scene.world_of(_e.owner);
    if (_c.stamp != _e.owner.stamp)
    {
        _c.stamp = _e.owner.stamp;
        _c.world = matrix_multiply(_c.rel, _w);
        _scene.measure_matrix(_c, _c.world);
    }
    return _c.world;
}

/// @ignore Draws. _pick: undefined, or { mode, reach, drawn } to draw numbers or distances instead of colours.
function __blender_draw_lists(_scene, _solid, _clear, _pick, _keep)
{
    var _view = matrix_get(matrix_view), _proj = matrix_get(matrix_projection), _old_world = matrix_get(matrix_world);
    var _eye = __blender_eye(_view), _ortho = _proj[15] > 0.5;
    if (_keep)
    {
        var _gl = __blender_opengl();
        _scene.last_view = _view;
        _scene.last_proj = _gl && surface_get_target() != -1 ? __blender_upside_down(_proj) : _proj;     // the right way up
        // how far away something can be: for the distances of blender_pick
        _scene.last_reach = abs(_proj[14] / (1 - _proj[10])) * 1.1;
        if (_ortho) _scene.last_reach = abs((1 - _proj[14]) / _proj[10]) * 1.1 + 2 / abs(_proj[0]) + 2 / abs(_proj[5]);
        if (!(_scene.last_reach > 0.001 && _scene.last_reach < 1000000)) _scene.last_reach = 100000;
    }
    var _sides = __blender_sides(_view, _proj), _lamps = __blender_lamps(_scene, _eye), _shaders = __blender_shaders();
    var _draw = { scene: _scene, eye: _ortho ? [-_view[2], -_view[6], -_view[10], 1] : [_eye[0], _eye[1], _eye[2], 0], lamps: _lamps, pick: _pick,
                  sky: _scene.info.sky, look: __blender_texture(_scene.look), shaders: _shaders };
    if (_pick != undefined) _draw.eye = [_eye[0], _eye[1], _eye[2], 0];
    gpu_push_state();
    gpu_set_ztestenable(true);
    gpu_set_zwriteenable(true);
    gpu_set_zfunc(cmpfunc_lessequal);
    gpu_set_alphatestenable(false);
    gpu_set_fog(false, c_black, 0, 1);
    gpu_set_blendenable(false);
    gpu_set_colourwriteenable(true, true, true, true);
    __blender_submit(_scene, _solid, _draw, _sides);
    var _n = array_length(_clear);
    if (_n > 0)
    {
        for (var _i = 0; _i < _n; _i++)
        {
            var _e = _clear[_i], _w = __blender_entry_world(_scene, _e), _m = _e.mesh;
            _e.far = _view[2] * (_m.cx * _w[0] + _m.cy * _w[4] + _m.cz * _w[8] + _w[12]) + _view[6] * (_m.cx * _w[1] + _m.cy * _w[5] + _m.cz * _w[9] + _w[13])
                   + _view[10] * (_m.cx * _w[2] + _m.cy * _w[6] + _m.cz * _w[10] + _w[14]);
        }
        // what is far away first
        array_sort(_clear, function(_a, _b) { return _a.far > _b.far ? -1 : (_a.far < _b.far ? 1 : 0); });
        if (_pick == undefined)
        {
            gpu_set_blendenable(true);
            gpu_set_blendmode_ext_sepalpha(bm_src_alpha, bm_inv_src_alpha, bm_one, bm_inv_src_alpha);
            gpu_set_zwriteenable(false);
        }
        __blender_submit(_scene, _clear, _draw, _sides);
    }
    shader_reset();
    matrix_set(matrix_world, _old_world);
    gpu_pop_state();
}

/// @ignore
function __blender_submit(_scene, _list, _draw, _sides)
{
    static _joints = buffer_create(64 * 48, buffer_fixed, 4);
    var _n = array_length(_list), _shader = -1, _u = undefined, _last = undefined, _pick = _draw.pick, _cull = -1, _world = undefined;
    for (var _i = 0; _i < _n; _i++)
    {
        var _e = _list[_i], _part = _e.part, _o = _e.o, _mesh = _e.mesh, _mat = _e.material, _kind = _e.kind;
        if (_part.vb == -1) continue;
        var _w = __blender_entry_world(_scene, _e);
        var _of = _e.copy != undefined ? _e.copy : ((_kind & 1) != 0 ? _scene.objects[? _o.rig] : _o);
        if (_of == undefined) _of = _o;
        if (_kind == 0 && _pick == undefined)
        {
            // outside the picture?
            var _x = _mesh.cx * _w[0] + _mesh.cy * _w[4] + _mesh.cz * _w[8] + _w[12], _y = _mesh.cx * _w[1] + _mesh.cy * _w[5] + _mesh.cz * _w[9] + _w[13];
            var _z = _mesh.cx * _w[2] + _mesh.cy * _w[6] + _mesh.cz * _w[10] + _w[14], _r = -_mesh.r * _of.stretch, _out = false;
            for (var _s = 0; _s < 20; _s += 4)
            {
                if (_sides[_s] * _x + _sides[_s + 1] * _y + _sides[_s + 2] * _z + _sides[_s + 3] < _r) { _out = true; break; }
            }
            if (_out) continue;
        }
        var _vb = _part.vb, _morph = undefined;
        if ((_kind & 2) != 0)
        {
            _morph = __blender_morph(_scene, _mesh, _part, _o.clip_weights != undefined ? _o.clip_weights : _o.weights);
            if (_morph == undefined) _kind &= 1;        // no shape key moves anything now
            else if (_part.write != undefined) { _vb = _part.morph_vb; _kind &= 1; }
            else _vb = _part.morph_vb;
        }
        if (_kind != _shader)
        {
            _shader = _kind;
            _u = _draw.shaders[_kind];
            shader_set(_u.sh);
            shader_set_uniform_f_array(_u.eye, _draw.eye);
            if (_pick == undefined)
            {
                shader_set_uniform_f(_u.sky, _draw.sky[0], _draw.sky[1], _draw.sky[2], 0);
                shader_set_uniform_f_array(_u.lamp_at, _draw.lamps[0]);
                shader_set_uniform_f_array(_u.lamp_to, _draw.lamps[1]);
                shader_set_uniform_f_array(_u.lamp_is, _draw.lamps[2]);
                shader_set_uniform_f(_u.flat, 0, 0, 0, 0);
            }
            if (_draw.look != -1)
            {
                texture_set_stage(_u.look_map, _draw.look);
                gpu_set_tex_filter_ext(_u.look_map, true);
                gpu_set_tex_repeat_ext(_u.look_map, false);
                shader_set_uniform_f(_u.look, _scene.look.size, 0, 0, 0);
            }
            else shader_set_uniform_f(_u.look, 0, 0, 0, 0);
            _last = undefined;
            _world = undefined;
        }
        if (_mat != _last)
        {
            _last = _mat;
            __blender_set_material(_scene, _u, _mat);
        }
        if (_pick != undefined)
        {
            if (_pick.mode == 1)
            {
                array_push(_pick.drawn, _e);
                var _number = array_length(_pick.drawn);
                shader_set_uniform_f(_u.flat, (_number & 255) / 255, ((_number >> 8) & 255) / 255, ((_number >> 16) & 255) / 255, 1);
            }
            else shader_set_uniform_f(_u.flat, _pick.reach, 0, 0, 2);
        }
        if (_w != _world)
        {
            matrix_set(matrix_world, _w);
            _world = _w;
        }
        if ((_kind & 1) != 0)
        {
            var _arm = _of, _pose = _arm.pose;
            if (_pose != -1)
            {
                var _bones = _part.bones, _c = array_length(_bones), _max = buffer_get_size(_pose) div 48;
                if (_part.plain && _c <= _max) shader_set_uniform_f_buffer(_u.joints, _pose, 0, _c * 12);
                else
                {
                    for (var _b = 0; _b < _c; _b++)
                        if (_bones[_b] < _max) __blender_copy_48(_pose, _bones[_b] * 48, _joints, _b * 48);
                    shader_set_uniform_f_buffer(_u.joints, _joints, 0, _c * 12);
                }
            }
            if (_o.bind != undefined) shader_set_uniform_f_array(_u.bind, _o.bind);
            else shader_set_uniform_f_array(_u.bind, __blender_same_place());
        }
        if (_morph != undefined && (_kind & 2) != 0) shader_set_uniform_f_array(_u.morph, _morph);
        // Blender's front faces are clockwise here; a mirrored object's are the other way round
        var _want = _mat.two ? cull_noculling : (_of.flip ? cull_clockwise : cull_counterclockwise);
        if (_want != _cull) { _cull = _want; gpu_set_cullmode(_want); }
        vertex_submit(_vb, pr_trianglelist, _mat.tex);
    }
    // a surface that stays bound can't be drawn into in a browser
}

/// @ignore
function __blender_same_place()
{
    static _m = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0];
    return _m;
}

/// @ignore One bone's matrix
function __blender_copy_48(_from, _from_at, _to, _to_at)
{
    if (!__blender_in_browser()) { buffer_copy(_from, _from_at, 48, _to, _to_at); return; }
    for (var _i = 0; _i < 48; _i += 4) buffer_poke(_to, _to_at + _i, buffer_f32, buffer_peek(_from, _from_at + _i, buffer_f32));
}

/// @ignore
function __blender_set_material(_scene, _u, _m)
{
    var _tex = [-1, -1, -1, -1, -1];
    for (var _i = 0; _i < 5; _i++)
    {
        if (_m.pics[_i] == undefined) continue;
        _tex[_i] = __blender_texture(_scene.images[? _m.pics[_i]]);
        if (_i > 0 && _tex[_i] != -1) texture_set_stage(_u.maps[_i], _tex[_i]);
    }
    _m.tex = _tex[0];
    shader_set_uniform_f(_u.base, _m.base[0], _m.base[1], _m.base[2], _m.base[3]);
    shader_set_uniform_f(_u.glow, _m.glow[0], _m.glow[1], _m.glow[2], 0);
    shader_set_uniform_f_array(_u.surface, _m.surface);
    shader_set_uniform_f_array(_u.mode, _m.mode);
    shader_set_uniform_f(_u.has, _tex[0] != -1 ? 1 : 0, _tex[1] != -1 ? 1 : 0, _tex[2] != -1 ? 1 : 0, _tex[3] != -1 ? 1 : 0);
    shader_set_uniform_f(_u.has2, _tex[4] != -1 ? 1 : 0, 0, 0, 0);
    shader_set_uniform_f_array(_u.rough_from, _m.rough_from);
    shader_set_uniform_f_array(_u.metal_from, _m.metal_from);
    shader_set_uniform_f_array(_u.uv0, _m.uv0);
    shader_set_uniform_f_array(_u.uv1, _m.uv1);
    for (var _i = 0; _i < 5; _i++)
    {
        if (_tex[_i] == -1) continue;
        var _stage = _i == 0 ? 0 : _u.maps[_i];
        gpu_set_tex_filter_ext(_stage, !_m.nearest);
        gpu_set_tex_repeat_ext(_stage, !_m.clamped);
    }
}

/// @ignore Puts the (at most four) shape keys that count most next to the vertices. Returns their weights, or undefined.
function __blender_morph(_scene, _mesh, _part, _weights)
{
    if (_part.write != undefined) return _part.write(_part, _weights);
    var _n = min(array_length(_weights), array_length(_part.keys)), _best = [-1, -1, -1, -1], _w = [0, 0, 0, 0];
    for (var _i = 0; _i < _n; _i++)
    {
        var _a = abs(_weights[_i]);
        if (_a < 0.0001) continue;
        for (var _j = 0; _j < 4; _j++)
        {
            if (_best[_j] == -1 || _a > abs(_w[_j]))
            {
                for (var _k = 3; _k > _j; _k--) { _best[_k] = _best[_k - 1]; _w[_k] = _w[_k - 1]; }
                _best[_j] = _i;
                _w[_j] = _weights[_i];
                break;
            }
        }
    }
    if (_best[0] == -1) return undefined;
    // keys that are in the buffer already keep their place there
    var _of = _part.morph_of, _ok = _of != undefined;
    if (_ok)
    {
        for (var _j = 0; _j < 4 && _ok; _j++) if (_best[_j] != -1 && !array_contains(_of, _best[_j])) _ok = false;
        if (_ok)
        {
            var _out = [0, 0, 0, 0];
            for (var _j = 0; _j < 4; _j++) if (_of[_j] != -1 && _of[_j] < _n) _out[_j] = _weights[_of[_j]];
            return _out;
        }
    }
    // free places take the keys that were there before: a key that goes to 0 and back costs nothing
    if (_of != undefined)
    {
        for (var _j = 0; _j < 4; _j++)
        {
            if (_best[_j] != -1) continue;
            for (var _k = 0; _k < 4; _k++) if (_of[_k] != -1 && !array_contains(_best, _of[_k])) { _best[_j] = _of[_k]; break; }
        }
    }
    var _stride = _mesh.skin ? 72 : 52, _count = _part.n, _base = _scene.blobs[? _part.blob];
    if (_base == undefined || _base.size != _count * _stride) return undefined;
    var _buf = buffer_create(_count * (_stride + 64), buffer_fixed, 4);
    __blender_interleave(_base.b, _stride, _buf, 0, _stride + 64, _count);
    for (var _j = 0; _j < 4; _j++)
    {
        if (_best[_j] == -1) continue;
        var _key = _scene.blobs[? _part.keys[_best[_j]]];
        if (_key != undefined && _key.size == _count * 16) __blender_interleave(_key.b, 16, _buf, _stride + _j * 16, _stride + 64, _count);
    }
    if (_part.morph_vb != -1) vertex_delete_buffer(_part.morph_vb);
    _part.morph_vb = vertex_create_buffer_from_buffer_ext(_buf, __blender_format(_mesh.skin, true), 0, _count);
    vertex_freeze(_part.morph_vb);
    buffer_delete(_buf);
    _part.morph_of = _best;
    var _result = [0, 0, 0, 0];
    for (var _j = 0; _j < 4; _j++) if (_best[_j] != -1 && _best[_j] < _n) _result[_j] = _weights[_best[_j]];
    return _result;
}

/// @ignore Writes records of _size bytes one every _step bytes
function __blender_interleave(_from, _size, _to, _at, _step, _count)
{
    if (!__blender_in_browser())
    {
        buffer_copy_stride(_from, 0, _size, _size, _count, _to, _at, _step);
        return;
    }
    for (var _i = 0; _i < _count; _i++)
    {
        var _a = _i * _size, _b = _at + _i * _step;
        for (var _j = 0; _j < _size; _j += 4) buffer_poke(_to, _b + _j, buffer_u32, buffer_peek(_from, _a + _j, buffer_u32));
    }
}
