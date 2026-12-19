if (look == 2) cam.step();
if (!framed && blender_is_live())
{
    // without a 3D view (a Blender in the background): start with the scene's camera
    framed = true;
    if (__blender().scene.view == undefined) look = 1;
}
if (blender_status() == BlenderStatus.NeedsCode) room_goto(rm_connect);
