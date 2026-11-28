import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Shapes

Rectangle {
    id: root
    color: "#0D1119"
    property var s: backend.state
    readonly property bool sidebar: true
    property bool shuttingDown: false
    property bool creatingRoom: false
    property bool controlsVisible: true
    property bool localMode: false
    property bool chatTab: false
    property bool isFull: s.fullscreen
    property real videoX: 0
    property real videoY: 0
    property real videoWidth: 1
    property real videoHeight: 1
    onIsFullChanged: Qt.callLater(root.locateVideo)
    readonly property color ink: "#EDF0FA"
    readonly property color muted: "#8F9BB0"
    readonly property color accent: "#B2A1FF"
    readonly property string face: "Vazirmatn"
    component PanelReveal: Item {
        property Item panel
        property var selection
        width: 0
        height: 0
        visible: false
        onSelectionChanged: if (panel && panel.visible && !root.shuttingDown) reveal.restart()
        Connections {
            target: panel
            function onVisibleChanged() {
                if (panel.visible && !root.shuttingDown)
                    reveal.restart()
            }
        }
        ParallelAnimation {
            id: reveal
            NumberAnimation { target: panel; property: "opacity"; from: 0; to: 1; duration: 170; easing.type: Easing.OutCubic }
            NumberAnimation { target: offset; property: "y"; from: 8; to: 0; duration: 220; easing.type: Easing.OutCubic }
        }
        readonly property Translate displacement: Translate { id: offset }
    }
    function tr(key) { let language = s.language; return backend.tr(key); }
    function fa(value) { return s.language === "fa" ? String(value).replace(/[0-9]/g, d => "۰۱۲۳۴۵۶۷۸۹"[d]) : String(value); }
    function clock(t) {
        t = Math.max(0, Math.floor(t || 0));
        return Math.floor(t/3600).toString().padStart(2,"0") + ":" + Math.floor(t%3600/60).toString().padStart(2,"0") + ":" + (t%60).toString().padStart(2,"0");
    }
    function locateVideo() {
        let p = videoWell.mapToItem(root, 1, 1);
        videoX=p.x; videoY=p.y; videoWidth=videoWell.width-2; videoHeight=videoWell.height-2;
        backend.videoGeometry(p.x, p.y, videoWell.width-2, videoWell.height-2);
    }

    component Copy: Text {
        textFormat: Text.PlainText
        color: root.ink; font.family: root.face; font.pixelSize: 14
        horizontalAlignment: s.language === "fa" ? Text.AlignRight : Text.AlignLeft; verticalAlignment: Text.AlignVCenter
        wrapMode: Text.WordWrap
    }
    component Glass: Rectangle {
        radius: 16; border.width: 1; border.color: "#2B3447"
        gradient: Gradient { GradientStop { position: 0; color: "#1B2231" } GradientStop { position: 1; color: "#131A26" } }
        Rectangle { anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 18; rightMargin: 18 } height: 1; color: "#3B435A"; opacity: .45 }
    }
    component Action: Button {
        id: btn
        property bool primary: false
        property bool quiet: false
        property string hint: ""
        implicitHeight: Math.max(44, contentItem.implicitHeight + 16); implicitWidth: Math.ceil(contentItem.implicitWidth + leftPadding + rightPadding)
        hoverEnabled: true
        font.family: root.face; font.pixelSize: 13; font.weight: Font.Medium
        leftPadding: 16; rightPadding: 16
        scale: down ? .985 : 1
        Behavior on scale { NumberAnimation { duration: 90 } }
        Hint { parent: btn; visible: btn.hovered && btn.hint !== ""; text: btn.hint; x: (btn.width-width)/2; y: -height-8 }
        background: Rectangle {
            radius: 11
            gradient: Gradient {
                GradientStop { position: 0; color: btn.primary ? (btn.hovered ? "#C9BCFF" : "#B9A8FF") : btn.down ? "#1B2434" : btn.hovered ? "#2B344A" : btn.quiet ? "#00151C29" : "#20293A"; Behavior on color { ColorAnimation { duration: 150 } } }
                GradientStop { position: 1; color: btn.primary ? (btn.down ? "#9078D8" : "#A28AE9") : btn.down ? "#17202E" : btn.hovered ? "#232C40" : btn.quiet ? "#00151C29" : "#1A2232"; Behavior on color { ColorAnimation { duration: 150 } } }
            }
            border.width: 1; border.color: btn.activeFocus ? "#D2C7FF" : btn.primary ? "#D4C8FF" : btn.hovered ? "#5C547D" : btn.quiet ? "#273143" : "#354057"
            opacity: btn.enabled ? 1 : .4
            Rectangle { anchors.fill: parent; anchors.margins: -3; radius: 14; color: "transparent"; border.width: 2; border.color: "#A994F4"; opacity: btn.enabled && (btn.activeFocus || btn.hovered) ? .13 : 0; Behavior on opacity { NumberAnimation { duration: 130 } } }
            Behavior on border.color { ColorAnimation { duration: 130 } }
        }
        contentItem: Text { text: btn.text; font: btn.font; color: btn.primary ? "#1A1430" : root.ink; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; opacity: btn.enabled ? 1 : .4; wrapMode: Text.WordWrap; elide: Text.ElideNone }
        property bool antiSpamExempt: false
        MouseArea {
            anchors.fill: parent; z: 100; acceptedButtons: Qt.LeftButton
            onPressed: mouse => { if (backend.allowAction("action:"+(btn.objectName || btn.text),btn.antiSpamExempt)) mouse.accepted=false; }
        }

    }
    component Field: TextField {
        id: field
        implicitHeight: root.height < 760 ? 44 : 52; font.family: root.face; font.pixelSize: 14
        color: root.ink; placeholderTextColor: "#68768D"; selectByMouse: true
        leftPadding: 14; rightPadding: 14; topPadding: 0; bottomPadding: 0
        verticalAlignment: TextInput.AlignVCenter
        clip: true
        background: Rectangle {
            radius: 11; color: "#101723"; border.width: 1; border.color: field.activeFocus ? root.accent : "#303B50"
            Rectangle { anchors.fill: parent; anchors.margins: -3; radius: 14; color: "transparent"; border.width: 2; border.color: root.accent; opacity: field.activeFocus ? .13 : 0; Behavior on opacity { NumberAnimation { duration: 120 } } }
            Behavior on border.color { ColorAnimation { duration: 120 } }
        }
    }
    component SlimScroll: ScrollBar {
        policy: ScrollBar.AlwaysOff
        visible: false
        implicitWidth: 6
        contentItem: Rectangle { implicitWidth: 4; implicitHeight: 25; radius: 2; color: "#55748E"; opacity: parent.active ? .9 : .4 }
        background: Rectangle { color: "transparent" }
    }
    component Rule: Rectangle { color: "#2B3548"; height: 1; Layout.fillWidth: true }
    function scrollToMessage(identifier) {
        for(let i=0;i<backend.chat.length;i++)if(backend.chat[i].id===identifier){chatList.positionViewAtIndex(i,ListView.Center);return;}
    }
    Connections { target:backend; function onChatAccepted(value) { if(chatInput.text.trim()===value)chatInput.clear(); } }
    // Header
    RowLayout {
        id: header
        visible: !s.fullscreen
        anchors { top: parent.top; left: parent.left; right: parent.right; topMargin: 18; leftMargin: 24; rightMargin: 24 }
        height: 44
        Rectangle {
            width: 40; height: 40; radius: 12; border.color: "#4D6883"
            gradient: Gradient { GradientStop { position: 0; color: "#2F4B66" } GradientStop { position: 1; color: "#192E43" } }
            Canvas {
                anchors.fill: parent
                onPaint: {
                    let c = getContext("2d"); c.reset(); c.translate(width/2-23,height/2-23); c.strokeStyle = "#8EDCFA"; c.lineWidth = 2.2; c.lineCap="round";
                    c.beginPath(); c.arc(23,23,14,.4,2.7); c.stroke(); c.beginPath(); c.arc(23,23,14,3.55,5.85); c.stroke();
                    c.fillStyle="#D3F3FF"; c.beginPath(); c.moveTo(19,16); c.lineTo(30,23); c.lineTo(19,30); c.closePath(); c.fill();
                }
            }
        }
        ColumnLayout {
            spacing: 0
            Copy { text: "Sync Player"; font.family: "Segoe UI"; font.pixelSize: 23; font.weight: Font.DemiBold; horizontalAlignment: Text.AlignLeft }
        }
        Item { Layout.fillWidth: true }
        IconButton { objectName: "languageButton"; symbol: "globe"; hint: root.tr("switch_language"); implicitWidth: 40; implicitHeight: 40; onClicked: backend.setLanguage(s.language === "fa" ? "en" : "fa") }
        IconButton { objectName: "networkButton"; symbol: "network"; hint: root.tr(s.proxyMode === "system" ? "network_system" : "network_direct") + " · " + root.tr("network_hint"); prominent: s.proxyMode === "system"; implicitWidth: 40; implicitHeight: 40; onClicked: backend.toggleProxyMode() }
        IconButton { objectName: "settingsButton"; symbol: "settings"; hint: root.tr("settings_74a883"); implicitWidth: 40; implicitHeight: 40; onClicked: backend.openSettings() }

    }

    Rectangle {
        anchors.fill: parent; visible: s.fullscreen && !s.fileLoaded; color: "#080B10"; z: 2
        ColumnLayout { anchors.centerIn: parent; spacing: 16
            Copy { text: "Sync Player"; font.pixelSize: 30; Layout.alignment:Qt.AlignHCenter }
            Action { text: root.tr("media_menu"); Layout.alignment:Qt.AlignHCenter; onClicked:backend.showContextMenu() }
        }
    }
    // Room connection form.
    RowLayout {
        id: welcome
        visible: s.room === ""
        anchors { top: header.bottom; bottom: footer.top; left: parent.left; right: parent.right; margins: 40; topMargin: root.height < 760 ? 24 : 38; bottomMargin: root.height < 760 ? 12 : 30 }
        spacing: 18
        layoutDirection: s.language === "fa" ? Qt.RightToLeft : Qt.LeftToRight
        Item { Layout.fillWidth: true }
        Glass {
            objectName: "watchRoomCard"; Layout.preferredWidth: 460; Layout.fillHeight: true; Layout.maximumHeight: 780; Layout.minimumHeight: 220
            Flickable {
                objectName: "welcomeScroll"; acceptedButtons: Qt.NoButton; boundsBehavior: Flickable.StopAtBounds; flickableDirection: Flickable.VerticalFlick
                anchors.fill: parent; anchors.margins: 22; contentHeight: welcomeForm.implicitHeight; clip: true
            ColumnLayout {
                id: welcomeForm; width: parent.width; height: implicitHeight; spacing: 9
                Copy { Layout.fillWidth: true; text: root.tr("watch_room_ce07f8"); font.pixelSize: root.height < 760 ? 21 : 24; font.weight: Font.DemiBold }
                Copy { visible: root.height >= 760; Layout.fillWidth: true; text: root.tr("create_a_room_or_join_with_a_code_652306"); color: root.muted; font.pixelSize: 12 }
                Item { Layout.preferredHeight: 8 }
                Copy { Layout.fillWidth: true; text: root.tr("display_name_2b7f6a"); color: "#BEBEC7"; font.pixelSize: 12 }
                Field { id: nameField; Layout.fillWidth: true; Component.onCompleted: text = root.s.name; onTextEdited: backend.saveName(text); placeholderText: root.tr("your_name_2c6b2e"); horizontalAlignment: s.language === "fa" ? TextInput.AlignRight : TextInput.AlignLeft; maximumLength: 40 }
                RowLayout {
                    layoutDirection: s.language === "fa" ? Qt.RightToLeft : Qt.LeftToRight
                    Layout.fillWidth: true; spacing: 8
                    Action { objectName: "internetModeButton"; Layout.fillWidth: true; implicitHeight: 34; text: root.tr("internet_server_b51361"); primary: !root.localMode; onClicked: root.localMode = false }
                    Action { objectName: "lanModeButton"; Layout.fillWidth: true; implicitHeight: 34; text: root.tr("lan_virtual_network_c58715"); primary: root.localMode; onClicked: root.localMode = true }
                }
                ColumnLayout {
                    id: networkFields
                    visible: !root.localMode || root.creatingRoom
                    Layout.fillWidth: true; spacing: 9
                    transform: networkReveal.displacement
                    PanelReveal { id: networkReveal; panel: networkFields; selection: root.localMode; Layout.maximumHeight: 0 }
                    Copy { Layout.fillWidth: true; text: root.localMode ? root.tr("local_hosting_port_694bb4") : root.tr("server_address_8be897"); color: "#BEBEC7"; font.pixelSize: 12 }
                    Field { visible: !root.localMode; id: urlField; Layout.fillWidth: true; Component.onCompleted: text = root.s.url; placeholderText: "wss://sync.example.com"; font.family: "Segoe UI"; inputMethodHints: Qt.ImhUrlCharactersOnly }
                    Field { id: portField; visible: root.localMode && root.creatingRoom; Layout.fillWidth: true; text: "8765"; maximumLength: 5; font.family: "Segoe UI"; placeholderText: "8765" }
                }
                RowLayout {
                    layoutDirection: s.language === "fa" ? Qt.RightToLeft : Qt.LeftToRight
                    Layout.fillWidth: true; spacing: 6
                    Action { objectName: "joinModeButton"; Layout.fillWidth: true; primary: !root.creatingRoom; text: root.tr("join_mode"); onClicked: root.creatingRoom=false }
                    Action { objectName: "createModeButton"; Layout.fillWidth: true; primary: root.creatingRoom; text: root.tr("create_mode"); onClicked: root.creatingRoom=true }
                }
                ColumnLayout {
                    id: createFields
                    visible: root.creatingRoom; Layout.fillWidth: true; spacing: 9
                    transform: createReveal.displacement
                    PanelReveal { id: createReveal; panel: createFields; selection: root.localMode; Layout.maximumHeight: 0 }
                    Copy { Layout.fillWidth: true; text: root.tr("room_size"); color: root.muted; font.pixelSize: 12 }
                    RowLayout {
                        Layout.fillWidth:true
                        CapacitySlider {objectName:"capacitySlider";Layout.fillWidth:true;value:s.createCapacity;onMoved:backend.roomOptions(Math.round(value),s.createPublic)}
                        Copy {text:root.fa(s.createCapacity);color:root.accent;Layout.preferredWidth:28;horizontalAlignment:Text.AlignHCenter}
                    }
                    Switch {
                        id: publicBox; objectName: "publicRoomSwitch"; Layout.fillWidth: true; implicitHeight: 36
                        checked: s.createPublic; enabled: !root.localMode; text: root.tr("public_room_d522a6")
                        leftPadding: 0; rightPadding: 0
                        onToggled: backend.roomOptions(s.createCapacity,checked)
                        indicator: Rectangle {
                            implicitWidth: 40; implicitHeight: 24; radius: 12
                            x: s.language === "fa" ? publicBox.width-width : 0; y: (publicBox.height-height)/2
                            color: publicBox.checked ? "#8571C8" : "#263047"; border.color: publicBox.checked ? "#C2AEFF" : "#48536D"
                            opacity: publicBox.enabled ? 1 : .4
                            Rectangle { width:18; height:18; radius:9; y:3; x:publicBox.checked ? 19 : 3; color: "#F0EBFF"; Behavior on x { NumberAnimation {duration:110} } }
                        }
                        contentItem: Copy {
                            text: publicBox.text; font.pixelSize: 13
                            leftPadding: s.language === "fa" ? 0 : 52; rightPadding: s.language === "fa" ? 52 : 0
                        }
                    }
                    Copy { Layout.fillWidth: true; text: root.tr(s.createPublic && !root.localMode ? "public_help" : "private_help"); color: root.muted; font.pixelSize: 11 }
                    Action { Layout.fillWidth: true; primary: true; text: root.localMode ? root.tr("host_on_this_device_f16fbf") : root.tr("create_room_948824"); onClicked: root.localMode ? backend.joinLocal(portField.text,nameField.text,true) : backend.join(urlField.text,nameField.text,"",true) }
                }
                RowLayout {
                    id: joinFields
                    objectName: "joinFields"
                    layoutDirection: s.language === "fa" ? Qt.RightToLeft : Qt.LeftToRight
                    visible: !root.creatingRoom; spacing: 10; Layout.fillWidth: true
                    transform: joinReveal.displacement
                    PanelReveal { id: joinReveal; panel: joinFields; selection: root.localMode; Layout.maximumWidth: 0 }
                    Action { text: root.tr("join_fd30fe"); onClicked: root.localMode ? backend.joinLocal(codeField.text, nameField.text, false) : backend.join(urlField.text, nameField.text, codeField.text, false) }
                    Field { id: codeField; Layout.fillWidth: true; placeholderText: root.localMode ? "26.10.20.30:8765" : root.tr("room_code_362c59"); maximumLength: root.localMode ? 64 : 12; horizontalAlignment: TextInput.AlignHCenter; font.letterSpacing: root.localMode ? 0 : 2; onAccepted: root.localMode ? backend.joinLocal(text, nameField.text, false) : backend.join(urlField.text, nameField.text, text, false) }
                }
                Item { Layout.fillHeight: true; Layout.minimumHeight: 2 }
                Copy { Layout.fillWidth: true; text: s.joining ? root.tr("waiting_for_approval_10c573") : ""; color: root.accent; font.pixelSize: 11 }
                Action { antiSpamExempt:true; visible:s.joining; text:root.tr("cancel_join_request"); onClicked:backend.cancelJoin() }
            }
            }
        }
        Glass {
            id: directoryCard
            objectName: "publicRoomCard"; visible: !root.localMode || opacity > 0; enabled: !root.localMode
            Layout.preferredWidth: 330; Layout.fillHeight: true; Layout.maximumHeight: 780
            opacity: root.localMode ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: 170; easing.type: Easing.OutCubic } }
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 20; spacing: 10
                Copy { objectName: "publicRoomsTitle"; Layout.fillWidth: true; text: root.tr("public_rooms_5fefd7"); font.pixelSize: 20 }
                Rectangle {
                    id: recentCard
                    visible: !!s.recentRoom.available; Layout.fillWidth: true; implicitHeight: recentColumn.implicitHeight+20; color: "#25263e"; radius: 12
                    transform: recentReveal.displacement
                    PanelReveal { id: recentReveal; panel: recentCard }
                    ColumnLayout { id: recentColumn; anchors {left:parent.left;right:parent.right;top:parent.top;margins:10}
                        Copy { Layout.fillWidth:true; text: root.tr("recent_room_afd948") + " · " + (s.recentRoom.creator || "") }
                        Copy { Layout.fillWidth:true; text: root.fa(s.recentRoom.count || 0) + " / " + root.fa(s.recentRoom.capacity || 8) }
                        Action { Layout.alignment: s.language === "fa" ? Qt.AlignRight : Qt.AlignLeft; text: s.recentRoom["public"] && !s.recentRoom.founder ? root.tr("request_to_join_dc80ec") : root.tr("rejoin_fb5cde"); enabled: (!s.recentRoom.full || s.recentRoom.founder); onClicked: backend.rejoinRoom() }
                    }
                }
                Copy { visible: s.publicRooms.length===0; Layout.fillWidth: true; text: root.tr("no_public_rooms"); color: root.muted; font.pixelSize:12 }
                ListView {
                    acceptedButtons: Qt.NoButton; boundsBehavior: Flickable.StopAtBounds; flickableDirection: Flickable.VerticalFlick
                    Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 8; model: s.publicRooms
                    delegate: Rectangle {
                        required property var modelData
                        width: ListView.view.width; height: publicRow.implicitHeight+20; color: "#1c2637"; radius: 12
                        ColumnLayout { id: publicRow; anchors {left:parent.left;right:parent.right;top:parent.top;margins:10}
                            Copy { Layout.fillWidth:true; text: modelData.creator; font.weight:Font.Medium }
                            Copy { Layout.fillWidth:true; text: root.fa(modelData.count)+" / "+root.fa(modelData.capacity)+(modelData.ownerReserved ? " · "+root.tr("host_slot_reserved_00e59b") : "") }
                            Action { Layout.alignment: s.language === "fa" ? Qt.AlignRight : Qt.AlignLeft; text: modelData.full ? root.tr("full_008dac") : s.joining && s.pendingRoom===modelData.room ? root.tr("waiting_for_approval_10c573") : root.tr("request_to_join_dc80ec"); enabled: !modelData.full && !(s.joining && s.pendingRoom===modelData.room); onClicked: { backend.join(urlField.text,nameField.text,modelData.room,false); if(!nameField.text.trim())nameField.forceActiveFocus(); } }
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true; layoutDirection: s.language === "fa" ? Qt.RightToLeft : Qt.LeftToRight
                    Action { text: root.tr("refresh_0e9161"); onClicked: backend.refreshRooms(urlField.text,0) }
                    Action { visible:s.directoryMore; text: root.tr("more_d47d7c"); onClicked:backend.refreshRooms(urlField.text,s.directoryPage+1) }
                    Item { Layout.fillWidth: true }
                }
            }
        }
        Item { Layout.fillWidth: true }
    }
    Timer { interval:10000; repeat:true; running:welcome.visible && !root.localMode; triggeredOnStart:true; onTriggered:backend.pollRooms(urlField.text,s.directoryPage) }

    // Room workspace
    ColumnLayout {
        id: workspace
        visible: s.room !== "" && !s.fullscreen
        anchors { top: header.bottom; bottom: footer.top; left: parent.left; right: parent.right; leftMargin: 20; rightMargin: 20; topMargin: 16; bottomMargin: 10 }
        spacing: 14
        Flow {
            Layout.fillWidth: true; Layout.preferredHeight: childrenRect.height; spacing: 6
            Action { antiSpamExempt:true; text: root.tr("leave_fc6e4a"); quiet: true; implicitHeight: 38; onClicked: backend.leave(); hint: root.tr("leave_room_3ab962") }
            IconButton { objectName: "microphoneButton"; symbol: "microphone"; slashed: s.voiceMuted; prominent: !s.voiceMuted; implicitWidth: 38; implicitHeight: 38; hint: !s.canSpeak && s.features ? root.tr("voice_disabled_bad89a") : s.voiceMuted ? root.tr("microphone_off_08aae3") : root.tr("microphone_on_64002f"); enabled: !s.voiceMuted || (s.connected && s.voiceSupported && s.voiceReady && s.canSpeak); onClicked: backend.toggleVoice() }
            IconButton { objectName: "deafenButton"; symbol: "headphones"; slashed: s.voiceDeafened; prominent: s.voiceDeafened; implicitWidth:38; implicitHeight:38; hint:root.tr(s.voiceDeafened ? "undeafen_voice" : "deafen_voice"); enabled:s.connected && s.voiceSupported; onClicked:backend.toggleDeafen() }


        }
        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 14
            ColumnLayout {
                Layout.fillWidth: true; Layout.fillHeight: true; spacing: 0
                Rectangle {
                    id: videoWell
                    Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 180
                    color: "#080B10"; radius: 0; border.color: "#2B3447"
                    MouseArea { anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton; onDoubleClicked: backend.togglePlay(); onClicked: mouse => { if (mouse.button === Qt.RightButton) backend.showContextMenu() }; onWheel: wheel => backend.setVolume(s.volume + (wheel.angleDelta.y > 0 ? 5 : -5)) }
                    onWidthChanged: Qt.callLater(root.locateVideo)
                    onHeightChanged: Qt.callLater(root.locateVideo)
                    onXChanged: Qt.callLater(root.locateVideo)
                    onYChanged: Qt.callLater(root.locateVideo)
                    ColumnLayout {
                        id: emptyMoviePanel
                        visible: !s.fileLoaded && s.mediaMode !== "youtube"
                        anchors.centerIn: parent; width: Math.min(parent.width-50,430); spacing: 16
                        transform: emptyMovieReveal.displacement
                        PanelReveal { id: emptyMovieReveal; panel: emptyMoviePanel; Layout.maximumHeight: 0 }
                        Rectangle {
                            Layout.alignment: Qt.AlignHCenter; width: 76; height: 76; radius: 25; color: "#20283D"; border.color: "#514773"
                            Image { anchors.centerIn: parent; source: "icons/play.svg"; width: 32; height: 32 }
                        }
                        Copy { Layout.fillWidth: true; text: "Sync Player"; horizontalAlignment: Text.AlignHCenter; font.pixelSize: 24; font.weight: Font.DemiBold }
                        Copy { Layout.fillWidth: true; text: root.tr("choose_a_media_file_or_youtube_link_eab7c0"); horizontalAlignment: Text.AlignHCenter; color: root.muted; font.pixelSize: 13; lineHeight: 1.7 }
                        Copy { visible: s.mediaMode === "http"; Layout.fillWidth: true; text: s.streamStatus; color: root.accent; horizontalAlignment: Text.AlignHCenter; font.pixelSize: 12 }
                        Action { objectName: "mediaOpenButton"; Layout.alignment: Qt.AlignHCenter; text: root.tr("media_menu"); primary:true; onClicked: backend.showContextMenu() }
                    }
                }
                Action { visible: Boolean(s.roomLink); Layout.alignment: Qt.AlignHCenter; text: root.tr("open_room_link"); onClicked: backend.openRoomLink() }
                PlayerControls { objectName: "emptyPlayerControls"; visible: !s.fileLoaded && s.mediaMode !== "youtube"; Layout.fillWidth: true; Layout.preferredHeight: visible ? 100 : 0 }
            }

            Glass {
                visible: !s.fullscreen
                Layout.preferredWidth: root.width < 1150 ? 264 : 300; Layout.fillHeight: true
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: root.height < 760 ? 12 : 16; spacing: root.height < 760 ? 6 : 10
                    Copy { Layout.fillWidth: true; text: root.tr("room_911ea8"); font.pixelSize: root.height < 760 ? 16 : 18; font.weight: Font.DemiBold }
                    Copy { visible: root.height >= 760; Layout.fillWidth: true; text: s.connectionMode === "lan" ? (s.hosting ? root.tr("share_your_lan_ip_with_friends_7697ff") : root.tr("connected_to_local_host_d54b05")) : root.tr("share_this_code_with_friends_95dba2"); color: root.muted; font.pixelSize: 10 }
                    Action { implicitHeight: root.height < 760 ? 38 : 48; Layout.fillWidth: true; text: s.connectionMode === "lan" ? root.tr("copy_ip_and_port_2933e1") : s.room + "   ⧉"; font.family: "Segoe UI"; onClicked: backend.copyCode() }
                    Copy { visible: s.connectionMode === "lan"; Layout.fillWidth: true; text: s.lanAddress; font.family: "Segoe UI"; font.pixelSize: 11; wrapMode: Text.WrapAnywhere; color: root.accent }
                    RowLayout {
                        Layout.fillWidth: true; spacing: 6
                        Action { Layout.fillWidth: true; text: root.tr("members_0a7b17") + root.fa(backend.members.length) + " / " + root.fa(s.capacity); implicitHeight: 34; primary: !root.chatTab; onClicked: root.chatTab = false }
                        Action { Layout.fillWidth: true; text: root.tr("chat_b65200") + root.fa(backend.chat.length); implicitHeight: 34; primary: root.chatTab; onClicked: root.chatTab = true }
                    }
                    ListView {
                        id: memberList
                        acceptedButtons: Qt.NoButton; boundsBehavior: Flickable.StopAtBounds; flickableDirection: Flickable.VerticalFlick
                        visible: !root.chatTab
                        transform: membersReveal.displacement
                        PanelReveal { id: membersReveal; panel: memberList }
                        Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: root.height < 760 ? 48 : 100; clip: true; spacing: 8; model: backend.members
                        ScrollBar.vertical: SlimScroll {}
                        delegate: Rectangle {
                            id: memberCard
                            objectName: "memberCard-" + modelData.id
                            required property var modelData
                            width: ListView.view.width; height: s.isOwner && !modelData.owner && s.features ? 112 : 78
                            radius: 12; color: "#1C2636"; border.color: modelData.owner ? "#5B4D7D" : "#303D51"
                            ColumnLayout {
                                anchors.fill: parent; anchors.margins: 10; spacing: 4
                                RowLayout {
                                    Layout.fillWidth: true; spacing: 8
                                    Rectangle { width: 7; height: 7; radius: 4; color: modelData.ready ? "#8DDAC0" : modelData.mismatch ? "#F29E9E" : "#E6BF80" }
                                    Rectangle {
                                        implicitWidth: clientLabel.implicitWidth+12; implicitHeight: 18; radius: 5
                                        color: "#282C43"; border.color: "#414663"
                                        Copy { id: clientLabel; objectName: "memberClient-" + modelData.id; anchors.centerIn: parent; text: modelData.client === "android" ? root.tr("android_6d612a") : modelData.client === "windows" ? root.tr("windows_d59802") : modelData.client === "web" ? root.tr("platform_web") : root.tr("unknown_b764cd"); font.pixelSize: 10; color: "#C7B9FF" }
                                    }
                                    Copy { Layout.fillWidth: true; text: modelData.name + (modelData.temporaryManager ? " · "+root.tr("temporary_manager_e13839") : modelData.owner ? root.tr("host_096771") : ""); elide: Text.ElideRight; maximumLineCount: 1; font.pixelSize: 13 }
                                }
                                Copy { Layout.fillWidth: true; text: (modelData.canControl === false ? root.tr("viewer_678bfa") : root.tr("playback_control_7d3244")) + "  •  " + (modelData.voiceActive ? root.tr("microphone_on_891fd4") : modelData.canSpeak === false ? root.tr("voice_disabled_9cb22b") : root.tr("microphone_off_1bcbbc")); color: modelData.voiceActive ? "#8DDAC0" : root.muted; font.pixelSize: 10 }
                                Copy { Layout.fillWidth: true; text: modelData.mismatch ? root.tr("different_movie_2d0f00") : modelData.ready ? root.tr("ready_to_watch_3b6c8c") : root.tr("not_ready_330010"); color: modelData.ready ? "#8DDAC0" : "#C9AD86"; font.pixelSize: 10 }
                                RowLayout {
                                    visible: s.isOwner && !modelData.owner && s.features
                                    Layout.fillWidth: true; spacing: 5
                                    Action { Layout.fillWidth: true; implicitHeight: 27; font.pixelSize: 10; leftPadding: 5; rightPadding: 5; text: modelData.canControl ? root.tr("revoke_control_c04fa5") : root.tr("grant_control_ab0dbd"); onClicked: backend.setPermissions(modelData.id, !modelData.canControl, modelData.canSpeak) }
                                    Action { Layout.fillWidth: true; implicitHeight: 27; font.pixelSize: 10; leftPadding: 5; rightPadding: 5; text: modelData.canSpeak ? root.tr("disable_voice_100f8f") : root.tr("allow_voice_be0e9a"); onClicked: backend.setPermissions(modelData.id, modelData.canControl, !modelData.canSpeak) }
                                }
                            }
                            MouseArea {
                                anchors.fill: parent
                                acceptedButtons: Qt.RightButton
                                onClicked: mouse => { if (mouse.button === Qt.RightButton) backend.showMemberAudioMenu(modelData.id, modelData.name) }
                            }
                        }
                    }
                    ColumnLayout {
                        id: chatPanel
                        visible: root.chatTab; Layout.fillWidth: true; Layout.fillHeight: true; spacing: 8
                        transform: chatReveal.displacement
                        PanelReveal { id: chatReveal; panel: chatPanel; Layout.maximumHeight: 0 }
                        ListView {
                            boundsBehavior: Flickable.StopAtBounds; flickableDirection: Flickable.VerticalFlick
                            id: chatList; Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: root.height < 760 ? 48 : 100; clip: true; spacing: 8; model: backend.chat
                            ScrollBar.vertical: SlimScroll {}
                            onCountChanged: Qt.callLater(positionViewAtEnd)
                            delegate: Rectangle {
                                required property var modelData
                                width: ListView.view.width-10; height: bubble.implicitHeight+22; radius: 12
                                color: modelData.member === s.memberId ? "#302B49" : "#1D2737"
                                HoverHandler { id:chatHover }
                                MouseArea {
                                    anchors.fill:parent; acceptedButtons:Qt.LeftButton|Qt.RightButton
                                    property real startX; property real startY; property double pressedAt
                                    onPressed:mouse=>{startX=mouse.x;startY=mouse.y;pressedAt=Date.now()}
                                    onReleased:mouse=>{if(mouse.button===Qt.RightButton)backend.showChatMenu(modelData.id);else if(startX-mouse.x>40 && Math.abs(startY-mouse.y)<20 && Date.now()-pressedAt>=350)backend.replyTo(modelData.id)}
                                }
                                Action { z:3; anchors {right:parent.right;top:parent.top;margins:4} visible:chatHover.hovered; text:"↩"; implicitHeight:28; onClicked:backend.replyTo(modelData.id) }

                                ColumnLayout {
                                    id: bubble; anchors { left: parent.left; right: parent.right; top: parent.top; margins: 11 } spacing: 4
                                    Copy { Layout.fillWidth: true; text: modelData.name; color: root.accent; font.pixelSize: 10; elide: Text.ElideRight; maximumLineCount: 1 }
                                    Rectangle {
                                        visible:!!modelData.reply; Layout.fillWidth:true; implicitHeight:quoted.implicitHeight+12; color:"#303246"; radius:7
                                        Copy { id:quoted; anchors {left:parent.left;right:parent.right;top:parent.top;margins:6} text:modelData.reply ? modelData.reply.name+" · "+modelData.reply.text : ""; font.pixelSize:11; maximumLineCount:2; elide:Text.ElideRight }
                                        TapHandler { onTapped:root.scrollToMessage(modelData.reply.id) }
                                    }
                                    Copy { Layout.fillWidth: true; text: modelData.text; font.pixelSize: 12; wrapMode: Text.Wrap }
                                }
                            }
                        }
                        Copy { visible: backend.chat.length === 0; Layout.fillWidth: true; text: root.tr("start_a_conversation_258150"); color: root.muted; font.pixelSize: 11 }
                        Rectangle {
                            visible: !!s.replyTarget.id; Layout.fillWidth:true; implicitHeight:replyPreview.implicitHeight+18; radius:8; color:"#29243d"
                            RowLayout { id:replyPreview; anchors {left:parent.left;right:parent.right;top:parent.top;margins:9}
                                Copy { Layout.fillWidth:true; text:(s.replyTarget.name || "")+" · "+(s.replyTarget.text || ""); maximumLineCount:2; elide:Text.ElideRight }
                                Action { antiSpamExempt:true; text:"×"; onClicked:backend.cancelReply(); implicitHeight:30 }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true; spacing: 6; layoutDirection: Qt.LeftToRight
                            Field { id: chatInput; objectName: "chatInput"; Layout.fillWidth: true; implicitHeight: 44; placeholderText: s.features ? root.tr("your_message_46cc92") : root.tr("server_update_required_4a5a2a"); enabled: s.features && s.connected; maximumLength: 500; horizontalAlignment: s.language === "fa" ? TextInput.AlignRight : TextInput.AlignLeft; onAccepted: { backend.sendChat(text); } }
                            Action { objectName: "sendChatButton"; implicitHeight: 44; text: "➤"; enabled: chatInput.enabled && chatInput.text.trim().length > 0 && !s.chatSending; onClicked: { backend.sendChat(chatInput.text); } hint: root.tr("send_message_93a26b") }
                        }
                    }
                    Action { visible:s.joinRequests.length>0; Layout.fillWidth:true; text:root.tr("join_requests_a1321f") + " ("+root.fa(s.joinRequests.length)+")"; onClicked:backend.showJoinRequests() }
                    Copy { visible:s.ownerReserved; Layout.fillWidth:true; text:root.tr("host_slot_reserved_00e59b"); color:root.muted; font.pixelSize:11 }
                    Rule { visible: s.syncNeedsAttention }
                    Copy { Layout.fillWidth: true; visible: s.syncNeedsAttention; text: root.tr('label_478e2741c2'); color: "#E6BF80"; font.pixelSize: 10 }
                }
            }
        }
    }

    Loader {
        id: youtubeLoader
        z: 5
        active: !root.shuttingDown && s.mediaMode === "youtube" && s.room !== ""
        visible: active
        x: s.fullscreen ? 0 : root.videoX
        y: s.fullscreen ? 0 : root.videoY
        width: s.fullscreen ? root.width : root.videoWidth
        height: s.fullscreen ? root.height : root.videoHeight
        source: "YoutubeWeb.qml"
    }
    RowLayout {
        id: footer
        visible: !s.fullscreen
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 40; rightMargin: 40; bottomMargin: 4 }
        height: 18
        Copy { text: "SYNC PLAYER  /  " + s.version; font.family: "Segoe UI"; font.pixelSize: 9; font.letterSpacing: 1.4; color: "#69819D" }
        Item { Layout.fillWidth: true }
    }
    DropArea { anchors.fill: parent; onDropped: function(drop) { if(drop.hasUrls) backend.dropFile(drop.urls[0]); } }
    Shortcut { sequence: "Space"; context: Qt.ApplicationShortcut; enabled: s.room !== "" && s.mediaMode !== "youtube" && !chatInput.activeFocus; onActivated: if(backend.allowAction("shortcut:Space")) backend.togglePlay() }
    Shortcut { sequence: "Right"; context: Qt.ApplicationShortcut; enabled: s.room !== "" && !chatInput.activeFocus; onActivated: if(backend.allowAction("shortcut:Right")) backend.skip(10) }
    Shortcut { sequence: "Left"; context: Qt.ApplicationShortcut; enabled: s.room !== "" && !chatInput.activeFocus; onActivated: if(backend.allowAction("shortcut:Left")) backend.skip(-10) }
    Shortcut { sequence: "F"; context: Qt.ApplicationShortcut; enabled: s.room !== "" && !chatInput.activeFocus; onActivated: if(backend.allowAction("shortcut:F")) backend.toggleFullscreen() }
    Shortcut { sequence: "Escape"; context: Qt.ApplicationShortcut; enabled: s.fullscreen; onActivated: backend.toggleFullscreen() }
    Shortcut { sequence: "M"; context: Qt.ApplicationShortcut; enabled: s.room !== "" && !chatInput.activeFocus; onActivated: if(backend.allowAction("shortcut:M")) backend.toggleMute() }
    Shortcut { sequence: "Up"; context: Qt.ApplicationShortcut; enabled: s.room !== "" && !chatInput.activeFocus; onActivated: backend.setVolume(s.volume + 5) }
    Shortcut { sequence: "Down"; context: Qt.ApplicationShortcut; enabled: s.room !== "" && !chatInput.activeFocus; onActivated: backend.setVolume(s.volume - 5) }
    Shortcut { sequence: "Ctrl+L"; enabled: s.fileLoaded && !chatInput.activeFocus; onActivated: if(backend.allowAction("shortcut:Ctrl+L")) backend.browseSubtitle() }
    Shortcut { sequence: "Ctrl+O"; onActivated: if(backend.allowAction("shortcut:Ctrl+O")) backend.browse() }
    onWidthChanged: Qt.callLater(root.locateVideo)
    onHeightChanged: Qt.callLater(root.locateVideo)
    Component.onCompleted: Qt.callLater(root.locateVideo)
}

