# Mobile player presentation

## Android 11004: fullscreen and playing-state regressions

The physical-device regression now uses touch input on the visible transport
while video is playing, rather than testing transport only through model calls.
It covers Persian and English, pending-playback cancellation, double-tap seeking,
timeline dragging, landscape rotation, an open More menu beyond the hide timeout,
and fullscreen exit. Native video bounds must agree with Compose and return to
the exact original position and width after exit. The previous build reproduced
a 91px horizontal offset on the POCO; failure evidence is retained in
`qa/mobile-fullscreen-offset-before.txt` and the local PNG of the same name.

The activity now keeps one edge-to-edge window policy throughout its lifetime;
Compose alone applies safe-area padding. Fullscreen changes bar visibility and
requested orientation, without switching decor fitting or cutout policy during
rotation. Configuration changes request fresh insets. This avoids retaining a
landscape cutout inset on the portrait screen after exit.

Pause cancels queued playback as well as currently playing video. Open menus
prevent controls from hiding, and touches restart their idle timer. Fullscreen
exit bypasses rapid-action protection. Subtitle/audio menu text follows the app
language while media direction stays left-to-right. External subtitles are
available directly in the subtitle menu; attaching one after a manual pause
re-enables preparation before rebuilding the media item.

Continuous playback updates prevent Espresso from reaching idle, so the playing
regression drives Compose frames explicitly. Coordinate-based gestures wait for
the physical rotation animation, not just the configuration callback. Captures
from the app's private test directory are cleared before each run to prevent
old images from being mistaken for evidence from a failed run.

Per the updated user requirement, numeric cooldowns apply only to explicit
server requests. Request methods own request: keys for join/create, directory
refresh, admission, permissions, media selection, chat and discrete transport.
Local menus, language, orientation, fullscreen, tracks, mute, volume, brightness,
zoom, subtitle appearance and local resync have no debounce counter or cooldown.
Automatic protocol traffic and polling are exempt. A continuous timeline drag
also stays usable while discrete seek commands are cooling down. Windows and
Android use the same policy, and input paths do not add a second request gate.

Local files and direct video links share a responsive native player. Portrait
uses a fitted video viewport capped at 45% of available body height and a fixed
104dp control dock underneath. Landscape fullscreen uses edge-to-edge video,
safe top controls and a bottom gradient with 16dp extra clearance. Media controls
stay in one row; screens below 360dp combine audio/subtitle track menus.

Fullscreen gestures use physical screen sides in either language: double tap
left/right to seek ten seconds, center to play/pause, vertical drag on the right
to adjust movie volume and on the left to adjust only this window's brightness.
The central 20% does not start a vertical adjustment. Drag distance maps to the
viewport height; brightness stays in 5–100%. Pinching grows the movie around its
center, independently of subtitle rendering. Gesture HUDs never intercept touch.

Fit shows the complete image. Fill preserves aspect ratio and crops the excess.
Manual zoom normally stops at 3x; Fill may need more for an extremely tall source
on a landscape screen. Pinching out from such a Fill preset reduces it smoothly.
Changing source or leaving fullscreen returns to Fit. Rotation preserves the
current viewing state and never changes Android's global auto-rotate preference.
Window brightness and the activity's original orientation are restored on exit;
window brightness is also restored while the app is in the background.

The voice engine, server protocol and room timeline format are unchanged. Local
viewing state is not sent to another member. Shared transport actions still use
the current permission checks and authoritative timeline. Explicit discrete
server requests are protected; local controls and continuous gestures are free.
Live YouTube work remains deferred.

Evidence is recorded in `qa/android-mobile-player.json`, the physical-device
captures named `qa/mobile-*.png`, Android unit-test results and the current signed
release/device reports. The driver uses a local coordinator, two real Android
clients and ranged synthetic video origins; no microphone is opened. Compose
test clocks must advance before reading rendered geometry or taking stable UI
captures. An active gesture animation can instead be captured at a chosen frame.
