// GMBlender: the live link to Blender, and the functions a game uses. Pure GML, no native library.
// Start with blender_start() (Create), blender_draw() (Draw) and nothing else: the object obj_gmblender does the rest.
// docs/API.md lists every function; docs/PROTOCOL.md describes what travels between Blender and the game.

#macro GMBLENDER_VERSION "1.0.0"
#macro GMBLENDER_PORT 47800
#macro __GMB_PROTOCOL 1

/// How the link is doing: blender_status()
enum BlenderStatus
{
    Off,          // blender_start wasn't called, or blender_stop was
    Connecting,   // looking for Blender; it tries again by itself until it finds it
    NeedsCode,    // Blender asks for the pairing code it shows: give it with blender_code()
    Loading,      // connected, the scene is arriving
    Live,         // the game has everything Blender has
}

/// @func blender_start([options])
/// @desc Looks for Blender and keeps the scene up to date from then on. It keeps trying, also after Blender was closed.
/// @param {Struct} [options] All optional:
///   host       "127.0.0.1", this computer. For a phone: the address that Blender's panel shows
///   port       47800
///   code       the pairing code, if you already know it
///   game       the name Blender's panel shows (default: game_display_name)
///   on_status  function(status): the link's BlenderStatus changed
///   on_change  function(kind, name): something of the scene changed. kind is "object", "mesh", "material", "image",
///              "light", "camera", "scene", "clip", "gone" or "synced" (everything that was changed has arrived)
///   budget     milliseconds per frame for building meshes and pictures (default 6)
function blender_start(_options = {})
{
    blender_stop();
    var _b = __blender();
    _b.options = _options;
    _b.host = __blender_option(_options, "host", "127.0.0.1");
    _b.port = __blender_option(_options, "port", GMBLENDER_PORT);
    _b.code = string(__blender_option(_options, "code", ""));
    _b.game_name = string(__blender_option(_options, "game", game_display_name));
    _b.on_status = __blender_option(_options, "on_status", undefined);
    _b.on_change = __blender_option(_options, "on_change", undefined);
    _b.budget = __blender_option(_options, "budget", 6);
    blender_scene_clear();
    _b.link = new __BlenderLink(_b);
    if (!instance_exists(obj_gmblender)) instance_create_depth(0, 0, 0, obj_gmblender);
    _b.link.open();
}

/// @func blender_stop()
/// @desc Closes the link. The scene stays as it is: blender_scene_clear() empties it.
function blender_stop()
{
    var _b = __blender();
    if (_b.link != undefined) _b.link.close(true);
    _b.link = undefined;
    _b.loading = undefined;
    __blender_status_set(BlenderStatus.Off);
}

/// @func blender_status()
/// @returns {Real} a BlenderStatus
function blender_status()
{
    return __blender().status;
}

/// @func blender_is_live()
/// @desc true while the game has everything Blender has.
function blender_is_live()
{
    return __blender().status == BlenderStatus.Live;
}

/// @func blender_status_text()
/// @desc The status in words, for a small label on the screen.
function blender_status_text()
{
    var _b = __blender();
    switch (_b.status)
    {
        case BlenderStatus.Connecting: return "Looking for Blender at " + _b.host + ":" + string(_b.port) + (_b.problem == "" ? "" : " (" + _b.problem + ")");
        case BlenderStatus.NeedsCode: return _b.problem == "" ? "Blender asks for its pairing code" : _b.problem;
        case BlenderStatus.Loading: return "Connected to Blender " + _b.blender_version + ", loading";
        case BlenderStatus.Live: return "Live: Blender " + _b.blender_version;
    }
    return "The link to Blender is off";
}

/// @func blender_code(code)
/// @desc Gives the pairing code that Blender's panel shows. Needed once per device; Blender remembers it afterwards.
function blender_code(_code)
{
    var _b = __blender();
    _b.code = string(_code);
    if (_b.link != undefined) _b.link.retry(0);
}

/// @func blender_select(object, [add])
/// @desc Selects an object in Blender (undefined: selects nothing).
/// @param {Struct.BlenderObject|Undefined} object
/// @param {Bool} [add] keep what is already selected
function blender_select(_object, _add = false)
{
    var _l = __blender().link;
    if (_l != undefined) _l.send({ t: "select", ids: is_struct(_object) ? [_object.uid] : [], add: _add });
}

/// @func blender_send(name, value)
/// @desc Sends something to the Python scripts in Blender that listen: gmblender_link.session.listeners.append(function).
///       For tools of your own: a level editor in the game, a test that answers...
/// @param {String} name
/// @param {Any} value anything JSON can hold, up to 1 MB
function blender_send(_name, _value)
{
    var _l = __blender().link;
    if (_l != undefined) _l.send({ t: "send", name: _name, value: _value });
}

/// @func blender_stats()
/// @desc Numbers about the link, for a debug overlay: received (bytes), rate (bytes in the last second), messages,
///       pieces (messages that came in several parts and were put together), waiting (messages not used yet), meshes (meshes built), build_ms and take_ms (the longest time lately that one
///       frame spent on building meshes and pictures, and on reading what arrived).
function blender_stats()
{
    return __blender().stats;
}

// --------------------------------------------------------------------------------------------------------------------
// Internal
// --------------------------------------------------------------------------------------------------------------------

/// @ignore Everything the link keeps
function __blender()
{
    static _b = undefined;
    if (_b == undefined)
    {
        _b = {
            link: undefined, options: {}, host: "127.0.0.1", port: GMBLENDER_PORT, code: "", game_name: "", on_status: undefined,
            on_change: undefined, budget: 6, loading: undefined, status: BlenderStatus.Off, problem: "", blender_version: "", scene: undefined,
            stats: { received: 0, rate: 0, messages: 0, pieces: 0, waiting: 0, meshes: 0, build_ms: 0, take_ms: 0 },
        };
        _b.scene = new BlenderScene();
    }
    return _b;
}

/// @ignore
function __blender_option(_struct, _name, _default)
{
    var _v = _struct[$ _name];
    return _v == undefined ? _default : _v;
}

/// @ignore
function __blender_status_set(_status)
{
    var _b = __blender();
    if (_b.status == _status) return;
    _b.status = _status;
    if (_b.on_status != undefined) _b.on_status(_status);
}

/// @ignore
function __blender_in_browser()
{
    return os_browser != browser_not_a_browser;
}

/// @ignore One connection to Blender: a main channel for everything that has an order, and data channels for the pieces
/// of meshes, pictures and clips. GameMaker's runner reads about 32 KB per frame and socket, and far less when a message
/// is longer than 4 KB: 16 data channels with small messages give about 30 MB per second. A browser has no such limit.
function __BlenderLink(_owner) constructor
{
    owner = _owner;
    sock = -1;
    connected = false;
    welcomed = false;
    data_socks = [];
    data_count = [];            // pieces received on each data channel
    channels = __blender_in_browser() ? 2 : 16;
    blocks = __blender_in_browser() ? 8 : 1;
    queue = [];                 // messages waiting for their turn: { m, at }
    queue_head = 0;
    received = 0;               // bytes
    confirmed = 0;
    again_at = 0;               // current_time of the next try
    heard_at = 0;
    text = buffer_create(65536, buffer_grow, 1);
    text_size = 0;
    rate_at = 0;
    rate_from = 0;
    session = "";
    data_number = [];
    parts = ds_map_create();    // socket -> { b, n }: the beginning of a message whose rest hasn't come yet
    taking = 0;                 // microseconds this frame spent on messages

    static open = function()
    {
        close(false);
        __blender_status_set(BlenderStatus.Connecting);
        sock = network_create_socket(network_socket_ws);
        if (sock < 0) { owner.problem = "no socket"; retry(3000); return; }
        heard_at = current_time;
        network_connect_raw_async(sock, owner.host, owner.port);
    }

    /// Tries again after some milliseconds
    static retry = function(_ms)
    {
        close(false);
        again_at = current_time + _ms;
    }

    static close = function(_for_good)
    {
        var _k = ds_map_find_first(parts);
        repeat (ds_map_size(parts)) { buffer_delete(parts[? _k].b); _k = ds_map_find_next(parts, _k); }
        ds_map_clear(parts);
        if (sock >= 0)
        {
            if (connected && welcomed) send({ t: "bye" });
            network_destroy(sock);
        }
        for (var _i = 0; _i < array_length(data_socks); _i++) if (data_socks[_i] >= 0) network_destroy(data_socks[_i]);
        sock = -1;
        connected = false;
        welcomed = false;
        data_socks = [];
        data_count = [];
        queue = [];
        queue_head = 0;
        received = 0;
        confirmed = 0;
        text_size = 0;
        if (_for_good) { buffer_delete(text); ds_map_destroy(parts); }
    }

    static send = function(_struct, _socket = sock)
    {
        if (_socket < 0) return;
        var _buf = buffer_create(256, buffer_grow, 1);
        buffer_write(_buf, buffer_text, json_stringify(_struct));
        network_send_raw(_socket, _buf, buffer_tell(_buf), network_send_text);
        buffer_delete(_buf);
    }

    /// The Async Networking event
    static event = function()
    {
        var _start = get_timer();
        take();
        taking += get_timer() - _start;
    }

    static take = function()
    {
        var _id = async_load[? "id"], _type = async_load[? "type"];
        if (_type == network_type_data)
        {
            if (_id == sock) arrived(_id, -1, async_load[? "buffer"], async_load[? "size"]);
            else
            {
                for (var _i = 0; _i < array_length(data_socks); _i++)
                {
                    if (data_socks[_i] == _id) { arrived(_id, _i, async_load[? "buffer"], async_load[? "size"]); break; }
                }
            }
            return;
        }
        if (_type == network_type_non_blocking_connect)
        {
            var _ok = async_load[? "succeeded"];
            if (_id == sock)
            {
                if (!_ok) { retry(1500); return; }
                connected = true;
                heard_at = current_time;
                send({ t: "hello", protocol: __GMB_PROTOCOL, game: owner.game_name, platform: __blender_platform(), code: owner.code,
                       token: __blender_token_load(owner.host), channels: channels, blocks: blocks, deflate: !is_this_computer() });
                return;
            }
            for (var _i = 0; _i < array_length(data_socks); _i++)
            {
                if (data_socks[_i] == _id)
                {
                    if (_ok) send({ t: "data", session: session }, _id);
                    break;
                }
            }
            return;
        }
        if (_type == network_type_disconnect && _id == sock) lost();
    }

    static is_this_computer = function()
    {
        return owner.host == "127.0.0.1" || owner.host == "localhost";
    }

    static lost = function()
    {
        if (owner.status == BlenderStatus.NeedsCode) { close(false); again_at = infinity; return; }
        __blender_status_set(BlenderStatus.Connecting);
        retry(1000);
    }

    /// How long the message is that starts here (_size: how much of it is there), 0 when it is none of Blender's
    static length_of = function(_buf, _size)
    {
        if (_size < 4) return 4;
        var _n = buffer_peek(_buf, 2, buffer_u16);
        switch (buffer_peek(_buf, 0, buffer_u8))
        {
            case 1: return 4 + _n;
            case 2: return _size < 32 ? 32 : 32 + real(buffer_peek(_buf, 24, buffer_u32));
            case 3: return 4 + _n * 52;
            case 4: return 12 + _n * 48;
            case 5: return 8 + _n * 4;
            case 6: return 64;
        }
        return 0;
    }

    /// What came on a socket: one whole message. If one ever came in parts, or two at once (never seen), this sorts them out
    static arrived = function(_socket, _channel, _buf, _size)
    {
        if (_channel >= 0 && data_number[_channel] < 0) { data_message(_channel, _buf, _size); return; }
        var _part = parts[? _socket];
        if (_part == undefined)
        {
            if (length_of(_buf, _size) == _size) { one_message(_channel, _buf, _size); return; }
            _part = { b: buffer_create(8192, buffer_grow, 1), n: 0 };
            parts[? _socket] = _part;
            owner.stats.pieces++;
        }
        var _b = _part.b, _from = 0, _all = _part.n + _size, _limit = _all;
        if (_all > buffer_get_size(_b)) buffer_resize(_b, _all * 2);
        __blender_buffer_copy(_buf, 0, _size, _b, _part.n);
        while (_limit-- > 0)
        {
            var _len = length_of(_b, _all);
            if (_len == 0) { show_debug_message("GMBlender: a message that can't be read"); lost(); return; }
            if (_len > _all) break;
            var _whole = buffer_create(_len, buffer_fixed, 1);
            __blender_buffer_copy(_b, 0, _len, _whole, 0);
            _all -= _len;
            if (_all > 0)               // what follows moves to the front
            {
                var _rest = buffer_create(max(8192, _all), buffer_grow, 1);
                __blender_buffer_copy(_b, _len, _all, _rest, 0);
                buffer_delete(_b);
                _b = _rest;
                _part.b = _b;
            }
            _part.n = _all;
            one_message(_channel, _whole, _len);
            buffer_delete(_whole);
            if (!ds_map_exists(parts, _socket)) return;      // the link was closed by what it said
            if (_all == 0)
            {
                buffer_delete(_b);
                ds_map_delete(parts, _socket);
                return;
            }
        }
        _part.n = _all;
    }

    static one_message = function(_channel, _buf, _size)
    {
        if (_channel < 0) main_message(_buf, _size); else data_message(_channel, _buf, _size);
    }

    /// One message of the main channel
    static main_message = function(_buf, _size)
    {
        heard_at = current_time;
        received += _size;
        owner.stats.received += _size;
        owner.stats.messages++;
        switch (buffer_peek(_buf, 0, buffer_u8))
        {
            case 1: // JSON, maybe in several pieces (a piece may end in the middle of a letter: the bytes are put together first)
                if (text_size + _size > buffer_get_size(text)) buffer_resize(text, (text_size + _size) * 2);
                __blender_buffer_copy(_buf, 4, _size - 4, text, text_size);
                text_size += _size - 4;
                if (buffer_peek(_buf, 1, buffer_u8) & 1) return;
                buffer_poke(text, text_size, buffer_u8, 0);
                buffer_seek(text, buffer_seek_start, 0);
                text_size = 0;
                var _m = json_parse(buffer_read(text, buffer_string));
                if (_m.t == "welcome") { welcome(_m); return; }
                if (_m.t == "refused") { refused(_m); return; }
                if (_m.t == "beat") return;
                array_push(queue, { m: _m, at: received });
                break;
            case 2: piece(_buf, _size); break;      // no data channels: everything comes here
            case 3: owner.scene.__moves(_buf); break;
            case 4: owner.scene.__pose(_buf); break;
            case 5: owner.scene.__weights(_buf); break;
            case 6: owner.scene.__view(_buf); break;
        }
    }

    static welcome = function(_m)
    {
        welcomed = true;
        session = _m.session;
        owner.problem = "";
        owner.blender_version = _m.blender;
        if (variable_struct_exists(_m, "token")) __blender_token_save(owner.host, _m.token);
        blender_scene_clear();
        __blender_status_set(BlenderStatus.Loading);
        // the data channels, in the order Blender counts them (each connection says its number)
        data_number = [];
        for (var _i = 0; _i < _m.channels; _i++)
        {
            data_socks[_i] = network_create_socket(network_socket_ws);
            data_number[_i] = -1;
            data_count[_i] = 0;
            network_connect_raw_async(data_socks[_i], owner.host, owner.port);
        }
    }

    static refused = function(_m)
    {
        switch (_m.why)
        {
            case "code": owner.problem = ""; break;
            case "wrong_code": owner.problem = "That isn't the code Blender shows"; break;
            case "wait": owner.problem = "Too many wrong codes: try again in " + string(_m.wait) + " seconds"; break;
            default: owner.problem = "the add-on in Blender has another version"; retry(5000); return;
        }
        __blender_status_set(BlenderStatus.NeedsCode);
        close(false);
        again_at = infinity; // until blender_code()
    }

    /// One piece of a blob
    static data_message = function(_channel, _buf, _size)
    {
        heard_at = current_time;
        if (data_number[_channel] < 0)
        {
            // the first message says which number this channel has
            buffer_seek(_buf, buffer_seek_start, 0);
            data_number[_channel] = json_parse(buffer_read(_buf, buffer_text)).n;
            return;
        }
        received += _size;
        owner.stats.received += _size;
        owner.stats.messages++;
        data_count[data_number[_channel]]++;
        piece(_buf, _size);
    }

    static piece = function(_buf, _size)
    {
        var _blobs = owner.scene.blobs;
        var _id = real(buffer_peek(_buf, 4, buffer_u32)), _version = real(buffer_peek(_buf, 8, buffer_u32)), _total = real(buffer_peek(_buf, 12, buffer_u32));
        var _at = real(buffer_peek(_buf, 16, buffer_u32)), _bytes = real(buffer_peek(_buf, 20, buffer_u32));
        var _blob = _blobs[? _id];
        if (_blob == undefined || _blob.size != _total)
        {
            if (_blob != undefined)
            {
                if (_version < _blob.v) return; // a late piece of an older, differently sized version
                buffer_delete(_blob.b);
            }
            _blob = { b: buffer_create(max(_total, 1), buffer_fixed, 1), size: _total, v: _version };
            _blobs[? _id] = _blob;
        }
        _blob.v = max(_blob.v, _version);
        if (buffer_peek(_buf, 1, buffer_u8) & 1)
        {
            var _packed = buffer_create(_size - 32, buffer_fixed, 1);
            __blender_buffer_copy(_buf, 32, _size - 32, _packed, 0);
            var _plain = buffer_decompress(_packed);
            buffer_delete(_packed);
            if (buffer_exists(_plain))
            {
                __blender_buffer_copy(_plain, 0, _bytes, _blob.b, _at);
                buffer_delete(_plain);
            }
        }
        else __blender_buffer_copy(_buf, 32, _bytes, _blob.b, _at);
    }

    /// true when every piece this item needs has arrived
    static complete = function(_v)
    {
        var _need = _v[$ "need"];
        if (_need == undefined) return true;
        for (var _i = 0; _i < array_length(_need); _i++) if (data_count[_i] < _need[_i]) return false;
        return true;
    }

    /// Once per frame
    static update = function()
    {
        owner.stats.take_ms = max(owner.stats.take_ms * 0.99, taking / 1000);
        taking = 0;
        if (sock < 0)
        {
            if (current_time >= again_at) open();
            return;
        }
        // Blender says something every 2 seconds
        if (current_time - heard_at > (welcomed ? 12000 : 5000)) { lost(); return; }
        if (!welcomed) return;
        if (current_time - rate_at >= 1000)
        {
            owner.stats.rate = (owner.stats.received - rate_from) * 1000 / max(1, current_time - rate_at);
            rate_at = current_time;
            rate_from = owner.stats.received;
        }
        var _start = get_timer(), _limit = owner.budget * 1000;
        while (queue_head < array_length(queue))
        {
            var _q = queue[queue_head];
            if (!use(_q.m, _start + _limit)) break;
            queue_head++;
            if (get_timer() - _start > _limit) break;
        }
        owner.stats.build_ms = max(owner.stats.build_ms * 0.99, (get_timer() - _start) / 1000);
        var _done = received;
        if (queue_head >= array_length(queue)) { queue = []; queue_head = 0; }
        else _done = queue[queue_head].at;
        owner.stats.waiting = array_length(queue) - queue_head;
        if (queue_head > 200) { array_delete(queue, 0, queue_head); queue_head = 0; }
        // what is confirmed may be followed by more. A message that waits for its pieces doesn't hold them back: they are
        // on their way already
        if (_done > confirmed) { confirmed = _done; send({ t: "ack", n: confirmed }); }
    }

    /// Applies one message. Returns false when it has to wait for its data, or needs more than this frame's time.
    static use = function(_m, _until)
    {
        var _scene = owner.scene;
        switch (_m.t)
        {
            case "items":
                for (var _i = 0; _i < array_length(_m.a); _i++) if (!complete(_m.a[_i].v)) return false;
                if (string_copy(_m.a[0].k, 1, 5) == "mesh:" && !_scene.prepare(_m.a[0].v, _until)) return false;
                for (var _i = 0; _i < array_length(_m.a); _i++) _scene.__item(_m.a[_i].k, _m.a[_i].v);
                break;
            case "gone":
                for (var _i = 0; _i < array_length(_m.a); _i++) _scene.__gone(_m.a[_i]);
                break;
            case "synced":
                _scene.revision = _m.rev;
                __blender_status_set(BlenderStatus.Live);
                __blender_changed("synced", "");
                break;
        }
        return true;
    }
}

/// @ignore
function __blender_changed(_kind, _name)
{
    var _f = __blender().on_change;
    if (_f != undefined) _f(_kind, _name);
}

/// @ignore Copies bytes. In a browser GameMaker's buffer_copy ignores its size and runs to the end of the source.
function __blender_buffer_copy(_from, _from_at, _size, _to, _to_at)
{
    if (_size <= 0) return;
    if (__blender_in_browser() && buffer_get_size(_from) == _from_at + _size)
    {
        // and it counts from the source's start: it writes _from_at bytes too many. What was there is put back
        var _end = _to_at + _size, _n = min(_from_at, buffer_get_size(_to) - _end), _kept = array_create(max(0, _n), 0);
        for (var _k = 0; _k < _n; _k++) _kept[_k] = buffer_peek(_to, _end + _k, buffer_u8);
        buffer_copy(_from, _from_at, _size, _to, _to_at);
        for (var _k = 0; _k < _n; _k++) buffer_poke(_to, _end + _k, buffer_u8, _kept[_k]);
        return;
    }
    if (__blender_in_browser())
    {
        var _i = 0;
        for (; _i + 4 <= _size; _i += 4) buffer_poke(_to, _to_at + _i, buffer_u32, buffer_peek(_from, _from_at + _i, buffer_u32));
        for (; _i < _size; _i++) buffer_poke(_to, _to_at + _i, buffer_u8, buffer_peek(_from, _from_at + _i, buffer_u8));
        return;
    }
    buffer_copy(_from, _from_at, _size, _to, _to_at);
}

/// @ignore
function __blender_platform()
{
    if (__blender_in_browser()) return "HTML5";
    switch (os_type)
    {
        case os_windows: return "Windows";
        case os_macosx: return "macOS";
        case os_linux: return "Linux";
        case os_android: return "Android";
        case os_ios: return "iOS";
        case os_tvos: return "tvOS";
    }
    return "GameMaker";
}

/// @ignore What Blender gave this device after the right code, so that it needn't be asked again
function __blender_token_load(_host)
{
    ini_open("gmblender.ini");
    var _t = ini_read_string("paired", _host, "");
    ini_close();
    return _t;
}

/// @ignore
function __blender_token_save(_host, _token)
{
    ini_open("gmblender.ini");
    ini_write_string("paired", _host, _token);
    ini_close();
}
