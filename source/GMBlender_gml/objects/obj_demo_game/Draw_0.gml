blender_clear();
// not matrix_set: that is upside down on macOS, Linux and phones
blender_matrices_apply(matrix_build_lookat(px, py + 7.5, pz + 5.5, px, py - 0.5, pz + 0.8, 0, 0, 1),
                       matrix_build_projection_perspective_fov(55, demo_aspect(), 0.1, 200));
blender_draw();
if (ready)
{
    var _coin = blender_find("Coin Model");
    if (_coin != undefined)
        for (var _i = 0; _i < array_length(coins); _i++)
            if (!coins[_i].got)
                blender_draw_object(_coin, matrix_multiply(matrix_build(0, 0, 0, 90, 0, 0, 1, 1, 1), matrix_build(coins[_i].x, coins[_i].y, coins[_i].z + 0.06 * dsin(current_time / 4 + _i * 40), 0, 0, current_time / 6, 1, 1, 1)));
}
