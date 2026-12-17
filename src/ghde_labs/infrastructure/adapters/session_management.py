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
        withdrawn = self.repo.withdrawn_ids()
        return [{**asdict(s), 'state': s.state.value,
                 'project': resources.get(s.id, {}).get('project'),
                 'last_error': resources.get(s.id, {}).get('last_error')}
                for s in self.repo.list_sessions() if s.id not in withdrawn]

    def inspect(self, session_id):
        return SessionManager(self.repo, self.catalog.list()).execute('inspect', session_id)

    def gateway_access(self, session_id):
        from ...models import SessionState
        import sqlite3
        try:
            session, details = self.repo.read_deployment(session_id)
        except sqlite3.Error as exc:
            raise ValidationError('Environment unavailable') from exc
        if (session.state != SessionState.RUNNING or session.backend != 'docker'
                or details.get('project') != project_name(session) or not details.get('config_sha256')):
            raise ValidationError('Environment unavailable')
        # No catalogue revalidation on the hot path: only read the deployed
        # project. Launch still performs full validation against Compose.
        lab = self.catalog.list().get(session.lab_id)
        if not lab or lab.version != session.lab_version:
            raise ValidationError('Assigned lab version unavailable')
        access = DockerBackend(lab).verify_gateway_access(session, details)
        try:
            unchanged = self.repo.read_deployment(session_id) == (session, details)
        except sqlite3.Error as exc:
            raise ValidationError('Environment unavailable') from exc
        if not unchanged:
            raise ValidationError('Environment changed')
        return access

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
