# Device pairing implementation plan

Goal: NRL-CIV 1.0.0 authenticated public web control without account passwords.
Spec: ../specs/2026-11-30-device-pairing-design.md
Execution: inline, existing checkout; preserve unrelated work and live deployment until validated.

- [x] Implement firmware/security protocol and Python client; cross-language host tests, malformed/replay/expiry/rotation tests.
- [x] Integrate firmware NVS key and /nrl management, encrypted UDP TX/RX and fail-closed legacy filtering; ESP32 build.
- [x] Integrate gateway and portal pairing, public UI, keepalive, lease/session revocation; API tests.
- [x] Review security boundaries and fix findings; run full regressions and clean release build.
- [x] Package version 1.0.0, checksums, configuration snapshot, flash/rollback metadata.
- [x] Back up identified ESP32 and flash; verify boot/name/version/key state without unsolicited RF transmission.

Rulings: retain administrator-provisioned station routing for this release; opening arbitrary public UDP destinations would introduce SSRF/resource abuse. Key holders need no login. Do not silently treat legacy packets as paired.

Completed 2026-11-30: actual ESP32-S3 flashed after full backup; real PSA handshake, encrypted CI-V readback and audio packet reception passed. RF transmission and audible audio acceptance remain untested.
