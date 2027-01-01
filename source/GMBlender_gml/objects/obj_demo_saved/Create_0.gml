/// The same scene from the files "Save for the game" wrote
ready = false;
failed = "";
cam = new DemoCamera();
cam.away = 24;
look = 1;
load_scene = function()
{
    ready = false;
    blender_load(global.demo_scene, function(_ok, _message)
    {
        if (!_ok) { failed = _message; return; }
        ready = true;
        demo_play_all();
        blender_play(blender_find("Hero"), "wave");
    });
}
load_scene();
