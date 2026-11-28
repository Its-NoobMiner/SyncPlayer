import QtQuick
import QtQuick.Controls
Slider {
    id: volume
    function tr(key) { let language = backend.state.language; return backend.tr(key); }
    objectName: "volumeSlider"
    from: 0; to: 100; stepSize: 1
    implicitWidth: 90; implicitHeight: 34
    leftPadding: 6; rightPadding: 6; topPadding: 0; bottomPadding: 0
    property real wheelRemainder: 0
    wheelEnabled: false
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.NoButton
        onWheel: wheel => {
            volume.wheelRemainder += wheel.angleDelta.y;
            let ticks = Math.trunc(volume.wheelRemainder / 120);
            if (ticks !== 0) {
                volume.value = Math.max(volume.from, Math.min(volume.to, volume.value + ticks * 5));
                volume.wheelRemainder -= ticks * 120;
                volume.moved();
            }
            wheel.accepted = true;
        }
    }
    focusPolicy: Qt.NoFocus
    touchDragThreshold: 0
    Accessible.name: volume.tr("movie_volume_0bc225")
    background: Rectangle {
        x: volume.leftPadding; y: (volume.height-height)/2
        width: volume.availableWidth; height: 3; radius: 2; color: "#354057"
        Rectangle { width: volume.visualPosition*parent.width; height: parent.height; radius: 2; color: "#a78bfa" }
    }
    handle: Rectangle {
        x: volume.leftPadding+volume.visualPosition*(volume.availableWidth-width)
        y: (volume.height-height)/2
        width: 10; height: 10; radius: 5; color: "#d7c8fc"
    }
}
