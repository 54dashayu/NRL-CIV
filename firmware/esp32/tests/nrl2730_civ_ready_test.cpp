#include "app/driver/board_pins.h"
#include "app/driver/serial_port_config.h"
#include "app/driver/sci_serial.h"
#include "app/driver/external_radio.h"
#include <driver/uart.h>
#include <cassert>
#include "lib/nrl_capture_policy.h"
#include <cstdio>
int uart_calls=0,nvs_writes=0;
static ExternalRadioConfig radio{};
const ExternalRadioConfig* EXTERNAL_RADIO_GetConfig(){return &radio;}
extern "C" void GPS_SERIAL_Stop(){}
extern "C" bool GPS_SERIAL_Init(){return true;}
extern "C" bool GPS_SERIAL_ReloadPins(){return true;}
int test_nvs_open(int,int*){return -1;}
int test_nvs_read(void*,size_t*){return -1;}
int main(){
 static_assert(NRL_CIV_RX_MONITOR==1,"Receive-only capture profile");
 assert(NrlCaptureGateAllowed(true,false,false)); // monitor with SQL/VOX off
 assert(!NrlCaptureGateAllowed(true,true,false)); // never feed own TX back
 assert(!NrlCaptureGateAllowed(true,true,true));
 assert(!NrlCaptureGateAllowed(false,false,false)); // other boards unchanged
 assert(NrlCaptureGateAllowed(false,false,true));

 static_assert(NRL_CIV_TRANSPORT_READY,"User confirmed cable");
 radio.sci.baud=9600;radio.sci.data_bits=8;radio.sci.parity='N';radio.sci.stop_bits=1;
 SerialPortConfig cfg{};SERIAL_PORT_CONFIG_Get(&cfg);
 assert(!cfg.uart1_enabled && !cfg.uart2_enabled);
 assert(cfg.uart1_rx_pin==44 && cfg.uart1_tx_pin==43);
 assert(SCI_SERIAL_Init());assert(uart_calls==0);
 cfg.uart1_enabled=true;auto invalid=cfg;invalid.uart1_rx_pin=43;invalid.uart1_tx_pin=44;
 assert(!SERIAL_PORT_CONFIG_Set(&invalid,false));
 invalid=cfg;invalid.uart2_enabled=true;assert(!SERIAL_PORT_CONFIG_Set(&invalid,false));
 assert(SERIAL_PORT_CONFIG_Set(&cfg,false));assert(SCI_SERIAL_ReloadPins());
 assert(test_uart_tx==43 && test_uart_rx==44 && test_uart_baud==9600);
 assert(SCI_SERIAL_BlockReason()==nullptr);
 unsigned char request[]={0xfe,0xfe,0x90,0xe0,0x03,0xfd};
 assert(SCI_SERIAL_Write(request,sizeof(request))==sizeof(request));
 assert(SCI_SERIAL_ApplyConfig(19200,8,'N',1));assert(test_uart_baud==19200);
 cfg.uart1_enabled=false;assert(SERIAL_PORT_CONFIG_Set(&cfg,false));assert(SCI_SERIAL_ReloadPins());
 int before=uart_calls;assert(SCI_SERIAL_Write(request,sizeof(request))==0);assert(uart_calls==before);
 assert(nvs_writes==0);puts("PASS confirmed-cable defaults off, explicit enable UART1 TX43/RX44, baud and disable");
}
