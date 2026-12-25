import QtQuick 2.15

Rectangle {
    id: root
    width: 1280
    height: 720
    color: "#18181b"

    property string fontName: "JetBrainsMono Nerd Font Propo"
    property string userName: userModel.lastUser
    property string loginUser: userName !== "" ? userName : (config.fallbackUser || "")

    // fills the name from the first user if there is no "last user"
    Repeater {
        model: userModel
        delegate: Item {
            Component.onCompleted: {
                if (index === 0 && root.userName === "") root.userName = model.name
            }
        }
    }

    Image {
        anchors.fill: parent
        source: config.background
        fillMode: Image.PreserveAspectCrop
    }

    // darken the wallpaper a little so the text stays readable
    Rectangle {
        anchors.fill: parent
        color: "#000000"
        opacity: 0.15
    }

    // clock
    Text {
        id: clock
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height * 0.14
        color: "white"
        font.family: root.fontName
        font.pixelSize: 84
        font.bold: true
        text: Qt.formatTime(new Date(), "hh:mm")
        Timer {
            interval: 1000
            running: true
            repeat: true
            onTriggered: clock.text = Qt.formatTime(new Date(), "hh:mm")
        }
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: clock.bottom
        color: "#d4d4d8"
        font.family: root.fontName
        font.pixelSize: 20
        text: Qt.formatDate(new Date(), "dddd, d MMMM")
    }

    // power icons, top right
    Row {
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.topMargin: 28
        anchors.rightMargin: 32
        spacing: 10

        Repeater {
            model: [
                { icon: "\uf186", action: "suspend" },
                { icon: "\uf021", action: "reboot" },
                { icon: "\uf011", action: "poweroff" }
            ]
            delegate: Rectangle {
                width: 44
                height: 44
                radius: 22
                color: hoverArea.containsMouse ? "#803f3f46" : "#4027272a"
                border.width: 1
                border.color: "#3f3f46"

                Text {
                    anchors.centerIn: parent
                    text: modelData.icon
                    color: hoverArea.containsMouse ? "#75f1fa" : "white"
                    font.family: root.fontName
                    font.pixelSize: 18
                }

                MouseArea {
                    id: hoverArea
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        if (modelData.action === "suspend") sddm.suspend()
                        else if (modelData.action === "reboot") sddm.reboot()
                        else sddm.powerOff()
                    }
                }
            }
        }
    }

    // login card, right side
    Rectangle {
        id: card
        width: 380
        height: 200
        anchors.verticalCenter: parent.verticalCenter
        anchors.right: parent.right
        anchors.rightMargin: 120
        radius: 24
        color: "#4027272a"
        border.width: 1
        border.color: "#3f3f46"

        Column {
            anchors.centerIn: parent
            spacing: 16
            width: parent.width - 48

            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                color: "white"
                font.family: root.fontName
                font.pixelSize: 22
                font.bold: true
                text: root.loginUser
            }

            // password pill, built from core QtQuick items only
            Rectangle {
                id: passwordBox
                width: parent.width
                height: 52
                radius: 26
                color: "#1a27272a"
                border.width: 2
                border.color: passwordInput.activeFocus ? "#75f1fa" : "#80a1a1aa"

                TextInput {
                    id: passwordInput
                    anchors.fill: parent
                    anchors.leftMargin: 20
                    anchors.rightMargin: 20
                    verticalAlignment: TextInput.AlignVCenter
                    horizontalAlignment: TextInput.AlignHCenter
                    echoMode: TextInput.Password
                    passwordCharacter: "•"
                    color: "white"
                    font.family: root.fontName
                    font.pixelSize: 15
                    clip: true
                    focus: true
                    onAccepted: sddm.login(root.loginUser, text, sessionModel.lastIndex)
                }

                Text {
                    anchors.centerIn: parent
                    visible: passwordInput.text.length === 0
                    text: "Password"
                    color: "#d4d4d8"
                    font.family: root.fontName
                    font.pixelSize: 15
                }
            }

            Text {
                id: message
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                color: "#e35149"
                font.family: root.fontName
                font.pixelSize: 13
                text: ""
            }
        }
    }

    Connections {
        target: sddm
        function onLoginFailed() {
            passwordInput.text = ""
            message.text = "Wrong password"
            passwordInput.forceActiveFocus()
        }
    }
}