# SPDX-License-Identifier: GPL-3.0-or-later
"""A game's side of the link in plain Python, for tests: keeps what a game would keep."""
import base64
import json
import os
import socket
import struct
import zlib


class Client:
    def __init__(self, port, host="127.0.0.1", origin=None, timeout=5.0):
        self.s = socket.create_connection((host, port), timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        head = "GET / HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\n" \
               "Sec-WebSocket-Version: 13\r\n" % (host, port, key)
        if origin:
            head += "Origin: %s\r\n" % origin
        self.s.sendall((head + "\r\n").encode())
        data = b""
        while b"\r\n\r\n" not in data:
            data += self.s.recv(1)
        assert data.startswith(b"HTTP/1.1 101"), data
        self.items, self.blobs, self.moves, self.other = {}, {}, {}, []
        self.text = b""
        self.got = 0
        self.blob_bytes = 0
        self.synced = -1
        self.ack = True
        self.owner, self.channels, self.count = self, [], 0

    def open_channels(self, n, session):
        for _ in range(n):
            c = Client(self.s.getpeername()[1], self.s.getpeername()[0])
            c.send({"t": "data", "session": session})
            a, b = c._read(2)
            assert json.loads(c._read(b & 127))["t"] == "channel"
            c.owner, c.blobs = self, self.blobs
            self.channels.append(c)

    def send(self, value):
        body = json.dumps(value).encode()
        mask = os.urandom(4)
        n = len(body)
        head = struct.pack(">BB", 0x81, 128 | n) if n < 126 else struct.pack(">BBH", 0x81, 254, n)
        self.s.sendall(head + mask + bytes(c ^ mask[i & 3] for i, c in enumerate(body)))

    def hello(self, **more):
        self.send(dict({"t": "hello", "protocol": 1, "game": "test", "platform": "python"}, **more))
        return self.next()

    def _read(self, n):
        out = b""
        while len(out) < n:
            part = self.s.recv(n - len(out))
            if not part:
                raise ConnectionError("closed")
            out += part
        return out

    def next(self):
        """Reads one message, applies it and returns its JSON (None for binary or unfinished ones)."""
        a, b = self._read(2)
        n = b & 127
        if n == 126:
            n = struct.unpack(">H", self._read(2))[0]
        elif n == 127:
            n = struct.unpack(">Q", self._read(8))[0]
        body = self._read(n)
        if a & 15 == 8:
            raise ConnectionError("closed")
        self.owner.got += n
        self.owner.longest = max(getattr(self.owner, "longest", 0), n)
        if self.owner.ack:
            self.owner.send({"t": "ack", "n": self.owner.got})
        kind, flags, count = struct.unpack_from("<BBH", body)
        # every message says how long it is
        assert n == {1: 4 + count, 2: 32 + (struct.unpack_from("<I", body, 24)[0] if kind == 2 else 0), 3: 4 + count * 52, 4: 12 + count * 48,
                     5: 8 + count * 4, 6: 64}[kind], (kind, n)
        if kind == 1:
            self.text += body[4:]
            if flags & 1:
                return None
            m = json.loads(self.text.decode("utf-8"))
            self.text = b""
            if m["t"] == "items":
                for i in m["a"]:
                    for c, want in zip(self.channels, i["v"].get("need", ())):
                        while c.count < want:
                            c.next()
                    self.items[i["k"]] = i["v"]
            elif m["t"] == "gone":
                for k in m["a"]:
                    self.items.pop(k, None)
            elif m["t"] == "synced":
                self.synced = m["rev"]
            return m
        if kind == 2:
            self.count += 1
            bid, _version, total, off, size = struct.unpack_from("<IIIII", body, 4)
            if len(self.blobs.get(bid, b"")) != total or bid not in self.blobs:
                self.blobs[bid] = bytearray(total)
            data = body[32:]
            self.blob_bytes += len(data)
            if flags & 1:
                data = zlib.decompress(data)
            assert len(data) == size
            self.blobs[bid][off:off + size] = data
        elif kind == 3:
            for i in range(count):
                uid, = struct.unpack_from("<I", body, 4 + i * 52)
                self.moves[uid] = struct.unpack_from("<12f", body, 8 + i * 52)
        elif kind == 4:              # put together again: kind, flags, bones, object, then every bone
            self.bones = (b"" if struct.unpack_from("<H", body, 8)[0] == 0 else self.bones) + body[12:]
            if not flags & 1:
                assert len(self.bones) == struct.unpack_from("<H", body, 10)[0] * 48
                self.other.append(body[:8] + self.bones)
        else:
            self.other.append(body)
        return None

    def sync(self, rev=None):
        """Reads until the game has everything (up to a revision)."""
        while True:
            m = self.next()
            if m and m["t"] == "synced" and (rev is None or m["rev"] >= rev):
                return
