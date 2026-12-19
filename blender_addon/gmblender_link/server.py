# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Kaguva Games
"""The link's network side: a small WebSocket server and the store of what every game has and lacks.

Nothing here imports bpy: all of it runs on its own threads, and Blender's main thread only calls Link.put(), Link.drop()
and Link.take_messages(). docs/PROTOCOL.md describes the messages.

How "only what changed" works:
 - The store holds the newest version of every item (an object, a mesh, an image, a pose...), each with a version number.
 - A game's writer thread sends the items whose version that game doesn't have yet. An item that changes ten times while
   the game is busy is sent once, with the newest values.
 - Big data (vertices, pixels, animation frames) are "blobs". A game that has the blob's previous contents gets only the
   4 KB blocks that differ.
 - Flow control: the game confirms the bytes it has dealt with, and at most WINDOW bytes may be on their way.

Why several connections per game: GameMaker's own runner reads about 32 KB per frame from each WebSocket (2 MB/s at
60 fps), and far less when a message is longer than 4 KB. A game therefore opens one main channel, for everything that
has an order, and up to 16 data channels, for the pieces of the blobs. Each block of a blob always uses the same data
channel, so an old version of it can never arrive after a newer one.
"""
import base64
import collections
import hashlib
import hmac
import json
import secrets
import socket
import struct
import threading
import time
import zlib

import numpy as np

PROTOCOL = 1
BLOCK = 4064             # blobs are compared and sent in blocks of this size (a 4096-byte message with its header)
TEXT_PIECE = 4092        # longer JSON goes in several messages
MOVES = 78               # no message is longer than 4096 bytes: GameMaker's runner reads longer ones slowly. Every message
POSE_BONES = 84          # says its length, in case a runner hands one over in parts (never seen)
WINDOW = 3 << 20         # bytes on their way to one game
MAX_CHANNELS = 16
LIVE = ("move", "pose", "weights")   # only the newest values matter: one round at a time is on its way
MAX_INCOMING = 65536     # before a game has been let in
MAX_MESSAGE = 1 << 20    # afterwards
MAX_GAMES = 8
MAX_WAITING = 32         # connections that haven't said hello yet
BEAT = 2.0               # seconds between "still here" messages
SILENCE = 20.0           # a game that says nothing for this long is gone
WRONG_CODES = 5          # wrong codes from one address before it has to wait
LOCK_SECONDS = 60.0

K_JSON, K_BLOB, K_MOVES, K_POSE, K_WEIGHTS, K_VIEW = 1, 2, 3, 4, 5, 6

# items are sent in this order; within a group the small ones go first
ORDER = {"scene": 0, "look": 0, "object": 1, "light": 2, "camera": 2, "rig": 2, "copies": 3, "material": 3, "move": 4, "pose": 5, "weights": 5,
         "mesh": 6, "image": 7, "clip": 8}


def is_loopback(address):
    return address.startswith("127.") or address in ("::1", "::ffff:127.0.0.1")


def is_local_origin(origin):
    """A page served by this computer (GameMaker's own HTML5 test server), or a program that sends no Origin.
    Any web page open in a browser can try ws://127.0.0.1, so the others need the pairing code."""
    if not origin or origin == "null":
        return not origin
    host = origin.split("://", 1)[-1].split("/", 1)[0].lower()
    host = host[:host.rfind(":")] if ":" in host and not host.endswith("]") else host
    return host in ("localhost", "127.0.0.1", "[::1]")


class Blob:
    """Immutable bytes of one version of one blob, plus the blocks that differ from the version before."""
    __slots__ = ("data", "version", "changed", "before")

    def __init__(self, data, version, old):
        self.data = data
        self.version = version
        self.changed = None
        self.before = 0
        if old is not None and len(old.data) == len(data):
            a = np.frombuffer(old.data, np.uint8)
            b = np.frombuffer(data, np.uint8)
            n = len(data)
            full = n // BLOCK
            diff = np.zeros((n + BLOCK - 1) // BLOCK, bool)
            if full:
                # compared as 64-bit numbers: 8 times fewer steps
                diff[:full] = (a[:full * BLOCK].view(np.uint64) != b[:full * BLOCK].view(np.uint64)) \
                    .reshape(full, -1).any(axis=1)
            if n > full * BLOCK:
                diff[full] = not np.array_equal(a[full * BLOCK:], b[full * BLOCK:])
            self.changed = np.flatnonzero(diff).tolist()
            self.before = old.version


class Item:
    __slots__ = ("key", "kind", "version", "value", "blobs", "size")


class Game:
    """One connected game."""

    def __init__(self, link, sock, address):
        self.link = link
        self.sock = sock
        self.address = address
        self.origin = ""
        self.name = "Game"
        self.platform = ""
        self.ready = False
        self.closed = False
        self.deflate = False
        self.session = ""        # what a data channel has to say to belong to this game
        self.channels = []       # sockets of the data channels
        self.pieces = []         # pieces sent on each of them
        self.piece_blocks = 1    # blocks in one message
        self.has = {}            # item key -> version
        self.blobs = {}          # blob id -> version
        self.sent = 0
        self.confirmed = 0
        self.last_heard = time.monotonic()
        self.synced = -1
        self.live_mark = 0       # the game has to confirm this many bytes before it gets the next moves and poses
        self.out_lock = threading.Lock()
        self.extra = collections.deque()   # short messages that aren't items

    # -- WebSocket ----------------------------------------------------------------------------------------------------
    def _read(self, n):
        parts = []
        while n:
            part = self.sock.recv(min(n, 65536))
            if not part:
                raise ConnectionError("closed")
            parts.append(part)
            n -= len(part)
        return b"".join(parts)

    def handshake(self):
        data = b""
        while b"\r\n\r\n" not in data:
            part = self.sock.recv(4096)
            if not part or len(data) > 16384:
                raise ConnectionError("no handshake")
            data += part
        lines = data.split(b"\r\n\r\n", 1)[0].decode("latin-1").split("\r\n")
        head = {}
        for line in lines[1:]:
            k, _, v = line.partition(":")
            head[k.strip().lower()] = v.strip()
        key = head.get("sec-websocket-key")
        if not lines[0].startswith("GET ") or not key or "websocket" not in head.get("upgrade", "").lower():
            self.sock.sendall(b"HTTP/1.1 426 Upgrade Required\r\nUpgrade: websocket\r\nConnection: close\r\n"
                              b"Content-Length: 37\r\nContent-Type: text/plain\r\n\r\nGMBlender Link: connect from a game.\n")
            raise ConnectionError("not a WebSocket")
        self.origin = head.get("origin", "")
        accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        answer = "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + accept
        wanted = head.get("sec-websocket-protocol")
        if wanted:
            answer += "\r\nSec-WebSocket-Protocol: " + wanted.split(",")[0].strip()
        self.sock.sendall((answer + "\r\n\r\n").encode("latin-1"))

    def read_message(self):
        data = b""
        while True:
            a, b = self._read(2)
            op, n = a & 15, b & 127
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            if n + len(data) > (MAX_MESSAGE if self.ready else MAX_INCOMING):
                raise ConnectionError("message too long")
            mask = self._read(4) if b & 128 else b"\0\0\0\0"
            body = self._read(n) if n else b""
            if n:
                m = np.frombuffer((mask * (n // 4 + 1))[:n], np.uint8)
                body = (np.frombuffer(body, np.uint8) ^ m).tobytes()
            if op == 8:
                raise ConnectionError("closed")
            if op == 9:
                self._frame(body, 10)
                continue
            if op == 10:
                continue
            data += body
            if a & 128:
                return data

    def _frame(self, body, op=2, sock=None):
        n = len(body)
        if n < 126:
            head = struct.pack(">BB", 128 | op, n)
        elif n < 65536:
            head = struct.pack(">BBH", 128 | op, 126, n)
        else:
            head = struct.pack(">BBQ", 128 | op, 127, n)
        if sock is not None:
            sock.sendall(head + body)       # only the writer thread uses the data channels
            return
        with self.out_lock:
            self.sock.sendall(head + body)

    def send(self, body, channel=-1):
        self.sent += len(body)
        self.link.bytes_sent += len(body)
        if channel < 0 or not self.channels:
            self._frame(body)
        else:
            self.pieces[channel] += 1
            self._frame(body, 2, self.channels[channel])

    def send_json(self, value):
        text = json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
        for i in range(0, len(text), TEXT_PIECE):
            more = 1 if i + TEXT_PIECE < len(text) else 0
            piece = text[i:i + TEXT_PIECE]
            self.send(struct.pack("<BBH", K_JSON, more, len(piece)) + piece)

    def close(self):
        if not self.closed:
            self.closed = True
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self.sock.close()
            for c in self.channels:
                c.close()
            with self.link.changed:
                self.link.changed.notify_all()


class Link:
    """The server. Thread-safe."""

    def __init__(self, port, everywhere=False, code="", tokens=None, info=None, save_token=None):
        self.port = port
        self.everywhere = everywhere
        self.code = code
        self.tokens = set(tokens or ())       # sha256 of the tokens of devices paired before
        self.save_token = save_token
        self.info = info or {}
        self.items = {}
        self.blob_data = {}                   # blob id -> Blob
        self.revision = 0                     # grows with every change
        self.changed = threading.Condition(threading.RLock())
        self.games = []
        self.inbox = collections.deque()
        self.wrong = {}                       # address -> [count, locked until]
        self.bytes_sent = 0
        self.log = collections.deque(maxlen=50)
        self._next_blob = 1
        self._blob_ids = {}                   # (item key, slot) -> blob id
        self.open = False
        self._listener = None

    # -- life ---------------------------------------------------------------------------------------------------------
    def start(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0" if self.everywhere else "127.0.0.1", self.port))
            s.listen(16)
        except OSError:
            s.close()
            raise
        self.port = s.getsockname()[1]
        self._listener = s
        self.open = True
        threading.Thread(target=self._accept, name="gmblender-accept", daemon=True).start()

    def stop(self):
        self.open = False
        if self._listener:
            # close() alone leaves accept() waiting on some systems
            try:
                self._listener.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self._listener.close()
        for g in list(self.games):
            g.close()
        with self.changed:
            self.changed.notify_all()

    def _accept(self):
        listener = self._listener
        while self.open:
            try:
                sock, address = listener.accept()
            except OSError:
                return
            ready = sum(1 for g in self.games if g.ready)
            if ready >= MAX_GAMES or len(self.games) - ready >= MAX_WAITING:
                sock.close()
                continue
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.settimeout(SILENCE)
            game = Game(self, sock, address[0])
            self.games.append(game)
            threading.Thread(target=self._reader, args=(game,), name="gmblender-read", daemon=True).start()

    # -- from a game --------------------------------------------------------------------------------------------------
    def _refuse(self, game, why, wait=0):
        self.log.append("%s: refused (%s)" % (game.address, why))
        game.send_json({"t": "refused", "why": why, "wait": wait})
        time.sleep(0.2)
        raise ConnectionError(why)

    def _data_channel(self, game, hello):
        """Gives this connection to the game whose session it names. Returns True when it did."""
        key = str(hello.get("session", ""))
        owner = next((g for g in self.games if g.session and hmac.compare_digest(g.session, key)), None)
        if owner is None:
            raise ConnectionError("unknown session")
        game.sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1 << 19)
        with self.changed:
            if owner.closed or len(owner.channels) >= MAX_CHANNELS:
                raise ConnectionError("too many channels")
            number = len(owner.channels)
            game._frame(json.dumps({"t": "channel", "n": number}).encode())
            owner.channels.append(game.sock)
            owner.pieces.append(0)
            self.changed.notify_all()

    def _greet(self, game, hello):
        if hello.get("t") != "hello":
            raise ConnectionError("no hello")
        if hello.get("protocol") != PROTOCOL:
            self._refuse(game, "protocol")
        game.name = str(hello.get("game", "Game"))[:60]
        game.platform = str(hello.get("platform", ""))[:40]
        token = ""
        if not (is_loopback(game.address) and is_local_origin(game.origin)):
            count, until = self.wrong.get(game.address, (0, 0.0))
            now = time.monotonic()
            if until > now:
                self._refuse(game, "wait", int(until - now) + 1)
            given = hashlib.sha256(str(hello.get("token", "")).encode()).hexdigest()
            if not any(hmac.compare_digest(given, t) for t in list(self.tokens)):
                code = "".join(c for c in str(hello.get("code", "")) if c.isdigit())
                if not self.code or not hmac.compare_digest(code, self.code):
                    if code:
                        count += 1
                        self.wrong[game.address] = (0, now + LOCK_SECONDS) if count >= WRONG_CODES else (count, 0.0)
                    self._refuse(game, "wrong_code" if code else "code")
                token = secrets.token_hex(16)
                digest = hashlib.sha256(token.encode()).hexdigest()
                self.tokens.add(digest)
                if self.save_token:
                    self.save_token(digest)
            self.wrong.pop(game.address, None)
        game.deflate = bool(hello.get("deflate"))
        game.piece_blocks = max(1, min(8, int(hello.get("blocks", 1))))
        channels = max(0, min(MAX_CHANNELS, int(hello.get("channels", 0))))
        if channels:
            game.session = secrets.token_hex(16)
        answer = {"t": "welcome", "protocol": PROTOCOL, "session": game.session, "channels": channels}
        answer.update(self.info)
        if token:
            answer["token"] = token
        game.send_json(answer)
        game.ready = True
        self.log.append("%s (%s, %s) connected" % (game.name, game.platform, game.address))
        self.inbox.append((game, {"t": "joined"}))
        threading.Thread(target=self._writer, args=(game, channels), name="gmblender-write", daemon=True).start()

    def _reader(self, game):
        try:
            game.handshake()
            hello = json.loads(game.read_message().decode("utf-8"))
            if hello.get("t") == "data":
                self._data_channel(game, hello)
                # the socket now belongs to its game: the game never says anything more on it
                self.games.remove(game)
                return
            self._greet(game, hello)
            while not game.closed:
                message = json.loads(game.read_message().decode("utf-8"))
                game.last_heard = time.monotonic()
                if message.get("t") == "ack":
                    with self.changed:
                        game.confirmed = max(game.confirmed, int(message.get("n", 0)))
                        self.changed.notify_all()
                elif message.get("t") == "bye":
                    break
                elif len(self.inbox) < 1000:
                    self.inbox.append((game, message))
        except (OSError, ValueError, AttributeError, TypeError, ConnectionError):
            pass
        finally:
            if game in self.games:
                game.close()
                self.games.remove(game)
            if game.ready:
                self.log.append("%s left" % game.name)
                self.inbox.append((game, {"t": "left"}))

    def take_messages(self):
        out = []
        while self.inbox:
            out.append(self.inbox.popleft())
        return out

    # -- from Blender -------------------------------------------------------------------------------------------------
    def put(self, kind, key, value, blobs=None):
        """Stores an item. value: a dict (sent as JSON) or bytes (moves, poses, weights). blobs: {slot: bytes}.
        Returns True when something really changed."""
        name = "%s:%s" % (kind, key)
        with self.changed:
            old = self.items.get(name)
            ids = {}
            fresh = []
            if blobs:
                for slot, data in blobs.items():
                    bid = self._blob_ids.get((name, slot))
                    if bid is None:
                        bid = self._blob_ids[(name, slot)] = self._next_blob
                        self._next_blob += 1
                    ids[slot] = bid
                    fresh.append((bid, data))
            before = {bid: self.blob_data.get(bid) for bid, _ in fresh}
        # the comparison of big data happens outside the lock: only one thread puts a given item
        built = []
        for bid, data in fresh:
            blob = Blob(data, 0, before[bid])
            if blob.changed == []:
                continue
            built.append((bid, blob))
        with self.changed:
            if old is not None and not built and old.value == value and old.blobs == ids:
                return False
            self.revision += 1
            for bid, blob in built:
                blob.version = self.revision
                self.blob_data[bid] = blob
            if old is not None:
                for slot, bid in old.blobs.items():
                    if slot not in ids:
                        self.blob_data.pop(bid, None)
                        self._blob_ids.pop((name, slot), None)
            item = Item()
            item.key, item.kind, item.version, item.value, item.blobs = name, kind, self.revision, value, ids
            item.size = sum(len(self.blob_data[b].data) for b in ids.values())
            self.items[name] = item
            self.changed.notify_all()
            return True

    def put_many(self, kind, values):
        """The same for many short items (bytes) at once: {key: bytes}."""
        with self.changed:
            for key, value in values.items():
                name = "%s:%s" % (kind, key)
                item = self.items.get(name)
                if item is not None and item.value == value:
                    continue
                self.revision += 1
                item = Item()
                item.key, item.kind, item.version, item.value, item.blobs, item.size = name, kind, self.revision, value, {}, 0
                self.items[name] = item
            self.changed.notify_all()

    def drop(self, kind, key):
        name = "%s:%s" % (kind, key)
        with self.changed:
            item = self.items.pop(name, None)
            if item is None:
                return
            for slot, bid in item.blobs.items():
                self.blob_data.pop(bid, None)
                self._blob_ids.pop((name, slot), None)
            self.revision += 1
            self.changed.notify_all()

    def clear(self):
        with self.changed:
            self.items.clear()
            self.blob_data.clear()
            self._blob_ids.clear()
            self.revision += 1
            self.changed.notify_all()

    def keys(self, kind):
        with self.changed:
            return [k.split(":", 1)[1] for k, i in self.items.items() if i.kind == kind]

    def tell(self, body):
        """A short message to every game that isn't an item: the 3D view's place. Only the newest one is kept."""
        with self.changed:
            for g in self.games:
                g.extra.clear()
                g.extra.append(body)
            self.changed.notify_all()

    # -- to a game ----------------------------------------------------------------------------------------------------
    def _wait_room(self, game):
        with self.changed:
            while not game.closed and self.open and game.sent - game.confirmed > WINDOW:
                if not self.changed.wait(SILENCE):
                    raise ConnectionError("the game stopped answering")
        if game.closed or not self.open:
            raise ConnectionError("closed")

    def _send_blob(self, game, bid, blob):
        have = game.blobs.get(bid)
        size = len(blob.data)
        if have == blob.version:
            return False
        n = game.piece_blocks
        if have is not None and blob.changed is not None and have == blob.before:
            pieces = sorted(set(b // n for b in blob.changed))
        else:
            pieces = range((size + BLOCK * n - 1) // (BLOCK * n))
        view = memoryview(blob.data)
        for p in pieces:
            self._wait_room(game)
            start = p * BLOCK * n
            part = view[start:start + BLOCK * n]
            packed = zlib.compress(part, 1) if game.deflate else b""
            use = game.deflate and len(packed) < len(part) * 0.9
            body = packed if use else part
            game.send(struct.pack("<BBHIIIIII4x", K_BLOB, 1 if use else 0, 0, bid, blob.version, size, start, len(part), len(body)) + body, p % len(game.channels) if game.channels else -1)
        game.blobs[bid] = blob.version
        return True

    def _next(self, game):
        """What this game lacks: (gone keys, items in order, revision), and whether some have to wait. Short."""
        with self.changed:
            gone = [k for k in game.has if k not in self.items]
            todo = [i for k, i in self.items.items() if game.has.get(k) != i.version]
            rev = self.revision
        held = False
        if game.confirmed < game.live_mark:
            now = [i for i in todo if i.kind not in LIVE]
            held, todo = len(now) < len(todo), now
        todo.sort(key=lambda i: (ORDER.get(i.kind, 9), i.size))
        return gone, todo, rev, held

    def _writer(self, game, channels):
        last_beat = time.monotonic()
        try:
            # a moment for the data channels to connect; what is there by then is used
            with self.changed:
                while len(game.channels) < channels and time.monotonic() - last_beat < 2.0 and not game.closed:
                    self.changed.wait(0.05)
            while not game.closed and self.open:
                with self.changed:
                    while (game.synced == self.revision and not game.extra and not game.closed and self.open
                           and time.monotonic() - last_beat < BEAT):
                        self.changed.wait(BEAT / 2)
                if game.closed or not self.open:
                    break
                if time.monotonic() - last_beat >= BEAT:
                    last_beat = time.monotonic()
                    game.send_json({"t": "beat"})
                self._wait_room(game)
                while game.extra:
                    game.send(game.extra.popleft())
                gone, todo, rev, held = self._next(game)
                if gone:
                    for k in gone:
                        del game.has[k]
                    for i in range(0, len(gone), 500):
                        game.send_json({"t": "gone", "a": gone[i:i + 500]})
                if not todo and held:
                    with self.changed:
                        if game.confirmed < game.live_mark and not game.closed:
                            self.changed.wait(0.05)
                    continue
                if not todo:
                    if game.synced != rev:
                        game.synced = rev
                        with self.changed:
                            alive = set(self.blob_data)
                        game.blobs = {b: v for b, v in game.blobs.items() if b in alive}
                        game.send_json({"t": "synced", "rev": rev})
                    continue
                self._send_some(game, todo)
        except (OSError, ConnectionError, ValueError) as e:
            self.log.append("%s: %s" % (game.name, e))
        finally:
            game.close()

    def _send_some(self, game, todo):
        """Sends the first items of the list, then returns so that the caller looks again at what is newest."""
        first = ORDER.get(todo[0].kind, 9)
        batch, weight, moves = [], 0, []
        for item in todo:
            if ORDER.get(item.kind, 9) != first:
                break
            if item.blobs:
                if batch or moves:
                    break
                with self.changed:
                    blobs = [(s, b, self.blob_data.get(b)) for s, b in item.blobs.items()]
                    if self.items.get(item.key) is not item or any(x[2] is None for x in blobs):
                        return
                dirty = [s for s, b, blob in blobs if self._send_blob(game, b, blob)]
                value = dict(item.value)
                value["blobs"] = item.blobs
                value["dirty"] = dirty
                value["need"] = list(game.pieces)   # pieces each data channel has carried when this item is complete
                game.send_json({"t": "items", "a": [{"k": item.key, "v": value}]})
                game.has[item.key] = item.version
                return
            if item.kind == "move":
                moves.append(item.value)
                if len(moves) == MOVES:
                    self._moves(game, moves)
                    moves = []
            elif item.kind == "pose":
                self._pose(game, item.value)
            elif isinstance(item.value, bytes):
                self._wait_room(game)
                game.send(item.value)
            else:
                batch.append({"k": item.key, "v": item.value})
                weight += 600
            game.has[item.key] = item.version
            if weight > 24000:
                break
        if moves:
            self._moves(game, moves)
        if first in (ORDER["move"], ORDER["pose"]):
            game.live_mark = game.sent
        if batch:
            self._wait_room(game)
            game.send_json({"t": "items", "a": batch})

    def _moves(self, game, moves):
        self._wait_room(game)
        game.send(struct.pack("<BBH", K_MOVES, 0, len(moves)) + b"".join(moves))

    def _pose(self, game, value):
        uid, total = struct.unpack_from("<II", value)
        for first in range(0, max(total, 1), POSE_BONES):
            n = min(POSE_BONES, total - first)
            self._wait_room(game)
            game.send(struct.pack("<BBHIHH", K_POSE, 1 if first + n < total else 0, n, uid, first, total)
                      + value[8 + first * 48:8 + (first + n) * 48])

    # -- state --------------------------------------------------------------------------------------------------------
    def up_to_date(self):
        """True when every connected game has everything and has confirmed it."""
        with self.changed:
            return all(g.synced == self.revision and g.confirmed >= g.sent for g in self.games if g.ready)
