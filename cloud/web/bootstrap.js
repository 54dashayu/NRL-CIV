'use strict';
(()=>{
 const nativeFetch=window.fetch.bind(window),client=crypto.randomUUID().replaceAll('-','');let csrf='',owned=false,acquiring=false;
 const session=nativeFetch('/cloud/session').then(async r=>{if(!r.ok){location.assign('/login');throw Error('请登录');}const s=await r.json();csrf=s.csrf;document.getElementById('cloudIdentity').textContent='账号：'+s.username;return s;});
 function headers(input){const h=new Headers(input||{});h.set('X-CSRF-Token',csrf);h.set('X-NRL-Client',client);return h;}
 async function acquire(){if(acquiring)return;acquiring=true;try{await session;const r=await nativeFetch('/api/lease',{method:'POST',headers:headers({'Content-Type':'application/json'}),body:'{}'});const s=await r.json();owned=r.ok;document.getElementById('cloudLease').textContent=owned?'已取得控制权':s.error;}catch(e){owned=false;document.getElementById('cloudLease').textContent='控制连接中断';}finally{acquiring=false;}}
 window.fetch=async(input,options={})=>{await session;const path=typeof input==='string'?input:'';if((options.method||'GET').toUpperCase()==='POST'){if(!owned)return new Response(JSON.stringify({error:'请先点击顶部“获取控制权”'}),{status:409,headers:{'Content-Type':'application/json'}});options={...options,headers:headers(options.headers)};}return nativeFetch(input,options);};
 document.getElementById('cloudAcquire').addEventListener('click',acquire);
 setInterval(()=>{if(owned&&!document.hidden)void acquire();},1000);
 document.getElementById('cloudLogout').addEventListener('click',async()=>{owned=false;await session;await nativeFetch('/cloud/logout',{method:'POST',headers:headers({'Content-Type':'application/json'}),body:'{}'});owned=false;location.assign('/login');});
 window.addEventListener('pagehide',()=>{if(owned)void nativeFetch('/api/release',{method:'POST',headers:headers({'Content-Type':'application/json'}),body:'{}',keepalive:true});});
 document.querySelectorAll('.connection-fields input,.connection-fields select').forEach(e=>{e.disabled=true;});
 const save=document.getElementById('saveConnection');if(save){save.disabled=true;save.textContent='台站身份由管理员绑定';}
})();
