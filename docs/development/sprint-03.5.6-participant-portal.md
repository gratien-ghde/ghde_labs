# Sprint 03.5.6–03.5.7 — Local participant access and portal (MVP)

## Run (trusted single-PC demonstration)

- Private dashboard: `python -m ghde_labs dashboard` → `http://127.0.0.1:8765/participant-access`.
- Separate portal: `python -m ghde_labs participant-portal` → `http://localhost:8766/participant/`.
- From the dashboard, select a session (preferably RUNNING), choose the grant duration (1–720 hours), generate an invitation and copy it immediately. Invitation validity is capped at 24 hours. Open it in a separate browser profile or private window. The secret is in the URL fragment (not sent in HTTP request URLs); the portal removes it before POST activation. Do not share or log it.
- The portal shows only the selected session and currently observed local endpoints. A stopped or unavailable session has no application links. The portal refreshes on demand; no historical metrics or Docker administration are exposed.
- Renew invalidates the previous invitation and browser credential. Revoke disables portal authentication, but does NOT stop Docker or revoke a direct application URL already copied. Logout invalidates the browser credential; a new invitation is required for reconnection. One browser credential per session. A participant with several labs has one invitation per assigned session in this MVP.

## Boundaries

Application `ParticipantAccess` depends on `AccessPort` and existing session queries. The SQLite adapter adds a feature table `participant_access_v1` to the existing database, without changing the existing core schema version (2). Both processes use the same SQLite file; activation is atomic. Only SHA-256 digests of 256-bit random tokens are persisted. Existing sessions and Compose manifests are unchanged. The feature table cascades on session deletion. Back up the DB before the first use of new features; old code ignores this table.

Admin routes are mounted only in the existing dashboard; portal routes are served by a separate loopback application with a strict Host check, same-origin JSON writes, scoped HTTP-only SameSite cookies, no-store responses and CSP. Portal receives only authorised session metadata and allowlisted local URLs. The invitation URL and browser cookie are not stored in logs by the application; access logging is disabled in both CLI launch commands.

## Security limitations — not for production

No gateway, TLS, administrator authentication, participant account/password recovery, Moodle integration, invitation bulk export or delivery. The participant app does not protect the direct loopback Docker ports or enforce remote multi-tenant isolation. A local user can access other local services or the admin port directly. HTTP cookies are not marked Secure in this local demo; production requires HTTPS and distinct origins with carefully scoped cookies. No network exposure, no reverse proxy to these demo endpoints and no changes to Compose publishing. Access revocation must be enforced at the gateway for every HTTP and WebSocket request, including existing connections, before external use. Production also requires rate limits, secure logging, stronger isolation and outbound access review for deliberately vulnerable apps. Do not place an untrusted learner on the host. 

## Next

Implement the gateway with separate per-session application origins, runtime endpoint resolution, authentication/authorisation, and WebSocket support. Then add bulk invitations, participant identity with multiple assigned sessions, and external deployment tests. No external gateway or routing is implemented here.
