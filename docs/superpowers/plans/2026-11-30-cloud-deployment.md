# Cloud station implementation plan

Goal: deploy an authenticated HTTPS entry at nrl.bh1jss.net on aliyun-fmo.
Architecture: portal routes each account to its isolated station worker. Signed internal context and worker-owned leases guard radio operations. Invite-only first release; no anonymous control.
Spec: ../specs/2026-11-30-online-station-design.md

- [ ] DNS and isolated Nginx virtual host; verify authoritative A record and HTTPS certificate.
- [ ] Portal login/invitation using Werkzeug password hashing, SQLite sessions, rate limiting and CSRF; test anonymous/cross-account denial.
- [ ] Worker signed request verification and five-second control lease; expiry/logout stops audio; test competing clients and forged contexts.
- [ ] Account binding to fixed radio identity and NRL endpoint; restrict editable connection settings and avoid room/SSID duplicates.
- [ ] Separate systemd worker and portal processes; writable state separate from read-only release. Test shutdown and rollback.
- [ ] Deploy code with all controls initially unprovisioned. Provision first account with user-set password; disconnect local controller before cloud uses same SSID.
- [ ] Verify public login/static routes, isolation, certificate renewal, and real CI-V before user RF test.
