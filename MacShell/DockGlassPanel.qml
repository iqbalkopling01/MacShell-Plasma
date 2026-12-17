import QtQuick
import QtQuick.Effects
import QtQuick.Shapes
import "Plasma"
import "GlassShape.js" as GS

// Dock tooltip and context-menu material. The compositor supplies the actual
// backdrop; Canvas only paints the local tint, native rim and exterior shadow.
// Advanced regions are rounded rectangles, so pointer tails are omitted there.
Item {
    id: gp
    NativeGlassRegion { id: registeredRegion; target: gp; logicalRadius: gp.effectiveRadius }
    readonly property bool nativeBlur: PlasmaVisuals.nativeBlur
    readonly property bool advanced: PlasmaVisuals.advanced
    readonly property bool advancedMaterial: registeredRegion.advancedActive
    readonly property bool glassAvailable: nativeBlur || advanced
    readonly property real effectiveRadius: radius * Number(PlasmaVisuals.options.radius)
    readonly property real effectiveTailH: advanced ? 0 : tailH
    readonly property real effectiveTailW: advanced ? 0 : tailW
    readonly property real shadowIntensity: Number(PlasmaVisuals.options.shadow) * 2
    readonly property real materialAlpha: PlasmaVisuals.materialAlpha(dark, "tooltip", 0.42, advancedMaterial)

    property var backdrop: null          // the Dock's glass backdrop item (wallpaper + live windows, screen coordinates), or null
    property bool live: false            // true: blur the backdrop; false: plain tinted fill
    property bool frozen: false          // true: the blurred picture is left as it is (no re-capture, no re-blur) until false again
    // `frozen` takes effect after a short moment, so the bubble first gets one current picture at its final place (a capture that is
    // frozen before it ever rendered would stay empty)
    property bool hold: false
    Timer { id: holdT; interval: 160; onTriggered: gp.hold = true }
    onFrozenChanged: { if (frozen) holdT.restart(); else { holdT.stop(); hold = false; } }
    property bool dark: false            // appearance: dark or light glass
    property real k: 1                   // scale (Dock size / 52)
    property real radius: 16
    property real bodyH: 28              // body height; the whole item is bodyH + tailH tall
    property real tailW: 0               // tail width at the body edge, 0 = no tail
    property real tailH: 0
    property real tailTipR: 3
    property real tailX: width / 2       // centre of the tail along the body (clamped inside the corners by the outline itself)
    property real blurAmount: 0.85       // 0..1 of the 64 px blur kernel: "very blurred"

    default property alias content: body.data

    height: bodyH + effectiveTailH

    property real blurReach: 64          // blur kernel size in px; also how far around the bubble the backdrop is captured (smaller = cheaper)
    readonly property real m: blurReach  // backdrop captured around the bubble (blur reach)
    readonly property real sp: 48        // room around the bubble for the shadow
    property bool shadow: true           // false: no drop shadow at all (the canvas is not even painted)
    readonly property real hp: 2         // room around the bubble for the hairline
    // where the bubble's top-left corner lies in the backdrop (kept up to date every frame while it can be seen: the hover label moves
    // with the magnified icon it belongs to)
    property real bx: 0
    property real by: 0
    // how much the bubble is scaled on its way into the backdrop's coordinates (1 unless it, or something it sits in, is scaled: the
    // right-click menu pops in at 0.96, a label can ride a magnified icon). The backdrop under it has to be captured at that scale, or
    // the picture inside the bubble is displaced / zoomed against the real screen (same idea as capLocal / capScreen in the menu bar).
    property real capSx: 1
    property real capSy: 1
    // everything that changes the picture: any of these repaints the canvases
    readonly property string shapeKey: [width, bodyH, effectiveTailW, effectiveTailH, tailTipR, tailX, effectiveRadius, dark, live, glassAvailable, advanced, advancedMaterial, materialAlpha, shadowIntensity, PlasmaVisuals.profile, PlasmaVisuals.gaming, k].join("|")

    function syncPos() {
        if (!gp.backdrop || gp.hold) return;
        var p = gp.backdrop.mapFromItem(gp, 0, 0);
        if (Math.abs(p.x - gp.bx) > 0.01) gp.bx = p.x;
        if (Math.abs(p.y - gp.by) > 0.01) gp.by = p.y;
        var px = gp.backdrop.mapFromItem(gp, 1, 0), py = gp.backdrop.mapFromItem(gp, 0, 1);
        var sx = Math.sqrt((px.x - p.x) * (px.x - p.x) + (px.y - p.y) * (px.y - p.y));
        var sy = Math.sqrt((py.x - p.x) * (py.x - p.x) + (py.y - p.y) * (py.y - p.y));
        if (sx > 0.05 && Math.abs(sx - gp.capSx) > 0.001) gp.capSx = sx;
        if (sy > 0.05 && Math.abs(sy - gp.capSy) > 0.001) gp.capSy = sy;
    }
    FrameAnimation {
        running: !gp.advanced && gp.live && gp.visible && gp.backdrop !== null && !gp.hold
        onTriggered: gp.syncPos()
    }
    onVisibleChanged: if (visible) syncPos()
    Component.onCompleted: syncPos()

    // ── soft shadow: drawn once (only the part outside the bubble is kept) ──
    Canvas {
        id: shadowCv
        visible: gp.shadow && gp.shadowIntensity > 0 && !PlasmaVisuals.reducedMotion
        x: -gp.sp; y: -gp.sp
        width: gp.width + 2 * gp.sp
        height: gp.height + 2 * gp.sp
        onPaint: {
            var ctx = getContext("2d");
            ctx.reset();
            if (!gp.shadow || gp.width < 2 || gp.bodyH < 2) return;
            ctx.shadowColor = "rgba(0,0,0," + ((gp.dark ? 0.50 : 0.26) * gp.shadowIntensity) + ")";
            ctx.shadowBlur = 20 * gp.k;
            ctx.shadowOffsetX = 0;
            ctx.shadowOffsetY = 6 * gp.k;
            ctx.fillStyle = "#000000";
            GS.build(ctx, gp.sp, gp.sp, gp.width, gp.bodyH, gp.effectiveRadius, gp.tailX, gp.effectiveTailW, gp.effectiveTailH, gp.tailTipR);
            ctx.fill();
            ctx.shadowColor = "rgba(0,0,0,0)";
            ctx.shadowBlur = 0;
            ctx.shadowOffsetY = 0;
            ctx.globalCompositeOperation = "destination-out";
            GS.build(ctx, gp.sp, gp.sp, gp.width, gp.bodyH, gp.effectiveRadius, gp.tailX, gp.effectiveTailW, gp.effectiveTailH, gp.tailTipR);
            ctx.fill();
        }
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        Connections { target: gp; function onShapeKeyChanged() { shadowCv.requestPaint(); } }
        Component.onCompleted: requestPaint()
    }

    // ── solid base under the blurred backdrop (only while live) ──
    // The blurred picture covers this completely. It is here for the moments when the backdrop capture is missing or still empty
    // (first frame, a window geometry change, a capture that lands outside the backdrop): without it the bubble is then just a
    // half-transparent tint and the real window behind it (btop, ...) shows through sharp.
    Canvas {
        id: baseCv
        visible: gp.live && !gp.advanced
        x: -gp.hp; y: -gp.hp
        width: gp.width + 2 * gp.hp
        height: gp.height + 2 * gp.hp
        onPaint: {
            var ctx = getContext("2d");
            ctx.reset();
            if (gp.width < 2 || gp.bodyH < 2) return;
            GS.build(ctx, gp.hp, gp.hp, gp.width, gp.bodyH, gp.effectiveRadius, gp.tailX, gp.effectiveTailW, gp.effectiveTailH, gp.tailTipR);
            ctx.fillStyle = gp.dark ? "rgb(40,40,44)" : "rgb(232,232,237)";
            ctx.fill();
        }
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        Connections { target: gp; function onShapeKeyChanged() { if (!gp.frozen || !gp.hold) baseCv.requestPaint(); } }
        Component.onCompleted: requestPaint()
    }

    // ── the blurred backdrop, cut to the bubble's outline (only while live) ──
    Loader {
        id: blurLoader
        active: !gp.advanced && gp.live && gp.backdrop !== null
        x: -gp.m; y: -gp.m
        width: gp.width + 2 * gp.m
        height: gp.height + 2 * gp.m
        sourceComponent: Item {
            ShaderEffectSource {
                id: ses
                sourceItem: gp.backdrop
                sourceRect: Qt.rect(gp.bx - gp.m * gp.capSx, gp.by - gp.m * gp.capSy, (gp.width + 2 * gp.m) * gp.capSx, (gp.height + 2 * gp.m) * gp.capSy)
                live: gp.visible && !gp.hold
                visible: false
            }
            // alpha mask in the bubble's shape (same idiom as the other masks in this shell: a hidden item with a layer)
            Shape {
                id: maskShape
                width: parent.width
                height: parent.height
                layer.enabled: true
                layer.samples: 4
                visible: false
                ShapePath {
                    fillColor: "#000000"
                    strokeColor: "transparent"
                    strokeWidth: -1
                    PathSvg { path: GS.svg(gp.m, gp.m, gp.width, gp.bodyH, gp.effectiveRadius, gp.tailX, gp.effectiveTailW, gp.effectiveTailH, gp.tailTipR) }
                }
            }
            MultiEffect {
                anchors.fill: parent
                source: ses
                autoPaddingEnabled: false
                blurEnabled: true
                blurMax: gp.blurReach
                blur: gp.blurAmount
                saturation: 0.30
                brightness: gp.dark ? -0.03 : 0.03
                maskEnabled: true
                maskSource: maskShape
            }
        }
    }

    // ── tint, specular rim, dark hairline ──
    Canvas {
        id: skin
        x: -gp.hp; y: -gp.hp
        width: gp.width + 2 * gp.hp
        height: gp.height + 2 * gp.hp
        onPaint: {
            var ctx = getContext("2d");
            ctx.reset();
            var W = gp.width, H = gp.bodyH, pd = gp.hp, TH = gp.effectiveTailH;
            if (W < 2 || H < 2) return;
            function outline() { GS.build(ctx, pd, pd, W, H, gp.effectiveRadius, gp.tailX, gp.effectiveTailW, TH, gp.tailTipR); }

            // Advanced rendering already paints the edge in the compositor.
            if (!gp.advancedMaterial) {
                outline();
                ctx.lineWidth = 2;
                ctx.strokeStyle = gp.dark ? "rgba(0,0,0,0.40)" : "rgba(0,0,0,0.13)";
                ctx.stroke();
                ctx.globalCompositeOperation = "destination-out";
                outline(); ctx.fillStyle = "#000000"; ctx.fill();
                ctx.globalCompositeOperation = "source-over";
            }

            // tint over the blurred backdrop (a firmer one when there is no backdrop of our own to blur)
            var g = ctx.createLinearGradient(0, pd, 0, pd + H + TH);
            var alpha = gp.materialAlpha;
            if (gp.dark) {
                g.addColorStop(0, "rgba(41,43,48," + alpha + ")");
                g.addColorStop(1, "rgba(23,26,31," + Math.min(0.95, alpha + (gp.advancedMaterial ? 0 : 0.04)) + ")");
            } else {
                g.addColorStop(0, "rgba(255,255,255," + alpha + ")");
                g.addColorStop(1, "rgba(240,242,247," + alpha + ")");
            }
            outline();
            ctx.fillStyle = g;
            ctx.fill();

            if (gp.advancedMaterial) return;

            // specular rim, inside the edge: bright along the top and bottom, only a whisper down the sides
            ctx.save();
            outline();
            ctx.clip();
            var rg = ctx.createLinearGradient(0, pd, 0, pd + H);
            if (gp.dark) {
                rg.addColorStop(0.00, "rgba(255,255,255,0.30)");
                rg.addColorStop(0.30, "rgba(255,255,255,0.10)");
                rg.addColorStop(0.70, "rgba(255,255,255,0.08)");
                rg.addColorStop(1.00, "rgba(255,255,255,0.18)");
            } else {
                rg.addColorStop(0.00, "rgba(255,255,255,0.55)");     // measured on a real Tahoe label: the top row is ~40% whiter than the fill
                rg.addColorStop(0.30, "rgba(255,255,255,0.18)");
                rg.addColorStop(0.70, "rgba(255,255,255,0.12)");
                rg.addColorStop(1.00, "rgba(255,255,255,0.22)");
            }
            outline();
            ctx.lineWidth = 2;
            ctx.strokeStyle = rg;
            ctx.stroke();
            ctx.restore();
        }
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        Connections { target: gp; function onShapeKeyChanged() { skin.requestPaint(); } }
        Component.onCompleted: requestPaint()
    }

    // ── content ──
    Item {
        id: body
        width: gp.width
        height: gp.bodyH
    }
}
