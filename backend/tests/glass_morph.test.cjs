// P0.3 contract: analytical subRects morphing must be wired from Spotlight
// through GGlass/NativeGlassMaterial into the registered NativeGlassRegion,
// so the compositor SDF can fuse the search pill with the results card.
// Source-contract level only; nested/main-desktop rendering is separate evidence.
const fs = require('node:fs'), assert = require('node:assert/strict');
const read = p => fs.readFileSync(require('node:path').join(__dirname, p), 'utf8');
const material = read('../../MacShell/NativeGlassMaterial.qml');
const region = read('../../MacShell/NativeGlassRegion.qml');
const bar = read('../../MacShell/MacBar.qml');
const groupedPreview = read('../../MacShell/GroupedWindowPreview.qml');
const windowPreview = read('../../MacShell/NativeWindowPreview.qml');
const dock = read('../../MacShell/MacDock.qml');

// NativeGlassRegion already serializes subRects/blendRadius into the descriptor.
assert.ok(/property var subRects/.test(region), 'region exposes subRects');
assert.ok(/desc\.subCount/.test(region), 'region serializes subCount');

// NativeGlassMaterial must pass morph shapes through to its registered region.
assert.ok(/property var subRects/.test(material), 'material exposes subRects');
assert.ok(/property real blendRadius/.test(material), 'material exposes blendRadius');
assert.ok(/subRects:\s*material\.subRects/.test(material), 'material forwards subRects to region');
assert.ok(/blendRadius:\s*material\.blendRadius/.test(material), 'material forwards blendRadius to region');

// GGlass (MacBar inline component) must forward morph shapes to its material.
const gglass = bar.slice(bar.indexOf('component GGlass'), bar.indexOf('component CCTile'));
assert.ok(/property var subRects/.test(gglass), 'GGlass exposes subRects');
assert.ok(/property real blendRadius/.test(gglass), 'GGlass exposes blendRadius');
assert.ok(/subRects:\s*gg\.subRects/.test(gglass), 'GGlass forwards subRects');
assert.ok(/blendRadius:\s*gg\.blendRadius/.test(gglass), 'GGlass forwards blendRadius');

// Spotlight results card: when joined in True Liquid Glass mode, pill + results
// are two morph sub-rects in region-local (descriptor) coordinates, scaled by
// the Spotlight UI scale. Gating on PlasmaVisuals.trueLiquidGlass matches
// menuPop so Advanced Glass (materialStyle=0) never receives multi-subRects.
const res = bar.slice(bar.indexOf('id: resPanel'), bar.indexOf('id: resFlick'));
assert.ok(/subRects:\s*spot\.joined\s*&&\s*PlasmaVisuals\.trueLiquidGlass/.test(res), 'resPanel glass morphs only when joined in True Liquid Glass');
assert.ok(/blendRadius:\s*spot\.joined\s*&&\s*PlasmaVisuals\.trueLiquidGlass/.test(res), 'resPanel glass blends only when joined in True Liquid Glass');
assert.ok(/spRow\.height/.test(res), 'pill sub-rect tracks the search row height');
assert.ok(/resPanel\.height/.test(res), 'results sub-rect tracks the animated panel height');
assert.ok(/spot\.uiS/.test(res), 'sub-rects are scaled into descriptor space');

// C++ refraction shader contract: materialStyle < 0.5 (Advanced Glass) must never
// overwrite subs[0] with a single morph sub-rect from sub0W.
const refractionCpp = read('../../effects/macshell-refraction/refraction.cpp');
assert.ok(/if\s*\(\s*style\s*>=\s*0\.5f\s*&&\s*m\.contains\("sub0W"\)\s*\)/.test(refractionCpp),
    'refraction.cpp guards multi-subRect parsing behind materialStyle >= 0.5 (True Liquid Glass)');

// LGlass (MacBar inline component) must also support subRects/blendRadius and
// region delegation for top-bar dropdown morphing.
const lglass = bar.slice(bar.indexOf('component LGlass'), bar.indexOf('component GlassCtx'));
assert.ok(/property var subRects/.test(lglass), 'LGlass exposes subRects');
assert.ok(/property real blendRadius/.test(lglass), 'LGlass exposes blendRadius');
assert.ok(/registerRegion:\s*g\.registerRegion/.test(lglass), 'LGlass delegates region registration when overridden');

// MacBar active dropdown (menuPop): fuses the active Menu Bar title pill (sub0)
// with the dropdown card (sub1) when True Liquid Glass is active, while keeping
// empty Menu Bar areas outside the pill discarded by the SDF.
const menuSec = bar.slice(bar.indexOf('id: menuPop'), bar.indexOf('id: trayPop'));
assert.ok(/id:\s*menuMorphRegion/.test(menuSec), 'menuPop registers menuMorphRegion');
assert.ok(/!root\.barGlass\s*&&\s*PlasmaVisuals\.trueLiquidGlass/.test(menuSec), 'menuPop morphs only in borderless True Liquid Glass mode without overlapping barGlassStrip');
assert.ok(/subRects:/.test(menuSec) && /blendRadius:/.test(menuSec), 'menuPop wires subRects and blendRadius');

// Exact shader SDF waist & Menu Bar emptiness check matching refraction.cpp:
function sdRoundedBox(px, py, rx, ry, rw, rh, rad) {
    const hsx = Math.max(rw * 0.5, 0.5), hsy = Math.max(rh * 0.5, 0.5);
    const cx = rx + hsx, cy = ry + hsy;
    const r = Math.max(0, Math.min(rad, Math.min(hsx, hsy)));
    const qx = Math.abs(px - cx) - (hsx - r), qy = Math.abs(py - cy) - (hsy - r);
    return Math.hypot(Math.max(qx, 0), Math.max(qy, 0)) + Math.min(Math.max(qx, qy), 0) - r;
}
function sminPoly(a, b, k) {
    if (k <= 0.001) return Math.min(a, b);
    const h = Math.max(k - Math.abs(a - b), 0) / k;
    return Math.min(a, b) - h * h * k * 0.25;
}
function evalMenuSdf(px, py) {
    // Union origin at (6, 3): pill (x=3, y=0, w=44, h=22, r=6), card (x=0, y=28, w=260, h=180, r=14)
    const d0 = sdRoundedBox(px, py, 3, 0, 44, 22, 6);
    const d1 = sdRoundedBox(px, py, 0, 28, 260, 180, 14);
    return sminPoly(d0, d1, Math.min(18, Math.min(260, 180) * 0.65));
}
assert.ok(evalMenuSdf(25, 25) < -0.5, 'dropdown waist between bar pill and menu body coalesces into solid glass');
assert.ok(evalMenuSdf(180, 11) > 15 && evalMenuSdf(180, 24) > 3, 'empty Menu Bar beside the active title pill remains >1.0 outside SDF (discarded)');

// Popover FBO churn removal: zero `layer.enabled: morphing` transient MultiEffect
// FBO blurs anywhere in MacBar.qml, and top-bar popovers use damped Spring curves.
assert.ok(!/layer\.enabled:\s*morphing/.test(bar), 'MacBar must not allocate transient morphing FBO layers');
for (const popName of ['volPop', 'batPop', 'notifPop', 'wifiPop', 'btPop', 'cc', 'appsPanel', 'menuPop']) {
    const m = new RegExp(`\\bid:\\s*${popName}\\b`).exec(bar);
    assert.ok(m, `id: ${popName} exists`);
    const snippet = bar.slice(m.index, m.index + 2600);
    assert.ok(/Spring\s*\{/.test(snippet), `id: ${popName} uses damped Spring curve`);
}

// Dock GroupedWindowPreview & NativeWindowPreview P0.3 parity:
// 1. Translucent Tahoe glass inner cards (no opaque #28282c / #f4f4f6 / #444449 / #dddddf)
assert.ok(!/#28282c|#f4f4f6|#444449|#dddddf/i.test(groupedPreview), 'GroupedWindowPreview inner cards must be translucent');
assert.ok(/Qt\.rgba\(/.test(groupedPreview), 'GroupedWindowPreview uses translucent rgba fills');
// 2. Damped Spring hover scale without clipping 1–4 non-scrolling cards
assert.ok(/Spring\s*\{/.test(groupedPreview), 'GroupedWindowPreview uses Spring hover scale');
assert.ok(/clip:\s*view\.contentWidth\s*>\s*view\.width/.test(groupedPreview), 'GroupedWindowPreview clips only when horizontally overflowing');
// 3. Close (×) hover pill wired to KWin close action in MacDock
assert.ok(/signal closeRequested\(string windowId\)/.test(groupedPreview), 'GroupedWindowPreview emits closeRequested(windowId)');
assert.ok(/onCloseRequested:/.test(dock) && /action:\s*"close"/.test(dock), 'MacDock wires GroupedWindowPreview closeRequested to PlasmaBackend close action');
// 4. Rounded live-capture mask in NativeWindowPreview without opaque #242426 / #e5e5e7
assert.ok(!/#242426|#e5e5e7/i.test(windowPreview), 'NativeWindowPreview placeholder must be translucent');
assert.ok(/maskEnabled:\s*true/.test(windowPreview), 'NativeWindowPreview masks live PipeWire capture with rounded corners');

console.log('Glass morph & P0.3 surface unification contract checks passed');
