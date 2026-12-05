"""Serve the three public pages; relay only the existing public map aggregates."""
import argparse
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
from pathlib import Path
import re
import sqlite3
from urllib.error import URLError
from urllib.parse import parse_qs
from urllib.request import urlopen

from manifest import ASSETS, PAGES, ALIASES
from organize_store import Store, fields

TYPES = {".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".json": "application/json", ".png": "image/png",
         ".webp": "image/webp"}
REGION_LIMIT = 512 * 1024
SIGNUP = '/connect/signup'
CONFIRM = '/connect/confirm'


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, format, *args):
        # Never put confirmation URLs, client addresses or form details in the journal.
        return

    def signup_page(self, title, message, status=200, token=None):
        form = '' if token is None else (
            f'<form action="{CONFIRM}" method="post">'
            f'<input type="hidden" name="token" value="{escape(token, quote=True)}">'
            '<button class="site-button" type="submit">Confirm my email</button></form>'
        )
        html = (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                f'<title>{escape(title)} | End Abortion Georgia</title>'
                '<link rel="stylesheet" href="/assets/theme.css"><link rel="stylesheet" href="/site.css">'
                '</head><body class="bg-[#F5F0E6] text-[#1A1611]">'
                '<main class="px-4 sm:px-6 py-6 md:py-12 max-w-7xl mx-auto">'
                f'<section class="join-card"><h1>{escape(title)}</h1><p>{escape(message)}</p>{form}'
                '<p><a class="underline" href="/connect#join-network">Back to Connect</a></p>'
                '</section></main></body></html>')
        self.send_content(html.encode(), '.html', 'no-store', allow_form=token is not None,
                          status=status, private=True)

    def do_POST(self):
        if self.path not in (SIGNUP, CONFIRM):
            self.send_error(404)
            return
        store = self.server.organizing
        if store is None:
            self.signup_page('Signup unavailable', 'Please try again in a little while.', 503)
            return
        if self.headers.get('Origin') != self.server.origin:
            self.send_error(403)
            return
        if self.headers.get_content_type() != 'application/x-www-form-urlencoded':
            self.send_error(415)
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 4096 or self.headers.get('Transfer-Encoding') is not None:
                self.send_error(413)
                return
            raw = self.rfile.read(size).decode('utf-8', errors='strict')
            form = parse_qs(raw, keep_blank_values=True, max_num_fields=8, errors='strict')
            if any(len(v) != 1 for v in form.values()):
                raise ValueError('Duplicate fields')
            form = {key: v[0] for key, v in form.items()}
            if self.path == CONFIRM:
                if store.confirm(form.get('token', '')):
                    self.signup_page('You’re on the list', 'Your email is confirmed. Thank you for joining the network.')
                else:
                    self.signup_page('Link no longer valid', 'This link may have expired or already been used.', 400)
                return
            if not form.get('website'):
                entry = fields(form)
                peer = self.client_address[0]
                if self.server.trust_proxy:
                    try:
                        forwarded = self.headers.get('X-Forwarded-For', '').rsplit(',', 1)[-1]
                        peer = str(ip_address(forwarded.strip()))
                    except ValueError:
                        pass
                if not store.signup(entry, peer):
                    self.signup_page('Please try again later', 'There have been too many signup attempts.', 429)
                    return
            self.signup_page('Check your inbox', 'If this is a new signup, we’ll email you a link to confirm.')
        except (ValueError, TimeoutError):
            self.signup_page('Please check your details', 'Enter your name, a valid email, and check the consent box. ZIP and district are optional.', 400)
        except sqlite3.Error:
            self.signup_page('Signup unavailable', 'Please try again in a little while.', 503)

    def do_GET(self):
        self.respond()

    def do_HEAD(self):
        self.respond()

    def respond(self):
        route, _, query = self.path.partition('?')
        if route == CONFIRM:
            try:
                token, = parse_qs(query, max_num_fields=2).get('token', [])
                if not re.fullmatch(r'[a-f0-9]{32}\.[a-f0-9]{64}', token):
                    raise ValueError('Bad token')
            except ValueError:
                self.signup_page('Link no longer valid', 'Please return to Connect to sign up.', 400)
                return
            # GET does not confirm: email security scanners can open links automatically.
            self.signup_page('Confirm your email', 'Confirm to finish joining the End Abortion Georgia network.', token=token)
            return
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
        self.send_content(data, path.suffix, 'no-cache', allow_checkout=route == '/support',
                          allow_form=route == '/connect')

    def send_content(self, data, suffix, cache, allow_checkout=False, allow_form=False,
                     status=200, private=False):
        self.send_response(status)
        self.send_header("Content-Type", TYPES[suffix])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header('Referrer-Policy', 'origin' if private else 'strict-origin-when-cross-origin')
        frame_src = 'https://givebutter.com' if allow_checkout else "'none'"
        form_action = "'self'" if allow_form else "'none'"
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; connect-src 'self'; "
                         "img-src 'self' data:; style-src 'self' https://fonts.googleapis.com; "
                         "font-src https://fonts.gstatic.com; frame-src " + frame_src +
                         "; base-uri 'none'; frame-ancestors 'none'; form-action " + form_action)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8000, type=int)
    parser.add_argument('--regions-url', default='http://127.0.0.1:3101/api/regions')
    parser.add_argument('--organizing-db', type=Path)
    parser.add_argument('--origin', default='https://endabortionga.org')
    parser.add_argument('--trust-proxy', action='store_true')
    args = parser.parse_args()
    with ThreadingHTTPServer((args.host, args.port), Handler) as server:
        server.root = args.root
        server.regions_url = args.regions_url
        server.organizing = Store(args.organizing_db) if args.organizing_db else None
        server.origin = args.origin
        server.trust_proxy = args.trust_proxy
        server.serve_forever()
