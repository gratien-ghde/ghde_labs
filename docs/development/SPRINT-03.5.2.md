# Sprint 03.5.2 — Operational catalogue

## Scope

Based on `GHDE-Labs-current.zip` (2026-12-15). The existing local CLI, database schema, participant/session lifecycle and Compose manifests are preserved. No migrations or additional dependencies are required. The catalogue still shows `planned` as a declared pedagogical status, separately from image availability.

## Architecture

- `application/catalog_management.py`: catalogue use cases and abstract port; no HTTP/Docker/SQLite dependencies.
- `application/operations.py`: generic local operation executor, independent of HTTP and Docker.
- `infrastructure/adapters/catalog_management.py`: approved manifest access, effective Compose configuration, Docker image inspection, reuse of `DockerBackend.build()`.
- `wiring.py`: dependency injection at the composition boundary.
- `web/routes/catalog_management.py`: versioned HTTP adapter. The new lab detail frontend is HTML/CSS/JS and obtains its data and executes actions through `/api/v1/` only. Existing Overview and catalog list retain their server-rendered adapters and existing versioned query endpoints.
- `docker_backend.py`: public image description and optional command output callback; no lifecycle command changes. CLI `lab build` continues to work through the same DockerBackend implementation.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/labs/{lab_id}` | Lab details |
| GET | `/api/v1/labs/{lab_id}/manifest` | Original YAML text |
| GET | `/api/v1/labs/{lab_id}/images` | Effective Compose image definitions and real local image ID/size |
| POST | `/api/v1/labs/{lab_id}/build` | Submit build (202) |
| GET | `/api/v1/operations?target={lab_id}` | Local operation history |
| GET | `/api/v1/operations/{id}` | Operation status |
| GET | `/api/v1/operations/{id}/logs` | Captured operation logs |

POST requires matching Origin and `X-GHDE-Action: build`; the browser supplies both. No CORS is enabled. Unknown IDs return 404, unavailable build or busy executor 409. `COMPOSE_MISSING` is separate from `MISSING` image and `UNKNOWN` observation. Availability is an observation of this Docker engine, not a guarantee of lab readiness.

## Install on Windows

Stop the dashboard with Ctrl+C. From the GHDE-Labs root, verify `git status` and save any local modifications before extracting the patch:

```powershell
Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\GHDE-Labs-Sprint03.5.2-Catalog.zip" -DestinationPath "." -Force
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -e ".[test]"
& $py -m unittest discover -s tests/unit -v
& $py -m ghde_labs dashboard
```

Open http://127.0.0.1:8765/labs. No session or database reset is required.

## Manual acceptance

1. Open AppSec details: YAML is readable, Images reports COMPOSE_MISSING, Build is disabled. No fake image IDs or resource figures.
2. Open OT details: inspect Manifest and Images. If terminal image absent, MISSING is expected; if daemon is inaccessible, UNKNOWN rather than MISSING is expected (depending on which Docker operation fails).
3. Click Build images and confirm. Operations shows PENDING/RUNNING then SUCCEEDED or FAILED. Logs show command output after completion; return to Images and refresh to check the actual SHA256 and size.
4. Check `docker ps -a` before/after build: existing session containers should not be recreated by build. CLI `lab build` is still available. Avoid concurrent CLI and dashboard builds during this MVP.
5. Verify the 67 automated tests on Windows and commit the patch after acceptance.

## Known limitations and production boundary

- The worker serializes dashboard operations (one at a time). History is in process memory, max 100 records; logs are truncated to the most recent 64,000 characters per operation. Restart clears history. No durable queue or multi-process locking; CLI builds are not covered by this worker lock. Do not start multiple dashboard instances or concurrent builds.
- Logs are captured from stdout/stderr after Docker returns; no streamed build progress or cancellation. Docker build timeout 600 seconds. Preflight and inspection use shorter timeouts. Shutdown waits for a current operation; do not close the process during a build.
- A build may change a mutable development tag. Existing containers are not replaced, but new sessions or resets may use the new tag. Immutable releases/digest pinning and version-aware rollback remain future work.
- Only administrator-controlled manifests are trusted. Never accept arbitrary Compose files from users. The local Origin/custom header and Host controls are not authentication or authorization. Keep listening on 127.0.0.1. Before exposing on the web: separate admin and participant routes, authenticated authorization/RBAC, TLS, durable operation store, worker isolation, auditing, and security review. Do not expose Docker.
- Validation in Linux: 67 tests passing (57 previous + 10 added), JS syntax checked. Docker and browser live execution are not verified in this environment; Docker calls in tests use a simulator. Windows validation remains with the user.
