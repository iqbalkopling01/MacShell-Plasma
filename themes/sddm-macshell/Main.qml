import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property bool busy: false
    property string errorMessage: ""
    function submit() {
        if (busy || !username.text.length || session.currentIndex < 0) return;
        busy = true;
        errorMessage = "";
        sddm.login(username.text, password.text, session.currentIndex);
        password.clear();
    }
    Connections {
        target: sddm
        function onLoginFailed() { root.busy = false; root.errorMessage = qsTr("Sign-in failed. Please try again."); password.clear(); password.forceActiveFocus(); }
        function onLoginSucceeded() { password.clear(); scene.leaving = true; }
    }
    Scene {
        id: scene; anchors.fill: parent
        displayName: username.text || qsTr("Welcome")
        wallpaper: config.background ? Qt.resolvedUrl(config.background) : Qt.resolvedUrl("wallpaper.svg")
        content: [
            TextField {
                id: username; objectName: "username"; width: parent.width; height: 34; text: userModel.lastUser || ""; placeholderText: qsTr("Username")
                enabled: !root.busy; color: "white"; font.pixelSize: 14; horizontalAlignment: TextInput.AlignHCenter
                background: Rectangle { radius: 17; color: "#20000000"; border.color: "#30ffffff" }
                onAccepted: password.forceActiveFocus()
            },
            RowLayout {
                width: parent.width; spacing: 8
                TextField {
                    id: password; objectName: "password"; Layout.fillWidth: true; Layout.preferredHeight: 40
                    placeholderText: qsTr("Password"); echoMode: TextInput.Password
                    inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhHiddenText
                    color: "white"; placeholderTextColor: "#d5e1ed"; enabled: !root.busy; focus: true; font.pixelSize: 14
                    background: Rectangle { radius: 20; color: "#30ffffff"; border.color: password.activeFocus ? "#e1f3ff" : "#60ffffff" }
                    onAccepted: root.submit()
                }
                Button {
                    Layout.preferredWidth: 40; Layout.preferredHeight: 40; text: "→"; enabled: !root.busy; Accessible.name: qsTr("Sign in"); onClicked: root.submit()
                    contentItem: Text { text: "→"; color: "white"; font.pixelSize: 22; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    background: Rectangle { radius: 20; color: parent.down ? "#7095bddb" : "#407eacd0"; border.color: "#90ffffff" }
                }
            },
            Text { width: parent.width; text: root.busy ? qsTr("Signing in…") : root.errorMessage; color: "#fff0e9"; font.pixelSize: 12; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap }
        ]
    }
    ComboBox {
        id: session; objectName: "session"; anchors.bottom: parent.bottom; anchors.bottomMargin: 22; anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(290, parent.width - 40); model: sessionModel; textRole: "name"; enabled: !root.busy
        currentIndex: sessionModel.lastIndex >= 0 ? sessionModel.lastIndex : 0
        Accessible.name: qsTr("Desktop session")
        background: Rectangle { radius: 18; color: "#40314d70"; border.color: "#50ffffff" }
        contentItem: Text { text: session.displayText; color: "white"; font.pixelSize: 13; verticalAlignment: Text.AlignVCenter; horizontalAlignment: Text.AlignHCenter }
        // First preference is Plasma Wayland; all installed sessions remain selectable.
        Component.onCompleted: {
            for (let i = 0; i < sessionModel.count; ++i) {
                let row = sessionModel.index(i, 0);
                let file = String(sessionModel.data(row, Qt.UserRole + 2));
                let directory = String(sessionModel.data(row, Qt.UserRole + 1));
                if (file === "plasma.desktop" && directory.indexOf("wayland-sessions") >= 0) { currentIndex = i; break; }
            }
        }
    }
}
