'use strict';
(()=>{
 const nativeFetch=window.fetch.bind(window),client=crypto.randomUUID().replaceAll('-','');
 let csrf='',paired=false,owned=false,acquiring=false;
 window.nrlDevicePaired=()=>paired;
 const form=document.getElementById('devicePairForm'),status=document.getElementById('pairMessage');
 document.querySelector('.heading').appendChild(document.getElementById('cloudBar'));
 const headers=input=>{const h=new Headers(input||{});h.set('X-CSRF-Token',csrf);h.set('X-NRL-Client',client);return h;};
 const initialized=nativeFetch('/cloud/session').then(r=>r.json()).then(async s=>{paired=!!s.paired;csrf=s.csrf||'';form.hidden=paired;document.getElementById('cloudIdentity').textContent=paired?'设备已配对':'未配对 · 远程控制已锁定';if(paired)await acquire(true);}).catch(()=>{status.textContent='无法连接网关';});
 form.addEventListener('submit',async e=>{e.preventDefault();const button=form.querySelector('button');button.disabled=true;status.textContent='正在验证设备密钥…';const data=Object.fromEntries(new FormData(form));form.elements.key.value='';try{const r=await nativeFetch('/cloud/pair',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});data.key='';const s=await r.json();if(!r.ok)throw Error(s.error);location.reload();}catch(e){data.key='';status.textContent=e.message;}finally{button.disabled=false;}});
 function invalid(){paired=owned=false;form.hidden=false;document.getElementById('cloudIdentity').textContent='配对已失效';}
 async function acquire(refresh=false){if(acquiring||!paired)return;acquiring=true;try{const r=await nativeFetch('/api/lease',{method:'POST',headers:headers({'Content-Type':'application/json'}),body:'{}'});const s=await r.json();owned=r.ok;if(r.status===401)invalid();document.getElementById('cloudLease').textContent=owned?'已取得控制权':(s.error==='另一页面正在控制电台'?'等待原页面释放控制权 · 自动重试':s.error);document.getElementById('cloudAcquire').hidden=owned;if(owned&&refresh){const read=await nativeFetch('/api/control',{method:'POST',headers:headers({'Content-Type':'application/json'}),body:JSON.stringify({action:'refresh'})});if(!read.ok)document.getElementById('cloudLease').textContent='已取得控制权 · 读取失败，请重试';}}catch(e){owned=false;}finally{acquiring=false;}}
 window.fetch=async(input,options={})=>{await initialized;if(!paired)return new Response(JSON.stringify({error:'请先使用设备密钥配对'}),{status:401,headers:{'Content-Type':'application/json'}});if((options.method||'GET').toUpperCase()==='POST'&&!owned)return new Response(JSON.stringify({error:'请先获取控制权'}),{status:409,headers:{'Content-Type':'application/json'}});const r=await nativeFetch(input,{...options,headers:headers(options.headers)});if(r.status===401)invalid();return r;};
 document.getElementById('cloudAcquire').addEventListener('click',()=>acquire(true));
 setInterval(()=>{if(paired&&!document.hidden)void acquire(!owned);},1000);
 document.getElementById('cloudLogout').addEventListener('click',async()=>{owned=false;await nativeFetch('/cloud/logout',{method:'POST',headers:headers({'Content-Type':'application/json'}),body:'{}'});location.reload();});
 window.addEventListener('pagehide',()=>{if(owned)void nativeFetch('/api/release',{method:'POST',headers:headers({'Content-Type':'application/json'}),body:'{}',keepalive:true});});
 document.querySelectorAll('.connection-fields input,.connection-fields select').forEach(e=>{e.disabled=true;});
 const card=document.querySelector('.connection-card');if(card){card.querySelector('summary').textContent='当前连接信息（云端只读）';card.querySelector('.hint').textContent='云端通过 NRL 主站连接盒子，路由由网关管理。本地直连需运行电脑上的本地网关，不能在此切换。';}
 const save=document.getElementById('saveConnection');if(save){save.disabled=false;save.textContent='前往设备配对';save.addEventListener('click',e=>{e.stopImmediatePropagation();form.hidden=false;form.scrollIntoView({behavior:'smooth',block:'center'});form.elements.callsign.focus();});}
 const fields=document.querySelector('.connection-fields');if(fields){fields.style.display='none';initialized.then(()=>{fields.style.display=paired?'':'none';if(paired&&save){save.disabled=true;save.textContent='当前设备路由由网关管理';}});}
})();
