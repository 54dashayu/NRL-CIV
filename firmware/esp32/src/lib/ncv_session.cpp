#include "ncv_session.h"
namespace ncv {
static bool equal(const uint8_t* a,const uint8_t* b,size_t n){uint8_t d=0;for(size_t i=0;i<n;i++)d|=a[i]^b[i];return d==0;}
static void header(uint8_t* p,uint8_t op,const uint8_t target[7]){memcpy(p,"NCV1",4);p[4]=op;memcpy(p+5,target,7);}
void Session::clear(){ready=pending=false;rxseq=txseq=0;memset(rxkey,0,32);memset(txkey,0,32);}
void Session::init(const uint8_t k[32],const uint8_t identity[7],const uint8_t macid[6]){clear();memcpy(key,k,32);memcpy(id,identity,7);memcpy(device,macid,6);initialized=true;}
bool Session::tick(uint32_t now){if(pending&&uint32_t(now-challenge_at)>5000)pending=false;if(ready&&uint32_t(now-last)>5000){clear();return true;}return false;}
size_t Session::transcript(uint8_t* p)const{memcpy(p,id,7);memcpy(p+7,peer,7);memcpy(p+14,cn,16);memcpy(p+30,sn,16);memcpy(p+46,device,6);return 52;}
bool Session::derive(const char* label,uint8_t out[32])const{uint8_t b[80]{};size_t n=strlen(label);memcpy(b,label,n);transcript(b+n);return mac(key,b,n+52,out);}
size_t Session::receive(const uint8_t sender[7],const uint8_t* p,size_t n,uint32_t now,uint8_t* out,size_t cap,uint8_t& kind){
 kind=0;tick(now);
 if(!initialized||n<12||memcmp(p,"NCV1",4)||!equal(p+5,id,7)||!equal(sender,id,6)||sender[6]<100||sender[6]>199)return 0;
 if(p[4]==1){
  if(n!=28||ready||cap<66)return 0;
  if(pending){if(!equal(peer,sender,7)||!equal(cn,p+12,16))return 0;}
  else {memcpy(peer,sender,7);memcpy(cn,p+12,16);random_bytes(sn,16);challenge_at=now;pending=true;}
  header(out,2,peer);memcpy(out+12,sn,16);memcpy(out+28,device,6);if(!derive("challenge",out+34))return 0;return 66;
 }
 if(p[4]==3){
  if(n!=76||!pending||ready||cap<44||!equal(peer,sender,7)||!equal(cn,p+12,16)||!equal(sn,p+28,16))return 0;
  uint8_t proof[32];if(!derive("client",proof)||!equal(proof,p+44,32))return 0;
  if(!derive("c2d",rxkey)||!derive("d2c",txkey)){clear();return 0;}
  header(out,4,peer);uint8_t b[57];memcpy(b,"ready",5);transcript(b+5);if(!mac(txkey,b,57,out+12)){clear();return 0;}
  ready=true;pending=false;last=now;rxseq=txseq=0;return 44;
 }
 if(p[4]!=5||!ready||!equal(peer,sender,7)||n<Overhead||n>MaxPayload+Overhead||cap<n-Overhead)return 0;
 uint64_t seq=0;for(int i=0;i<8;i++)seq=(seq<<8)|p[12+i];if(!seq||seq<=rxseq)return 0;
 uint8_t nonce[12]={'N','C','V','1'},tag[16];memcpy(nonce+4,p+12,8);memcpy(tag,p+n-16,16);
 if(!crypt(false,rxkey,nonce,p,21,p+21,n-Overhead,out,tag))return 0;
 if(p[20]!=1&&p[20]!=12&&p[20]!=2&&p[20]!=0)return 0;
 rxseq=seq;last=now;kind=p[20];if(kind==0){clear();kind=255;}return n-Overhead;
}
size_t Session::wrap(uint8_t kind,const uint8_t* in,size_t n,uint32_t now,uint8_t* out,size_t cap){
 tick(now);if(!ready||n>MaxPayload||cap<n+Overhead||txseq==UINT64_MAX)return 0;
 header(out,5,peer);uint64_t seq=++txseq;for(int i=7;i>=0;i--){out[12+i]=seq&255;seq>>=8;}out[20]=kind;
 uint8_t nonce[12]={'N','C','V','1'};memcpy(nonce+4,out+12,8);
 if(!crypt(true,txkey,nonce,out,21,in,n,out+21,out+21+n))return 0;
 return n+Overhead;
}
}
