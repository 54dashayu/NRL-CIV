#pragma once
#include <cstdint>
#include <cstring>
namespace ncv {
inline bool roomVoiceAllowed(uint8_t kind,bool upstream,bool self,bool paired,uint8_t mode){
 return (mode&1)&&(kind==1||kind==8||kind==9)&&upstream&&!self&&!paired;
}
inline bool roomCaptureAllowed(bool radioPtt,bool squelch,uint8_t mode){return (mode&2)&&!radioPtt&&squelch;}
struct VoiceOwner {
 uint8_t source[7]{};uint32_t last=0;bool active=false,authenticated=false;
 void clear(){active=false;authenticated=false;}
 bool accept(const uint8_t sender[7],bool auth,uint32_t now){
  if(active&&uint32_t(now-last)<500&&(memcmp(source,sender,7)||authenticated!=auth))return false;
  memcpy(source,sender,7);authenticated=auth;active=true;last=now;return true;
 }
};
}
