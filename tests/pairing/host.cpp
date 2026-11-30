#include "ncv_session.h"
extern "C" {
void* create(){return new ncv::Session;}
void destroy(void* s){delete static_cast<ncv::Session*>(s);}
void init(void* s,const uint8_t* k,const uint8_t* id,const uint8_t* dev){static_cast<ncv::Session*>(s)->init(k,id,dev);}
int receive(void* s,const uint8_t* peer,const uint8_t* p,int n,uint32_t now,uint8_t* out,uint8_t* kind){return static_cast<ncv::Session*>(s)->receive(peer,p,n,now,out,1024,*kind);}
int wrap(void* s,int kind,const uint8_t* p,int n,uint32_t now,uint8_t* out){return static_cast<ncv::Session*>(s)->wrap(kind,p,n,now,out,1024);}
int ready(void* s){return static_cast<ncv::Session*>(s)->ready;}
int tick(void* s,uint32_t t){return static_cast<ncv::Session*>(s)->tick(t);}
}
