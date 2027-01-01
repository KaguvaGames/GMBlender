if (film != "") exit;
var _w = display_get_gui_width(), _h = display_get_gui_height();
if (demo_back()) exit;
if (demo_button(_w - 206, 16, 190, 56, "Saved files", !live) && live) { live = false; begin_level(); }
if (demo_button(_w - 206, 80, 190, 56, "Live from Blender", live) && !live) { live = true; begin_level(); }
if (!live && demo_scene_button(_w - 206, 144)) begin_level();
if (!ready) { demo_text(224, 20, live ? blender_status_text() : "Loading...", 1.3); exit; }
demo_text(224, 18, string(blender_property(undefined, "title", "")) + "   " + blender_property(undefined, "things", "coins") + " " + string(won) + " / " + string(array_length(coins)) + "   points " + string(score), 1.5);
demo_text(224, 48, "Tap the ground, or use the arrow keys", 1, c_ltgray);
if (won == array_length(coins) && won > 0)
{
    demo_text(_w / 2 - 130, _h * 0.3, blender_property(undefined, "won", "All the coins!"), 3, make_colour_rgb(255, 210, 90));
    if (demo_button(_w / 2 - 110, _h * 0.3 + 70, 220, 64, "Again", true)) setup();
}
if (demo_tapped())
{
    var _hit = demo_pick(demo_input().x, demo_input().y);
    if (_hit != undefined) { goal_x = _hit.x; goal_y = _hit.y; going = true; }
}
