/// Once, for the whole demo: the window, the size of the GUI, the test switches
game_set_speed(60, gamespeed_fps);
if (os_browser != browser_not_a_browser) window_set_position(0, 0);      // a fixed place: no gap under the picture, so no scrollbars
global.demo_host = "127.0.0.1";
global.demo_page = 0;
global.demo_scene = "harbour";     // the saved scene of the little game: "harbour" or "island"
gw = 0;
gh = 0;
global.demo_code = demo_switch("GMBLENDER_CODE");
if (demo_switch("GMBLENDER_HOST") != "") global.demo_host = demo_switch("GMBLENDER_HOST");
if (demo_switch("GMBLENDER_TEST") != "") room_goto(rm_test);

if (demo_switch("GMBLENDER_PLAY") != "") room_goto(rm_game);

// GMBLENDER_SHOTS=1: walks through the pages, saves a picture of each and their frames per second, and ends.
// GMBLENDER_SHOTS=saved: only the saved scene and the little game, which need nothing outside the device
shots = demo_switch("GMBLENDER_SHOTS") == "saved" ? [[rm_saved, 10, "saved", "island"], [rm_game, 10, "game", "island"], [rm_saved, 10, "saved_harbour", "harbour"], [rm_game, 10, "game_harbour", "harbour"]] : (demo_switch("GMBLENDER_SHOTS") != "" ? [[rm_menu, 4, "menu"], [rm_connect, 4, "connect"], [rm_saved, 10, "saved", "island"], [rm_game, 10, "game", "island"], [rm_saved, 10, "saved_harbour", "harbour"], [rm_game, 10, "game_harbour", "harbour"], [rm_live, 20, "live"]] : []);
shot = -1;
shot_at = 0;
shot_from = 0;          // when counting began: a second after the page opened
shot_frames = 0;
shot_worst = 0;
shot_log = "";
shot_tap = "no tap: WRONG";
shot_live = false;
