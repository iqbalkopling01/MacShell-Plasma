const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const api = {};
vm.createContext(api);
vm.runInContext(fs.readFileSync('MacShell/Plasma/DockIdentity.js', 'utf8'), api);
const entries = [
 {id:'org.gnome.Nautilus', icon:'finder'},
 {id:'org.kde.dolphin', startupClass:'dolphin', icon:'finder'},
 {id:'io.github.soyeb_jim285.HyprFM', startupClass:'hyprfm', icon:'finder'},
 {id:'chatgpt'}, {id:'google-chrome', startupClass:'Google-chrome'},
 {id:'chrome-work-profile', startupClass:'Google-chrome'},
 {id:'CaseApp'}, {id:'caseapp'}, {id:'__proto__'}
];
const idx=api.buildIndex(entries);
const resolve=(id,cls='',name='',desktop='')=>api.resolve(idx,id,cls,name,desktop);
assert.equal(resolve('Chatgpt').key,'chatgpt');
assert.equal(resolve('/usr/share/applications/org.gnome.Nautilus.desktop').key,'org.gnome.Nautilus');
assert.equal(resolve('hyprfm','hyprfm').entry.id,'io.github.soyeb_jim285.HyprFM');
assert.equal(resolve('raw-instance','dolphin').key,'org.kde.dolphin');
assert.equal(resolve('raw-instance','','dolphin').key,'org.kde.dolphin');
assert.equal(resolve('google-chrome','Google-chrome','','chrome-work-profile').key,'chrome-work-profile');
assert.equal(resolve('unknown-browser','Google-chrome').entry,null,'ambiguous StartupWMClass must not merge profiles');
assert.notEqual(resolve('org.gnome.Nautilus').key,resolve('org.kde.dolphin').key,'same icon does not imply same app');
assert.notEqual(resolve('CaseApp').key,resolve('caseapp').key,'exact IDs retain case');
assert.equal(resolve('CASEAPP').entry,null,'ambiguous folded IDs remain unresolved');
assert.equal(resolve('__proto__').key,'__proto__');
assert.equal(resolve('unknown').key,'unresolved:unknown');
assert.equal(api.showWindowCell(false,true,false),false,'running app must not get an icon preview');
assert.equal(api.showWindowCell(false,true,true),false,'minimized windows remain grouped');
assert.equal(api.showWindowCell(true,true,false),true,'future actual previews may have separate cells');
console.log('PASS: 15 dock identity/grouping cases');
// Exercise the real reorder code: preserve unknown pins and drag the Apps slot.
const dock=fs.readFileSync('MacShell/MacDock.qml','utf8');
const reorder=dock.slice(dock.indexOf('    function reorderPinned('),dock.indexOf('    function resetAppsSlot('));
const state={pinned:['org.gnome.Nautilus','chatgpt','missing.desktop'],items:[
 {kind:'app',key:'org.gnome.Nautilus',pinned:true,entry:{id:'org.gnome.Nautilus'}},
 {kind:'app',key:'chatgpt',pinned:true,entry:{id:'chatgpt'}},
 {kind:'sep',key:'separator'},
 {kind:'app',key:'__apps',pinned:false,special:'apps'}
],keyOf:id=>api.resolve(idx,id,'','','').key,store:{setText:s=>state.saved=s},rebuild:()=>{},lastSig:'old'};
vm.createContext(state);vm.runInContext(reorder,state);
state.reorderPinned(0,1);
assert.deepEqual(JSON.parse(state.saved),['chatgpt','org.gnome.Nautilus','missing.desktop']);
state.reorderPinned(3,1);
assert.deepEqual(JSON.parse(state.saved),['org.gnome.Nautilus','__apps','chatgpt','missing.desktop']);
assert.doesNotMatch(dock,/onVisibleChanged:.*showNormal\(/,'visibility notifications must not cancel native maximize/fullscreen');
console.log('PASS: 2 real pin-reorder cases + native window state regression');

const previous = [{kind:'app',key:'a'},{kind:'app',key:'b'}];
const stable = rows => Array.from(api.stableRunningOrder(rows,previous),x=>x.key);
assert.deepEqual(stable([{key:'b'},{key:'a'}]),['a','b'],'focus/restack preserves icon positions');
assert.deepEqual(stable([{key:'new'},{key:'b'},{key:'a'}]),['a','b','new'],'new apps append');
assert.deepEqual(stable([{key:'b'}]),['b'],'closed apps disappear');
console.log('PASS: stable running icon order across focus/minimize, launch and close');
