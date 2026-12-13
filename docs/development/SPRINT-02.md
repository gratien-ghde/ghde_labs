# Sprint 02 — Generic Core

Release: 0.2.0-dev / local development only.

## Objective and scope

Reuse the functional behavior of V2.4 (participants, individual resources and lifecycle) without coupling the core to Juice Shop or WebGoat. The terminal built in Sprint 01 is unchanged. The new core reads lab manifests, validates participant imports and records logical sessions in SQLite. No Docker resources, ports, networks, user accounts or HTTP endpoints are created in this sprint.

## Installation (PowerShell, repository root)

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m ghde_labs catalog list
.\.venv\Scripts\python.exe -m ghde_labs group import --file config/participants.example.json --dry-run
.\.venv\Scripts\python.exe -m ghde_labs group import --file config/participants.example.json
.\.venv\Scripts\python.exe -m ghde_labs group import --file config/participants.example.json
.\.venv\Scripts\python.exe -m ghde_labs session list
.\.venv\Scripts\python.exe -m ghde_labs status
.\.venv\Scripts\python.exe -m unittest discover -s tests/unit -v
```

Python 3.10+ and pip are required. No activation of PowerShell scripts, WSL or Docker is required for these checks. Package installation needs access to dependencies unless already cached. On Linux use `.venv/bin/python` instead. `--root` can be supplied before the command to select the repository explicitly. The installed CLI `ghde-labs` is equivalent when the venv is on PATH.

## Expected results (fresh database)

Catalog: two entries (APPSEC-001 and OT-001), both planned. OT-001 retains the Sprint 01 Compose file; it is not the completed OT lab. APPSEC-001 has a manifest but no Compose implementation yet.

Dry run: `created: 3`, `existing: 0`, `dry_run: true`, no database file created. Real import: three NEW sessions. Repeat import: `created: 0`, `existing: 3`; same UUIDs. Status: two participants, one group, three sessions. No containers created.

## Data rules

- Participant and group IDs are stable, globally unique strings. Do not use the person's name as an identifier; Moodle identity mapping is future work.
- One session per (group ID, participant ID, lab ID) in this MVP. Versions are pinned at import. A change to a pinned version requires an explicit future upgrade operation. Multiple attempts are a later extension.
- Imports are additive, not a synchronization/delete operation. A missing participant does not remove existing sessions. Conflicting display names or group names are rejected and roll back the entire import. Identity edits require a future explicit operation.
- SQLite is stored in `runtime/ghde-labs.sqlite3`; the original root `.gitignore` already excludes runtime. Place real participant files in `config/participants.json` (ignored by the included `config/.gitignore`); only fictitious examples should be committed. Do not store passwords in participant JSON. Restrict local file access and do not expose the database or CLI to learners. There is no encryption/authentication layer yet.
- Manifest v1 canonical format is `compose_file` and list-valued `access` with type `terminal` or `web`. The existing OT draft uses `entrypoint` and a single access object with `web-terminal`: the catalog normalizes these legacy forms in memory. Planned labs may lack Compose files. A ready manifest must have a local Compose file, but that is not proof of readiness or isolation.
- Lab manifests and schemas are trusted operator-managed files. The core does not execute hooks or validate Compose runtime behavior. The backend must enforce an allowlist, path constraints and resource/security policies before executing anything.

## Acceptance results in the delivery environment

Python 3.13.5, PyYAML 6.0.3, jsonschema 4.26.0. 14 unit tests passed on a merged copy of the initial repository and Sprint 01 patch. CLI smoke tests passed (catalog, dry-run, first import, repeated import, status). Windows execution has not been tested; run the commands above on the development PC.

## Sprint 01 evidence supplied by the user

Terminal user `student` (UID/GID 1001), home `/home/student`; Nmap 7.94SVN; Python 3.12.3; measured idle memory 26.05 MiB / 256 MiB, CPU 0.00%, 4 PIDs, image size reported 425 MB. Healthcheck status and Git commit are not independently confirmed. Do not treat idle data as peak demand or commercial capacity.

## Next: Sprint 03

Implement a Docker backend using one Compose project per session, runtime state reconciliation, resource allocation, scoped cleanup and idempotent lifecycle operations. Use a simple fixture first, then migrate AppSec V2.4 in Sprint 04. No public exposure or real customer data until security, authorization and external isolation have been validated.
