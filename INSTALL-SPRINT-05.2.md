# Sprint 05.2 — Collectors Engine

## Scope

Standalone trainer CLI. Collect evidence from a provisioned Docker session using the exercise definition captured at attempt creation. No Moodle, no participant upload endpoint, no automatic scoring, no lifecycle collection hooks yet. No changes to images or Compose files; no new dependencies. The runtime adapter is selected in `wiring.py`; a future Proxmox adapter implements `CollectorRuntime.capture` without changing the learning service.

## Install on Windows

Stop both GHDE-Labs servers and back up the entire `runtime` directory (SQLite and artifacts together) when no operations are running. From the existing project root:

```powershell
cd C:\dev\ghde_labs
Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\ghde_labs-sprint05.2-collectors.zip" -DestinationPath (Get-Location).Path -Force
$py = '.\.venv\Scripts\python.exe'
& $py -m unittest discover -s tests/unit -v
& $py -m ghde_labs learning collect --help
```

If the virtual environment is absent, recreate it and install `.[test]` as in the previous guide. Do not copy `.venv` between machines. This archive does not include local runtime data, a virtual environment, or active deployment configuration. The 05.1 learning schema remains unchanged.

## Real Docker test (no LAN or Moodle needed)

Choose a RUNNING AppSec session from the Dashboard or CLI. These PowerShell commands select the existing `gp1/p1` session. Use your actual group and participant IDs if different.

```powershell
$sessions = & $py -m ghde_labs session list | ConvertFrom-Json
$s = $sessions | Where-Object { $_.group_id -eq 'gp1' -and $_.participant_id -eq 'p1' -and $_.lab_id -eq 'GHDE-APPSEC-001' }
$s
```

Provision/start using the existing dashboard if needed. If the deployed configuration does not match, inspect and use the explicit Recreate environment action only if losing uncollected data is acceptable. Confirm all three services are healthy. Open p1's Workstation in the browser, then execute **in the Linux terminal**:

```bash
mkdir -p ~/ghde-work/project/src ~/ghde-work/project/empty
printf '{"passed":2,"total":3}\n' > ~/ghde-work/results.json
printf 'int main() { return 0; }\n' > ~/ghde-work/project/src/main.cpp
printf 'Participant evidence\n' > ~/ghde-work/project/README.txt
```

Back in PowerShell, create a **new attempt**. Old attempts use the manifest captured when they were created, so the 05.1 manual evidence attempt cannot run the new demonstration collectors.

```powershell
$a = & $py -m ghde_labs learning attempt-start $s.id APPSEC-COLLECT-DEMO | ConvertFrom-Json
$aid = $a.id
& $py -m ghde_labs learning collect $aid
& $py -m ghde_labs learning attempt-show $aid
```

Expected: four `collected` collector entries, five artifact records (JSON file, project ZIP, stdout, stderr, Juice Shop HTTP response), and four `collection.result` events. `command-output` invokes `id` as numeric non-root UID 1001; its exit code is recorded. The HTTP probe is a demonstration of generic HTTP collection, **not** a Juice Shop progress collector. The result is not a grade. If a collector fails, JSON contains `failed` or `partial`, and CLI returns 1; successful snapshots remain available.

Export the project ZIP using a fresh destination:

```powershell
$d = & $py -m ghde_labs learning attempt-show $aid | ConvertFrom-Json
$artifact = @($d.artifacts | Where-Object { $_.kind -eq 'directory' })[-1]
$dest = Join-Path $env:TEMP ("ghde-project-" + [guid]::NewGuid() + '.zip')
& $py -m ghde_labs learning artifact-export $artifact.id --output $dest
explorer.exe /select,$dest
```

Check that `src/main.cpp`, `README.txt` and `empty/` are present. On p2, create different content and a different attempt; verify the exports contain only each participant's own files. Re-run a single collector after modifying the source:

```powershell
& $py -m ghde_labs learning collect $aid --collector project-directory
```

Every run produces a new immutable snapshot and unique collection ID; no overwrite/deduplication. Use the event's `artifact_ids` to identify a specific collection. Optionally stop p1: file/directory collectors can still copy existing files from stopped containers; command and HTTP require RUNNING. After explicit destruction/reprovision, old exported artifacts remain readable, but new collection only observes the new runtime. To preserve uncollected evidence, run collection before destruction yourself for now.

## Define collectors for another lab

Add to its administrator-controlled `learning.yaml` and create a fresh attempt. Bump `learning_version` for pedagogical changes; `lab_version` must match `lab.yaml`. Example:

```yaml
collectors:
  - id: tests-xml
    type: file
    service: workstation
    path: /home/student/work/tests.xml
    format: junit
  - id: source-tree
    type: directory
    service: workstation
    path: /home/student/work/project
  - id: command-evidence
    type: command
    service: workstation
    user: '1001'
    argv: [id]
    timeout_seconds: 15
  - id: app-response
    type: api
    service: juice-shop
    port: 3000
    path: /
    format: html
```

- `file` and `directory`: `docker cp` to a bounded TAR stream; staging accepts only the expected root and regular files/directories. Links, special files, traversal, incompatible names and case/Unicode collisions are refused. Directory ZIPs preserve the contents relative to their root. No host paths in runtime manifest.
- `command` and `test`: explicit argv executed inside the owned container as a numeric non-root UID (optionally UID:GID, both nonzero). No implicit shell or host execution. Stdout, stderr and exit code are evidence only. A nonzero exit is captured, including possible Docker client errors; it is not proof of a failed exercise. Trusted trainer-authored commands only. Do not use commands with destructive effects or unbounded execution.
- `api`: HTTP GET only, a declared service/port and simple absolute path, live binding must be a single 127.0.0.1 endpoint. Uses local Docker socket/named pipe, no proxy environment, no redirects, no auth/cookie forwarding. `format: json` validates JSON but stores the original response as an artifact; other formats are opaque. The HTTP probe is generic, not a WebGoat/Juice Shop authenticated progress adapter.
- `manual`/`event`: use the existing 05.1 `artifact-add` / `event-add` commands. They are not run by automatic collection.

Limits: 100 MiB of file contents per collector, 10,000 directory entries, max depth 64, bounded TAR stream (116 MiB), command stdout 1 MiB and stderr 64 KiB, HTTP response 1 MiB; default command/read timeout 30 seconds, configurable up to 60. On timeout, killing the Docker client does not guarantee a remote process has stopped. HTTP timeouts are best-effort network deadlines; malicious slow responses and disk use across repeated collections require additional production resource controls. Runtime collection holds the same local operation lock as lifecycle commands; manually invoking Docker externally bypasses this protection. The adapter verifies the recorded project and normalized Compose digest, exact container labels/ID and live state before collection; API endpoint is checked again after retrieval. Do not share the control-plane Docker socket with lab containers. The artifacts are untrusted bytes, never execute them on the host. A snapshot of changing files is not an atomic filesystem snapshot. No automatic pre-destroy collection in this sprint.

## Next

05.3 evaluation engine: interpret JSON/JUnit and other evidence via adapters and allow manual assessment. Never trust a participant's own reported test result as a verified score. 05.4 Dashboard, 05.5 standalone submission, 05.6 application-specific progress adapters, 05.7 exports, 05.8 lifecycle hooks. Moodle remains optional and later; no Internet needed for the current sprint.
