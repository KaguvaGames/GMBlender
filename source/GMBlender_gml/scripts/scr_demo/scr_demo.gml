// The demo's own helpers: buttons a finger can press, an orbit camera, the autotest switches. Not part of GMBlender.

/// true once per click or tap, in GUI coordinates; a button takes the click away from what is behind it
function demo_input()
{
    static _i = { x: 0, y: 0, down: false, pressed: false, released: false, used: false, moved: 0, x0: 0, y0: 0, dx: 0, dy: 0 };
    return _i;
}

function demo_input_update()
{
    var _i = demo_input(), _x = device_mouse_x_to_gui(0), _y = device_mouse_y_to_gui(0);
    _i.pressed = device_mouse_check_button_pressed(0, mb_left);
    _i.down = device_mouse_check_button(0, mb_left);
    _i.released = device_mouse_check_button_released(0, mb_left);
    if (_i.pressed) { _i.x0 = _x; _i.y0 = _y; _i.moved = 0; _i.used = false; _i.x = _x; _i.y = _y; }
    _i.dx = _i.down ? _x - _i.x : 0;
    _i.dy = _i.down ? _y - _i.y : 0;
    _i.x = _x;
    _i.y = _y;
    _i.moved = max(_i.moved, point_distance(_x, _y, _i.x0, _i.y0));
}

/// A short press that no button took
function demo_tapped()
{
    var _i = demo_input();
    return _i.released && !_i.used && _i.moved < 12;
}

/// Draw GUI: a button. Returns true when it was pressed.
function demo_button(_x, _y, _w, _h, _text, _on = false)
{
    var _i = demo_input(), _over = point_in_rectangle(_i.x, _i.y, _x, _y, _x + _w, _y + _h);
    if (_over && _i.pressed) _i.used = true;
    draw_set_alpha(0.85);
    draw_set_colour(_on ? make_colour_rgb(232, 125, 13) : (_over ? make_colour_rgb(70, 78, 92) : make_colour_rgb(38, 43, 52)));
    draw_roundrect_ext(_x, _y, _x + _w, _y + _h, 12, 12, false);
    draw_set_alpha(1);
    draw_set_colour(c_white);
    draw_set_halign(fa_center);
    draw_set_valign(fa_middle);
    var _s = min(1.3, (_w - 12) / max(1, string_width(_text)));
    draw_text_transformed(_x + _w / 2, _y + _h / 2, _text, _s, _s, 0);
    draw_set_halign(fa_left);
    draw_set_valign(fa_top);
    return _over && _i.pressed;
}

/// Every page has it: back to the menu with a finger (or Escape)
function demo_back()
{
    if (demo_button(16, 16, 190, 56, "< Back to menu") || keyboard_check_pressed(vk_escape)) { room_goto(rm_menu); return true; }
    return false;
}

function demo_text(_x, _y, _text, _size = 1.2, _colour = c_white)
{
    draw_set_colour(c_black);
    draw_set_alpha(0.6);
    draw_text_transformed(_x + 1.5, _y + 1.5, _text, _size, _size, 0);
    draw_set_alpha(1);
    draw_set_colour(_colour);
    draw_text_transformed(_x, _y, _text, _size, _size, 0);
    draw_set_colour(c_white);
}

/// A camera that turns around a point: drag to turn, wheel or the + and - buttons to come closer
function DemoCamera() constructor
{
    x = 0; y = 0; z = 1;
    yaw = -60; pitch = 22; away = 16;

    static step = function()
    {
        var _i = demo_input();
        if (_i.down && !_i.used)
        {
            yaw -= _i.dx * 0.35;
            pitch = clamp(pitch + _i.dy * 0.25, -10, 85);
        }
        if (mouse_wheel_up()) away *= 0.9;
        if (mouse_wheel_down()) away /= 0.9;
        away = clamp(away, 1, 200);
    }

    static apply = function(_fov = 50)
    {
        var _c = dcos(pitch) * away;
        blender_matrices_apply(matrix_build_lookat(x + dcos(yaw) * _c, y - dsin(yaw) * _c, z + dsin(pitch) * away, x, y, z, 0, 0, 1),
                               matrix_build_projection_perspective_fov(_fov, demo_aspect(), 0.1, 500));
    }
}

function demo_aspect()
{
    return surface_get_width(application_surface) / max(1, surface_get_height(application_surface));
}

/// What is under a point of the GUI in the 3D picture. The harbour's lamps have a wide glow that is only light: a tap goes
/// through it, to the ground behind.
function demo_pick(_x, _y)
{
    var _glows = array_filter(blender_objects("mesh"), function(_o) { return string_starts_with(_o.name, "Glow.") || _o.name == "Beam"; }), _was = [];
    for (var _i = 0; _i < array_length(_glows); _i++) { _was[_i] = _glows[_i].shown_here; blender_show(_glows[_i], false); }
    var _hit = blender_pick(_x / display_get_gui_width() * 1000, _y / display_get_gui_height() * 1000, 1000, 1000);
    for (var _i = 0; _i < array_length(_glows); _i++) blender_show(_glows[_i], _was[_i]);
    return _hit;
}

/// Where a point of the world is on the GUI, or undefined
function demo_to_gui(_x, _y, _z)
{
    return blender_to_screen(_x, _y, _z, display_get_gui_width(), display_get_gui_height());
}

/// For a test: is the hero's red hat where it should be in the picture itself, and above his feet?
function demo_check_upright()
{
    var _hero = blender_find("Hero");
    if (_hero == undefined) return "no hero: WRONG";
    var _p = blender_position(_hero), _hat = undefined, _feet = demo_to_gui(_p[0], _p[1], _p[2]);
    if (_feet == undefined) return "the hero is out of view";
    var _sx = surface_get_width(application_surface) / display_get_gui_width(), _sy = surface_get_height(application_surface) / display_get_gui_height();
    for (var _z = 1; _z < 3 && _hat == undefined; _z += 0.03)
    {
        var _at = demo_to_gui(_p[0], _p[1], _p[2] + _z);
        if (_at == undefined || _at[0] < 0 || _at[1] < 0 || _at[0] >= display_get_gui_width() || _at[1] >= display_get_gui_height()) continue;
        var _c = surface_getpixel(application_surface, _at[0] * _sx, _at[1] * _sy);
        if (colour_get_red(_c) > 130 && colour_get_red(_c) > 1.8 * colour_get_green(_c) && colour_get_red(_c) > 1.8 * colour_get_blue(_c)) _hat = _at;
    }
    if (_hat == undefined) return "no red hat where it should be: WRONG";
    return _hat[1] < _feet[1] ? "upright" : "upside down: WRONG";
}

/// For a test: taps the ground under the nearest coin that can be seen, and tells how far from it the tap went
function demo_check_tap()
{
    with (obj_demo_game)
    {
        if (!ready) return "no game: WRONG";
        var _best = infinity, _beside = 0;
        for (var _i = 0; _i < array_length(coins); _i++)
        {
            var _way = point_distance(px, py, coins[_i].x, coins[_i].y), _floor = floor_at(coins[_i].x, coins[_i].y);
            if (_way >= _best || _floor == undefined) continue;
            var _at = demo_to_gui(coins[_i].x, coins[_i].y, _floor);
            if (_at == undefined || _at[0] < 0 || _at[1] < 0 || _at[0] > display_get_gui_width() || _at[1] > display_get_gui_height()) continue;
            var _hit = demo_pick(_at[0], _at[1]);
            if (_hit == undefined) continue;
            var _far = point_distance(_hit.x, _hit.y, coins[_i].x, coins[_i].y);
            if (_far > 0.6) continue;       // a tree or a hill is in front
            goal_x = _hit.x;
            goal_y = _hit.y;
            going = true;
            _best = _way;
            _beside = _far;
        }
        if (_best < infinity) return "a tap went " + string_format(_beside, 1, 2) + " m beside a coin";
    }
    return "no tap reached a coin: WRONG";
}

/// The switches of a test run: environment variables, the page's address, or an included file on phones
function demo_switch(_name)
{
    if (os_browser != browser_not_a_browser)
    {
        for (var _i = 0; _i <= parameter_count(); _i++)
        {
            var _p = parameter_string(_i), _at = string_pos(string_lower(_name) + "=", _p);
            if (_at > 0) { _p = string_delete(_p, 1, _at + string_length(_name)); _at = string_pos("&", _p); return _at > 0 ? string_copy(_p, 1, _at - 1) : _p; }
        }
        return "";
    }
    if (os_type == os_android || os_type == os_ios)
    {
        static _text = undefined;
        if (_text == undefined)
        {
            _text = "";
            var _b = buffer_load("gmblender_test.txt");
            if (_b >= 0) { _text = buffer_read(_b, buffer_text); buffer_delete(_b); }
        }
        var _at = string_pos(_name + "=", _text);
        if (_at == 0) return environment_get_variable(_name);       // Xcode's tools can set them
        var _v = string_delete(_text, 1, _at + string_length(_name));
        _at = string_pos(";", _v);
        return _at > 0 ? string_copy(_v, 1, _at - 1) : string_trim(_v);
    }
    return environment_get_variable(_name);
}

/// The other saved scene. Returns true when it was pressed
function demo_scene_button(_x, _y)
{
    if (!demo_button(_x, _y, 190, 56, global.demo_scene == "harbour" ? "The windmill island" : "Lantern Harbour")) return false;
    global.demo_scene = global.demo_scene == "harbour" ? "island" : "harbour";
    return true;
}

/// Everything in the scene that has an animation of its own plays it
function demo_play_all()
{
    var _all = blender_objects();
    for (var _i = 0; _i < array_length(_all); _i++)
    {
        if (_all[_i].name == "Hero") continue;
        var _clips = blender_clips(_all[_i]);
        if (array_length(_clips) > 0) blender_play(_all[_i], _clips[0]);
    }
}
