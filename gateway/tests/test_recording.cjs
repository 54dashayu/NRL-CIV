const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const nodes={};const $=id=>nodes[id]??={events:{},setAttribute(){},addEventListener(n,f){this.events[n]=f}};
let reply={latest:10,frames:[]};let timer;
const c=vm.createContext({$,setText:(id,t)=>$(id).textContent=t,compactAudioCount:String,window:{confirm:()=>true},fetch:async()=>({ok:true,json:async()=>reply}),setTimeout:f=>{timer=f},clearTimeout(){},Uint8Array,ArrayBuffer,DataView,atob:s=>Buffer.from(s,'base64').toString('binary')});
const s=fs.readFileSync('gateway/web/panel.js','utf8');vm.runInContext(s.slice(s.indexOf('// Receive recording has its own cursor')),c);
(async()=>{
 await $('recordAudio').events.click();await new Promise(setImmediate);
 assert.equal(vm.runInContext('recordCursor',c),10);assert.equal(vm.runInContext('recordBytes',c),0,'start excludes old audio');
 reply={latest:11,frames:[{id:11,pcm:Buffer.alloc(320).toString('base64')}]};await timer();
 assert.equal(vm.runInContext('recordBytes',c),320);await timer();assert.equal(vm.runInContext('recordBytes',c),320,'no duplicate frames');
 await $('recordAudio').events.click();assert.equal($('exportRecording').disabled,false);
 const header=Buffer.from(vm.runInContext('recordingWavHeader(320)',c));assert.equal(header.toString('ascii',0,4),'RIFF');assert.equal(header.readUInt32LE(24),8000);assert.equal(header.readUInt32LE(40),320);assert.equal(header.readUInt16LE(34),16);
 console.log('PASS recording cursor, duplicate protection, independent stop and PCM16 WAV header');
})().catch(e=>{console.error(e);process.exitCode=1});
