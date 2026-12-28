// SPDX-License-Identifier: MIT
// Pure Qt 6 SDDM Tahoe login greeter. KScreenLocker remains the sole screen-lock boundary.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property bool busy: false
    property string errorMessage: ""
    readonly property bool lightAppearance: String(config.appearance || "dark").toLowerCase() === "light"

    function submit() {
        if (busy || !username.text.length || session.currentIndex < 0) return;
        busy = true;
        errorMessage = "";
        sddm.login(username.text, password.text, session.currentIndex);
        password.clear();
    }
    Connections {
        target: sddm
        function onLoginFailed() {
            root.busy = false;
            root.errorMessage = qsTr("Sign-in failed. Please try again.");
            password.clear();
            password.forceActiveFocus();
        }
        function onLoginSucceeded() {
            password.clear();
            scene.leaving = true;
        }
    }
    Scene {
        id: scene
        anchors.fill: parent
        lightMode: root.lightAppearance
        displayName: username.text || qsTr("Welcome")
        wallpaper: config.background ? Qt.resolvedUrl(config.background) : Qt.resolvedUrl("wallpaper.svg")
        content: [
            TextField {
                id: username
                objectName: "username"
                width: parent.width
                height: 36
                text: userModel.lastUser || ""
                placeholderText: qsTr("Username")
                enabled: !root.busy
                color: scene.lightMode ? "#171B24" : "white"
                placeholderTextColor: scene.lightMode ? "#5A6577" : "#C9D7E6"
                font.family: scene.faceRegular
                font.pixelSize: 14
                horizontalAlignment: TextInput.AlignHCenter
                background: Rectangle {
                    radius: 18
                    color: scene.lightMode ? Qt.rgba(1, 1, 1, 0.58) : Qt.rgba(0, 0, 0, 0.22)
                    border.width: 1
                    border.color: username.activeFocus
                        ? (scene.lightMode ? "#0A84FF" : Qt.rgba(0.88, 0.95, 1.0, 0.80))
                        : (scene.lightMode ? Qt.rgba(0, 0, 0, 0.14) : Qt.rgba(1, 1, 1, 0.22))
                }
                onAccepted: password.forceActiveFocus()
            },
            RowLayout {
                width: parent.width
                spacing: 8
                TextField {
                    id: password
                    objectName: "password"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 40
                    placeholderText: qsTr("Password")
                    echoMode: TextInput.Password
                    inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhHiddenText
                    color: scene.lightMode ? "#171B24" : "white"
                    placeholderTextColor: scene.lightMode ? "#5A6577" : "#D5E1ED"
                    enabled: !root.busy
                    focus: true
                    font.family: scene.faceRegular
                    font.pixelSize: 14
                    background: Rectangle {
                        radius: 20
                        color: scene.lightMode ? Qt.rgba(1, 1, 1, 0.72) : Qt.rgba(1, 1, 1, 0.20)
                        border.width: 1
                        border.color: password.activeFocus
                            ? (scene.lightMode ? "#0A84FF" : "#E1F3FF")
                            : (scene.lightMode ? Qt.rgba(0, 0, 0, 0.16) : Qt.rgba(1, 1, 1, 0.36))
                    }
                    onAccepted: root.submit()
                }
                Button {
                    id: signInButton
                    Layout.preferredWidth: 40
                    Layout.preferredHeight: 40
                    text: "→"
                    enabled: !root.busy
                    Accessible.name: qsTr("Sign in")
                    onClicked: root.submit()
                    contentItem: Text {
                        text: "→"
                        color: "white"
                        font.family: scene.faceBold
                        font.pixelSize: 20
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    background: Rectangle {
                        radius: 20
                        color: signInButton.down ? "#0066CC" : "#0A84FF"
                        border.width: 1
                        border.color: Qt.rgba(1, 1, 1, 0.45)
                    }
                }
            },
            Text {
                width: parent.width
                text: root.busy ? qsTr("Signing in…") : root.errorMessage
                color: scene.lightMode ? "#B42318" : "#FFE4DC"
                font.family: scene.faceRegular
                font.pixelSize: 12
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
            }
        ]
    }
    ComboBox {
        id: session
        objectName: "session"
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 22
        anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(290, parent.width - 40)
        model: sessionModel
        textRole: "name"
        enabled: !root.busy
        currentIndex: sessionModel.lastIndex >= 0 ? sessionModel.lastIndex : 0
        Accessible.name: qsTr("Desktop session")
        background: Rectangle {
            radius: 18
            color: root.lightAppearance ? Qt.rgba(1, 1, 1, 0.62) : Qt.rgba(0.18, 0.28, 0.42, 0.44)
            border.width: 1
            border.color: root.lightAppearance ? Qt.rgba(0, 0, 0, 0.14) : Qt.rgba(1, 1, 1, 0.32)
        }
        contentItem: Text {
            text: session.displayText
            color: root.lightAppearance ? "#171B24" : "white"
            font.family: scene.faceRegular
            font.pixelSize: 13
            verticalAlignment: Text.AlignVCenter
            horizontalAlignment: Text.AlignHCenter
        }
        // First preference is Plasma Wayland; all installed sessions remain selectable.
        Component.onCompleted: {
            for (let i = 0; i < sessionModel.count; ++i) {
                let row = sessionModel.index(i, 0);
                let file = String(sessionModel.data(row, Qt.UserRole + 2));
                let directory = String(sessionModel.data(row, Qt.UserRole + 1));
                if (file === "plasma.desktop" && directory.indexOf("wayland-sessions") >= 0) {
                    currentIndex = i;
                    break;
                }
            }
        }
    }
}
