"""Desktop check, notification and verified download for release updates."""

import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from PySide6.QtCore import QObject, Signal, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QCheckBox, QFileDialog, QLabel, QPushButton, QVBoxLayout

from . import __version__
from .i18n import tr
from .settings_widgets import PanelDialog, SettingsCard
from .update_policy import ORIGIN, download_url, version_tuple


class AssetRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, url):
        dest = urlsplit(url)
        if dest.scheme != 'https' or dest.netloc not in ('release-assets.githubusercontent.com', 'objects.githubusercontent.com'):
            raise ValueError('Unexpected update redirect')
        return super().redirect_request(req, fp, code, msg, headers, url)


def fetch_windows_update():
    with build_opener(AssetRedirect()).open(ORIGIN+'/api/updates/v1', timeout=8) as response:
        if response.geturl() != ORIGIN+'/api/updates/v1':
            raise ValueError('Unexpected manifest redirect')
        data = json.loads(response.read(24_001))
    if data['schema'] != 1:
        raise ValueError('Invalid update manifest')
    update = data['platforms'].get('windows')
    if update is None or version_tuple(update['version']) <= version_tuple(__version__):
        return None
    update['required'] = bool(update['minimum'] and version_tuple(__version__) < version_tuple(update['minimum']))
    executable = Path(sys.executable).name.lower()
    key = 'portable' if executable.endswith('-portable-x64.exe') else 'installer'
    asset = update['assets'][key]
    download_url(asset['url'], '.exe')
    if not re.fullmatch('[0-9a-f]{64}', asset['sha256']):
        raise ValueError('Invalid update hash')
    update['asset'] = asset
    return update


def verified_download(asset, target):
    partial = None
    try:
        digest, size = hashlib.sha256(), 0
        with tempfile.NamedTemporaryFile(prefix='.syncplayer-', suffix='.part', dir=target.parent, delete=False) as output:
            partial = Path(output.name)
            with build_opener(AssetRedirect()).open(asset['url'], timeout=15) as response:
                for block in iter(lambda: response.read(1024*1024), b''):
                    size += len(block)
                    if size > 1024**3:
                        raise ValueError('Update exceeds the download limit')
                    digest.update(block)
                    output.write(block)
        if not size or digest.hexdigest() != asset['sha256']:
            raise ValueError('Update checksum mismatch')
        os.replace(partial, target)
    finally:
        if partial is not None:
            partial.unlink(missing_ok=True)


class UpdateDialog(PanelDialog):
    def __init__(self, required, parent=None):
        super().__init__(parent)
        self.required = required
        if required:
            self.setWindowFlag(Qt.WindowCloseButtonHint, False)

    def reject(self):
        if not self.required:
            super().reject()


class DesktopUpdates(QObject):
    checked = Signal(object, bool, bool)
    downloaded = Signal(bool, object)

    def __init__(self, settings, window, enabled=True):
        super().__init__(window)
        self.settings, self.window, self.enabled = settings, window, enabled
        self.checking = False
        self.downloading = False
        self.dialog = None
        self.checked.connect(self.show_result)
        self.downloaded.connect(self.download_result)

    def controls(self):
        card = SettingsCard(tr('updates_title'), 'settings')
        card.body.addWidget(QLabel(f'{tr("updates_current")} {__version__}'))
        automatic = QCheckBox(tr('updates_auto'))
        automatic.setChecked(self.settings.value('updates/automatic', True, type=bool))
        automatic.toggled.connect(lambda on:self.settings.setValue('updates/automatic', on))
        check = QPushButton(tr('updates_check'))
        check.clicked.connect(lambda:self.check(True))
        card.body.addWidget(automatic)
        card.body.addWidget(check)
        return card

    def check(self, manual=False):
        if self.checking or self.downloading or self.dialog is not None:
            return
        if not manual and not self.enabled:
            return
        self.checking = True

        def worker():
            try:
                result = fetch_windows_update()
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                self.checked.emit(None, manual, False)
            else:
                self.checked.emit(result, manual, True)

        threading.Thread(target=worker, daemon=True).start()

    def show_result(self, update, manual, success):
        from . import i18n
        self.checking = False
        if update is None and not manual:
            return
        if update and not manual and not update['required']:
            if not self.settings.value('updates/automatic', True, type=bool):
                return
            if time.time() < self.settings.value('updates/snooze/'+update['version'], 0., type=float):
                return
        required = bool(update and update['required'])
        parent = QApplication.activeModalWidget()
        dialog = self.dialog = UpdateDialog(required, parent)
        if parent is None:
            dialog.winId()
            dialog.windowHandle().setTransientParent(self.window)
        dialog.setWindowTitle(tr('updates_required' if required else 'updates_title'))
        layout = QVBoxLayout(dialog)
        dialog.setMinimumWidth(370)
        message = tr('updates_failed' if not success else 'updates_current_ok')
        if update:
            title = tr('updates_security' if update['security'] else 'updates_available')
            notes = update['notes_'+i18n.language] or update.get('notes_en', '')
            message = f'{title} · {update["version"]}\n{notes}'.strip()
        self.status = QLabel(message)
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        if update:
            self.download_button = QPushButton(tr('updates_download'))
            self.download_button.clicked.connect(lambda:self.start_download(update['asset']))
            layout.addWidget(self.download_button)
        close = QPushButton(tr('updates_exit' if required else 'updates_later' if update else 'close_7d9eb7'))
        if required:
            close.clicked.connect(QApplication.instance().quit)
        elif update:
            close.clicked.connect(lambda:(self.settings.setValue('updates/snooze/'+update['version'], time.time()+86400), dialog.accept()))
        else:
            close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.finished.connect(lambda _:setattr(self, 'dialog', None))
        dialog.setWindowModality(Qt.ApplicationModal)
        dialog.show()

    def start_download(self, asset):
        name = urlsplit(asset['url']).path.rsplit('/', 1)[-1]
        folder = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        path, _ = QFileDialog.getSaveFileName(self.dialog, tr('updates_download'), str(Path(folder)/name), 'Windows (*.exe)')
        if not path:
            return
        self.status.setText(tr('updates_downloading'))
        self.downloading = True
        self.download_button.setEnabled(False)

        def worker():
            try:
                verified_download(asset, Path(path))
            except (OSError, ValueError):
                self.downloaded.emit(False, path)
            else:
                self.downloaded.emit(True, path)

        threading.Thread(target=worker, daemon=True).start()

    def download_result(self, success, path):
        self.downloading = False
        if self.dialog is None:
            return
        self.download_button.setEnabled(True)
        self.status.setText(tr('updates_downloaded' if success else 'updates_failed'))
        if success:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))
