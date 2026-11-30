# Schematic-confirmed GPIO follow-up

User authorizes local profile update, build and offline tests only. No live box
requests, settings changes, flashing or publication. Cable continuity is pending.

Design: TX43/RX44 fixed board pins, schematic confirmation separate from cable
confirmation. Retain UART1/2 default off and a cable-pending SCI activation lock.
Keep opaque Type12 transport and original2900W behavior. No new direction GPIO.

- [x] Change host expectations first; observe failing static assertions.
- [x] Implement confirmed mapping, combined readiness lock, validation, UI/version.
- [x] Host tests: defaults, enabled/stale disabled NVS, reversed pins, no UART/NVS
      writes, VOX no soft PTT, generic byte transport, original2900W, flash refusal.
- [x] Independent read-only review: no actionable findings.
- [x] Complete full ESP32-S3 build, image validation and artifact package.
