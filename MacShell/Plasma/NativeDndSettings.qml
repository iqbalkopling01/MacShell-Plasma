// SPDX-License-Identifier: MIT
// Uses Plasma's shared settings; never registers a notification server.
import QtQuick
import org.kde.notificationmanager as NotificationManager

Item {
    id: root
    visible: false
    property bool manual: false
    property string error: ""
    NotificationManager.Settings { id: settings; onSettingsChanged: root.refresh() }
    function refresh() {
        const until = settings.notificationsInhibitedUntil.getTime();
        const previous = manual;
        manual = !isNaN(until) && until > Date.now();
        if (manual !== previous) error = "";
        expiry.stop();
        if (manual) { expiry.interval = Math.max(1, Math.min(2147483647, until - Date.now() + 1)); expiry.start(); }
    }
    function setManual(value) {
        error = "";
        try {
            if (value) {
                const until = new Date();
                until.setFullYear(until.getFullYear() + 1);
                settings.notificationsInhibitedUntil = until;
            } else settings.notificationsInhibitedUntil = undefined;
            settings.save();
            settings.load();
            refresh();
            if (manual !== value) error = "KDE could not save Do Not Disturb.";
        } catch (e) { error = "KDE could not change Do Not Disturb: " + e; }
    }
    function setForDuration(durationMs) {
        error = "";
        var ms = Number(durationMs);
        if (!isFinite(ms) || ms <= 0) { setManual(false); return; }
        try {
            settings.notificationsInhibitedUntil = new Date(Date.now() + ms);
            settings.save();
            settings.load();
            refresh();
            if (!manual) error = "KDE could not save timed Do Not Disturb.";
        } catch (e) { error = "KDE could not change Do Not Disturb: " + e; }
    }
    Timer { id: expiry; onTriggered: root.refresh() }
    Component.onCompleted: refresh()
}
