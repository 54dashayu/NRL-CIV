const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const nodes=new Map();
function node(id){if(!nodes.has(id))nodes.set(id,{textContent:'',dataset:{},value:id==='environment'?'live':'A',disabled:false,setAttribute(){},addEventListener(){}});return nodes.get(id);}
const writes=['up','down','writeFrequency','writeMode','writeMain'];
let refreshReply=null;
let calls=[],state={online:true,read_enabled:true,control_enabled:false,values:{frequency:145000000,mode:'FM',read_at:1},counts:{},commands_sent:0};
const c=vm.createContext({document:{getElementById:node,querySelectorAll:()=>writes.map(node)},Date,Number,JSON,Error,console,setTimeout(){},fetch:async(url,options)=>{
 if(url==='/api/status')return {ok:true,json:async()=>state};
 if(vm.runInContext('backgroundReading',c))assert.equal(vm.runInContext('busy',c),false,'Background refresh must not disable controls');calls.push(JSON.parse(options.body));if(JSON.parse(options.body).action==='refresh_both')return {ok:true,json:async()=>({A:{frequency:145500000,mode:'FM'},B:{frequency:438100000,mode:'FM'},final_main:JSON.parse(options.body).value})};return {ok:true,json:async()=>(refreshReply||{frequency:433800000,mode:'FM'})};
}});
vm.runInContext(fs.readFileSync(require('node:path').join(__dirname,'../web/panel.js'),'utf8'),c);
(async()=>{
 for(let i=0;i<5;i++)await new Promise(setImmediate);
 assert.deepEqual(calls.map(x=>x.action),['refresh'],'Initial read must run even with cached values');
 assert.equal(node('freqA').textContent,'---.---');assert.equal(node('mainA').textContent,'A');assert(node('liveParameters').textContent.includes('433.800'));assert.equal(node('freqB').textContent,'---.---');
 vm.runInContext("real={A:{frequency:145500000,mode:'FM',squelch:12},B:{frequency:438100000,mode:'FM',squelch:154}};status.last_selected_main='B';realMain={frequency:439250000,mode:'FM'};paint()",c);
 assert.equal(node('freqA').textContent,'145.500');assert.equal(node('freqB').textContent,'438.100');assert.equal(node('mainB').textContent,'B MAIN');
 assert(!node('detailsA').textContent.includes('SQL 12'));assert(!node('detailsB').textContent.includes('SQL 154'));
 vm.runInContext("real.B=null;paint()",c);assert.equal(node('freqA').textContent,'145.500');assert.equal(node('freqB').textContent,'---.---');
 vm.runInContext("real={A:null,B:null};paint()",c);
 assert(writes.every(id=>node(id).disabled));
 await vm.runInContext("act('refresh')",c);assert.deepEqual(calls.map(x=>x.action),['refresh','refresh'],'Refresh must never select MAIN');
 await vm.runInContext("act('frequency',145000000)",c);assert.equal(calls.length,2,'Blocked writes must not call API');
 state={...state,online:false,values:{}};await vm.runInContext('poll()',c);assert.equal(node('freqA').textContent,'---.---');
 // Automatic reads must use refresh only, pause when hidden, and preserve drafts.
 state={...state,online:true};node('readInterval').value='5000';node('frequency').value='438.125';calls=[];
 vm.runInContext('autoReadAt=0;initialReadAttempted=true',c);
 await vm.runInContext('poll()',c);
 assert.deepEqual(calls.map(x=>x.action),['refresh']);assert.equal(node('frequency').value,'438.125');
 c.document.visibilityState='hidden';vm.runInContext('autoReadAt=0',c);await vm.runInContext('poll()',c);assert.equal(calls.length,1);
 c.document.visibilityState='visible';vm.runInContext('autoReadAt=Date.now()',c);await vm.runInContext('poll()',c);assert.equal(calls.length,1,'fixed interval must not read again before five seconds');
 state={...state,online:false};await vm.runInContext('poll()',c);
 assert(!vm.runInContext("lcdSummary({duplex:'OFF',tone_mode:'OFF',squelch:154,power:'LOW'})",c).includes('SQL 154'));
 console.log('PASS automatic query-only refresh, hidden/pause suppression and draft preservation');
 // Handmic editing must never transmit; submission must preserve target.
 calls=[];node('micFrequency').value='';
 vm.runInContext("for(const k of '430.005')micEdit(k)",c);
 assert.equal(node('micFrequency').value,'430.005');assert.equal(calls.length,0);
 await vm.runInContext('micSubmit()',c);assert.equal(calls.length,0,'Offline submission blocked');
 vm.runInContext("status={online:true,control_enabled:true,write_actions:['main','frequency']};selected='B';",c);
 await vm.runInContext('micSubmit()',c);
 assert.deepEqual(calls[0],{action:'frequency',value:{band:'B',value:430005000}});
 node('micFrequency').value='430.001';await vm.runInContext('micSubmit()',c);assert.equal(calls.length,1,'Invalid grid blocked');
 vm.runInContext("busy=true;paintMic()",c);assert(node('micEnter').disabled);assert(node('micMain').disabled);
 console.log('PASS handmic local editing, offline blocking, B-target submission and grid validation');
 // Initial dual-band read restores server-confirmed MAIN, never default UI target.
 state={...state,online:true,read_enabled:true,control_enabled:true,write_actions:['main'],last_selected_main:'A',bands:{},values:{}};
 calls=[];node('readInterval').value='0';vm.runInContext("busy=false;selected='B';initialBandsRead=false;initialReadAttempted=false;autoReadAt=0",c);
 await vm.runInContext('poll()',c);
 assert.deepEqual(calls,[{action:'refresh_both',value:'A'}]);
 assert.equal(node('freqA').textContent,'145.500');assert.equal(node('freqB').textContent,'438.100');
 assert.equal(node('mainA').textContent,'A MAIN');
 state={...state,bands:{A:{frequency:145500000,mode:'FM'},B:{frequency:438100000,mode:'FM'}}};
 await vm.runInContext('poll()',c);assert.equal(calls.length,1,'Read both only once per page/connection');
 state={...state,last_selected_main:null};calls=[];vm.runInContext('initialBandsRead=false;autoReadAt=0',c);
 await vm.runInContext('poll()',c);assert.equal(calls.length,1,'Unknown MAIN initializes automatically');assert.equal(calls[0].action,'refresh_both');assert.equal(calls[0].value,vm.runInContext('selected',c));
 assert.equal(node('initialMainPrompt').hidden,true);
 vm.runInContext("real={A:{frequency:145500000,mode:'FM',squelch:12},B:{frequency:438100000,mode:'FM'}};selected='A';busy=false",c);
 refreshReply={frequency:438125000,mode:'FM',squelch:155,band:'B',band_source:'last_confirmed_main',read_at:123};
 node('frequency').value='145.600';await vm.runInContext("act('refresh',undefined,true)",c);
 assert.equal(node('freqA').textContent,'145.500');assert.equal(node('freqB').textContent,'438.125');assert(!node('detailsB').textContent.includes('SQL 155'));
 assert.equal(node('frequency').value,'145.600','Do not overwrite form drafts');
 refreshReply={frequency:439000000,mode:'FM',band:null};await vm.runInContext("act('refresh',undefined,true)",c);
 assert.equal(node('freqA').textContent,'145.500');assert.equal(node('freqB').textContent,'438.125');
 console.log('PASS periodic attributed B update preserves A, drafts and unassigned readback');
 console.log('PASS startup A/B read, original MAIN restoration and unknown MAIN guard');
 console.log('PASS panel initial/manual read-only requests, write blocking, MAIN label and offline clearing');
})().catch(e=>{console.error(e);process.exitCode=1;});
