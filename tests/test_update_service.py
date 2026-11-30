from collections import deque
from http.client import HTTPConnection
from http.server import HTTPServer
import hashlib
import io
import json
import re
import sqlite3
import threading
from urllib.parse import urlencode

import pytest

from syncplayer.update_policy import ORIGIN, download_url, version_tuple
from syncplayer.update_service import ADMIN, Handler, password_hash


def test_version_and_asset_are_canonical():
    assert version_tuple('1.11.0') > version_tuple('1.9.9')
    for version in ('1.01.0', '1.2', '1.2.3-preview', '1.2.3\n'):
        with pytest.raises(ValueError):
            version_tuple(version)
    assert download_url(ORIGIN+'/downloads/SyncPlayer-1.11.1-x64.exe', '.exe')
    github = 'https://github.com/Its-NoobMiner/SyncPlayer/releases/download/v1.11.1/'
    assert download_url(github+'SyncPlayer-1.11.1.apk', '.apk')
    for url in (github+'SyncPlayer-1.11.1.exe', github+'SyncPlayer-1.11.1.apk?x=1',
                'https://github.com/another/SyncPlayer/releases/download/v1.11.1/SyncPlayer-1.11.1.apk'):
        with pytest.raises(ValueError):
            download_url(url, '.apk')


def test_admin_login_draft_publish_and_withdraw(tmp_path):
    password = 'test-password-for-updates-only'
    salt = b'fixture salt'
    with sqlite3.connect(tmp_path/'updates.db', check_same_thread=False) as db:
        db.execute('CREATE TABLE admin (id INTEGER PRIMARY KEY, email TEXT, salt BLOB, digest BLOB)')
        db.execute('CREATE TABLE releases (platform TEXT PRIMARY KEY, draft TEXT, published TEXT)')
        db.execute('INSERT INTO admin VALUES (1,?,?,?)', ('owner@example.test', salt, password_hash(password, salt)))
        db.commit()
        with HTTPServer(('127.0.0.1', 0), Handler) as server:
            server.db, server.origin, server.session, server.attempts = db, ORIGIN, None, deque()
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                exercise_admin(server.server_port, password)
            finally:
                server.shutdown()
                thread.join()


def test_verified_windows_download_is_atomic(tmp_path, monkeypatch):
    from syncplayer import desktop_updates
    payload = b'example artifact'
    class Opener:
        def open(self, url, timeout):
            return io.BytesIO(payload)
    monkeypatch.setattr(desktop_updates, 'build_opener', lambda *_: Opener())
    target = tmp_path/'update.exe'
    target.write_bytes(b'old file')
    asset = {'url': ORIGIN+'/downloads/SyncPlayer-test.exe', 'sha256': '0'*64}
    with pytest.raises(ValueError):
        desktop_updates.verified_download(asset, target)
    assert target.read_bytes() == b'old file'
    assert list(tmp_path.iterdir()) == [target]
    asset['sha256'] = hashlib.sha256(payload).hexdigest()
    desktop_updates.verified_download(asset, target)
    assert target.read_bytes() == payload


def exercise_admin(port, password):
    def request(path, form=None, cookie='', origin=ORIGIN):
        connection = HTTPConnection('127.0.0.1', port, timeout=4)
        try:
            headers = {'Cookie': cookie, 'Origin': origin, 'Content-Type': 'application/x-www-form-urlencoded'}
            connection.request('POST' if form is not None else 'GET', path,
                               urlencode(form) if form is not None else None, headers)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read().decode()
        finally:
            connection.close()

    def manifest():
        status, headers, body = request('/api/updates/v1')
        assert status == 200 and headers['Cache-Control'] == 'no-store'
        return json.loads(body)['platforms']

    assert manifest() == {}
    status, _, sign_in = request(ADMIN)
    assert status == 200 and '<meta name="referrer" content="same-origin">' in sign_in
    login = {'email': 'owner@example.test', 'password': password}
    assert request(ADMIN+'login', login, origin='null')[0] == 403
    assert request(ADMIN+'login', login, origin='https://elsewhere.example')[0] == 403
    assert request(ADMIN+'login', {**login, 'password': 'incorrect'})[0] == 401
    status, headers, _ = request(ADMIN+'login', login)
    assert status == 303 and 'Secure; HttpOnly; SameSite=Strict' in headers['Set-Cookie']
    cookie = headers['Set-Cookie'].split(';', 1)[0]
    status, _, dashboard = request(ADMIN, cookie=cookie)
    assert status == 200 and 'Publish update' in dashboard
    csrf = re.search(r'name="csrf" value="([^"]+)"', dashboard)[1]
    form = {'csrf': csrf, 'platform': 'android', 'action': 'save', 'version': '1.11.2',
            'minimum': '1.11.0', 'security': 'yes', 'notes_en': '<test notes>',
            'apk': ORIGIN+'/downloads/SyncPlayer-1.11.2.apk', 'apk_sha': '8'*64}
    assert request(ADMIN+'policy', form)[0] == 403
    assert request(ADMIN+'policy', {**form, 'csrf': 'invalid'}, cookie)[0] == 403
    status, _, dashboard = request(ADMIN+'policy', form, cookie)
    assert status == 200 and '&lt;test notes&gt;' in dashboard
    assert manifest() == {}
    assert request(ADMIN+'policy', {**form, 'action': 'publish', 'minimum': '1.11.3'}, cookie)[0] == 400
    assert request(ADMIN+'policy', {**form, 'action': 'publish'}, cookie)[0] == 200
    live = manifest()['android']
    assert live['minimum'] == '1.11.0' and live['security'] and live['assets']['apk']['sha256'] == '8'*64
    assert request(ADMIN+'policy', {**form, 'action': 'disable'}, cookie)[0] == 200
    assert manifest() == {}
    assert request(ADMIN+'logout', {'csrf': csrf}, cookie)[0] == 303
    assert request(ADMIN+'policy', form, cookie)[0] == 403
