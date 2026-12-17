import QtQuick
import Quickshell
import Quickshell.Wayland
import "Plasma"

PanelWindow {
    id: surface
    property list<Region> glassRegions: []
    readonly property rect glassWindowRect: {
        if (!screen) return Qt.rect(0,0,width,height);
        var px = anchors.left ? screen.x + margins.left : anchors.right ? screen.x + screen.width - width - margins.right : screen.x + (screen.width-width)/2;
        var py = anchors.top ? screen.y + margins.top : anchors.bottom ? screen.y + screen.height - height - margins.bottom : screen.y + (screen.height-height)/2;
        return Qt.rect(px,py,width,height);
    }
    readonly property string glassWindowTitle: ""
    readonly property var nativeRegions: {
        var list=[];
        for (var i=0;i<glassRegions.length;i++) if (!glassRegions[i].advancedActive) list.push(glassRegions[i]);
        return list;
    }
    function addGlassRegion(region) {
        if (glassRegions.indexOf(region) < 0) glassRegions = glassRegions.concat([region]);
    }
    function removeGlassRegion(region) {
        glassRegions = glassRegions.filter(r => r !== region);
    }
    // Input masks are deliberately separate: click-dismiss areas must not blur.
    BackgroundEffect.blurRegion: PlasmaVisuals.nativeBlur ? unionRegion : null
    Region { id: unionRegion; regions: surface.nativeRegions }
}
