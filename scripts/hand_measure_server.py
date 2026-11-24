#!/usr/bin/env python3
"""Serve hand_measure.html on http://localhost:8765 and keep the latest capture on disk.

Usage: python3 scripts/hand_measure_server.py
The page posts each photo, its marked-up copy and the results to /save/<name>;
they land in scripts/captures/ (gitignored) so they can be reviewed afterwards.
"""
import http.server, pathlib, functools

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "captures"
ALLOWED = {"raw.png", "marked.png", "results.json"}


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_POST(self):
        name = self.path.rsplit("/", 1)[-1]
        size = int(self.headers.get("Content-Length", 0))
        if not self.path.startswith("/save/") or name not in ALLOWED or size > 30_000_000:
            self.send_error(400); return
        OUT.mkdir(exist_ok=True)
        (OUT / name).write_bytes(self.rfile.read(size))
        self.send_response(204); self.end_headers()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", 8765), functools.partial(Handler, directory=str(HERE))).serve_forever()
