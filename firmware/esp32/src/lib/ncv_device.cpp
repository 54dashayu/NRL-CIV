#include "ncv_device.h"
#include "ncv_session.h"
#include "../app/driver/board_pins.h"
#include "../app/driver/external_radio.h"
#include <esp_mac.h>
#include <esp_timer.h>
#include <nvs.h>
#include <mutex>
#include <atomic>
#include <cstdio>
namespace {
std::mutex mutex;
ncv::Session session;
bool attempted=false;
std::atomic<bool> stop{false}, roomManual{false}, roomJoined{false};
std::atomic<uint32_t> roomId{1};
std::atomic<uint8_t> roomForwarding{0};
uint32_t now(){return esp_timer_get_time()/1000;}
void initKey(const uint8_t* k){uint8_t id[7]{},mac[6]{};const auto* c=EXTERNAL_RADIO_GetConfig();memcpy(id,c->callsign,strnlen(c->callsign,6));id[6]=c->callsign_ssid;esp_read_mac(mac,ESP_MAC_WIFI_STA);session.init(k,id,mac);}
int nibble(char c){if(c>='0'&&c<='9')return c-'0';if(c>='a'&&c<='f')return c-'a'+10;if(c>='A'&&c<='F')return c-'A'+10;return -1;}
}
bool NCV_Enabled(){return NRL_BOARD==NRL_BOARD_NRL2730_RC;}
void NCV_Init(){
 if(!NCV_Enabled())return;
 std::lock_guard<std::mutex> l(mutex);if(attempted)return;attempted=true;
 nvs_handle_t h;if(nvs_open("ncv_auth",NVS_READWRITE,&h)!=ESP_OK)return;
 uint8_t voice=0;nvs_get_u8(h,"room_voice",&voice);roomForwarding=voice<=3?voice:0;
 uint8_t manual=0;uint32_t room=1;
 nvs_get_u8(h,"room_manual",&manual);nvs_get_u32(h,"room_id",&room);roomManual=manual==1;roomId=room;
 uint8_t k[32];size_t n=32;esp_err_t e=nvs_get_blob(h,"key",k,&n);
 if(e==ESP_ERR_NVS_NOT_FOUND){ncv::random_bytes(k,32);e=nvs_set_blob(h,"key",k,32);if(e==ESP_OK)e=nvs_commit(h);n=32;}
 if(e==ESP_OK&&n==32)initKey(k);
 memset(k,0,32);nvs_close(h);
}
bool NCV_Ready(){std::lock_guard<std::mutex> l(mutex);return session.ready;}
bool NCV_Tick(){std::lock_guard<std::mutex> l(mutex);bool ended=session.tick(now());const auto* c=EXTERNAL_RADIO_GetConfig();uint8_t id[7]{};memcpy(id,c->callsign,strnlen(c->callsign,6));id[6]=c->callsign_ssid;if(session.initialized&&memcmp(id,session.id,7)){session.clear();memcpy(session.id,id,7);ended=true;}return stop.exchange(false)||ended;}
size_t NCV_Receive(const uint8_t* peer,const uint8_t* p,size_t n,uint8_t* out,size_t cap,uint8_t& kind){std::lock_guard<std::mutex> l(mutex);bool was=session.ready;size_t count=session.receive(peer,p,n,now(),out,cap,kind);if(was&&!session.ready)stop=true;return count;}
size_t NCV_Wrap(uint8_t kind,const uint8_t* p,size_t n,uint8_t* out,size_t cap){std::lock_guard<std::mutex> l(mutex);bool was=session.ready;size_t count=session.wrap(kind,p,n,now(),out,cap);if(was&&!session.ready)stop=true;return count;}
bool NCV_Key(char out[65]){NCV_Init();std::lock_guard<std::mutex> l(mutex);if(!session.initialized)return false;for(int i=0;i<32;i++)snprintf(out+i*2,3,"%02x",session.key[i]);return true;}
bool NCV_SetKey(const char* hex){
 if(strlen(hex)!=64)return false;
 uint8_t k[32];for(int i=0;i<32;i++){int a=nibble(hex[2*i]),b=nibble(hex[2*i+1]);if(a<0||b<0)return false;k[i]=(a<<4)|b;}
 std::lock_guard<std::mutex> l(mutex);nvs_handle_t h;if(nvs_open("ncv_auth",NVS_READWRITE,&h)!=ESP_OK)return false;esp_err_t e=nvs_set_blob(h,"key",k,32);if(e==ESP_OK)e=nvs_commit(h);nvs_close(h);
 if(e==ESP_OK){initKey(k);stop=true;}memset(k,0,32);return e==ESP_OK;
}

void NCV_DeviceId(char out[18]){uint8_t mac[6]{};esp_read_mac(mac,ESP_MAC_WIFI_STA);snprintf(out,18,"%02x:%02x:%02x:%02x:%02x:%02x",mac[0],mac[1],mac[2],mac[3],mac[4],mac[5]);}

bool NCV_RoomManual(){return roomManual.load();}
uint32_t NCV_RoomId(){return roomId.load();}
bool NCV_RoomJoined(){return roomJoined.load();}
void NCV_SetRoomJoined(bool joined){roomJoined=joined;}
bool NCV_SetRoom(bool manual,uint32_t room){
 NCV_Init();std::lock_guard<std::mutex> l(mutex);
 nvs_handle_t h;if(nvs_open("ncv_auth",NVS_READWRITE,&h)!=ESP_OK)return false;
 esp_err_t e=nvs_set_u8(h,"room_manual",manual?1:0);
 if(e==ESP_OK)e=nvs_set_u32(h,"room_id",room);
 if(e==ESP_OK)e=nvs_commit(h);
 nvs_close(h);
 if(e!=ESP_OK)return false;
 roomManual=manual;roomId=room;roomJoined=false;session.clear();stop=true;return true;
}

bool NCV_IsPeer(const uint8_t sender[7]){std::lock_guard<std::mutex> l(mutex);return session.ready&&!memcmp(sender,session.peer,7);}

uint8_t NCV_RoomForwarding(){return roomForwarding.load();}
bool NCV_SetRoomForwarding(uint8_t mode){
 if(mode>3)return false;
 std::lock_guard<std::mutex> l(mutex);
 if(roomForwarding.load()==mode)return true;
 nvs_handle_t h;if(nvs_open("ncv_auth",NVS_READWRITE,&h)!=ESP_OK)return false;
 esp_err_t e=nvs_set_u8(h,"room_voice",mode);
 if(e==ESP_OK)e=nvs_commit(h);
 nvs_close(h);
 if(e!=ESP_OK)return false;
 roomForwarding=mode;return true;
}
