#include "ncv_session.h"
#ifdef NCV_HOST
#include <openssl/evp.h>
#include <openssl/hmac.h>
#include <openssl/rand.h>
#else
#include <esp_random.h>
#include <psa/crypto.h>
#endif
namespace ncv {
void random_bytes(uint8_t* p,size_t n){
#ifdef NCV_HOST
 if(RAND_bytes(p,n)!=1) __builtin_trap();
#else
 esp_fill_random(p,n);
#endif
}
bool mac(const uint8_t key[32],const uint8_t* p,size_t n,uint8_t out[32]){
#ifdef NCV_HOST
 unsigned len=0;return HMAC(EVP_sha256(),key,32,p,n,out,&len)!=nullptr&&len==32;
#else
 if(psa_crypto_init()!=PSA_SUCCESS)return false;
 psa_key_attributes_t a=PSA_KEY_ATTRIBUTES_INIT;psa_set_key_type(&a,PSA_KEY_TYPE_HMAC);psa_set_key_bits(&a,256);psa_set_key_usage_flags(&a,PSA_KEY_USAGE_SIGN_MESSAGE);psa_set_key_algorithm(&a,PSA_ALG_HMAC(PSA_ALG_SHA_256));
 psa_key_id_t id=0;psa_status_t r=psa_import_key(&a,key,32,&id);size_t count=0;
 if(r==PSA_SUCCESS)r=psa_mac_compute(id,PSA_ALG_HMAC(PSA_ALG_SHA_256),p,n,out,32,&count);
 psa_destroy_key(id);psa_reset_key_attributes(&a);return r==PSA_SUCCESS&&count==32;
#endif
}
bool crypt(bool enc,const uint8_t key[32],const uint8_t nonce[12],const uint8_t* aad,size_t an,const uint8_t* in,size_t n,uint8_t* out,uint8_t tag[16]){
#ifdef NCV_HOST
 auto* c=EVP_CIPHER_CTX_new();if(!c)return false;int len=0,end=0;bool ok=false;
 if(enc){ok=EVP_EncryptInit_ex(c,EVP_aes_256_gcm(),nullptr,key,nonce)==1&&EVP_EncryptUpdate(c,nullptr,&len,aad,an)==1&&EVP_EncryptUpdate(c,out,&len,in,n)==1&&EVP_EncryptFinal_ex(c,out+len,&end)==1&&EVP_CIPHER_CTX_ctrl(c,EVP_CTRL_GCM_GET_TAG,16,tag)==1;}
 else {ok=EVP_DecryptInit_ex(c,EVP_aes_256_gcm(),nullptr,key,nonce)==1&&EVP_DecryptUpdate(c,nullptr,&len,aad,an)==1&&EVP_DecryptUpdate(c,out,&len,in,n)==1&&EVP_CIPHER_CTX_ctrl(c,EVP_CTRL_GCM_SET_TAG,16,tag)==1&&EVP_DecryptFinal_ex(c,out+len,&end)==1;}
 EVP_CIPHER_CTX_free(c);return ok;
#else
 if(n>512||psa_crypto_init()!=PSA_SUCCESS)return false;
 psa_key_attributes_t a=PSA_KEY_ATTRIBUTES_INIT;psa_set_key_type(&a,PSA_KEY_TYPE_AES);psa_set_key_bits(&a,256);psa_set_key_usage_flags(&a,PSA_KEY_USAGE_ENCRYPT|PSA_KEY_USAGE_DECRYPT);psa_set_key_algorithm(&a,PSA_ALG_GCM);
 psa_key_id_t id=0;psa_status_t r=psa_import_key(&a,key,32,&id);uint8_t buffer[528];size_t count=0;
 if(r==PSA_SUCCESS){
  if(enc){r=psa_aead_encrypt(id,PSA_ALG_GCM,nonce,12,aad,an,in,n,buffer,sizeof(buffer),&count);if(r==PSA_SUCCESS&&count==n+16){memcpy(out,buffer,n);memcpy(tag,buffer+n,16);}}
  else {memcpy(buffer,in,n);memcpy(buffer+n,tag,16);r=psa_aead_decrypt(id,PSA_ALG_GCM,nonce,12,aad,an,buffer,n+16,out,n,&count);}
 }
 psa_destroy_key(id);psa_reset_key_attributes(&a);return r==PSA_SUCCESS&&count==(enc?n+16:n);
#endif
}
}
