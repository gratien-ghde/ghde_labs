"""Reuse the existing lifecycle engine; no second Docker implementation."""
from dataclasses import asdict
from ...storage import SessionRepository
from ...session_manager import SessionManager
from ...validation import CatalogManager, ValidationError
from ...docker_backend import DockerBackend, project_name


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

    def diagnostics(self, session_id, service):
        with self.repo.operation_lock():
            session = self.repo.get_session(session_id)
            details = self.repo.resources(session_id)
            if session.backend != 'docker' or details.get('project') != project_name(session):
                raise ValidationError('No tracked Docker project for this session')
            lab = self.catalog.list().get(session.lab_id)
            if not lab or lab.version != session.lab_version:
                raise ValidationError('Assigned lab version unavailable')
            return DockerBackend(lab).diagnostics(session, service)
