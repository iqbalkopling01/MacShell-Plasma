import QtQuick
import QtQuick.Controls
import Qt5Compat.GraphicalEffects

Item {
    id: scene
    property url wallpaper: Qt.resolvedUrl("wallpaper.svg")
    property string displayName: "Welcome"
    property url avatar: ""
    property date now: new Date()
    property bool fixedClock: false
    property bool leaving: false
    property alias content: form.data
    readonly property string face: rounded.status === FontLoader.Ready ? rounded.name : "sans-serif"
    FontLoader { id: rounded; source: "fonts/OpenRunde-Semibold.otf" }
    Timer { interval: 1000; repeat: true; running: !scene.fixedClock; onTriggered: scene.now = new Date() }
    Rectangle { anchors.fill: parent; color: "#16385e" }
    Image { id: background; anchors.fill: parent; source: scene.wallpaper; fillMode: Image.PreserveAspectCrop }
    Rectangle { anchors.fill: parent; gradient: Gradient { GradientStop { position: 0; color: "#10031932" } GradientStop { position: 1; color: "#55031932" } } }
    Item {
        id: foreground
        anchors.fill: parent
        opacity: scene.leaving ? 0 : 1
        Behavior on opacity { NumberAnimation { duration: 260 } }
        Column {
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.max(48, parent.height * .105)
            spacing: -8
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: Qt.formatDate(scene.now, "dddd, MMMM d"); font.family: scene.face; font.pixelSize: Math.max(20, Math.min(30, scene.height * .032)); color: "#eef6ff" }
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: Qt.formatTime(scene.now, "hh:mm"); font.family: scene.face; font.pixelSize: Math.max(90, Math.min(170, scene.height * .18)); font.letterSpacing: -5; color: "#e5f2fb"; style: Text.Raised; styleColor: "#24315070" }
        }
        Item {
            id: card
            width: Math.min(360, scene.width - 40); height: 300
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.max(scene.height * .48, scene.height - height - 70)
            ShaderEffectSource { id: wallpaperSlice; sourceItem: background; sourceRect: Qt.rect(card.x, card.y, card.width, card.height); width: card.width; height: card.height; visible: false; live: true }
            FastBlur { anchors.fill: parent; source: wallpaperSlice; radius: 48; transparentBorder: false; layer.enabled: true; layer.effect: OpacityMask { maskSource: Rectangle { width: card.width; height: card.height; radius: 30 } } }
            Rectangle { anchors.fill: parent; radius: 30; color: "#282d4260"; border.width: 1; border.color: "#55ffffff" }
            Rectangle { x: 28; y: 1; width: parent.width - 56; height: 1; color: "#85ffffff" }
            Column {
                anchors.top: parent.top; anchors.topMargin: 23; anchors.horizontalCenter: parent.horizontalCenter; spacing: 10
                Rectangle {
                    width: 64; height: 64; radius: 32; color: "#3d799a"; border.color: "#88ffffff"; border.width: 1; anchors.horizontalCenter: parent.horizontalCenter
                    Text { anchors.centerIn: parent; text: scene.displayName.slice(0, 1).toUpperCase(); color: "white"; font.family: scene.face; font.pixelSize: 29 }
                    Image { anchors.fill: parent; source: scene.avatar; fillMode: Image.PreserveAspectCrop; visible: status === Image.Ready; layer.enabled: true; layer.effect: OpacityMask { maskSource: Rectangle { width: 64; height: 64; radius: 32 } } }
                }
                Text { anchors.horizontalCenter: parent.horizontalCenter; text: scene.displayName; color: "white"; font.family: scene.face; font.pixelSize: 21; width: card.width - 48; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight }
            }
            Column { id: form; x: 28; y: 140; width: parent.width - 56; spacing: 10 }
        }
    }
}
