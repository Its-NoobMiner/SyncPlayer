<p align="center"><img src="media/icon.png" width="100" alt="SyncPlayer icon"></p>
<h1 align="center">SyncPlayer</h1>
<p align="center"><strong>Your movie. Your device. One shared moment.</strong></p>
<p align="center">A self-hostable, cross-platform watch-together player for locally owned media and supported direct video sources.</p>
<p align="center">
  <a href="https://github.com/Its-NoobMiner/SyncPlayer/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/Its-NoobMiner/SyncPlayer?label=release&amp;color=7654d9"></a>
  <a href="LICENSE"><img alt="GPL-3.0-or-later" src="https://img.shields.io/badge/license-GPL--3.0--or--later-7654d9"></a>
  <a href="https://github.com/Its-NoobMiner/SyncPlayer/actions/workflows/tests.yml"><img alt="Python tests" src="https://github.com/Its-NoobMiner/SyncPlayer/actions/workflows/tests.yml/badge.svg"></a>
</p>
<p align="center"><a href="https://web.sync.sculkmc.ir/">Open web player</a> &middot; <a href="https://github.com/Its-NoobMiner/SyncPlayer/releases">Download</a> &middot; <a href="#development">Build from source</a> &middot; <a href="README.fa.md">Persian (FA)</a></p>

---

## Why SyncPlayer?

Watching a movie with friends should not require uploading your personal media library to another service. SyncPlayer coordinates the playback of media that participants can access on their own devices. A host controls play, pause and seek; the coordinator distributes room state and clients work to stay synchronized. Direct video sources are also supported where the client can play them.

The project brings together a Python/Qt desktop player, a native Android app, a browser client and a self-hostable WebSocket coordinator. It focuses on cross-device interoperability, accessible bilingual interfaces and keeping room coordination separate from the media itself.

<p align="center"><img src="media/web-lobby.png" width="320" alt="SyncPlayer web player lobby, showing room creation and joining controls"></p>

## Get started

| Platform | Availability |
| :--- | :--- |
| Windows x64 | [Installer](https://github.com/Its-NoobMiner/SyncPlayer/releases/download/v1.10.9/SyncPlayer-1.10.9-setup-x64.exe) ? [Portable executable](https://github.com/Its-NoobMiner/SyncPlayer/releases/download/v1.10.9/SyncPlayer-1.10.9-portable-x64.exe) |
| Android 8+ | [Universal APK](https://github.com/Its-NoobMiner/SyncPlayer/releases/download/v1.10.9/SyncPlayer-1.10.9-r11016-universal.apk) |
| Browser | [Open SyncPlayer](https://web.sync.sculkmc.ir/) |
| Self-hosting | [Coordinator setup and deployment notes](docs/DEPLOYMENT.md) |

1. Open a supported client and create a room.
2. Share the room code with your friends, then each participant opens the media they are authorized to access.
3. The host can play, pause or seek; room members follow the synchronized state.

Use the checksums in the release assets to verify downloads. Install APKs and unsigned or unfamiliar executables only from sources you trust.

## Features

| Playback | Rooms | Experience |
| :--- | :--- | :--- |
| Host-driven play, pause and seek | Private and public rooms | English and Persian UI |
| Timing and drift correction | Join codes and reconnect support | Native Windows and Android clients |
| Local media and supported direct URLs | Text chat and voice infrastructure | Browser-based player |
| Audio tracks and subtitles | Self-hostable coordinator | Subtitle styling and fullscreen controls |

Media support varies by platform, codecs, browser permissions and source availability. SyncPlayer does not grant access to restricted content, bypass DRM or provide a media catalog. Use only material you are entitled to watch.

## Architecture

```mermaid
flowchart LR
    A[Windows client] <-->|Room state| S[WebSocket coordinator]
    B[Android client] <-->|Room state| S
    C[Web client] <-->|Room state| S
    A --- M1[Local media / supported source]
    B --- M2[Local media / supported source]
    C --- M3[Local media / supported source]
    S -.-> V[Optional voice infrastructure]
```

The coordinator handles room membership, playback state and synchronization messages. Clients decode and render media locally when using local files. Voice communication and network sources require additional network services; privacy is not equivalent to anonymity or end-to-end encryption.

## Repository map

| Path | Purpose |
| :--- | :--- |
| [`syncplayer/`](syncplayer/) | Python desktop client, protocol, playback and server |
| [`assets/`](assets/) | Qt/QML UI, fonts, icons and client resources |
| [`android/`](android/) | Kotlin/Compose Android application and tests |
| [`web/`](web/) | Browser client, development/build scripts and tests |
| [`deploy/`](deploy/) | Coordinator and optional voice deployment tooling |
| [`scripts/`](scripts/) | Build, packaging and verification tools |
| [`tests/`](tests/) | Python regression and integration tests |
| [`licenses/`](licenses/) | Third-party licensing and upstream source references |

## Development

**Requirements:** Python 3.11+ recommended, Git; Node.js 22+ for web development, Java 17 and Android SDK for Android. The native desktop build also needs the pinned mpv runtime and Inno Setup for installer generation.

```powershell
git clone https://github.com/Its-NoobMiner/SyncPlayer.git
cd SyncPlayer
py -3.11 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe -m pytest -q
```

### Run the coordinator locally

```bash
python -m pip install -e .
python -m syncplayer.server --host 127.0.0.1 --port 8765
```

For remote access, configure your own trusted TLS endpoint and review [deployment notes](docs/DEPLOYMENT.md). Do not expose development services or publish production keys.

### Native Windows client

```powershell
.venv/Scripts/python.exe scripts/fetch_runtime.py
.venv/Scripts/python.exe run_player.py
```

For packaging, review `scripts/build_windows.ps1` and `SyncPlayer.spec`; full release validation additionally requires local media fixtures, the pinned runtime and platform tooling.

### Android

Follow the [Android development guide](android/README.md) for SDK setup, debug builds and device tests. Production signing credentials must stay outside the repository. Contributors can use debug builds.

### Browser client

```bash
cd web
npm ci
npm run dev
# http://127.0.0.1:4173
npm run build
```

Configure the web client to connect to your own coordinator. The generated `web/dist/` is not committed.

## Quality and maintenance

The project includes automated tests for playback timing, room membership and reconnects, protocol validation, TLS and connection diagnostics, subtitles, voice configuration, release packaging and more. See the [CI workflow](.github/workflows/tests.yml) and [contributing guide](CONTRIBUTING.md). Hardware, browser and external media-service checks require their own environments; passing Python tests alone does not certify every platform.

## Contributing

Issues and pull requests are welcome. Good contributions include cross-platform bug reports, protocol tests, documentation, accessibility improvements, translations and build reproducibility. Read [CONTRIBUTING.md](CONTRIBUTING.md), and use [SECURITY.md](SECURITY.md) for vulnerabilities. Please avoid posting media files, account data, connection tickets or private server settings in public issues.

## License

SyncPlayer's original source is available under the [GNU General Public License v3.0 or later](LICENSE). Third-party libraries, fonts and other resources retain their respective licenses; see [`licenses/`](licenses/), [`web/vendor/`](web/vendor/) and the [voice dependency notices](deploy/voice/THIRD-PARTY-NOTICES.txt). This project is independent and is not affiliated with third-party media platforms.
