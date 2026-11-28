import QtQuick

Rectangle {
    id: translatedControl
    function tr(key) { let language = backend.state.language; return backend.tr(key); }
    color: "transparent"
    readonly property alias interacting: controls.interacting
    PlayerControls {
        id: controls
        enabled: backend.state.fullscreenControls
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.fill: parent
        timelineName: "fullscreenTimeline"
    }
}
