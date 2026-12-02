#pragma once
#include <cstdint>
#include <cstddef>
namespace ncv {
// Caller accepts replies/heartbeats only from the configured upstream endpoint.
struct RoomState {
 bool manual=false, joined=false, seen=false, sent=false;
 uint32_t room=1, last=0, lastSend=0;
 void reset(){joined=seen=sent=false;last=lastSend=0;}
 void configure(bool m,uint32_t r){if(m!=manual||r!=room){reset();manual=m;room=r;}}
 void heartbeat(uint32_t now){last=now;seen=true;}
 bool request(uint32_t now,uint8_t out[5]){
  if(!manual)return false;
  if(!seen||uint32_t(now-last)>10000){joined=false;seen=false;sent=false;return false;}
  if(joined||(sent&&uint32_t(now-lastSend)<3000))return false;
  out[0]=1;out[1]=room>>24;out[2]=room>>16;out[3]=room>>8;out[4]=room;
  lastSend=now;sent=true;return true;
 }
 void reply(const uint8_t* p,size_t n){
  if(!manual||!sent||n<=5||p[0]!=1)return;
  uint32_t id=(uint32_t(p[1])<<24)|(uint32_t(p[2])<<16)|(uint32_t(p[3])<<8)|p[4];
  if(id!=room)return;
  joined=true;
  for(size_t i=5;i+5<=n;++i){
   const char* e="error";bool match=true;
   for(size_t j=0;j<5;++j)if((p[i+j]|32)!=e[j])match=false;
   if(match){joined=false;break;}
  }
 }
};
}
