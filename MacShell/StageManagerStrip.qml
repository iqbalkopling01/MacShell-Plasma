// SPDX-License-Identifier: MIT
// Opt-in macOS Tahoe Stage Manager left-edge recent-window strip.
// Instantiated via Loader in shell.qml only when enabled (zero cost when off).
// Strictly capped at 4 concurrent PipeWire streams via NativeWindowPreview.qml
// and auto-hidden on window overlap, fullscreen, or screen lock.
import QtQuick
import Quickshell
import Quickshell.Wayland
import "Plasma"
import "Plasma/WindowTiling.js" as WindowTiling

Scope {
    id: stageRoot
    property var bar: null
    property var dock: null
    property var hub: null

    readonly property bool dark: bar ? bar.panelDarkMode : PlasmaAppearance.darkMode
    readonly property string fontFamily: bar ? bar.fontFamily : "Open Runde"
    readonly property real uiScale: bar ? bar.uiScale : 1
    readonly property int topOffset: bar ? (bar.barH + 14) : 42
    readonly property int bottomOffset: (dock && dock.dockEnabled) ? 84 : 18
    readonly property bool captureRequested: dock ? dock.windowCapture : true

    Loader {
        id: previewCapability
        active: stageRoot.captureRequested
        source: active ? "NativeWindowPreview.qml" : ""
        visible: false
    }
    readonly property bool captureAvailable: previewCapability.status === Loader.Ready

    // Global hard cap of 4 concurrent PipeWire streams across ALL screens (focused output prioritized first).
    readonly property var allowedStreamIds: {
        var rev = PlasmaBackend.revision;
        var list = screenRepeater.instances || [];
        var ordered = list.slice().sort(function (a, b) {
            var af = a && a.monName === PlasmaBackend.activeOutputName ? 0 : 1;
            var bf = b && b.monName === PlasmaBackend.activeOutputName ? 0 : 1;
            return af - bf;
        });
        var ids = [];
        for (var i = 0; i < ordered.length && ids.length < WindowTiling.STAGE_MAX_STREAMS; ++i) {
            var entry = ordered[i];
            if (!entry || !entry.streamsAllowed) continue;
            var wins = entry.recentWindows || [];
            for (var j = 0; j < wins.length && ids.length < WindowTiling.STAGE_MAX_STREAMS; ++j) {
                var wid = wins[j] ? String(wins[j].windowId || "") : "";
                if (wid && ids.indexOf(wid) < 0) ids.push(wid);
            }
        }
        return ids;
    }

    function stripStatus() {
        var screens = [];
        var list = screenRepeater.instances || [];
        for (var i = 0; i < list.length; ++i) {
            var entry = list[i];
            if (entry && entry.snapshot) screens.push(entry.snapshot());
        }
        return {
            enabled: true,
            maxStreams: WindowTiling.STAGE_MAX_STREAMS,
            captureAvailable: captureAvailable,
            screens: screens
        };
    }

    Variants {
        id: screenRepeater
        model: Quickshell.screens
        delegate: Scope {
            id: perScreen
            required property var modelData
            readonly property var mon: PlasmaBackend.monitorFor(modelData)
            readonly property string monName: modelData ? modelData.name : ""
            readonly property string activeDesktopId: mon && mon.activeWorkspace
                ? String(mon.activeWorkspace.id)
                : PlasmaBackend.currentDesktopId
            readonly property var recentWindows: WindowTiling.selectStageWindows(
                PlasmaBackend.windows,
                PlasmaBackend.activeWindowId,
                monName,
                activeDesktopId,
                WindowTiling.STAGE_MAX_STREAMS
            )
            readonly property real cardW: Math.round(156 * stageRoot.uiScale)
            readonly property real cardH: Math.round(108 * stageRoot.uiScale)
            readonly property real cardGap: Math.round(12 * stageRoot.uiScale)
            readonly property real stripPad: Math.round(10 * stageRoot.uiScale)
            readonly property real stripW: cardW + stripPad * 2
            readonly property real stripH: recentWindows.length > 0
                ? Math.min(Math.max(cardH + stripPad * 2, (modelData ? modelData.height : 900) - stageRoot.topOffset - stageRoot.bottomOffset),
                           recentWindows.length * cardH + Math.max(0, recentWindows.length - 1) * cardGap + stripPad * 2)
                : 0
            readonly property real stripY: Math.max(stageRoot.topOffset,
                Math.round(((modelData ? modelData.height : 900) - stripH) / 2))
            readonly property var overlapInfo: WindowTiling.stageStripOverlaps(
                PlasmaBackend.clients,
                mon,
                activeDesktopId,
                { x: (mon ? mon.x : 0) + 8, y: (mon ? mon.y : 0) + stripY, width: stripW + 8, height: stripH }
            )
            readonly property bool fullscreenHidden: overlapInfo.fullscreen || PlasmaVisuals.activeWindowFullscreen
            readonly property bool overlapHidden: overlapInfo.overlaps
            property bool edgeRevealed: false
            readonly property bool wantsVisible: PlasmaBackend.connected
                && PlasmaBackend.screenLocked === false
                && recentWindows.length > 0
                && !fullscreenHidden
                && (!overlapHidden || edgeRevealed || stripHover.hovered)
            readonly property bool streamsAllowed: wantsVisible && stripWin.visible && stripSlide.value > 0.25

            onFullscreenHiddenChanged: if (fullscreenHidden) edgeRevealed = false
            onOverlapHiddenChanged: if (!overlapHidden) edgeRevealed = false

            Timer {
                id: edgeHideTimer
                interval: 550
                onTriggered: if (!stripHover.hovered && !edgeHotHover.hovered) perScreen.edgeRevealed = false
            }

            function snapshot() {
                var activeStreams = 0;
                for (var i = 0; i < cardRepeater.count; ++i) {
                    var c = cardRepeater.itemAt(i);
                    if (c && c.streamActive) activeStreams++;
                }
                return {
                    screen: monName,
                    windowCount: recentWindows.length,
                    activeStreams: activeStreams,
                    fullscreenHidden: fullscreenHidden,
                    overlapHidden: overlapHidden,
                    visible: wantsVisible,
                    windowIds: recentWindows.map(function (w) { return w.windowId; })
                };
            }

            NativePanelWindow {
                id: stripWin
                screen: perScreen.modelData
                visible: PlasmaBackend.connected && PlasmaBackend.screenLocked === false && perScreen.recentWindows.length > 0 && !perScreen.fullscreenHidden
                anchors { left: true; top: true; bottom: true }
                implicitWidth: Math.round(perScreen.stripW + 24)
                color: "transparent"
                exclusionMode: ExclusionMode.Ignore
                exclusiveZone: 0
                WlrLayershell.namespace: "macshell-stage-manager"
                WlrLayershell.layer: WlrLayer.Top
                WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

                mask: Region {
                    item: perScreen.wantsVisible ? stripBox : noInput
                    Region { item: (!perScreen.fullscreenHidden && perScreen.overlapHidden) ? edgeHotZone : noInput }
                }

                Item { id: noInput; width: 0; height: 0 }

                // 4px left-edge hot zone for revealing the strip when hidden by window overlap.
                Item {
                    id: edgeHotZone
                    x: 0
                    y: stageRoot.topOffset
                    width: 4
                    height: Math.max(80, parent.height - stageRoot.topOffset - stageRoot.bottomOffset)
                    HoverHandler {
                        id: edgeHotHover
                        onHoveredChanged: {
                            if (hovered && !perScreen.fullscreenHidden) {
                                perScreen.edgeRevealed = true;
                                edgeHideTimer.stop();
                            } else if (!hovered && perScreen.overlapHidden) {
                                edgeHideTimer.restart();
                            }
                        }
                    }
                }

                Item {
                    id: stripBox
                    x: Math.round(10 - (1 - stripSlide.value) * (perScreen.stripW + 24))
                    y: perScreen.stripY
                    width: perScreen.stripW
                    height: perScreen.stripH
                    opacity: Math.max(0, Math.min(1, stripSlide.value))
                    visible: opacity > 0.01 && perScreen.stripH > 0

                    Spring {
                        id: stripSlide
                        target: perScreen.wantsVisible ? 1 : 0
                        response: perScreen.wantsVisible ? 0.24 : 0.16
                        damping: 0.92
                        animated: stripWin.visible && !PlasmaVisuals.reducedMotion && !PlasmaVisuals.gaming
                    }

                    HoverHandler {
                        id: stripHover
                        onHoveredChanged: {
                            if (hovered) edgeHideTimer.stop();
                            else if (perScreen.overlapHidden) edgeHideTimer.restart();
                        }
                    }

                    NativeGlassMaterial {
                        anchors.fill: parent
                        windowHost: stripWin
                        cornerR: 16 * stageRoot.uiScale
                        dark: stageRoot.dark
                        tint: stageRoot.bar ? stageRoot.bar.glassOpacity : 0.42
                        role: "panel"
                        registerRegion: true
                    }
                    MenuBorder {
                        z: 2
                        anchors.fill: parent
                        cornerR: 16 * stageRoot.uiScale
                        dark: stageRoot.dark
                        outline: false
                    }

                    Column {
                        x: perScreen.stripPad
                        y: perScreen.stripPad
                        spacing: perScreen.cardGap
                        Repeater {
                            id: cardRepeater
                            model: perScreen.recentWindows
                            delegate: Rectangle {
                                id: stageCard
                                required property var modelData
                                required property int index
                                readonly property bool hovered: cardHover.hovered
                                readonly property bool streamActive: previewLoader.active
                                width: perScreen.cardW
                                height: perScreen.cardH
                                radius: 11 * stageRoot.uiScale
                                scale: cardHoverSpring.value
                                color: hovered
                                    ? (stageRoot.dark ? Qt.rgba(1, 1, 1, 0.16) : Qt.rgba(1, 1, 1, 0.64))
                                    : (stageRoot.dark ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(1, 1, 1, 0.42))
                                border.width: 1
                                border.color: hovered
                                    ? (stageRoot.dark ? Qt.rgba(1, 1, 1, 0.34) : Qt.rgba(0, 0, 0, 0.22))
                                    : (stageRoot.dark ? Qt.rgba(1, 1, 1, 0.14) : Qt.rgba(0, 0, 0, 0.10))

                                HoverHandler { id: cardHover }
                                Spring {
                                    id: cardHoverSpring
                                    target: stageCard.hovered ? 1.03 : 1.0
                                    response: 0.20
                                    damping: 0.90
                                    animated: stripBox.visible && !PlasmaVisuals.reducedMotion && !PlasmaVisuals.gaming
                                }

                                // Global hard cap of 4 concurrent PipeWire streams across all outputs, torn down immediately on hide/overlap/fullscreen/lock.
                                Loader {
                                    id: previewLoader
                                    x: 5; y: 5
                                    width: parent.width - 10
                                    height: parent.height - 28
                                    active: index < 4 && perScreen.streamsAllowed && stageRoot.captureAvailable
                                        && stageRoot.allowedStreamIds.indexOf(stageCard.modelData.windowId) >= 0
                                    source: active ? "NativeWindowPreview.qml" : ""
                                    onLoaded: {
                                        item.window = Qt.binding(function () { return stageCard.modelData; });
                                        item.active = Qt.binding(function () { return perScreen.streamsAllowed; });
                                        item.dark = Qt.binding(function () { return stageRoot.dark; });
                                        item.cornerRadius = 7 * stageRoot.uiScale;
                                        item.fontFamily = stageRoot.fontFamily;
                                    }
                                }

                                Text {
                                    x: 8; y: parent.height - 21
                                    width: parent.width - 16
                                    text: stageCard.modelData.title || stageCard.modelData.appId || qsTr("Window")
                                    textFormat: Text.PlainText
                                    elide: Text.ElideRight
                                    font.family: stageRoot.fontFamily
                                    font.pixelSize: Math.max(10, Math.round(11 * stageRoot.uiScale))
                                    color: stageRoot.dark ? Qt.rgba(1, 1, 1, 0.92) : Qt.rgba(0.10, 0.10, 0.12, 0.92)
                                }

                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        if (stageCard.modelData) stageCard.modelData.activate();
                                        perScreen.edgeRevealed = false;
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
