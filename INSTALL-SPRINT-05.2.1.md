# Sprint 05.2.1 — Workspace Standardization & Correction Release

## Scope

This cumulative update starts from Sprint 05.2. It standardizes the participant workspace, mounts each lab's resources read-only, keeps reference corrections on the control-plane host until the trainer explicitly publishes them, and records each publication in the learning SQLite store.

- Participant workspace: `/home/student/workspace/{exercises,projects,exchange,livrable}`.
- Read-only lab resources: host `labs/<LAB_ID>/ressources/` mounted at `/opt/ressources`.
- Reference corrections: host `labs/<LAB_ID>/correction/`; **not mounted** into participant containers.
- Published corrections: copied on explicit trainer action into `/opt/correction/` in the selected participant workstation.
- Trainer feedback and exchanges: `/home/student/workspace/exchange/`.
- Final participant deliverables: `/home/student/workspace/livrable/`.
- Automatic collection: one recursive directory collector can snapshot the whole workspace.
- Correction release: one participant or one group/lab; selected files or all flat files; immutable release history with hashes, timestamp, target, trainer label and per-file result.

This increment does not add a Dashboard UI, scheduled publication, Moodle integration, automatic evaluation or a Proxmox correction adapter. Those remain later work. The CLI is the current trainer interface.

## Install on Windows

Stop the Dashboard and participant portal. Back up the entire `runtime/` directory (SQLite and artifacts together) before updating. Extract the archive directly into the existing project root; the ZIP has no parent directory and contains no runtime database, `.venv`, local deployment profile or participant data.

```powershell
cd C:\dev\ghde_labs
Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\ghde_labs-sprint05.2.1-workspace-corrections.zip" -DestinationPath (Get-Location).Path -Force
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -e '.[test]'
& $py -m unittest discover -s tests/unit -v
& $py -m ghde_labs learning --help
```

The local validation for this archive was run with Python 3.13.5. The package still declares Python 3.10+; run the same tests in your Python 3.15 environment after extraction.

## Prepare the lab content

Copy ordinary participant resources (PDFs, source files, datasets, PCAPs, etc.) directly into the lab's flat `ressources/` directory. They are mounted read-only in the workstation:

```text
labs/GHDE-APPSEC-001/ressources/  ->  /opt/ressources/
```

Copy reference solutions directly into the lab's flat `correction/` directory:

```text
labs/GHDE-APPSEC-001/correction/
```

Do not put subdirectories, symlinks or special files in `correction/`. Hidden `.gitkeep` is ignored. Corrections are not mounted into any participant service. They are copied to `/opt/correction/` only after a trainer explicitly requests a release.

The same `workstation` image creates the standard directories at startup:

```text
/home/student/workspace/
├── exercises/
├── projects/
├── exchange/
└── livrable/

/opt/ressources/    # read-only bind mount from the lab
/opt/correction/    # empty and root-owned until a release
```

## Rebuild and recreate existing test sessions

The workstation image and Compose configuration changed. Build the shared terminal image:

```powershell
& $py -m ghde_labs lab build GHDE-APPSEC-001
```

Existing deployed sessions have the old Compose configuration hash. Collect any uncollected work first, then explicitly recreate the session(s). Reprovisioning deletes the current container filesystem; it does not delete learning attempts or already collected artifacts in `runtime/learning/artifacts/`.

```powershell
$sid = '<SESSION_ID>'
& $py -m ghde_labs session reprovision $sid --yes
```

If you use the OT draft, its Compose file also mounts `labs/GHDE-OT-001/ressources/` read-only and uses the same workspace image.

## Validate the participant workspace

In the participant workstation terminal:

```bash
find /home/student/workspace -maxdepth 2 -type d -print
ls -la /opt/ressources
ls -la /opt/correction
```

The four workspace directories should exist. Before release, `/opt/correction` should be empty. The participant account should not be able to create files in `/opt/ressources` or `/opt/correction`.

Create sample work anywhere below the workspace:

```bash
mkdir -p ~/workspace/projects/demo/src ~/workspace/exercises/EX01 ~/workspace/livrable
printf 'int main() { return 0; }\n' > ~/workspace/projects/demo/src/main.cpp
printf 'participant notes\n' > ~/workspace/exercises/EX01/notes.txt
printf 'final report\n' > ~/workspace/livrable/report.txt
```

## Collect the entire workspace

Select the RUNNING AppSec session, then create a fresh attempt. The exercise pins the new workspace collector in its definition:

```powershell
$s = (& $py -m ghde_labs session list | ConvertFrom-Json) |
    Where-Object { $_.id -eq $sid }
$a = & $py -m ghde_labs learning attempt-start $sid APPSEC-WORKSPACE-DEMO | ConvertFrom-Json
$aid = $a.id
& $py -m ghde_labs learning collect $aid
& $py -m ghde_labs learning attempt-show $aid
```

Expected: one directory artifact representing `/home/student/workspace`, preserving arbitrary nested folders and files. Resources and reference corrections are outside that workspace and are not included.

## List and publish reference corrections

List the flat reference files and their SHA-256 hashes:

```powershell
& $py -m ghde_labs learning correction-list GHDE-APPSEC-001
```

Publish every correction to one participant. The `--yes` flag is mandatory because this discloses reference solutions:

```powershell
& $py -m ghde_labs learning correction-release `
    --session-id $sid `
    --released-by 'Trainer GHDE' `
    --yes
```

Publish one selected file to every session in a group assigned to this lab:

```powershell
& $py -m ghde_labs learning correction-release `
    --group-id gpt1 `
    --lab-id GHDE-APPSEC-001 `
    --file solution-01.pdf `
    --yes
```

Repeat `--file` to select multiple files. Omit `--file` to publish all correction files. Group publication affects only sessions matching both the group ID and lab ID. RUNNING and STOPPED sessions are supported; a stopped container receives the files and exposes them when it is started again.

In the participant workstation:

```bash
ls -la /opt/correction
```

Correction files are copied through a single-file TAR stream with explicit POSIX mode 0644 and root ownership into the root-owned `/opt/correction/` directory. They are not added to the participant workspace and cannot be changed by the participant. Once disclosed, however, a participant can copy or download them; later revocation cannot erase copies already obtained.

## Audit history

Every target gets a release record before Docker copy begins. A crash can therefore leave a visible `pending` record for reconciliation. Completed outcomes are `published`, `partial` or `failed`.

```powershell
& $py -m ghde_labs learning correction-history --session-id $sid
& $py -m ghde_labs learning correction-history --group-id gpt1 --lab-id GHDE-APPSEC-001
```

The record includes batch/release IDs, group, participant, lab version, destination, trainer label, timestamp, file names, sizes, hashes and per-file outcomes. A partial Docker copy is recorded as partial rather than silently reported as successful.

## SQLite migration and compatibility

The learning component schema is now version 2. Existing version 1 learning tables are migrated additively; attempts, events, artifacts and assessments are retained. The new `learning_correction_releases` table stores publication audit history. The main session database schema is unchanged.

The `DockerBackend` now permits exactly one host bind mount: the lab's own `./ressources` directory to `/opt/ressources` on the `workstation`, read-only. Other host bind mounts, including any mount of `correction/`, remain refused. The correction publisher verifies the session's recorded Compose hash, project label, container ID, service label and state before copying files.

## Current limitations

- Correction publication is currently CLI-only; Dashboard controls arrive with Sprint 05.4.
- Release is manual and immediate; scheduled/date-based release is not included.
- Correction source is a flat folder of regular files; subdirectories, symlinks and special files are refused.
- Publication currently targets the Docker `workstation` service and `/opt/correction` only.
- There is no remote participant correction download API in this increment; participants read the files from their workstation terminal.
- The existing local prototype is not a public multi-tenant deployment. Do not expose it to untrusted users before the security and isolation work in the production roadmap.

## Next

05.3 adds the generic evaluation engine. 05.4 brings collection, artifact browsing/download and correction publication into the trainer Dashboard. Moodle remains optional and later.
