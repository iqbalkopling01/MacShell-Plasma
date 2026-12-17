// SPDX-License-Identifier: MIT
// Uses the installed KDE public model; does not copy its implementation.
import QtQuick
import org.kde.milou as Milou
import "."

Item {
    id: root
    property string query: ""
    property var results: []
    readonly property bool querying: runner.querying
    readonly property bool filesOnly: /^(file|find)\s+/i.test(query)
    readonly property string nativeQuery: filesOnly ? query.replace(/^(file|find)\s+/i, "").trim() : query.trim()
    signal queryChangeRequested(string text)

    Milou.ResultsModel {
        id: runner
        limit: root.filesOnly ? 30 : 8
        singleRunner: root.filesOnly ? "baloosearch" : ""
        queryString: root.nativeQuery
        // No second copy of the user's search history in MacShell.
        Component.onCompleted: { if (runnerManager) runnerManager.historyEnabled = false; }
        onRowsInserted: rebuild.restart()
        onRowsRemoved: rebuild.restart()
        onDataChanged: rebuild.restart()
        onModelReset: rebuild.restart()
        onLayoutChanged: rebuild.restart()
        onQueryingChanged: rebuild.restart()
        onQueryStringChanged: { root.results = []; rebuild.restart(); }
        onQueryStringChangeRequested: (text, pos) => root.queryChangeRequested(text)
    }
    Timer { id: rebuild; interval: 0; onTriggered: root.updateResults() }

    function updateResults() {
        var next = [], expected = nativeQuery;
        if (expected === "") { results = []; return; }
        for (var row = 0; row < runner.rowCount() && next.length < runner.limit; ++row) {
            var idx = runner.index(row, 0);
            if (runner.data(idx, Milou.ResultsModel.EnabledRole) === false) continue;
            var key = String(runner.data(idx, Milou.ResultsModel.IdRole));
            var title = String(runner.data(idx, Qt.DisplayRole) || "");
            if (!title) continue;
            var subtext = String(runner.data(idx, Milou.ResultsModel.SubtextRole) || "");
            var category = String(runner.data(idx, Milou.ResultsModel.CategoryRole) || "KDE Search");
            var urls = runner.data(idx, Milou.ResultsModel.UrlsRole) || [];
            var firstUrl = urls.length ? String(urls[0]) : "";
            var isFolderCat = category.toLowerCase().indexOf("folder") >= 0;
            next.push({title:title, sub:subtext || category, glyph:isFolderCat ? "folder" : (filesOnly ? "doc" : "search"),
                fileUrl:firstUrl, nativeRunner:true, run:activation(key, expected)});
        }
        results = next;
    }
    function activation(key, expected) {
        return function() {
            // Resolve the stable result ID again: asynchronous ranking can move rows.
            if (root.nativeQuery !== expected || runner.queryString !== expected) return false;
            for (var row = 0; row < runner.rowCount(); ++row) {
                var idx = runner.index(row, 0);
                if (String(runner.data(idx, Milou.ResultsModel.IdRole)) === key
                        && runner.data(idx, Milou.ResultsModel.EnabledRole) !== false) {
                    var urls = runner.data(idx, Milou.ResultsModel.UrlsRole) || [];
                    if (urls.length === 1 && String(urls[0]).indexOf("file://") === 0
                            && !String(urls[0]).toLowerCase().endsWith(".desktop")) {
                        PlasmaBackend.service(["open-path", String(urls[0])]);
                        return true;
                    }
                    return runner.run(idx);
                }
            }
            return false;
        };
    }
}
