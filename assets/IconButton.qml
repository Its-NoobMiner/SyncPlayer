import QtQuick
import QtQuick.Controls
Button {
    id: control
    function tr(key) { let language = backend.state.language; return backend.tr(key); }
    property string symbol: "play"
    property string hint: ""
    property bool prominent: false
    property bool slashed: false
    padding: 0
    leftInset: 0; rightInset: 0; topInset: 0; bottomInset: 0
    implicitWidth: prominent ? 48 : 34
    implicitHeight: 34
    hoverEnabled: true
    focusPolicy: Qt.NoFocus
    Accessible.name: hint
    Hint { parent: control; visible: control.hovered && control.hint !== ""; text: control.hint; x: (control.width-width)/2; y: -height-8 }
    scale: down ? .94 : 1
    Behavior on scale { NumberAnimation { duration: 90 } }
    background: Rectangle {
        radius: 9
        color: control.down ? "#3D3558" : control.hovered ? "#2A3045" : control.prominent ? "#3D315B" : "transparent"
        border.color: control.activeFocus ? "#C1B1FF" : control.hovered ? "#5A5078" : control.prominent ? "#66548C" : "transparent"
        Behavior on color { ColorAnimation { duration: 110 } }
    }
    contentItem: Item {
        width: control.width
        height: control.height
        Image { objectName: "buttonIcon"; anchors.centerIn: parent; width: control.prominent ? 26 : 21; height: width; source: "icons/" + control.symbol + ".svg"; opacity: control.enabled ? 1 : .28 }
        Rectangle {
            objectName: "muteSlash"
            visible: control.slashed
            anchors.centerIn: parent
            width: 27; height: 4; radius: 2; rotation: 45; color: "#151C2A"
            Rectangle { anchors.centerIn: parent; width: 27; height: 2; radius: 1; color: "#E7C8FF" }
        }
    }
    MouseArea {
        anchors.fill: parent; z: 100
        acceptedButtons: Qt.LeftButton
        onPressed: mouse => {
            const safe = (control.symbol === "microphone" || control.symbol === "volume" || control.symbol === "headphones") && !control.slashed;
            const key = "icon:" + (control.objectName || (control.symbol === "play" || control.symbol === "pause" ? "transport" : control.symbol));
            if (backend.allowAction(key,safe)) mouse.accepted = false;
        }
    }

}
