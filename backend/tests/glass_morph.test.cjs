// P0.3 contract: analytical subRects morphing must be wired from Spotlight
// through GGlass/NativeGlassMaterial into the registered NativeGlassRegion,
// so the compositor SDF can fuse the search pill with the results card.
// Source-contract level only; nested/main-desktop rendering is separate evidence.
const fs = require('node:fs'), assert = require('node:assert/strict');
const read = p => fs.readFileSync(require('node:path').join(__dirname, p), 'utf8');
const material = read('../../MacShell/NativeGlassMaterial.qml');
const region = read('../../MacShell/NativeGlassRegion.qml');
const bar = read('../../MacShell/MacBar.qml');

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

// Spotlight results card: when joined, pill + results are two morph sub-rects
// in region-local (descriptor) coordinates, scaled by the Spotlight UI scale.
const res = bar.slice(bar.indexOf('id: resPanel'), bar.indexOf('id: resFlick'));
assert.ok(/subRects:\s*spot\.joined/.test(res), 'resPanel glass morphs only when joined');
assert.ok(/blendRadius:\s*spot\.joined/.test(res), 'resPanel glass blends only when joined');
assert.ok(/spRow\.height/.test(res), 'pill sub-rect tracks the search row height');
assert.ok(/resPanel\.height/.test(res), 'results sub-rect tracks the animated panel height');
assert.ok(/spot\.uiS/.test(res), 'sub-rects are scaled into descriptor space');

console.log('Glass morph (P0.3 subRects) contract checks passed');
