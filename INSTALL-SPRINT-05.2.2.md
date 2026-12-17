# Sprint 05.2.2 — Dashboard Learning / artifacts & corrections

This targeted patch is based on the supplied working Sprint 05.2.1 Windows hotfix project. It contains only modified/new source, test and documentation files. It does not include participant data, runtime databases, .venv, local deployment YAML, image files, or lab content.

## Install on Windows

Stop the dashboard and participant portal. Back up runtime/ (SQLite database and artifact blobs together), and commit/backup local source changes. From the project root:

    Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\ghde_labs-sprint05.2.2-learning-dashboard.zip" -DestinationPath (Get-Location).Path -Force
    $py = '.\.venv\Scripts\python.exe'
    & $py -m pip install -e ".[test]"
    & $py -m unittest discover -s tests/unit -v

If pip uses a corporate proxy, retain the same proxy parameters as before. No new Python dependency, database schema, Compose configuration or terminal image change is introduced. Existing sessions **do not require destroy/reprovision** for this patch alone. The Windows LAN diagnostic now decodes Docker stdout explicitly as UTF-8 rather than the Windows locale.

## Start the platform locally

Terminal 1 (trainer only):

    $py = '.\.venv\Scripts\python.exe'
    & $py -m ghde_labs dashboard --deployment .\config\deployment.local.example.yaml

Terminal 2 (participant portal):

    $py = '.\.venv\Scripts\python.exe'
    & $py -m ghde_labs participant-portal --deployment .\config\deployment.local.example.yaml

Open http://localhost:8765/learning. The Learning link is in the left navigation. Both processes must use the same deployment profile. The trainer dashboard remains on loopback; a remote participant never uses the trainer API. For LAN, use the already documented profile after DNS and isolation acceptance, not a local invitation link. No Moodle required.

## End-to-end test

1. Choose a **training group**, **lab**, and a declared automatic collection exercise. For GHDE-APPSEC-001, choose **Standard participant workspace — collection demonstration** (APPSEC-WORKSPACE-DEMO). The same workspace demo is available for the OT lab. Do not select APPSEC-COLLECT-DEMO unless its original ghde-work paths have been prepared.
2. Provision/start a test session using Sessions, generate its invitation via Participant access, open the independent participant Workstation, and create sample work:

       mkdir -p ~/workspace/projects/demo/src
       printf 'My source code\n' > ~/workspace/projects/demo/src/main.txt
       printf 'My report\n' > ~/workspace/livrable/report.txt

3. In Learning, tick the participant's checkbox then **Collect selected**. Confirm the exercise and the participant list. Collection runs in the existing serialized operation executor; recent results show collected, partial or failed *per participant and collector*. A fresh independent attempt is created each time. A participant in NEW/DESTROYED state is explicitly reported as failed, not silently started.
4. Click the participant name to see persistent attempt history and stored artifacts. Click **View collection results** to see pinned collector outcomes. Click **Download** on a workspace artifact; verify exercises/projects/exchange/livrable and nested files under the ZIP.
5. Tick two or more participants (or Select all for the current group/lab) then **Download ZIP**. The download contains **all existing snapshots** for selected sessions, even if stopped/destroyed, organized by participant, session, exercise, attempt and artifact identity. See manifest.json for artifact IDs, provenance, sizes, SHA-256, timestamps and archive paths. Select fewer sessions or download individually if the bundle exceeds 500 artifacts or 256 MiB. Any corrupt/missing artifact fails the entire export rather than silently dropping it.
6. In labs/GHDE-APPSEC-001/correction/, put a test reference file such as solution.txt. Refresh Learning to view it. Select the intended participants and the specific correction checkboxes, click **Release selected corrections**, and confirm. Only selected sessions receive the file. Verify ls -l /opt/correction on p1, and verify it is absent on unselected p2. Reference files changed after the preview cause refusal and require refresh/reconfirmation.
7. Refresh the participant history to see correction publication, timestamp, file names and status. A correction release is irreversible once disclosed; the history does not assert that a participant still has the same container after reprovisioning. Previously collected data remain available in the dashboard after Destroy.

## Architecture / safety boundaries

- Application service is composed from existing learning, collection, correction and artifact stores. No arbitrary client-provided filesystem paths or arbitrary runtime commands. Manifest-defined collectors remain generic.
- GROUP/LAB/session selections and correction SHA-256 are checked again at execution. The existing per-session lifecycle and learning locks remain in use. Operations are serialized and their recent job status is process-local; attempts/events/artifacts and correction history persist in SQLite.
- File downloads are verified using the existing immutable artifact store and served as attachments, never rendered as trusted HTML. Temporary exports are deleted after response. Artifacts from participants are untrusted: evaluate them safely offline, do not automatically execute.
- Export creates a bounded ZIP in temporary storage; group exports contain nested ZIPs (directory snapshots), not automatically extracted files. No persistent export job or remote tenant authentication is introduced.
- Configuration is unchanged for the upcoming evaluation engine, Moodle adapter and different storage/runtime implementations. Public Internet deployment, tenant authorization, quotas beyond the local limits, automatic assessment, participant submission, and DHCP/DNS configuration are separate work.

## Validation

Automated tests use real SQLite/file artifact stores and simulated Docker/runtime capture. Real Docker Desktop/Windows acceptance and LAN connectivity remain to be tested on site.

The full unit suite passed (219 tests). Chromium smoke testing with a simulated runtime also passed for participant selection, collection, history, individual/group download and correction publication.
