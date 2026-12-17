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



