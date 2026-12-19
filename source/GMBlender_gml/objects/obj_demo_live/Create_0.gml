/// Shows what Blender shows. Click something: it is selected in Blender too.
blender_start({ host: global.demo_host, code: global.demo_code });
cam = new DemoCamera();
look = 0;               // 0: Blender's 3D view, 1: the scene's camera, 2: turn it here
picked = undefined;
clip = -1;
framed = false;
