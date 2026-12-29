// SPDX-License-Identifier: MIT
// Pure Qt 6 macOS Tahoe-inspired SDDM visual scene using QtQuick.Effects MultiEffect.
// KScreenLocker remains the sole screen-lock boundary; this scene is display-manager UI only.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects

Item {
    id: scene
    property url wallpaper: Qt.resolvedUrl("wallpaper.svg")
    property string displayName: "Welcome"
    property url avatar: ""
    property date now: new Date()
    property bool fixedClock: false
    property bool leaving: false
    property bool lightMode: false
    property alias content: form.data

    readonly property string faceBold: roundedBold.status === FontLoader.Ready ? roundedBold.name : "sans-serif"
    readonly property string faceRegular: roundedRegular.status === FontLoader.Ready ? roundedRegular.name : faceBold
    readonly property color fgPrimary: lightMode ? "#171B24" : "#F6FAFF"
    readonly property color fgSecondary: lightMode ? Qt.rgba(0.10, 0.13, 0.18, 0.78) : Qt.rgba(0.93, 0.96, 1.0, 0.86)
    readonly property color clockPrimary: lightMode ? Qt.rgba(0.11, 0.14, 0.20, 0.90) : Qt.rgba(0.97, 0.99, 1.0, 0.90)
    readonly property color clockSpecular: lightMode ? Qt.rgba(1.0, 1.0, 1.0, 0.55) : Qt.rgba(1.0, 1.0, 1.0, 0.36)
    readonly property color clockShadow: lightMode ? Qt.rgba(1.0, 1.0, 1.0, 0.42) : Qt.rgba(0.02, 0.08, 0.18, 0.44)

    FontLoader { id: roundedBold; source: "fonts/OpenRunde-Semibold.otf" }
    FontLoader { id: roundedRegular; source: "fonts/OpenRunde-Regular.otf" }
    Timer { interval: 1000; repeat: true; running: !scene.fixedClock; onTriggered: scene.now = new Date() }

    Rectangle {
        anchors.fill: parent
        color: scene.lightMode ? "#DCE8F6" : "#122947"
    }
    Image {
        id: background
        anchors.fill: parent
        source: scene.wallpaper
        fillMode: Image.PreserveAspectCrop
        asynchronous: false
    }
    // Subtle top/bottom atmospheric scrim preserving legibility in both Light and Dark themes.
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: scene.lightMode ? Qt.rgba(1, 1, 1, 0.18) : Qt.rgba(0.01, 0.06, 0.14, 0.22) }
            GradientStop { position: 0.52; color: "transparent" }
            GradientStop { position: 1.0; color: scene.lightMode ? Qt.rgba(0.95, 0.97, 1.0, 0.26) : Qt.rgba(0.01, 0.06, 0.14, 0.48) }
        }
    }

    Item {
        id: foreground
        anchors.fill: parent
        opacity: scene.leaving ? 0 : 1
        Behavior on opacity { NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }

        // Tahoe specular date + hero clock
        Column {
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.max(44, Math.round(parent.height * 0.095))
            spacing: -6

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: Qt.formatDate(scene.now, "dddd, MMMM d")
                font.family: scene.faceBold
                font.pixelSize: Math.round(Math.max(19, Math.min(28, scene.height * 0.030)))
                font.letterSpacing: 0.2
                color: scene.fgSecondary
                style: Text.Raised
                styleColor: scene.clockShadow
            }

            Item {
                anchors.horizontalCenter: parent.horizontalCenter
                width: clockMain.implicitWidth + 16
                height: clockMain.implicitHeight

                // Soft atmospheric shadow behind the specular glass clock
                Text {
                    id: clockDrop
                    anchors.centerIn: parent
                    anchors.verticalCenterOffset: 3
                    text: Qt.formatTime(scene.now, "hh:mm")
                    font.family: scene.faceBold
                    font.pixelSize: Math.round(Math.max(88, Math.min(168, scene.height * 0.175)))
                    font.letterSpacing: -4.5
                    color: scene.clockShadow
                    opacity: 0.72
                }

                // Translucent Tahoe glass numeral body
                Text {
                    id: clockMain
                    anchors.centerIn: parent
                    text: Qt.formatTime(scene.now, "hh:mm")
                    font.family: scene.faceBold
                    font.pixelSize: Math.round(Math.max(88, Math.min(168, scene.height * 0.175)))
                    font.letterSpacing: -4.5
                    color: scene.clockPrimary
                }

                // Upper specular rim sheen
                Text {
                    anchors.centerIn: parent
                    anchors.verticalCenterOffset: -1.5
                    text: clockMain.text
                    font.family: clockMain.font.family
                    font.pixelSize: clockMain.font.pixelSize
                    font.letterSpacing: clockMain.font.letterSpacing
                    color: scene.clockSpecular
                    opacity: 0.55
                }
            }
        }

        // Tahoe Liquid Glass login capsule (pure Qt 6 MultiEffect blur + rounded mask)
        Item {
            id: card
            width: Math.min(368, scene.width - 40)
            height: 308
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.round(Math.max(scene.height * 0.47, scene.height - height - 74))

            ShaderEffectSource {
                id: wallpaperSlice
                sourceItem: background
                sourceRect: Qt.rect(card.x, card.y, card.width, card.height)
                width: card.width
                height: card.height
                visible: false
                live: true
            }

            Item {
                id: cardMask
                anchors.fill: parent
                visible: false
                layer.enabled: true
                Rectangle {
                    anchors.fill: parent
                    radius: 30
                    color: "black"
                }
            }

            MultiEffect {
                anchors.fill: parent
                source: wallpaperSlice
                blurEnabled: true
                blur: 1.0
                blurMax: 48
                autoPaddingEnabled: false
                brightness: scene.lightMode ? 0.10 : -0.08
                saturation: 0.16
                maskEnabled: true
                maskSource: cardMask
                maskThresholdMin: 0.5
                maskSpreadAtMin: 1.0
            }

            // Adaptive Light/Dark glass body tint + luminous specular rim
            Rectangle {
                anchors.fill: parent
                radius: 30
                color: scene.lightMode ? Qt.rgba(1.0, 1.0, 1.0, 0.56) : Qt.rgba(0.11, 0.16, 0.24, 0.42)
                border.width: 1
                border.color: scene.lightMode ? Qt.rgba(1.0, 1.0, 1.0, 0.78) : Qt.rgba(1.0, 1.0, 1.0, 0.28)
            }
            // Top specular highlight filament
            Rectangle {
                x: 28; y: 1
                width: parent.width - 56
                height: 1
                color: scene.lightMode ? Qt.rgba(1.0, 1.0, 1.0, 0.92) : Qt.rgba(1.0, 1.0, 1.0, 0.58)
            }
            // Subtle bottom edge reflection
            Rectangle {
                x: 42; y: parent.height - 2
                width: parent.width - 84
                height: 1
                color: scene.lightMode ? Qt.rgba(0.0, 0.0, 0.0, 0.08) : Qt.rgba(1.0, 1.0, 1.0, 0.16)
            }

            Column {
                anchors.top: parent.top
                anchors.topMargin: 22
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 10

                Rectangle {
                    id: avatarDisc
                    width: 66; height: 66; radius: 33
                    color: scene.lightMode ? "#3B82C4" : "#356E94"
                    border.color: scene.lightMode ? Qt.rgba(1, 1, 1, 0.85) : Qt.rgba(1, 1, 1, 0.48)
                    border.width: 1.5
                    anchors.horizontalCenter: parent.horizontalCenter

                    Text {
                        anchors.centerIn: parent
                        text: scene.displayName.slice(0, 1).toUpperCase()
                        color: "white"
                        font.family: scene.faceBold
                        font.pixelSize: 28
                        visible: avatarImg.status !== Image.Ready
                    }

                    Item {
                        id: avatarMask
                        anchors.fill: parent
                        visible: false
                        layer.enabled: avatarImg.status === Image.Ready
                        Rectangle {
                            anchors.fill: parent
                            radius: 33
                            color: "black"
                        }
                    }

                    Image {
                        id: avatarImg
                        anchors.fill: parent
                        source: scene.avatar
                        fillMode: Image.PreserveAspectCrop
                        visible: false
                    }

                    MultiEffect {
                        anchors.fill: parent
                        source: avatarImg
                        visible: avatarImg.status === Image.Ready
                        maskEnabled: true
                        maskSource: avatarMask
                        maskThresholdMin: 0.5
                        maskSpreadAtMin: 1.0
                    }
                }

                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: scene.displayName
                    color: scene.fgPrimary
                    font.family: scene.faceBold
                    font.pixelSize: 20
                    width: card.width - 48
                    horizontalAlignment: Text.AlignHCenter
                    elide: Text.ElideRight
                }
            }

            Column {
                id: form
                x: 28; y: 142
                width: parent.width - 56
                spacing: 10
            }
        }
    }
}
