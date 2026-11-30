'use strict';
(()=>{
 const ids=['connection_mode','server_host','server_port','private_room','callsign','device_ssid','controller_ssid','device_ip'];
 const node=id=>document.getElementById('conn_'+id);
 const feedback=document.getElementById('connectionFeedback');
 async function read(){try{const r=await fetch('/api/connection');if(!r.ok){const detail=await r.json().catch(()=>({}));throw Error(detail.error||(r.status===401?'请先使用设备密钥配对':'连接设置读取失败，请稍后重试'));}const c=await r.json();for(const id of ids)node(id).value=c[id];}catch(e){feedback.textContent=e.message;document.getElementById('connectionState').textContent=window.nrlDevicePaired?.()===false?'未配对 · 请先在页面顶部输入设备密钥':'连接状态暂不可用';}}
 document.getElementById('saveConnection').addEventListener('click',async()=>{
  const button=document.getElementById('saveConnection');
  if(busy||['sending','waiting_audio','stopping'].includes(status.tx?.phase)){feedback.textContent='请先结束当前操作或发射，再切换连接。';return;}
  const data={};for(const id of ids){if(!node(id).checkValidity()){node(id).reportValidity();return;}data[id]=['server_port','private_room','device_ssid','controller_ssid'].includes(id)?Number(node(id).value):node(id).value.trim();}
  if(window.pauseRadioPolling?.()){feedback.textContent='请先关闭网页麦克风（含 VOX），再切换连接。';return;}
  button.disabled=true;feedback.textContent='正在保存连接设置…';
  try{const r=await fetch('/api/connection',{method:'POST',headers:{'Content-Type':'application/json','X-NRL-Panel':'1'},body:JSON.stringify(data)});const c=await r.json();if(!r.ok)throw Error(c.error);initialBandsRead=false;initialReadAttempted=false;formBand=null;presetLoaded=false;document.getElementById('presetVfoConfirmed').checked=false;feedback.textContent=data.connection_mode==='remote'?'已保存，正在连接主站并验证目标电台…':'已切回本地直连，等待盒子心跳。';log('连接模式已更新：'+data.connection_mode+' · '+data.callsign+'-'+data.device_ssid);}
  catch(e){feedback.textContent=e.message;}finally{button.disabled=false;}
 });
 window.paintConnection=c=>{
  if(!c)return;
  document.getElementById('connectionState').textContent=c.connection_mode==='remote'?`主站 ${c.server_online?'在线':'未连接'} · 私人房间 ${c.room_joined?'已加入':'未确认'} · CI-V ${c.target_online?'已应答':c.verification_timeout?'验证超时':'等待应答'}`:'本地直连 · '+(c.target_online?'设备在线':'等待盒子连接');
  if(c.connection_mode!=='remote')return;
  if(c.target_online)feedback.textContent='连接成功 · 已收到目标电台 CI-V 应答。';
  else if(c.verification_timeout){
   feedback.textContent=!c.server_online?'主站连接超时，请检查域名、端口及网络。':!c.room_joined?'已连接主站，但加入私人房间未确认。':'主站和房间正常，但目标电台 CI-V 验证超时（已发送 '+c.probe_count+' 次只读查询）。请确认盒子在同一私人房间；若一致，需检查主站透传和盒子串口。';
  }else feedback.textContent='正在验证连接 · '+c.verification_seconds+' 秒';
 };

 read();
})();
