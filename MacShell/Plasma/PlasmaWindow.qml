// MIT. Stable window objects backed by KWin's scripting API, not Wayland capture handles.
import QtQuick

QtObject {
    property var backend: null
    property var state: ({})
    property string stateSignature: ""
    readonly property string windowId: String(state.id || "")
    readonly property string title: String(state.title || "")
    readonly property string appId: String(state.appId || "")
    readonly property string desktopFileName: String(state.desktopFileName || "")
    readonly property string resourceClass: String(state.resourceClass || "")
    readonly property string resourceName: String(state.resourceName || "")
    readonly property int pid: Number(state.pid) || 0
    readonly property bool activated: state.active === true
    readonly property bool minimized: state.minimized === true
    readonly property bool maximized: state.maximized === true
    readonly property bool fullscreen: state.fullscreen === true
    readonly property bool canMinimize: state.canMinimize === true
    readonly property bool canMaximize: state.canMaximize === true
    readonly property bool canClose: state.canClose === true
    readonly property bool canFullscreen: state.canFullscreen === true
    readonly property bool canRestoreTile: state.canRestoreTile === true
    readonly property bool onAllDesktops: state.onAllDesktops === true
    readonly property bool visible: state.visible === true
    readonly property bool onCurrentActivity: state.onCurrentActivity !== false
    readonly property bool demandsAttention: state.demandsAttention === true
    readonly property bool hasApplicationMenu: state.hasApplicationMenu === true
    readonly property string appMenuService: String(state.appMenuService || "")
    readonly property string appMenuPath: String(state.appMenuPath || "")
    readonly property var desktopIds: state.desktopIds || []
    readonly property string output: String(state.output || "")
    readonly property var geometry: state.geometry || ({x: 0, y: 0, width: 0, height: 0})

    function applyState(next) {
        var signature = JSON.stringify(next);
        if (signature === stateSignature) return;
        state = next;
        stateSignature = signature;
    }
    function activate() { if (backend && windowId) backend.action({action: "focus", windowId: windowId}); }
    function close() { if (backend && windowId && canClose) backend.action({action: "close", windowId: windowId}); }
    function setMinimized(value) {
        if (backend && windowId && (canMinimize || value === false || (value === "toggle" && minimized)))
            backend.action({action: "minimize", windowId: windowId, value: value});
    }
    function setMaximized(value) {
        if (backend && windowId && (canMaximize || value === false || (value === "toggle" && maximized)))
            backend.action({action: "maximize", windowId: windowId, value: value});
    }
    function setFullscreen(value) {
        if (backend && windowId && (canFullscreen || value === false || (value === "toggle" && fullscreen)))
            backend.action({action: "fullscreen", windowId: windowId, value: value});
    }
    function tile(preset, opts) {
        if (!backend || !windowId || !preset) return false;
        var req = {action: "tile", windowId: windowId, preset: String(preset)};
        if (opts && opts.margin !== undefined) req.margin = Number(opts.margin);
        if (opts && opts.topInset !== undefined) req.topInset = Number(opts.topInset);
        if (opts && opts.bottomInset !== undefined) req.bottomInset = Number(opts.bottomInset);
        return backend.action(req);
    }
}
