"""Release policy service. Only nginx reaches its loopback listener."""

import argparse
from collections import deque
import getpass
import hashlib
from hmac import compare_digest
from html import escape
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import re
import secrets
import sqlite3
import time
from urllib.parse import parse_qs
from .update_policy import ORIGIN, download_url, version_tuple

ADMIN = '/admin/updates/'
PLATFORMS = {'windows': 'Windows', 'android': 'Android', 'web': 'Web'}
ASSETS = {'installer': '.exe', 'portable': '.exe', 'apk': '.apk'}
COOKIE = '__Secure-syncplayer-updates'


def policy(form, platform, origin):
    version = form['version']
    minimum = form.get('minimum', '')
    if minimum and version_tuple(minimum) > version_tuple(version):
        raise ValueError('Minimum supported version cannot be newer than the update')
    version_tuple(version)
    result = dict(version=version, minimum=minimum, security=form.get('security') == 'yes',
                  notes_en=form.get('notes_en', ''), notes_fa=form.get('notes_fa', ''), assets={})
    if any(len(result[key]) > 1200 for key in ('notes_en', 'notes_fa')):
        raise ValueError('Release notes are limited to 1,200 characters per language')
    keys = {'windows': ('installer', 'portable'), 'android': ('apk',), 'web': ()}[platform]
    for key in keys:
        url = download_url(form.get(key, ''), ASSETS[key], origin)
        digest = form.get(key + '_sha', '').lower()
        if not re.fullmatch('[0-9a-f]{64}', digest):
            raise ValueError(f'Enter the verified SHA-256 for {key}')
        result['assets'][key] = dict(url=url, sha256=digest)
    return result


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64*1024**2)


def configure(db):
    email = input('Administrator email: ').strip().casefold()
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email) or len(email) > 254:
        raise SystemExit('Enter a valid email address')
    password = getpass.getpass('Administrator password (at least 14 characters): ')
    if not 14 <= len(password) <= 256 or password != getpass.getpass('Repeat password: '):
        raise SystemExit('Passwords must match and contain 14–256 characters')
    salt = secrets.token_bytes(24)
    with db:
        db.execute('REPLACE INTO admin VALUES (1,?,?,?)', (email, salt, password_hash(password, salt)))
    print('Administrator configured. Restart syncplayer-updates to invalidate existing sessions.')


STYLE = """
:root{color-scheme:dark;font:16px system-ui;color:#edf1fb;background:#10141e}*{box-sizing:border-box}
body{margin:0}main{width:min(1120px,calc(100% - 32px));margin:44px auto 72px}
header{display:flex;justify-content:space-between;align-items:start;gap:20px;margin-bottom:28px}
h1{font-size:clamp(1.8rem,4vw,3rem);margin:0 0 8px}h2{margin:0}p{line-height:1.55}
.muted,small{color:#bbc5da}a{color:#b9adff}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,310px),1fr));gap:16px;align-items:start}
.card{background:#192130;border:1px solid #333e54;border-radius:18px;padding:20px}.login{max-width:450px}
label{display:block;margin-top:14px;color:#e3e8f5;font-weight:600}
input:not([type=checkbox]),textarea{display:block;width:100%;margin-top:6px;background:#101724;border:1px solid #445171;border-radius:8px;color:inherit;padding:10px;font:inherit}
textarea{min-height:78px;resize:vertical}.status{margin:12px 0;color:#bbadff}
button{cursor:pointer;background:#baabff;color:#1b1337;border:1px solid transparent;border-radius:8px;padding:10px 13px;font:inherit;font-weight:650}
button.secondary{background:#202a3d;color:#e7ebf8;border-color:#455372}.actions{display:flex;gap:8px;margin-top:16px;flex-wrap:wrap}
:focus-visible{outline:2px solid #cbbfff;outline-offset:3px}.notice{background:#272141;padding:10px 16px;border-radius:9px}
"""


def page(title, body):
    # A no-referrer policy serializes Origin as null for form navigations.
    # Keep the origin on same-origin admin posts and omit referrers to external sites.
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="referrer" content="same-origin">
    <title>{escape(title)} · SyncPlayer</title><style>{STYLE}</style><main>{body}</main></html>'''


def field(name, label, value='', **attrs):
    attributes = ' '.join(f'{key}="{escape(str(val), quote=True)}"' for key, val in attrs.items())
    return f'<label>{label}<input name="{name}" value="{escape(value, quote=True)}" {attributes}></label>'


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def reply(self, body, status=200, kind='text/html; charset=utf-8', cookie=None):
        data = body.encode()
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, cookie=None):
        self.send_response(303)
        self.send_header('Location', ADMIN)
        self.send_header('Cache-Control', 'no-store')
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.end_headers()

    def session(self):
        active = self.server.session
        if not active or active[1] < time.monotonic():
            return ''
        try:
            cookies = SimpleCookie(self.headers.get('Cookie', ''))
            token = cookies[COOKIE].value
        except (KeyError, CookieError, ValueError):
            return ''
        return active[2] if token.isascii() and compare_digest(token, active[0]) else ''

    def cookie(self, token, age):
        return f'{COOKIE}={token}; Path={ADMIN}; Max-Age={age}; Secure; HttpOnly; SameSite=Strict'

    def dashboard(self, message='', status=200):
        csrf = self.session()
        flash = f'<p class="notice" role="status">{escape(message)}</p>' if message else ''
        if not csrf:
            self.reply(page('Administrator sign-in', f'''<header><div><h1>Release management</h1>
              <p class="muted">SyncPlayer administrator</p></div></header>{flash}
              <form class="card login" method="post" action="{ADMIN}login">
              {field('email', 'Email', type='email', autocomplete='username', required='required')}
              {field('password', 'Password', type='password', autocomplete='current-password', required='required')}
              <div class="actions"><button>Sign in</button></div></form>'''), status)
            return
        cards = []
        current = {k: (json.loads(d) if d else {}, json.loads(p) if p else {})
                   for k, d, p in self.server.db.execute('SELECT platform,draft,published FROM releases')}
        for key, label in PLATFORMS.items():
            draft, live = current.get(key, ({}, {}))
            assets = ''
            for kind in {'windows': ('installer','portable'), 'android': ('apk',), 'web': ()}[key]:
                item = draft.get('assets', {}).get(kind, {})
                assets += field(kind, kind.capitalize() + ' download URL', item.get('url', ''), type='url')
                assets += field(kind+'_sha', kind.capitalize()+' SHA-256', item.get('sha256', ''), maxlength=64, spellcheck='false')
            live_status = ('Live · ' + live['version'] + (f" · minimum {live['minimum']}" if live['minimum'] else ' · optional')) if live else 'No published update'
            cards.append(f'''<form class="card" method="post" action="{ADMIN}policy">
              <h2>{label}</h2><p class="status">{escape(live_status)}</p>
              <input type="hidden" name="csrf" value="{csrf}"><input type="hidden" name="platform" value="{key}">
              {field('version', 'Update version', draft.get('version', ''), placeholder='1.11.1')}
              {field('minimum', 'Minimum supported version', draft.get('minimum', ''), placeholder='Leave blank for an optional update')}
              <label><input type="checkbox" name="security" value="yes" {'checked' if draft.get('security') else ''}> Security update</label>
              {assets}
              <label>Release notes · English<textarea name="notes_en" maxlength="1200">{escape(draft.get('notes_en', ''))}</textarea></label>
              <label>یادداشت انتشار · فارسی<textarea name="notes_fa" dir="rtl" maxlength="1200">{escape(draft.get('notes_fa', ''))}</textarea></label>
              <div class="actions"><button name="action" value="save" class="secondary">Save draft</button>
              <button name="action" value="publish">Publish update</button>
              <button name="action" value="disable" class="secondary">Unpublish</button></div></form>''')
        self.reply(page('Release management', f'''<header><div><h1>Release management</h1><p class="muted">
          Configure updates independently for each platform. Clients below the minimum must update.
          <a href="https://github.com/Its-NoobMiner/SyncPlayer/releases">GitHub Releases</a></p></div>
          <form method="post" action="{ADMIN}logout"><input type="hidden" name="csrf" value="{csrf}">
          <button class="secondary">Sign out</button></form></header>{flash}<div class="grid">{''.join(cards)}</div>'''), status)

    def do_GET(self):
        if self.path == '/api/updates/v1':
            rows = self.server.db.execute('SELECT platform,published FROM releases WHERE published IS NOT NULL')
            self.reply(json.dumps({'schema': 1, 'platforms': {key: json.loads(data) for key, data in rows}}), kind='application/json')
        elif self.path == ADMIN:
            self.dashboard()
        else:
            self.send_error(404)

    def do_POST(self):
        if self.headers.get('Origin') != self.server.origin or self.headers.get_content_type() != 'application/x-www-form-urlencoded':
            self.send_error(403)
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 24000:
                raise ValueError
            form = {key: value[-1] if key == 'password' else value[-1].strip()
                    for key, value in parse_qs(self.rfile.read(size).decode(), max_num_fields=24).items()}
        except (UnicodeError, ValueError):
            self.send_error(400)
            return
        if self.path == ADMIN + 'login':
            self.login(form)
            return
        csrf = self.session()
        supplied = form.get('csrf', '')
        if not csrf or not supplied.isascii() or not compare_digest(csrf, supplied):
            self.send_error(403)
            return
        if self.path == ADMIN + 'logout':
            self.server.session = None
            self.redirect(self.cookie('', 0))
        elif self.path == ADMIN + 'policy':
            self.save_policy(form)
        else:
            self.send_error(404)

    def login(self, form):
        now = time.monotonic()
        attempts = self.server.attempts
        while attempts and attempts[0] < now - 300:
            attempts.popleft()
        if len(attempts) >= 8:
            self.dashboard('Too many attempts. Try again in five minutes.', 429)
            return
        row = self.server.db.execute('SELECT email,salt,digest FROM admin WHERE id=1').fetchone()
        password = form.get('password', '')
        if row is None:
            self.dashboard('The administrator account has not been configured.', 503)
            return
        if len(password) > 256 or not compare_digest(password_hash(password, row[1]), row[2]) or form.get('email', '').casefold() != row[0]:
            attempts.append(now)
            self.dashboard('Email or password is incorrect.', 401)
            return
        attempts.clear()
        token = secrets.token_urlsafe(32)
        self.server.session = token, now + 28800, secrets.token_urlsafe(32)
        self.redirect(self.cookie(token, 28800))

    def save_policy(self, form):
        key, action = form.get('platform'), form.get('action')
        if key not in PLATFORMS or action not in ('save', 'publish', 'disable'):
            self.send_error(400)
            return
        db = self.server.db
        try:
            with db:
                if action == 'disable':
                    db.execute('UPDATE releases SET published=NULL WHERE platform=?', (key,))
                else:
                    data = json.dumps(policy(form, key, self.server.origin))
                    db.execute('INSERT INTO releases (platform,draft) VALUES (?,?) ON CONFLICT(platform) DO UPDATE SET draft=excluded.draft', (key,data))
                    if action == 'publish':
                        db.execute('UPDATE releases SET published=? WHERE platform=?', (data,key))
        except (KeyError, ValueError) as error:
            self.dashboard(str(error) if isinstance(error, ValueError) else 'Update version is required.', 400)
            return
        self.dashboard({'save':'Draft saved.', 'publish':'Update published.', 'disable':'Update unpublished.'}[action])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--port', type=int, default=8770)
    parser.add_argument('--set-admin', action='store_true')
    args = parser.parse_args()
    args.state.mkdir(mode=0o700, parents=True, exist_ok=True)
    with sqlite3.connect(args.state/'updates.sqlite3') as db:
        db.execute('CREATE TABLE IF NOT EXISTS admin (id INTEGER PRIMARY KEY, email TEXT, salt BLOB, digest BLOB)')
        db.execute('CREATE TABLE IF NOT EXISTS releases (platform TEXT PRIMARY KEY, draft TEXT, published TEXT)')
        if args.set_admin:
            configure(db)
            return
        with HTTPServer(('127.0.0.1', args.port), Handler) as server:
            server.db, server.origin, server.session, server.attempts = db, ORIGIN, None, deque()
            server.serve_forever()


if __name__ == '__main__':
    main()
