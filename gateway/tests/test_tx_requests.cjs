const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('gateway/web/mic.js','utf8');
let timer,resolveRequest;const logs=[];
const c=vm.createContext({Date,AbortController,txRequested:true,txLog:m=>logs.push(m),feedback(){},setTimeout(fn,ms){timer={fn,ms};return timer;},clearTimeout(){},fetch:(_,o)=>new Promise((resolve,reject)=>{resolveRequest=resolve;o.signal.addEventListener('abort',()=>reject(Error('signal is aborted without reason')));})});
vm.runInContext(source.slice(source.indexOf('async function request('),source.indexOf('window.pauseRadioPolling')),c);
(async()=>{
 const pending=vm.runInContext("request('audio',{token:'test',seq:0})",c);
 assert.equal(timer.ms,2500,'Audio must tolerate an 800ms network stall');
 resolveRequest({ok:true,json:async()=>({ok:true})});assert.equal((await pending).ok,true);
 const timedOut=vm.runInContext("request('audio',{token:'test',seq:1})",c);timer.fn();
 await assert.rejects(timedOut,/音频上传超时（2500 ms）/);
 const stop=vm.runInContext("request('stop',{token:'test'},true)",c);assert.equal(timer.ms,15000);
 resolveRequest({ok:true,json:async()=>({ok:true})});await stop;
 console.log('PASS bounded audio timeout, explicit diagnostic, and independent stop deadline');
})().catch(e=>{console.error(e);process.exitCode=1;});
