const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('gateway/web/panel.js','utf8');
const start=source.includes('let controlQueue=')?source.indexOf('let controlQueue='):source.indexOf('async function api(');
const code=source.slice(start,source.indexOf('async function act('));
(async()=>{
 let release;const calls=[];
 const c=vm.createContext({Date,Error,JSON,Promise,setTimeout,fetch:async(_,o)=>{
 const req=JSON.parse(o.body);calls.push(req);
 if(req.action==='refresh')await new Promise(r=>release=r);
 return {ok:true,json:async()=>({ok:true})};
 }});vm.runInContext(code,c);
 const read=vm.runInContext("api('refresh')",c);await new Promise(setImmediate);
 const write=vm.runInContext("api('apply_settings',{band:'B',settings:{frequency:438100000}})",c);
 await new Promise(setImmediate);assert.equal(calls.length,1,'write must wait for automatic read');
 release();await Promise.all([read,write]);assert.equal(calls.length,2);assert.equal(calls[1].value.band,'B');
 let count=0;c.fetch=async()=>{count++;return {ok:false,json:async()=>({error:count===1?'另一个命令正在等待电台应答':'电台应答超时'})}};
 await assert.rejects(vm.runInContext("api('apply_settings',{})",c),/电台应答超时/);
 assert.equal(count,2,'retry only explicit pre-command busy rejection, never uncertain timeout');
 c.fetch=async()=>({ok:true,json:async()=>({ok:true})});await vm.runInContext("api('refresh')",c);
 console.log('PASS serialized refresh/write, safe busy retry and queue recovery');
})().catch(e=>{console.error(e);process.exitCode=1});
