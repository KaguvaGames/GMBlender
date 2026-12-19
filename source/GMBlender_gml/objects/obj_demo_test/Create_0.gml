/// The test run (tests/scenario.py asks the questions)
last = -1;
ready = false;
file_ask = undefined;       // questions about the saved files, asked while the link is closed
file_answers = undefined;
frames = 0;
quiet = current_time;
slow = 0;
options = { host: global.demo_host, game: "GMBlender test" };
if (demo_switch("GMBLENDER_PORT") != "") options.port = real(demo_switch("GMBLENDER_PORT"));
changes = {};
options.on_change = method(self, function(_kind) { if (_kind == "synced") ready = true; changes[$ _kind] = (changes[$ _kind] ?? 0) + 1; });
codes = string_split(demo_switch("GMBLENDER_CODE"), ",", true);      // given one after the other when Blender asks
options.on_status = method(self, function(_s)
{
    show_debug_message("GMBlender test: " + blender_status_text());
    if (_s == BlenderStatus.NeedsCode) alarm[2] = 5;
});
blender_start(options);
