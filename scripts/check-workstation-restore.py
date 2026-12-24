"""Run ONLY in a disposable container with --entrypoint python3 -.

Fails before making changes if the image already contains a workspace.
Exercises the real atomic exchange on the image's container filesystem.
"""
import io
import os
import sys
from pathlib import Path
from zipfile import ZipFile

if os.geteuid() == 0:
    raise SystemExit("FAIL: the workstation must run as student")
root = Path("/home/student/workspace")
if root.exists() or root.is_symlink():
    raise SystemExit("FAIL: workspace already exists; use a fresh disposable image/container")
sys.path.insert(0, "/opt/ghde/editor")
from server import Workspace, STANDARD_DIRS

root.mkdir()
for name in STANDARD_DIRS:
    (root / name).mkdir()
(root / "livrable/original.txt").write_text("original", encoding="utf-8")
w = Workspace(root)
for wrapped in (False, True):
    stream = io.BytesIO()
    prefix = "workspace/" if wrapped else ""
    with ZipFile(stream, "w") as z:
        if wrapped:
            z.writestr(prefix, b"")
        z.writestr(prefix + "projects/check.txt", "legacy" if wrapped else "direct")
    data = stream.getvalue()
    prior = w.inventory()
    preview = w.restore_archive(io.BytesIO(data), len(data))
    assert preview["status"] == "preview"
    assert w.inventory() == prior
    restored = w.restore_archive(
        io.BytesIO(data), len(data),
        expected_archive=preview["archive_sha256"],
        expected_revision=preview["workspace_revision"],
    )
    assert restored["status"] == "restored"
    assert (root / "projects/check.txt").read_text() == ("legacy" if wrapped else "direct")
    assert not (root / "livrable/original.txt").exists()
    assert all((root / d).is_dir() for d in STANDARD_DIRS)
    print("OK: atomic restore", "legacy" if wrapped else "direct")
print("PASS: workspace created in writable layer; both layouts restored twice")
