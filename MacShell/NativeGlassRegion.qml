import QtQuick
import QtQml.Models
import Quickshell
import "Plasma"

Region {
    id: region
    required property Item target
    property bool enabled: true
    property var explicitHost: null
    readonly property var host: explicitHost || (target ? target.QsWindow.window : null)
    property var registeredHost: null
    property real logicalRadius: 0
    property real blendRadius: 0
    property var subRects: []
    property string regionId: ""
    // Read effective visibility imperatively after Qt's visibility/mask signal
    // propagation. A binding that traverses ancestors re-enters itself when a
    // native blur mask causes effective Item visibility to be recomputed.
    property real materialOpacity: 0
    function updateMaterialOpacity() {
        var value = host && host.visible ? 1 : 0, node = target;
        while (node && value > 0) {
            if (!node.visible) { value = 0; break; }
            value *= node.opacity;
            node = node.parent;
        }
        materialOpacity = value;
    }
    function scheduleOpacity() { opacityUpdate.start(); }
    property Timer opacityUpdate: Timer {
        interval: 0
        onTriggered: region.updateMaterialOpacity()
    }
    property Instantiator opacityObservers: Instantiator {
        model: region.ancestry
        delegate: Connections {
            required property var modelData
            target: modelData
            function onOpacityChanged() { region.scheduleOpacity(); }
            function onVisibleChanged() { region.scheduleOpacity(); }
        }
    }
    property Connections hostObserver: Connections {
        target: region.host
        function onVisibleChanged() { region.scheduleOpacity(); }
    }
    readonly property bool activeRegion: enabled && target && materialOpacity > 0.001 && host !== null
    readonly property bool advancedActive: PlasmaVisuals.advanced && PlasmaVisuals.activeRegions.indexOf(regionId) >= 0
    readonly property var descriptor: {
        var rect = host && host.glassWindowRect ? host.glassWindowRect : Qt.rect(0,0,0,0);
        var left = Math.max(0, x), top = Math.max(0, y);
        var right = Math.min(rect.width, x + width), bottom = Math.min(rect.height, y + height);
        var clippedWidth = Math.max(0, right-left), clippedHeight = Math.max(0, bottom-top);
        var desc = {id:regionId, visible:activeRegion && clippedWidth>0 && clippedHeight>0,
            windowX:rect.x,windowY:rect.y,windowWidth:rect.width,windowHeight:rect.height,
            windowTitle:host && host.glassWindowTitle ? host.glassWindowTitle : "",
            x:left,y:top,width:clippedWidth,height:clippedHeight,radius:Math.min(radius,clippedWidth/2,clippedHeight/2),
            largeSurface:(clippedWidth * clippedHeight) > 110000,
            dark:target && target.dark !== undefined ? target.dark : PlasmaAppearance.darkMode,
            opacity:materialOpacity};
        if (blendRadius > 0) desc.blendRadius = blendRadius;
        if (subRects && subRects.length > 0) {
            var count = Math.min(subRects.length, 4);
            desc.subCount = count;
            for (var si = 0; si < count; si++) {
                var sr = subRects[si];
                desc["sub" + si + "X"] = Number(sr.x || 0);
                desc["sub" + si + "Y"] = Number(sr.y || 0);
                desc["sub" + si + "W"] = Number(sr.w || 0);
                desc["sub" + si + "H"] = Number(sr.h || 0);
                desc["sub" + si + "R"] = Number(sr.r !== undefined ? sr.r : desc.radius);
            }
        }
        return desc;
    }
    onDescriptorChanged: PlasmaVisuals.scheduleRegions()
    // Quickshell Region.item watches the target's own x/y/size, but not ancestor
    // transforms. Explicit scene coordinates keep blur aligned during popup morphs,
    // layout moves and scale changes without a frame timer or screen capture.
    readonly property var ancestry: {
        var nodes = [], node = target;
        while (node) { nodes.push(node); node = node.parent; }
        return nodes;
    }
    property var transformObjects: []
    function collectTransforms() {
        var objects = [];
        // The list itself has no NOTIFY signal in Qt. Read it imperatively;
        // its existing transform objects expose bindable x/y/scale properties.
        for (var i = 0; i < ancestry.length; i++) {
            var list = ancestry[i].transform;
            for (var j = 0; j < list.length; j++) objects.push(list[j]);
        }
        transformObjects = objects;
    }
    onAncestryChanged: { collectTransforms(); scheduleOpacity(); }
    readonly property rect sceneRect: {
        if (!target || !activeRegion) return Qt.rect(0, 0, 0, 0);
        var node = target, dependency = 0;
        while (node) {
            dependency += node.x + node.y + node.width + node.height + node.scale + node.rotation + node.transformOrigin;
            node = node.parent;
        }
        for (var i = 0; i < transformObjects.length; i++) {
            var t = transformObjects[i];
            dependency += Number(t.x || 0) + Number(t.y || 0) + Number(t.xScale || 1) + Number(t.yScale || 1) + Number(t.angle || 0);
            if (t.origin) dependency += t.origin.x + t.origin.y;
        }
        if (!isFinite(dependency)) return Qt.rect(0, 0, 0, 0);
        return target.mapToItem(null, 0, 0, target.width, target.height);
    }
    item: null
    x: activeRegion ? Math.floor(sceneRect.x) : 0
    y: activeRegion ? Math.floor(sceneRect.y) : 0
    width: activeRegion ? Math.ceil(sceneRect.x + sceneRect.width) - x : 0
    height: activeRegion ? Math.ceil(sceneRect.y + sceneRect.height) - y : 0
    radius: target && target.width > 0 ? Math.max(0, Math.round(logicalRadius * Math.min(sceneRect.width / target.width, sceneRect.height / Math.max(1, target.height)))) : 0
    function sync() {
        if (registeredHost === host) return;
        if (registeredHost && registeredHost.removeGlassRegion) registeredHost.removeGlassRegion(region);
        registeredHost = host && host.addGlassRegion ? host : null;
        if (registeredHost) registeredHost.addGlassRegion(region);
    }
    onHostChanged: { sync(); scheduleOpacity(); }
    Component.onCompleted: { scheduleOpacity(); collectTransforms(); sync(); regionId=PlasmaVisuals.registerRegion(region); }
    Component.onDestruction: {
        PlasmaVisuals.unregisterRegion(region);
        if (registeredHost && registeredHost.removeGlassRegion) registeredHost.removeGlassRegion(region);
    }
}
