#include "app/driver/board_pins.h"
#include "app/driver/serial_port_config.h"
#include "app/driver/sci_serial.h"
#include "app/driver/external_radio.h"
#include "app/driver/vox.h"
#include <cassert>
#include <cstring>
#include <cstdio>
#include <cstdlib>
int uart_calls=0,nvs_writes=0,soft_ptt_calls=0;
static ExternalRadioConfig external{};
const ExternalRadioConfig* EXTERNAL_RADIO_GetConfig(){return &external;}
extern "C" void GPS_SERIAL_Stop(){}
extern "C" bool GPS_SERIAL_Init(){return true;}
extern "C" bool GPS_SERIAL_ReloadPins(){return true;}
extern "C" bool AUDIO_LocalLoopbackActive(){return false;}
extern "C" void STATUS_IO_SetSoftPtt(bool){++soft_ptt_calls;}
int test_nvs_open(int mode,int* h){*h=1;return mode==0 && !std::getenv("STALE_NVS") ? -1:0;}
int test_nvs_read(void* p,size_t* n){
 // Real persisted v2 record: enabled UART1 on confirmed pins; still blocked.
 unsigned char blob[19]={0x31,0x4f,0x49,0x53,2,NRL_BOARD,1,0,44,43,255,255,0x80,0x25,0,0,8,'N',1};
 if(std::getenv("STALE_DISABLED")){blob[6]=0;blob[8]=255;blob[9]=255;}
 assert(*n==sizeof(blob));std::memcpy(p,blob,sizeof(blob));return 0;
}
int main(){
#if NRL_BOARD == NRL_BOARD_NRL2730_RC
 static_assert(NRL_HAS_SCI_SERIAL==1,"SCI implementation must be compiled");
 static_assert(NRL_CIV_PINS_CONFIRMED==1,"Schematic confirms GPIO mapping");
 static_assert(NRL_PIN_SCI_RX==44 && NRL_PIN_SCI_TX==43,"Confirmed board mapping");
 static_assert(NRL_CIV_CABLE_CONFIRMED==0 && !NRL_CIV_TRANSPORT_READY,"Cable remains unconfirmed");
#else
 static_assert(NRL_HAS_SCI_SERIAL==0,"2900W must remain unchanged");
#endif
 SerialPortConfig cfg{};SERIAL_PORT_CONFIG_Get(&cfg);
#if NRL_BOARD == NRL_BOARD_NRL2730_RC
 assert(!cfg.uart1_enabled && !cfg.uart2_enabled);
 assert(cfg.uart1_rx_pin==44 && cfg.uart1_tx_pin==43);
 assert(SERIAL_PORT_CONFIG_Validate(&cfg));
 auto wrong=cfg;wrong.uart1_rx_pin=43;wrong.uart1_tx_pin=44;
 assert(!SERIAL_PORT_CONFIG_Set(&wrong,true));
 wrong=cfg;wrong.uart1_rx_pin=-1;wrong.uart1_tx_pin=-1;
 assert(!SERIAL_PORT_CONFIG_Set(&wrong,true));
 for(int pin=0;pin<49;++pin) assert(SERIAL_PORT_CONFIG_IsAllowedPin(pin)==(pin==43 || pin==44));
 cfg.uart1_enabled=true;cfg.uart1_rx_pin=44;cfg.uart1_tx_pin=43;
 assert(!SERIAL_PORT_CONFIG_Validate(&cfg));assert(!SERIAL_PORT_CONFIG_Set(&cfg,true));
 cfg.uart1_enabled=false;cfg.uart2_enabled=true;cfg.uart2_rx_pin=44;cfg.uart2_tx_pin=43;
 assert(!SERIAL_PORT_CONFIG_Set(&cfg,true));
 assert(std::strcmp(SCI_SERIAL_BlockReason(),"cable_unconfirmed")==0);
 assert(!SCI_SERIAL_Init());assert(!SCI_SERIAL_ApplyConfig(9600,8,'N',1));
 assert(!SCI_SERIAL_ReloadPins());
#else
 assert(!cfg.uart1_enabled && cfg.uart1_rx_pin==-1);
 assert(SERIAL_PORT_CONFIG_IsAllowedPin(43));assert(SCI_SERIAL_Init());
#endif
 unsigned char data[]={0xfe,0xfe,0x90,0xe0,3,0xfd};
 assert(SCI_SERIAL_Available()==0);assert(SCI_SERIAL_Read(data,sizeof(data))==0);
 assert(SCI_SERIAL_Write(data,sizeof(data))==0);assert(uart_calls==0);assert(nvs_writes==0);
 int16_t frame[160];for(auto &v:frame)v=5000;
 VOX_Configure(false,-40,-48,30,600);for(int i=0;i<5;++i)VOX_ProcessFrame(frame,160);
 assert(!VOX_IsActive());assert(soft_ptt_calls==0);
 VOX_Configure(true,-40,-48,30,600);for(int i=0;i<5;++i)VOX_ProcessFrame(frame,160);
 assert(VOX_IsActive());assert(soft_ptt_calls==0);
 std::memset(frame,0,sizeof(frame));for(int i=0;i<60;++i)VOX_ProcessFrame(frame,160);
 assert(!VOX_IsActive());assert(soft_ptt_calls==0);
 std::puts("PASS board defaults, serial lock, no UART/NVS writes, VOX never keys PTT");
}
