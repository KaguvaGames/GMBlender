if (film != "") { demo_film_draw(); exit; }
blender_clear();
// not matrix_set: that is upside down on macOS, Linux and phones
if (ready) blender_matrices_apply(matrix_build_lookat(px, py + view[0], pz + view[1], px, py - 0.5, pz + view[2], 0, 0, 1),
                                  matrix_build_projection_perspective_fov(55, demo_aspect(), 0.1, 400));
blender_draw();
if (ready) draw_coins();
