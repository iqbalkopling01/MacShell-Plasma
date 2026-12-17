// SPDX-License-Identifier: MIT
// Native KDE window-only capture. No output capture, cached screenshots or portal bypass.
import QtQuick
import org.kde.taskmanager as TaskManager
import org.kde.pipewire as PipeWire
import "Plasma"

Item {
    id: preview
    property var window: null
    property bool active: false
    property bool dark: true
    property string fontFamily: "sans-serif"
    readonly property string windowId: window ? window.windowId : ""
    readonly property bool minimized: window ? window.minimized : false
    property bool switching: false
    property bool timedOut: false
    readonly property bool canStream: active && visible && PlasmaBackend.screenLocked === false
                                      && PlasmaBackend.connected && windowId !== ""
                                      && !minimized && !switching && !timedOut
    readonly property bool ready: stream.item !== null && stream.item.ready
    readonly property int nodeId: stream.item !== null ? stream.item.nodeId : 0
    readonly property string status: !window ? "Window unavailable"
        : !active ? "Preview hidden"
        : minimized ? "Window is minimized"
        : PlasmaBackend.screenLocked ? "Preview unavailable while locked"
        : timedOut ? "Preview unavailable"
        : ready ? "Live window preview" : "Connecting preview…"

    function restartStream() {
        switching = true;
        timedOut = false;
        restart.restart();
    }
    onWindowIdChanged: restartStream()
    onActiveChanged: { if (active) restartStream(); else timedOut = false; }
    Timer { id: restart; interval: 0; onTriggered: preview.switching = false }
    Timer {
        interval: 8000
        running: preview.canStream && !preview.ready
        onTriggered: preview.timedOut = true
    }
    Rectangle { anchors.fill: parent; radius: 6; color: preview.dark ? "#242426" : "#e5e5e7" }
    Loader {
        id: stream
        anchors.fill: parent
        active: preview.canStream
        sourceComponent: Item {
            id: session
            // Snapshot identity for this request. Identity changes recreate the entire session.
            property string requestedUuid: ""
            Component.onCompleted: requestedUuid = preview.windowId
            readonly property bool ready: source.ready
            readonly property int nodeId: request.nodeId
            TaskManager.ScreencastingRequest { id: request; uuid: session.requestedUuid }
            PipeWire.PipeWireSourceItem {
                id: source
                anchors.fill: parent
                nodeId: request.nodeId
                objectSerial: request.objectSerial
            }
        }
    }
    Text {
        anchors.centerIn: parent
        width: parent.width - 20
        visible: !preview.ready
        text: preview.status
        color: preview.dark ? "#dddde0" : "#414145"
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        font.family: preview.fontFamily
        font.pixelSize: 12
    }
}
