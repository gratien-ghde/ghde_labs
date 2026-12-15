# Sprint 03.5.4 — Sessions Manager

Local-only dashboard. Start from the Sprint 03.5.3.1 Groups UX baseline. This patch does not change group deletion/export, the database schema, lab manifests or Docker Compose files.

## Design

The web frontend uses versioned JSON endpoints. SessionManagement delegates to a port and LocalSessionManagementAdapter reuses the same SessionManager as the CLI. The existing shared OperationService serializes dashboard builds, pulls and lifecycle actions. SessionManager rechecks allowed persisted states under the existing cross-process lifecycle lock. Do not run image builds or pulls via the CLI simultaneously with dashboard lifecycle operations; the operation worker is process-local.

- GET `/api/v1/sessions`: persisted list with allowed actions, no runtime inspection.
- GET `/api/v1/sessions/{id}`: persisted details.
- GET `/api/v1/sessions/{id}/inspect`: explicit runtime observation, current access URLs, no state reconciliation.
- POST `/api/v1/sessions/{id}/actions/{action}`: provision/start/stop/reset/destroy; same-origin and action header required; reset/destroy require `confirm_session_id` matching the ID.
- POST `/api/v1/groups/{id}/provision`: provision only NEW sessions sequentially; requires `confirm_group_id` and exact ordered `session_ids` preview; max 100 NEW sessions, stops on first failure, no rollback of successful sessions.
- GET `/api/v1/operations` and existing operation details/logs: bounded process-local history, no live Docker stdout streaming. Lifecycle logs report steps and errors, not complete Docker output.

## Acceptance on Windows

1. Run `python -m unittest discover -s tests/unit -v` (113 tests expected).
2. Start the dashboard using the existing proxy-aware PowerShell environment, open `/sessions`.
3. Prepare the Secure Development images before provisioning; use one test participant first.
4. Provision a NEW session, wait for SUCCEEDED, inspect live. Check the three containers and four published local endpoints. WebGoat and WebWolf may require `/WebGoat/` and `/WebWolf/` after the base URL.
5. Stop, inspect (no active URLs), start, inspect again. Ports may change. Test reset/destroy only on disposable training data: both delete environment data. Destroy retains the session record and does not remove a participant or group.
6. Provision two NEW test participants using a selected group, after checking host capacity. Verify independent projects/networks and access URLs. Existing sessions are not included.

## Limits

Tests use real temporary SQLite and simulated Docker commands, not a Docker daemon. Browser UI test uses offline Chromium with FastAPI TestClient responses. No automatic reconciliation of copied databases or missing runtime; inspect is explicit. No automated host-capacity sizing, persistent job store, streaming Docker logs, public access, authentication/RBAC or gateway. The current controls are intended for trusted local development only. No group or participant deletion enhancements or JSON export in this sprint.
