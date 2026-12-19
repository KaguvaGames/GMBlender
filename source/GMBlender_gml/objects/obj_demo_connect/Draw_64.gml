var _w = display_get_gui_width(), _h = display_get_gui_height(), _x = _w / 2 - 290;
draw_clear(make_colour_rgb(24, 27, 33));
if (demo_back()) exit;
if (blender_status() == BlenderStatus.NeedsCode) asking = true;
if (blender_status() == BlenderStatus.Loading || blender_status() == BlenderStatus.Live) { global.demo_host = host; room_goto(rm_live); exit; }
demo_text(_x, 100, asking ? "The code in Blender's panel (press N, GameMaker):" : "The address in Blender's panel (press N, GameMaker):", 1.4);
draw_set_colour(make_colour_rgb(45, 51, 62));
draw_roundrect(_x, 136, _x + 580, 200, false);
demo_text(_x + 16, 150, (asking ? code : host) + (current_time mod 900 < 450 ? "_" : ""), 2);
demo_text(_x, 212, blender_status() == BlenderStatus.Off ? "Blender needs \"Let other devices connect\" in the add-on's preferences." : blender_status_text(), 1.1, c_ltgray);
var _keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", ".", "0", "<"], _press = "";
for (var _i = 0; _i < 12; _i++)
    if (demo_button(_x + (_i mod 3) * 130, 250 + (_i div 3) * 84, 120, 74, _keys[_i] == "<" ? "erase" : _keys[_i])) _press = _keys[_i];
if (keyboard_check_pressed(vk_anykey))
{
    if (keyboard_check_pressed(vk_backspace)) _press = "<";
    else if (string_pos(keyboard_lastchar, "0123456789.") > 0) _press = keyboard_lastchar;
}
if (_press != "")
{
    var _t = asking ? code : host;
    _t = _press == "<" ? string_delete(_t, string_length(_t), 1) : string_copy(_t + _press, 1, asking ? 6 : 40);
    if (asking) code = _t; else host = _t;
}
if (demo_button(_x + 400, 250, 180, 158, asking ? "Pair" : "Connect", true) || keyboard_check_pressed(vk_enter))
{
    if (asking) { blender_code(code); code = ""; asking = false; }
    else blender_start({ host: host });
}
if (asking && demo_button(_x + 400, 418, 180, 74, "Address")) { asking = false; blender_stop(); }
