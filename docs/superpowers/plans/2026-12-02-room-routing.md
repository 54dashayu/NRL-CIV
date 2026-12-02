# Room routing and controller identity

Approved scope: follow NRLPTT's device room assignment by default; editable controller SSID; optional explicit room request. Keep device-key authentication and distinguish registration, room acknowledgment, pairing and CI-V response.

1. Gateway: add room_mode=follow/manual (default follow), uint32 room IDs, heartbeat-based route readiness in follow mode; do not claim a known room from heartbeats. Invalidate pairing when identity/routing changes; reject switching during TX. Test no forced joins, manual acknowledgments/errors, reconnect and wrong-source rejection.
2. Cloud: preserve fixed device/callsign/upstream endpoint. Permit only routing/SSID edits under control lease, persist separately, prevent duplicate controller identities across workers. Disconnect pairing after a saved edit. Pair form can try selected routing before handshake only after a previous successful device-key proof (private key hash); roll back failed unauthenticated attempts, persist only after successful handshake.
3. UI: follow/manual selector and numeric room, editable controller SSID, explicit reconnect/pair feedback. Retain selected non-secret form fields across reload. No claim that a public room supports Type12 merely because registration succeeds.
4. Firmware: default follow mode sends no room commands; add local manual-room configuration persisted independently of existing EEPROM layout. Parse room acknowledgment only from configured server, rejoin after heartbeat loss; keep legacy traffic rejection. Compile offline, no flash.
5. Run gateway/cloud/pairing/frontend simulations and firmware build. Publish tested web changes and Git sources; verify public assets and service health. Firmware artifact remains an unflashed development build.
