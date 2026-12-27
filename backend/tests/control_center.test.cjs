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
const rec = vm.createContext({spectacleTray: null, PlasmaBackend: {service: args => calls.push(args)}});
vm.runInContext(method('toggleRecording') + '\n' + method('recTime'), rec);
rec.toggleRecording(); assert.equal(calls.length, 1);
rec.spectacleTray = {tooltipDescription: 'Time recorded: 0:12\nClick to finish recording'};
rec.toggleRecording(); assert.equal(calls.length, 1, 'native recording/rendering session must not be relaunched or aborted');
assert.equal(rec.recTime(), 'Time recorded: 0:12', 'show native elapsed text, no fabricated timer');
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







