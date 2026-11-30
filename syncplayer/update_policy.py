"""Shared validation for the public software-update manifest."""

import re
from urllib.parse import urlsplit

ORIGIN = 'https://web.sync.sculkmc.ir'
VERSION = re.compile(r'(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\Z')


def version_tuple(version):
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError('Use a version in X.Y.Z format')
    return tuple(int(part) for part in version.split('.'))


def download_url(value, suffix, origin=ORIGIN):
    host = urlsplit(origin).netloc
    if not isinstance(value, str) or len(value) > 500 or not value.isascii() or any(c.isspace() for c in value):
        raise ValueError('Invalid download URL')
    own = re.escape(host) + r'/downloads/(SyncPlayer-[A-Za-z0-9._-]+)'
    github = r'github\.com/Its-NoobMiner/SyncPlayer/releases/download/[A-Za-z0-9._-]+/(SyncPlayer-[A-Za-z0-9._-]+)'
    match = re.fullmatch(r'https://(?:' + own + '|' + github + ')', value)
    if match is None or not (match.group(1) or match.group(2)).endswith(suffix):
        raise ValueError(f'Use a {suffix} asset from the SyncPlayer GitHub repository or official downloads')
    return value
