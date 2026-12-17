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
    signal dismissed()
    onVisibleChanged: if (!visible) view.contentX = 0
    Keys.onEscapePressed: root.dismissed()
    HoverHandler { id: hover }
    NativeGlassRegion { id: glassRegion; target: root; logicalRadius: 14 * root.k }
    NativeGlassMaterial { anchors.fill: parent; cornerR: 14 * root.k; dark: root.dark; role: "tooltip"; registerRegion: false; advancedOverride: glassRegion.advancedActive }
    Flickable {
        id: view
        anchors.fill: parent
        anchors.margins: 12 * root.k
        contentWidth: cards.width
        contentHeight: height
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.HorizontalFlick
        ScrollBar.horizontal: ScrollBar { policy: view.contentWidth > view.width ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
        Row {
            id: cards
            spacing: root.gap
            Repeater {
                id: repeater
                model: root.windows
                delegate: Rectangle {
                    id: card
                    required property var modelData
                    required property int index
                    width: root.cardWidth
                    height: view.height - (view.contentWidth > view.width ? 10 * root.k : 0)
                    radius: 9 * root.k
                    color: pointer.containsMouse ? (root.dark ? "#444449" : "#dddddf") : (root.dark ? "#28282c" : "#f4f4f6")
                    border.color: modelData.activated ? "#0a84ff" : (root.dark ? "#66666b" : "#b5b5ba")
                    border.width: modelData.activated ? 2 : 1
                    readonly property string uuid: modelData.windowId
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
                            item.fontFamily = root.fontFamily;
                        }
                    }
                    Image {
                        anchors.centerIn: capture
                        width: 40 * root.k; height: width
                        source: Quickshell.iconPath(root.icon)
                        visible: !capture.active
                    }
                    Text {
                        x: 8 * root.k; y: parent.height - 30 * root.k
                        width: parent.width - 16 * root.k
                        text: card.modelData.title || "Untitled window"
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        font.family: root.fontFamily; font.pixelSize: 12 * root.k
                        font.bold: card.modelData.activated
                        color: root.dark ? "white" : "#19191b"
                    }
                    MouseArea {
                        id: pointer
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.selected(card.uuid)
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
