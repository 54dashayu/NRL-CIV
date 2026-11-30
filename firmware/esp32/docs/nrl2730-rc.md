# NRL-2730-RC local development profile

Based on NRL-ESP32 0.8.107, commit `9c45815ed01590180208135a61fdc55cce125821`.
The author confirmed that CI-V-to-serial support needs custom firmware.
User authorized a local device flash/read-only test on 2026-11-29 after confirming the straight-through cable by multimeter. Publication is not authorized. Earlier cable-pending artifacts remain historical.

## Scope and state

- `scripts/build.py nrl2730_rc build` selects the new board ID 9, ESP32-S3,
  existing 2900W codec/partition defaults and a distinct development version.
- `board_pins_nrl2730_rc.h` inherits 2900W audio and status pin definitions.
  This is a software baseline, not confirmation of the custom PCB's LED/PTT wiring.
- `NRL_HAS_SCI_SERIAL=1` retains the UART1 implementation and existing NRL Type 12
  bridge. UART1 is not automatically UART0 merely because pads are named TXD0/RXD0.
- Author SCH(2).pdf confirms module pad37 TXD0 -> R0 470 ohm -> TXD4 and
  pad36 RXD0 <- RXD4: effective board pins are TX GPIO43, RX GPIO44.
  74VHC04FT/Q11/Q12 provide the board-side CIV circuit; no direction GPIO is shown.
- `NRL_CIV_PINS_CONFIRMED=1`, `NRL_CIV_CABLE_CONFIRMED=1`; combined
  `NRL_CIV_TRANSPORT_READY=1` permits SCI only after explicit UART enable.
  Host regression overrides cable confirmation to zero to retain lock coverage.
  This separates schematic evidence from cable/physical acceptance.
- UART1/2 default off. Fixed UART1 mapping rejects reversed or old -1 pins;
  valid enabled board-9 persisted records may resume; different-board records are excluded.
  UART2 cannot claim these pins. No UART driver calls occur in locked tests.
- Version suffix is `-rc-civ-test1`. UART remains off on fresh configuration.
  Test sender is limited to CI-V 03/04; firmware remains a generic byte bridge.
- The VOX branch matches the radio-interface boards: it never calls radio soft PTT.
  VOX defaults off. This does not override an existing external-radio NVS setting on
  a physical unit; live test results are recorded separately in the current flash-test report.
- Type 12 framing remains unchanged. Disabled SCI returns no serial bytes; the
  existing short-write log remains available. No fake frequency/mode is generated.
- The build helper rejects flash/monitor/device actions for this local-only profile
  and skips its automatic OTA publication even if upload environment variables exist.
  OTA board identity is distinct (`nrl2730_rc`); no public catalog entry was created.

## Offline verification

Run `python3 scripts/test_nrl2730_rc.py` from any directory. This compiles the real
serial config, SCI and VOX implementation with host shims only at NVS/UART/audio
hardware boundaries. It verifies new defaults, stale NVS rejection, rejected pin
activation, no UART calls/writes, VOX attack/hang behavior without PTT, unchanged
2900W behavior, and build-helper refusal of flash. It opens no network or serial
connections. A separate mock-UART test exercises the existing generic SCI path
with arbitrary address fixtures, echoed queries, replies/NG and fragmented reads,
and checks byte-for-byte preservation. It does not unlock the RC board profile
or exercise the real Type 12 network-to-UART path. Gateway CI-V tests are separate loopback simulations and do not prove
radio compatibility.

## Required before hardware qualification

1. Supplied straight-through cable confirmed by user with multimeter (2026-11-29).
   The schematic identifies board-side SP_IN/CIV/GND.
   Confirm actual assembly matches the schematic before electrical acceptance.
2. Verify boot-ROM/bootloader/app console behavior on GPIO43/44 and RX echo.
   USB Serial/JTAG sdkconfig does not by itself prove absence of ROM emissions.
3. Cable confirmation does not authorize flashing or live operation. Keep UART
   disabled until separately authorized read-only hardware qualification.
4. Start with CI-V 03/04 queries at the radio's confirmed baud/address; no MAIN,
   frequency, PTT or mode writes. Validate partial frames, echo, NG and timeout.
5. Separately qualify SQL/PTT LEDs and PTT driver polarity. Do not conflate audible
   network audio with control-path or RF-transmit acceptance.

## Multi-radio architecture (user direction, 2026-11-29)

The board profile identifies wiring and peripheral resources, NOT the radio model.
SCI/Type12 transports opaque bytes without rewriting CI-V addresses, command codes,
BCD data or echo frames. It must not acquire IC-2730-only filtering or frequency
limits. The server owns radio profiles (address, baud requirements, commands,
capabilities/readback parsing) for IC-2730 and future Icom models such as IC-7300.
Electrical connectors and single-wire interface circuits must be qualified per
radio/cable even when CI-V framing is shared. No IC-7300 physical support or full
command set is claimed by this local build. Cable is confirmed; model-specific physical qualification remains mandatory.

### Future model qualification checklist

- Board profile: GPIO assignments, UART resource, electrical interface, audio codec,
  SQL/PTT polarity and connector wiring belong here; do not encode radio commands.
- Server radio profile: configurable CI-V destination/controller addresses, serial
  baud, command availability and model-specific response parsing. Advertise only
  verified controls; a dual-band UI must not imply every model has identical VFOs.
- Transaction handling: reassemble byte streams across Type 12 packets; handle
  echo, unsolicited updates, NG, timeout and reconnect. UDP transmission alone is
  not command acknowledgement; verify writes by radio readback.
- Audio remains a separate stream; CI-V transport does not itself supply voice,
  spectrum/IQ or arbitrary high-rate data. Validate audio wiring and encoding per
  device independently from successful frequency/mode queries.
- Start each model with frequency/mode read-only qualification. IC-7300 is a future
  target, not a supported/validated model in this deliverable. USB-host control is
  not introduced by this UART-based profile.

## Authorized IC-2730 read-only device test (2026-11-29)

Version 0.8.107-rc-civ-test1 was built and USB-flashed after a 16 MiB backup.
Only the active app0 region was written; partition table, NVS and other partitions
were retained. Explicit UART1 enable used TX43/RX44, 9600 8N1; UART2 and VOX remain off.
Type12 queries 03 and 04 returned real addressed radio replies plus echo:
430000000 Hz, mode 05/filter 01 (FM). No frequency/mode/MAIN/PTT writes were sent.
Web gateway restored online with general control still disabled. This validates
basic network/UART/CI-V readback, not every command, audio, or other ICOM models.
