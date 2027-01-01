/// A little game whose level is data in Blender: empties with kind = "coin" are coins, objects with solid = true stop the
/// hero, "hero" has its speed. Play it from the saved files, or live (then move a tree in Blender while you play).
/// Lantern Harbour has more: "ground" is how high the ground is, deck = 0.66 makes the pier a floor, "follows" lets the lanterns float behind him.
live = false;
ready = false;
px = 0; py = 0; pz = 0; face = -90;
goal_x = 0; goal_y = 0; going = false;
coins = [];
score = 0;
playing = "";           // the hero's animation
won = 0;
won_for = 0;            // seconds since the last one
time = 0;
ground = undefined;     // heights, n x n, over a square of `side` metres; undefined: flat
trail = [];             // where he walked: [x, y, z], the newest last
film = demo_switch("GMBLENDER_PLAY");      // tests/play.sh: he plays alone, and every picture goes to a file
film_frame = 0;
film_at = 0;

/// Reads the level out of the scene
setup = function()
{
    var _start = blender_objects_with("kind", "start")[0], _p = blender_position(_start);
    px = _p[0]; py = _p[1]; pz = _p[2];
    face = 90;
    going = false;
    score = 0;
    won = 0;
    won_for = 0;
    coins = [];
    var _list = blender_objects_with("kind", "coin");
    for (var _i = 0; _i < array_length(_list); _i++)
    {
        var _c = blender_position(_list[_i]);
        array_push(coins, { x: _c[0], y: _c[1], z: _c[2], value: blender_property(_list[_i], "value", 1), got: false, place: 0, since: 0 });
    }
    var _coin = blender_find("Coin Model");
    if (_coin != undefined) blender_show(_coin, false);
    follows = _coin != undefined && blender_property(_coin, "follows", false);
    ground = blender_property(undefined, "ground", undefined);
    var _size = blender_property(undefined, "ground_size", [2, 1]);
    n = _size[0];
    side = _size[1];
    view = blender_property(undefined, "game_view", [7.5, 5.5, 0.8]);
    trail = [[px, py, pz]];
    demo_play_all();
    blender_play(blender_find("Hero"), "idle");
    playing = "idle";
    ready = true;
    if (film != "") instance_deactivate_object(obj_gmblender);      // the film has its own clock
}
begin_level = function()
{
    ready = false;
    if (live) blender_start({ host: global.demo_host });
    else blender_load(global.demo_scene, function(_ok) { if (_ok) setup(); });
}

/// How high the ground is; undefined where nobody can stand
floor_at = function(_x, _y)
{
    if (ground == undefined) return point_distance(0, 0, _x, _y) > 14 ? undefined : blender_position(blender_objects_with("kind", "start")[0])[2];
    var _u = clamp((_x / side + 0.5) * (n - 1), 0, n - 1.001), _v = clamp((-_y / side + 0.5) * (n - 1), 0, n - 1.001), _i = floor(_u), _k = floor(_v);
    _u -= _i;
    _v -= _k;
    var _at = _k * n + _i, _z = lerp(lerp(ground[_at], ground[_at + 1], _u), lerp(ground[_at + n], ground[_at + n + 1], _u), _v);
    var _decks = blender_objects_with("deck");
    for (_i = 0; _i < array_length(_decks); _i++)
    {
        var _b = blender_box(_decks[_i]);
        if (_x > _b[0] + 0.3 && _x < _b[3] - 0.3 && _y > _b[1] - 0.8 && _y < _b[4] - 0.2) return max(_z, blender_property(_decks[_i], "deck"));
    }
    return _z < 0.55 ? undefined : _z;
}

/// The place on his way so many metres back
behind = function(_far)
{
    var _i = array_length(trail) - 1, _a = [px, py, pz];
    for (; _i >= 0; _i--)
    {
        var _b = trail[_i], _d = point_distance_3d(_a[0], _a[1], _a[2], _b[0], _b[1], _b[2]);
        if (_d >= _far && _d > 0) return [lerp(_a[0], _b[0], _far / _d), lerp(_a[1], _b[1], _far / _d), lerp(_a[2], _b[2], _far / _d)];
        _far -= _d;
        _a = _b;
    }
    return _a;
}

draw_coins = function()
{
    var _coin = blender_find("Coin Model");
    if (_coin == undefined) return;
    for (var _i = 0; _i < array_length(coins); _i++)
    {
        var _c = coins[_i], _x = _c.x, _y = _c.y, _z = _c.z + 0.06 * dsin(time * 250 + _i * 40), _turn = time * 167;
        if (_c.got)
        {
            if (!follows) continue;
            // floats behind him; when he has them all they rise into the sky
            var _k = clamp((time - _c.since) / 0.55, 0, 1), _p = behind(0.75 + 0.5 * _c.place), _up = max(0, won_for - 0.35 - 0.09 * (array_length(coins) - _c.place));
            _k = _k * _k * (3 - 2 * _k);
            _z = lerp(_c.z, _p[2] + 1.05 + 0.13 * dsin(time * 190 + _c.place * 55), _k) + 0.6 * dsin(_k * 180) + 0.95 * power(_up, 1.35);
            _x = lerp(_c.x, _p[0], _k) + min(_up, 3) * 0.85 * dcos(_c.place * 137 + time * 30);
            _y = lerp(_c.y, _p[1], _k) + min(_up, 3) * 0.85 * dsin(_c.place * 137 + time * 30);
            _turn = _c.place * 40 + 20 * dsin(time * 120 + _c.place * 70);
        }
        blender_draw_object(_coin, follows ? matrix_build(_x, _y, _z, 0, 0, _turn, 1, 1, 1)
            : matrix_multiply(matrix_build(0, 0, 0, 90, 0, 0, 1, 1, 1), matrix_build(_x, _y, _z, 0, 0, _turn, 1, 1, 1)));
    }
}
begin_level();
