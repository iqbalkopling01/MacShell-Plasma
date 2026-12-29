pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root
    property string profile: "balanced"
    property string renderer: "native"
    property string effectiveRenderer: "native"
    property string variant: "clear"
    property bool advancedAvailable: false
    property string rendererError: ""
    property var activeRegions: []
    property var options: ({blur:8,refraction:1,thickness:18,transparency:0.78,tint:0.15,highlight:0.5,shadow:0.5,saturation:1.1,radius:1,dispersion:0.85,rimWidth:22,edgeSoftness:2.0,bevelWidth:10.0,blendRadius:24.0,fillRateSaver:1})
    property bool gaming: false
    readonly property bool activeWindowFullscreen: PlasmaBackend.activeToplevel !== null
        && PlasmaBackend.activeToplevel.visible === true
        && PlasmaBackend.activeToplevel.fullscreen === true
    readonly property bool suspended: gaming || activeWindowFullscreen || !PlasmaBackend.connected || PlasmaBackend.screenLocked
    property bool shuttingDown: false
    property var regions: []
    property int serial: 0
    readonly property bool reducedMotion: gaming || profile === "gaming"
    readonly property bool trueLiquidGlass: !suspended && !reducedMotion && effectiveRenderer === "true-liquid-glass" && advancedAvailable && activeRegions.length > 0
    readonly property bool advanced: !suspended && !reducedMotion && (effectiveRenderer === "advanced" || effectiveRenderer === "true-liquid-glass") && advancedAvailable && activeRegions.length > 0
    readonly property bool compositorBlurAvailable: PlasmaBackend.nativeBlurAvailable
    // Keep native blur on unmatched regions; hosts subtract acknowledged regions.
    readonly property bool nativeBlur: compositorBlurAvailable && !reducedMotion && effectiveRenderer !== "translucent"
    readonly property string backdropMode: trueLiquidGlass ? "kwin-true-liquid-glass" : advanced ? "kwin-advanced-refraction" : nativeBlur ? "kwin-native-blur" : "translucent"
    readonly property var iconSources: {
        try { return JSON.parse(Quickshell.env("MACSHELL_PLASMA_ICON_SOURCES") || "{}"); }
        catch (error) { return ({}); }
    }
    function iconSource(name) { return iconSources[name] || ""; }
    function motion(ms) { return reducedMotion ? Math.min(80, ms) : ms; }
    function materialAlpha(dark, role, tint, refracted) {
        var tinted = variant === "tinted";
        if (refracted === true) return tinted ? (dark ? 0.14 : 0.18) : 0.035;
        var base = role === "bar" ? (dark ? 0.50 : 0.58)
                 : role === "dock" ? (dark ? 0.50 : 0.62)
                 : role === "tooltip" ? 0.76 : (dark ? 0.68 : 0.76);
        var variantShift = tinted ? 0.14 : -0.10;
        return Math.max(0.08, Math.min(0.97, base + variantShift + (tint - 0.42)*0.30
                                      + (0.78-options.transparency)*0.65 + (options.tint-0.15)*0.35));
    }
    function send(message) { if (controller.running) controller.write(JSON.stringify(message) + "\n"); }
    function setRenderer(value) {
        var mode = value === "balanced" ? "native" : value;
        if (["translucent","native","advanced","true-liquid-glass"].indexOf(mode) < 0) return;
        send({op:"preferences",renderer:mode,profile:(mode === "advanced" || mode === "true-liquid-glass") ? "ultra" : "balanced"});
    }
    function fallbackToNativeBlur() {
        send({op:"preferences",renderer:"native",profile:"balanced"});
    }
    function setProfile(value) {
        if (["gaming","balanced","ultra"].indexOf(value) < 0) return;
        var nextRenderer = value === "gaming" ? "translucent"
            : value === "ultra" ? (renderer === "true-liquid-glass" ? "true-liquid-glass" : "advanced")
            : "native";
        send({op:"preferences",profile:value,renderer:nextRenderer});
    }
    function setVariant(value) {
        if (["clear","tinted"].indexOf(value) < 0) return;
        send({op:"preferences",variant:value});
    }
    function setOption(key,value) { var patch = {}; patch[key] = value; send({op:"preferences",options:patch}); }
    function resetDefaults() { send({op:"reset"}); }
    function registerRegion(region) {
        if (regions.indexOf(region) < 0) regions = regions.concat([region]);
        scheduleRegions(); return "glass-" + (++serial);
    }
    function unregisterRegion(region) { regions = regions.filter(r => r !== region); scheduleRegions(); }
    function scheduleRegions() { if (!regionFlush.running) regionFlush.start(); }
    function flushRegions() {
        var surfaces = [];
        for (var i=0;i<regions.length;i++) {
            var region = regions[i];
            if (region && region.descriptor && region.descriptor.visible) surfaces.push(region.descriptor);
        }
        send({op:"surfaces",surfaces:surfaces});
    }
    Timer { id: regionFlush; interval: 16; onTriggered: root.flushRegions() }
    Process {
        id: controller
        command: [Quickshell.env("MACSHELL_PLASMA_PYTHON") || "python3", PlasmaBackend.dataRoot + "/backend/glass.py", "stream"]
        running: true
        stdinEnabled: true
        onStarted: { root.send({op:"suspend",suspended:root.suspended}); root.scheduleRegions(); }
        stdout: SplitParser {
            onRead: line => {
                try {
                    var state=JSON.parse(line);
                    root.profile=state.profile; root.renderer=state.renderer;
                    root.effectiveRenderer=state.effectiveRenderer;
                    if (state.variant === "clear" || state.variant === "tinted") root.variant=state.variant;
                    root.advancedAvailable=state.advancedAvailable === true;
                    root.rendererError=state.rendererError || "";
                    if (JSON.stringify(root.options) !== JSON.stringify(state.options)) root.options=state.options;
                    var ids=state.activeRegions || [];
                    if (JSON.stringify(root.activeRegions) !== JSON.stringify(ids)) root.activeRegions=ids;
                    root.scheduleRegions();
                } catch (e) { console.warn("Glass state:",e); }
            }
        }
        stderr: SplitParser { onRead: line => console.warn("Glass:",line) }
        onExited: {
            root.advancedAvailable=false; root.activeRegions=[];
            root.effectiveRenderer="native";
            if (!root.shuttingDown) retry.restart();
        }
    }
    Timer { id: retry; interval: 3000; onTriggered: controller.running=true }
    onSuspendedChanged: { send({op:"suspend",suspended:suspended}); scheduleRegions(); }
    Component.onDestruction: { shuttingDown=true; retry.stop(); }
}
