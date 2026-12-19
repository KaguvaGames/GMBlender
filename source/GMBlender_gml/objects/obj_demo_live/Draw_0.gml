blender_clear();
if (look == 0 && !blender_view_apply(demo_aspect())) cam.apply();
if (look == 1 && !blender_camera_apply(undefined, demo_aspect())) cam.apply();
if (look == 2) cam.apply();
blender_draw();
