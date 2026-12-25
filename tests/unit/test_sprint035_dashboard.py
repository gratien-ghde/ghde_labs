"""Tests for the private dashboard HTTP adapter."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from ghde_labs.cli import main
from ghde_labs.application.ports import RuntimeSnapshot
from ghde_labs.infrastructure.adapters.docker_runtime import DockerRuntimeAdapter
from ghde_labs.models import SessionState
from ghde_labs.storage import SessionRepository
from ghde_labs.validation import CatalogManager, ParticipantManager
from ghde_labs.web.app import create_app
from ghde_labs.wiring import build_dashboard_queries


ROOT = Path(__file__).resolve().parents[2]


def unavailable_snapshot():
    return RuntimeSnapshot(False, None, False, (), "2026-12-14T00:00:00+00:00", "not available")


def available_snapshot(version="test-engine", containers=()):
    return RuntimeSnapshot(True, version, True, tuple(containers), "2026-12-14T00:00:00+00:00")


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / "schemas", self.root / "schemas")
        shutil.copytree(ROOT / "labs", self.root / "labs")
        shutil.copytree(ROOT / "config", self.root / "config")
        self.app = create_app(build_dashboard_queries(self.root))
        self.client = TestClient(self.app, base_url="http://127.0.0.1")

    def _import_demo_group(self):
        catalog = CatalogManager(self.root).list()
        spec = ParticipantManager(self.root).load(
            self.root / "config" / "sprint03-demo.example.json", catalog
        )
        repo = SessionRepository(self.root / "runtime" / "ghde-labs.sqlite3")
        repo.import_group(spec, catalog)
        return repo

    def test_dashboard_home_renders(self):
        with patch.object(DockerRuntimeAdapter, "snapshot", return_value=available_snapshot()):
            response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("GHDE-LABS", response.text)
        self.assertIn("Vue d’ensemble", response.text)
        self.assertIn("test-engine", response.text)
        self.assertIn("Observation ponctuelle", response.text)
        self.assertIn("CONFIGURÉ", response.text)
        self.assertIn("PERSISTÉ", response.text)
        self.assertIn("EN DIRECT", response.text)

    def test_dashboard_shows_empty_database_counts(self):
        with patch.object(DockerRuntimeAdapter, "snapshot", return_value=unavailable_snapshot()):
            response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Aucune session pour le moment", response.text)
        self.assertIn("Docker Engine non détecté", response.text)

    def test_labs_page_lists_catalog(self):
        response = self.client.get("/labs")
        self.assertEqual(response.status_code, 200)
        self.assertIn("GHDE-OT-001", response.text)
        self.assertIn("GHDE-APPSEC-001", response.text)

    def test_api_labs_returns_manifest_summary(self):
        response = self.client.get("/api/labs")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data["labs"]), 2)
        ot = next(item for item in data["labs"] if item["id"] == "GHDE-OT-001")
        self.assertTrue(ot["compose_present"])
        self.assertEqual(ot["access"][0]["port"], 7681)
        self.assertEqual(ot["source"], "CONFIGURED")

    def test_versioned_api_endpoints_are_available(self):
        self.assertEqual(self.client.get("/api/v1/overview").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/labs").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/health").status_code, 200)

    def test_api_overview_returns_counts_and_states(self):
        with patch.object(DockerRuntimeAdapter, "snapshot", return_value=unavailable_snapshot()):
            response = self.client.get("/api/overview")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["stats"]["labs"], 2)
        self.assertEqual(data["stats"]["groups"], 0)
        self.assertEqual(data["stats"]["sessions"], 0)
        self.assertEqual(data["recent_sessions"], [])
        self.assertEqual(data["data_sources"]["catalog"], "CONFIGURED")
        self.assertEqual(data["data_sources"]["database"], "PERSISTED")

    def test_dashboard_renders_persisted_sessions(self):
        self._import_demo_group()
        with patch.object(DockerRuntimeAdapter, "snapshot", return_value=unavailable_snapshot()):
            response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("s03-demo01", response.text)
        self.assertIn("GHDE-OT-001", response.text)
        self.assertIn("NON PROVISIONNÉE", response.text)

    def test_api_overview_serializes_persisted_sessions(self):
        self._import_demo_group()
        with patch.object(DockerRuntimeAdapter, "snapshot", return_value=available_snapshot()):
            response = self.client.get("/api/v1/overview")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["stats"]["sessions"], 2)
        self.assertEqual(len(data["recent_sessions"]), 2)
        self.assertEqual(data["recent_sessions"][0]["state"], "NEW")
        self.assertEqual(data["recent_sessions"][0]["persisted_state"], "NEW")

    def test_runtime_mismatch_is_reported_without_mutating_sqlite(self):
        repo = self._import_demo_group()
        session = repo.list_sessions()[0]
        repo.update_session(session.id, SessionState.RUNNING, {"project": "ghde-s-test-session"})

        with patch.object(DockerRuntimeAdapter, "snapshot", return_value=available_snapshot()):
            response = self.client.get("/api/v1/overview")

        row = next(item for item in response.json()["recent_sessions"] if item["id"] == session.id)
        self.assertEqual(row["persisted_state"], "RUNNING")
        self.assertEqual(row["runtime_state"], "MISSING")
        self.assertTrue(row["state_mismatch"])
        self.assertEqual(response.json()["stats"]["running"], 0)
        self.assertEqual(response.json()["stats"]["persisted_running"], 1)
        self.assertEqual(repo.get_session(session.id).state, SessionState.RUNNING)

    def test_health_checks_catalog_and_sqlite(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "labs": 2, "sessions": 0})

    def test_security_headers_are_present(self):
        response = self.client.get("/health")
        self.assertEqual(response.headers["x-frame-options"], "DENY")
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertIn("frame-ancestors 'none'", response.headers["content-security-policy"])

    def test_untrusted_host_is_rejected(self):
        response = self.client.get("/health", headers={"host": "example.org"})
        self.assertEqual(response.status_code, 400)

    def test_api_documentation_is_disabled(self):
        self.assertEqual(self.client.get("/docs").status_code, 404)
        self.assertEqual(self.client.get("/openapi.json").status_code, 404)

    def test_local_stylesheet_is_served(self):
        response = self.client.get("/static/css/dashboard.css")
        self.assertEqual(response.status_code, 200)
        self.assertIn("--bg:", response.text)

    def test_dashboard_cli_binds_to_loopback(self):
        with patch("uvicorn.run") as run:
            code = main(["--root", str(self.root), "dashboard", "--port", "8765"])
        self.assertEqual(code, 0)
        self.assertEqual(run.call_args.kwargs["host"], "127.0.0.1")
        self.assertEqual(run.call_args.kwargs["port"], 8765)
        self.assertFalse(run.call_args.kwargs["reload"])

    def test_dashboard_cli_rejects_invalid_port(self):
        code = main(["--root", str(self.root), "dashboard", "--port", "70000"])
        self.assertEqual(code, 1)

    def test_invalid_repository_root_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "schemas/.*labs/"):
            build_dashboard_queries(self.root / "missing")


if __name__ == "__main__":
    unittest.main()
