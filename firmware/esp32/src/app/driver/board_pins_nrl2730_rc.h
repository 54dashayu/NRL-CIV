#ifndef DRIVER_BOARD_PINS_NRL2730_RC_H
#define DRIVER_BOARD_PINS_NRL2730_RC_H
// Author SCH(2).pdf: module pad 37 TXD0 -> R0 470R -> TXD4;
// pad 36 RXD0 <- RXD4. 74VHC04FT/Q11/Q12 interface connects to CIV.
// These are GPIO43/44, not GPIO37/36. No direction GPIO is shown.
#include "board_pins_bh4tdv_2900w.h"
#undef NRL_HAS_SCI_SERIAL
#define NRL_HAS_SCI_SERIAL 1
// Dedicated receive-monitor build: independent of hardware SQL and VOX.
#define NRL_CIV_RX_MONITOR 1
#undef NRL_PIN_SCI_TX
#undef NRL_PIN_SCI_RX
#define NRL_PIN_SCI_TX 43
#define NRL_PIN_SCI_RX 44
#define NRL_CIV_PINS_CONFIRMED 1
// User confirmed straight-through cable by multimeter, 2026-11-29.
// UART remains off by default; hardware readback still needs qualification.
#ifndef NRL_CIV_CABLE_CONFIRMED
#define NRL_CIV_CABLE_CONFIRMED 1
#endif
#define NRL_CIV_TRANSPORT_READY (NRL_CIV_PINS_CONFIRMED && NRL_CIV_CABLE_CONFIRMED)
#endif
