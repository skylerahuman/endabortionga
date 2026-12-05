from html.parser import HTMLParser
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys
from threading import Thread
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "deploy"))
from manifest import FILES, PAGES
from serve import Handler


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.frames = []
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a":
            self.links.append(attrs.get("href"))
        if tag == "iframe":
            self.frames.append(attrs.get("src"))
        if tag == "script":
            self.scripts.append(attrs.get("src"))


class SiteTests(unittest.TestCase):
    def test_three_pages_keep_signup_and_checkout_separate(self):
        public = {str(p.relative_to(ROOT / "site")) for p in (ROOT / "site").rglob("*") if p.is_file()}
        self.assertEqual(public, FILES)
        for route, path in PAGES.items():
            with self.subTest(route=route):
                source = (ROOT / "site" / path).read_text()
                self.assertNotRegex(source.lower(), r"coer[cs]|duress")
                page = Page()
                page.feed(source)
                self.assertEqual(page.links[1:4], ["/", "/connect", "/support"])
                self.assertFalse(page.scripts)
                self.assertNotIn("movement-map", source)
                if route == "/support":
                    self.assertEqual(len(page.frames), 1)
                    self.assertTrue(page.frames[0].startswith("https://givebutter.com/embed/c/end-abortion-ga?"))
                    self.assertIn("https://givebutter.com/end-abortion-ga", page.links)
                else:
                    self.assertFalse(page.frames)
                if route == "/connect":
                    self.assertIn("mailto:communications@endabortionga.org?subject=Join%20the%20Network", page.links)
                    self.assertNotRegex(source, r'name="(name|district|password|address)"')

    def test_http_paths(self):
        paths = {**dict.fromkeys(PAGES, 200), "/site.css": 200, "/assets/equal-protection.webp": 200,
                 "/join": 308, "/join-the-fight": 308, "/donations": 308, "/assets/connect.js": 404,
                 "/api/regions": 404, "/faqs": 404, "/georgia-battle": 404, "/hb441.txt": 404,
                 "/HB441.pdf": 404, "/api/auth/register": 404}
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.root = ROOT / "site"
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                for route, status in paths.items():
                    with self.subTest(route=route):
                        client = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                        self.addCleanup(client.close)
                        client.request("GET", route)
                        response = client.getresponse()
                        self.assertEqual(response.status, status)
                        if status == 200:
                            frame_host = "https://givebutter.com" if route == "/support" else "'none'"
                            self.assertIn("frame-src " + frame_host, response.getheader("Content-Security-Policy"))
                        response.read()
            finally:
                server.shutdown()
                thread.join()
