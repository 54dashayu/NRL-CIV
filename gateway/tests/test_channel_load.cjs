const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('gateway/web/panel.js','utf8');
(async()=>{
 const nodes={},calls=[];const node=id=>nodes[id]??=( {value:'',textContent:'',checked:false,addEventListener(t,f){this[t]=f;}} );
 const settings={frequency:438100000,mode:'FM',duplex:'OFF',offset:0,tone_mode:'OFF',tx_tone:88.5,rx_tone:88.5,dtcs:{code:'023',polarity:'NN'}};
 const c=vm.createContext({$:node,setText:(id,t)=>node(id).textContent=t,busy:false,simulation:false,status:{online:true,control_enabled:true},selected:'B',formBand:null,presetLoaded:false,backgroundReading:false,loadedChannels:{live:{A:null,B:null},demo:{A:null,B:null}},channelSnapshot:JSON.stringify,real:{},paint(){},log(){},channelEntries:[{slot:2,name:'测试',settings}],api:async(action,value)=>{calls.push({action,value});return {ok:true,values:settings,confirmed:['frequency']};}});
 vm.runInContext(source.slice(source.indexOf('function requiredSettings('),source.indexOf("document.querySelectorAll('[data-target]')",source.indexOf("function fillParameters("))),c);
 vm.runInContext(source.slice(source.indexOf("$('loadChannel').addEventListener"),source.indexOf('\nrefreshChannels();')),c);
 node('channelList').value='2';
 await node('loadChannel').click();assert.equal(calls.length,0);assert.match(node('channelLoadFeedback').textContent,/VFO/);
 node('presetVfoConfirmed').checked=true;await node('loadChannel').click();assert.equal(calls.length,1);assert.equal(calls[0].action,'apply_settings');assert.equal(calls[0].value.band,'B');assert.equal(calls[0].value.settings.frequency,438100000);assert.match(node('channelLoadFeedback').textContent,/全部读回一致/);
 assert.equal(c.loadedChannels.live.B.name,'测试');assert.equal(c.loadedChannels.live.A,null);
 c.api=async()=>({ok:false,confirmed:[],failed:'frequency'});await node('loadChannel').click();assert.match(node('channelLoadFeedback').textContent,/未全部完成/);
 assert.equal(c.loadedChannels.live.B,null);
 c.status.online=false;await node('loadChannel').click();assert.match(node('channelLoadFeedback').textContent,/未连接/);
 console.log('PASS channel load VFO guard, direct apply to B, readback feedback, partial failure and offline guard');
})().catch(e=>{console.error(e);process.exitCode=1});
