/// The same scene from the files "Save for the game" wrote
ready = false;
failed = "";
cam = new DemoCamera();
cam.away = 24;
look = 1;
blender_load("island", function(_ok, _message)
{
    if (!_ok) { failed = _message; return; }
    ready = true;
    blender_play(blender_find("Hero"), "wave");
    blender_play(blender_find("Sails"), "spin");
    blender_play(blender_find("Slime"), "bounce");
});
