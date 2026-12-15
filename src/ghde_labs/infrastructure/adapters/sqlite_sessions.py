"""SQLite adapter for the application session read port."""
from pathlib import Path
from typing import Mapping

from ...storage import SessionRepository


class SQLiteSessionReadAdapter:
    def __init__(self, database_path: Path):
        self._repository = SessionRepository(database_path)

    def list_sessions(self):
        return self._repository.list_sessions()

    def counts(self):
        return self._repository.counts()

    def list_session_resources(self) -> Mapping[str, Mapping[str, object]]:
        return self._repository.list_session_resources()
