// SPDX-License-Identifier: MIT
import QtQuick

Item {
    id: root
    visible: false
    readonly property bool available: backend.status === Loader.Ready && PlasmaBackend.notificationAvailable
    readonly property bool effective: available && PlasmaBackend.notificationsInhibited
    readonly property bool manual: backend.item ? backend.item.manual : false
    readonly property real inhibitedUntilMs: (backend.item && manual) ? backend.item.inhibitedUntilMs : 0
    readonly property bool externallyManaged: effective && !manual
    readonly property bool busy: confirm.running
    property string confirmationError: ""
    property bool requested: false
    readonly property string error: backend.status === Loader.Error ? "KDE notification controls are unavailable." :
        !PlasmaBackend.notificationAvailable ? PlasmaBackend.notificationError :
        backend.item && backend.item.error ? backend.item.error : confirmationError
    readonly property string statusText: error || (!available ? "Unavailable" : busy ? "Applying…" :
        externallyManaged ? "Paused by Plasma" : effective ? "On" : "Off")
    function setManual(value) {
        if (!available) return;
        confirm.stop();
        confirmationError = "";
        requested = value === true;
        backend.item.setManual(requested);
        if (!backend.item.error && effective !== requested) confirm.restart();
    }
    function setUntil(epochMs) {
        if (!available) return;
        confirm.stop();
        confirmationError = "";
        var ms = Number(epochMs);
        requested = isFinite(ms) && ms > Date.now();
        backend.item.setUntil(epochMs);
        if (!backend.item.error && effective !== requested) confirm.restart();
    }
    function setForDuration(durationMs) {
        if (!available) return;
        confirm.stop();
        confirmationError = "";
        var ms = Number(durationMs);
        requested = isFinite(ms) && ms > 0;
        backend.item.setForDuration(durationMs);
        if (!backend.item.error && effective !== requested) confirm.restart();
    }
    function toggle() { setManual(!manual); }
    Loader { id: backend; source: "NativeDndSettings.qml" }
    Timer {
        id: confirm
        interval: 1500
        onTriggered: {
            if (root.available && root.effective !== root.requested)
                root.confirmationError = root.requested ? "KDE has not confirmed paused notifications." :
                    "Plasma still pauses notifications; check its notification controls.";
        }
    }
    Connections {
        target: backend.item
        function onManualChanged() {
            if (root.manual !== root.requested) { confirm.stop(); root.confirmationError = ""; }
        }
    }
    Connections {
        target: PlasmaBackend
        function onNotificationsInhibitedChanged() {
            if (root.effective === root.requested) { confirm.stop(); root.confirmationError = ""; }
        }
        function onNotificationAvailableChanged() { if (!PlasmaBackend.notificationAvailable) confirm.stop(); }
    }
}
