"""Reuse the existing lifecycle engine; no second Docker implementation."""
from dataclasses import asdict
from ...storage import SessionRepository
from ...session_manager import SessionManager
from ...validation import CatalogManager


class LocalSessionManagementAdapter:
    def __init__(self, root):
        self.repo = SessionRepository(root / 'runtime/ghde-labs.sqlite3')
        self.catalog = CatalogManager(root)

    def list_sessions(self):
        resources = self.repo.list_session_resources()
        return [{**asdict(s), 'state': s.state.value,
                 'project': resources.get(s.id, {}).get('project'),
                 'last_error': resources.get(s.id, {}).get('last_error')}
                for s in self.repo.list_sessions()]

    def inspect(self, session_id):
        return SessionManager(self.repo, self.catalog.list()).execute('inspect', session_id)

    def execute(self, action, session_id, expected_states):
        return SessionManager(self.repo, self.catalog.list()).execute(action, session_id, expected_states=expected_states)
