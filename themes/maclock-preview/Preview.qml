import QtQuick
import QtQuick.Window
import "../sddm-macshell"

Window {
    width: 1280; height: 720; visible: true; title: "MacLock visual preview — no authentication"
    Scene {
        anchors.fill: parent; displayName: "MacShell"; fixedClock: true; now: new Date(2026, 11, 1, 20, 42)
        content: [
            Rectangle {
                width: parent.width; height: 42; radius: 21; color: "#30ffffff"; border.color: "#60ffffff"
                Text { anchors.centerIn: parent; text: "Password"; color: "#e3ecf5"; font.pixelSize: 14 }
            },
            Text { width: parent.width; text: "Visual preview · KDE handles unlocking"; color: "#d6e3f1"; font.pixelSize: 12; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap }
        ]
    }
}
