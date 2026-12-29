// MacShell Plasma: original MacShell UI with a native KWin event bridge.
// Settings are isolated under $XDG_CONFIG_HOME/macshell-plasma.
import QtQuick
import Quickshell
import Quickshell.Io
import "Plasma"

ShellRoot {
    id: macShellRoot
    property bool startupComplete: false
    property bool readySent: false
    readonly property string readyToken: Quickshell.env("MACSHELL_PLASMA_READY_TOKEN") || ""
    readonly property string readyPython: Quickshell.env("MACSHELL_PLASMA_PYTHON") || ""
    readonly property string readyLauncher: Quickshell.env("MACSHELL_PLASMA_LAUNCHER") || ""
    Component.onCompleted: startupComplete = true

    // A live qs process can still be displaying a configuration error. Only
    // acknowledge this launch after the component tree and native models load.
    Process {
        id: readyNotifier
        command: [macShellRoot.readyPython, macShellRoot.readyLauncher, "qml-ready"]
        running: macShellRoot.startupComplete && !macShellRoot.readySent
                 && macShellRoot.readyToken !== "" && macShellRoot.readyPython !== ""
                 && macShellRoot.readyLauncher !== ""
                 && macBar.settingsReady && macDock.settingsReady
                 && PlasmaBackend.connected && Quickshell.screens.length > 0
        onExited: (code, status) => {
            if (code === 0) macShellRoot.readySent = true;
            else console.error("MacShell Plasma could not acknowledge QML startup (exit " + code + ").");
        }
    }

    Binding { target: PlasmaVisuals; property: "gaming"; value: macBar.gaming }

    FontLoader { id: uiFontLoader; source: Qt.resolvedUrl("assets/fonts/OpenRunde-Regular.otf") }
    FontLoader { id: uiBoldFontLoader; source: Qt.resolvedUrl("assets/fonts/OpenRunde-Semibold.otf") }

    Scope {
        id: sharedHub
        readonly property var monData: PlasmaBackend.monitors
        readonly property var glassClients: PlasmaBackend.clients
        property var wallpaperMap: ({})
        readonly property string boldFontFamily: uiBoldFontLoader.status === FontLoader.Ready ? uiBoldFontLoader.name : "Open Runde Semibold"
        property var bar: macBar
        property var dock: macDock
        property var widgets: macWidgets
        property var desktop: desktopIcons
        property var clock: clockApp
        property var about: aboutApp
        function openSettings(pane) { macDock.openPrefs(pane); }
        property bool barWantsGeo: false
        property bool dockWantsGeo: false
        property bool barWantsWallpaper: false
        property bool dockWantsWallpaper: false
        property bool widgetsWantWallpaper: false

        // KWin IDs are not capture handles. Native compositor blur handles the
        // real backdrop; icon previews remain explicit without any screencopy.
        readonly property bool windowCapture: false
        readonly property bool captureQuiet: true
        readonly property bool captureHold: true
        readonly property bool captureCut: true
        readonly property bool glassHold: true
        readonly property bool barHold: true
        readonly property bool previewHold: true
        readonly property bool preClose: false
        readonly property var closingWins: ({})
        readonly property int tlTick: PlasmaBackend.revision
        function tlFor(id) { return null; }
        function closeQuietly(callback) { callback(); }
        function kickGeo() { refreshWallpaper(); }
        function minimizeWindow(window) { if (window) window.setMinimized(true); }
        function hideWindow(window) { minimizeWindow(window); }

        function refreshWallpaper() {
            if (wallpaperQuery.running) return;
            var args = [PlasmaBackend.serviceExecutable, "wallpaper", "--query"];
            for (var i = 0; i < Quickshell.screens.length; ++i)
                args = args.concat(["--monitor", Quickshell.screens[i].name]);
            wallpaperQuery.command = args;
            wallpaperQuery.running = true;
        }
        Process {
            id: wallpaperQuery
            stdout: StdioCollector {
                onStreamFinished: {
                    try {
                        var result = JSON.parse(text);
                        if (!result.ok) return;
                        var map = {}, paths = result.map || {};
                        for (var name in paths) map["wallpaper.monitors." + name] = paths[name];
                        if (result.path) map["wallpaper.default"] = result.path;
                        if (JSON.stringify(map) !== JSON.stringify(sharedHub.wallpaperMap)) sharedHub.wallpaperMap = map;
                    } catch (error) { console.warn("Plasma wallpaper:", error); }
                }
            }
        }
        Timer {
            interval: 15000
            repeat: true
            running: sharedHub.barWantsWallpaper || sharedHub.dockWantsWallpaper || sharedHub.widgetsWantWallpaper
            triggeredOnStart: true
            onTriggered: sharedHub.refreshWallpaper()
        }
        Connections { target: Quickshell; function onScreensChanged() { sharedHub.refreshWallpaper(); } }
    }

    MacBar { id: macBar; hub: sharedHub }
    MacDock { id: macDock; hub: sharedHub; bar: macBar }
    Desktop { id: desktopIcons; hub: sharedHub }
    MacWidgets { id: macWidgets; hub: sharedHub }
    ClockApp { id: clockApp; hub: sharedHub; appEnabled: clockApp.manualOverride ? clockApp.manualVal : macBar.clockAppEnabled }
    AboutApp { id: aboutApp; hub: sharedHub }
    // Opt-in Stage Manager left-edge recent-window strip: off by default, zero cost when disabled.
    Loader {
        id: stageManagerLoader
        active: macBar.settingsReady && macBar.stageManagerEnabled
        source: active ? "StageManagerStrip.qml" : ""
        onLoaded: {
            item.bar = macBar;
            item.dock = macDock;
            item.hub = sharedHub;
        }
    }

    IpcHandler {
        target: "settings"
        function open(): void { macDock.openPrefs("general"); }
        function toggle(): void { macDock.togglePrefs("general"); }
        function pane(id: string): void { macDock.openPrefs(id); }
    }
    IpcHandler {
        target: "clock"
        function open(): void { clockApp.open(); }
        function tab(name: string): void { clockApp.open(name); }
        function stop(): void { clockApp.stopRing(); }
        function snooze(): void { clockApp.snooze(); }
    }
    IpcHandler {
        target: "about"
        function open(): void { aboutApp.open(); }
        function close(): void { aboutApp.close(); }
        function toggle(): void { aboutApp.toggle(); }
    }
    IpcHandler {
        target: "notifications"
        function open(): void { PlasmaBackend.service(["notifications"]); }
    }
    IpcHandler {
        target: "visuals"
        function profile(name: string): string {
            if (["gaming", "balanced", "ultra"].indexOf(name) < 0) return "Unknown profile";
            PlasmaVisuals.setProfile(name);
            macBar.gamingMode = name === "gaming";
            return PlasmaVisuals.backdropMode;
        }
        function renderer(name: string): void { PlasmaVisuals.setRenderer(name); }
        function fallback(): string { PlasmaVisuals.fallbackToNativeBlur(); return "native"; }
        function option(name: string, value: real): void { PlasmaVisuals.setOption(name,value); }
        function status(): string { return JSON.stringify({profile: PlasmaVisuals.profile, renderer:PlasmaVisuals.renderer, effectiveRenderer:PlasmaVisuals.effectiveRenderer, backdrop: PlasmaVisuals.backdropMode, blurAvailable: PlasmaVisuals.compositorBlurAvailable, gaming: PlasmaVisuals.gaming, fullscreenSuspended: PlasmaVisuals.activeWindowFullscreen, refraction: PlasmaVisuals.advanced, trueLiquidGlass: PlasmaVisuals.trueLiquidGlass, activeRegions:PlasmaVisuals.activeRegions, error:PlasmaVisuals.rendererError, liveCapture: false}); }
        function regions(): string { return JSON.stringify(PlasmaVisuals.regions.map(r => r.descriptor)); }
    }
    IpcHandler {
        target: "appearance"
        function mode(name: string): void { PlasmaAppearance.setMode(name); }
        function sync(on: bool): void { PlasmaAppearance.setSyncSystem(on); }
        function csd(on: bool): void { PlasmaAppearance.setCsdEnabled(on); }
        function status(): string { return JSON.stringify(PlasmaAppearance.state); }
    }
    IpcHandler {
        target: "gaming"
        function toggle(): void { macBar.gamingMode = !macBar.gaming; }
        function on(): void { macBar.gamingMode = true; }
        function off(): void { macBar.gamingMode = false; macBar.gamingAutoActive = false; }
    }
    IpcHandler {
        target: "stagemanager"
        function toggle(): bool { macBar.stageManagerEnabled = !macBar.stageManagerEnabled; return macBar.stageManagerEnabled; }
        function set(on: bool): bool { macBar.stageManagerEnabled = on === true; return macBar.stageManagerEnabled; }
        function status(): string {
            if (!macBar.stageManagerEnabled || !stageManagerLoader.item) {
                return JSON.stringify({enabled: macBar.stageManagerEnabled, loaded: false, maxStreams: 4, screens: []});
            }
            var s = stageManagerLoader.item.stripStatus();
            s.loaded = true;
            return JSON.stringify(s);
        }
    }
}
