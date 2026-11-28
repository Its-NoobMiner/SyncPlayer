#!/usr/bin/env bash
# Install/update only the static SyncPlayer Web site. Existing room coordinator,
# LiveKit, TURN and unrelated Nginx sites are never replaced or restarted.
# Usage: sudo bash install-from-zip.sh /root/SyncPlayer-Web-Deploy.zip [domain]
set -Eeuo pipefail

ZIP="${1:-/root/SyncPlayer-Web-Deploy.zip}"
DOMAIN="${2:-web.sync.sculkmc.ir}"
BASE=/var/www/syncplayer-web
ACME="$BASE/acme"
HTTP_CONF=/etc/nginx/conf.d/syncplayer-web-http.conf
HTTPS_CONF=/etc/nginx/conf.d/syncplayer-web.conf

if (( EUID != 0 )); then echo 'Run as root using sudo.' >&2; exit 1; fi
if [[ ! "$DOMAIN" =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*[a-zA-Z0-9]$ ]]; then
  echo 'Invalid domain name.' >&2; exit 1
fi
[[ -f "$ZIP" ]] || { echo "Missing archive: $ZIP" >&2; exit 1; }
for program in unzip nginx systemctl curl; do
  command -v "$program" >/dev/null || { echo "Missing command: $program" >&2; exit 1; }
done
nginx -t

# The existing SNI frontend owns public TCP 443; HTTPS is on loopback 8443,
# with PROXY protocol v2. A stock public :443 vhost would break that design.
nginx -T 2>&1 | awk '/listen/ && /8443/ && /ssl/ && /proxy_protocol/ { found=1 } END { exit !found }' || {
  echo 'Existing Nginx does not advertise the expected 8443 ssl proxy_protocol listener; stopping without changes.' >&2
  exit 1
}

TEMP="$(mktemp -d /root/syncplayer-web-install.XXXXXXXX)"
PREVIOUS=''
if [[ -L "$BASE/current" ]]; then PREVIOUS="$(readlink -f "$BASE/current")"; fi
HAS_PREVIOUS=0
[[ -n "$PREVIOUS" ]] && HAS_PREVIOUS=1
HTTP_OLD=0
HTTPS_OLD=0
[[ -f "$HTTP_CONF" ]] && HTTP_OLD=1
[[ -f "$HTTPS_CONF" ]] && HTTPS_OLD=1
STAGED=0
RESTORE_CONFIG=0
SUCCESS=0

cleanup() {
  result=$?
  trap - EXIT
  if (( ! SUCCESS && STAGED )); then
    echo 'Install did not finish; restoring previous web release and Nginx config.' >&2
    if (( HAS_PREVIOUS )); then
      ln -sfn "$PREVIOUS" "$BASE/current.restore"
      mv -Tf "$BASE/current.restore" "$BASE/current"
    else
      rm -f "$BASE/current"
    fi
    if (( RESTORE_CONFIG )); then
      if (( HTTP_OLD )); then cp -a "$TEMP/http-old.conf" "$HTTP_CONF"; else rm -f "$HTTP_CONF"; fi
      if (( HTTPS_OLD )); then cp -a "$TEMP/https-old.conf" "$HTTPS_CONF"; else rm -f "$HTTPS_CONF"; fi
      if nginx -t >/dev/null 2>&1; then systemctl reload nginx || true; fi
    fi
  fi
  rm -rf -- "$TEMP"
  exit "$result"
}
trap cleanup EXIT

unzip -q "$ZIP" -d "$TEMP"
[[ -f "$TEMP/syncplayer-web-dist/index.html" ]] || { echo 'Web build not found in archive.' >&2; exit 1; }
[[ -f "$TEMP/syncplayer-web-dist/vendor/livekit-client.js" ]] || { echo 'LiveKit bundle is missing.' >&2; exit 1; }
[[ -f "$TEMP/deploy/nginx-web.conf" && -f "$TEMP/deploy/install-or-update.sh" ]] || {
  echo 'Deployment scripts missing in ZIP.' >&2; exit 1
}

# Don't overwrite a different administrator's vhosts.
for config in "$HTTP_CONF" "$HTTPS_CONF"; do
  if [[ -f "$config" ]] && ! grep -q '# SyncPlayer Web managed vhost' "$config"; then
    echo "The Nginx file exists and is not ours: $config" >&2
    exit 1
  fi
done

if (( HTTP_OLD )); then cp -a "$HTTP_CONF" "$TEMP/http-old.conf"; fi
if (( HTTPS_OLD )); then cp -a "$HTTPS_CONF" "$TEMP/https-old.conf"; fi

TAG="web-$(date -u +%Y%m%dT%H%M%SZ)-$$"
echo "Installing SyncPlayer Web: $TAG"
bash "$TEMP/deploy/install-or-update.sh" "$TEMP/syncplayer-web-dist" "$TAG"
STAGED=1
install -d -m 0755 "$ACME/.well-known/acme-challenge"

if [[ ! -f "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" || ! -f "/etc/letsencrypt/live/$DOMAIN/privkey.pem" ]]; then
  command -v certbot >/dev/null || {
    echo 'No TLS certificate found and certbot is not installed. Install certbot and rerun this command.' >&2
    exit 1
  }
  # A new named HTTP vhost is necessary only for an initial HTTP-01 challenge.
  # It does not replace the default site or any existing HTTP location.
  cat > "$TEMP/http-new.conf" <<EOF
# SyncPlayer Web managed vhost
server {
    listen 80;
    server_name $DOMAIN;
    location /.well-known/acme-challenge/ {
        root $ACME;
        try_files \$uri =404;
    }
    location / { return 308 https://\$host\$request_uri; }
}
EOF
  RESTORE_CONFIG=1
  install -m 0644 "$TEMP/http-new.conf" "$HTTP_CONF"
  nginx -t
  systemctl reload nginx
  echo 'Requesting a certificate via HTTP-01; DNS and public TCP 80 must reach this server.'
  certbot certonly --webroot --webroot-path "$ACME" --non-interactive --agree-tos --register-unsafely-without-email -d "$DOMAIN"
fi

[[ -s "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" && -s "/etc/letsencrypt/live/$DOMAIN/privkey.pem" ]] || {
  echo "TLS certificate for $DOMAIN is unavailable." >&2; exit 1
}

# Install the HTTP vhost for future unattended certificate renewal too.
cat > "$TEMP/http-new.conf" <<EOF
# SyncPlayer Web managed vhost
server {
    listen 80;
    server_name $DOMAIN;
    location /.well-known/acme-challenge/ {
        root $ACME;
        try_files \$uri =404;
    }
    location / { return 308 https://\$host\$request_uri; }
}
EOF
RESTORE_CONFIG=1
install -m 0644 "$TEMP/http-new.conf" "$HTTP_CONF"
{
  printf '%s\n' '# SyncPlayer Web managed vhost'
  sed "s/web\.sync\.sculkmc\.ir/$DOMAIN/g" "$TEMP/deploy/nginx-web.conf"
} > "$TEMP/https-new.conf"
install -m 0644 "$TEMP/https-new.conf" "$HTTPS_CONF"
nginx -t
systemctl reload nginx

# Certbot normally includes a renewal timer. Add only a scoped deploy hook;
# reload Nginx when this certificate is renewed, preserving active connections.
HOOK=/etc/letsencrypt/renewal-hooks/deploy/syncplayer-web-nginx.sh
if [[ ! -e "$HOOK" ]]; then
  install -d -m 0755 "$(dirname "$HOOK")"
  cat > "$HOOK" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
nginx -t
systemctl reload nginx
EOF
  chmod 0755 "$HOOK"
fi

SUCCESS=1
echo "Web release installed: $BASE/current -> $(readlink -f "$BASE/current")"
echo "Nginx: OK; new vhosts: $HTTP_CONF and $HTTPS_CONF"
echo "Expected address: https://$DOMAIN/"
echo "Verify public DNS/SNI routing and browser WSS: wss://$DOMAIN/ws"
echo 'Existing LiveKit, TURN, coordinator and other Nginx vhosts were not replaced.'
