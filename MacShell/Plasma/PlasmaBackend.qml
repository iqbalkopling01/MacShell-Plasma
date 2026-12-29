pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Register this singleton with Quickshell's reload lifecycle as well as QML.
Singleton {
    id: bridgeRoot
    readonly property string configRoot: Quickshell.env("MACSHELL_PLASMA_CONFIG_DIR") || ((Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/macshell-plasma")
    readonly property string dataRoot: Quickshell.env("MACSHELL_PLASMA_DATA_DIR") || ((Quickshell.env("XDG_DATA_HOME") || Quickshell.env("HOME") + "/.local/share") + "/macshell-plasma")
    readonly property string bridgeExecutable: Quickshell.env("MACSHELL_PLASMA_BRIDGE") || dataRoot + "/backend/macshell-plasma-bridge"
    readonly property string serviceExecutable: Quickshell.env("MACSHELL_PLASMA_SERVICE") || dataRoot + "/scripts/plasma-service"
    readonly property bool supportsWindowCapture: false
    property bool appMenuViewEnabled: false
    onAppMenuViewEnabledChanged: { if (eventStream.running) eventStream.running=false; }
    property bool connected: false
    property bool screenLocked: true
    property bool notificationAvailable: false
    property bool notificationsInhibited: false
    property string notificationError: "Notification service is unavailable."
    property int appMenuRevision: 0
    property bool nativeBlurAvailable: false
    property bool kdeConnectAvailable: false
    property var osdEvent: null
    property int lastOsdSeq: 0
    property string lastError: ""
    property var windows: []
    property var outputs: []
    property var desktops: []
    property var monitors: []
    property var clients: []
    property string lastActiveWindowId: ""
    property string activeWindowId: ""
    property string activeOutputName: ""
    property string currentDesktopId: ""
    property int revision: 0
    property var windowObjects: ({})
    property string lastSnapshotSignature: ""
    property string monitorsSignature: ""
    property string clientsSignature: ""
    property string windowsSignature: ""
    property bool shuttingDown: false
    readonly property var activeToplevel: windowObjects[activeWindowId] || null
    readonly property var focusedMonitor: monitorForName(activeOutputName) || (monitors.length ? monitors[0] : null)
    readonly property var focusedWorkspace: desktopFor(currentDesktopId)
    readonly property var activeClient: clientFor(activeWindowId)
    property QtObject toplevels: QtObject { readonly property var values: bridgeRoot.windows }

    Component { id: windowComponent; PlasmaWindow { backend: bridgeRoot } }

    function desktopFor(id) {
        for (var i = 0; i < desktops.length; ++i)
            if (String(desktops[i].id) === String(id)) return desktops[i];
        return {id: String(id || ""), name: "", index: 0};
    }
    function monitorForName(name) {
        for (var i = 0; i < monitors.length; ++i) if (monitors[i].name === name) return monitors[i];
        return null;
    }
    function monitorFor(screen) { return screen ? monitorForName(screen.name) : focusedMonitor; }
    function windowFor(id) { return windowObjects[String(id)] || null; }
    function clientFor(id) {
        for (var i = 0; i < clients.length; ++i) if (clients[i].address === String(id)) return clients[i];
        return null;
    }
    function applySnapshot(s, rawSignature) {
        if (!s || s.schemaVersion !== 1 || !Array.isArray(s.windows)
                || !Array.isArray(s.outputs) || !Array.isArray(s.desktops))
            throw new Error("Unsupported or incomplete bridge snapshot");
        // Cached transport heartbeats carry the same sequence and payload. Do
        // not recreate models/delegates for them. A restart can lower sequence,
        // so equality of the entire snapshot is the only skip condition.
        var signature = rawSignature === undefined ? JSON.stringify(s) : String(rawSignature);
        if (signature === lastSnapshotSignature) return false;
        lastSnapshotSignature = signature;
        connected = s.ready === true;
        screenLocked = !connected || s.screenLocked !== false;
        notificationAvailable = connected && s.notificationAvailable === true;
        notificationsInhibited = notificationAvailable && s.notificationsInhibited === true;
        notificationError = notificationAvailable ? "" : String(s.notificationError || "Notification service is unavailable.");
        appMenuRevision = Number(s.appMenuRevision || 0);
        nativeBlurAvailable = connected && !!s.capabilities && s.capabilities.nativeBlurAvailable === true;
        kdeConnectAvailable = connected && s.kdeConnectAvailable === true;
        if (connected && s.osdEvent && Number(s.osdEvent.seq || 0) > lastOsdSeq) {
            lastOsdSeq = Number(s.osdEvent.seq);
            osdEvent = s.osdEvent;
        }
        if (s.error) lastError = String(s.error);
        else if (connected) lastError = "";
        if (!connected) { actionQueue = []; actionCallbacks = []; }
        var nextOutputs = connected ? s.outputs : [];
        var nextDesktops = connected ? s.desktops : [];
        if (JSON.stringify(outputs) !== JSON.stringify(nextOutputs)) outputs = nextOutputs;
        if (JSON.stringify(desktops) !== JSON.stringify(nextDesktops)) desktops = nextDesktops;
        currentDesktopId = connected ? String(s.currentDesktopId || "") : "";
        activeOutputName = connected ? String(s.activeOutputName || "") : "";

        // The existing shaders expect physical monitor sizes but logical window rectangles.
        // Convert only at this rendering boundary. All commands use native KWin IDs.
        var mons = [], outputIds = {};
        for (var i = 0; i < outputs.length; ++i) {
            var o = outputs[i], scale = Number(o.scale) || 1;
            outputIds[o.name] = i;
            mons.push({id: i, name: o.name, description: o.name,
                       x: o.x, y: o.y, width: o.width * scale, height: o.height * scale,
                       scale: scale, transform: 0, refreshRate: o.refreshRate || 0,
                       activeWorkspace: desktopFor(o.currentDesktopId || currentDesktopId),
                       specialWorkspace: {id: "", name: ""}, focused: o.name === activeOutputName});
        }
        var monitorKey = JSON.stringify(mons);
        if (monitorKey !== monitorsSignature) { monitors = mons; monitorsSignature = monitorKey; }
        var nextObjects = {}, list = [], renderClients = [], listIdentity = [];
        var sourceWindows = connected ? s.windows : [];
        for (var j = 0; j < sourceWindows.length; ++j) {
            var w = sourceWindows[j], id = String(w.id || "");
            if (!id) continue;
            if (nextObjects[id]) continue;
            var object = windowObjects[id] || windowComponent.createObject(bridgeRoot);
            if (!object) { lastError = "Unable to create a Plasma window model."; continue; }
            object.applyState(w);
            nextObjects[id] = object;
            list.push(object);
            listIdentity.push([id, w.appId, w.title, w.desktopFileName, w.resourceClass, w.resourceName]);
            var g = w.geometry || {}, ids = w.desktopIds || [], ws = ids[0] || currentDesktopId;
            var mon = mons[outputIds[w.output]];
            // A window can belong to several desktops. Render it on this
            // output's currently visible desktop if that is one of them.
            if (mon && (w.onAllDesktops || ids.indexOf(mon.activeWorkspace.id) >= 0)) ws = mon.activeWorkspace.id;
            renderClients.push({address: id, title: w.title, "class": w.appId, pid: w.pid,
                at: [g.x || 0, g.y || 0], size: [g.width || 0, g.height || 0],
                monitor: outputIds[w.output] === undefined ? -1 : outputIds[w.output], workspace: desktopFor(ws),
                mapped: true, hidden: w.visible === false || w.minimized === true || w.onCurrentActivity === false,
                floating: !w.maximized && !w.fullscreen,
                fullscreen: w.fullscreen ? 2 : (w.maximized ? 1 : 0),
                pinned: w.onAllDesktops === true, focusHistoryID: w.active ? 0 : 1,
                stackingIndex: w.stackingIndex || 0});
        }
        var old = windowObjects;
        windowObjects = nextObjects;
        var clientKey = JSON.stringify(renderClients);
        if (clientKey !== clientsSignature) { clients = renderClients; clientsSignature = clientKey; }
        // Geometry updates change the window objects themselves. Keep the
        // toplevel collection stable so the Dock does not rebuild every frame.
        var windowKey = JSON.stringify(listIdentity);
        if (windowKey !== windowsSignature) { windows = list; windowsSignature = windowKey; }
        var selected = connected ? String(s.activeWindowId || "") : "";
        activeWindowId = nextObjects[selected] ? selected : "";
        if (activeWindowId) lastActiveWindowId = activeWindowId;
        if (!connected) lastActiveWindowId = "";
        revision++;
        // Let delegates release references before deleting windows that disappeared.
        for (var key in old) if (!nextObjects[key]) old[key].destroy(1000);
        return true;
    }

    function markDisconnected(message) {
        applySnapshot({schemaVersion: 1, ready: false, error: message,
            windows: [], outputs: [], desktops: [], activeWindowId: "", currentDesktopId: "", activeOutputName: ""});
    }

    Process {
        id: eventStream
        command: [bridgeRoot.bridgeExecutable, "stream"].concat(bridgeRoot.appMenuViewEnabled ? ["--appmenus"] : [])
        running: true
        stdout: SplitParser {
            onRead: data => {
                try { bridgeRoot.applySnapshot(JSON.parse(data), data); }
                catch (e) { bridgeRoot.markDisconnected("Invalid bridge snapshot: " + e); }
            }
        }
        stderr: SplitParser { onRead: data => console.warn("MacShell Plasma bridge:", data) }
        onRunningChanged: {
            if (!running && !bridgeRoot.shuttingDown) {
                bridgeRoot.markDisconnected("The KWin state stream stopped.");
                reconnect.restart();
            }
        }
    }
    Timer { id: reconnect; interval: 2000; onTriggered: eventStream.running = true }

    property var actionQueue: []
    property var actionCallbacks: []
    property var currentActionCallback: null
    function action(command, callback) {
        if (!connected) { lastError = "The KWin bridge is disconnected."; return false; }
        if (!command || typeof command !== "object" || Array.isArray(command) || typeof command.action !== "string") {
            lastError = "Invalid KWin action.";
            return false;
        }
        if (actionQueue.length >= 64) { lastError = "The KWin action queue is full."; return false; }
        var next = actionQueue.slice();
        // Freeze the request as one JSON argv value while it is queued.
        next.push(JSON.stringify(command));
        actionQueue = next;
        actionCallbacks = actionCallbacks.concat([callback || null]);
        sendNextAction();
        return true;
    }
    function sendNextAction() {
        if (!connected || shuttingDown) { actionQueue = []; actionCallbacks = []; return; }
        if (actionProcess.running || !actionQueue.length) return;
        var next = actionQueue.slice(), request = next.shift();
        actionQueue = next;
        var callbacks = actionCallbacks.slice();
        currentActionCallback = callbacks.shift() || null; actionCallbacks = callbacks;
        actionProcess.command = [bridgeExecutable, "action", request];
        actionProcess.running = true;
    }
    Process {
        id: actionProcess
        stdout: StdioCollector {
            onStreamFinished: {
                try { var r = JSON.parse(text); if (r.error) bridgeRoot.lastError = String(r.error); bridgeRoot.finishAction(r); }
                catch (e) { if (text.trim()) console.warn("MacShell Plasma action:", text); }
            }
        }
        stderr: SplitParser { onRead: data => { bridgeRoot.lastError = data; console.warn(data); } }
        onExited: { bridgeRoot.finishAction({ok:false, error:"Action ended without a response"}); Qt.callLater(bridgeRoot.sendNextAction); }
    }
    function finishAction(result) {
        var callback = currentActionCallback; currentActionCallback = null;
        if (callback) callback(connected ? result : {ok:false, error:"Bridge disconnected"});
    }
    function service(args) { Quickshell.execDetached([serviceExecutable].concat(args)); }
    Component.onDestruction: { shuttingDown = true; reconnect.stop(); actionQueue = []; actionCallbacks = []; }
}
