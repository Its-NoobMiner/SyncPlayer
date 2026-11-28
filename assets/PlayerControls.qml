import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
Rectangle {
    id: root
    function tr(key) { let language = backend.state.language; return backend.tr(key); }
    property var s: backend.state
    readonly property bool interacting: volume.pressed || timeline.scrubbing
    readonly property bool compact: width < 850
    property string timelineName: "timeline"
    readonly property bool canControl: (s.playable || s.mediaMode === "http") && s.clockReady && s.canControl
    color: "#151C2A"
    Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: "#30394D" }
    implicitHeight: 104
    function clock(t) { t=Math.max(0,Math.floor(t||0)); return Math.floor(t/3600).toString().padStart(2,"0")+":"+Math.floor(t%3600/60).toString().padStart(2,"0")+":"+(t%60).toString().padStart(2,"0") }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 10; spacing: 3
        RowLayout {
            Layout.fillWidth: true; spacing: 12
            Text { text: root.clock(timeline.value); color: "#d4d4da"; font.family: "Segoe UI"; font.pixelSize: 11 }
            SeekBar { id: timeline; objectName: root.timelineName; Layout.fillWidth: true; playhead: root.s.timelinePosition; duration: root.s.duration; canSeek: root.canControl }
            Text { text: root.clock(root.s.duration); color: "#96969e"; font.family: "Segoe UI"; font.pixelSize: 11 }
        }
        Item {
            Layout.fillWidth: true; Layout.preferredHeight: 36
            RowLayout {
                anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                IconButton { symbol: "sync"; hint: root.tr("resync_4cfcd6"); enabled: root.s.connected && root.s.playable && root.s.clockReady; onClicked: backend.resyncPlayback() }
            }
            RowLayout {
                anchors.centerIn: parent; spacing: 5
                IconButton { symbol: "back"; hint: root.tr("back_10_seconds_d24f68"); enabled: root.canControl; onClicked: backend.skip(-10) }
                IconButton { symbol: (root.s.playing || (root.s.mediaMode === "http" && root.s.streamAutoResume)) ? "pause" : "play"; prominent: true; hint: root.tr("play_pause_space_972c3b"); enabled: root.canControl; onClicked: backend.togglePlay() }
                IconButton { symbol: "forward"; hint: root.tr("forward_10_seconds_062c7f"); enabled: root.canControl; onClicked: backend.skip(10) }
            }
            RowLayout {
                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                IconButton { objectName: "audioTracksButton"; symbol: "audio"; hint: root.tr("audio_tracks_59d03b"); enabled: root.s.fileLoaded && root.s.mediaMode !== "youtube"; onClicked: backend.showAudioTracks() }
                IconButton { objectName: "subtitleTracksButton"; symbol: "subtitles"; hint: root.tr("subtitle_tracks_fff273"); enabled: root.s.fileLoaded && root.s.mediaMode !== "youtube"; onClicked: backend.showSubtitleTracks() }
                IconButton { objectName: "muteButton"; symbol: "volume"; slashed: root.s.muted || root.s.volume === 0; hint: root.tr("mute_unmute_movie_m_890e99"); onClicked: backend.toggleMute() }
                VolumeSlider {
                    id: volume; Layout.preferredWidth: root.compact ? 70 : 90; Layout.preferredHeight: 34
                    value: root.s.muted ? 0 : root.s.volume; onMoved: backend.setVolume(value)
                }
                IconButton { symbol: "fullscreen"; hint: root.tr("fullscreen_f_672f5f"); onClicked: backend.toggleFullscreen() }
            }
        }
    }
}
