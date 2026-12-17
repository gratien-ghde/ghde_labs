"""SQLite adapter for the application session read port."""
from pathlib import Path
from typing import Mapping

from ...storage import SessionRepository


class SQLiteSessionReadAdapter:
    def __init__(self, database_path: Path):
        self._repository = SessionRepository(database_path)

    def list_sessions(self):
        withdrawn=self._repository.withdrawn_ids()
        return [s for s in self._repository.list_sessions() if s.id not in withdrawn]

    def counts(self):
        counts=self._repository.counts()
        counts["sessions"]-=len(self._repository.withdrawn_ids())
        return counts

    def list_session_resources(self) -> Mapping[str, Mapping[str, object]]:
        return self._repository.list_session_resources()
