// Execute the actual JS functions embedded in our QML against small QObject
// stand-ins. This tests data/model behavior, not Qt rendering or Process runtime.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const qmlRoot = path.join(__dirname, "..", "..", "MacShell", "Plasma");

function qmlFunctions(filename) {
    const source = fs.readFileSync(path.join(qmlRoot, filename), "utf8");
    const functions = [];
    const pattern = /^    function \w+\([^\n]*\) \{/gm;
    let match;
    while ((match = pattern.exec(source))) {
        const start = match.index;
        let cursor = pattern.lastIndex, depth = 1, mode = "code", quote = "";
        for (; cursor < source.length && depth; cursor++) {
            const char = source[cursor], next = source[cursor + 1];
            if (mode === "string") {
                if (char === "\\") cursor++;
                else if (char === quote) mode = "code";
            } else if (mode === "line") {
                if (char === "\n") mode = "code";
            } else if (mode === "block") {
                if (char === "*" && next === "/") { mode = "code"; cursor++; }
            } else if (char === '"' || char === "'") { mode = "string"; quote = char; }
            else if (char === "/" && next === "/") { mode = "line"; cursor++; }
            else if (char === "/" && next === "*") { mode = "block"; cursor++; }
            else if (char === "{") depth++;
            else if (char === "}") depth--;
        }
        assert.equal(depth, 0, "balanced function body in " + filename);
        functions.push(source.slice(start, cursor));
        pattern.lastIndex = cursor;
    }
    assert.ok(functions.length > 0);
    return functions.join("\n");
}

const created = [];
const adapter = {connected: false, lastError: "", windows: [], outputs: [], desktops: [], monitors: [], clients: [],
    activeWindowId: "", activeOutputName: "", currentDesktopId: "", revision: 0, windowObjects: {},
    lastSnapshotSignature: "", monitorsSignature: "", clientsSignature: "", windowsSignature: "", shuttingDown: false,
    actionQueue: [], actionCallbacks: [], currentActionCallback:null, actionProcess: {running: false}, bridgeExecutable: "/test/bridge", console};
adapter.bridgeRoot = adapter;
adapter.windowComponent = {createObject() {
    const object = {state: {}, stateSignature: "", backend: adapter, destroyed: [], destroy(delay) { this.destroyed.push(delay); }};
    for (const name of ["canMinimize", "canMaximize", "canFullscreen", "canClose", "minimized", "maximized", "fullscreen"]) {
        Object.defineProperty(object, name, {get() { return this.state[name] === true; }});
    }
    Object.defineProperty(object, "windowId", {get() { return String(this.state.id || ""); }});
    vm.createContext(object);
    vm.runInContext(qmlFunctions("PlasmaWindow.qml"), object);
    created.push(object);
    return object;
}};
vm.createContext(adapter);
vm.runInContext(qmlFunctions("PlasmaBackend.qml"), adapter);

const uuid = "{26e597e4-1077-4090-a239-346098b7f300}";
const state = {schemaVersion: 1, ready: true, error: "", sequence: 42,
    activeWindowId: uuid, activeOutputName: "DP-1", currentDesktopId: "desktop-2",
    outputs: [{name: "DP-1", x: -1600, y: 0, width: 1600, height: 900, scale: 1.5, currentDesktopId: "desktop-2"}],
    desktops: [{id: "desktop-1", name: "One", index: 1}, {id: "desktop-2", name: "Two", index: 2}],
    windows: [{id: uuid, appId: "org.test.App", title: "Test", pid: 12, active: true, canMinimize: true,
        canClose: true, canMaximize: true, canFullscreen: true, geometry: {x: -1500, y: 30, width: 800, height: 600},
        output: "DP-1", desktopIds: ["desktop-1", "desktop-2"], visible: true, onCurrentActivity: true}]};
adapter.applySnapshot(state);
assert.equal(adapter.windowFor(uuid).windowId, uuid, "UUID remains an opaque string");
assert.equal(adapter.clients[0].workspace.id, "desktop-2", "multi-desktop window uses visible desktop");
assert.equal(adapter.clients[0].at[0], -1500);
assert.equal(adapter.monitors[0].width, 2400, "shader compatibility boundary scales display size only");
assert.equal(adapter.monitors[0].x, -1600);
const object = adapter.windows[0], collection = adapter.windows, monitors = adapter.monitors;
const revision = adapter.revision;
adapter.applySnapshot(JSON.parse(JSON.stringify(state)));
assert.equal(adapter.revision, revision, "unchanged transport heartbeat does not update models");
assert.equal(created.length, 1);

state.sequence++;
state.windows[0].geometry.x = -1400;
adapter.applySnapshot(state);
assert.equal(adapter.windows[0], object, "window QObject identity survives geometry changes");
assert.equal(adapter.windows, collection, "geometry change does not rebuild Dock collection");
assert.equal(adapter.monitors, monitors, "geometry change does not replace monitor collection");
assert.equal(object.state.geometry.x, -1400);
state.sequence++;
state.windows[0].onCurrentActivity = false;
adapter.applySnapshot(state);
assert.equal(adapter.clients[0].hidden, true, "other-activity window cannot cover the visible screen");

adapter.actionProcess.running = true;
const command = {action: "focus", windowId: uuid};
assert.equal(adapter.action(command), true);
command.windowId = "changed-after-enqueue";
assert.equal(JSON.parse(adapter.actionQueue[0]).windowId, uuid, "queued action is immutable data");
adapter.markDisconnected("Lost connection");
assert.equal(adapter.windows.length, 0);
assert.equal(adapter.activeWindowId, "");
assert.equal(adapter.actionQueue.length, 0, "disconnect does not replay old actions");
assert.deepEqual(object.destroyed, [1000], "removed model schedules destruction once");
assert.equal(adapter.action({action: "showDesktop"}), false);
state.sequence = 1;
adapter.applySnapshot(state);
assert.equal(adapter.connected, true, "new daemon with a lower sequence reconnects");
assert.equal(adapter.windows.length, 1);
assert.equal(created.length, 2);
assert.throws(() => adapter.applySnapshot({schemaVersion: 1, windows: []}), /incomplete/);

adapter.actionProcess.running = false;
adapter.windows[0].activate();
assert.equal(adapter.actionProcess.command.length, 3);
assert.equal(adapter.actionProcess.command[0], "/test/bridge");
assert.equal(JSON.parse(adapter.actionProcess.command[2]).windowId, uuid);
adapter.actionProcess.running = true;
const restored = adapter.windows[0];
restored.state = {...restored.state, canFullscreen: false, fullscreen: true};
restored.setFullscreen("toggle");
assert.equal(JSON.parse(adapter.actionQueue.at(-1)).action, "fullscreen", "restoring an existing mode remains available");
console.log("QML adapter JS contract passed: UUIDs, stable objects/collections, geometry/scaling, desktop/activity visibility, heartbeats, reconnect, bounded action lifecycle.");

// Completion belongs to one queued request and cannot trigger launch after disconnect.
adapter.connected=true; adapter.actionQueue=[]; adapter.actionCallbacks=[]; adapter.currentActionCallback=null; adapter.actionProcess.running=true;
let results=[];
adapter.action({action:'dockClick',windowIds:[],appId:'safe',minimizeActive:true}, r=>results.push(r));
adapter.actionProcess.running=false; adapter.sendNextAction();
adapter.finishAction({ok:true,found:false}); adapter.finishAction({ok:false});
assert.equal(results.length,1); assert.equal(results[0].found,false);
adapter.actionProcess.running=false;
adapter.action({action:'dockClick',windowIds:[],appId:'safe',minimizeActive:true},r=>results.push(r));
adapter.markDisconnected('test'); adapter.finishAction({ok:true,found:false});
assert.equal(results[1].ok,false); assert.equal(adapter.actionCallbacks.length,0);

// A normal window-state update must not discard callbacks still queued for dispatch.
adapter.connected=true; adapter.actionQueue=[]; adapter.actionCallbacks=[]; adapter.actionProcess.running=true;
adapter.action({action:'dockClick',windowIds:[],appId:'safe',minimizeActive:true}, r=>results.push(r));
state.sequence=100; state.capabilities={nativeBlurAvailable:true}; adapter.applySnapshot(state);
assert.equal(adapter.actionCallbacks.length,1); assert.equal(adapter.nativeBlurAvailable,true);
adapter.actionProcess.running=false; adapter.sendNextAction(); adapter.finishAction({ok:true,found:false});
assert.equal(results.length,3);
