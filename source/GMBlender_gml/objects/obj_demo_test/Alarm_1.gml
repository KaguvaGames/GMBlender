var _out = [loaded];
if (loaded[0]) for (var _i = 0; _i < array_length(file_ask.q); _i++) array_push(_out, demo_test_answer(file_ask.q[_i]));
blender_scene_clear();
array_push(_out, demo_test_answer(["leaks"]));
file_answers = { id: file_ask.id, a: _out };
file_ask = undefined;
blender_start(options);
