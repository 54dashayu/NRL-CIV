# NRL-CIV 1.0.0 device pairing

User-approved scope: public panel, no account/activation; random per-device secret configured on firmware /nrl. MAC is identity only. Firmware and gateway enforce challenge authentication, replay resistance and timeout. Audio defaults use accepted current box snapshot. Build, simulate, review, package, back up, then flash only the identified existing box (authorized 2026-11-30).

Implementation decisions: preserve private-room NRL Type12 transport with an NCV1 envelope. No server changes. Use 32-byte random key, HMAC-SHA256 challenge response, distinct directional AES-256-GCM session keys derived from both random nonces and target/controller identities. All voice and CI-V traffic uses the authenticated encrypted envelope. Public NRL heartbeats remain compatible. Reject legacy voice, CI-V, AT control while device protection is active. Firmware session lifetime requires authenticated keepalive; expiration or key rotation stops playback/PTT. No downgrade fallback.

Use the existing trusted HTTPS gateway to perform device authentication; key exists in worker RAM during pairing only, never configuration/database/logs. Public page can load, but private APIs require a paired session. Existing provisioned station identity determines worker routing; no arbitrary upstream URL supplied by browsers. Device-specific state remains isolated. Existing lease and CSRF protections remain.

Firmware /nrl has masked key input, show/copy/generate/save and pairing status. Key changes invalidate old sessions. Only same-origin local management requests may reveal or rotate keys. NVS failures fail closed. Full legacy firmware remains in backup for rollback.

Verification: actual C++ protocol compiled for host with OpenSSL crypto and ESP32 with mbedTLS, interoperating with Python gateway. Correct/wrong key, malformed/truncated packets, swapped identities/directions, duplicates/out-of-order packets, nonce freshness, timeout, rotation and legacy bypass. Portal tests cover public shell, unauthenticated API denial, paired API authorization, logout and cross-session isolation. Hardware acceptance remains separate from simulations.
