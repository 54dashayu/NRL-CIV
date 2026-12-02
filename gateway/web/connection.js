'use strict';
(()=>{
 const ids=['connection_mode','server_host','server_port','room_mode','private_room','callsign','device_ssid','controller_ssid','device_ip'];
 const node=id=>document.getElementById('conn_'+id);
 const feedback=document.getElementById('connectionFeedback');
 const roomMode=()=>{node('private_room').disabled=node('room_mode').value!=='manual';};
 node('room_mode').addEventListener('change',roomMode);
 async function read(){try{const r=await fetch('/api/connection');if(!r.ok){const detail=await r.json().catch(()=>({}));throw Error(detail.error||(r.status===401?'请先使用设备密钥配对':'连接设置读取失败，请稍后重试'));}const c=await r.json();for(const id of ids)node(id).value=c[id];roomMode();}catch(e){feedback.textContent=e.message;document.getElementById('connectionState').textContent=window.nrlDevicePaired?.()===false?'未配对 · 请先在页面顶部输入设备密钥':'连接状态暂不可用';}}
 document.getElementById('saveConnection').addEventListener('click',async()=>{
  const button=document.getElementById('saveConnection');
  if(busy||['sending','waiting_audio','stopping'].includes(status.tx?.phase)){feedback.textContent='请先结束当前操作或发射，再切换连接。';return;}
  const data={};for(const id of ids){if(!node(id).checkValidity()){node(id).reportValidity();return;}data[id]=['server_port','private_room','device_ssid','controller_ssid'].includes(id)?Number(node(id).value):node(id).value.trim();}
  if(window.pauseRadioPolling?.()){feedback.textContent='请先关闭网页麦克风（含 VOX），再切换连接。';return;}
  button.disabled=true;feedback.textContent='正在保存连接设置…';
  try{const r=await fetch('/api/connection',{method:'POST',headers:{'Content-Type':'application/json','X-NRL-Panel':'1'},body:JSON.stringify(data)});const c=await r.json();if(!r.ok)throw Error(c.error);if(c.requires_pairing){window.nrlRoutingChanged?.(data);return;}initialBandsRead=false;initialReadAttempted=false;formBand=null;presetLoaded=false;document.getElementById('presetVfoConfirmed').checked=false;feedback.textContent=data.connection_mode==='remote'?'已保存，正在连接主站并验证目标电台…':'已切回本地直连，等待盒子心跳。';log('连接模式已更新：'+data.connection_mode+' · '+data.callsign+'-'+data.device_ssid);}
  catch(e){feedback.textContent=e.message;}finally{button.disabled=false;}
 });
 window.paintConnection=c=>{
  if(!c)return;
  window.paintRoomForwarding?.(c);
  const follow=c.room_mode==='follow';
  const room=follow?'房间跟随主站（编号由主站管理）':`房间 ${c.private_room} ${c.room_joined?'申请已确认':'等待确认'}`;
  document.getElementById('connectionState').textContent=c.connection_mode==='remote'?`主站 ${c.server_online?'在线':'未连接'} · ${room} · 设备握手 ${c.device_paired?'已完成':'未完成'} · CI-V ${c.target_online?'已应答':'等待应答'}`:'本地直连 · '+(c.target_online?'设备在线':'等待盒子连接');
  if(c.connection_mode!=='remote')return;
  if(c.target_online)feedback.textContent=c.room_voice?'连接成功 · 盒子支持同房间转发，可在上方选择方向。':'连接成功 · 已收到目标电台 CI-V 应答；房间通话需新版盒子固件。';
  else if(c.verification_timeout){
   feedback.textContent=!c.server_online?'主站连接超时，请检查域名、端口及网络。':!follow&&!c.room_joined?'主站在线，但房间申请未确认或被拒绝，请检查编号和权限。':'主站在线，设备尚未连通。请在 NRLPTT 网站确认盒子与控制端位于同一房间，并确认该房间允许远控透传；加入房间不代表握手成功。';
  }else feedback.textContent='正在验证设备连接 · '+c.verification_seconds+' 秒';
 };

 read();
})();
