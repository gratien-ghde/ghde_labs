# Sprint 03.5.5 — Access paths and diagnostics (local)

Apply after Sprint 03.5.4. This increment does not change the Compose file, database schema, image tags, or proxy settings. Keep the two locally corrected healthchecks. The baseline was reconstructed from the last supplied archive and released patches; check for local changes before overlaying the ZIP.

## Access

Each manifest access entry now accepts an optional `path` (defaults to `/`). Only simple absolute HTTP paths are supported; external URLs, dot segments, query strings, percent-encoded segments and fragments are rejected. The AppSec manifest declares `/WebGoat/login` and `/WebWolf/`. `session access` and live inspection produce the full URL. This manifest metadata is not part of the normalized Compose configuration hash. Existing persisted access data is not rewritten automatically; use a live inspection for current access URLs.

In Sessions, select a running session and click Inspect live, then Export local access JSON. The export only contains current URLs and assignment identifiers; no credentials or Docker administrative data. It is not a participant invitation: loopback URLs only work on the host and may change after a lifecycle operation.

## Diagnostics

Each observed container has a Diagnostics / logs / resources button. The API returns a bounded snapshot of container stdout/stderr (last 100 lines, capped at 32,000 characters), the last five healthchecks (output capped at 4096 characters each), exit status, OOM status and one Docker stats sample when running. Results may be unavailable for stopped containers or if Docker reports an error. Read-only inspection verifies the session's project/service labels before retrieving logs/stats. Logs can contain sensitive application data; keep this admin-only. No streaming, group aggregation or persistent metrics yet.

New admin endpoints:
- GET `/api/v1/sessions/{id}/diagnostics/{service_name}`
- GET `/api/v1/sessions/{id}/access-sheet`

## Acceptance

Run `python -m unittest discover -s tests/unit -v` (119 expected). Refresh browser, select the existing session and Inspect live. Verify the four URLs, WebGoat and WebWolf context paths, diagnostics for each service, and export JSON. No reset/reprovision is necessary solely to change access paths. If lifecycle inspection reports a configuration mismatch, restore the actual deployed Compose configuration before attempting any mutation. Tests use simulated Docker; actual runtime acceptance remains necessary.

## Participant delivery (not implemented)

Keep Docker published ports on 127.0.0.1 and the admin dashboard private. A separate authenticated gateway/participant portal must verify every request against the participant's session, including WebSocket upgrades. Use stable per-session routes or subdomains, TLS, expiration and revocation, strict origin validation, isolation and controlled egress. WebGoat/WebWolf redirect and absolute URL behavior must be validated with the gateway. Do not expose intentionally vulnerable services directly. For local demos, the JSON export is an administrative aid only. Remote invitation and credential distribution, automatic WebGoat account creation, Moodle integration and group resource aggregation remain future increments.
