import QtQuick
import QtQuick.Controls
ToolTip {
    id: tip
    function tr(key) { let language = backend.state.language; return backend.tr(key); }
    delay: 450
    timeout: 4500
    padding: 10
    popupType: Popup.Window
    font.family: "Vazirmatn"
    font.pixelSize: 11
    background: Rectangle { color: "#202A3B"; border.color: "#4A5670"; radius: 8 }
    contentItem: Text { text: tip.text; color: "#EEF0FB"; font: tip.font; textFormat: Text.PlainText; horizontalAlignment: Text.AlignHCenter }
}
