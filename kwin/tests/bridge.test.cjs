// Contract tests against a mock KWin scripting surface. These are not live
// compositor integration tests. Run with: node kwin/tests/bridge.test.cjs
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

class Signal {
    constructor() { this.handlers = []; }
    connect(handler) { this.handlers.push(handler); }
    emit(...args) { this.handlers.forEach(handler => handler(...args)); }
}

const timers = [];
class QTimer {
    constructor() { this.active = false; this.timeout = new Signal(); timers.push(this); }
    start() { this.active = true; }
    flush() { if (this.active) { this.active = false; this.timeout.emit(); } }
}

const first = {id: "desktop-1", name: "Work", nameChanged: new Signal()};
const second = {id: "desktop-2", name: "Other", nameChanged: new Signal()};
const screen = {name: "eDP-1", geometry: {x: -1920, y: 0, width: 1920, height: 1080}, devicePixelRatio: 1.25,
    geometryChanged: new Signal(), scaleChanged: new Signal()};

function makeWindow(key, extra = {}) {
    return {internalId: key, managed: true, normalWindow: true, caption: "App " + key,
        desktopFileName: "/usr/share/applications/org.test.App.desktop", resourceClass: "test", pid: 123,
        frameGeometry: {x: -1900, y: 40, width: 800, height: 600}, desktops: [first], activities: [], output: screen,
        minimized: false, maximizeMode: 0, fullScreen: false, closeable: true, minimizable: true, maximizable: true,
        fullScreenable: true, frameGeometryChanged: new Signal(), captionChanged: new Signal(), minimizedChanged: new Signal(),
        setMaximize(v, h) { this.maximizeMode = (v ? 1 : 0) | (h ? 2 : 0); },
        closeWindow() { this.closed = true; }, ...extra};
}

const a = makeWindow("window-a");
const b = makeWindow("window-b", {normalWindow: false, dialog: true, minimized: true, desktops: [second], activities: ["other-activity"]});
const panel = makeWindow("panel", {dock: true});
const hiddenTask = makeWindow("hidden-task", {skipTaskbar: true});
const workspace = {stackingOrder: [a, b, panel, hiddenTask], screens: [screen], desktops: [first, second],
    activeWindow: a, activeScreen: screen, currentDesktop: first, currentActivity: "work-activity",
    windowAdded: new Signal(), windowRemoved: new Signal(), windowActivated: new Signal(), currentDesktopChanged: new Signal(),
    cursorPosChanged: new Signal(), screensChanged: new Signal(), desktopsChanged: new Signal(),
    raiseWindow(window) { this.raised = window; }, slotToggleShowDesktop() { this.showDesktopCalls = (this.showDesktopCalls || 0) + 1; }};

const snapshots = [];
const completions = [];
const shortcutCalls = [];
const registeredShortcuts = {};
let next;
function callDBus(_service, _path, _interface, method, ...args) {
    if (method === "PublishState") snapshots.push(JSON.parse(args[0]));
    else if (method === "NextAction") next = args[0];
    else if (method === "Complete") completions.push({...JSON.parse(args[1]), requestId: args[0]});
    else if (method === "SpotlightToggle" || method === "GlassFallback" || method === "CaptureHudToggle" || method === "TilePopoverToggle") shortcutCalls.push(method);
    else throw new Error("Unexpected D-Bus method " + method);
}
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "..", "main.js"), "utf8"), {
    workspace, QTimer, callDBus, console,
    registerShortcut(name, text, key, cb) { registeredShortcuts[name] = {text, key, cb}; return true; }
});
assert.ok(registeredShortcuts["macshell-capture-hud"], "KWin bridge must register macshell-capture-hud shortcut");
registeredShortcuts["macshell-capture-hud"].cb();
assert.ok(shortcutCalls.includes("CaptureHudToggle"), "macshell-capture-hud must invoke CaptureHudToggle over D-Bus");
assert.ok(registeredShortcuts["macshell-tile-popover"], "KWin bridge must register macshell-tile-popover shortcut");
registeredShortcuts["macshell-tile-popover"].cb();
assert.ok(shortcutCalls.includes("TilePopoverToggle"), "macshell-tile-popover must invoke TilePopoverToggle over D-Bus");

function flush() { timers.forEach(timer => timer.flush()); }
function action(command) {
    const callback = next;
    next = null;
    callback(JSON.stringify({requestId: String(completions.length + 1), command}));
    assert.equal(typeof next, "function", "each completed command resumes the long poll");
    flush();
    return completions.at(-1);
}

assert.deepEqual(snapshots[0].windows.map(window => window.id), ["window-a", "window-b"]);
assert.equal(snapshots[0].windows[0].appId, "org.test.App");
assert.equal(snapshots[0].windows[0].geometry.x, -1900);
assert.equal(snapshots[0].outputs[0].scale, 1.25);
assert.equal(snapshots[0].outputs[0].currentDesktopId, "desktop-1");
assert.equal(snapshots[0].windows[1].visible, false);
assert.equal(snapshots[0].capabilities.liveWindowCapture, false);
assert.equal(timers.some(timer => timer.active), false, "idle windows do not poll snapshots");

const beforeMove = snapshots.length;
a.frameGeometry.x = -1800;
a.frameGeometryChanged.emit();
a.frameGeometryChanged.emit();
assert.equal(snapshots.length, beforeMove, "geometry events are coalesced");
flush();
assert.equal(snapshots.length, beforeMove + 1);
assert.equal(snapshots.at(-1).windows[0].geometry.x, -1800);

assert.equal(action({action: "focus", windowId: "window-b"}).ok, true);
assert.equal(workspace.activeWindow, b);
assert.equal(workspace.currentDesktop, second);
assert.equal(workspace.currentActivity, "other-activity");
assert.equal(b.minimized, false);
assert.equal(workspace.raised, b);
assert.equal(action({action: "minimize", windowId: "window-b", value: true}).ok, true);
assert.equal(b.minimized, true);
action({action: "maximize", windowId: "window-a", value: "toggle"});
assert.equal(a.maximizeMode, 3);
action({action: "maximize", windowId: "window-a", value: "toggle"});
assert.equal(a.maximizeMode, 0);
a.maximizeMode = "QVariant(KWin::MaximizeMode, 3)";
action({action: "maximize", windowId: "window-a", value: "toggle"});
assert.equal(a.maximizeMode, 0, "Qt enum wrapper is understood");
action({action: "fullscreen", windowId: "window-a", value: true});
assert.equal(a.fullScreen, true);
action({action: "fullscreen", windowId: "window-a", value: "toggle"});
assert.equal(a.fullScreen, false);
action({action: "moveToDesktop", windowId: "window-a", desktopId: "desktop-2"});
assert.equal(a.desktops[0], second);
action({action: "switchDesktop", desktopId: "desktop-1"});
assert.equal(workspace.currentDesktop, first);
action({action: "close", windowId: "window-a"});
assert.equal(a.closed, true);
action({action: "showDesktop"});
assert.equal(workspace.showDesktopCalls, 1);

assert.equal(action({action: "focus", selector: {appId: "org.test.App"}}).ok, false, "ambiguous selectors are rejected");
assert.equal(action({action: "focus", selector: {appId: "org.test.App", title: "App window-a"}}).ok, true);
assert.equal(action({action: "focus", selector: {title: "$(touch /tmp/no)"}}).ok, false);
assert.equal(action({action: "close", windowId: "panel"}).ok, false, "shell surfaces cannot be targets");
assert.equal(action({action: "focus", windowId: "missing-window"}).ok, false);
a.maximizable = false;
assert.equal(action({action: "maximize", windowId: "window-a", value: true}).ok, false);
assert.equal(action({action: "exec", code: "anything"}).ok, false);

// The click decision reads fresh compositor state, regardless of stale QML ids.
const click = (overrides = {}) => action({action:'dockClick',windowIds:['window-a','window-b'],appId:'org.test.App',minimizeActive:true,...overrides});
a.desktops = [first]; a.activities=[]; a.minimizable=true; a.minimized=false;
b.minimized=false; workspace.currentDesktop=first; workspace.currentActivity='work-activity'; workspace.activeWindow=a;
for (let cycle=0;cycle<5;cycle++) {
    assert.equal(click().operation,'minimize'); assert.equal(a.minimized,true); assert.equal(b.minimized,false);
    workspace.activeWindow=null;
    assert.equal(click().operation,'focus'); assert.equal(workspace.activeWindow,a); assert.equal(a.minimized,false);
}
a.desktops=[second]; workspace.currentDesktop=first; workspace.activeWindow=a;
assert.equal(click().operation,'focus','an active reference on another desktop must switch/focus, never minimize');
assert.equal(workspace.currentDesktop,second); assert.equal(a.minimized,false);
a.desktops=[first]; workspace.currentDesktop=first;
assert.equal(click({minimizeActive:false}).operation,'focus'); assert.equal(a.minimized,false);
workspace.currentDesktop=second; workspace.currentActivity="other-activity"; workspace.activeWindow=b; workspace.windowActivated.emit(b);
assert.equal(click().windowId,'window-b'); assert.equal(b.minimized,true); assert.equal(a.minimized,false);
workspace.activeWindow=null;
action({action:'dockClick',windowIds:['window-b'],appId:'not-canonical',minimizeActive:true});
assert.equal(workspace.currentDesktop,second); assert.equal(b.minimized,false); assert.equal(workspace.activeWindow,b);
assert.equal(click({windowIds:[]}).operation,'minimize','app id resolves a window before the QML model arrives');
assert.equal(click({windowIds:[],appId:'absent'}).found,false);
assert.equal(click({windowIds:['panel'],appId:'absent'}).found,false,'shell surfaces excluded');
a.minimizable=false; workspace.activeWindow=a;
assert.equal(click().operation,'focus','non-minimizable windows remain active');

// Feature-detected per-output desktops, available in newer Plasma 6.
workspace.currentDesktopForScreen = output => output.currentDesktop || first;
workspace.setCurrentDesktopForScreen = (desktop, output) => { output.currentDesktop = desktop; };
action({action: "switchDesktop", desktopId: "desktop-2", outputName: "eDP-1"});
assert.equal(screen.currentDesktop, second);
assert.equal(snapshots.at(-1).outputs[0].currentDesktopId, "desktop-2");
assert.equal(snapshots.at(-1).capabilities.perOutputDesktops, true);

const fresh = makeWindow("new-window");
workspace.stackingOrder.push(fresh);
workspace.windowAdded.emit(fresh);
flush();
assert.equal(snapshots.at(-1).windows.some(window => window.id === "new-window"), true);

// P2.1 Window Tiling & Restore contracts (multi-monitor negative offset + fractional scale)
const priorRect = {x: -1850, y: 110, width: 740, height: 520};
fresh.frameGeometry = {...priorRect};
fresh.output = screen; // geometry {-1920, 0, 1920, 1080}, scale 1.25
assert.equal(snapshots.at(-1).windows.find(w => w.id === "new-window").canRestoreTile, false);
const leftRes = action({action: "tile", windowId: "new-window", preset: "left", margin: 10, topInset: 28, bottomInset: 72});
assert.equal(leftRes.ok, true);
assert.equal(fresh.frameGeometry.x, -1910);
assert.equal(fresh.frameGeometry.y, 38);
assert.equal(fresh.frameGeometry.width, 945);
assert.equal(fresh.frameGeometry.height, 960);
assert.equal(snapshots.at(-1).windows.find(w => w.id === "new-window").canRestoreTile, true);

// Chained tiles keep original pre-tile geometry for Restore
const rightRes = action({action: "tile", windowId: "new-window", preset: "right", margin: 10, topInset: 28, bottomInset: 72});
assert.equal(rightRes.ok, true);
assert.equal(fresh.frameGeometry.x, -1910 + 945 + 10);
assert.equal(fresh.frameGeometry.width, 945);
assert.equal(fresh.frameGeometry.x + fresh.frameGeometry.width, -10);

const tlRes = action({action: "tile", windowId: "new-window", preset: "topLeft", margin: 10, topInset: 28, bottomInset: 72});
assert.equal(tlRes.ok, true);
assert.equal(fresh.frameGeometry.height, 475);

const brRes = action({action: "tile", windowId: "new-window", preset: "bottomRight", margin: 10, topInset: 28, bottomInset: 72});
assert.equal(brRes.ok, true);
assert.equal(fresh.frameGeometry.y, 38 + 475 + 10);
assert.equal(fresh.frameGeometry.y + fresh.frameGeometry.height, 28 + 980 - 10);

const fillRes = action({action: "tile", windowId: "new-window", preset: "fill", margin: 10, topInset: 28, bottomInset: 72});
assert.equal(fillRes.ok, true);
assert.deepEqual({...fresh.frameGeometry}, {x: -1910, y: 38, width: 1900, height: 960});

// Restore returns exact prior geometry and clears canRestoreTile
const restoreRes = action({action: "tile", windowId: "new-window", preset: "restore"});
assert.equal(restoreRes.ok, true);
assert.deepEqual({...fresh.frameGeometry}, priorRect);
assert.equal(snapshots.at(-1).windows.find(w => w.id === "new-window").canRestoreTile, false);
assert.equal(action({action: "tile", windowId: "new-window", preset: "restore"}).ok, false, "restore without prior geometry fails cleanly");

// Center preserves window dimensions and centers inside work area
const centerRes = action({action: "tile", windowId: "new-window", preset: "center", margin: 10, topInset: 28, bottomInset: 72});
assert.equal(centerRes.ok, true);
assert.equal(fresh.frameGeometry.width, 740);
assert.equal(fresh.frameGeometry.height, 520);
assert.equal(fresh.frameGeometry.x, -1920 + Math.round((1920 - 740) / 2));
assert.equal(fresh.frameGeometry.y, 28 + Math.round((980 - 520) / 2));
assert.equal(action({action: "tile", windowId: "new-window", preset: "restore"}).ok, true);

// Maximized window is unmaximized before tiling, and Restore returns exact maximized state
fresh.maximizeMode = 3;
assert.equal(action({action: "tile", windowId: "new-window", preset: "left", margin: 8, topInset: 28}).ok, true);
assert.equal(fresh.maximizeMode, 0);
assert.equal(action({action: "tile", windowId: "new-window", preset: "restore"}).ok, true);
assert.equal(fresh.maximizeMode, 3, "restore returns maximized state");
fresh.maximizeMode = 0;

// Fullscreen window is un-fullscreened before tiling, and Restore returns exact fullscreen state
fresh.fullScreen = true;
assert.equal(action({action: "tile", windowId: "new-window", preset: "right", margin: 8, topInset: 28}).ok, true);
assert.equal(fresh.fullScreen, false);
assert.equal(action({action: "tile", windowId: "new-window", preset: "restore"}).ok, true);
assert.equal(fresh.fullScreen, true, "restore returns fullscreen state");
fresh.fullScreen = false;

// setGeometry direct action
assert.equal(action({action: "setGeometry", windowId: "new-window", geometry: {x: -1800, y: 100, width: 640, height: 480}}).ok, true);
assert.deepEqual({...fresh.frameGeometry}, {x: -1800, y: 100, width: 640, height: 480});

// Non-resizeable window rejected
fresh.resizeable = false;
assert.equal(action({action: "tile", windowId: "new-window", preset: "right"}).ok, false);
fresh.resizeable = true;

workspace.windowRemoved.emit(fresh);
flush();
assert.equal(snapshots.at(-1).windows.some(window => window.id === "new-window"), false);
assert.equal(timers.some(timer => timer.active), false);
console.log("KWin mock contract passed: snapshots, event coalescing, filters, actions, exact selectors, hotplug hooks, desktop compatibility.");
