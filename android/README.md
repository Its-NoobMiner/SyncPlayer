# Sync Player Android 1.10.0

Android 8+; Kotlin/Compose, Media3 1.8.0, NextLib FFmpeg audio, official YouTube WebView,
official LiveKit Android/WebRTC with the self-hosted SFU and TURN. Microphone
capture requires the user action. Incoming voice
continues in a media-playback foreground service; enabling capture upgrades it
to a microphone foreground service.
Device-validation status is recorded in qa/android-release.json. Builds without a
passing physical-device interop run remain experimental. Live microphone quality
and YouTube playback are separate checks; YouTube live testing is deferred.

From the project root on Windows with the Python environment installed:

```powershell
scripts/setup_android.ps1 -WithEmulator
.venv/Scripts/python.exe scripts/android_gradle.py :app:assembleDebug :app:assembleDebugAndroidTest :app:testDebugUnitTest :app:lintDebug
```

Debug builds use the isolated application ID ir.sculkmc.syncplayer.qa and do not
replace production settings. Install both debug APKs on an emulator or authorized
USB device, set SYNCPLAYER_ADB_SERIAL to its adb serial, then run
`scripts/verify_android_interop.py`. It hosts synthetic ranged media and a real Windows
mpv room, and checks Windows↔Android and two Android
players, seek, pause/resume, and two audio tracks. Microphone capture is not enabled.
Physical USB tests reverse only their temporary TCP room/media ports and remove
them afterwards. Results are in `qa/android-interop.json`. Live voice has separate WebRTC checks.

`scripts/build_android.py` builds/lints/tests release and checks the APK signature,
then writes the signed APK to `dist/` using the versioned filename emitted by Gradle.
The universal APK supports ARM64, ARMv7 and x86-64. Signing key and generated password are in
`%USERPROFILE%/.syncplayer/android-release.jks` and `android-signing.json`, outside
the project and all source archives. Back up both privately to sign future updates.
No passwords appear in command arguments. Uninstalling the app clears app-owned data;
selected movies stay in their original storage and are never deleted by the app.

Personal file/URL is private. Shared media info contains duration, size and video
metadata; matching accepts equal displayed HH:MM:SS duration only.
Equal byte size never accepts a different running time. Filenames and sample hashes do not
block playback. This explicitly allows different encodes and does not prove equal content.

## Upstream source and notices

The application is GPL-3.0; APK assets contain license notices. NextLib
`io.github.anilbeesetti:nextlib-media3ext:1.7.1-0.9.0` is GPL-3.0 and its corresponding
native source/build scripts are at https://github.com/anilbeesetti/nextlib/tree/0.9.0
(Media3 FFmpeg extension). Google Media3 and AndroidX, OkHttp and Kotlin coroutines are Apache-2.0.
Vazirmatn is SIL OFL. SDKs, build caches, native source downloads and private keys are
excluded from the reviewable source ZIP.

## Lobby layout
The watch-room card switches between Join with a code and Make a room. Creation alone shows seven capacity choices (2–8) and the public-room switch. A separate public-directory card stacks below the form on phones and sits alongside it at widths of 700 dp or more. Form drafts and selected mode survive rotation.
# Mobile player controls

Portrait keeps the movie above a single row of controls. In fullscreen, swipe up
or down on the right for movie volume and on the left for this window's brightness.
Double tap the sides to seek ten seconds; double tap the center to play or pause.
Use the top rotation button even when Android rotation is locked. Fit/Fill and
two-finger zoom preserve picture proportions. Voice controls sit beside language.
See `docs/MOBILE-PLAYER-1.10.md` for behavior and physical-device validation.

Rapid-request protection applies to actions that send explicit server requests.
Local controls, menus, language, fullscreen/rotation, volume, zoom and subtitle
appearance never trigger a cooldown. Continuous input and automatic polling are
exempt; closing, canceling and silencing remain immediate.

