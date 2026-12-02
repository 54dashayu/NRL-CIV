const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const nodes={};for(const id of ['roomForwarding','applyRoomForwarding','roomForwardingState'])nodes[id]={value:'0',disabled:true,textContent:'',events:{},addEventListener(k,f){this.events[k]=f;}};
let reply,requests=[];
const context={window:{},document:{getElementById:id=>nodes[id]},fetch:async(url,options)=>{requests.push([url,JSON.parse(options.body)]);return reply;}};
vm.runInNewContext(fs.readFileSync('gateway/web/room-forwarding.js','utf8'),context);
(async()=>{
const select=nodes.roomForwarding,button=nodes.applyRoomForwarding,state=nodes.roomForwardingState;
context.window.paintRoomForwarding({room_voice:false,device_paired:true});assert(button.disabled);
context.window.paintRoomForwarding({room_voice:true,device_paired:true,room_forwarding:0});assert(!button.disabled);assert.equal(select.value,'0');
select.value='3';select.events.change();context.window.paintRoomForwarding({room_voice:true,device_paired:true,room_forwarding:0});assert.equal(select.value,'3');assert.match(state.textContent,/尚未应用/);
reply={ok:false,json:async()=>({error:'未收到盒子确认'})};await button.events.click();assert.match(state.textContent,/未收到盒子确认/);assert.equal(select.value,'3');
reply={ok:true,json:async()=>({room_voice:true,device_paired:true,room_forwarding:3})};await button.events.click();assert.match(state.textContent,/已确认：双向转发/);assert.equal(requests[1][1].mode,3);
context.window.paintRoomForwarding({room_voice:true,device_paired:true,room_forwarding:1});assert.equal(select.value,'1');assert.match(state.textContent,/房间 → 2730/);
console.log('PASS four-mode forwarding, device readback, draft preservation and failed acknowledgement');
})();
