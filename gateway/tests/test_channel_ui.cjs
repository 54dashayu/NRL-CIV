const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const s=fs.readFileSync('gateway/web/panel.js','utf8'),nodes={};
const values={channelSlot:'2',channelName:'测试',frequency:'438.100',mode:'FM',duplex:'-',offset:'5',tone_mode:'TSQL',tx_tone:'88.5',rx_tone:'88.5',dtcsCode:'023',dtcsPolarity:'NN'};
for(const [id,value]of Object.entries(values))nodes[id]={value};
const c=vm.createContext({$:id=>nodes[id],formBand:'B',selected:'B'});
vm.runInContext(s.slice(s.indexOf('function lcdSummary('),s.indexOf('let real=')),c);
vm.runInContext(s.slice(s.indexOf('function requiredSettings('),s.indexOf('function fillParameters(')),c);
vm.runInContext(s.slice(s.indexOf('function channelDetails('),s.indexOf('let channelEntries=[];')),c);
assert.equal(vm.runInContext('channelSaveIssues().length',c),0);
nodes.channelName.value='';nodes.offset.value='';const issues=vm.runInContext('channelSaveIssues().join(";")',c);assert(issues.includes('名称'));assert(issues.includes('频差'));
const detail=vm.runInContext("channelDetails({mode:'FM',duplex:'-',offset:5000000,tone_mode:'TSQL',tx_tone:88.5,rx_tone:88.5,dtcs:{code:'023',polarity:'NN'}})",c);assert(detail.includes('5.000 MHz'));assert(detail.includes('88.5'));assert(detail.includes('DUP −'));assert(!detail.includes('负频差'));assert(!detail.includes('单工'));assert(!detail.includes('023'),'inactive DTCS is omitted just like LCD');
const html=fs.readFileSync('gateway/web/index.html','utf8');assert(html.indexOf('class="channel-library"')<html.indexOf('id="loadChannel"'));assert(html.indexOf('class="channel-library"')<html.indexOf('id="presetVfoConfirmed"'));
console.log('PASS missing preset fields, channel details and library-side load controls');

nodes.channelName.value='航空';nodes.mode.value='AM';nodes.duplex.value='OFF';nodes.tone_mode.value='OFF';
for(const key of ['offset','tx_tone','rx_tone','dtcsCode','dtcsPolarity'])nodes[key].value='';
assert.equal(vm.runInContext('channelSaveIssues().length',c),0);
nodes.mode.value='FM';assert.equal(vm.runInContext('channelSaveIssues().length',c),0);
nodes.tone_mode.value='TONE';assert.match(vm.runInContext('channelSaveIssues().join(";")',c),/发射亚音/);
nodes.tx_tone.value='88.5';assert.equal(vm.runInContext('channelSaveIssues().length',c),0);
nodes.tone_mode.value='DTCS';assert.match(vm.runInContext('channelSaveIssues().join(";")',c),/DTCS/);
console.log('PASS AM and Simple/OFF allow absent inactive parameters; enabled tones stay required');

for(const mode of ['AM','AM-N']){
 const v={frequency:120600000,mode,duplex:'-',offset:6950000,tone_mode:'TSQL',tx_tone:97.4,rx_tone:97.4,power:'HIGH'};
 c.amSettings=v;
 assert.equal(vm.runInContext('lcdSummary(amSettings)',c),'');
 assert.equal(vm.runInContext('channelDetails(amSettings)',c),'120.600 MHz · '+mode);
}
console.log('PASS AM/AM-N omit inactive DUP and tone indicators, including stale preset values');
