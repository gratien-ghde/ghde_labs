# Sprint 05.1 — Learning Data Model & Artifact Store

## Scope

Standalone learning foundation. No Moodle, internet connection or Docker daemon is required to exercise the learning CLI against an existing session. No new Python dependencies. Existing dashboard, portal, lab manifests and Compose definitions are unchanged. `learning.yaml` is optional and its collectors are declarative only. The AppSec and OT sample exercises are ungraded manual evidence exercises, not finished pedagogical content.

## Windows update

Stop the dashboard and participant portal. Save a copy of the complete `runtime/` directory (including the session DB and, after using this sprint, `learning/artifacts/`). Keep `config/deployment.yaml` and your LAN configuration. Extract the update directly into the repository root; the ZIP has no parent directory and contains no runtime databases, `.venv`, or personal deployment profile.

```powershell
cd C:\dev\ghde_labs
$py = '.\.venv\Scripts\python.exe'
Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\ghde_labs-sprint05.1-learning.zip" -DestinationPath (Get-Location).Path -Force
& $py -m unittest discover -s tests/unit -v
& $py -m ghde_labs learning --help
```

If the virtual environment is not installed yet, create it with your existing Python and install `.[test]` with your usual network/proxy settings. No reinstall is needed for an editable installation already working in this directory.

## Manual smoke test (no Docker required)

Use a session from the existing database. The test creates a new pedagogical attempt, not a new technical session. The sample exercise `APPSEC-EVIDENCE` accepts arbitrary trainer-supplied evidence. It has no score scale and no automatic collector.

```powershell
& $py -m ghde_labs session list
& $py -m ghde_labs learning definition GHDE-APPSEC-001
$session = @((& $py -m ghde_labs session list | ConvertFrom-Json) | Where-Object { $_.lab_id -eq 'GHDE-APPSEC-001' })[0]
if (-not $session) { throw 'Create or import an AppSec session first.' }
$attempt = & $py -m ghde_labs learning attempt-start $session.id APPSEC-EVIDENCE | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Attempt creation failed.' }
$aid = $attempt.id

$demo = Join-Path $env:TEMP ('ghde-learning-' + [guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path "$demo\work\src" -Force | Out-Null
'{"passed":2,"total":3}' | Set-Content "$demo\work\results.json" -Encoding utf8
'<testsuite tests="3" failures="1"/>' | Set-Content "$demo\work\tests.xml" -Encoding utf8
'int main() { return 0; }' | Set-Content "$demo\work\src\main.cpp" -Encoding utf8

& $py -m ghde_labs learning event-add $aid test_observation --file "$demo\work\results.json"
& $py -m ghde_labs learning artifact-add $aid --path "$demo\work\results.json" --label 'JSON evidence'
& $py -m ghde_labs learning artifact-add $aid --path "$demo\work\tests.xml" --label 'Test report'
$artifact = & $py -m ghde_labs learning artifact-add $aid --path "$demo\work" --label 'Complete project' | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Artifact collection failed.' }
& $py -m ghde_labs learning artifact-export $artifact.id --output "$demo\project.zip"
& $py -m ghde_labs learning attempt-show $aid
& $py -m ghde_labs learning attempt-list $session.id
Get-FileHash "$demo\project.zip" -Algorithm SHA256
```

Expected: three artifacts (two files and one directory represented by ZIP), one JSON event, each with its own stable ID and provenance `trainer_local`. The ZIP preserves relative directory paths. Its hash equals the artifact metadata. The exported ZIP must not already exist. These fixtures are sample data, not verified exercise results.

The `assessment-add` command stores a trainer-assigned score only for an exercise declaring `max_score` in its manifest. Each attempt snapshots the scale; existing attempts never change when the manifest is edited. Example for a graded exercise: `learning assessment-add <attempt-id> --score 15 --feedback 'Reviewed'`. Automatic evaluation and scoring are Sprint 05.3.

## Storage and architecture

- SQLite: new `learning_schema`, `learning_attempts`, `learning_events`, `learning_artifacts`, `learning_assessments` tables in `runtime/ghde-labs.sqlite3`. Component schema v1 initialized lazily by the learning CLI. Core schema remains v2. Foreign keys restrict accidental deletion. Attempt identity derives from the existing session; lab and learning versions, manifest hash and exercise definition are snapshotted. An event or assessment is an append-only record in this interface, not a trusted automatic proof.
- Blob store: `runtime/learning/artifacts/<artifact-uuid-without-hyphens>.blob`. A single file is copied byte-for-byte; a directory is stored as a ZIP with its relative tree and empty directories. Metadata records original name, type, MIME hint, original and stored byte sizes, entry count, SHA-256, label, provenance and UTC collection time. Export verifies stored bytes against the SHA-256. No archive is extracted by the engine. A ZIP supplied as a file remains an opaque file.
- Backend contract: `LearningStore`, `ArtifactStore`, application service and local wiring. Existing catalog/session interfaces are used; future adapters can provide SQL/object storage or different runtime collection without changing the domain. Optional provider-neutral external identity/activity/result reference types are included in `integrations/contracts.py`. They are not yet authenticated or persisted LMS mappings; no Moodle API, LTI, uploads or sync exists yet.
- Separation of concerns: the deployment profile (LOCAL/LAN/ONLINE) and the eventual LMS integration provider are independent. Local data stays local. Moodle will be an optional adapter, not a runtime dependency. Moodle assignments and GHDE portal submissions should later use one submission service; distinguish externally declared data and verified assessments.

## Safety and limitations

This increment accepts paths selected by the local trainer via CLI. It does NOT copy files from inside containers, accept untrusted browser uploads, run commands, parse test reports, or automatically collect before destruction. Store submitted files outside the runtime container before resetting if you need them. New dashboard and portal screens are later sprints. There is no network endpoint added here.

By default, each artifact is limited to 100 MiB of source bytes, 10,000 entries and directory depth 64; these are code defaults in the filesystem adapter. Reject symlinks/reparse points, special files, nonportable path names and case/Unicode collisions. Never use this local input path API directly with remote participants. Future collectors must stage untrusted inputs safely (no racing/mutable directories), enforce per-participant/group/global quotas, authorization, malware handling and retention. Collected bytes are not automatically safe to open/execute. MIME type is only a hint. No automatic deletion or retention yet. Keep the whole artifact store and SQLite database together in backups; a crash between filesystem write and metadata commit can leave an orphan blob, and an external deletion/corruption is detected during export. Orphan reconciliation, retention, tenant isolation and production storage are later work.

Technical destruction/reprovision of a session preserves already recorded attempts, events, artifacts and assessments. It does not collect data still in a container. Do not equate this local prototype with readiness for public commercial deployment. LAN validation on physical machines remains independent and pending.
