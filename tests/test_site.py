from html.parser import HTMLParser
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys
from threading import Thread
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "deploy"))
from serve import Handler


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.landmarks = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs).get("href"))
        if tag in {"main", "h1", "title", "script", "form", "iframe"}:
            self.landmarks.append(tag)


class SiteTests(unittest.TestCase):
    def test_site_scope_and_links(self):
        paths = {
            "index.html": None,
            "donations/index.html": "https://givebutter.com/end-abortion-ga",
            "join/index.html": "mailto:communications@endabortionga.org?subject=Join%20the%20Network",
        }
        public = {str(p.relative_to(ROOT / "site")) for p in (ROOT / "site").rglob("*") if p.is_file()}
        self.assertEqual(public, {*paths, "site.css"})
        for path, action in paths.items():
            with self.subTest(path=path):
                source = (ROOT / "site" / path).read_text()
                self.assertNotRegex(source.lower(), r"coer[cs]|duress")
                page = Page()
                page.feed(source)
                expected = ["/", "/donations/", "/join/"]
                self.assertEqual(page.links, expected + ([action] if action else []))
                self.assertEqual(page.landmarks, ["title", "main", "h1"])

    def test_http(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.root = ROOT / "site"
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                port = server.server_port
                for route in ["/", "/donations/", "/join/", "/site.css", "/join", "/donate",
                              "/faqs", "/abolition-basics", "/the-confession", "/georgia-battle",
                              "/hb441.txt", "/HB441.pdf", "/api/regions"]:
                    with self.subTest(route=route):
                        client = HTTPConnection("127.0.0.1", port, timeout=3)
                        self.addCleanup(client.close)
                        client.request("GET", route)
                        response = client.getresponse()
                        expected = (308 if route in {"/join", "/donate"} else
                                    200 if route in {"/", "/donations/", "/join/", "/site.css"} else 404)
                        self.assertEqual(response.status, expected)
                        if expected == 308:
                            self.assertEqual(response.getheader("Location"),
                                             "/join/" if route == "/join" else "/donations/")
                        if expected == 200:
                            self.assertIn("default-src 'none'", response.getheader("Content-Security-Policy"))
                        response.read()
            finally:
                server.shutdown()
                thread.join()
