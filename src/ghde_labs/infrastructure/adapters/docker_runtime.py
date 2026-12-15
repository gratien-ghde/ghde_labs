"""Read-only Docker Engine observation adapter.

This adapter only observes Docker. Lifecycle operations remain owned by the
existing DockerBackend/SessionManager application path.
"""
import json
import subprocess
from datetime import datetime, timezone
from typing import Callable, Sequence

from ...application.ports import RuntimeContainer, RuntimeSnapshot


class DockerRuntimeAdapter:
    def __init__(self, runner: Callable = subprocess.run):
        self._runner = runner

    def _execute(self, args: Sequence[str], timeout: int):
        return self._runner(
            list(args),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            shell=False,
        )

    def snapshot(self) -> RuntimeSnapshot:
        observed_at = datetime.now(timezone.utc).isoformat()
        try:
            engine = self._execute(
                ["docker", "info", "--format", "{{.ServerVersion}}"], timeout=5
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return RuntimeSnapshot(False, None, False, (), observed_at, str(exc))

        if engine.returncode != 0:
            error = (engine.stderr or "Docker Engine is unavailable").strip()[-1000:]
            return RuntimeSnapshot(False, None, False, (), observed_at, error)

        version = engine.stdout.strip() or None
        try:
            result = self._execute(
                [
                    "docker", "ps", "-a", "--filter", "label=com.docker.compose.project",
                    "--format", "{{json .}}",
                ],
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return RuntimeSnapshot(True, version, False, (), observed_at, str(exc))

        if result.returncode != 0:
            error = (result.stderr or "Docker container inspection failed").strip()[-1000:]
            return RuntimeSnapshot(True, version, False, (), observed_at, error)

        containers = []
        try:
            for line in result.stdout.splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                labels = self._parse_labels(row.get("Labels", ""))
                project = labels.get("com.docker.compose.project")
                if not project:
                    continue
                containers.append(
                    RuntimeContainer(
                        project=project,
                        service=labels.get("com.docker.compose.service"),
                        state=str(row.get("State", "unknown")).lower(),
                        status=str(row.get("Status", "")),
                    )
                )
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            return RuntimeSnapshot(True, version, False, (), observed_at, f"Invalid Docker response: {exc}")

        return RuntimeSnapshot(True, version, True, tuple(containers), observed_at)

    @staticmethod
    def _parse_labels(value: str) -> dict[str, str]:
        labels = {}
        for item in str(value or "").split(","):
            key, separator, label_value = item.partition("=")
            if separator:
                labels[key.strip()] = label_value.strip()
        return labels
