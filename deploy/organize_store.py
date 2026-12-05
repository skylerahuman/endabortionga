"""Private, email-confirmed organizing signups; no donor or payment data."""
from contextlib import contextmanager
from hashlib import sha256
import hmac
import os
import re
import secrets
import sqlite3
import time

CONSENT = "legislative-organizing-email-v1"
PENDING_TTL = 48 * 3600
SCHEMA = """
CREATE TABLE IF NOT EXISTS pending (
    email TEXT PRIMARY KEY, name TEXT NOT NULL, zip TEXT, district INTEGER,
    nonce TEXT NOT NULL UNIQUE, requested INTEGER NOT NULL,
    mail_tries INTEGER NOT NULL DEFAULT 0, mail_after INTEGER NOT NULL DEFAULT 0,
    mailed INTEGER
);
CREATE TABLE IF NOT EXISTS contacts (
    email TEXT PRIMARY KEY, name TEXT NOT NULL, zip TEXT, district INTEGER,
    requested INTEGER NOT NULL, confirmed INTEGER NOT NULL, consent TEXT NOT NULL,
    sync_after INTEGER NOT NULL DEFAULT 0, sync_tries INTEGER NOT NULL DEFAULT 0,
    sync_result TEXT CHECK (sync_result IN ('subscribed', 'suppressed'))
);
CREATE TABLE IF NOT EXISTS limits (
    key TEXT NOT NULL, bucket INTEGER NOT NULL, hits INTEGER NOT NULL,
    PRIMARY KEY (key, bucket)
);
"""


def fields(form):
    name = ' '.join(form.get('name', '').split())
    email = form.get('email', '').strip().lower()
    zip_code = form.get('zip', '').strip()
    district = form.get('district', '').strip()
    if (not 1 <= len(name) <= 100 or any(ord(c) < 32 or ord(c) == 127 for c in name)
            or len(email) > 254 or not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+", email)
            or (zip_code and not re.fullmatch(r'[0-9]{5}', zip_code))
            or (district and (not re.fullmatch(r'[0-9]{1,3}', district) or not 1 <= int(district) <= 180))
            or form.get('consent') != 'yes'):
        raise ValueError('Invalid signup')
    return email, name, zip_code or None, int(district) if district else None


class Store:
    def __init__(self, root):
        self.root = root
        self.path = root / 'contacts.sqlite3'
        self.key = (root / 'token.key').read_bytes()
        if len(self.key) != 32:
            raise ValueError('Invalid token key')
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT, 0o600)
        os.close(fd)
        with self.db() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript(SCHEMA)

    @contextmanager
    def db(self):
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def digest(self, purpose, value):
        return hmac.new(self.key, (purpose + '/' + value).encode(), sha256).hexdigest()

    def token(self, nonce):
        return nonce + '.' + self.digest('confirm', nonce)

    def signup(self, entry, ip, now=None):
        now = int(time.time()) if now is None else now
        email, name, zip_code, district = entry
        bucket = now // 3600
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            key = self.digest('rate', f'{bucket}/{ip}')
            for label, limit in ((key, 8), ('global', 80)):
                db.execute('INSERT INTO limits VALUES (?, ?, 1) ON CONFLICT DO UPDATE SET hits=hits+1',
                           (label, bucket))
                if db.execute('SELECT hits FROM limits WHERE key=? AND bucket=?',
                              (label, bucket)).fetchone()[0] > limit:
                    return False
            if db.execute('SELECT 1 FROM contacts WHERE email=?', (email,)).fetchone():
                return True
            db.execute('DELETE FROM pending WHERE email=? AND requested<?', (email, now - PENDING_TTL))
            db.execute('INSERT OR IGNORE INTO pending (email,name,zip,district,nonce,requested) VALUES (?,?,?,?,?,?)',
                       (email, name, zip_code, district, secrets.token_hex(16), now))
            return True

    def confirm(self, token, now=None):
        now = int(time.time()) if now is None else now
        if not re.fullmatch(r'[a-f0-9]{32}\.[a-f0-9]{64}', token):
            return False
        nonce, _ = token.split('.')
        if not hmac.compare_digest(token, self.token(nonce)):
            return False
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            pending = db.execute('SELECT * FROM pending WHERE nonce=? AND requested>=?',
                                 (nonce, now - PENDING_TTL)).fetchone()
            if pending is None:
                return False
            db.execute('INSERT OR IGNORE INTO contacts (email,name,zip,district,requested,confirmed,consent) '
                       'VALUES (?,?,?,?,?,?,?)', (*tuple(pending)[:4], pending['requested'], now, CONSENT))
            db.execute('DELETE FROM pending WHERE nonce=?', (nonce,))
            return True

    def purge(self, now):
        with self.db() as db:
            db.execute('DELETE FROM pending WHERE requested<?', (now - PENDING_TTL,))
            db.execute('DELETE FROM limits WHERE bucket<?', (now // 3600 - 48,))
