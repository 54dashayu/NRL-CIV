'use strict';
(()=>{
 const nativeFetch=window.fetch.bind(window),client=crypto.randomUUID().replaceAll('-','');
 let csrf='',paired=false,owned=false,acquiring=false;
 window.nrlDevicePaired=()=>paired;
 const form=document.getElementById('devicePairForm'),status=document.getElementById('pairMessage');
 document.querySelector('.heading').appendChild(document.getElementById('cloudBar'));
 const headers=input=>{const h=new Headers(input||{});h.set('X-CSRF-Token',csrf);h.set('X-NRL-Client',client);return h;};
 const initialized=nativeFetch('/cloud/session').then(r=>r.json()).then(async s=>{paired=!!s.paired;csrf=s.csrf||'';form.hidden=paired;document.getElementById('cloudIdentity').textContent=paired?'设备已配对':'未配对 · 远程控制已锁定';if(paired)await acquire(true);}).catch(()=>{status.textContent='无法连接网关';});
 form.addEventListener('submit',async e=>{e.preventDefault();const button=form.querySelector('button');button.disabled=true;status.textContent='正在验证设备密钥…';const data=Object.fromEntries(new FormData(form));remember(data);form.elements.key.value='';try{const r=await nativeFetch('/cloud/pair',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});data.key='';const s=await r.json();if(!r.ok)throw Error(s.error);location.reload();}catch(e){data.key='';status.textContent=e.message;}finally{button.disabled=false;}});
 function invalid(){paired=owned=false;form.hidden=false;document.getElementById('cloudIdentity').textContent='配对已失效';}
 async function acquire(refresh=false){if(acquiring||!paired)return;acquiring=true;try{const r=await nativeFetch('/api/lease',{method:'POST',headers:headers({'Content-Type':'application/json'}),body:'{}'});const s=await r.json();owned=r.ok;if(r.status===401)invalid();document.getElementById('cloudLease').textContent=owned?'已取得控制权':(s.error==='另一页面正在控制电台'?'等待原页面释放控制权 · 自动重试':s.error);document.getElementById('cloudAcquire').hidden=owned;if(owned&&refresh){const read=await nativeFetch('/api/control',{method:'POST',headers:headers({'Content-Type':'application/json'}),body:JSON.stringify({action:'refresh'})});if(!read.ok)document.getElementById('cloudLease').textContent='已取得控制权 · 读取失败，请重试';}}catch(e){owned=false;}finally{acquiring=false;}}
 window.fetch=async(input,options={})=>{await initialized;if(!paired)return new Response(JSON.stringify({error:'请先使用设备密钥配对'}),{status:401,headers:{'Content-Type':'application/json'}});if((options.method||'GET').toUpperCase()==='POST'&&!owned)return new Response(JSON.stringify({error:'请先获取控制权'}),{status:409,headers:{'Content-Type':'application/json'}});const r=await nativeFetch(input,{...options,headers:headers(options.headers)});if(r.status===401)invalid();return r;};
 document.getElementById('cloudAcquire').addEventListener('click',()=>acquire(true));
 setInterval(()=>{if(paired&&!document.hidden)void acquire(!owned);},1000);
 document.getElementById('cloudLogout').addEventListener('click',async()=>{invalid();document.getElementById('cloudAcquire').hidden=true;document.getElementById('cloudLogout').hidden=true;document.getElementById('cloudLease').textContent='控制权未获取';status.textContent='已断开，请重新配对设备';try{const r=await nativeFetch('/cloud/logout',{method:'POST',headers:headers({'Content-Type':'application/json'}),body:'{}'});if(!r.ok)throw Error('服务器未确认断开，请重试或刷新');}catch(e){status.textContent=e.message;document.getElementById('cloudLogout').hidden=false;}});
 window.addEventListener('pagehide',()=>{if(owned)void nativeFetch('/api/release',{method:'POST',headers:headers({'Content-Type':'application/json'}),body:'{}',keepalive:true});});
 const routeFields=['callsign','device_ssid','controller_ssid','room_mode','private_room'];
 const remember=data=>{try{localStorage.setItem('nrl-pair-route',JSON.stringify(Object.fromEntries(routeFields.filter(k=>data[k]!==undefined).map(k=>[k,data[k]]))));}catch{}};
 try{const saved=JSON.parse(localStorage.getItem('nrl-pair-route')||'{}');for(const k of routeFields)if(saved[k]!==undefined&&form.elements[k])form.elements[k].value=saved[k];}catch{}
 const roomMode=()=>{if(form.elements.private_room)form.elements.private_room.disabled=form.elements.room_mode.value!=='manual';};
 form.elements.room_mode?.addEventListener('change',roomMode);if(form.elements.room_mode)roomMode();
 window.nrlRoutingChanged=data=>{remember(data);location.reload();};
 document.querySelectorAll('.connection-fields input,.connection-fields select').forEach(e=>{e.disabled=!['conn_server_host','conn_server_port','conn_controller_ssid','conn_room_mode','conn_private_room'].includes(e.id);});
 const card=document.querySelector('.connection-card');if(card){card.querySelector('summary').textContent='服务器、SSID 与房间设置';card.querySelector('details .hint').textContent='服务器填写公网域名或 IP；盒子后台也需设置相同服务器和端口。跟随模式由主站分配房间，手动模式仅申请网页端入房。两端须在同一房间，保存后重新配对。';}
 const save=document.getElementById('saveConnection');
 const fields=document.querySelector('.connection-fields');if(fields){fields.style.display='none';initialized.then(()=>{fields.style.display=paired?'':'none';if(save){save.disabled=!paired;save.textContent=paired?'保存连接设置并重新配对':'请先在顶部配对设备';}});}
})();
