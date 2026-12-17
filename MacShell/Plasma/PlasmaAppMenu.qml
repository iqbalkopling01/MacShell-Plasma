pragma Singleton
import QtQuick
import QtQml.Models
import Quickshell
import Quickshell.Io
import org.kde.taskmanager as TaskManager

Singleton {
    id: root
    property var titles: []
    property string token: ""
    property string error: "Application menu unavailable"
    property string endpoint: ""
    property string boundWindow: ""
    property var callback: null
    property var response: null
    property bool invalidated: false
    property int generation: 0
    property int requestGeneration: 0
    signal changed()
    IpcHandler {
        target: "appmenu"
        function status(): string { return JSON.stringify({titles:root.titles,error:root.error,windowId:root.boundWindow,available:!!root.token,locked:PlasmaBackend.screenLocked,endpoint:root.endpoint}); }
    }
    TaskManager.TasksModel { id: tasks; groupMode: TaskManager.TasksModel.GroupDisabled; launcherList: [] }
    Instantiator {
        id: rows
        model: tasks
        delegate: QtObject {
            required property var model
            property string service: String(model.ApplicationMenuServiceName || "")
            property string path: String(model.ApplicationMenuObjectPath || "")
            property var ids: model.WinIdList || []
            onServiceChanged: refresh.restart()
            onPathChanged: refresh.restart()
            onIdsChanged: refresh.restart()
        }
        onObjectAdded: refresh.restart()
        onObjectRemoved: refresh.restart()
    }
    function normalized(id) { return String(id).replace(/[{}]/g, "").toLowerCase(); }
    function reset() {
        generation++; token = ""; titles = []; boundWindow = ""; endpoint = "";
        changed(); refresh.restart();
    }
    function bind() {
        if (!PlasmaBackend.connected || PlasmaBackend.screenLocked || process.running) return;
        var id = PlasmaBackend.activeWindowId;
        for (var i = 0; i < rows.count; ++i) {
            var row = rows.objectAt(i);
            if (!row || !row.service || !row.path) continue;
            for (var j = 0; j < row.ids.length; ++j) {
                if (normalized(row.ids[j]) !== normalized(id)) continue;
                var key = id + "|" + row.service + "|" + row.path;
                if (endpoint === key && token) return;
                endpoint = key; boundWindow = id;
                request({action:"bind", windowId:id, service:row.service, path:row.path}, function(r) {
                    if (r.ok) { token=r.token; titles=r.menu.children.filter(function(item) {return item.visible && !item.separator;}); error=""; }
                    else { token=""; titles=[]; error=r.error || "Application menu unavailable"; }
                    changed();
                });
                return;
            }
        }
        token=""; titles=[]; error="Application does not export a supported global menu"; changed();
    }
    function request(command, done) {
        if (process.running || PlasmaBackend.screenLocked) { done({ok:false,error:"Application menu busy or locked"}); return; }
        requestGeneration = generation; callback=done;
        process.command=[PlasmaBackend.bridgeExecutable,"appmenu",JSON.stringify(command)]; process.running=true;
    }
    function open(id, done, prepare) { request({action:prepare===false?"refresh":"open",token:token,id:id},done); }
    function click(id, done) { request({action:"click",token:token,id:id},done); }
    function refreshTree() {
        if (!token || PlasmaBackend.screenLocked) return;
        if (process.running) { invalidated=true; return; }
        invalidated=false;
        request({action:"refresh",token:token,id:0},function(r) {
            if(r.ok) titles=r.menu.children.filter(function(item){return item.visible && !item.separator;});
            else { token=""; titles=[]; error=r.error || "Application menu unavailable"; }
            changed();
        });
    }
    Timer { id: treeRefresh; interval:60; onTriggered:root.refreshTree() }
    Timer { id: refresh; interval:100; onTriggered:root.bind() }
    Connections {
        target: PlasmaBackend
        function onActiveWindowIdChanged() { root.reset(); }
        function onScreenLockedChanged() { root.reset(); }
        function onConnectedChanged() { root.reset(); }
        function onAppMenuRevisionChanged() { treeRefresh.restart(); }
    }
    Process {
        id: process
        stdout: StdioCollector { onStreamFinished: {
            try { root.response=JSON.parse(text); }
            catch(e) { root.response={ok:false,error:"Invalid application menu response"}; }
        } }
        onExited: {
            var cb=root.callback, result=root.response || {ok:false,error:"Application menu disconnected"};
            var completedGeneration=root.requestGeneration;
            root.callback=null; root.response=null;
            // Finish only after Process.running becomes false. A layout signal
            // may need a follow-up read from the callback; never report it busy
            // merely because stdout closed just before process exit.
            Qt.callLater(function() {
                if(cb && completedGeneration===root.generation) cb(result);
                if(completedGeneration!==root.generation) refresh.restart();
                else if(root.invalidated) treeRefresh.restart();
            });
        }
    }
}
