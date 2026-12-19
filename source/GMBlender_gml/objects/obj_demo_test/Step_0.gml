frames++;
if (blender_is_live()) quiet = current_time;
else if (current_time - quiet > 8000)
{
    quiet = current_time;
    var _l = __blender().link;
    if (_l != undefined) show_debug_message("GMBlender test: waiting " + json_stringify({ status: blender_status(), received: _l.received, confirmed: _l.confirmed, queue: array_length(_l.queue) - _l.queue_head, count: _l.data_count, number: _l.data_number, connected: _l.connected, welcomed: _l.welcomed,
        first: _l.queue_head < array_length(_l.queue) ? string_copy(json_stringify(_l.queue[_l.queue_head].m), 1, 600) : "" }));
}
slow = max(slow, delta_time / 1000);
// answers about the files wait until the link is back
if (file_answers != undefined)
{
    if (blender_is_live()) { blender_send("answer", file_answers); file_answers = undefined; }
    exit;
}
if (file_ask != undefined || !blender_is_live() || !ready) exit;
ready = false;
var _text = blender_property(undefined, "ask", "");
if (_text == "") exit;
var _ask = json_parse(_text);
if (_ask.id == last) exit;
last = _ask.id;
if (_ask.what == "end") { blender_send("answer", { id: last, a: [] }); alarm[0] = 20; exit; }
if (_ask.what == "file")
{
    file_ask = _ask;
    blender_load(_ask.file, method(self, function(_ok, _message)
    {
        // a few frames later: a browser may still be reading the pictures
        loaded = [_ok, _message];
        alarm[1] = 45;
    }));
    exit;
}
var _out = [];
for (var _i = 0; _i < array_length(_ask.q); _i++) array_push(_out, demo_test_answer(_ask.q[_i]));
blender_send("answer", { id: last, a: _out, changes: changes, frames: frames, slow: slow });
changes = {};
frames = 0;
slow = 0;
