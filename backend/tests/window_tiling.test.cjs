// Contract tests for P2.1 Window Tiling geometry math & Stage Manager strip logic.
// Run with: node backend/tests/window_tiling.test.cjs
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.resolve(__dirname, "..", "..");
const libPath = path.join(root, "MacShell/Plasma/WindowTiling.js");
const src = fs.readFileSync(libPath, "utf8").replace(/^\s*\.pragma\s+library\s*/m, "");
const ctx = { Math, Number, Array, Object, String, Boolean, isFinite };
vm.runInNewContext(src, ctx);

// 1. Multi-monitor + fractional scale (1.0x, 1.25x, 1.5x, 2.0x) exact pixel tiling
const monitors = [
    { name: "eDP-1@1.0x", x: 0, y: 0, width: 1920, height: 1080 },
    { name: "HDMI-1@1.25x", x: -1536, y: 0, width: 1536, height: 864 },
    { name: "DP-1@1.5x", x: 1920, y: 120, width: 1280, height: 720 },
    { name: "eDP-1@1.25x-odd", x: 0, y: 0, width: 1093, height: 615 },
    { name: "DP-2@2.0x", x: 3200, y: 0, width: 960, height: 540 },
];

for (const mon of monitors) {
    const area = ctx.usableWorkArea(mon, 28, 64);
    const left = ctx.computeTileGeometry(area, { x: mon.x + 50, y: mon.y + 80, width: 600, height: 400 }, "left", 8);
    const right = ctx.computeTileGeometry(area, { x: mon.x + 50, y: mon.y + 80, width: 600, height: 400 }, "right", 8);
    assert.equal(left.x, Math.round(area.x + 8), mon.name + " left.x");
    assert.equal(right.x, left.x + left.width + 8, mon.name + " exact gap between halves");
    assert.equal(right.x + right.width, Math.round(area.x + area.width - 8), mon.name + " right edge exact");
    assert.equal(left.height, right.height, mon.name + " halves height match");

    const top = ctx.computeTileGeometry(area, null, "top", 8);
    const bottom = ctx.computeTileGeometry(area, null, "bottom", 8);
    assert.equal(bottom.y, top.y + top.height + 8, mon.name + " vertical gap exact");
    assert.equal(bottom.y + bottom.height, Math.round(area.y + area.height - 8), mon.name + " bottom edge exact");

    const tl = ctx.computeTileGeometry(area, null, "topLeft", 8);
    const tr = ctx.computeTileGeometry(area, null, "topRight", 8);
    const bl = ctx.computeTileGeometry(area, null, "bottomLeft", 8);
    const br = ctx.computeTileGeometry(area, null, "bottomRight", 8);
    assert.equal(tr.x, tl.x + tl.width + 8, mon.name + " quarters horizontal gap");
    assert.equal(bl.y, tl.y + tl.height + 8, mon.name + " quarters vertical gap");
    assert.equal(br.x + br.width, Math.round(area.x + area.width - 8), mon.name + " quarters right edge");
    assert.equal(br.y + br.height, Math.round(area.y + area.height - 8), mon.name + " quarters bottom edge");

    const fill = ctx.computeTileGeometry(area, null, "fill", 8);
    assert.equal(fill.x, Math.round(area.x + 8));
    assert.equal(fill.y, Math.round(area.y + 8));
    assert.equal(fill.width, Math.round(area.width - 16));
    assert.equal(fill.height, Math.round(area.height - 16));

    const center = ctx.computeTileGeometry(area, { x: 0, y: 0, width: 500, height: 300 }, "center", 8);
    assert.equal(center.width, 500);
    assert.equal(center.height, 300);
    assert.equal(center.x, Math.round(area.x + (area.width - 500) / 2));
    assert.equal(center.y, Math.round(area.y + (area.height - 300) / 2));
}

// 2. Stage Manager recent-window selection: HARD CAP 4 streams, excludes active/other-monitor/other-desktop
const sampleWindows = Array.from({ length: 8 }, (_, idx) => ({
    windowId: "w" + idx,
    appId: "org.app." + idx,
    title: "Window " + idx,
    output: idx === 7 ? "DP-2" : "eDP-1",
    desktopIds: idx === 6 ? ["d2"] : ["d1"],
    onAllDesktops: false,
    minimized: false,
    onCurrentActivity: true,
    state: { stackingIndex: idx + 1 },
}));
const recent = ctx.selectStageWindows(sampleWindows, "w5", "eDP-1", "d1", 10);
assert.equal(recent.length, 4, "hard cap at 4 concurrent PipeWire streams even when maxCount=10");
assert.deepEqual(Array.from(recent, w => w.windowId), ["w4", "w3", "w2", "w1"], "most recent non-active windows on current monitor/desktop");
assert.equal(ctx.STAGE_MAX_STREAMS, 4, "exported hard cap constant must be 4");

// 3. Stage Manager auto-hide on overlap & fullscreen
const mon = { id: 0, activeWorkspace: { id: "d1" } };
const strip = { x: 8, y: 120, width: 176, height: 520 };
assert.deepEqual({...ctx.stageStripOverlaps([], mon, "d1", strip)}, { fullscreen: false, overlaps: false });
assert.deepEqual(
    {...ctx.stageStripOverlaps([{ monitor: 0, hidden: false, fullscreen: 0, workspace: { id: "d1" }, at: [240, 100], size: [800, 600] }], mon, "d1", strip)},
    { fullscreen: false, overlaps: false }
);
assert.deepEqual(
    {...ctx.stageStripOverlaps([{ monitor: 0, hidden: false, fullscreen: 0, workspace: { id: "d1" }, at: [100, 100], size: [800, 600] }], mon, "d1", strip)},
    { fullscreen: false, overlaps: true }
);
assert.deepEqual(
    {...ctx.stageStripOverlaps([{ monitor: 0, hidden: false, fullscreen: 2, workspace: { id: "d1" }, at: [0, 0], size: [1920, 1080] }], mon, "d1", strip)},
    { fullscreen: true, overlaps: true }
);
assert.deepEqual(
    {...ctx.stageStripOverlaps([{ monitor: 0, hidden: true, fullscreen: 2, workspace: { id: "d1" }, at: [0, 0], size: [1920, 1080] }], mon, "d1", strip)},
    { fullscreen: false, overlaps: false },
    "hidden/minimized windows do not trigger overlap or fullscreen hide"
);

// 4. QML structural contracts: off by default, zero cost Loader in shell.qml, NativeWindowPreview reuse
const shellSrc = fs.readFileSync(path.join(root, "MacShell/shell.qml"), "utf8");
assert.match(shellSrc, /Loader\s*\{[\s\S]*stageManagerEnabled[\s\S]*StageManagerStrip\.qml/, "shell.qml must gate StageManagerStrip behind Loader");

const barSrc = fs.readFileSync(path.join(root, "MacShell/MacBar.qml"), "utf8");
assert.match(barSrc, /property\s+bool\s+stageManagerEnabled\s*:\s*false/, "Stage Manager must be off by default");
assert.match(barSrc, /target:\s*"tiling"/, "MacBar must expose tiling IPC handler");
assert.match(barSrc, /id:\s*tilePop/, "MacBar must include Tahoe Window Move & Resize glass popover");

const stripSrc = fs.readFileSync(path.join(root, "MacShell/StageManagerStrip.qml"), "utf8");
assert.match(stripSrc, /NativeWindowPreview\.qml/, "StageManagerStrip must reuse NativeWindowPreview.qml");
assert.match(stripSrc, /index\s*<\s*4/, "StageManagerStrip must enforce hard cap of 4 streams in QML");

console.log("P2.1 Window Tiling & Stage Manager contract tests passed.");
