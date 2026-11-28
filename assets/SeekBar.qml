import QtQuick
import QtQuick.Controls

Slider {
    id: seek
    function tr(key) { let language = backend.state.language; return backend.tr(key); }
    property real duration: 0
    property bool canSeek: false
    property bool scrubbing: false
    property real hoverTime: 0
    // Slider.position is a built-in read-only fractional position; use playhead below.
    property real playhead: 0
    readonly property real trackStart: leftPadding + 6
    readonly property real trackWidth: Math.max(1,availableWidth - 12)
    from: 0; to: Math.max(1,duration)
    enabled: canSeek
    implicitHeight: 30
    leftPadding: 6; rightPadding: 6
    Accessible.name: seek.tr("video_timeline_5d5d06")
    Binding { target: seek; property: "value"; value: seek.playhead; when: !seek.scrubbing; restoreMode: Binding.RestoreNone }
    background: Rectangle {
        x: seek.trackStart; y: seek.topPadding+seek.availableHeight/2-2
        width: seek.trackWidth; height: 4; radius: 2; color: "#354057"
        Rectangle { width: seek.visualPosition*parent.width; height: 4; radius: 2; color: "#B2A1FF" }
    }
    handle: Rectangle {
        x: seek.trackStart+seek.visualPosition*seek.trackWidth-width/2
        y: seek.topPadding+seek.availableHeight/2-6; width: 12; height: 12; radius: 6; color: "#D7C8FC"
        visible: pointer.containsMouse || seek.scrubbing
        Rectangle { anchors.centerIn: parent; width: 20; height: 20; radius: 10; color: "#B2A1FF"; opacity: .14 }
    }
    MouseArea {
        id: pointer; objectName: "seekPointer"; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.LeftButton
        function at(x) { return seek.from + Math.max(0,Math.min(1,(x-seek.trackStart)/seek.trackWidth))*(seek.to-seek.from) }
        onPositionChanged: function(mouse) { seek.hoverTime=at(mouse.x); backend.timelineHover(seek.hoverTime); if (pressed) seek.value=seek.hoverTime }
        onPressed: function(mouse) { seek.scrubbing=true; seek.value=at(mouse.x) }
        onReleased: function(mouse) { let target=at(mouse.x); backend.seekTimeline(target); seek.scrubbing=false }
        onCanceled: seek.scrubbing=false
        onExited: backend.hideTimelineHover()
    }
    onEnabledChanged: if (!enabled) backend.hideTimelineHover()
}
