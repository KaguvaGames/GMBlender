demo_input_update();
// in a browser: as big as the page
if (os_browser != browser_not_a_browser && (browser_width != window_get_width() || browser_height != window_get_height()) && browser_width > 0)
    window_set_size(browser_width, browser_height);
var _w = window_get_width(), _h = window_get_height();
if (_w > 0 && _h > 0 && (_w != gw || _h != gh))
{
    gw = _w;
    gh = _h;
    surface_resize(application_surface, _w, _h);
    var _tall = max(720, 1180 * _h / _w);         // upright phones get a taller GUI, so that nothing gets too small
    display_set_gui_size(round(_tall * _w / _h), round(_tall));
}

if (array_length(shots) > 0)
{
    if (shot >= 0 && current_time > shot_from)
    {
        shot_frames++;
        if (shot_frames > 1) shot_worst = max(shot_worst, delta_time / 1000);
        // the hero of the little game fetches a coin, by a tap where the picture shows its ground; tried again until the level has been drawn
        if (room == rm_game && obj_demo_game.ready && obj_demo_game.won == 0 && (shot_tap == "" || string_count("WRONG", shot_tap) > 0)) shot_tap = demo_check_tap();
    }
    // Blender on another device: a phone asks its owner first, so this page waits for the link and then counts again
    if (shot >= 0 && room == rm_live && !shot_live && demo_switch("GMBLENDER_HOST") != "")
    {
        if (blender_is_live()) { shot_live = true; shot_at = current_time + 12000; shot_from = current_time + 2000; shot_frames = 0; shot_worst = 0; }
        else if (current_time < shot_from + 120000) shot_at = current_time + 1000;
    }
    if (current_time > shot_at)
    {
        if (shot >= 0)
        {
            screen_save("gmblender_shot_" + shots[shot][2] + ".png");
            shot_log += shots[shot][2] + ": " + string_format(shot_frames * 1000 / max(1, current_time - shot_from), 1, 1) + " fps, longest frame " + string(round(shot_worst)) + " ms, "
                      + string(array_length(blender_objects())) + " objects";
            if (room == rm_game) shot_log += ", coins " + string(obj_demo_game.won) + ", " + (shot_tap == "" ? "no tap: WRONG" : shot_tap);
            if (room == rm_saved || room == rm_game || blender_is_live()) shot_log += ", " + demo_check_upright();
            if ((room == rm_saved || room == rm_game) && array_length(blender_objects()) < 81) shot_log += ", too few objects: WRONG";     // the sample island has 81, the harbour more
            if (room == rm_live) shot_log += ", " + blender_status_text() + (demo_switch("GMBLENDER_HOST") != "" && !blender_is_live() ? ": WRONG" : "");
            shot_log += "\n";
        }
        shot++;
        if (shot >= array_length(shots))
        {
            shots = [];
            shot_log += "RESULT: " + (string_count("WRONG", shot_log) > 0 ? "FAILED" : "passed") + ", window " + string(window_get_width()) + " x " + string(window_get_height()) + "\n";
            var _f = file_text_open_write("gmblender_shot_log.txt");
            file_text_write_string(_f, shot_log);
            file_text_close(_f);
            show_debug_message(shot_log);
            game_end();
        }
        else
        {
            shot_at = current_time + shots[shot][1] * 1000;
            shot_from = current_time + 1000;
            shot_frames = 0;
            shot_worst = 0;
            shot_tap = "";
            if (array_length(shots[shot]) > 3) global.demo_scene = shots[shot][3];
            if (room != shots[shot][0]) room_goto(shots[shot][0]);
        }
    }
}
