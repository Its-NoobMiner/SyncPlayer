#!/usr/bin/env bash
set -euo pipefail
if (( EUID != 0 )); then printf '%s\n' 'Run this script with sudo.' >&2; exit 1; fi
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
target=/opt/syncplayer-updates
install -d -m 0755 "$target/syncplayer"
for file in __init__.py update_policy.py update_service.py; do
    install -m 0644 -- "$root/syncplayer/$file" "$target/syncplayer/$file"
done
install -m 0644 -- "$root/deploy/syncplayer-updates.service" /etc/systemd/system/syncplayer-updates.service
systemctl daemon-reload
systemctl enable syncplayer-updates.service
systemctl restart syncplayer-updates.service
for attempt in {1..10}; do
    if curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8770/api/updates/v1 >/dev/null; then exit 0; fi
    sleep 1
done
exit 1
