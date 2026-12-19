/// A little game whose level is data in Blender: empties with kind = "coin" are coins, objects with solid = true stop the
/// hero, "hero" has its speed. Play it from the saved files, or live (then move a tree in Blender while you play).
live = false;
ready = false;
px = 0; py = 0; pz = 0; face = -90;
goal_x = 0; goal_y = 0; going = false;
coins = [];
score = 0;
moving = false;
won = 0;

/// Reads the level out of the scene
setup = function()
{
    var _start = blender_objects_with("kind", "start")[0], _p = blender_position(_start);
    px = _p[0]; py = _p[1]; pz = _p[2];
    going = false;
    score = 0;
    won = 0;
    coins = [];
    var _list = blender_objects_with("kind", "coin");
    for (var _i = 0; _i < array_length(_list); _i++)
    {
        var _c = blender_position(_list[_i]);
        array_push(coins, { x: _c[0], y: _c[1], z: _c[2], value: blender_property(_list[_i], "value", 1), got: false });
    }
    var _coin = blender_find("Coin Model");
    if (_coin != undefined) blender_show(_coin, false);
    blender_play(blender_find("Hero"), "idle");
    var _sails = blender_find("Sails");
    if (_sails != undefined) blender_play(_sails, "spin");
    var _slime = blender_find("Slime");
    if (_slime != undefined) blender_play(_slime, "bounce");
    ready = true;
}
begin_level = function()
{
    ready = false;
    if (live) blender_start({ host: global.demo_host });
    else blender_load("island", function(_ok) { if (_ok) setup(); });
}
begin_level();
