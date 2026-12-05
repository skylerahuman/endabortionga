"""Send confirmation and sync confirmed contacts to the platform's Resend segment."""
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

from organize_store import Store


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Resend:
    def __init__(self, key, sender, audience):
        if not (key and sender and audience):
            raise ValueError('Missing Resend configuration')
        self.key = key
        self.sender = sender
        self.audience = quote(audience, safe='')
        self.opener = build_opener(NoRedirect)
        self.last_request = 0.0

    def request(self, path, payload=None, idem=None):
        # This worker and the existing platform share Resend's account rate limit.
        wait = 0.55 - (time.monotonic() - self.last_request)
        if wait > 0:
            time.sleep(wait)
        self.last_request = time.monotonic()
        headers = {'Authorization': 'Bearer ' + self.key, 'Content-Type': 'application/json',
                   'Accept': 'application/json', 'User-Agent': 'EndAbortionGeorgia/1.0'}
        if idem:
            headers['Idempotency-Key'] = idem
        data = None if payload is None else json.dumps(payload).encode()
        try:
            with self.opener.open(Request('https://api.resend.com' + path, data, headers), timeout=6) as response:
                raw = response.read(64 * 1024)
                return response.status, json.loads(raw) if raw else {}
        except HTTPError as error:
            return error.code, {}
        except (URLError, TimeoutError, ValueError):
            return 0, {}

    def confirm_email(self, email, nonce, token, origin):
        url = f'{origin}/connect/confirm?token={token}'
        status, body = self.request('/emails', {
            'from': self.sender, 'to': [email], 'reply_to': 'communications@endabortionga.org',
            'subject': 'Confirm your End Abortion Georgia signup',
            'text': ('Confirm your email to receive legislative and organizing updates from End Abortion Georgia.\n\n'
                     f'{url}\n\nThis link expires in 48 hours. If you did not request this, you can ignore this email.'),
        }, 'eag-confirm/' + nonce)
        return 200 <= status < 300 and bool(body.get('id')), status

    def subscribe(self, email, name):
        path = '/contacts/' + quote(email, safe='')
        status, contact = self.request(path)
        if status == 200 and contact.get('unsubscribed') is True:
            return 'suppressed', status
        if status == 404:
            first, _, rest = name.partition(' ')
            data = {'email': email, 'first_name': first, 'segments': [{'id': self.audience}]}
            if rest:
                data['last_name'] = rest
            status, _ = self.request('/contacts', data)
        elif status == 200 and contact.get('unsubscribed') is False:
            # An existing global contact's unsubscribe flag is never overwritten.
            scoped, member = self.request('/audiences/' + self.audience + '/contacts/' + quote(email, safe=''))
            if scoped == 200:
                if member.get('unsubscribed') is True:
                    return 'suppressed', scoped
                return ('subscribed' if member.get('unsubscribed') is False else None), scoped
            if scoped != 404:
                return None, scoped
            status, _ = self.request(path + '/segments/' + self.audience, {})
        else:
            return None, status
        return ('subscribed' if 200 <= status < 300 else None), status


def retry_after(now, attempts):
    return now + min(3600, 60 * 2 ** min(attempts, 6))


def process(store, provider, origin, now, batch=4):
    store.purge(now)
    with store.db() as db:
        pending = db.execute('SELECT email,nonce,mail_tries FROM pending WHERE mailed IS NULL '
                             'AND mail_after<=? ORDER BY requested LIMIT ?', (now, batch)).fetchall()
        contacts = db.execute('SELECT email,name,sync_tries FROM contacts WHERE sync_result IS NULL '
                              'AND sync_after<=? ORDER BY confirmed LIMIT ?', (now, batch)).fetchall()
    errors = []
    for row in pending:
        ok, status = provider.confirm_email(row['email'], row['nonce'], store.token(row['nonce']), origin)
        with store.db() as db:
            if ok:
                db.execute('UPDATE pending SET mailed=? WHERE nonce=?', (now, row['nonce']))
            else:
                errors.append(f'email HTTP {status}')
                db.execute('UPDATE pending SET mail_tries=mail_tries+1,mail_after=? WHERE nonce=?',
                           (retry_after(now, row['mail_tries']), row['nonce']))
    for row in contacts:
        result, status = provider.subscribe(row['email'], row['name'])
        with store.db() as db:
            if result:
                db.execute('UPDATE contacts SET sync_result=? WHERE email=?', (result, row['email']))
            else:
                errors.append(f'contact HTTP {status}')
                db.execute('UPDATE contacts SET sync_tries=sync_tries+1,sync_after=? WHERE email=?',
                           (retry_after(now, row['sync_tries']), row['email']))
    return len(pending), len(contacts), errors


if __name__ == '__main__':
    store = Store(Path(os.environ.get('ORGANIZING_DB_DIR', '/var/lib/eag-organize')))
    provider = Resend(*(os.environ[k] for k in ('RESEND_API_KEY', 'RESEND_FROM_EMAIL', 'RESEND_AUDIENCE_ID')))
    emails, contacts, errors = process(store, provider, 'https://endabortionga.org', int(time.time()))
    if emails or contacts:
        print(f'Resend queue: {emails} emails, {contacts} contacts; {len(errors)} to retry')
    if errors:
        print('Retry reasons: ' + ', '.join(sorted(set(errors))))
        raise SystemExit(1)
