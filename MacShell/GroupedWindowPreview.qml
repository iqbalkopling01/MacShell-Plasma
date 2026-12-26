// SPDX-License-Identifier: MIT
// Interactive per-KWin-UUID cards. Capture stays in KDE's window-only API.
import QtQuick
import QtQuick.Controls
import Quickshell
import "Plasma"

Item {
    id: root
    property var windows: []
    property bool captureAvailable: false
    property bool dark: true
    property string fontFamily: "sans-serif"
    property string icon: "application-x-executable"
    property real maximumWidth: 960
    property real k: 1
    readonly property real cardWidth: 224 * k
    readonly property real gap: 8 * k
    readonly property bool hovered: hover.hovered
    readonly property int firstVisible: Math.max(0, Math.floor(view.contentX / (cardWidth + gap)))
    width: Math.min(maximumWidth, windows.length * (cardWidth + gap) - gap + 24 * k, 4 * (cardWidth + gap) + 16 * k)
    height: 190 * k
    signal selected(string windowId)
    signal closeRequested(string windowId)
    signal dismissed()
    onVisibleChanged: if (!visible) view.contentX = 0
    Keys.onEscapePressed: root.dismissed()
    HoverHandler { id: hover }
    NativeGlassRegion { id: glassRegion; target: root; logicalRadius: 14 * root.k }
    NativeGlassMaterial { anchors.fill: parent; cornerR: 14 * root.k; dark: root.dark; role: "tooltip"; registerRegion: false; advancedOverride: glassRegion.advancedActive }
    Flickable {
        id: view
        anchors.fill: parent
        anchors.margins: 8 * root.k
        contentWidth: cards.width + 8 * root.k
        contentHeight: height
        clip: view.contentWidth > view.width
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.HorizontalFlick
        ScrollBar.horizontal: ScrollBar { policy: view.contentWidth > view.width ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
        Row {
            id: cards
            x: 4 * root.k
            y: 4 * root.k
            spacing: root.gap
            Repeater {
                id: repeater
                model: root.windows
                delegate: Rectangle {
                    id: card
                    required property var modelData
                    required property int index
                    readonly property bool cardHovered: cardHover.hovered || closeHover.hovered
                    width: root.cardWidth
                    height: view.height - 8 * root.k - (view.contentWidth > view.width ? 10 * root.k : 0)
                    radius: 11 * root.k
                    scale: hoverSpring.value
                    z: cardHovered ? 2 : 0
                    color: cardHovered
                        ? (root.dark ? Qt.rgba(1, 1, 1, 0.16) : Qt.rgba(1, 1, 1, 0.64))
                        : (root.dark ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(1, 1, 1, 0.42))
                    border.color: modelData.activated
                        ? "#0a84ff"
                        : (root.dark
                            ? Qt.rgba(1, 1, 1, cardHovered ? 0.30 : 0.15)
                            : Qt.rgba(0, 0, 0, cardHovered ? 0.18 : 0.10))
                    border.width: modelData.activated ? 2 : 1
                    readonly property string uuid: modelData.windowId
                    HoverHandler { id: cardHover }
                    Spring {
                        id: hoverSpring
                        target: card.cardHovered ? 1.026 : 1.0
                        response: 0.20
                        damping: 0.90
                        animated: root.visible && !PlasmaVisuals.reducedMotion && !PlasmaVisuals.gaming
                    }
                    function snapshot() {
                        var p = capture.item;
                        return {windowId:uuid, active:modelData.activated, minimized:modelData.minimized,
                            ready:p ? p.ready : false, nodeId:p ? p.nodeId : 0,
                            status:p ? p.status : "Live preview unavailable"};
                    }
                    Loader {
                        id: capture
                        x: 6 * root.k; y: 6 * root.k
                        width: parent.width - 12 * root.k; height: parent.height - 40 * root.k
                        active: root.visible && root.captureAvailable && index >= root.firstVisible && index < root.firstVisible + 4
                        source: active ? "NativeWindowPreview.qml" : ""
                        onLoaded: {
                            item.window = Qt.binding(function() { return card.modelData; });
                            item.active = Qt.binding(function() { return root.visible; });
                            item.dark = Qt.binding(function() { return root.dark; });
                            item.cornerRadius = Qt.binding(function() { return 7 * root.k; });
                            item.fontFamily = root.fontFamily;
                        }
                    }
                    Image {
                        anchors.centerIn: capture
                        width: 40 * root.k; height: width
                        sourceSize: Qt.size(Math.round(80 * root.k), Math.round(80 * root.k))
                        source: Quickshell.iconPath(root.icon)
                        visible: !capture.active
                    }
                    Text {
                        x: 10 * root.k; y: parent.height - 29 * root.k
                        width: parent.width - 20 * root.k
                        text: card.modelData.title || qsTr("Untitled window")
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        font.family: root.fontFamily; font.pixelSize: 12 * root.k
                        font.bold: card.modelData.activated
                        color: root.dark ? Qt.rgba(1, 1, 1, 0.94) : Qt.rgba(0.08, 0.08, 0.10, 0.92)
                    }
                    MouseArea {
                        id: pointer
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.selected(card.uuid)
                    }
                    Rectangle {
                        id: closePill
                        z: 4
                        x: 10 * root.k; y: 10 * root.k
                        width: 20 * root.k; height: 20 * root.k
                        radius: 10 * root.k
                        opacity: card.cardHovered ? 1 : 0
                        visible: opacity > 0.01
                        color: closeHover.hovered
                            ? "#FF453A"
                            : (root.dark ? Qt.rgba(0.12, 0.12, 0.14, 0.76) : Qt.rgba(1, 1, 1, 0.84))
                        border.width: 1
                        border.color: closeHover.hovered
                            ? Qt.rgba(1, 1, 1, 0.35)
                            : (root.dark ? Qt.rgba(1, 1, 1, 0.24) : Qt.rgba(0, 0, 0, 0.14))
                        Accessible.role: Accessible.Button
                        Accessible.name: qsTr("Close window")
                        HoverHandler { id: closeHover }
                        Text {
                            anchors.centerIn: parent
                            text: "\u00D7"
                            font.family: root.fontFamily
                            font.pixelSize: Math.round(13 * root.k)
                            font.bold: true
                            color: closeHover.hovered || root.dark ? "white" : "#1d1d1f"
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.closeRequested(card.uuid)
                        }
                    }
                }
            }
        }
    }
    function snapshots() {
        var rows = [];
        for (var i = 0; i < repeater.count; ++i) {
            var card = repeater.itemAt(i);
            if (!card) continue;
            var row = card.snapshot(), p = card.mapToItem(root, card.width / 2, card.height / 2);
            row.x = p.x; row.y = p.y;
            rows.push(row);
        }
        return rows;
    }
}
