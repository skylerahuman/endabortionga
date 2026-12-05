from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.parse import urlencode
from unittest.mock import patch

from test_site import ROOT
from organize_store import Store, fields, PENDING_TTL, CONSENT
from organize_sync import Resend, process

ORIGIN = 'https://endabortionga.org'
DATA = {'email': 'Example@Example.invalid', 'zip': '30303', 'consent': 'yes'}


class Provider:
    def __init__(self):
        self.mail = []
        self.contacts = []

    def confirm_email(self, email, nonce, token, origin):
        self.mail.append((email, token))
        return True, 200

    def subscribe(self, email):
        self.contacts.append(email)
        return 'subscribed', 200


class OrganizeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / 'token.key').write_bytes(b'x' * 32)
        self.store = Store(root)

    def test_confirmed_only_and_no_duplicates(self):
        entry = fields(DATA)
        self.assertTrue(self.store.signup(entry, '127.0.0.1', 100))
        self.assertTrue(self.store.signup(entry, '127.0.0.1', 101))
        mail = Provider()
        self.assertEqual(process(self.store, mail, ORIGIN, 101), (1, 0, []))
        email, token = mail.mail[0]
        self.assertEqual(email, 'example@example.invalid')
        self.assertFalse(self.store.confirm(token[:-1] + ('a' if token[-1] != 'a' else 'b'), 103))
        self.assertTrue(self.store.confirm(token, 103))
        self.assertFalse(self.store.confirm(token, 104))
        with patch('organize_sync.time.sleep'):
            self.assertEqual(process(self.store, mail, ORIGIN, 105), (0, 1, []))
        self.assertEqual(mail.contacts, [email])
        with self.store.db() as db:
            row = db.execute('SELECT * FROM contacts').fetchone()
            self.assertEqual((row['zip'], row['district'], row['consent'], row['confirmed']), ('30303', None, CONSENT, 103))

    def test_expiration_validation_and_rate_limit(self):
        for bad in ({'consent': ''}, {'zip': '0123'}, {'district': '181'}, {'email': 'not-email'}):
            with self.assertRaises(ValueError):
                fields({**DATA, **bad})
        entry = fields(DATA)
        for _ in range(8):
            self.assertTrue(self.store.signup(entry, '127.0.0.1', 100))
        self.assertFalse(self.store.signup(entry, '127.0.0.1', 100))
        mail = Provider()
        process(self.store, mail, ORIGIN, 100)
        self.assertFalse(self.store.confirm(mail.mail[0][1], 101 + PENDING_TTL))
        self.store.purge(101 + PENDING_TTL)
        with self.store.db() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM pending').fetchone()[0], 0)

    def test_provider_never_overwrites_unsubscribe(self):
        provider = Resend('test', 'test@example.invalid', 'segment')
        with patch.object(provider, 'request', return_value=(200, {'unsubscribed': True})) as request:
            self.assertEqual(provider.subscribe('test@example.invalid'), ('suppressed', 200))
            request.assert_called_once_with('/contacts/test%40example.invalid')
        with patch.object(provider, 'request', side_effect=[(404, {}), (201, {})]) as request:
            self.assertEqual(provider.subscribe('test@example.invalid'), ('subscribed', 201))
            self.assertEqual(request.call_args.args[1], {'email': 'test@example.invalid',
                             'segments': [{'id': 'segment'}]})

    def test_browser_style_confirmation_is_post_only_and_same_origin(self):
        from serve import Handler
        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            server.organizing = self.store
            server.root = ROOT / 'site'
            server.origin = ORIGIN
            server.trust_proxy = False
            thread = Thread(target=server.serve_forever)
            thread.start()
            client = HTTPConnection('127.0.0.1', server.server_port, timeout=4)

            def request(method, path, data=None, origin=ORIGIN):
                client.request(method, path, urlencode(data) if data is not None else None,
                               {'Origin': origin, 'Content-Type': 'application/x-www-form-urlencoded'})
                res = client.getresponse()
                return res.status, res.read().decode(), res.getheader('Location')

            try:
                self.assertEqual(request('POST', '/connect/signup', DATA, 'https://other.invalid')[0], 403)
                status, _, location = request('POST', '/connect/signup', DATA)
                self.assertEqual((status, location), (303, '/support?after=signup'))
                self.assertIn('Giving is optional', request('GET', location)[1])
                with self.store.db() as db:
                    token = self.store.token(db.execute('SELECT nonce FROM pending').fetchone()[0])
                self.assertIn('Confirm my email', request('GET', '/connect/confirm?token=' + token)[1])
                with self.store.db() as db:
                    self.assertEqual(db.execute('SELECT COUNT(*) FROM contacts').fetchone()[0], 0)
                self.assertEqual(request('POST', '/connect/confirm', {'token': token})[0], 200)
                self.assertEqual(request('POST', '/connect/confirm', {'token': token})[0], 400)
            finally:
                client.close()
                server.shutdown()
                thread.join()
