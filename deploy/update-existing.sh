#!/usr/bin/env bash
# Update the existing coordinator, web release and voice management tools.
set -Eeuo pipefail
if [[ "${1:-}" == "--help" ]]; then
    printf '%s\n' 'Usage: sudo bash deploy/update-existing.sh [/opt/sync-player] [syncplayer]'
    exit 0
fi
if (( EUID != 0 )); then
    printf '%s\n' 'Run this script with sudo.' >&2
    exit 1
fi
source_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
target="$(realpath -e -- "${1:-/opt/sync-player}")"
service="${2:-syncplayer}"
[[ "$service" =~ ^[a-zA-Z0-9_.@-]+$ ]] || { printf '%s\n' 'Invalid service name.' >&2; exit 1; }
[[ "$target" != / && -d "$target/syncplayer" && -x "$target/.venv/bin/python" ]] || {
    printf '%s\n' 'Existing installation and venv not found.' >&2; exit 1;
}
[[ "$source_root" != "$target" ]] || {
    printf '%s\n' 'Extract this release into a separate staging directory first, not over the live installation.' >&2; exit 1;
}
working_directory="$(systemctl show "$service" --property=WorkingDirectory --value)"
[[ -n "$working_directory" && "$(realpath -e -- "$working_directory")" == "$target" ]] || {
    printf '%s\n' 'Service WorkingDirectory does not match the requested installation.' >&2; exit 1;
}
exec 9>/run/lock/syncplayer-update.lock
flock -n 9
files=(__init__.py server.py protocol.py voice_rtc.py room_store.py room_lobby.py)
for file in "${files[@]}"; do
    [[ -f "$source_root/syncplayer/$file" ]] || { printf 'Missing release file: %s\n' "$file" >&2; exit 1; }
done
python="$target/.venv/bin/python"
if ! "$python" -c 'import websockets, cryptography; assert websockets.__version__ == "15.0.1" and cryptography.__version__ == "46.0.3"' 2>/dev/null; then
    "$python" -m pip install -r "$source_root/deploy/requirements.txt"
fi
# Validate the staged package before stopping any running room.
PYTHONPATH="$source_root" "$python" -B -c 'import syncplayer; from syncplayer.server import SyncServer; print("Staged version:", syncplayer.__version__)'
install -d -m 0700 -- "$target/backups"
backup="$target/backups/server-$(date -u +%Y%m%d-%H%M%S)-$$.tar.gz"
tar -czf "$backup" -C "$target" syncplayer
printf 'Backup: %s\n' "$backup"
web_root=/var/www/syncplayer-web
web_source="$source_root/web/dist"
web_release="$web_root/releases/$(date -u +%Y%m%d-%H%M%S)-$$"
web_previous=
site=
voice_home=/opt/sync-player/voice
legacy_voice_home=/opt/syncplayer-voice
voice_previous="$voice_home"
if [[ ! -f "$voice_home/manage.py" && -f "$legacy_voice_home/manage.py" ]]; then
    voice_previous="$legacy_voice_home"
fi
voice_tools=(manage.py configuration.py turn_check.py image_identity.py)
voice_installed=0
if [[ -d "$voice_previous" && -f /etc/syncplayer-voice/installation.json ]]; then
    voice_installed=1
    tar -czf "$backup.voice" -C "$voice_previous" "${voice_tools[@]}"
fi
if [[ -d "$web_source" ]]; then
    command -v curl >/dev/null
    test -f "$web_source/index.html"
    test -f "$web_source/version.json"
    test -s "$web_source/vendor/ffmpeg/core/ffmpeg-core.wasm"
    # Resolve the existing, enabled SyncPlayer vhost without replacing its TLS or routing.
    site="$(nginx -T 2>/dev/null | "$python" -B "$source_root/deploy/web-vhost.py")"
    cp -p -- "$site" "$backup.nginx"
    web_previous="$(readlink -- "$web_root/current" || true)"
    if [[ -e "$web_root/current" && ! -L "$web_root/current" ]]; then
        echo 'Expected the existing web release to be a symlink.' >&2
        exit 1
    fi
    install -d -m 0755 -- "$web_release"
    cp -a -- "$web_source/." "$web_release/"
    chmod -R a+rX "$web_release"
fi
stopped=0
web_switched=0
site_changed=0
voice_changed=0
rollback() {
    trap - ERR
    set +e
    if (( web_switched )); then
        if [[ -n "$web_previous" ]]; then
            ln -s -- "$web_previous" "$web_root/current.rollback-$$"
            mv -Tf -- "$web_root/current.rollback-$$" "$web_root/current"
        else
            rm -f -- "$web_root/current"
        fi
    fi
    if (( site_changed )); then
        cp -p -- "$backup.nginx" "$site"
        nginx -t && systemctl reload nginx
    fi
    if (( voice_changed )); then
        tar -xzf "$backup.voice" -C "$voice_home"
    fi
    if (( stopped )); then
        systemctl stop "$service"
        tar -xzf "$backup" -C "$target"
        if [[ -f "$backup.sqlite3" ]]; then
            rm -f -- "$state_dir/rooms.sqlite3-wal" "$state_dir/rooms.sqlite3-shm"
            install -m 0600 -o "$service_user" -- "$backup.sqlite3" "$state_dir/rooms.sqlite3"
        fi
        systemctl start "$service"
    fi
    printf 'Update failed. Previous code backup: %s\n' "$backup" >&2
    printf 'Inspect: journalctl -u %s -n 60 --no-pager\n' "$service" >&2
    exit 1
}
trap rollback ERR
systemctl stop "$service"
stopped=1
state_dir="$target/state"
"$python" -B "$source_root/deploy/relocate-data.py" "$target"
service_user="$(systemctl show "$service" --property=User --value)"
service_user="${service_user:-root}"
install -d -m 0700 -o "$service_user" -- "$state_dir"
if [[ -f "$state_dir/rooms.sqlite3" ]]; then
    "$python" -B - "$state_dir/rooms.sqlite3" "$backup.sqlite3" <<'PYDB'
import sqlite3,sys
source=sqlite3.connect(sys.argv[1]);backup=sqlite3.connect(sys.argv[2]);source.backup(backup);backup.close();source.close()
PYDB
fi
unit="${service%.service}.service"
install -d -m 0755 -- "/etc/systemd/system/$unit.d"
printf '%s\n' '[Service]' 'StateDirectory=' "ReadWritePaths=$state_dir" "Environment=SYNCPLAYER_STATE_DIR=$state_dir" > "/etc/systemd/system/$unit.d/room-state.conf"
voice_config=/etc/syncplayer-voice/voice-service.json
if [[ -f "$voice_config" ]]; then
    runuser -u "$service_user" -- test -r "$voice_config"
    printf '%s\n' '[Service]' "Environment=SYNCPLAYER_VOICE_CONFIG=$voice_config" > "/etc/systemd/system/$unit.d/voice.conf"
fi
systemctl daemon-reload
for file in "${files[@]}"; do
    install -m 0644 -- "$source_root/syncplayer/$file" "$target/syncplayer/$file"
done
if [[ -f "$target/syncplayer/voice_wire.py" ]]; then
    rm -- "$target/syncplayer/voice_wire.py"
fi
systemctl start "$service"
# Check the real coordinator protocol without printing room codes or keys.
cd -- "$target"
"$python" -B - <<'PY'
import asyncio, json
from websockets.asyncio.client import connect
async def check():
    for attempt in range(10):
        try:
            async with connect("ws://127.0.0.1:8765",proxy=None,open_timeout=3) as ws:
                await ws.send(json.dumps(dict(v=1,type="join",name="UpgradeCheck",code="",create=True)))
                packet=json.loads(await asyncio.wait_for(ws.recv(),5))
                assert packet.get("type")=="joined", "Room creation failed"
                assert {"permissions","chat"}.issubset(packet.get("capabilities",[]))
                import os
                if os.path.isfile('/etc/syncplayer-voice/voice-service.json'):
                    assert 'webrtc-voice-v1' in packet.get('capabilities',[]), 'Own voice configuration was not loaded'
                print("Room protocol: OK")
                return
        except OSError:
            if attempt==9: raise
            await asyncio.sleep(.3)
asyncio.run(check())
PY
systemctl is-active --quiet "$service"
if (( voice_installed )); then
    install -d -m 0755 "$voice_home"
    voice_changed=1
    for file in "${voice_tools[@]}"; do
        install -m 0644 -- "$source_root/deploy/voice/$file" "$voice_home/$file"
    done
fi
if [[ -n "$site" ]]; then
    bash "$source_root/deploy/install-updates.sh"
    site_changed=1
    "$python" -B "$source_root/deploy/web-vhost.py" "$site"
    nginx -t
    systemctl reload nginx
    ln -s -- "$web_release" "$web_root/current.new-$$"
    mv -Tf -- "$web_root/current.new-$$" "$web_root/current"
    web_switched=1
    # Reload is asynchronous. Old workers can briefly serve the new symlink with the old policy.
    web_url=https://web.sync.sculkmc.ir
    curl_options=(--noproxy '*' --resolve web.sync.sculkmc.ir:443:127.0.0.1 -fsS --max-time 3)
    web_ready=0
    for attempt in {1..12}; do
        if curl "${curl_options[@]}" "$web_url/version.json" | cmp -s - "$web_release/version.json" &&
            web_headers="$(curl "${curl_options[@]}" -D - -o /dev/null "$web_url/vendor/ffmpeg/api/worker.js")" &&
            printf '%s\n' "$web_headers" | grep -Eiq "^content-security-policy:.*script-src[[:blank:]][^;]*'wasm-unsafe-eval'"; then
            web_ready=1
            break
        fi
        sleep 1
    done
    if (( ! web_ready )); then
        printf '%s\n' 'Web health check failed: the expected revision or FFmpeg worker CSP did not appear after reload.' >&2
        false
    fi
    printf 'Web release: %s\n' "$web_release"
fi
if (( voice_installed )); then
    /usr/bin/python3 -B "$source_root/deploy/voice/manage.py" upgrade-images
fi
if (( voice_installed )); then
    for unit_path in /etc/systemd/system/syncplayer-voice.service /etc/systemd/system/syncplayer-voice-renew.service; do
        if [[ -f "$unit_path" ]] && grep -Fq "$legacy_voice_home/manage.py" "$unit_path"; then
            sed -i "s|$legacy_voice_home/manage.py|$voice_home/manage.py|g" "$unit_path"
        fi
    done
    systemctl daemon-reload
fi
trap - ERR
if (( voice_installed )) && [[ -d "$legacy_voice_home" && ! -L "$legacy_voice_home" ]]; then
    for file in "${voice_tools[@]}"; do rm -f -- "$legacy_voice_home/$file"; done
    if [[ -d "$legacy_voice_home/__pycache__" && ! -L "$legacy_voice_home/__pycache__" ]]; then
        for file in "${voice_tools[@]}"; do
            rm -f -- "$legacy_voice_home/__pycache__"/"${file%.py}".*.pyc
        done
        rmdir -- "$legacy_voice_home/__pycache__" 2>/dev/null || true
    fi
    rmdir -- "$legacy_voice_home" 2>/dev/null || true
fi
"$python" -B -c 'import syncplayer; print("Installed version:", syncplayer.__version__)'
printf '%s\n' 'Upgrade complete. Update Windows and Android clients on all devices.'
