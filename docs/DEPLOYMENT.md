# Self-hosting SyncPlayer

## Local development coordinator

From the repository root, install the Python project into a virtual environment and run:

```bash
python -m pip install -e .
python -m syncplayer.server --host 127.0.0.1 --port 8765
```

Point a local client at `ws://127.0.0.1:8765`. For production, put the coordinator behind your own TLS reverse proxy, configure a trusted domain and restrict network access appropriately. See the example in `deploy/nginx.conf` and service definitions in `deploy/`.

## Web client

Use Node.js 22+, run `npm ci` and `npm run build` in `web/`, and host the generated static files. Configure a reverse proxy for the coordinator and use the web client's connection settings. Do not commit the generated distribution.

## Voice and production installation

The optional voice stack uses a separate LiveKit/ TURN setup with TLS. See `deploy/voice/README.md` and the digest-pinned image metadata. The existing Ubuntu installer is designed for a particular Linux deployment layout and can modify system services and Nginx routing; review it and back up your own configuration before using it. Supply your own public IPv4, bind IPv4, voice DNS and TURN DNS settings. Do not run example commands verbatim or deploy against someone else's host.

The original prebuilt server bundle is not published here because it was assembled for a specific environment. Source is provided; consult the build and deploy tooling to prepare your own bundle. Never include server backups, TLS keys, signing keys, room tickets or API secrets in a public distribution.
