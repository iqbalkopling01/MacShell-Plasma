// Contract tests for P2.3 Desktop Widgets graduation (Batteries, Notes, Reminders, Light/Dark/Clear glass).
// Run with: node backend/tests/widgets.test.cjs
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.resolve(__dirname, "..", "..");
const libPath = path.join(root, "MacShell/Plasma/WidgetData.js");
const src = fs.readFileSync(libPath, "utf8").replace(/^\s*\.pragma\s+library\s*/m, "");
const ctx = { Math, Number, Array, Object, String, Boolean, RegExp, isFinite };
vm.runInNewContext(src, ctx);

// 1. Clean degradation when both UPower and KDE Connect are absent (zero fabricated devices)
assert.deepEqual(Array.from(ctx.mergeBatteryDevices([], [])), []);
assert.deepEqual(Array.from(ctx.mergeBatteryDevices(null, undefined)), []);

// 2. UPower (laptop + Bluetooth headset/mouse) + KDE Connect phone rings merged & sorted
const upower = [
    { isPresent: true, isLaptopBattery: false, isLinePower: true, percentage: 1.0, model: "AC" },
    { isPresent: true, isLaptopBattery: false, isLinePower: false, percentage: 0.44, charging: false, model: "WH-1000XM5 Headphones" },
    { isPresent: true, isLaptopBattery: true, isLinePower: false, percentage: 0.82, charging: true, model: "BAT0" },
    { isPresent: true, isLaptopBattery: false, isLinePower: false, percentage: 65, charging: false, model: "MX Master Mouse" },
    { isPresent: false, isLaptopBattery: false, isLinePower: false, percentage: 0.5, charging: false, model: "Disconnected" },
];
const kdeConnect = [
    // Real integrations/kdeconnect.py payload shape (paired/reachable filtered server-side, omitted from JSON)
    { id: "dev1", name: "Pixel 9", type: "phone", battery: 71, charging: false },
    { id: "dev2", name: "Offline Phone", type: "phone", paired: true, reachable: false, battery: 50, charging: false },
    { id: "dev3", name: "Unpaired Phone", type: "phone", paired: false, reachable: true, battery: 90, charging: false },
    { id: "dev4", name: "Unknown Battery", type: "phone", battery: -1, charging: false },
    { id: "dev5", name: "No Battery Plugin", type: "phone", battery: null, charging: false },
];
const merged = Array.from(ctx.mergeBatteryDevices(upower, kdeConnect));
assert.equal(merged.length, 4, "must include laptop + phone + headphones + mouse, excluding line power & offline/unpaired/invalid");
assert.equal(merged[0].kind, "laptop");
assert.equal(merged[0].pct, 82);
assert.equal(merged[0].charging, true);
assert.equal(merged[1].kind, "phone");
assert.equal(merged[1].name, "Pixel 9");
assert.equal(merged[1].pct, 71);
assert.equal(merged[1].source, "kdeconnect");
assert.equal(merged[2].kind, "headphones");
assert.equal(merged[2].pct, 44);
assert.equal(merged[3].kind, "mouse");
assert.equal(merged[3].pct, 65);

// 3. Offline-first local Reminders markdown parsing / toggling / appending
const md0 = "- [ ] Buy milk\n- [x] Verify tests\nPlain note line\n* [ ] Ship 0.3.0\n";
const parsed = Array.from(ctx.parseRemindersMarkdown(md0));
assert.equal(parsed.length, 3);
assert.equal(parsed[0].done, false);
assert.equal(parsed[0].text, "Buy milk");
assert.equal(parsed[1].done, true);
assert.equal(parsed[2].line, 3);
const md1 = ctx.toggleReminderLine(md0, 0);
assert.equal(ctx.parseRemindersMarkdown(md1)[0].done, true);
const md2 = ctx.appendReminderLine(md1, "Check Light mode");
assert.equal(ctx.parseRemindersMarkdown(md2).length, 4);
assert.equal(ctx.parseRemindersMarkdown(md2)[3].text, "Check Light mode");

// 4. QML structural contracts
const macWidgets = fs.readFileSync(path.join(root, "MacShell/MacWidgets.qml"), "utf8");
assert.doesNotMatch(macWidgets, /readonly\s+property\s+bool\s+darkGlass\s*:\s*true/, "hardcoded darkGlass: true must be removed");
assert.match(macWidgets, /darkGlass\s*:\s*PlasmaAppearance\.darkMode/, "darkGlass must follow PlasmaAppearance.darkMode");
assert.match(macWidgets, /ExtraWidgets\s*\{/, "MacWidgets must instantiate ExtraWidgets");

const widgetVisual = fs.readFileSync(path.join(root, "MacShell/WidgetVisual.qml"), "utf8");
for (const kind of ["batteries", "notes", "reminders"]) {
    assert.match(widgetVisual, new RegExp(`["']${kind}["']`), `WidgetVisual.qml must expose ${kind}`);
}
assert.match(widgetVisual, /CardWidget\s*\{/, "WidgetVisual.qml must render graduated widgets via CardWidget");

const extraWidgets = fs.readFileSync(path.join(root, "MacShell/ExtraWidgets.qml"), "utf8");
assert.doesNotMatch(extraWidgets, /model:\s*Math\.max\(1,\s*Math\.min\(4,\s*list\.length\)\)/, "cBatteries must not fabricate a 0% ring when list is empty");
assert.match(extraWidgets, /No battery devices|No batteries/i, "cBatteries must render clean empty state when no batteries detected");

const macDock = fs.readFileSync(path.join(root, "MacShell/MacDock.qml"), "utf8");
for (const kind of ["batteries", "notes", "reminders"]) {
    assert.match(macDock, new RegExp(`type:\\s*["']${kind}["']`), `MacDock Settings gallery must list ${kind}`);
}

console.log("P2.3 Desktop Widgets contract tests passed.");
