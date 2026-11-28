#!/usr/bin/env bash
set -Eeuo pipefail
[[ $EUID == 0 ]] || { echo 'Run with sudo.' >&2; exit 1; }
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
exec 9>/run/lock/syncplayer-update.lock
flock -n 9
configs=(/etc/nginx/conf.d/syncplayer-room.conf /etc/nginx/conf.d/syncplayer-web.conf
         /etc/nginx/conf.d/syncplayer-web-http.conf /etc/nginx/sites-enabled/syncplayer
         /etc/nginx/sites-available/syncplayer /etc/nginx/sites-enabled/syncplayer-web
         /etc/nginx/sites-available/syncplayer-web)
for config in "${configs[@]}"; do
    [[ -f "$config" ]] || continue
    if ! awk '
        /^[[:space:]]*server_name[[:space:]]/ {
            count++
            for (i=2;i<=NF;i++) {
                sub(/;$/, "", $i)
                if ($i != "sync.sculkmc.ir" && $i != "web.sync.sculkmc.ir") bad=1
            }
        }
        END {exit (!count || bad)}
    ' "$config"; then
        echo "Unexpected domains in $config; inspect it before removing it." >&2
        exit 1
    fi
done
if systemctl cat syncplayer.service >/dev/null 2>&1; then
    workdir="$(systemctl show syncplayer.service -p WorkingDirectory --value)"
    case "$workdir" in
        /opt/sync-player|/opt/syncplayer) ;;
        *) echo "Unexpected coordinator directory: $workdir" >&2; exit 1 ;;
    esac
fi

# The voice router also fronts other sites. Restore their original listeners first.
router_running=
if command -v docker >/dev/null; then
    router_running="$(docker inspect -f '{{.State.Running}}' syncplayer-voice-router 2>/dev/null || true)"
fi
if [[ -f /var/lib/syncplayer-voice/installed.json ]] ||
   [[ "$router_running" == true ]] ||
   systemctl is-active --quiet syncplayer-voice.service ||
   [[ -f /etc/nginx/conf.d/00-syncplayer-voice-realip.conf || -f /etc/nginx/conf.d/syncplayer-voice.conf ]]; then
    if [[ ! -f /etc/syncplayer-voice/installation.json || ! -f /var/lib/syncplayer-voice/migrations.json ]]; then
        echo 'Voice routing remains but the migration records are missing. Restore the voice backup before removing the HTTPS router.' >&2
        exit 1
    fi
    python3 "$root/deploy/voice/manage.py" rollback
fi
if [[ -n "${workdir:-}" ]]; then systemctl disable --now syncplayer.service; fi
saved="$(mktemp -d)"
for index in "${!configs[@]}"; do
    config="${configs[index]}"
    if [[ -f "$config" || -L "$config" ]]; then mv -- "$config" "$saved/$index"; fi
done
if command -v nginx >/dev/null &&
   ! { nginx -t && { ! systemctl is-active --quiet nginx || systemctl reload nginx; }; }; then
    for index in "${!configs[@]}"; do
        if [[ -e "$saved/$index" || -L "$saved/$index" ]]; then
            mv -- "$saved/$index" "${configs[index]}"
        fi
    done
    rmdir -- "$saved"
    echo 'Nginx rejected removal; restored the vhost files.' >&2
    exit 1
fi
for index in "${!configs[@]}"; do rm -f -- "$saved/$index"; done
rmdir -- "$saved"
if command -v docker >/dev/null && docker info >/dev/null 2>&1; then
    for name in syncplayer-voice-livekit syncplayer-voice-turn syncplayer-voice-router; do
        label="$(docker inspect -f '{{index .Config.Labels "ir.sculkmc.syncplayer.voice"}}' "$name" 2>/dev/null || true)"
        if [[ "$label" == 1 ]]; then docker rm -f -- "$name"; fi
    done
fi
rm -f -- /etc/systemd/system/syncplayer.service /etc/systemd/system/syncplayer-voice.service \
    /etc/systemd/system/syncplayer-voice-renew.service /etc/systemd/system/syncplayer-voice-renew.timer
systemctl daemon-reload
python3 - <<'PY'
from pathlib import Path
import shutil

paths = (
    '/etc/systemd/system/syncplayer.service.d',
    '/opt/sync-player', '/opt/syncplayer', '/opt/syncplayer-voice', '/etc/syncplayer-voice',
    '/var/lib/syncplayer', '/var/lib/syncplayer-voice', '/var/backups/syncplayer-voice',
    '/var/www/syncplayer-web', '/var/www/syncplayer-acme', '/var/www/syncplayer-voice-acme',
)
for name in paths:
    path = Path(name)
    if path.is_symlink():
        path.unlink()
    elif path.exists():
        if path.resolve() != path:
            raise SystemExit(f'Refusing redirected path: {path}')
        shutil.rmtree(path)
PY
echo 'SyncPlayer services and data removed. Shared Docker, Nginx and system TLS certificates were kept.'
