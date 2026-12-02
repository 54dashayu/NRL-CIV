#pragma once
#include <cstddef>
#include <cstdint>
bool NCV_Enabled();
void NCV_Init();
bool NCV_Ready();
bool NCV_Tick();
size_t NCV_Receive(const uint8_t*,const uint8_t*,size_t,uint8_t*,size_t,uint8_t&);
size_t NCV_Wrap(uint8_t,const uint8_t*,size_t,uint8_t*,size_t);
bool NCV_Key(char out[65]);
bool NCV_SetKey(const char* hex);

void NCV_DeviceId(char out[18]);

bool NCV_RoomManual();
uint32_t NCV_RoomId();
bool NCV_SetRoom(bool manual,uint32_t room);
bool NCV_RoomJoined();
void NCV_SetRoomJoined(bool joined);
