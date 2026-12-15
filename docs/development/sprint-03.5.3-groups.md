# Sprint 03.5.3 — Groups & participants

## Install

Apply this patch over Sprint 03.5.2.1, from the repository root. Stop the local
Dashboard before overwriting files. Keep a backup of runtime/ghde-labs.sqlite3.
No database schema migration, new Python dependency, or Docker change is required.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m unittest discover -s tests/unit -v
& $py -m ghde_labs dashboard
```

Open http://127.0.0.1:8765/groups. If using a corporate proxy for builds, launch
from the same shell with the previously validated proxy environment.

## Use cases

- Create and rename a group. Delete only an empty group with no sessions.
- Create a participant with or without initial lab assignments. Add assignments
  to existing participants. The participant ID represents a global identity;
  renaming affects all groups containing that ID.
- Remove a membership only if it has no session records. Delete the global
  participant only when no other membership exists.
- Import the existing `schemas/participants.schema.json` v1 format from a file
  or pasted text. Preview runs the same import on a private SQLite snapshot.
  Import confirmation sends the same JSON; the server validates again and
  performs a single atomic additive transaction. Preview counts are not a
  reservation; concurrent changes may alter the final counts or cause rejection.
- View persisted session IDs, versions and states. No runtime observation in
  this page: Overview remains the source of live-vs-persisted reconciliation.
- Creating assignments creates NEW sessions only; existing assignments retain
  their IDs, version and state. No Docker commands are executed here.

## REST v1

All paths are relative to `/api/v1/groups`.

| Method | Path | Action header for writes |
|---|---|---|
| GET | / | — |
| POST | / | group-create |
| GET | /{group_id} | — |
| PATCH | /{group_id} | group-rename |
| DELETE | /{group_id} | group-delete |
| POST | /import/preview | group-preview |
| POST | /import | group-import |
| POST | /{group_id}/participants | participant-add |
| PATCH | /{group_id}/participants/{participant_id} | participant-rename |
| DELETE | /{group_id}/participants/{participant_id} | participant-remove |
| POST | /{group_id}/participants/{participant_id}/labs | participant-assign |

Use the base URL without a trailing slash. Writes require matching Origin and
X-GHDE-Action headers. JSON writes require application/json, UTF-8 (optional BOM),
maximum 2 MiB, and no duplicate keys. IDs and fields are validated server-side.
No CORS is enabled. This is a local-only administration boundary, not public
Web authentication or authorization.

## Design

The browser calls REST. HTTP routes call GroupManagement, which depends on a
GroupPort protocol; wiring selects SQLiteGroupAdapter. The adapter reuses the
existing CatalogManager, ParticipantManager parser, and SessionRepository
atomic import logic. The existing CLI import remains compatible and shares the
same validation and repository transaction. No schema change.

## Example import

```json
{
  "schema_version": 1,
  "group": {"id": "secure-dev-2027-01", "name": "Secure Development - January 2027"},
  "participants": [
    {"id": "sd27-student01", "display_name": "Student 01", "labs": ["GHDE-APPSEC-001"]},
    {"id": "sd27-student02", "display_name": "Student 02", "labs": ["GHDE-APPSEC-001"]}
  ]
}
```

Use distinct IDs for different people. Reusing an ID with a different name is
rejected. The JSON schema requires at least one lab per imported participant;
individual creation through the UI supports participants without assignments.

## Acceptance

1. Open Groups & participants. Existing groups and sessions appear.
2. Create an empty group; add a participant without labs, then assign APPSEC.
3. Check that the session is NEW and no Docker container is created.
4. Preview the JSON above; no rows are written. Confirm the import; two sessions
   are created on a clean DB. Reimport; zero new sessions and two existing.
5. Attempt to delete a group or participant with sessions; blocked.
6. Restart dashboard; groups, participants and sessions persist.

## Limitations

The dashboard requires local access; no user authentication or RBAC yet. Group
and participant IDs cannot be renamed. No session deletion, assignment removal,
provisioning or bulk lifecycle in this increment. Group listing is not paginated.
Tests cover API + SQLite and JavaScript syntax; real browser acceptance on
Windows and actual Docker operation remain separate. The next increment adds
session lifecycle commands through an application service.
