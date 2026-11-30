const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const nodes={};const $=id=>nodes[id]??={events:{},setAttribute(){},addEventListener(n,f){this.events[n]=f}};
let reply={latest:10,frames:[]},timer,now=1000;
const c=vm.createContext({$,setText:(id,t)=>$(id).textContent=t,compactAudioCount:String,window:{confirm:()=>true},performance:{now:()=>now},fetch:async()=>({ok:true,json:async()=>reply}),setTimeout:f=>{timer=f},clearTimeout(){},Uint8Array,Int16Array,ArrayBuffer,DataView,atob:s=>Buffer.from(s,'base64').toString('binary')});
const s=fs.readFileSync('gateway/web/panel.js','utf8');vm.runInContext(s.slice(s.indexOf('// Duplex recording:')),c);
(async()=>{
 await $('recordAudio').events.click();await new Promise(setImmediate);
 assert.equal(vm.runInContext('recordCursor',c),10);assert.equal(vm.runInContext('recordBytes',c),0);
 const pcm=Buffer.alloc(320);for(let i=0;i<160;i++)pcm.writeInt16LE(1234,i*2);
 now=1200;reply={latest:11,frames:[{id:11,age_ms:0,pcm:pcm.toString('base64')}]};await timer();
 assert.equal(vm.runInContext('recordBytes',c),6400,'silence retains elapsed time');
 const epoch=c.window.duplexRecordingEpoch();const tx=Buffer.alloc(640);for(let i=0;i<320;i++)tx.writeInt16LE(-2345,i*2);
 c.window.recordUplinkAudio(new Uint8Array(tx),1300,epoch);
 await timer();
 now=2000;await $('recordAudio').events.click();
 assert.equal(vm.runInContext('recordBytes',c),32000);assert.equal($('exportRecording').disabled,false);
 const wav=Buffer.concat(vm.runInContext('recordingParts()',c).map(x=>Buffer.from(x)));
 assert.equal(wav.readUInt16LE(22),2);assert.equal(wav.readUInt32LE(24),8000);assert.equal(wav.readUInt32LE(28),32000);assert.equal(wav.readUInt32LE(40),32000);
 assert.equal(wav.readInt16LE(44+1440*4),1234);assert.equal(wav.readInt16LE(44+1440*4+2),0);
 assert.equal(wav.readInt16LE(44+2400*4),0);assert.equal(wav.readInt16LE(44+2400*4+2),-2345);
 assert.equal(wav.readInt16LE(44+4000*4),0,'pause is silence, not removed');
 // Unsent microphone samples and late responses from an older recording are excluded.
 const previous=vm.runInContext('recordBytes',c);c.window.recordUplinkAudio(new Uint8Array(tx),1900,null);assert.equal(vm.runInContext('recordBytes',c),previous);
 reply={latest:11,frames:[]};await $('recordAudio').events.click();c.window.recordUplinkAudio(new Uint8Array(tx),2100,epoch);assert.equal(vm.runInContext('recordBytes',c),0);
 console.log('PASS duplex stereo channels, wall-clock pauses, WAV lengths, cursor and recording epoch isolation');
})().catch(e=>{console.error(e);process.exitCode=1});
