/// The address of the computer with Blender, then the code its panel shows
host = global.demo_host == "127.0.0.1" ? "192.168.1." : global.demo_host;
code = "";
asking = blender_status() == BlenderStatus.NeedsCode;
