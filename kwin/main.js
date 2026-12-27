// SPDX-License-Identifier: MIT
// MacShell Plasma bridge, KWin 6.3+. Loaded only for the daemon's lifetime.
// Commands are typed data from our bridge, never JavaScript source.
(function () {
    "use strict";

    var service = "io.github.macshell.Plasma";
    var path = "/io/github/macshell/Plasma";
    var iface = service;
    var watchedWindows = {};
    var watchedOutputs = [];
    var watchedDesktops = [];
    var deadIds = {};
    var snapshotTimer = new QTimer();
    snapshotTimer.singleShot = true;
    snapshotTimer.interval = 16;

    function text(value) {
        return value === undefined || value === null ? "" : String(value);
    }

    function id(window) { return window ? text(window.internalId) : ""; }
    function desktopId(desktop) { return desktop ? text(desktop.id) : ""; }
    function outputName(output) { return output ? text(output.name) : ""; }

    function connect(object, name, handler) {
        try {
            if (object && object[name] && object[name].connect) {
                object[name].connect(handler);
            }
        } catch (_) { /* Optional signals vary between Plasma minor versions. */ }
    }

    function scheduleSnapshot() {
        if (!snapshotTimer.active) snapshotTimer.start();
    }

    function windows() {
        return workspace.stackingOrder || workspace.windowList();
    }

    function managedApp(window) {
        return window && !deadIds[id(window)] && !window.deleted && window.managed !== false
            && !window.desktopWindow && !window.dock && !window.popupWindow && !window.outline
            && !window.skipTaskbar && (window.normalWindow || window.dialog);
    }

    function appId(window) {
        var name = text(window.desktopFileName || window.resourceClass || window.resourceName);
        return name.replace(/^.*\//, "").replace(/\.desktop$/, "");
    }

    function geometry(rect) {
        return {x: Number(rect.x), y: Number(rect.y), width: Number(rect.width), height: Number(rect.height)};
    }

    function maximizeMode(window) {
        // Qt may expose the enum as a number or a QVariant wrapper.
        var mode = Number(window.maximizeMode);
        if (isFinite(mode)) return mode;
        var serialized = text(window.maximizeMode);
        var match = serialized.match(/(?:,|\()\s*([0-3])\s*\)$/);
        if (match) return Number(match[1]);
        if (serialized.indexOf("MaximizeFull") >= 0) return 3;
        var flags = 0;
        if (serialized.indexOf("MaximizeVertical") >= 0) flags |= 1;
        if (serialized.indexOf("MaximizeHorizontal") >= 0) flags |= 2;
        return flags;
    }

    function desktopForOutput(output) {
        if (typeof workspace.currentDesktopForScreen === "function" && output) {
            return workspace.currentDesktopForScreen(output);
        }
        return workspace.currentDesktop;
    }

    function setDesktop(desktop, output) {
        if (typeof workspace.setCurrentDesktopForScreen === "function" && output) {
            workspace.setCurrentDesktopForScreen(desktop, output);
        } else {
            workspace.currentDesktop = desktop;
        }
    }

    function hasDesktop(window, desktop) {
        if (window.onAllDesktops || window.desktops.length === 0) return true;
        var sought = desktopId(desktop);
        for (var i = 0; i < window.desktops.length; i++) {
            if (desktopId(window.desktops[i]) === sought) return true;
        }
        return false;
    }

    function hasActivity(window) {
        var activities = window.activities || [];
        return activities.length === 0 || activities.indexOf(text(workspace.currentActivity)) >= 0;
    }

    function watchWindow(window) {
        var key = id(window);
        if (!key || watchedWindows[key]) return;
        watchedWindows[key] = true;
        var signals = ["captionChanged", "desktopFileNameChanged", "windowClassChanged", "frameGeometryChanged",
            "activeChanged", "minimizedChanged", "maximizedChanged", "fullScreenChanged", "desktopsChanged",
            "activitiesChanged", "outputChanged", "skipTaskbarChanged", "hiddenChanged", "hiddenByShowDesktopChanged",
            "stackingOrderChanged", "demandsAttentionChanged", "closeableChanged", "minimizeableChanged", "maximizeableChanged",
            "applicationMenuChanged", "hasApplicationMenuChanged"];
        for (var i = 0; i < signals.length; i++) connect(window, signals[i], scheduleSnapshot);
    }

    function watchScreensAndDesktops() {
        var screens = workspace.screens;
        var desktops = workspace.desktops;
        // Keep object identities, not names. A reattached display can reuse its name.
        for (var i = 0; i < screens.length; i++) {
            if (watchedOutputs.indexOf(screens[i]) >= 0) continue;
            watchedOutputs.push(screens[i]);
            connect(screens[i], "geometryChanged", scheduleSnapshot);
            connect(screens[i], "scaleChanged", scheduleSnapshot);
        }
        for (var j = 0; j < desktops.length; j++) {
            if (watchedDesktops.indexOf(desktops[j]) >= 0) continue;
            watchedDesktops.push(desktops[j]);
            connect(desktops[j], "nameChanged", scheduleSnapshot);
            connect(desktops[j], "x11DesktopNumberChanged", scheduleSnapshot);
        }
        // Drop removed QObject wrappers so hotplug does not accumulate references.
        watchedOutputs = watchedOutputs.filter(function (output) { return screens.indexOf(output) >= 0; });
        watchedDesktops = watchedDesktops.filter(function (desktop) { return desktops.indexOf(desktop) >= 0; });
    }

    function makeSnapshot() {
        var all = windows();
        var list = [];
        var screens = [];
        var desktops = [];
        var active = id(workspace.activeWindow);
        var seenActive = false;
        var remainingDeadIds = {};
        for (var i = 0; i < all.length; i++) {
            var window = all[i];
            if (deadIds[id(window)]) {
                remainingDeadIds[id(window)] = true;
                continue;
            }
            watchWindow(window);
            if (!managedApp(window)) continue;
            var key = id(window);
            if (key === active) seenActive = true;
            var desktopIds = [];
            for (var j = 0; j < window.desktops.length; j++) desktopIds.push(desktopId(window.desktops[j]));
            var mode = maximizeMode(window);
            list.push({
                id: key,
                title: text(window.caption),
                appId: appId(window),
                resourceClass: text(window.resourceClass),
                resourceName: text(window.resourceName),
                desktopFileName: text(window.desktopFileName),
                pid: Number(window.pid) || 0,
                active: key === active,
                minimized: !!window.minimized,
                maximized: mode === 3,
                maximizeMode: mode,
                fullscreen: !!window.fullScreen,
                desktopIds: desktopIds,
                onAllDesktops: !!window.onAllDesktops || desktopIds.length === 0,
                output: outputName(window.output),
                geometry: geometry(window.frameGeometry),
                stackingIndex: i,
                type: window.dialog ? "dialog" : "normal",
                visible: !window.minimized && !window.hidden && hasDesktop(window, desktopForOutput(window.output)) && hasActivity(window),
                onCurrentActivity: hasActivity(window),
                activities: Array.prototype.slice.call(window.activities || []),
                demandsAttention: !!window.demandsAttention,
                canMinimize: !!window.minimizable,
                canMaximize: !!window.maximizable,
                canClose: !!window.closeable,
                canFullscreen: !!window.fullScreenable,
                hasApplicationMenu: !!window.hasApplicationMenu,
                // KWin 6.3+ exposes only hasApplicationMenu to scripts. The
                // service/path accessors remain C++-only, so do not fabricate a menu.
                appMenuService: typeof window.applicationMenuServiceName === "string" ? window.applicationMenuServiceName : "",
                appMenuPath: typeof window.applicationMenuObjectPath === "string" ? window.applicationMenuObjectPath : ""
            });
        }
        deadIds = remainingDeadIds;
        for (var s = 0; s < workspace.screens.length; s++) {
            var output = workspace.screens[s];
            var rect = geometry(output.geometry);
            screens.push({name: outputName(output), x: rect.x, y: rect.y, width: rect.width, height: rect.height,
                scale: Number(output.devicePixelRatio) || 1, currentDesktopId: desktopId(desktopForOutput(output)),
                active: output === workspace.activeScreen});
        }
        for (var d = 0; d < workspace.desktops.length; d++) {
            var desktop = workspace.desktops[d];
            desktops.push({id: desktopId(desktop), name: text(desktop.name), index: d + 1});
        }
        return {schemaVersion: 1, windows: list, outputs: screens, desktops: desktops,
            activeWindowId: seenActive ? active : "", activeOutputName: outputName(workspace.activeScreen),
            currentDesktopId: desktopId(workspace.currentDesktop), currentActivity: text(workspace.currentActivity),
            capabilities: {windowControl: true, liveWindowCapture: false,
                perOutputDesktops: typeof workspace.currentDesktopForScreen === "function"}};
    }

    function publish() {
        try {
            callDBus(service, path, iface, "PublishState", JSON.stringify(makeSnapshot()));
        } catch (error) {
            console.error("MacShell Plasma snapshot:", text(error));
            callDBus(service, path, iface, "ReportError", "KWin snapshot failed: " + text(error.message || error));
        }
    }

    function findDesktop(key) {
        var desktops = workspace.desktops;
        for (var i = 0; i < desktops.length; i++) if (desktopId(desktops[i]) === key) return desktops[i];
        throw new Error("Desktop no longer exists");
    }

    function findOutput(name) {
        var screens = workspace.screens;
        for (var i = 0; i < screens.length; i++) if (outputName(screens[i]) === name) return screens[i];
        throw new Error("Output no longer exists");
    }

    function findWindow(command) {
        var list = windows();
        var matches = [];
        for (var i = 0; i < list.length; i++) {
            var window = list[i];
            if (!managedApp(window)) continue;
            if (command.windowId !== undefined) {
                if (id(window) === command.windowId) return window;
            } else if (command.selector) {
                var selector = command.selector;
                if (selector.appId !== undefined && appId(window) !== selector.appId) continue;
                if (selector.title !== undefined && text(window.caption) !== selector.title) continue;
                matches.push(window);
            }
        }
        if (matches.length === 1) return matches[0];
        throw new Error(matches.length > 1 ? "Window selector is ambiguous" : "Window no longer exists");
    }

    function desired(command, current) {
        return command.value === "toggle" ? !current : command.value === true;
    }

    var activationOrder = {}, activationSerial = 0, lastActivated = "";
    function trackActivation() {
        var active = workspace.activeWindow;
        if (managedApp(active) && id(active) !== lastActivated) {
            lastActivated = id(active);
            activationOrder[lastActivated] = ++activationSerial;
        }
    }
    function focusWindow(window) {
        if (!hasActivity(window) && window.activities.length) workspace.currentActivity = window.activities[0];
        if (!hasDesktop(window, desktopForOutput(window.output)) && window.desktops.length)
            setDesktop(window.desktops[0], window.output);
        window.minimized = false;
        workspace.activeWindow = window;
        workspace.raiseWindow(window);
        trackActivation();
    }
    function dockClick(command) {
        trackActivation();
        var list = windows(), candidates = [];
        for (var i = 0; i < list.length; i++) {
            var w = list[i];
            if (managedApp(w) && (command.windowIds.indexOf(id(w)) >= 0 || appId(w) === command.appId))
                candidates.push(w);
        }
        if (!candidates.length) return {found: false};
        var target = candidates.indexOf(workspace.activeWindow) >= 0 ? workspace.activeWindow : null;
        if (!target) {
            var best = -Infinity;
            for (var j = 0; j < candidates.length; j++) {
                var c = candidates[j];
                var score = (hasActivity(c) && hasDesktop(c, desktopForOutput(c.output)) ? 1e9 : 0)
                    + (activationOrder[id(c)] || 0) * 10000 + list.indexOf(c);
                if (score > best) { best = score; target = c; }
            }
        }
        var minimized = command.minimizeActive && workspace.activeWindow === target && hasActivity(target)
            && hasDesktop(target, desktopForOutput(target.output)) && !target.minimized && target.minimizable;
        if (minimized) target.minimized = true;
        else focusWindow(target);
        return {found: true, windowId: id(target), operation: minimized ? "minimize" : "focus"};
    }

    function perform(command) {
        var action = command.action;
        if (action === "dockClick") return dockClick(command);
        if (action === "refresh") { scheduleSnapshot(); return {}; }
        if (action === "showDesktop") { workspace.slotToggleShowDesktop(); return {}; }
        if (action === "switchDesktop") {
            var output = command.outputName ? findOutput(command.outputName) : workspace.activeScreen;
            setDesktop(findDesktop(command.desktopId), output);
            return {};
        }
        var allowed = ["focus", "close", "minimize", "maximize", "fullscreen", "moveToDesktop"];
        if (allowed.indexOf(action) < 0) throw new Error("Unsupported action");
        var window = findWindow(command);
        var key = id(window);
        switch (action) {
        case "focus":
            focusWindow(window);
            break;
        case "close":
            if (!window.closeable) throw new Error("Window cannot be closed");
            window.closeWindow();
            break;
        case "minimize":
            if (!window.minimizable && desired(command, !!window.minimized)) throw new Error("Window cannot be minimized");
            window.minimized = desired(command, !!window.minimized);
            break;
        case "maximize":
            var maximize = desired(command, maximizeMode(window) === 3);
            if (!window.maximizable && maximize) throw new Error("Window cannot be maximized");
            window.setMaximize(maximize, maximize);
            break;
        case "fullscreen":
            var fullscreen = desired(command, !!window.fullScreen);
            if (!window.fullScreenable && fullscreen) throw new Error("Window cannot enter fullscreen");
            window.fullScreen = fullscreen;
            break;
        case "moveToDesktop":
            window.desktops = [findDesktop(command.desktopId)];
            break;
        }
        return {windowId: key};
    }

    function nextAction() {
        callDBus(service, path, iface, "NextAction", function (raw) {
            var message;
            try { message = JSON.parse(text(raw)); } catch (_) { nextAction(); return; }
            if (!message.requestId) { nextAction(); return; }
            var result;
            try {
                result = perform(message.command);
                result.ok = true;
                // This acknowledges that KWin accepted the operation. Wayland clients
                // may commit the resulting size/state on a subsequent frame.
                result.status = "requested";
            } catch (error) {
                result = {ok: false, error: text(error.message || error)};
            }
            callDBus(service, path, iface, "Complete", text(message.requestId), JSON.stringify(result));
            scheduleSnapshot();
            nextAction();
        });
    }

    connect(workspace, "windowActivated", trackActivation);
    trackActivation();
    // Native KGlobalAccel owns modifier-only semantics, repeat suppression and locks.
    // Bindings are assigned transactionally only after QML is ready.
    ["primary", "alternate"].forEach(function (name) {
        registerShortcut("macshell-spotlight-" + name, "MacShell Spotlight (" + name + ")", "", function () {
            callDBus(service, path, iface, "SpotlightToggle");
        });
    });
    // Instant emergency fallback to Native Blur (Balanced) without restarting KWin.
    registerShortcut("macshell-glass-fallback", "MacShell Instant Native Blur Fallback", "Ctrl+Alt+Shift+G", function () {
        callDBus(service, path, iface, "GlassFallback");
    });
    // Tahoe floating Capture & Recording HUD (binding assigned transactionally via plasma_shortcuts.py).
    registerShortcut("macshell-capture-hud", "MacShell Capture & Recording HUD", "", function () {
        callDBus(service, path, iface, "CaptureHudToggle");
    });
    snapshotTimer.timeout.connect(publish);
    connect(workspace, "windowAdded", function (window) { delete deadIds[id(window)]; watchWindow(window); scheduleSnapshot(); });
    connect(workspace, "windowRemoved", function (window) { deadIds[id(window)] = true; delete watchedWindows[id(window)]; delete activationOrder[id(window)]; scheduleSnapshot(); });
    ["windowActivated", "currentDesktopChanged", "currentActivityChanged", "activitiesChanged", "virtualScreenGeometryChanged",
        "screenOrderChanged"].forEach(function (signal) { connect(workspace, signal, scheduleSnapshot); });
    ["screensChanged", "desktopsChanged"].forEach(function (signal) {
        connect(workspace, signal, function () { watchScreensAndDesktops(); scheduleSnapshot(); });
    });
    // activeScreen has no notify signal. Pointer motion only schedules a snapshot
    // when it actually changes to another display, not once for every pointer pixel.
    var lastOutput = outputName(workspace.activeScreen);
    connect(workspace, "cursorPosChanged", function () {
        var current = outputName(workspace.activeScreen);
        if (current !== lastOutput) { lastOutput = current; scheduleSnapshot(); }
    });
    watchScreensAndDesktops();
    publish();
    nextAction();
}());
