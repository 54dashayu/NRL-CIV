// Exercises the existing generic SCI path with mock UART, never the RC GPIOs.
#include "app/driver/sci_serial.h"
#include "app/driver/serial_port_config.h"
#include "app/driver/external_radio.h"
#include <algorithm>
#include <cassert>
#include <cstring>
#include <cstdio>
#include <vector>
int uart_calls=0;
static std::vector<unsigned char> rx,tx;
static ExternalRadioConfig config{};
const ExternalRadioConfig* EXTERNAL_RADIO_GetConfig(){return &config;}
extern "C" void SERIAL_PORT_CONFIG_Get(SerialPortConfig* p){
 *p={};p->uart1_enabled=true;p->uart1_rx_pin=1;p->uart1_tx_pin=2;
}
int uart_get_buffered_data_len(int,size_t* n){*n=rx.size();return 0;}
int uart_read_bytes(int,void* p,size_t n,int){
 n=std::min(n,rx.size());std::memcpy(p,rx.data(),n);rx.erase(rx.begin(),rx.begin()+n);return n;
}
int uart_write_bytes(int,const char* p,size_t n){tx.insert(tx.end(),p,p+n);return n;}
int main(){
 config.sci.baud=19200;config.sci.data_bits=8;config.sci.parity='N';config.sci.stop_bits=1;
 assert(SCI_SERIAL_Init());
 // Address values are byte-preservation fixtures, not model compatibility claims.
 for(unsigned char addr: {0x90,0x94,0x7f}){
  std::vector<unsigned char> frame={0xfe,0xfe,addr,0xe0,0x03,0xfd};tx.clear();
  assert(SCI_SERIAL_Write(frame.data(),frame.size())==frame.size());assert(tx==frame);
  // Echo, response and NG concatenated, read in fragments without interpretation.
  rx=frame;rx.insert(rx.end(),{0xfe,0xfe,0xe0,addr,0x03,0x00,0x00,0x50,0x14,0x00,0xfd,0xfe,0xfe,0xe0,addr,0xfa,0xfd});
  auto expected=rx;std::vector<unsigned char> actual;
  while(SCI_SERIAL_Available()){unsigned char part[3];auto n=SCI_SERIAL_Read(part,sizeof(part));actual.insert(actual.end(),part,part+n);}
  assert(actual==expected);
 }
 SCI_SERIAL_Stop();
 std::puts("PASS generic SCI preserves arbitrary addresses, echo, responses and fragmented reads");
}
