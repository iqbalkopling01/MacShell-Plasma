import QtQuick
import "Plasma"

// Compositor blur + a local material. Highlights do not sample the backdrop.
Item {
    id: material
    property bool dark: true
    property real tint: 0.42
    property real cornerR: 22
    property string role: "panel"
    property real shadowAmount: role === "panel" ? 0.6 : 0
    property var windowHost: null
    property bool registerRegion: true
    // Analytical morph shapes (P0.3): up to 4 region-local {x,y,w,h,r} rects
    // the compositor SDF fuses with smooth-min blending. Empty = plain rect.
    property var subRects: []
    property real blendRadius: 0
    property bool advancedOverride: false
    readonly property bool advancedMaterial: registerRegion ? registeredRegion.advancedActive : advancedOverride
    readonly property real effectiveRadius: cornerR * Number(PlasmaVisuals.options.radius)
    readonly property real effectiveShadow: shadowAmount * Number(PlasmaVisuals.options.shadow) * 2
    readonly property real alpha: PlasmaVisuals.materialAlpha(dark, role, tint, advancedMaterial)
    readonly property string paintKey: [width, height, effectiveRadius, dark, effectiveShadow, material.advancedMaterial, PlasmaVisuals.profile, PlasmaVisuals.variant, PlasmaVisuals.gaming].join("|")
    NativeGlassRegion { id: registeredRegion; target: material; explicitHost: material.windowHost; logicalRadius: material.effectiveRadius; enabled: material.registerRegion; subRects: material.subRects; blendRadius: material.blendRadius }
    Rectangle {
        anchors.fill: parent
        radius: material.effectiveRadius
        gradient: Gradient {
            GradientStop { position: 0; color: material.dark ? Qt.rgba(0.16,0.17,0.19,material.alpha) : Qt.rgba(1,1,1,material.alpha) }
            GradientStop { position: 1; color: material.dark ? Qt.rgba(0.09,0.10,0.12,Math.min(0.95,material.alpha + (material.advancedMaterial ? 0 : 0.04))) : Qt.rgba(0.94,0.95,0.97,Math.min(0.95,material.alpha + (material.advancedMaterial ? 0 : 0.03))) }
        }
    }
    // Cached on geometry/theme changes only; no timer, capture or extra live pass.
    Canvas {
        id: rim
        readonly property int pad: 14
        x: -pad; y: -pad
        width: material.width + pad*2; height: material.height + pad*2
        onPaint: {
            var ctx = getContext("2d"); ctx.reset();
            var w = material.width, h = material.height, p = pad;
            var r = Math.max(0, Math.min(material.effectiveRadius,w/2,h/2));
            if (w < 1 || h < 1) return;
            function outline(inset) {
                var x = p + inset, y = p + inset, W = w-2*inset, H = h-2*inset, R = Math.max(0,r-inset);
                ctx.beginPath();ctx.moveTo(x+R,y);ctx.lineTo(x+W-R,y);ctx.quadraticCurveTo(x+W,y,x+W,y+R);
                ctx.lineTo(x+W,y+H-R);ctx.quadraticCurveTo(x+W,y+H,x+W-R,y+H);
                ctx.lineTo(x+R,y+H);ctx.quadraticCurveTo(x,y+H,x,y+H-R);
                ctx.lineTo(x,y+R);ctx.quadraticCurveTo(x,y,x+R,y);ctx.closePath();
            }
            if (material.effectiveShadow > 0 && !PlasmaVisuals.reducedMotion) {
                ctx.shadowColor = "rgba(0,0,0," + (0.28*material.effectiveShadow) + ")";
                ctx.shadowBlur = 10;ctx.shadowOffsetY = 3;outline(0);ctx.fill();
                ctx.shadowColor = "transparent";ctx.globalCompositeOperation = "destination-out";
                outline(0);ctx.fill();ctx.globalCompositeOperation = "source-over";
            }
            // The compositor owns the advanced rim; keep only the exterior shadow locally.
            if (material.advancedMaterial) return;
            var rimScale = PlasmaVisuals.variant === "tinted" ? 0.78 : 1.15;
            var g = ctx.createLinearGradient(p,p,p+w,p+h);
            g.addColorStop(0,material.dark ? ("rgba(255,255,255," + Math.min(1, 0.29 * rimScale) + ")") : ("rgba(255,255,255," + Math.min(1, 0.85 * rimScale) + ")"));
            g.addColorStop(0.45,"rgba(255,255,255,0.05)");
            g.addColorStop(1,material.dark ? ("rgba(255,255,255," + Math.min(1, 0.13 * rimScale) + ")") : ("rgba(255,255,255," + Math.min(1, 0.48 * rimScale) + ")"));
            outline(0.5);ctx.lineWidth=1;ctx.strokeStyle=g;ctx.stroke();
            if (!PlasmaVisuals.reducedMotion) {
                var s=ctx.createLinearGradient(0,p,0,p+h);
                s.addColorStop(0,"transparent");s.addColorStop(1,material.dark ? "rgba(0,0,0,0.20)" : "rgba(0,0,0,0.09)");
                outline(1.5);ctx.lineWidth=1;ctx.strokeStyle=s;ctx.stroke();
            }
            if (PlasmaVisuals.profile === "ultra" && !PlasmaVisuals.reducedMotion) {
                outline(2.5);ctx.strokeStyle="rgba(255,255,255,0.07)";ctx.stroke();
            }
        }
        Connections { target: material; function onPaintKeyChanged() { rim.requestPaint(); } }
        Component.onCompleted: requestPaint()
    }
}
