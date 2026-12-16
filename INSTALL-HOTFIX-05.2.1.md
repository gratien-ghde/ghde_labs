# Sprint 05.2.1 — Windows hotfix

Apply only on top of Sprint 05.2.1 (Workspace & Corrections). This patch does not change the Compose configuration, images, database schema, local deployment profile, session state or participant data.

## Windows installation

Stop the Dashboard and participant portal before updating. From the existing GHDE-Labs project root:

```powershell
Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\ghde_labs-sprint05.2.1-windows-hotfix.zip" -DestinationPath (Get-Location).Path -Force
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -e '.[test]'
& $py -m pip check
& $py -m unittest discover -s tests/unit -v
```

The WebSocket dependency (`websockets>=15,<17`) was already listed in `pyproject.toml`; reinstalling the editable package updates the existing environment. If the machine requires an HTTP proxy, use the same pip proxy option as during initial installation.

The corrected publisher does not use Windows `chmod` to determine the permissions of Linux correction files. It writes one regular TAR entry per file with mode `0644` and root ownership, then sends the binary stream to Docker. The same path is used for both Windows and Linux hosts and for running or stopped workstations. The unit test verifies actual TAR metadata rather than Windows host file attributes.

No image rebuild or session reprovision is required for this hotfix alone. If the original Sprint 05.2.1 image and Compose migration has not yet been applied, complete that separately using `INSTALL-SPRINT-05.2.1.md`.

## Functional verification

Use a disposable participant session and publish a test correction using `learning correction-release --session-id <SESSION_ID> --yes`. Then in that participant's workstation:

```bash
ls -l /opt/correction
stat -c '%a %U:%G %n' /opt/correction/*
```

Expected for each published file: mode `644`, owner `root:root`. The non-root participant can read it but cannot modify or execute it directly. Verify a second participant's correction directory remains unchanged. Files already disclosed before this patch are not retroactively modified; publish them again if needed. If the session is stopped, check the file after starting the session.

The Windows symlink tests may skip if Windows denies the creation of symlinks. Those skips do not indicate a failing test. The Starlette/httpx deprecation warning is separate from the missing `websockets` error.
