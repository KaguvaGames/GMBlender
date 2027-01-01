var _w = display_get_gui_width(), _h = display_get_gui_height(), _x = _w / 2 - 300, _y = _h / 2 - 230;
draw_clear(make_colour_rgb(24, 27, 33));
demo_text(_x, _y, "GMBlender", 3.2, make_colour_rgb(255, 160, 60));
demo_text(_x, _y + 62, "Blender and GameMaker, live", 1.5);
if (demo_button(_x, _y + 120, 600, 64, "Live: what is open in Blender on this computer")) { global.demo_host = "127.0.0.1"; room_goto(rm_live); }
if (demo_button(_x, _y + 196, 600, 64, "Live from another device: address and code")) room_goto(rm_connect);
if (demo_button(_x, _y + 272, 600, 64, "Little game: properties as game data")) room_goto(rm_game);
if (demo_button(_x, _y + 348, 600, 64, "The saved scene, without Blender")) room_goto(rm_saved);
demo_text(_x, _y + 436, "Live: install the add-on in Blender, open samples/harbour.blend or island.blend,\npress N in the 3D view, choose GameMaker, then Start the Link.", 1.1, c_ltgray);
