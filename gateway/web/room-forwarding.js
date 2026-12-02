'use strict';
(()=>{
 const select=document.getElementById('roomForwarding');
 const button=document.getElementById('applyRoomForwarding');
 const feedback=document.getElementById('roomForwardingState');
 const labels=['关闭','房间 → 2730','2730 → 房间','双向转发'];
 let dirty=false,pending=false,available=false;
 select.addEventListener('change',()=>{dirty=true;});
 window.paintRoomForwarding=c=>{
  available=Boolean(c.room_voice&&c.device_paired);
  select.disabled=button.disabled=pending||!available;
  if(pending)return;
  if(!available){feedback.textContent='需配对新版盒子固件后设置';return;}
  const mode=Number(c.room_forwarding);
  if(!Number.isInteger(mode)||mode<0||mode>3){feedback.textContent='等待盒子确认转发状态';return;}
  if(!dirty)select.value=String(mode);
  feedback.textContent='盒子已确认：'+labels[mode]+(dirty?' · 选择尚未应用':'');
 };
 button.addEventListener('click',async()=>{
  if(pending||!available)return;
  const mode=Number(select.value);
  pending=true;select.disabled=button.disabled=true;feedback.textContent='等待盒子确认…';
  try{
   const r=await fetch('/api/room-forwarding',{method:'POST',headers:{'Content-Type':'application/json','X-NRL-Panel':'1'},body:JSON.stringify({mode})});
   const c=await r.json();if(!r.ok)throw Error(c.error||'设置失败');
   pending=false;dirty=false;window.paintRoomForwarding(c);
  }catch(e){pending=false;select.disabled=button.disabled=!available;feedback.textContent=e.message;}
 });
})();
