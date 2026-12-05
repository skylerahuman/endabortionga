"""Serve the three public pages; relay only the existing public map aggregates."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from manifest import ASSETS, PAGES, ALIASES

TYPES = {".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".json": "application/json", ".png": "image/png"}
REGION_LIMIT = 512 * 1024


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.respond()

    def do_HEAD(self):
        self.respond()

    def respond(self):
        route = self.path.partition("?")[0]
        location = ALIASES.get(route)
        if location:
            self.send_response(308)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if route == "/api/regions":
            try:
                with urlopen(self.server.regions_url, timeout=5) as response:
                    data = response.read(REGION_LIMIT + 1)
                if len(data) > REGION_LIMIT:
                    raise ValueError("Oversized region data")
            except (URLError, OSError, ValueError):
                self.send_error(503)
                return
            self.send_content(data, ".json", "no-store")
            return
        name = PAGES.get(route)
        if name is None and route[1:] in ASSETS:
            name = route[1:]
        if name is None:
            self.send_error(404)
            return
        path = self.server.root / name
        try:
            data = path.read_bytes()
        except OSError:
            self.send_error(503)
            return
        self.send_content(data, path.suffix, "no-cache", route == "/support")

    def send_content(self, data, suffix, cache, allow_checkout=False):
        self.send_response(200)
        self.send_header("Content-Type", TYPES[suffix])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        frame_src = "https://givebutter.com" if allow_checkout else "'none'"
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; connect-src 'self'; "
                         "img-src 'self' data:; style-src 'self' https://fonts.googleapis.com; "
                         "font-src https://fonts.gstatic.com; frame-src " + frame_src +
                         "; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8000, type=int)
    parser.add_argument("--regions-url", default="http://127.0.0.1:3101/api/regions")
    args = parser.parse_args()
    with ThreadingHTTPServer((args.host, args.port), Handler) as server:
        server.root = args.root
        server.regions_url = args.regions_url
        server.serve_forever()
