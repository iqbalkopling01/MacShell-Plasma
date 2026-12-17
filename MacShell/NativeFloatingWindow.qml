import QtQuick
import Quickshell
import Quickshell.Wayland
import "Plasma"

FloatingWindow {
    id: surface
    property list<Region> glassRegions: []
    readonly property var nativeWindow: contentItem.Window.window
    readonly property rect glassWindowRect: Qt.rect(nativeWindow ? nativeWindow.x : 0, nativeWindow ? nativeWindow.y : 0, width, height)
    readonly property string glassWindowTitle: title
    readonly property var nativeRegions: {
        var list=[];
        for (var i=0;i<glassRegions.length;i++) if (!glassRegions[i].advancedActive) list.push(glassRegions[i]);
        return list;
    }
    readonly property bool active: contentItem.Window.active
    property int minimumWidth: 400
    property int minimumHeight: 300
    minimumSize: Qt.size(minimumWidth, minimumHeight)
    Binding { target: surface.nativeWindow; property: "flags"; value: Qt.Window | Qt.FramelessWindowHint; when: surface.nativeWindow !== null }
    function requestActivate() { if (nativeWindow) nativeWindow.requestActivate(); }
    function showNormal() { minimized = false; maximized = false; fullscreen = false; }
    function showFullScreen() { fullscreen = true; }
    function addGlassRegion(region) {
        if (glassRegions.indexOf(region) < 0) glassRegions = glassRegions.concat([region]);
    }
    function removeGlassRegion(region) { glassRegions = glassRegions.filter(r => r !== region); }
    BackgroundEffect.blurRegion: PlasmaVisuals.nativeBlur ? unionRegion : null
    Region { id: unionRegion; regions: surface.nativeRegions }
}
