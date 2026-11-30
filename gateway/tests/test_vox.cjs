const vm=require('vm'),fs=require('fs'),assert=require('assert/strict');
const c=vm.createContext({});vm.runInContext(fs.readFileSync('gateway/web/vox.js','utf8')+';globalThis.gate=new VoiceGate()',c);
const gate=c.gate,voice=new Float32Array(320).fill(.1),quiet=new Float32Array(320).fill(.0001);
for(let i=0;i<20;i++)assert.equal(gate.feed(quiet,false),null);
for(let i=0;i<3;i++)assert.equal(gate.feed(voice,false),null);
assert.equal(gate.feed(voice,false),'start');
for(let i=0;i<1;i++)assert.equal(gate.feed(quiet,true),null);
assert.equal(gate.feed(quiet,true),'stop');
for(let i=0;i<1;i++)assert.equal(gate.feed(quiet,true),null);
assert.equal(gate.feed(voice,true),null);
for(let i=0;i<1;i++)assert.equal(gate.feed(quiet,true),null);
assert.equal(gate.feed(quiet,true),'stop');
console.log('PASS VOX noise rejection, attack, silence hang and speech resets hang');

// A -55 dBFS voice triggers the new default but not the previous threshold.
const softer=new Float32Array(320).fill(10**(-55/20));
gate.reset();
for(let i=0;i<3;i++)assert.equal(gate.feed(softer,false),null);
assert.equal(gate.feed(softer,false),"start");
gate.reset();
for(let i=0;i<4;i++)assert.equal(gate.feed(softer,false,{openDb:-34.4}),null);
console.log("PASS increased default sensitivity detects softer speech");
