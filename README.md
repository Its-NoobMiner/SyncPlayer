<p align="center"><img src="media/syncplayer-cover.jpg" alt="SyncPlayer web player in a watch room on desktop and mobile, showing a mountain lake at dusk" width="100%"></p>

<h1 align="center">SyncPlayer</h1>
<p align="center">Watch movies together with synchronized playback on Windows, Android and the web.</p>
<p align="center">
  <a href="https://web.sync.sculkmc.ir/"><strong>Open web player</strong></a> ·
  <a href="#download"><strong>Download</strong></a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="README.fa.md">فارسی</a>
</p>
<p align="center">
  <a href="https://github.com/Its-NoobMiner/SyncPlayer/releases"><img alt="GitHub releases" src="https://img.shields.io/github/v/release/Its-NoobMiner/SyncPlayer?include_prereleases&amp;label=release&amp;color=795cce"></a>
  <a href="https://github.com/Its-NoobMiner/SyncPlayer/actions/workflows/tests.yml"><img alt="Python tests" src="https://github.com/Its-NoobMiner/SyncPlayer/actions/workflows/tests.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="GPL-3.0-or-later license" src="https://img.shields.io/badge/license-GPL--3.0--or--later-464e7a"></a>
</p>

## Download

| Platform | Files |
| --- | --- |
| Windows x64 · 1.11.0 | [Installer](https://github.com/Its-NoobMiner/SyncPlayer/releases/download/v1.11.0/SyncPlayer-1.11.0-setup-x64.exe) · [Portable](https://github.com/Its-NoobMiner/SyncPlayer/releases/download/v1.11.0/SyncPlayer-1.11.0-portable-x64.exe) |
| Android 8+ · 1.11.2 | [Signed universal APK](https://github.com/Its-NoobMiner/SyncPlayer/releases/download/v1.11.2/SyncPlayer-1.11.2-r11102-universal.apk) · [Android release notes and SHA-256](https://github.com/Its-NoobMiner/SyncPlayer/releases/tag/v1.11.2) |
| Web | [Open in your browser](https://web.sync.sculkmc.ir/) |

> **Android 1.11.2** uses a new signing key. Download the APK and save your settings before uninstalling 1.11.1 or earlier. Uninstalling clears local app data.

## Start a watch room

1. Open SyncPlayer and create a room.
2. Share the room code. Each viewer opens their own copy of the video or a supported direct source.
3. Play, pause or seek from the host's player. Room members follow the same timeline.

| Playback | Watch rooms | Controls |
| --- | --- | --- |
| Local files and supported direct links | Public and private rooms | Audio and subtitle track menus |
| Synchronized play, pause and seek | Text chat and voice | Subtitle colors, outline and shadow |
| Windows, Android and browser clients | Room codes and reconnect | Persian and English interfaces |

## Gallery

<p align="center"><a href="media/web-player.jpg"><img src="media/web-player.jpg" width="100%" alt="Desktop browser room with playback and chat side by side"></a></p>

| Web player · فارسی | Release studio preview |
| --- | --- |
| <a href="media/web-mobile-fa.jpg"><img src="media/web-mobile-fa.jpg" width="235" alt="Mobile browser playback controls in Persian"></a> | <a href="media/release-studio.png"><img src="media/release-studio.png" width="575" alt="Preview dashboard with platform controls, an update alert, and activity history"></a> |
| Room playback and controls on a narrow screen. | Per-platform drafts and bilingual alerts. [Open the site preview](https://web.sync.sculkmc.ir/preview). |

The gallery shows the SyncPlayer interfaces with a demo room and original demo artwork.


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
| [`site-preview/`](site-preview/) | Next.js site and isolated release studio preview |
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
