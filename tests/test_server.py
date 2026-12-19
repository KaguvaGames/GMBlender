# SPDX-License-Identifier: GPL-3.0-or-later
"""The network side without Blender or GameMaker:  python tests/test_server.py  (needs numpy)"""
import os
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "blender_addon", "gmblender_link")]
import numpy as np  # noqa: E402
import server  # noqa: E402
from client import Client  # noqa: E402

passed = failed = 0


def check(name, ok, extra=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL", name, extra)


def gone(c):
    try:
        for _ in range(50):
            c.next()
    except (OSError, ConnectionError):
        return True
    return False


saved = []
link = server.Link(0, code="123456", info={"blender": "test"}, save_token=saved.append)
link.start()
link.put("object", 1, {"name": "Ünï\U0001F600", "long": "é" * 50000})
link.put("move", 1, struct.pack("<I12f", 1, *range(12)))
big = np.arange(500000, dtype=np.uint32)
link.put("mesh", 5, {"n": 1}, {"p0": big.tobytes()})

c = Client(link.port)
check("welcome", c.hello()["t"] == "welcome")
c.sync()
check("json", c.items["object:1"]["name"] == "Ünï\U0001F600" and len(c.items["object:1"]["long"]) == 50000)
check("move", c.moves[1] == tuple(float(i) for i in range(12)))
bid = c.items["mesh:5"]["blobs"]["p0"]
check("blob", bytes(c.blobs[bid]) == big.tobytes())

before = c.blob_bytes
big[250000] = 7
check("put says changed", link.put("mesh", 5, {"n": 1}, {"p0": big.tobytes()}))
c.sync(link.revision)
check("patched blob", bytes(c.blobs[bid]) == big.tobytes())
check("only one block", c.blob_bytes - before == server.BLOCK, c.blob_bytes - before)
e = Client(link.port)
w = e.hello(channels=4, blocks=8)
e.open_channels(4, w["session"])
e.sync()
check("data channels", bytes(e.blobs[bid]) == big.tobytes() and all(x.count > 5 for x in e.channels) and e.count == 0)
big[[1, 2000, 499999]] = 9
link.put("mesh", 5, {"n": 1}, {"p0": big.tobytes()})
e.sync(link.revision)
c.sync(link.revision)
check("patched through channels", bytes(e.blobs[bid]) == big.tobytes() and bytes(c.blobs[bid]) == big.tobytes())
x = Client(link.port)
x.send({"t": "data", "session": "0" * 32})
check("unknown session", gone(x))
for x in e.channels:
    x.s.close()
e.s.close()
check("put says same", not link.put("mesh", 5, {"n": 1}, {"p0": big.tobytes()}))
check("dirty list", c.items["mesh:5"]["dirty"] == ["p0"])

# a game that missed a version gets the whole blob, and a change of size too
d = Client(link.port)
d.hello(deflate=True)
d.sync()
check("second game", bytes(d.blobs[bid]) == big.tobytes() and d.blob_bytes < 2000000)
big = big[:1000]
link.put("mesh", 5, {"n": 2}, {"p0": big.tobytes(), "p1": b"abc"})
c.sync(link.revision)
d.sync(link.revision)
for x in (c, d):
    m = x.items["mesh:5"]
    check("smaller", bytes(x.blobs[m["blobs"]["p0"]]) == big.tobytes() and bytes(x.blobs[m["blobs"]["p1"]]) == b"abc" and m["n"] == 2)

# a slow game: many changes, few messages, and never more than the window on its way
c.ack = False
for i in range(2000):
    link.put("move", 2, struct.pack("<I12f", 2, *([i] * 12)))
    big = np.full(600000, i % 250, np.uint32)
    if i % 100 == 0:
        link.put("image", 9, {"i": i}, {"px": big.tobytes()})
time.sleep(1.0)
g = [g for g in link.games if not g.deflate][0]
check("window", g.sent - g.confirmed <= server.WINDOW + 4 * server.BLOCK, g.sent - g.confirmed)
c.ack = True
c.send({"t": "ack", "n": c.got})
start = c.got
c.sync(link.revision)
check("newest only", c.moves[2][0] == 1999.0 and c.items["image:9"]["i"] == 1900)
check("skipped the old ones", c.got - start < 14_000_000, c.got - start)
d.sync(link.revision)

link.drop("mesh", 5)
c.sync(link.revision)
check("gone", "mesh:5" not in c.items)
c.send({"t": "select", "names": ["Cube"]})
c.s.settimeout(0.3)
time.sleep(0.3)
check("message from a game", any(m.get("t") == "select" for _, m in link.take_messages()))
c.send({"t": "bye"})
check("bye", gone(c))
d.s.settimeout(1)
d.s.sendall(b"\x81\xff\x00\x00\x00\x00\xff\xff\xff\xff1234")      # a 4 GB message
check("too long", gone(d))

# who may connect
for origin, ok in (("http://127.0.0.1:51264", True), ("http://localhost", True), ("https://evil.example", False),
                   ("http://127.0.0.1.evil.example", False), ("null", False), ("http://localhost.evil.example:80", False)):
    x = Client(link.port, origin=origin)
    a = x.hello()
    check("origin " + origin, (a["t"] == "welcome") == ok, a)
    x.s.close()
x = Client(link.port, origin="https://a.example")
a = x.hello(code="123 456")
check("code", a["t"] == "welcome" and len(a.get("token", "")) == 32, a)
token = a["token"]
check("token saved as a hash", len(saved) == 1 and token not in saved[0])
x.s.close()
x = Client(link.port, origin="https://a.example")
check("token", x.hello(token=token)["t"] == "welcome")
x.s.close()
answers = []
for i in range(6):
    x = Client(link.port, origin="https://a.example")
    answers.append(x.hello(code="00000%d" % i)["why"])
    x.s.close()
check("wrong codes", answers == ["wrong_code"] * 5 + ["wait"], answers)
x = Client(link.port, origin="https://a.example")
check("right code while locked", x.hello(code="123456")["why"] == "wait")
x = Client(link.port)
check("protocol", x.hello(protocol=99)["why"] == "protocol")
x = Client(link.port)
x.send({"t": "ack", "n": 5})
check("no hello", gone(x))
x = Client(link.port)
x.send([1, 2])
check("not an object", gone(x))
link.stop()
time.sleep(0.3)
try:
    Client(link.port, timeout=1)
    check("stopped", False)
except (OSError, AssertionError):
    check("stopped", True)
print("test_server: %d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
