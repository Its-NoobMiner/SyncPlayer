import QtQuick
import QtQuick.Controls
Slider {
    id: slider
    from:2; to:8; stepSize:1; snapMode:Slider.SnapAlways
    implicitHeight:48; leftPadding:8; rightPadding:8
    Accessible.name:backend.tr("capacity_ae65d0")
    background:Item {
        x:slider.leftPadding; width:slider.availableWidth; height:slider.height
        Rectangle {anchors.verticalCenter:parent.verticalCenter;width:parent.width;height:4;radius:2;color:"#354057"}
        Rectangle {anchors.verticalCenter:parent.verticalCenter;width:slider.position*parent.width;height:4;radius:2;color:"#B2A1FF"}
        Repeater {model:7;Rectangle {required property int index;x:index*(parent.width-4)/6;y:(parent.height-4)/2;width:4;height:4;radius:2;color:index<=slider.value-2 ? "#D6CAFF" : "#68748B"}}
    }
    handle:Rectangle {
        x:slider.leftPadding+slider.position*(slider.availableWidth-width);y:(slider.height-height)/2
        width:16;height:16;radius:8;color:slider.pressed ? "#E2D8FF" : "#B2A1FF";border.width:2;border.color:"#E2D8FF"
    }
    WheelHandler {onWheel:event=>{slider.value=Math.max(2,Math.min(8,Math.round(slider.value)+(event.angleDelta.y>0?1:-1)));slider.moved();event.accepted=true}}
}
