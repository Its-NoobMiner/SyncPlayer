#!/usr/bin/env bash
set -Eeuo pipefail
[[ $EUID == 0 ]] || { echo 'Run with sudo.' >&2; exit 1; }
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
target=/opt/sync-player
public_ip=${1:?Usage: sudo bash deploy/install.sh PUBLIC_IPV4 BIND_IPV4 VOICE_DOMAIN TURN_DOMAIN}
bind_ip=${2:?Supply server bind IPv4}
voice_domain=${3:?Supply voice DNS name}
turn_domain=${4:?Supply TURN DNS name}
exec 9>/run/lock/syncplayer-update.lock
flock -n 9
# Coordinator files can be missing while the shared HTTPS router is still healthy.
router=
if command -v docker >/dev/null; then
    router="$(docker inspect -f '{{.State.Running}} {{index .Config.Labels "ir.sculkmc.syncplayer.voice"}}' syncplayer-voice-router 2>/dev/null || true)"
fi
if [[ "$router" == 'true 1' && -r /etc/syncplayer-voice/voice-service.json &&
      -f /etc/syncplayer-voice/installation.json ]] &&
   systemctl cat syncplayer.service >/dev/null 2>&1; then
    target="$(systemctl show syncplayer.service --property=WorkingDirectory --value)"
    case "$target" in /opt/sync-player|/opt/syncplayer) ;; *)
        echo "Unexpected coordinator directory: $target" >&2; exit 1 ;;
    esac
    if [[ -L "$target" || -L "$target/.venv" || -L "$target/syncplayer" ]]; then
        echo 'Refusing a redirected coordinator installation.' >&2
        exit 1
    fi
    if [[ ! -x "$target/.venv/bin/python" || ! -f "$target/syncplayer/server.py" ]]; then
        echo 'Repairing coordinator files; the existing HTTPS and voice routing will stay active.'
        systemctl stop syncplayer.service
        install -d -m 0755 -- "$target"
        cp -a -- "$root/syncplayer" "$target/"
        if [[ ! -x "$target/.venv/bin/python" ]]; then
            if ! dpkg-query -W -f='${Status}' python3-venv 2>/dev/null | grep -q 'install ok installed'; then
                apt-get update
                apt-get install -y python3-venv
            fi
            python3 -m venv "$target/.venv"
        fi
    fi
    if [[ -L /opt/sync-player/voice ]]; then
        echo 'Refusing a redirected voice tool directory.' >&2
        exit 1
    fi
    install -d -m 0755 /opt/sync-player/voice
    for file in manage.py configuration.py turn_check.py image_identity.py; do
        if [[ ! -f "/opt/sync-player/voice/$file" ]]; then
            install -m 0644 "$root/deploy/voice/$file" "/opt/sync-player/voice/$file"
        fi
    done
    flock -u 9
    bash "$root/deploy/update-existing.sh" "$target" syncplayer
    systemctl enable syncplayer.service
    exit
fi
for path in "$target" /opt/syncplayer /etc/systemd/system/syncplayer.service /etc/syncplayer-voice/installation.json /etc/nginx/sites-enabled/syncplayer /etc/nginx/conf.d/syncplayer-room.conf /etc/nginx/conf.d/syncplayer-web.conf /etc/nginx/conf.d/syncplayer-web-http.conf; do
    if [[ -e "$path" || -L "$path" ]]; then
        printf 'Existing or partial installation: %s. Run deploy/uninstall.sh first.\n' "$path" >&2
        exit 1
    fi
done

packages=(python3-venv)
for pair in nginx:nginx certbot:certbot docker:docker.io curl:curl ip:iproute2; do
    command -v "${pair%:*}" >/dev/null || packages+=("${pair#*:}")
done
apt-get update
apt-get install -y "${packages[@]}"
systemctl start docker nginx
getent passwd syncplayer >/dev/null || useradd --system --user-group --home-dir /nonexistent --shell /usr/sbin/nologin syncplayer
install -d -m 0755 -- "$target" /var/www/syncplayer-acme /var/www/syncplayer-web/releases
cp -a -- "$root/syncplayer" "$target/"
python3 -m venv "$target/.venv"
"$target/.venv/bin/python" -m pip install -r "$root/deploy/requirements.txt"
sed 's|/opt/syncplayer|/opt/sync-player|g' "$root/deploy/syncplayer.service" > /etc/systemd/system/syncplayer.service
systemctl daemon-reload

release="/var/www/syncplayer-web/releases/$(date -u +%Y%m%d-%H%M%S)-$$"
cp -a -- "$root/web/dist" "$release"
chmod -R a+rX "$release"
ln -s -- "$release" /var/www/syncplayer-web/current

cat > /etc/nginx/conf.d/syncplayer-web-http.conf <<'NGINX'
# SyncPlayer managed vhost
server {
    listen 80;
    listen [::]:80;
    server_name sync.sculkmc.ir web.sync.sculkmc.ir;
    location ^~ /.well-known/acme-challenge/ {
        root /var/www/syncplayer-acme;
        try_files $uri =404;
    }
    location / { return 308 https://$host$request_uri; }
}
NGINX
nginx -t
systemctl reload nginx
for host in sync.sculkmc.ir web.sync.sculkmc.ir; do
    if [[ ! -r "/etc/letsencrypt/live/$host/fullchain.pem" || ! -r "/etc/letsencrypt/live/$host/privkey.pem" ]]; then
        certbot certonly --non-interactive --agree-tos --register-unsafely-without-email \
            --webroot -w /var/www/syncplayer-acme --cert-name "$host" -d "$host"
    fi
done

cat > /etc/nginx/conf.d/syncplayer-room.conf <<'NGINX'
# SyncPlayer managed vhost
server {
    listen 443 ssl;
    listen [::]:443 ssl;
    server_name sync.sculkmc.ir;
    ssl_certificate /etc/letsencrypt/live/sync.sculkmc.ir/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/sync.sculkmc.ir/privkey.pem;
    location / {
        proxy_pass http://127.0.0.1:8765;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_read_timeout 90s;
    }
}
NGINX
sed 's/listen 127.0.0.1:8443 ssl proxy_protocol;/listen 443 ssl;\n    listen [::]:443 ssl;/' \
    "$root/web/deploy/nginx-web.conf" > /etc/nginx/conf.d/syncplayer-web.conf
nginx -t
systemctl reload nginx
python3 "$root/deploy/voice/manage.py" install --public-ip "$public_ip" --bind-ip "$bind_ip" --voice-domain "$voice_domain" --turn-domain "$turn_domain"
# Reuse the coordinator, voice and web health checks to finish setup.
flock -u 9
bash "$root/deploy/update-existing.sh" "$target" syncplayer
systemctl enable syncplayer.service
