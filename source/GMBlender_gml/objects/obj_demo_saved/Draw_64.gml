var _w = display_get_gui_width();
if (demo_back()) exit;
demo_text(224, 18, failed != "" ? failed : (ready ? "island.glb + island.json, no Blender" : "Loading..."), 1.3);
demo_text(224, 46, string(fps) + " fps", 1, c_ltgray);
if (demo_button(_w - 206, 16, 190, 56, "Scene camera", look == 1)) look = 1;
if (demo_button(_w - 206, 80, 190, 56, "Turn it here", look == 2)) look = 2;
var _hero = blender_find("Hero"), _clips = ready ? blender_clips(_hero) : [];
for (var _i = 0; _i < array_length(_clips); _i++)
    if (demo_button(_w - 206, 168 + _i * 56, 190, 48, "> " + _clips[_i], _hero.play != undefined && _hero.play.clip == _clips[_i])) blender_play(_hero, _clips[_i], true, 1, 0.3);
