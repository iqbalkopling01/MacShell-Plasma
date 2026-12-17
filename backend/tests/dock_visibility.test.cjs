const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
function predicate(file){
 const text=fs.readFileSync(file,'utf8');
 const start=text.indexOf('    function computeBusy(clients) {');
 const end=text.indexOf('\n    Connections {',start);
 const code=text.slice(start,end);
 const context={Array,root:{totalW0:780,hPad:10,margin:6,bgHeight:70},monData:[],busyMonitors:{}};
 vm.createContext(context);vm.runInContext(code,context);return context;
}
const api=predicate('MacShell/MacDock.qml');
const mon={id:0,name:'main',x:0,y:0,width:1920,height:1080,scale:1,activeWorkspace:{id:'1'},specialWorkspace:{id:0}};
const client={mapped:true,hidden:false,floating:true,monitor:0,workspace:{id:'1'},at:[400,40],size:[1100,1030]};
function blocks(context,c={},m=mon){context.monData=[m];context.computeBusy([{...client,...c}]);return context.busyMonitors.main===true;}
// Same fixtures fail with the inherited 0.1.4.2 policy, pass with native overlap.
const baseline=process.env.MACSHELL_DOCK_BASELINE;
if(baseline){const old=predicate(baseline);assert.equal(blocks(old),false);assert.equal(blocks(old,{at:[0,32],size:[960,1048]}),false);}
assert.equal(blocks(api),true,'normal near-maximized composer must hide dock');
assert.equal(blocks(api,{at:[0,32],size:[960,1048]}),true,'half-tiled app overlapping dock must hide');
assert.equal(blocks(api,{at:[400,40],size:[800,700]}),false,'small app away from dock leaves it visible');
assert.equal(blocks(api,{hidden:true}),false);
assert.equal(blocks(api,{mapped:false}),false);
assert.equal(blocks(api,{workspace:{id:'2'}}),false);
assert.equal(blocks(api,{monitor:1}),false,'other output filter preserved');
assert.equal(blocks(api,{floating:false,at:[0,0],size:[100,100]}),true,'retain maximized/fullscreen hide');
assert.equal(blocks(api,{at:[0,0],size:[500,1080]}),false);
assert.equal(blocks(api,{at:[400,0],size:[1100,1004]}),false,'touching top boundary is not overlap');
assert.equal(blocks(api,{}, {...mon,width:2880,height:1620,scale:1.5}),true,'fractional scale stays logical');
assert.equal(blocks(api,{at:[2320,40]}, {...mon,x:1920}),true,'nonzero output origin');
assert.equal(blocks(api,{size:[0,1080]}),false);
console.log('PASS: 13 actual computeBusy cases'+(baseline?' + 2 prior-version failure fixtures':''));
