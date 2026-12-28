// Execute the actual QML control functions with isolated state; no desktop calls.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const source = fs.readFileSync(require('node:path').join(__dirname, '../../MacShell/MacBar.qml'), 'utf8');
function method(name) {
    const start = source.indexOf('function ' + name + '(');
    assert(start >= 0, name);
    const body = source.indexOf('{', start);
    let depth = 1, end = body + 1;
    for (; depth; end++) { if (source[end] === '{') depth++; if (source[end] === '}') depth--; }
    return source.slice(start, end);
}
const c = vm.createContext({root: {ccEnabled: true}, ui: {toastScreen: true, pop: ''}});
vm.runInContext(method('onCcRequest'), c);
c.onCcRequest('open'); assert.equal(c.ui.pop, 'cc');
c.onCcRequest('open'); assert.equal(c.ui.pop, 'cc', 'open must be idempotent');
c.onCcRequest('toggle'); assert.equal(c.ui.pop, '');
c.onCcRequest('toggle'); assert.equal(c.ui.pop, 'cc');
c.ui.toastScreen = false; c.root.ccEnabled = false;
c.onCcRequest('close'); assert.equal(c.ui.pop, '', 'close works after focus or enabled state changes');
c.ui.pop = 'wifi'; c.onCcRequest('close'); assert.equal(c.ui.pop, 'wifi', 'close does not dismiss unrelated popups');
const calls = [];
let activated = 0;
const rec = vm.createContext({
    spectacleTray: null,
    recording: false,
    captureHudOpen: false,
    captureOptionsOpen: false,
    captureCountdown: 0,
    capturePendingRecordMode: '',
    captureTimerSec: 0,
    captureShowPointer: false,
    screenshotDesktop: true,
    screenshotDir: '/tmp/shots',
    screenshotSave: true,
    screenshotClipboard: true,
    screenshotNotify: true,
    I18n: { tr: s => s },
    PlasmaBackend: { service: args => calls.push(args) }
});
vm.runInContext(
    method('toggleRecording') + '\n' +
    method('stopRecording') + '\n' +
    method('recTime') + '\n' +
    method('recShortTime') + '\n' +
    method('captureDestination') + '\n' +
    method('setCaptureDestination') + '\n' +
    method('buildCaptureServiceArgs'),
    rec
);
// P1.3: toggleRecording opens the Tahoe Capture HUD instead of spawning spectacle --gui immediately.
rec.toggleRecording();
assert.equal(calls.length, 0, 'toggleRecording must open Capture HUD instead of immediate spectacle --gui spawn');
assert.equal(rec.captureHudOpen, true, 'toggleRecording must open captureHudOpen when idle');
rec.spectacleTray = {
    tooltipDescription: 'Time recorded: 0:12\nClick to finish recording',
    activate: () => { activated++; }
};
rec.recording = true;
assert.equal(rec.recTime(), 'Time recorded: 0:12', 'show native elapsed text, no fabricated timer');
assert.equal(rec.recShortTime(), '0:12', 'extract compact elapsed clock for MacBar red pill');
assert.equal(rec.stopRecording(), true, 'stopRecording must activate spectacleTray to finish recording');
assert.equal(activated, 1, 'stopRecording must invoke spectacleTray.activate()');

// P1.3: captureDestination + buildCaptureServiceArgs contract across all 5 modes & options
assert.equal(rec.captureDestination(), 'desktop');
assert.deepEqual(
    Array.from(rec.buildCaptureServiceArgs('screen', { destination: 'desktop', timerSec: 3, showPointer: true, dir: '/tmp/shots', clipboard: true, notify: true })),
    ['screenshot', 'screen', '--desktop', '--clipboard', '--timer', '3', '--pointer']
);
assert.deepEqual(
    Array.from(rec.buildCaptureServiceArgs('window', { destination: 'folder', timerSec: 10, showPointer: false, dir: '/tmp/shots', clipboard: false, notify: true })),
    ['screenshot', 'window', '--directory', '/tmp/shots', '--timer', '10']
);
assert.deepEqual(
    Array.from(rec.buildCaptureServiceArgs('region', { destination: 'clipboard', timerSec: 0, showPointer: true, dir: '/tmp/shots', clipboard: true, notify: false })),
    ['screenshot', 'region', '--no-save', '--clipboard', '--no-notify', '--pointer']
);
assert.deepEqual(
    Array.from(rec.buildCaptureServiceArgs('record-screen', { destination: 'desktop', timerSec: 0, showPointer: false })),
    ['recording', 'screen']
);
assert.deepEqual(
    Array.from(rec.buildCaptureServiceArgs('record-region', { destination: 'desktop', timerSec: 0, showPointer: true })),
    ['recording', 'region', '--pointer']
);
rec.setCaptureDestination('clipboard');
assert.equal(rec.captureDestination(), 'clipboard');
assert.equal(rec.screenshotSave, false);
assert.equal(rec.screenshotClipboard, true);
rec.setCaptureDestination('folder');
assert.equal(rec.captureDestination(), 'folder');
assert.equal(rec.screenshotDesktop, false);
assert.equal(rec.screenshotSave, true);

// P1.3 review guardrails: duplicate recording blocked, overlapping countdown cancelled, lock blocks dispatch
let timerStopped = 0;
rec.captureCountdownTimer = { stop: () => { timerStopped++; }, restart: () => {} };
rec.captureMode = 'region';
rec.lastCaptureArgs = [];
rec.PlasmaBackend.screenLocked = false;
vm.runInContext(method('cancelCaptureCountdown') + '\n' + method('runCaptureMode'), rec);
const callsBefore = calls.length;
rec.recording = true;
assert.deepEqual(Array.from(rec.runCaptureMode('record-screen')), [], 'must not spawn duplicate recording while active');
assert.equal(calls.length, callsBefore);
rec.recording = false;
rec.captureCountdown = 3;
rec.capturePendingRecordMode = 'record-screen';
rec.runCaptureMode('screen');
assert.equal(rec.captureCountdown, 0, 'dispatching screenshot must cancel pending recording countdown');
assert.ok(timerStopped >= 1);
rec.PlasmaBackend.screenLocked = true;
assert.deepEqual(Array.from(rec.runCaptureMode('screen')), [], 'screenLocked must block capture dispatch');

assert.ok(source.includes('WlrLayershell.namespace: "macshell-plasma-capture"'), 'Capture HUD LayerShell window must exist');
assert.ok(source.includes('id: recordingPill'), 'Red Stop + elapsed-time pill must exist in MacBar');

// P1.4: KDE Connect Continuity & Live Activities contracts
const contCtx = vm.createContext({ I18n: { tr: s => s } });
vm.runInContext(
    method('primaryContinuityDevice') + '\n' +
    method('continuityBatteryText') + '\n' +
    method('computeLiveActivities'),
    contCtx
);
assert.equal(contCtx.primaryContinuityDevice([]), null, 'absent devices must never fabricate a device');
const phone = { id: 'dev1', name: 'Pixel 9', battery: 84, charging: true, networkType: '5G', networkStrength: 4, canShare: true, canClipboard: true, canRing: true };
assert.equal(contCtx.primaryContinuityDevice([phone]).name, 'Pixel 9');
assert.equal(contCtx.continuityBatteryText(phone), '84% · Charging');
assert.equal(contCtx.continuityBatteryText({ name: 'Phone', battery: 40, charging: false }), '40%');
assert.equal(contCtx.continuityBatteryText({ name: 'Phone', battery: null, charging: false }), '');

// Live Activities: idle -> empty; recording + clock timer + transfer -> ordered entries
assert.deepEqual(Array.from(contCtx.computeLiveActivities(false, '', 0, null, [], '', '')), [], 'Live Activities must be empty when idle');
const fakeClock = {
    timer: { state: 'running', total: 300000, left: 150000, label: 'Tea' },
    timerLeft: () => 150000,
    fmtDur: () => '02:30'
};
const acts = contCtx.computeLiveActivities(
    true, '0:42', 0, fakeClock,
    [{ id: 't1', fileName: 'slides.pdf', deviceName: 'Pixel 9', progress: 65 }],
    '', ''
);
assert.equal(acts.length, 3);
assert.equal(acts[0].kind, 'recording');
assert.equal(acts[0].badge, '0:42');
assert.equal(acts[1].kind, 'timer');
assert.equal(acts[1].badge, '02:30');
assert.ok(Math.abs(acts[1].progress - 0.5) < 0.01);
assert.equal(acts[2].kind, 'transfer');
assert.equal(acts[2].badge, '65%');

assert.ok(source.includes('id: liveActivityPill'), 'Live Activities capsule must exist in MacBar');
assert.ok(source.includes('id: liveActivityPop'), 'Live Activities popover must exist in MacBar');
assert.ok(source.includes('id: cContinuity'), 'Continuity CC tile must exist');
assert.ok(source.includes('id: ccContinuityPage'), 'Continuity CC subpage must exist');
assert.ok(source.includes('kdeConnectDevices'), 'Battery popover & CC must bind to kdeConnectDevices');

// P1.5: Dynamic Wallpaper pair defaults & Dark<->Light seamless sync contract
const wpCalls = [];
const wpCtx = vm.createContext({
    wpDirList: ['/assets/wallpapers/tahoe-day.svg', '/assets/wallpapers/tahoe-night.svg', '/pics/Peak-Light.png', '/pics/Peak-Dark.png'],
    wallpaperAppearance: 'auto',
    darkMode: false,
    wpPairLight: '',
    wpPairDark: '',
    wpAppliedPair: '',
    wpPendingPath: '',
    wallpaperPath: '',
    wallpaperVideo: '',
    hub: { dock: { wallpaperPath: '' }, widgets: null },
    PlasmaBackend: { serviceExecutable: '/usr/bin/plasma-service' },
    wpApplyProc: { running: false, command: null },
    root: null
});
wpCtx.root = wpCtx;
Object.defineProperty(wpCtx, 'wpHasPair', { get() { return wpCtx.wpPairLight !== '' && wpCtx.wpPairDark !== ''; } });
vm.runInContext(
    method('resolveWallpaperPairDefaults') + '\n' +
    method('wpPairOf') + '\n' +
    method('hhmmToMin') + '\n' +
    method('wpApplyAppearance'),
    wpCtx
);

// 1. Unconfigured -> auto-populates built-in MIT Day/Night SVGs; configured -> never overwritten
const autoPop = wpCtx.resolveWallpaperPairDefaults('', '', '/assets/tahoe-day.svg', '/assets/tahoe-night.svg');
assert.equal(autoPop.populated, true);
assert.equal(autoPop.light, '/assets/tahoe-day.svg');
assert.equal(autoPop.dark, '/assets/tahoe-night.svg');

const keepUser = wpCtx.resolveWallpaperPairDefaults('/my/custom-day.png', '/my/custom-night.png', '/assets/tahoe-day.svg', '/assets/tahoe-night.svg');
assert.equal(keepUser.populated, false);
assert.equal(keepUser.light, '/my/custom-day.png');
assert.equal(keepUser.dark, '/my/custom-night.png');

const keepPartial = wpCtx.resolveWallpaperPairDefaults('/my/only-light.png', '', '/assets/tahoe-day.svg', '/assets/tahoe-night.svg', false);
assert.equal(keepPartial.populated, false);
const keepExplicitSingle = wpCtx.resolveWallpaperPairDefaults('', '', '/assets/tahoe-day.svg', '/assets/tahoe-night.svg', true);
assert.equal(keepExplicitSingle.populated, false, 'explicit single-wallpaper user choice must never be overwritten on restart');

// 2. wpPairOf recognizes both *-day/*-night and *-Light/*-Dark pairs
const dayPair = wpCtx.wpPairOf('/assets/wallpapers/tahoe-day.svg');
assert.deepEqual({ light: dayPair.light, dark: dayPair.dark }, { light: '/assets/wallpapers/tahoe-day.svg', dark: '/assets/wallpapers/tahoe-night.svg' });
const lightPair = wpCtx.wpPairOf('/pics/Peak-Dark.png');
assert.deepEqual({ light: lightPair.light, dark: lightPair.dark }, { light: '/pics/Peak-Light.png', dark: '/pics/Peak-Dark.png' });

// 3. Seamless Light <-> Dark sync dispatches atomic multi-monitor wallpaper switch and queues rapid toggles
wpCtx.wpPairLight = '/assets/wallpapers/tahoe-day.svg';
wpCtx.wpPairDark = '/assets/wallpapers/tahoe-night.svg';
wpCtx.darkMode = false;
wpCtx.wpApplyAppearance();
assert.deepEqual(Array.from(wpCtx.wpApplyProc.command), ['/usr/bin/plasma-service', 'wallpaper', '/assets/wallpapers/tahoe-day.svg']);
assert.equal(wpCtx.wpApplyProc.running, true);
// Rapid flip to Dark while Light apply is still running must queue wpPendingPath instead of dropping it
wpCtx.darkMode = true;
wpCtx.wpApplyAppearance();
assert.equal(wpCtx.wpPendingPath, '/assets/wallpapers/tahoe-night.svg');

assert.ok(source.includes('assets/wallpapers/tahoe-day.svg'), 'MacBar.qml must reference built-in tahoe-day.svg');
assert.ok(source.includes('assets/wallpapers/tahoe-night.svg'), 'MacBar.qml must reference built-in tahoe-night.svg');
console.log('Control Center isolated behavior checks passed');

const trayBody = source.match(/readonly property var spectacleTray: \{([\s\S]*?)\n    \}/)[1];
for (const id of ['Spectacle','spectacle','org.kde.spectacle']) {
 const item = {id}; const context = vm.createContext({SystemTray:{items:{values:[item]}}});
 assert.equal(vm.runInContext('(function(){'+trayBody+'})()', context), item);
}

// Battery popover separation & formatting contract
assert.ok(source.includes('ui.openPop("battery"'), 'Battery bar indicator must open dedicated battery popover instead of Control Center');
assert.ok(!/id:\s*batRow[\s\S]{0,1600}?onClicked:\s*ui\.openPop\("cc"/.test(source), 'Battery bar indicator must not open Control Center');

const popCtx = vm.createContext({
    pop: '', menuX: 0, menuDropX: 0, menuModel: [], calYear: 0, calMonth: 0, spCalm: false, spReqCalm: false,
    root: { menuModelFor: () => [] }
});
vm.runInContext(method('openPop'), popCtx);
popCtx.openPop('cc', 0);
assert.equal(popCtx.pop, 'cc');
popCtx.openPop('battery', 420);
assert.equal(popCtx.pop, 'battery', 'Opening battery popover closes Control Center');
assert.equal(popCtx.menuX, 420);
popCtx.openPop('battery', 420);
assert.equal(popCtx.pop, '', 'Clicking battery indicator again closes battery popover');
popCtx.openPop('battery', 420);
popCtx.openPop('cc', 0);
assert.equal(popCtx.pop, 'cc', 'Opening Control Center closes battery popover');

const batHelpers = vm.createContext({
    I18n: { tr: s => s },
    UPowerDeviceState: { Unknown: 0, Charging: 1, Discharging: 2, Empty: 3, FullyCharged: 4, PendingCharge: 5, PendingDischarge: 6 }
});
vm.runInContext(
    method('batteryStateText') + '\n' +
    method('batterySourceText') + '\n' +
    method('formatBatteryDuration') + '\n' +
    method('formatBatteryWatts') + '\n' +
    method('formatBatteryHealth'),
    batHelpers
);
assert.equal(batHelpers.batteryStateText(1, true), 'Charging');
assert.equal(batHelpers.batteryStateText(2, true), 'Discharging');
assert.equal(batHelpers.batteryStateText(4, true), 'Fully Charged');
assert.equal(batHelpers.batterySourceText(false), 'Power Adapter');
assert.equal(batHelpers.batterySourceText(true), 'Battery');
assert.equal(batHelpers.formatBatteryDuration(5400), '1 h 30 min');
assert.equal(batHelpers.formatBatteryDuration(900), '15 min');
assert.equal(batHelpers.formatBatteryWatts(14.36), '14.4 W');
assert.equal(batHelpers.formatBatteryWatts(0), '');
assert.equal(batHelpers.formatBatteryHealth({healthSupported: false, healthPercentage: 0}, {healthSupported: true, healthPercentage: 83.73}), '84%');

// Spotlight Baloo-independent folder search merging contract
const openedLocations = [];
const spotCtx = vm.createContext({
    I18n: { tr: s => s },
    Quickshell: {
        env: k => (k === 'HOME' ? '/home/user' : ''),
        execDetached: () => {}
    },
    PlasmaBackend: { service: args => openedLocations.push(args) },
    recentHits: [],
    recentLoading: false,
    folderSearchHits: [
        { name: 'Downloads', path: '/home/user/Downloads', displayPath: '~/Downloads' },
        { name: 'MacShell-Plasma-0.2.0', path: '/home/user/Downloads/MacShell-Plasma-0.2.0', displayPath: '~/Downloads/MacShell-Plasma-0.2.0' }
    ],
    folderSearchQuery: 'downloads',
    folderSearchLoading: false,
    appList: [],
    appUsage: {},
    openPath: p => openedLocations.push(['legacy-open', p]),
    relTime: () => 'Just now'
});
spotCtx.root = spotCtx;
vm.runInContext(
    method('pathItem') + '\n' +
    method('folderItemsForQuery') + '\n' +
    method('mergeSpotlightResults'),
    spotCtx
);

// 1. Plain query when Baloo is disabled (Milou returns 0 results): folder names MUST appear!
const plainNoBaloo = spotCtx.mergeSpotlightResults('downloads', true, [], false, spotCtx.folderItemsForQuery('downloads'), false);
assert.equal(plainNoBaloo.length, 2, 'Folders must appear in Spotlight even when Baloo/Milou returns empty');
assert.equal(plainNoBaloo[0].title, 'Downloads');
assert.equal(plainNoBaloo[0].glyph, 'folder');
assert.equal(plainNoBaloo[0].path, true);
plainNoBaloo[0].run();
assert.deepEqual(Array.from(openedLocations[0]), ['open-location', '/home/user/Downloads']);

// 2. Milou returns an app/web match, but no folder match: folder matches are merged without duplicating file:// matches
const withAppAndDuplicate = spotCtx.mergeSpotlightResults(
    'downloads',
    true,
    [
        { title: 'Download Manager', sub: 'Application', glyph: 'search', run: () => {} },
        { title: 'Downloads', sub: '/home/user/Downloads', glyph: 'folder', fileUrl: 'file:///home/user/Downloads', run: () => {} }
    ],
    false,
    spotCtx.folderItemsForQuery('downloads'),
    false
);
assert.equal(withAppAndDuplicate.filter(it => it.title === 'Downloads').length, 1, 'Must deduplicate folder already returned by Milou');
assert.ok(withAppAndDuplicate.some(it => it.title === 'MacShell-Plasma-0.2.0'), 'Must still append non-duplicate local folder matches');

// 3. Explicit "file <query>" mode shows local folders instead of "No matching indexed files"
const filesMode = spotCtx.mergeSpotlightResults('file downloads', true, [], false, spotCtx.folderItemsForQuery('file downloads'), false);
assert.equal(filesMode[0].title, 'Downloads');
assert.equal(filesMode[1].title, 'MacShell-Plasma-0.2.0');

// Sprint 1 (P0.1 & P0.2): Adaptive Tahoe OSD HUD & Borderless Tahoe Menu Bar contract
assert.ok(/property\s+bool\s+barGlass:\s*false/.test(source), 'Borderless Tahoe Menu Bar must default barGlass to false');
assert.ok(/property\s+real\s+barBgOpacity:\s*0(?:\.0+)?\b/.test(source), 'Borderless Tahoe Menu Bar must default barBgOpacity to 0');

const osdCtx = vm.createContext({
    I18n: { tr: s => s },
    Qt: { rgba: (r, g, b, a) => `rgba(${r},${g},${b},${a})` }
});
vm.runInContext(
    method('osdColorsForMode') + '\n' +
    method('osdTitleForEvent') + '\n' +
    method('osdValueLabelForEvent'),
    osdCtx
);
const darkOsd = osdCtx.osdColorsForMode(true, false, '');
const lightOsd = osdCtx.osdColorsForMode(false, false, '');
assert.notEqual(darkOsd.fg, lightOsd.fg, 'OSD HUD foreground must adapt between Dark Mode and Light Mode (never hardcoded white)');
assert.equal(osdCtx.osdTitleForEvent('mic', true, ''), 'Microphone Off');
assert.equal(osdCtx.osdTitleForEvent('kbd_brightness', false, ''), 'Keyboard');
assert.equal(osdCtx.osdTitleForEvent('powerprofile', false, 'performance'), 'Power Mode');
assert.equal(osdCtx.osdValueLabelForEvent('powerprofile', 1, false, 'power-saver'), 'Low Power');
assert.equal(osdCtx.osdValueLabelForEvent('volume', 0.64, true, ''), 'Muted');
assert.equal(osdCtx.osdValueLabelForEvent('brightness', 0.75, false, ''), '75%');

// Sprint 3 (P1.1 Step 1): Inline Klipper Clipboard tab contract
let clipRefreshes = 0;
let nativeClipDelayCalls = 0;
let spotFocusCalls = 0;
const spModeCtx = vm.createContext({
    pop: 'spot',
    spMode: 'home',
    spQuery: 'abc',
    spHoverLabel: 'Clipboard',
    spSel: 2,
    armed: 'x',
    clipMenu: true,
    emCat: 0,
    spInput: { text: 'abc', cursorPosition: 3, forceActiveFocus() {} },
    appsInput: { text: '' },
    clipInput: { text: '' },
    emojiInput: { text: '' },
    nativeClipboardDelay: { restart() { nativeClipDelayCalls++; } },
    spFocusTimer: { restart() { spotFocusCalls++; } },
    root: {
        clipRefresh() { clipRefreshes++; },
        emojiRecent: []
    }
});
vm.runInContext(method('spSetMode'), spModeCtx);
spModeCtx.spSetMode('clip');
assert.equal(spModeCtx.pop, 'spot', 'spSetMode("clip") must keep Spotlight open for inline clipPanel');
assert.equal(spModeCtx.spMode, 'clip', 'spSetMode("clip") must activate built-in clip mode');
assert.equal(nativeClipDelayCalls, 0, 'spSetMode("clip") must NOT fall back to nativeClipboardDelay');
assert.equal(clipRefreshes, 1, 'spSetMode("clip") must refresh Klipper entries');
assert.equal(spotFocusCalls, 1, 'spSetMode("clip") must focus clipInput');

const spotOpenCtx = vm.createContext({
    spotlightEnabled: true,
    spotWant: 'home',
    spotRequest: 0,
    nativeClipboardDelay: { restart() { throw new Error('spotOpen("clip") must not call nativeClipboardDelay'); } }
});
vm.runInContext(method('spotOpen'), spotOpenCtx);
spotOpenCtx.spotOpen('clip');
assert.equal(spotOpenCtx.spotWant, 'clip', 'spotOpen("clip") must request inline clip tab');
assert.equal(spotOpenCtx.spotRequest, 1, 'spotOpen("clip") must trigger Spotlight open');

const clipEntryCtx = vm.createContext({
    I18n: { tr: s => s, locale: () => ({ toString: () => '27 Dec' }) },
    Qt: { formatDateTime: () => '18:30' },
    root: { use24h: true },
    clipDir: '/tmp/clip',
    clipWhen: () => 'Copied 18:30'
});
vm.runInContext(method('normalizeQtColor') + '\n' + method('clipEntry'), clipEntryCtx);
const urlItem = clipEntryCtx.clipEntry('0', 'https://kde.org/plasma', 1700000000, 'hash-url', 0);
assert.equal(urlItem.kind, 'url');
assert.equal(urlItem.host, 'kde.org');
assert.equal(urlItem.hash, 'hash-url');
const colorItem = clipEntryCtx.clipEntry('1', '#0a84ff', 1700000000, 'hash-col', 1);
assert.equal(colorItem.kind, 'color');
assert.equal(colorItem.color, '#0a84ff');
const rgbColor = clipEntryCtx.clipEntry('2', 'rgb(10, 132, 255)', 1700000000, 'hash-rgb', 2);
assert.equal(rgbColor.kind, 'color');
assert.equal(rgbColor.color, '#0a84ff', 'rgb() must normalize to Qt-compatible hex color');
const cssHex8 = clipEntryCtx.clipEntry('3', '#0a84ff80', 1700000000, 'hash-hex8', 3);
assert.equal(cssHex8.kind, 'color');
assert.equal(cssHex8.color, '#800a84ff', 'CSS #RRGGBBAA must convert to Qt #AARRGGBB');
const invalidRgb = clipEntryCtx.clipEntry('4', 'rgb(999, 0, 0)', 1700000000, 'hash-bad', 4);
assert.equal(invalidRgb.kind, 'text', 'Out-of-range rgb(999,0,0) must not be parsed as color');
const multiText = clipEntryCtx.clipEntry('5', 'Line one\n  Line two', 1700000000, 'hash-txt', 5);
assert.equal(multiText.kind, 'text');
assert.equal(multiText.title, 'Line one Line two');
assert.equal(multiText.text, 'Line one\n  Line two');
assert.ok(source.includes('clipSetRetention'), 'MacBar must expose retention selector helper');
assert.ok(!/sh\("cliphist /.test(source), 'Clipboard actions must use Klipper D-Bus service instead of cliphist');

// Sprint 3 (P1.1 Step 2): Keyboard tabs Alt+1..4 (Apps / Files / Actions / Clipboard)
let recentsLoaded = 0;
let tabClipRefreshes = 0;
const keyTabCtx = vm.createContext({
    Qt: {
        AltModifier: 0x08000000,
        ControlModifier: 0x04000000,
        ShiftModifier: 0x02000000,
        Key_1: 0x31, Key_2: 0x32, Key_3: 0x33, Key_4: 0x34,
        Key_Escape: 0x01000000, Key_Down: 0x01000015, Key_Up: 0x01000013,
        Key_Left: 0x01000012, Key_Right: 0x01000014, Key_Tab: 0x01000001,
        Key_Backtab: 0x01000002, Key_Delete: 0x01000007,
        Key_Return: 0x01000004, Key_Enter: 0x01000005
    },
    pop: 'spot',
    spMode: 'home',
    spQuery: '',
    spHoverLabel: '',
    spSel: 0,
    armed: '',
    clipMenu: false,
    emCat: 0,
    emCols: 12,
    spResults: [],
    spInput: { text: '', cursorPosition: 0, forceActiveFocus() {} },
    appsInput: { text: '' },
    clipInput: { text: '' },
    emojiInput: { text: '' },
    spFocusTimer: { restart() {} },
    spEscape() {},
    spMove() {},
    spEnter() {},
    root: {
        clipRefresh() { tabClipRefreshes++; },
        clipDelete() {},
        clipPick() {},
        loadRecents() { recentsLoaded++; },
        emojiRecent: []
    }
});
vm.runInContext(method('spSetMode') + '\n' + method('spSelectTab') + '\n' + method('spKey'), keyTabCtx);
function sendKey(key, modifiers) {
    const ev = { key, modifiers: modifiers || 0, accepted: false };
    keyTabCtx.spKey(ev);
    return ev;
}
assert.equal(sendKey(0x31, 0x08000000).accepted, true, 'Alt+1 must be handled');
assert.equal(keyTabCtx.spMode, 'apps', 'Alt+1 must switch to Apps tab');

assert.equal(sendKey(0x32, 0x08000000).accepted, true, 'Alt+2 must be handled');
assert.equal(keyTabCtx.spMode, 'home', 'Alt+2 must switch to home/Files prefix');
assert.equal(keyTabCtx.spInput.text, 'file ', 'Alt+2 must prefill "file " prefix');
assert.equal(keyTabCtx.spQuery, 'file ', 'Alt+2 must set spQuery to "file "');
assert.equal(recentsLoaded, 1, 'Alt+2 must load recent files');

assert.equal(sendKey(0x33, 0x08000000).accepted, true, 'Alt+3 must be handled');
assert.equal(keyTabCtx.spMode, 'actions', 'Alt+3 must switch to Actions tab');

assert.equal(sendKey(0x34, 0x08000000).accepted, true, 'Alt+4 must be handled');
assert.equal(keyTabCtx.spMode, 'clip', 'Alt+4 must switch to Clipboard tab');
assert.equal(tabClipRefreshes, 1, 'Alt+4 must refresh Klipper clipboard history');

// Plain "1" without Alt must NOT hijack typing
const plainOne = sendKey(0x31, 0);
assert.equal(plainOne.accepted, false, 'Plain digit 1 without Alt must not switch tabs');
assert.equal(keyTabCtx.spMode, 'clip');

// Sprint 3 (P1.1 Step 3): search-local files (PDFs/images/archives) appear when Baloo/Milou is off
const localOpened = [];
const localSpotCtx = vm.createContext({
    I18n: { tr: s => s },
    Quickshell: { env: k => (k === 'HOME' ? '/home/user' : ''), execDetached: () => {} },
    PlasmaBackend: { service: args => localOpened.push(args) },
    recentHits: [],
    recentLoading: false,
    folderSearchHits: [
        { name: 'Tahoe-Design.pdf', path: '/home/user/Documents/Tahoe-Design.pdf', displayPath: '~/Documents/Tahoe-Design.pdf', isDir: false, kind: 'file', category: 'PDF Document' },
        { name: 'tahoe-wallpaper.png', path: '/home/user/Pictures/tahoe-wallpaper.png', displayPath: '~/Pictures/tahoe-wallpaper.png', isDir: false, kind: 'file', category: 'Image' },
        { name: 'tahoe-backup.tar.gz', path: '/home/user/Downloads/tahoe-backup.tar.gz', displayPath: '~/Downloads/tahoe-backup.tar.gz', isDir: false, kind: 'file', category: 'Archive' }
    ],
    folderSearchQuery: 'tahoe',
    folderSearchLoading: false,
    openPath: p => localOpened.push(['legacy-open', p]),
    relTime: () => 'Just now'
});
localSpotCtx.root = localSpotCtx;
vm.runInContext(
    method('pathItem') + '\n' +
    method('folderItemsForQuery') + '\n' +
    method('mergeSpotlightResults'),
    localSpotCtx
);
const localMerged = localSpotCtx.mergeSpotlightResults(
    'tahoe', true, [], false, localSpotCtx.folderItemsForQuery('tahoe'), false
);
assert.equal(localMerged.length, 3, 'Local PDFs, images, and archives must appear even when Baloo/Milou returns empty');
assert.equal(localMerged[0].title, 'Tahoe-Design.pdf');
assert.equal(localMerged[0].glyph, 'doc');
assert.ok(localMerged[0].sub.includes('PDF Document'));
assert.equal(localMerged[1].glyph, 'photo');
localMerged[0].run();
assert.deepEqual(Array.from(localOpened[0]), ['open-path', '/home/user/Documents/Tahoe-Design.pdf']);
// Deduplicate file already returned by Milou via file:// URL
const dedupedLocal = localSpotCtx.mergeSpotlightResults(
    'tahoe', true,
    [{ title: 'Tahoe-Design.pdf', sub: '/home/user/Documents/Tahoe-Design.pdf', glyph: 'doc', fileUrl: 'file:///home/user/Documents/Tahoe-Design.pdf', run: () => {} }],
    false, localSpotCtx.folderItemsForQuery('tahoe'), false
);
assert.equal(dedupedLocal.filter(it => it.title === 'Tahoe-Design.pdf').length, 1, 'Must deduplicate local file already returned by Milou');
assert.ok(source.includes('"search-local"'), 'MacBar must invoke plasma_services search-local');

// Sprint 3 (P1.1 Step 4): Always-on calc/conversions (SI + IEC data, temp, length, mass, vol, time)
// + Quick Actions merged at top even when Milou is active + stale query execution guard
const qaCalls = [];
const copiedValues = [];
const qaCtx = vm.createContext({
    I18n: { tr: s => s },
    Quickshell: {
        env: k => (k === 'HOME' ? '/home/user' : ''),
        execDetached: cmd => copiedValues.push(cmd)
    },
    PlasmaBackend: { service: args => qaCalls.push(['service', args]) },
    recentHits: [],
    recentLoading: false,
    folderSearchHits: [],
    folderSearchQuery: '',
    folderSearchLoading: false,
    openPath: p => qaCalls.push(['openPath', p]),
    relTime: () => 'Just now',
    startQuickTimer: (ms, label) => qaCalls.push(['timer', ms, label]),
    setDndForDuration: ms => qaCalls.push(['dndDur', ms]),
    setDndEnabled: on => qaCalls.push(['dnd', on]),
    setAppearance: mode => qaCalls.push(['appearance', mode]),
    setRadio: (kind, on) => qaCalls.push(['radio', kind, on]),
    emptyTrash: () => qaCalls.push(['emptyTrash'])
});
qaCtx.root = qaCtx;
vm.runInContext(
    method('calcValue') + '\n' +
    method('conversion') + '\n' +
    method('parseQuickDurationMs') + '\n' +
    method('quickActionItems') + '\n' +
    method('instantSpotlightItems') + '\n' +
    method('pathItem') + '\n' +
    method('folderItemsForQuery') + '\n' +
    method('mergeSpotlightResults'),
    qaCtx
);

// Unit conversions: SI & IEC data, temp (C/F/K), length, mass, volume, time
assert.equal(qaCtx.conversion('1 GiB to MiB').title, '1024 MiB');
assert.equal(qaCtx.conversion('1 GB to MB').title, '1000 MB');
assert.equal(qaCtx.conversion('2 KiB to B').title, '2048 B');
assert.equal(qaCtx.conversion('100 c to f').title, '212 °F');
assert.equal(qaCtx.conversion('0 c to k').title, '273.15 K');
assert.equal(qaCtx.conversion('5 km to mi').title, '3.106856 mi');
assert.equal(qaCtx.conversion('2 kg to lb').title, '4.409245 lb');
assert.equal(qaCtx.conversion('1 gal to l').title, '3.78541 L');
assert.equal(qaCtx.conversion('2 h to min').title, '120 min');
assert.equal(qaCtx.conversion('3 days to h').title, '72 h');
assert.equal(qaCtx.conversion('1 constructor to constructor'), null, 'Prototype keys must never match conversion units');
// Negative copy values must pass "--" to wl-copy so leading dash is never parsed as a flag
copiedValues.length = 0;
qaCtx.conversion('0 k to c').run();
assert.deepEqual(Array.from(copiedValues[0]), ['wl-copy', '--', '-273.15 °C']);
copiedValues.length = 0;
const negCalc = qaCtx.mergeSpotlightResults('5 - 12', true, [], false, [], false);
assert.equal(negCalc[0].title, '-7');
negCalc[0].run();
assert.deepEqual(Array.from(copiedValues[0]), ['wl-copy', '--', '-7']);

// Always merge calc & conversion at top even when Milou is active and returns results!
const milouStub = [{ title: 'Some App', sub: 'Application', glyph: 'search', run: () => {} }];
const calcTop = qaCtx.mergeSpotlightResults('24 * 7', true, milouStub, false, [], false);
assert.equal(calcTop[0].title, '168', 'Calculator result must appear at top even when Milou is active');
assert.equal(calcTop[1].title, 'Some App', 'Milou results must remain right below instant local result');

const convTop = qaCtx.mergeSpotlightResults('1 GiB to MiB', true, milouStub, false, [], false);
assert.equal(convTop[0].title, '1024 MiB', 'Unit conversion must appear at top even when Milou is active');

// Quick Actions merged at top even when Milou is active
for (const [q, expectedAction] of [
    ['timer 10m', ['timer', 600000, '10m']],
    ['dnd 1h', ['dndDur', 3600000]],
    ['dark', ['appearance', 'dark']],
    ['light', ['appearance', 'light']],
    ['wifi on', ['radio', 'wifi', true]],
    ['wifi off', ['radio', 'wifi', false]],
    ['bt on', ['radio', 'bluetooth', true]],
    ['bt off', ['radio', 'bluetooth', false]],
    ['eject', ['service', ['eject']]],
    ['empty trash', ['emptyTrash']]
]) {
    qaCalls.length = 0;
    const res = qaCtx.mergeSpotlightResults(q, true, milouStub, false, [], false);
    assert.ok(res.length >= 1, `Quick Action must match "${q}"`);
    assert.equal(res[0].query, q, `Merged item must carry query stamp for "${q}"`);
    res[0].run();
    assert.deepEqual(JSON.parse(JSON.stringify(qaCalls[0])), expectedAction, `Quick Action "${q}" must trigger expected handler`);
}

// Stale query results must NEVER execute in spActivate!
let executedStale = false;
let executedFresh = false;
const staleCtx = vm.createContext({
    pop: 'spot',
    spMode: 'home',
    spQuery: 'dark',
    armed: '',
    spResults: [
        { title: 'Stale item', query: 'old query', run() { executedStale = true; } },
        { title: 'Fresh item', query: 'dark', run() { executedFresh = true; } }
    ]
});
vm.runInContext(method('spActivate'), staleCtx);
staleCtx.spActivate(0);
assert.equal(executedStale, false, 'spActivate must refuse to execute stale query result');
assert.equal(staleCtx.pop, 'spot', 'Spotlight must stay open when stale result is rejected');
staleCtx.spActivate(1);
assert.equal(executedFresh, true, 'spActivate must execute fresh matching query result');
assert.equal(staleCtx.pop, '');

// Sprint 3 (P1.2 Step 1): Interactive Now Playing (MPRIS seek/scrub + active player switcher)
const mprisState = {
    preferredPlayerKey: '',
    Mpris: { players: { values: [] } }
};
const mprisCtx = vm.createContext(mprisState);
mprisCtx.root = mprisCtx;
vm.runInContext(
    method('mprisPlayerKey') + '\n' +
    method('mprisPlayerLabel') + '\n' +
    method('activeMprisPlayers') + '\n' +
    method('resolveActivePlayer') + '\n' +
    method('cycleMprisPlayer') + '\n' +
    method('seekPlayerToFraction'),
    mprisCtx
);

const spotify = {
    dbusName: 'org.mpris.MediaPlayer2.spotify',
    identity: 'Spotify',
    desktopEntry: 'spotify',
    isPlaying: true,
    lengthSupported: true,
    positionSupported: true,
    canSeek: true,
    length: 200,
    position: 40,
    positionChangedCalls: 0,
    positionChanged() { this.positionChangedCalls++; }
};
const browser = {
    dbusName: 'org.mpris.MediaPlayer2.chromium.instance123',
    identity: 'Chromium',
    desktopEntry: 'chromium',
    isPlaying: false,
    lengthSupported: true,
    positionSupported: true,
    canSeek: true,
    length: 300,
    position: 10,
    positionChangedCalls: 0,
    positionChanged() { this.positionChangedCalls++; }
};
const unseekable = {
    dbusName: 'org.mpris.MediaPlayer2.radio',
    identity: 'Internet Radio',
    isPlaying: true,
    lengthSupported: false,
    positionSupported: false,
    canSeek: false,
    length: 0,
    position: 0
};

mprisCtx.Mpris.players.values = [browser, spotify];
const activeList = mprisCtx.activeMprisPlayers(mprisCtx.Mpris.players.values);
assert.equal(activeList.length, 2);
assert.equal(mprisCtx.resolveActivePlayer(activeList, ''), spotify, 'Default selection prefers playing MPRIS player');
assert.equal(mprisCtx.mprisPlayerLabel(spotify), 'Spotify');
assert.equal(mprisCtx.mprisPlayerLabel({ dbusName: 'org.mpris.MediaPlayer2.vlc' }), 'vlc');

// Cycling switches deterministically to the next player and persists preferredPlayerKey
mprisCtx.player = spotify;
const cycled1 = mprisCtx.cycleMprisPlayer();
assert.equal(cycled1, browser, 'Cycling from Spotify must select Chromium');
assert.equal(mprisCtx.preferredPlayerKey, mprisCtx.mprisPlayerKey(browser));
assert.equal(mprisCtx.resolveActivePlayer(activeList, mprisCtx.preferredPlayerKey), browser, 'Preferred player sticks even while another player is playing');

// If preferred player disappears, fall back cleanly to playing player
assert.equal(mprisCtx.resolveActivePlayer([spotify], mprisCtx.preferredPlayerKey), spotify, 'Missing preferred player falls back to available playing player');

// Seeking writes clamped real position (seconds) and never fabricates position for unseekable/zero-length players
assert.equal(mprisCtx.seekPlayerToFraction(spotify, 0.5), true);
assert.equal(spotify.position, 100, 'Seek to 0.5 of 200s must set position=100s');
assert.equal(spotify.positionChangedCalls, 1, 'Seek should request fresh position update from MPRIS player');
assert.equal(mprisCtx.seekPlayerToFraction(spotify, 1.5), true);
assert.equal(spotify.position, 200, 'Seek above 1.0 must clamp to track length');
assert.equal(mprisCtx.seekPlayerToFraction(spotify, -0.2), true);
assert.equal(spotify.position, 0, 'Seek below 0.0 must clamp to 0');
assert.equal(mprisCtx.seekPlayerToFraction(unseekable, 0.5), false, 'Unseekable player must refuse seek without mutating position');
assert.equal(unseekable.position, 0, 'Unseekable player position must never be fabricated');
assert.equal(mprisCtx.seekPlayerToFraction(null, 0.5), false);
assert.ok(source.includes('cycleMprisPlayer()'), 'cNowPlaying must expose MPRIS player cycling control');
assert.ok(source.includes('seekPlayerToFraction('), 'cNowPlaying progress bar must use seekPlayerToFraction for click/drag scrubbing');

// Sprint 3 (P1.2 Step 2): Timed Focus subpage (cFocus chevron + NotificationManager presets)
const focusCalls = [];
const focusCtx = vm.createContext({
    I18n: { tr: s => s },
    dnd: false,
    use24h: true,
    setDndEnabled: on => focusCalls.push(['enabled', on]),
    setDndUntil: ms => focusCalls.push(['until', ms])
});
focusCtx.root = focusCtx;
vm.runInContext(
    method('focusPresetTargetDate') + '\n' +
    method('applyFocusPreset') + '\n' +
    method('formatFocusUntil'),
    focusCtx
);

const afternoon = new Date(2026, 11, 27, 14, 30, 0, 0);
const oneHour = focusCtx.focusPresetTargetDate('1h', afternoon);
assert.equal(oneHour.getTime() - afternoon.getTime(), 3600000, '1h preset must add exactly 1 hour');

const eveningSameDay = focusCtx.focusPresetTargetDate('evening', afternoon);
assert.equal(eveningSameDay.getFullYear(), 2026);
assert.equal(eveningSameDay.getMonth(), 11);
assert.equal(eveningSameDay.getDate(), 27);
assert.equal(eveningSameDay.getHours(), 19);
assert.equal(eveningSameDay.getMinutes(), 0);

const lateNight = new Date(2026, 11, 27, 20, 15, 0, 0);
const eveningNextDay = focusCtx.focusPresetTargetDate('evening', lateNight);
assert.equal(eveningNextDay.getDate(), 28, 'Evening preset after 19:00 must target tomorrow 19:00');
assert.equal(eveningNextDay.getHours(), 19);
assert.equal(eveningNextDay.getMinutes(), 0);

const tomorrowFromEvening = focusCtx.focusPresetTargetDate('tomorrow', lateNight);
assert.equal(tomorrowFromEvening.getDate(), 28, 'Tomorrow morning preset at 20:15 must target next day 07:00');
assert.equal(tomorrowFromEvening.getHours(), 7);
assert.equal(tomorrowFromEvening.getMinutes(), 0);

const earlyMorning = new Date(2026, 11, 28, 2, 15, 0, 0);
const tomorrowFromEarly = focusCtx.focusPresetTargetDate('tomorrow', earlyMorning);
assert.equal(tomorrowFromEarly.getDate(), 28, 'Tomorrow morning preset at 02:15 must target upcoming 07:00');
assert.equal(tomorrowFromEarly.getHours(), 7);

focusCtx.applyFocusPreset('1h', afternoon);
assert.deepEqual(focusCalls[0], ['until', oneHour.getTime()]);
focusCtx.applyFocusPreset('evening', afternoon);
assert.deepEqual(focusCalls[1], ['until', eveningSameDay.getTime()]);
focusCtx.applyFocusPreset('tomorrow', lateNight);
assert.deepEqual(focusCalls[2], ['until', tomorrowFromEvening.getTime()]);
focusCtx.applyFocusPreset('dnd', afternoon);
assert.deepEqual(focusCalls[3], ['enabled', true]);

assert.equal(focusCtx.formatFocusUntil(eveningSameDay.getTime(), afternoon.getTime(), true), 'Until 19:00');
assert.equal(focusCtx.formatFocusUntil(tomorrowFromEvening.getTime(), lateNight.getTime(), true), 'Until tomorrow 07:00');
assert.equal(focusCtx.formatFocusUntil(afternoon.getTime() + 40 * 86400000, afternoon.getTime(), true), '', 'Indefinite (>24h) DND should not fabricate a short timed label');
assert.equal(focusCtx.formatFocusUntil(0, afternoon.getTime(), true), '');

assert.ok(/id:\s*cFocus[\s\S]{0,900}?hasArrow:\s*true/.test(source), 'cFocus tile must expose chevron arrow');
assert.ok(/id:\s*cFocus[\s\S]{0,1000}?ui\.ccPage\s*=\s*"focus"/.test(source), 'cFocus chevron must open focus subpage');
assert.ok(source.includes('id: ccFocusPage'), 'Control Center must include ccFocusPage subpage');
const dndSettingsSrc = fs.readFileSync(require('node:path').join(__dirname, '../../MacShell/Plasma/NativeDndSettings.qml'), 'utf8');
assert.ok(dndSettingsSrc.includes('function setUntil('), 'NativeDndSettings must expose setUntil() wired to notificationsInhibitedUntil');
assert.ok(dndSettingsSrc.includes('notificationsInhibitedUntil'), 'NativeDndSettings must write KDE NotificationManager notificationsInhibitedUntil');
const nativeDndSrc = fs.readFileSync(require('node:path').join(__dirname, '../../MacShell/Plasma/NativeDnd.qml'), 'utf8');
assert.doesNotMatch(nativeDndSrc, /function\s+setManual\s*\([^)]*\)\s*\{\s*if\s*\(!available\s*\|\|\s*busy\)/, 'NativeDnd.setManual must not silently drop Off/On changes while confirm timer is running');
assert.doesNotMatch(nativeDndSrc, /function\s+setUntil\s*\([^)]*\)\s*\{\s*if\s*\(!available\s*\|\|\s*busy\)/, 'NativeDnd.setUntil must not silently drop preset changes while confirm timer is running');
assert.doesNotMatch(source, /text:\s*ec\.modelData\s*\?\s*ec\.modelData\[0\]\s*:\s*""/, 'emojiGrid delegate must guard undefined modelData[0] before assigning to QString');
assert.match(source, /function\s+spSelectTab\s*\(tab\)[\s\S]{0,160}?tab\s*===\s*"home"[\s\S]{0,120}?spSetMode\(tab\)/, 'spSelectTab must handle returning to home mode cleanly');

// Sprint 3 (P1.2 Step 3): Sound & Display subpages (Night Shift 2500K-6500K + Dark Mode + Sound outputs/inputs/apps)
const nightCtx = vm.createContext({
    nightTemp: 4000,
    nightTempTimer: { restarted: 0, restart() { this.restarted++; } }
});
nightCtx.root = nightCtx;
vm.runInContext(
    method('clampNightTemp') + '\n' +
    method('nightTempToFrac') + '\n' +
    method('fracToNightTemp') + '\n' +
    method('setNightTemp'),
    nightCtx
);
assert.equal(nightCtx.clampNightTemp(1800), 2500, 'Night Shift slider min must clamp to 2500K');
assert.equal(nightCtx.clampNightTemp(8000), 6500, 'Night Shift slider max must clamp to 6500K');
assert.equal(nightCtx.clampNightTemp(3640), 3600, 'Night Shift temperature snaps to 100K increments');
assert.equal(nightCtx.nightTempToFrac(2500), 0);
assert.equal(nightCtx.nightTempToFrac(4500), 0.5);
assert.equal(nightCtx.nightTempToFrac(6500), 1);
assert.equal(nightCtx.fracToNightTemp(0), 2500);
assert.equal(nightCtx.fracToNightTemp(0.5), 4500);
assert.equal(nightCtx.fracToNightTemp(1), 6500);
nightCtx.setNightTemp(3340);
assert.equal(nightCtx.nightTemp, 3300);
assert.equal(nightCtx.nightTempTimer.restarted, 1);

assert.ok(source.includes('id: soundContent'), 'Sound subpage must reuse shared soundContent component (volCol model)');
assert.ok(source.includes('id: ccSoundPage'), 'Control Center must include ccSoundPage subpage');
assert.ok(source.includes('id: displayContent'), 'Display subpage must provide displayContent component');
assert.ok(source.includes('id: ccDisplayPage'), 'Control Center must include ccDisplayPage subpage');
assert.ok(/id:\s*cSound[\s\S]{0,2400}?ui\.ccPage\s*=\s*"sound"/.test(source), 'cSound must open sound subpage');
assert.ok(/id:\s*cDisplay[\s\S]{0,2400}?ui\.ccPage\s*=\s*"display"/.test(source), 'cDisplay must open display subpage');
assert.ok(source.includes('ui.ccPage === "sound"'), 'audioTick timer and cc height must support sound subpage');

// Sprint 3 (P1.2 Step 4): Pin-to-Menu-Bar toggle in CC Edit Mode + vertical category dots rail
const pinCatCtx = vm.createContext({
    I18n: { tr: s => s },
    barWidgets: ['appleMenu', 'volume', 'wifi', 'bluetooth', 'controlCenter', 'clock'],
    ccControls: ['wifi', 'nowplaying', 'bluetooth', 'airplane', 'focus', 'record', 'nightshift', 'keepawake', 'display', 'sound'],
    ccPos: [],
    ccSizes: [],
    ccMaxRows: 8,
    ccCellH: 66,
    ccGap: 6,
    ccSliderGap: 10,
    ccBtnSizes: [[1, 1], [2, 1], [2, 2]],
    ccCatalog: [
        { id: 'wifi', label: 'Wi-Fi', glyph: 'wifi', w: 2, h: 1, sizes: [[1, 1], [2, 1], [2, 2]] },
        { id: 'bluetooth', label: 'Bluetooth', glyph: 'bluetooth', w: 2, h: 1, sizes: [[1, 1], [2, 1], [2, 2]] },
        { id: 'airplane', label: 'Airplane Mode', glyph: 'airplane', w: 1, h: 1, sizes: [[1, 1], [2, 1], [2, 2]] },
        { id: 'focus', label: 'Do Not Disturb', glyph: 'moon', w: 2, h: 1, sizes: [[1, 1], [2, 1], [2, 2]] },
        { id: 'nightshift', label: 'Night Shift', glyph: 'nightshift', w: 1, h: 1, sizes: [[1, 1], [2, 1], [2, 2]] },
        { id: 'keepawake', label: 'Keep Awake', glyph: 'coffee', w: 1, h: 1, sizes: [[1, 1], [2, 1], [2, 2]] },
        { id: 'gaming', label: 'Game Mode', glyph: 'gamepad', w: 2, h: 1, sizes: [[1, 1], [2, 1], [2, 2]] },
        { id: 'record', label: 'Screen Recording', glyph: 'record', w: 2, h: 1, sizes: [[1, 1], [2, 1], [2, 2]] },
        { id: 'nowplaying', label: 'Now Playing', glyph: 'note', w: 2, h: 2, sizes: [[2, 2], [4, 1], [4, 2]] },
        { id: 'display', label: 'Display', glyph: 'sun', w: 4, h: 1, sizes: [[4, 1]] },
        { id: 'sound', label: 'Sound', glyph: 'speaker', w: 4, h: 1, sizes: [[4, 1]] }
    ]
});
pinCatCtx.root = pinCatCtx;
vm.runInContext(
    method('barWidgetEnabled') + '\n' +
    method('setBarWidget') + '\n' +
    method('ccBarWidgetId') + '\n' +
    method('isCcPinned') + '\n' +
    method('toggleCcPin') + '\n' +
    method('ccDef') + '\n' +
    method('ccLayout') + '\n' +
    method('ccCategoryIds') + '\n' +
    method('ccVisibleControls') + '\n' +
    method('ccPlanForCategory'),
    pinCatCtx
);

assert.equal(pinCatCtx.ccBarWidgetId('sound'), 'volume', 'Sound CC tile must map to Menu Bar volume widget');
assert.equal(pinCatCtx.ccBarWidgetId('wifi'), 'wifi');
assert.equal(pinCatCtx.ccBarWidgetId('focus'), 'focus');
assert.equal(pinCatCtx.isCcPinned('sound'), true);
assert.equal(pinCatCtx.isCcPinned('focus'), false);

pinCatCtx.toggleCcPin('focus');
assert.equal(pinCatCtx.isCcPinned('focus'), true, 'Toggling pin on Focus must add it to persisted barWidgets');
assert.ok(pinCatCtx.barWidgets.includes('focus'));
pinCatCtx.toggleCcPin('sound');
assert.equal(pinCatCtx.isCcPinned('sound'), false, 'Toggling pin off Sound must remove volume from barWidgets');
assert.ok(!pinCatCtx.barWidgets.includes('volume'));

// Category filtering: All / Connectivity / Media & Display
const allIds = pinCatCtx.ccVisibleControls(pinCatCtx.ccControls, 'all');
assert.equal(allIds.length, pinCatCtx.ccControls.length);
const connIds = pinCatCtx.ccVisibleControls(pinCatCtx.ccControls, 'connectivity');
assert.deepEqual(Array.from(connIds), ['wifi', 'bluetooth', 'airplane', 'focus']);
const mediaIds = pinCatCtx.ccVisibleControls(pinCatCtx.ccControls, 'media');
assert.deepEqual(Array.from(mediaIds), ['nowplaying', 'record', 'nightshift', 'keepawake', 'display', 'sound']);

const connPlan = pinCatCtx.ccPlanForCategory('connectivity', false);
assert.equal(connPlan.items.length, 4);
assert.equal(connPlan.items[0].row, 0, 'Filtered category layout must pack cleanly from row 0 without leading gaps');
const editPlan = pinCatCtx.ccPlanForCategory('connectivity', true);
assert.equal(editPlan.items.length, pinCatCtx.ccControls.length, 'Edit Mode must always show full All layout');

assert.ok(source.includes('id: ccRail'), 'Control Center must include vertical category dots side rail (ccRail)');
assert.ok(source.includes('toggleCcPin('), 'CC Edit Mode must expose Pin-to-Menu-Bar toggle');
assert.ok(source.includes('k === "pin"'), 'Glyph must draw a clean-room pin icon');











