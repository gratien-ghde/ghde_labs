"""Local session lifecycle orchestration with persistent state and explicit recovery."""
from dataclasses import asdict

from .docker_backend import DockerBackend, project_name
from .models import SessionState as S
from .validation import ValidationError


class SessionManager:
    def __init__(self, repo, catalog, backend_factory=DockerBackend):
        self.repo, self.catalog, self.backend_factory = repo, catalog, backend_factory

    def execute(self, action, session_id, *, expected_states=None):
        with self.repo.operation_lock():
            session = self.repo.get_session(session_id)
            if expected_states is not None and session.state.value not in expected_states:
                raise ValidationError(f"Session state changed to {session.state.value}; refresh before retrying")
            details = self.repo.resources(session_id)
            if action in ('inspect', 'access') and not details.get('config_sha256'):
                return {'session': asdict(session), 'resources': details, 'observed': None, 'access': []}
            if session.backend != 'docker':
                raise ValidationError('Unsupported backend in this sprint')
            lab = self.catalog.get(session.lab_id)
            if not lab or lab.version != session.lab_version:
                raise ValidationError('Assigned lab version unavailable; restore it first')
            backend = self.backend_factory(lab)
            if action == 'destroy' and not details.get('config_sha256'):
                self.repo.update_session(session_id, S.DESTROYED, {})
                return {'id': session_id, 'state': S.DESTROYED.value, 'resources': {}}
            if action not in ('inspect', 'access', 'provision', 'start', 'stop', 'reset', 'destroy'):
                raise ValidationError('Unknown lifecycle action')
            if session.state == S.DESTROYED and action not in ('inspect', 'access', 'provision', 'destroy'):
                raise ValidationError('Destroyed session: provision it again first')
            if not details.get('config_sha256') and action in ('start', 'stop', 'reset'):
                raise ValidationError('Provision the session first')
            digest, services = backend.validate(session)
            if details.get('config_sha256') not in (None, digest):
                raise ValidationError('Compose configuration changed; restore the deployed configuration before lifecycle operations')
            if action in ('inspect', 'access'):
                observed = backend.inspect(session)
                access = backend.access(session)['access'] if self.running(observed, services) else []
                return {'session': asdict(session), 'resources': details, 'observed': observed, 'access': access}
            if action == 'destroy' and session.state == S.DESTROYED:
                return {'id': session_id, 'state': S.DESTROYED.value, 'resources': {}}
            transition = {'provision': S.PROVISIONING, 'start': S.PROVISIONING, 'stop': S.PROVISIONING,
                          'reset': S.RESETTING, 'destroy': S.DESTROYING}[action]
            details = {'project': project_name(session), 'config_sha256': digest, 'access': []}
            self.repo.update_session(session_id, transition, details)
            try:
                if action == 'provision':
                    if not self.running(backend.inspect(session), services):
                        backend.provision(session, lab)
                elif action == 'start': backend.start(session)
                elif action == 'stop': backend.stop(session)
                elif action == 'reset': backend.reset(session, lab)
                else: backend.destroy(session)
                observed = backend.inspect(session)
                if action == 'destroy':
                    if observed['containers'] or observed['networks'] or observed['volumes']:
                        raise ValidationError('Session resources remain after destroy')
                    state, details = S.DESTROYED, {}
                elif action == 'stop':
                    if ({c['service'] for c in observed['containers']} != services
                            or any(c['state'] not in ('exited', 'created') for c in observed['containers'])):
                        raise ValidationError('Some containers are not stopped')
                    state = S.STOPPED
                    details['observed'] = observed
                else:
                    if not self.running(observed, services):
                        raise ValidationError('Some expected services are not running/healthy')
                    details.update(backend.access(session))
                    details['observed'] = observed
                    state = S.RUNNING
                self.repo.update_session(session_id, state, details)
            except Exception as exc:
                details['last_error'] = str(exc)
                self.repo.update_session(session_id, S.ERROR, details)
                raise
            return {'id': session_id, 'state': state.value, 'resources': details}

    @staticmethod
    def running(observed, services):
        rows = observed['containers']
        return (len(rows) == len(services) and {c['service'] for c in rows} == services
                and all(c['state'] == 'running' and c['health'] in (None, 'healthy') for c in rows))
