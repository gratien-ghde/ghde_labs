# Sprint 03.5.2.1 — Lab Preparation Manager

## Installation and acceptance

Apply this overlay at the repository root, after Sprint 03.5.2 and Sprint 04.1. Stop the local dashboard first. No dependencies, schemas, Compose manifests, or SQLite migrations are needed. Do not copy the repository or runtime database from another PC.

```powershell
cd C:\dev\GHDE-Labs
$py = '.\.venv\Scripts\python.exe'
& $py -m unittest discover -s tests/unit -v
& $py -m ghde_labs dashboard
```

Expected: 86 unit tests on the supplied baseline (70 existing, 16 new).
Open http://127.0.0.1:8765/labs; choose Secure Development, then Images. If needed, force-refresh the browser (Ctrl+F5).

- **Pull image**: download the selected external service's declared image.
- **Pull / Update**: explicitly pull an already available external reference; tags may move.
- **Pull missing images**: skip existing images; download missing external images only.
- **Build image / Rebuild**: explicitly build the selected custom service.
- **Build images**: existing action, builds all custom services (cache may be used).
- **Prepare lab**: check live local image presence, pull missing external images, build missing custom images, then verify availability again. No mutation for a lab whose images are already available.
- **Image readiness**: READY, NOT_READY, or UNKNOWN; refers only to the presence of the effective Compose image references, not service health, isolation, correctness of tags, or pedagogical readiness. Count refers to services, not necessarily unique images.

The operation tab opens when a job is submitted. Check SUCCEEDED / FAILED, and return to Images to refresh the state. If only WebGoat is missing, Prepare lab should pull only `webgoat/webgoat:latest`. No participant containers are created or recreated. Do not run image update commands from CLI and dashboard concurrently.

CLI equivalents for the new batch actions:

```powershell
& $py -m ghde_labs lab prepare GHDE-APPSEC-001
& $py -m ghde_labs lab pull GHDE-APPSEC-001
```

## Architecture

The existing catalogue application service orchestrates new preparation use cases behind `CatalogManagementPort`. The HTTP layer submits jobs to the existing `OperationService`; the browser only calls REST. The CLI uses the same service for the new actions. The Docker adapter resolves effective Compose service names to image references and uses the existing subprocess runner, with the host's configured proxy intact. No arbitrary image or shell command is accepted from a browser. Docker build selection is validated against Compose. Pull operations are explicit, even when the Compose file declares `pull_policy: never` for provisioning.

API additions (same-origin POST with `X-GHDE-Action` as shown):

| Endpoint under `/api/v1/labs/{lab_id}` | Header value | Purpose |
|---|---|---|
| `/prepare` | `prepare` | Prepare missing images |
| `/pull` | `pull_missing` | Pull missing external images |
| `/images/{service_name}/pull` | `pull` | Pull/update one external image |
| `/images/{service_name}/rebuild` | `rebuild` | Build/rebuild one custom image |

Responses are 202 with existing operation identifiers. GET `/images` retains previous fields and adds readiness and capability flags. Existing `/build` and operation routes remain compatible. Same-origin validation, trusted local host, serialized jobs, and bounded process-local history are preserved.

## Limitations

- Local-only trusted administration; not ready for public deployment. Do not bypass enterprise proxy/security policies.
- Tests use a simulated Docker engine and HTTP TestClient; no real Docker daemon or interactive browser test was available in the delivery environment. JavaScript syntax checked with Node.
- Docker output appears in operation logs after each command, not streamed by layer. Pull timeout is 1800 seconds per command; build retains the 600-second timeout. History (100 operations) disappears when restarting the dashboard. No distributed locks or persistent job queue; avoid simultaneous CLI or other process writes.
- A failed preparation can leave previously downloaded/built images in place; retry skips available images. Unknown image state is not treated as missing by automatic preparation. Existing containers are not updated by moving a tag. External latest tags remain mutable; pin versions/digests before production. Missing Dockerfile base images and package dependencies are handled by Docker during build, not independently tracked by readiness.
- This increment assumes trusted Compose definitions are unchanged while preparing a lab. Complex build dependency graphs and cross-process tag races are not addressed. No offline import/export, no automatic provisioning and no proxy modification.
