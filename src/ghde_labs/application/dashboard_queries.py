"""Read-only dashboard queries, expressed entirely through application ports."""
from collections import Counter
from typing import Any

from .ports import LabCatalogPort, RuntimeObservationPort, SessionReadPort


class DashboardQueries:
    """Build dashboard read models without knowing HTTP, SQLite, or Docker APIs."""

    def __init__(
        self,
        catalog: LabCatalogPort,
        sessions: SessionReadPort,
        runtime: RuntimeObservationPort,
    ):
        self._catalog = catalog
        self._sessions = sessions
        self._runtime = runtime

    def overview(self) -> dict[str, Any]:
        labs = self._catalog.list_labs()
        sessions = list(self._sessions.list_sessions())
        counts = dict(self._sessions.counts())
        resources_by_session = self._sessions.list_session_resources()
        snapshot = self._runtime.snapshot()

        persisted_states = Counter(session.state.value for session in sessions)
        observations = {
            session.id: self._observe_session(
                session.state.value,
                resources_by_session.get(session.id, {}),
                snapshot,
            )
            for session in sessions
        }
        live_running = sum(item["state"] == "RUNNING" for item in observations.values())
        mismatches = sum(item["mismatch"] for item in observations.values())

        recent = sorted(sessions, key=lambda item: item.created_at, reverse=True)[:8]
        recent_sessions = [
            {
                "id": session.id,
                "group_id": session.group_id,
                "participant_id": session.participant_id,
                "lab_id": session.lab_id,
                "lab_version": session.lab_version,
                "state": session.state.value,
                "persisted_state": session.state.value,
                "runtime_state": observations[session.id]["state"],
                "state_mismatch": observations[session.id]["mismatch"],
                "runtime_containers": observations[session.id]["containers"],
                "created_at": session.created_at,
            }
            for session in recent
        ]

        return {
            "stats": {
                "labs": len(labs),
                "groups": counts.get("groups", 0),
                "participants": counts.get("participants", 0),
                "sessions": counts.get("sessions", len(sessions)),
                # `running` now means observed live Docker state, never the SQLite state.
                "running": live_running if snapshot.containers_available else None,
                "persisted_running": persisted_states.get("RUNNING", 0),
                "errors": persisted_states.get("ERROR", 0),
                "mismatches": mismatches if snapshot.containers_available else None,
            },
            "state_counts": dict(persisted_states),
            "recent_sessions": recent_sessions,
            "docker": {
                "available": snapshot.engine_available,
                "version": snapshot.engine_version,
                "containers_available": snapshot.containers_available,
                "observed_at": snapshot.observed_at,
                "error": snapshot.error,
            },
            "data_sources": {
                "catalog": "CONFIGURED",
                "database": "PERSISTED",
                "runtime": "LIVE" if snapshot.containers_available else "UNAVAILABLE",
            },
        }

    def list_labs(self) -> list[dict[str, Any]]:
        rows = []
        for lab in self._catalog.list_labs():
            rows.append(
                {
                    "id": lab.id,
                    "version": lab.version,
                    "title": lab.title,
                    "status": lab.status,
                    "runtime": lab.runtime,
                    "compose_present": lab.compose_present,
                    "compose_state": "AVAILABLE" if lab.compose_present else "MISSING",
                    "compose_relative": lab.compose_relative,
                    "access": list(lab.access),
                    "source": "CONFIGURED",
                }
            )
        return rows

    def health(self) -> dict[str, Any]:
        labs = self._catalog.list_labs()
        counts = self._sessions.counts()
        return {"status": "ok", "labs": len(labs), "sessions": counts.get("sessions", 0)}

    @staticmethod
    def _observe_session(persisted_state: str, resources: dict, snapshot) -> dict[str, Any]:
        project = resources.get("project")
        if not project and persisted_state == "NEW":
            runtime_state = "NOT_PROVISIONED"
            containers = []
        elif not project and persisted_state == "DESTROYED":
            # Destroy clears persisted resource references; absence is not re-probed
            # by guessing backend-specific project names.
            runtime_state = "NOT_TRACKED"
            containers = []
        elif not snapshot.engine_available or not snapshot.containers_available:
            runtime_state = "UNKNOWN"
            containers = []
        elif not project:
            runtime_state = "UNKNOWN"
            containers = []
        else:
            matches = [container for container in snapshot.containers if container.project == project]
            containers = [
                {"service": item.service, "state": item.state, "status": item.status}
                for item in matches
            ]
            if not matches:
                runtime_state = "MISSING"
            elif any(item.state == "running" and "unhealthy" in item.status.lower() for item in matches):
                runtime_state = "UNHEALTHY"
            elif all(item.state == "running" for item in matches):
                runtime_state = "RUNNING"
            elif any(item.state == "running" for item in matches):
                runtime_state = "PARTIAL"
            else:
                runtime_state = "STOPPED"

        mismatch = False
        if runtime_state == "UNKNOWN":
            mismatch = False
        elif persisted_state == "RUNNING":
            mismatch = runtime_state != "RUNNING"
        elif persisted_state == "STOPPED":
            mismatch = runtime_state not in ("STOPPED", "UNKNOWN")
        elif persisted_state == "DESTROYED":
            mismatch = runtime_state not in ("NOT_TRACKED", "UNKNOWN")
        elif persisted_state == "NEW":
            mismatch = runtime_state not in ("NOT_PROVISIONED", "UNKNOWN")

        return {"state": runtime_state, "mismatch": mismatch, "containers": containers}
