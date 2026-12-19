if (!ready)
{
    if (live && blender_is_live() && array_length(blender_objects_with("kind", "start")) > 0 && blender_find("Hero") != undefined) setup();
    exit;
}
var _hero = blender_find("Hero");
if (_hero == undefined) { ready = false; exit; }
var _dt = min(delta_time, 100000) / 1000000, _dx = 0, _dy = 0;
// keys: along the picture
_dx = (keyboard_check(vk_right) || keyboard_check(ord("D"))) - (keyboard_check(vk_left) || keyboard_check(ord("A")));
_dy = (keyboard_check(vk_down) || keyboard_check(ord("S"))) - (keyboard_check(vk_up) || keyboard_check(ord("W")));
if (_dx != 0 || _dy != 0) going = false;
else if (going)
{
    _dx = goal_x - px;
    _dy = goal_y - py;
    if (point_distance(0, 0, _dx, _dy) < 0.12) { going = false; _dx = 0; _dy = 0; }
}
var _far = point_distance(0, 0, _dx, _dy), _walk = _far > 0;
if (_walk)
{
    var _step = min(blender_property(_hero, "speed", 3) * _dt, going ? _far : infinity);
    px += _dx / _far * _step;
    py += _dy / _far * _step;
    face -= angle_difference(face, point_direction(0, 0, _dx, _dy)) * min(1, _dt * 12);
    // whatever has solid = true in Blender: a circle when it has a radius, its box otherwise
    var _walls = blender_objects_with("solid", true);
    for (var _i = 0; _i < array_length(_walls); _i++)
    {
        var _r = blender_property(_walls[_i], "radius", 0), _cx, _cy, _min = 0.25;
        if (_r > 0) { var _p = blender_position(_walls[_i]); _cx = _p[0]; _cy = _p[1]; _min += _r; }
        else { var _b = blender_box(_walls[_i]); _cx = clamp(px, _b[0], _b[3]); _cy = clamp(py, _b[1], _b[4]); }
        var _d = point_distance(_cx, _cy, px, py);
        if (_d < _min && _d > 0) { px = _cx + (px - _cx) / _d * _min; py = _cy + (py - _cy) / _d * _min; }
    }
    var _edge = point_distance(0, 0, px, py);
    if (_edge > 14) { px *= 14 / _edge; py *= 14 / _edge; }
}
if (_walk != moving)
{
    moving = _walk;
    blender_play(_hero, moving ? "walk" : "idle", true, moving ? 1.6 : 1, 0.18);
}
// the armature's front is Blender's -Y, which is +Y here
blender_place(_hero, matrix_build(px, py, pz, 0, 0, -face - 90, 1, 1, 1));
for (var _i = 0; _i < array_length(coins); _i++)
{
    var _c = coins[_i];
    if (_c.got || point_distance(px, py, _c.x, _c.y) > 0.6) continue;
    _c.got = true;
    score += _c.value;
    won++;
}
