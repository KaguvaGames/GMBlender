var _w = display_get_gui_width(), _h = display_get_gui_height(), _live = blender_status() == BlenderStatus.Live;
if (demo_back()) exit;
demo_text(224, 18, blender_status_text(), 1.3, _live ? make_colour_rgb(150, 235, 150) : make_colour_rgb(255, 200, 110));
var _s = blender_stats();
demo_text(224, 46, string(array_length(blender_objects())) + " objects, " + string_format(_s.received / 1048576, 1, 1) + " MB received, " + string(fps) + " fps", 1, c_ltgray);
if (blender_status() == BlenderStatus.Connecting)
{
    demo_text(40, 130, "1. Blender: Edit > Preferences > Get Extensions > Install from Disk...,\n   then choose gmblender_link-1.0.0.zip\n2. Open samples/island.blend, or any scene of yours\n3. In the 3D view press N, choose GameMaker, then Start the Link\n\nThis page finds it by itself.", 1.3);
}
var _names = ["Blender's view", "Scene camera", "Turn it here"];
for (var _i = 0; _i < 3; _i++) if (demo_button(_w - 206, 16 + _i * 64, 190, 56, _names[_i], look == _i)) look = _i;
// the animations of what is selected
var _mine = picked == undefined ? [] : blender_clips(picked);
for (var _i = 0; _i < min(6, array_length(_mine)); _i++)
{
    if (demo_button(_w - 206, 232 + _i * 56, 190, 48, "> " + _mine[_i], clip == _i))
    {
        if (clip == _i) { blender_animation_stop(picked); clip = -1; }
        else { blender_play(picked, _mine[_i], true, 1, 0.25); clip = _i; }
    }
}
if (demo_tapped())
{
    var _hit = demo_pick(demo_input().x, demo_input().y), _old = picked;
    picked = _hit == undefined ? undefined : _hit.object;
    // a character's animations belong to its armature
    if (picked != undefined && picked.rig != 0) picked = __blender().scene.objects[? picked.rig];
    if (_old != picked) clip = -1;
    blender_select(picked);
}
if (picked != undefined && blender_find(picked.name) != picked) picked = undefined;
if (picked != undefined)
{
    var _p = blender_position(picked), _text = picked.name + "  (" + picked.kind + ")\n" + string_format(_p[0], 1, 2) + ", " + string_format(_p[1], 1, 2) + ", " + string_format(_p[2], 1, 2);
    var _props = blender_property_names(picked);
    for (var _i = 0; _i < min(8, array_length(_props)); _i++) _text += "\n" + _props[_i] + " = " + string(blender_property(picked, _props[_i]));
    demo_text(24, _h - 190, _text, 1.2);
    var _at = demo_to_gui(_p[0], _p[1], _p[2]);
    if (_at != undefined) { draw_set_colour(make_colour_rgb(255, 160, 60)); draw_circle(_at[0], _at[1], 8, true); draw_circle(_at[0], _at[1], 9, true); draw_set_colour(c_white); }
}
