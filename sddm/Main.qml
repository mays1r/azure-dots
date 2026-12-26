import QtQuick
import QtQuick.Controls.Basic

Rectangle {
    id: root
    color: "#071932"
    readonly property bool small: height < 625 || width < 650
    readonly property bool narrow: width < 700
    readonly property real inset: Math.max(14, Math.min(60, width * .04, height * .055))
    readonly property color ice: "#a1dfff"
    readonly property string face: "Inter"
    property date now: new Date()
    property bool manual: false
    property bool pending: false
    property string failure: ""
    property string operation: ""
    readonly property bool typed: manual || users.count === 0
    readonly property string account: typed ? login.text.trim() : users.currentText
    readonly property bool layouts: keyboard.enabled && keyboard.layouts.length > 0
    readonly property var layout: layouts ? keyboard.layouts[keyboard.currentLayout] : null

    function focusInput() {
        if (typed && login.text.length === 0) login.forceActiveFocus()
        else secret.forceActiveFocus()
    }
    function reset() {
        secret.clear()
        failure = ""
        focusInput()
    }
    function submit() {
        if (pending || confirm.visible) return
        if (!account) { focusInput(); return }
        if (sessions.currentIndex < 0) { failure = "Нет доступных сеансов"; return }
        pending = true
        failure = ""
        sddm.login(account, secret.text, sessions.currentIndex)
        secret.clear()
    }
    function ask(kind) {
        operation = kind
        secret.clear()
        confirm.open()
        powerChoices.itemAt(0).forceActiveFocus()
    }
    Component.onCompleted: Qt.callLater(focusInput)
    Timer { interval: 1000; repeat: true; running: true; onTriggered: {
        let t = new Date()
        if (t.getTime() - root.now.getTime() > 59000 || t.getMinutes() !== root.now.getMinutes()) root.now=t
    } }
    Connections {
        target: sddm
        function onLoginFailed() {
            root.pending = false
            root.reset()
            root.failure = "Не удалось войти. Проверьте имя и пароль."
        }
        function onLoginSucceeded() { secret.clear(); root.pending = true }
    }
    Image {
        anchors.fill: parent
        source: "night.png"
        fillMode: Image.PreserveAspectCrop
        horizontalAlignment: root.narrow ? Image.AlignRight : Image.AlignHCenter
        smooth: true
    }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: root.narrow ? "#aa04152c" : "#44061633" }
            GradientStop { position: 1; color: root.narrow ? "#5903142c" : "transparent" }
        }
    }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.76; color: "transparent" }
            GradientStop { position: 1; color: "#a0021026" }
        }
    }

    component Caption: Text {
        font.family: root.face
        font.pixelSize: 16
        color: "#f3f9ff"
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    component Glass: Rectangle {
        radius: height / 2
        color: "#b0102542"
        border.color: "#45c8e7ff"
    }
    component Key: Button {
        id: key
        property string symbol
        property string hint
        property bool bright: false
        width: root.small ? 38 : 46
        height: width
        Accessible.name: hint
        hoverEnabled: true
        ToolTip.text: hint
        ToolTip.visible: hovered && hint !== ""
        ToolTip.delay: 450
        Keys.onReturnPressed: clicked()
        background: Glass {
            color: key.bright ? (key.hovered ? "#c3ebff" : root.ice) : (key.hovered ? "#bd34567d" : "#b0102542")
            border.color: key.visualFocus ? "#ffffff" : "#45c8e7ff"
            border.width: key.visualFocus ? 2 : 1
            Behavior on color { ColorAnimation { duration: 140 } }
        }
        contentItem: Item {
            Glyph {
                anchors.centerIn: parent
                symbol: key.symbol
                ink: key.bright ? "#072244" : "#ebf7ff"
            }
        }
    }
    component Picker: ComboBox {
        id: pick
        property bool upwards: false
        property bool person: false
        textRole: "name"
        hoverEnabled: true
        enabled: !root.pending && count > 0
        height: person ? 54 : (root.small ? 38 : 46)
        leftPadding: person ? 60 : 45
        rightPadding: 34
        background: Glass {
            color: pick.person && !pick.hovered ? "transparent" : (pick.hovered ? "#c72c4c72" : "#bb102542")
            border.color: pick.visualFocus ? root.ice : (pick.person ? "transparent" : "#45c8e7ff")
            radius: pick.person ? 15 : height/2
        }
        indicator: Glyph {
            x: parent.width-30; y: (parent.height-height)/2
            width: 17; height: 17; symbol: "down"; ink: "#c2dcf5"
            rotation: pick.upwards !== pick.popup.visible ? 180 : 0
        }
        Glyph {
            visible: !pick.person
            x: 16; anchors.verticalCenter: parent.verticalCenter
            symbol: "display"; ink: root.ice; width: 19; height: 19
        }
        Rectangle {
            visible: pick.person
            anchors.verticalCenter: parent.verticalCenter
            x: 3; width: 44; height: 44; radius: 22
            border.color: "#70daf3ff"
            gradient: Gradient {
                GradientStop {position: 0; color:"#85d7ff"}
                GradientStop {position: 1; color:"#6493eb"}
            }
            Caption {
                anchors.centerIn: parent
                text: pick.currentText.slice(0,1).toUpperCase()
                color:"#081f40"; font.pixelSize:21; font.weight:Font.DemiBold
            }
        }
        contentItem: Caption {
            font.pixelSize: pick.person ? 21 : 15
            font.weight: pick.person ? Font.DemiBold : Font.Medium
            text: pick.currentText || (pick.person ? "Пользователь" : "Нет сеансов")
        }
        delegate: ItemDelegate {
            id: option
            width: pick.popup.width-12; height: 40
            highlighted: pick.highlightedIndex === index
            contentItem: Caption { text: model.name; font.pixelSize: 15 }
            background: Rectangle {
                radius: 10
                color: option.highlighted ? "#31537d" : (index === pick.currentIndex ? "#1d3c5b" : "transparent")
            }
        }
        popup: Popup {
            y: pick.upwards ? -height-8 : pick.height+6
            width: Math.max(pick.width,Math.min(265,root.width-2*root.inset))
            padding: 6
            margins: 8
            height: Math.min(12+pick.count*40, pick.upwards ? root.height*0.56 : root.height*0.32)
            background: Rectangle { color: "#f50d203b"; border.color:"#668fbbdf"; radius: 16 }
            contentItem: ListView {
                clip: true
                model: pick.popup.visible ? pick.delegateModel : null
                currentIndex: pick.highlightedIndex
                ScrollIndicator.vertical: ScrollIndicator {}
            }
        }
        onActivated: root.focusInput()
    }

    Row {
        x: root.inset; y: root.inset
        spacing: 11
        Glyph { symbol: "logo"; ink: root.ice; width: 32; height: 32 }
        Caption { text:"LumenOS"; font.pixelSize: 23; font.weight:Font.DemiBold; height:32 }
    }
    Button {
        id: lang; objectName: "lang"
        visible: root.layouts
        x: root.width-root.inset-width; y: root.inset-3
        height: 39; width: 96
        Accessible.name: "Раскладка клавиатуры"
        background: Glass { border.color: lang.visualFocus ? root.ice : "#45c8e7ff" }
        contentItem: Row {
            leftPadding:9; spacing:10
            Glyph { anchors.verticalCenter: parent.verticalCenter; symbol:"keyboard"; width:20;height:20 }
            Caption {
                anchors.verticalCenter: parent.verticalCenter
                text: root.layout ? root.layout.shortName.toUpperCase() : ""
                font.pixelSize:14; font.weight:Font.Medium; width:38
            }
        }
        onClicked: {
            if (keyboard.layouts.length>1) keyboard.currentLayout=(keyboard.currentLayout+1)%keyboard.layouts.length
            root.focusInput()
        }
    }

    Item {
        id: form
        width: Math.min(root.width-2*root.inset, Math.max(340, Math.min(448,root.width*.295)))
        height: fields.height
        x: root.narrow ? (root.width-width)/2 : Math.max(root.inset,root.width*.098)
        y: Math.round((root.height-height)/2)
        Column {
            id: fields
            width: parent.width
            spacing: 0
            Caption {
                id: clock
                text: Qt.formatTime(root.now,"HH:mm")
                readonly property real clockSize: root.small ? 62 : Math.min(130,root.height*.13,fields.width*.295)
                font.pixelSize: clockSize
                font.weight: Font.Light; font.letterSpacing: -clockSize*.035
                height: font.pixelSize*1.17
                x: -font.pixelSize*.045
            }
            Caption {
                readonly property string date: root.now.toLocaleDateString(Qt.locale("ru_RU"),"dddd, d MMMM")
                text: date.charAt(0).toUpperCase() + date.slice(1)
                color:"#c6e1ff"; font.pixelSize: root.small ? 17 : 21
                height: 32
            }
            Item { width: 1; height: root.small ? 16 : Math.min(72,root.height*.069) }
            Item {
                width: parent.width; height: 54
                Picker {
                    id: users
                    objectName: "users"
                    Accessible.name: "Пользователь"
                    width: parent.width-58
                    person: true
                    visible: !root.typed
                    model: userModel
                    currentIndex: Math.max(0,userModel.lastIndex)
                    onActivated: root.reset()
                }
                TextField {
                    id: login; objectName: "login"
                    visible: root.typed
                    enabled: !root.pending
                    width: parent.width-(swap.visible?58:0); height: 50
                    anchors.verticalCenter: parent.verticalCenter
                    placeholderText: "Имя пользователя"
                    Accessible.name: placeholderText
                    font.family: root.face; font.pixelSize:17
                    leftPadding:16; color:"white"; placeholderTextColor:"#aec7e0"
                    background: Glass { radius:16; border.color: login.activeFocus ? root.ice : "#55c8e7ff" }
                    onAccepted: secret.forceActiveFocus()
                    onTextEdited: { secret.clear(); root.failure="" }
                }
                Key {
                    id: swap; objectName: "swap"
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    visible: users.count>0
                    enabled: !root.pending
                    hint: root.manual ? "Выбрать из списка" : "Другой пользователь"
                    symbol: "switch"
                    onClicked: { root.manual=!root.manual; login.clear(); root.reset() }
                }
            }
            Item {width:1; height:13}
            Glass {
                width: parent.width; height: root.small ? 53 : 60
                radius: 19; color:"#c0112b4c"
                border.color: root.failure ? "#ffaeb0" : (secret.activeFocus ? root.ice : "#62c8e7ff")
                Glyph { x:17; anchors.verticalCenter:parent.verticalCenter; symbol:"lock"; ink:root.ice; width:20;height:20 }
                TextField {
                    id: secret
                    objectName: "secret"
                    enabled: !root.pending
                    x:45; anchors.verticalCenter:parent.verticalCenter
                    width: parent.width-go.width-60; height:parent.height
                    font.family: root.face; font.pixelSize:17
                    color:"white"; placeholderTextColor:"#b5cde7"
                    Accessible.name: "Пароль"
                    placeholderText: root.pending ? "Вход…" : "Пароль"
                    background: Item {}
                    echoMode: TextInput.Password
                    passwordMaskDelay: 0
                    inputMethodHints: Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                    onAccepted: root.submit()
                    onTextEdited: root.failure=""
                    Keys.onEscapePressed: root.reset()
                }
                Key {
                    id: go; objectName: "go"; hint: "Войти"; symbol: "next"; bright: true
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.right: parent.right; anchors.rightMargin:7
                    enabled: !root.pending
                    onClicked: root.submit()
                }
            }
            Caption {
                text: root.failure || (keyboard.capsLock ? "Включён Caps Lock" : "")
                width: parent.width; height: 34; font.pixelSize:14
                color:root.failure ? "#ffbcbb" : "#ffdfa7"
            }
        }
    }

    Picker {
        id: sessions
        objectName:"sessions"
        Accessible.name: "Сеанс"
        x: root.inset; y: root.height-root.inset-height
        width: Math.min(234,root.width - power.width - 2*root.inset - 10)
        upwards:true
        model: sessionModel
        currentIndex: count ? Math.max(0,Math.min(count-1,sessionModel.lastIndex)) : -1
    }
    Row {
        id: power
        spacing: root.narrow ? 4 : 12
        anchors { right:parent.right;bottom:parent.bottom;margins:root.inset }
        Key { symbol:"sleep"; hint:"Сон"; visible:sddm.canSuspend; onClicked:root.ask(hint) }
        Key { symbol:"restart"; hint:"Перезагрузить"; visible:sddm.canReboot; onClicked:root.ask(hint) }
        Key { objectName:"power";symbol:"power"; hint:"Выключить"; visible:sddm.canPowerOff; onClicked:root.ask(hint) }
    }
    Popup {
        id: confirm
        modal: true; focus:true
        anchors.centerIn: parent
        width: Math.min(root.width-24,380); height:162; padding:22
        background: Rectangle {radius:22; color:"#f60b1f39";border.color:"#6492bcdf"}
        Overlay.modal: Rectangle {color:"#95030b1c"}
        onClosed: root.focusInput()
        contentItem: Column {
            spacing:22
            Caption {
                font.pixelSize:19; font.weight:Font.DemiBold
                text: root.operation==="Сон" ? "Перейти в режим сна?" : root.operation+" компьютер?"
                width:parent.width; height:42
            }
            Row {
                spacing:12
                Repeater {
                    id: powerChoices
                    model:["Отмена",root.operation]
                    Button {
                        id: choice
                        objectName:index===0?"cancel":"acceptPower"
                        width: (confirm.availableWidth-12)/2; height:44
                        contentItem: Caption { text:modelData; horizontalAlignment:Text.AlignHCenter; font.pixelSize:15; color:index===1?"#0c213e":"white" }
                        background: Glass {color:index===1?root.ice:"#1d3857";border.color:choice.visualFocus?"white":"#44acd6ff"}
                        onClicked: {
                            confirm.close()
                            if (index===1) {
                                if (root.operation==="Сон") sddm.suspend()
                                else if (root.operation==="Перезагрузить") sddm.reboot()
                                else sddm.powerOff()
                            }
                        }
                    }
                }
            }
        }
    }
}
