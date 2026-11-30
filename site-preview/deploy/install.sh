#!/usr/bin/env bash
set -Eeuo pipefail

if (( EUID != 0 )); then
    printf '%s\n' 'Run this installer with sudo after building the preview.'
    exit 1
fi
app="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
src="$app/.next/standalone"
site=/etc/nginx/conf.d/syncplayer-web.conf
root=/opt/syncplayer-preview
test -f "$src/server.js"
test -d "$app/.next/static"
test -f "$app/server.env"
grep -Fq 'server_name web.sync.sculkmc.ir;' "$site"

release="$root/releases/$(date -u +%Y%m%d-%H%M%S)-$$"
install -d -m 0755 "$release"
cp -R "$src/." "$release/"
cp -R "$app/.next/static" "$release/.next/static"
chown -R root:root "$release"
chmod -R a+rX "$release"
previous="$(readlink "$root/current" || true)"
backup="/var/backups/syncplayer/preview-nginx-$(date -u +%Y%m%d-%H%M%S)-$$.conf"
install -d /var/backups/syncplayer
cp -p "$site" "$backup"

rollback() {
    trap - ERR
    set +e
    cp -p "$backup" "$site"
    nginx -t && systemctl reload nginx
    if [[ -n "$previous" ]]; then
        ln -s "$previous" "$root/revert-$$"
        mv -Tf "$root/revert-$$" "$root/current"
        systemctl restart syncplayer-preview
    else
        systemctl stop syncplayer-preview
    fi
    exit 1
}
trap rollback ERR
install -m 0600 "$app/server.env" /etc/syncplayer-preview.env
install -m 0644 "$app/deploy/syncplayer-preview.service" /etc/systemd/system/syncplayer-preview.service
ln -s "$release" "$root/new-$$"
mv -Tf "$root/new-$$" "$root/current"
systemctl daemon-reload
systemctl restart syncplayer-preview

for attempt in {1..12}; do
    if curl -fsS http://127.0.0.1:8786/preview >/dev/null; then break; fi
    sleep 1
done
curl -fsS http://127.0.0.1:8786/preview >/dev/null
python3 - "$site" "$app/deploy/nginx-location.conf" <<'PY'
from pathlib import Path
import re
import sys

site, location = map(Path, sys.argv[1:])
text = site.read_text()
route = location.read_text()
if route.strip() not in text:
    if "/preview(?:/|$)" in text:
        raise SystemExit("Existing preview route differs")
    target, = re.finditer(r"^[ \t]*location / \{", text, re.M)
    site.write_text(text[:target.start()] + route + "\n" + text[target.start():])
PY
nginx -t
systemctl reload nginx
systemctl enable syncplayer-preview
trap - ERR
printf 'Preview ready at %s\n' "$release"
