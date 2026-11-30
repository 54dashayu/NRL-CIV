#pragma once
#include <cstddef>
#include <cstdint>
using esp_err_t=int;
using nvs_handle_t=int;
#define ESP_OK 0
#define NVS_READWRITE 1
#define NVS_READONLY 0
extern int nvs_writes;
extern int test_nvs_open(int,nvs_handle_t*);
extern int test_nvs_read(void*,size_t*);
inline int nvs_open(const char*,int mode,nvs_handle_t* h){return test_nvs_open(mode,h);}
inline int nvs_get_blob(int,const char*,void* p,size_t* size){return test_nvs_read(p,size);}
inline int nvs_set_blob(int,const char*,const void*,size_t){++nvs_writes;return 0;}
inline int nvs_commit(int){return 0;}
inline void nvs_close(int){}
