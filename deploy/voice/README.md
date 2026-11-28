# Sync Player 1.10 — own voice infrastructure, phase 1

This is the server foundation, not the finished 1.10 client release. It installs
dedicated LiveKit, coturn and TLS routing. It does not update the existing room
coordinator, Windows program or Android app. Older clients continue to use their
previous voice path until the client migration is delivered.

## Install on your own server

- Ubuntu 22.04 x86_64, existing working Docker and Nginx.
- Supply your own public IPv4 address and the private IPv4 address of your server.
- Direct A records `voice.example.com` and `turn.example.com` point to the
  public IP. No CDN or HTTP proxy in front of those names.
- Forward TCP 8781, UDP 8782, UDP 13478, UDP 55000–55063 to the private server,
  with identical outside/inside ports. Existing TCP 80/443 forwards remain.
- If UFW is enabled, allow those same ports there too. The installer does not
  rewrite existing firewall or router rules.
- Upload `SyncPlayer-Voice-Server.zip` to `/root` and run the single line in
  `INSTALL-COMMAND.txt`. Replace the example addresses and DNS names with your own before running. Review the installer and back up your existing configuration first.

Image files are included, digest-pinned and checked before use. No Docker pull,
apt install, GitHub, public STUN, external Redis or LiveKit Cloud is involved in
starting the voice services. Certificate issuance/renewal contacts Let's Encrypt;
this is setup/maintenance, not call traffic. Runtime TLS verification remains on.
Existing HTTPS must work on port 80 for the certificate HTTP challenge. Valid
certificates are needed even when international access is unavailable.

Installer revision 2 supports both the classic Docker image store and Docker
29's containerd store. The pinned config digest is verified against the archive;
the loaded image's complete ordered layer list and runtime configuration must
also match. Only then is Docker's local immutable ID used for execution.
The small `SyncPlayer-Voice-Fix.zip` applies this correction to the original
uploaded offline bundle; the large image archives do not need to change.

## What changes

- Independent containers named `syncplayer-voice-livekit`, `-turn`, `-router`.
  Existing mediasoup/TeamSpeak/coturn containers/services are not stopped.
- LiveKit API is loopback-only TCP 8780; ICE uses TCP 8781 and UDP 8782.
- Our coturn uses UDP/TCP 13478, internal PROXY port 13479 and UDP relay range
  55000–55063. TLS terminates on our loopback frontend 15443.
- The SNI router owns public TCP 443. `turn.example.com` reaches TURN; other
  HTTPS traffic reaches the original Nginx, preserving the original client IP
  with PROXY protocol v2. Nginx HTTPS listeners move to loopback port 8443.
- New HTTPS sites added later must also listen on loopback 8443 with
  `ssl proxy_protocol`; public 443 belongs to this router. Existing HTTP 80 and
  other application ports remain in place.
- Only microphone publishing will be authorized by the application. This phase
  has no room tokens or active app sessions, and does not record calls.

Private files/keys are generated only on the server under
`/etc/syncplayer-voice`. The application authorizer configuration is
`voice-service.json`; do not paste it into chat or include it in source backups.
The original Nginx files are backed up under `/var/backups/syncplayer-voice`.

## Verify and recover

Readiness waits independently for LiveKit, trusted voice HTTPS, authenticated
TURN/UDP and authenticated TURN/TLS. A detached container being started does not
mean its listener is ready. Persistent failures identify the failing stage;
before rollback, our three containers' state and recent logs are saved privately
in `/var/lib/syncplayer-voice/last-install-error.log`, with known credentials and
JWT tokens redacted. These diagnostics survive removal of failed containers.

`sudo python3 /opt/sync-player/voice/manage.py check`

This verifies trusted HTTPS and authenticated TURN allocations on UDP and
TLS 443. It sends no audio. These local checks do not prove the router forwards
are reachable from other networks; that is checked in the next stage.

`sudo python3 /opt/sync-player/voice/manage.py rollback`

This restores the original HTTPS listeners and removes only our voice routing
services. It refuses to overwrite Nginx files changed since installation.
Room data, other services, credentials and certificate backups remain available.

The daily `syncplayer-voice-renew.timer` checks our certificate. When it changes,
HAProxy reloads gracefully rather than restarting every day. No valid certificate
is discarded during an international outage.

## Verified locally

Certificate challenges use `/var/www/syncplayer-voice-acme`, outside the private
state directory. Both domains are checked through the local unprivileged Nginx
worker before requesting a certificate.
The local check waits up to 15 seconds per domain for a graceful Nginx reload;
an old worker's transient 404 does not immediately abort installation. A
persistent failure reports whether the voice ACME route answered and sends no
CA request. Probe files are removed on success and failure.
First issuance checks the staging CA before production, using separate
certificate directories; staging certificates
are never installed for voice. CA failure output includes domain/challenge
details. Logs persist in `/etc/syncplayer-voice/letsencrypt-staging/logs/` or
`/etc/syncplayer-voice/letsencrypt/logs/`. Public DNS and inbound port 80 must still
work for the CA; the local check alone does not prove public reachability.

Actual offline image loading/execution; LiveKit; existing HTTPS and new voice
HTTPS; TLS SNI routing; preservation of a distinct PROXY v2 client address;
authenticated TURN/UDP and certificate-verified TURN/TLS; installer failures and
rollback; repeat installation and preservation of credentials on retry.

Not yet certified here: this server's public NAT reachability, the final app
integration, 8-person impaired-network calls, fresh-client international outage
behavior, or the listening test with the user and friend.

In the unified Ubuntu installer, voice tools are in /opt/sync-player/voice, with
private configuration, state and backups in its config, state and backups
subdirectories. Existing Nginx references and Docker mounts continue to use
compatibility symlinks. The ACME webroot remains public under /var/www.
