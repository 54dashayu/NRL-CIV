#pragma once
#include <cstddef>
#include <cstdint>
using uart_port_t=int;
struct uart_config_t {int baud_rate,flow_ctrl,source_clk,data_bits,parity,stop_bits;};
enum {UART_NUM_1=1,UART_HW_FLOWCTRL_DISABLE=0,UART_SCLK_DEFAULT=0,UART_DATA_5_BITS=5,UART_DATA_6_BITS=6,UART_DATA_7_BITS=7,UART_DATA_8_BITS=8,UART_PARITY_DISABLE=0,UART_PARITY_EVEN=2,UART_PARITY_ODD=1,UART_STOP_BITS_1=1,UART_STOP_BITS_2=2,UART_PIN_NO_CHANGE=-1};
extern int uart_calls;
inline int test_uart_tx=-1,test_uart_rx=-1,test_uart_baud=0;
inline int uart_driver_delete(int){++uart_calls;return 0;}
inline int uart_driver_install(int,size_t,int,int,void*,int){++uart_calls;return 0;}
inline int uart_param_config(int,const uart_config_t* c){++uart_calls;test_uart_baud=c->baud_rate;return 0;}
inline int uart_set_pin(int,int tx,int rx,int,int){++uart_calls;test_uart_tx=tx;test_uart_rx=rx;return 0;}
#ifdef NRL_TEST_UART_TRANSPORT
int uart_get_buffered_data_len(int,size_t*);
int uart_read_bytes(int,void*,size_t,int);
int uart_write_bytes(int,const char*,size_t);
#else
inline int uart_get_buffered_data_len(int,size_t* n){++uart_calls;*n=0;return 0;}
inline int uart_read_bytes(int,void*,size_t,int){++uart_calls;return 0;}
inline int uart_write_bytes(int,const char*,size_t n){++uart_calls;return (int)n;}

#endif
