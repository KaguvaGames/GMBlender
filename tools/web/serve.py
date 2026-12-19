"""Serves an HTML5 export on this computer only, like a real web host:  python tools/web/serve.py <folder> <port>

Python's own server on Windows sends .js with the wrong type and keeps only 5 connections waiting, which the game's burst
of requests at the start exceeds. Blender's Python can run it too.
"""
import functools
import http.server
import sys

H = http.server.SimpleHTTPRequestHandler
H.extensions_map = dict(H.extensions_map, **{".js": "text/javascript", ".wasm": "application/wasm", ".json": "application/json",
                                             ".glb": "model/gltf-binary", ".ogg": "audio/ogg"})


class NoCache(H):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


folder, port = sys.argv[-2], int(sys.argv[-1])
http.server.ThreadingHTTPServer.request_queue_size = 128
http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(NoCache, directory=folder)).serve_forever()
