const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
(async()=>{
 const nodes={},requests=[];for(const id of ['conn_server_host','connectionFeedback','connectionState','saveConnection','presetVfoConfirmed'])nodes[id]={value:'',textContent:'',disabled:false,checkValidity:()=>true,addEventListener(_,fn){this.click=fn;}};
 const context={document:{getElementById:id=>{assert.ok(nodes[id],`unexpected field ${id}`);return nodes[id];}},window:{},busy:false,status:{},log(){},fetch:async(url,options)=>{requests.push({url,options});return {ok:true,json:async()=>options?{requires_pairing:true}:{server_host:'radio.example',callsign:'KEEP',controller_ssid:123,room_mode:'manual',private_room:998}};}};
 let changed;context.window.nrlRoutingChanged=data=>changed=data;
 vm.createContext(context);vm.runInContext(fs.readFileSync('gateway/web/connection.js','utf8'),context);await new Promise(setImmediate);
 assert.equal(nodes.conn_server_host.value,'radio.example');nodes.conn_server_host.value='new.example';await nodes.saveConnection.click();
 assert.deepEqual(JSON.parse(requests.at(-1).options.body),{room_mode:'follow',server_host:'new.example'});assert.equal(changed.room_mode,'follow');
 context.status={tx:{phase:'sending'}};let n=requests.length;await nodes.saveConnection.click();assert.equal(requests.length,n);
 console.log('PASS host-only save preserves identity and port, follows assigned room, blocks during TX');
})();
