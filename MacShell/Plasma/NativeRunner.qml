// SPDX-License-Identifier: MIT
// Optional KDE search integration. Loading failures leave the existing UI usable.
import QtQuick

Item {
    id: root
    visible: false
    property bool enabledForSearch: false
    property string query: ""
    readonly property bool available: backend.status === Loader.Ready
    readonly property bool querying: enabledForSearch && backend.item ? backend.item.querying : false
    readonly property var results: enabledForSearch && backend.item ? backend.item.results : []
    readonly property string error: backend.status === Loader.Error ? "KDE search is unavailable." : ""
    signal queryChangeRequested(string text)

    Loader {
        id: backend
        // Runner initialization can block the GUI thread for hundreds of ms.
        // Keep one native model warm; closed/locked surfaces submit no query.
        active: true
        asynchronous: true
        source: "KRunnerResults.qml"
        onLoaded: {
            item.query = Qt.binding(function() { return root.enabledForSearch ? root.query : ""; });
            item.queryChangeRequested.connect(root.queryChangeRequested);
        }
    }
}
