"""Unit tests for dashboard application queries and runtime observations."""
import subprocess
import unittest
from dataclasses import dataclass
from unittest.mock import patch

from ghde_labs.application.dashboard_queries import DashboardQueries
from ghde_labs.application.ports import RuntimeContainer, RuntimeSnapshot
from ghde_labs.infrastructure.adapters.docker_runtime import DockerRuntimeAdapter
from ghde_labs.application.ports import LabCatalogItem
from ghde_labs.models import Session, SessionState


class FakeCatalog:
    def __init__(self, labs):
        self.labs = labs

    def list_labs(self):
        return self.labs


class FakeSessions:
    def __init__(self, sessions, resources=None):
        self.sessions = sessions
        self.resource_rows = resources or {}

    def list_sessions(self):
        return self.sessions

    def counts(self):
        return {"groups": 1, "participants": len(self.sessions), "sessions": len(self.sessions)}

    def list_session_resources(self):
        return self.resource_rows


class FakeRuntime:
    def __init__(self, snapshot):
        self.value = snapshot

    def snapshot(self):
        return self.value


class DashboardApplicationTests(unittest.TestCase):
    def test_catalogue_query_uses_port_dto_not_filesystem_paths(self):
        catalog_item = LabCatalogItem(
            id="GHDE-OT-001", version="0.1.0", title="OT", status="planned",
            runtime="docker-compose", compose_present=True,
            compose_relative="labs/GHDE-OT-001/compose.yaml", access=(),
        )
        service = DashboardQueries(FakeCatalog((catalog_item,)), FakeSessions([]),
                                   FakeRuntime(RuntimeSnapshot(False, None, False, (), "now")))
        row = service.list_labs()[0]
        self.assertEqual(row["compose_state"], "AVAILABLE")
        self.assertEqual(row["compose_relative"], "labs/GHDE-OT-001/compose.yaml")

    def test_running_sqlite_state_is_compared_to_live_docker_state(self):
        session = Session(
            "s-1", "g-1", "p-1", "GHDE-OT-001", "0.1.0", "docker",
            SessionState.RUNNING, "2026-12-14T10:00:00+00:00",
        )
        snapshot = RuntimeSnapshot(
            True, "28.1.1", True,
            (RuntimeContainer("ghde-project-1", "workstation", "exited", "Exited (0)"),),
            "2026-12-14T10:01:00+00:00",
        )
        service = DashboardQueries(
            FakeCatalog(()),
            FakeSessions([session], {"s-1": {"project": "ghde-project-1"}}),
            FakeRuntime(snapshot),
        )

        result = service.overview()
        row = result["recent_sessions"][0]
        self.assertEqual(row["persisted_state"], "RUNNING")
        self.assertEqual(row["runtime_state"], "STOPPED")
        self.assertTrue(row["state_mismatch"])
        self.assertEqual(result["stats"]["running"], 0)
        self.assertEqual(result["stats"]["persisted_running"], 1)

    def test_runtime_unavailable_is_unknown_not_a_false_stopped_state(self):
        session = Session(
            "s-2", "g-1", "p-2", "GHDE-OT-001", "0.1.0", "docker",
            SessionState.RUNNING, "2026-12-14T10:00:00+00:00",
        )
        snapshot = RuntimeSnapshot(False, None, False, (), "2026-12-14T10:01:00+00:00", "offline")
        service = DashboardQueries(
            FakeCatalog(()), FakeSessions([session], {"s-2": {"project": "ghde-project-2"}}),
            FakeRuntime(snapshot),
        )
        row = service.overview()["recent_sessions"][0]
        self.assertEqual(row["runtime_state"], "UNKNOWN")
        self.assertFalse(row["state_mismatch"])

    def test_new_session_is_not_provisioned(self):
        session = Session(
            "s-3", "g-1", "p-3", "GHDE-OT-001", "0.1.0", "docker",
            SessionState.NEW, "2026-12-14T10:00:00+00:00",
        )
        snapshot = RuntimeSnapshot(True, "28.1.1", True, (), "2026-12-14T10:01:00+00:00")
        service = DashboardQueries(FakeCatalog(()), FakeSessions([session]), FakeRuntime(snapshot))
        row = service.overview()["recent_sessions"][0]
        self.assertEqual(row["runtime_state"], "NOT_PROVISIONED")
        self.assertFalse(row["state_mismatch"])


class DockerRuntimeAdapterTests(unittest.TestCase):
    def test_snapshot_parses_compose_project_and_service_labels(self):
        outputs = [
            subprocess.CompletedProcess([], 0, "28.1.1\n", ""),
            subprocess.CompletedProcess(
                [], 0,
                '{"ID":"abc","Names":"workstation-1","State":"running",'
                '"Status":"Up 20 seconds (healthy)",'
                '"Labels":"com.docker.compose.project=ghde-s-123,com.docker.compose.service=workstation"}\n',
                "",
            ),
        ]
        runner = lambda *args, **kwargs: outputs.pop(0)
        snapshot = DockerRuntimeAdapter(runner=runner).snapshot()
        self.assertTrue(snapshot.engine_available)
        self.assertTrue(snapshot.containers_available)
        self.assertEqual(snapshot.engine_version, "28.1.1")
        self.assertEqual(snapshot.containers[0].project, "ghde-s-123")
        self.assertEqual(snapshot.containers[0].service, "workstation")
        self.assertEqual(snapshot.containers[0].state, "running")

    def test_snapshot_reports_engine_unavailable(self):
        runner = lambda *args, **kwargs: subprocess.CompletedProcess(
            [], 1, "", "Cannot connect to the Docker daemon"
        )
        snapshot = DockerRuntimeAdapter(runner=runner).snapshot()
        self.assertFalse(snapshot.engine_available)
        self.assertFalse(snapshot.containers_available)
        self.assertIn("Docker daemon", snapshot.error)

    def test_malformed_container_response_is_not_reported_as_empty_success(self):
        outputs = [
            subprocess.CompletedProcess([], 0, "28.1.1\n", ""),
            subprocess.CompletedProcess([], 0, "not-json\n", ""),
        ]
        runner = lambda *args, **kwargs: outputs.pop(0)
        snapshot = DockerRuntimeAdapter(runner=runner).snapshot()
        self.assertTrue(snapshot.engine_available)
        self.assertFalse(snapshot.containers_available)
        self.assertIn("Invalid Docker response", snapshot.error)


if __name__ == "__main__":
    unittest.main()
