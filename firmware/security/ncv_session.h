#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
namespace ncv {
constexpr size_t MaxPayload=512, Overhead=37;
void random_bytes(uint8_t*,size_t);
bool mac(const uint8_t key[32],const uint8_t*,size_t,uint8_t out[32]);
bool crypt(bool encrypt,const uint8_t key[32],const uint8_t nonce[12],const uint8_t* aad,size_t an,const uint8_t* in,size_t n,uint8_t* out,uint8_t tag[16]);
struct Session {
 uint8_t key[32]{},id[7]{},peer[7]{},cn[16]{},sn[16]{},device[6]{},rxkey[32]{},txkey[32]{};
 uint64_t rxseq=0,txseq=0; uint32_t challenge_at=0,last=0; bool ready=false,pending=false,initialized=false;
 void init(const uint8_t k[32],const uint8_t identity[7],const uint8_t macid[6]);
 void clear(); bool tick(uint32_t now);
 // Output is a protocol response or decrypted application payload. kind==0 means response.
 size_t receive(const uint8_t sender[7],const uint8_t* in,size_t n,uint32_t now,uint8_t* out,size_t cap,uint8_t& kind);
 size_t wrap(uint8_t kind,const uint8_t* in,size_t n,uint32_t now,uint8_t* out,size_t cap);
 private:
 size_t transcript(uint8_t* out) const;
 bool derive(const char* label,uint8_t out[32]) const;
};
}
