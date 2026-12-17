"""Local session lifecycle orchestration with persistent state and explicit recovery."""
from contextlib import nullcontext
from dataclasses import asdict
from datetime import datetime, timezone

from .docker_backend import DockerBackend, project_name
from .models import SessionState as S
from .validation import ValidationError


class SessionManager:
    def __init__(self, repo, catalog, backend_factory=DockerBackend):
        self.repo, self.catalog, self.backend_factory = repo, catalog, backend_factory

    def execute(self, action, session_id, *, expected_states=None):
        # Observations never change Docker or the database. Holding the exclusive
        # lifecycle lock here makes gateway checks contend with evidence collection
        # every few seconds. Keep all mutations and collections serialized.
        observing = action in ('inspect', 'access')
        with (nullcontext() if observing else self.repo.operation_lock()):
            session = self.repo.get_session(session_id)
            if not observing and self.repo.is_withdrawn(session_id):
                raise ValidationError("Lab assignment withdrawn; restore it before lifecycle operations")
            if expected_states is not None and session.state.value not in expected_states:
                raise ValidationError(f"Session state changed to {session.state.value}; refresh before retrying")
            details = self.repo.resources(session_id)
            if session.backend != 'docker':
                raise ValidationError('Unsupported backend in this sprint')
            if action not in ('inspect', 'access', 'provision', 'start', 'stop', 'reset', 'destroy', 'reprovision'):
                raise ValidationError('Unknown lifecycle action')

            lab = self.catalog.get(session.lab_id)
            if not lab:
                raise ValidationError(f'Assigned lab unavailable: {session.lab_id}')
            backend = self.backend_factory(lab)
            expected_project = project_name(session)
            recorded_project = details.get('project')
            if recorded_project not in (None, expected_project):
                raise ValidationError('Persisted Docker project does not match this session identity')

            # Observation is deliberately independent of the current Compose definition.
            if action in ('inspect', 'access'):
                if not details.get('config_sha256') and not recorded_project:
                    return {'session': asdict(session), 'resources': details, 'observed': None,
                            'access': [], 'configuration_matches': None, 'configuration_error': None}
                observed = backend.inspect_project(session)
                access = []
                config_matches = False
                config_error = None
                if lab.version != session.lab_version:
                    config_error = 'Assigned lab version unavailable; current catalogue version differs from the pinned session version'
                else:
                    try:
                        digest, services = backend.validate(session)
                        if details.get('config_sha256') != digest:
                            config_error = 'Compose configuration changed; reprovision the session to deploy the current configuration'
                        else:
                            config_matches = True
                            if session.state == S.RUNNING and self.running(observed, services):
                                access = backend.access(session)['access']
                    except ValidationError as exc:
                        config_error = str(exc)
                # An observation is not a transaction with Docker. Fail closed if
                # a lifecycle mutation changed the persisted state or deployment
                # during the live read. The gateway also rechecks its grant/target.
                current = self.repo.get_session(session_id)
                current_details = self.repo.resources(session_id)
                if current != session or current_details != details:
                    return {'session': asdict(current), 'resources': current_details, 'observed': None,
                            'access': [], 'configuration_matches': None,
                            'configuration_error': 'Session changed during inspection; refresh'}
                return {'session': asdict(session), 'resources': details, 'observed': observed,
                        'access': access, 'configuration_matches': config_matches,
                        'configuration_error': config_error}

            if action == 'destroy':
                # A completed destroy is idempotent and needs no live Docker daemon.
                if session.state == S.DESTROYED and not details:
                    return {'id': session_id, 'state': S.DESTROYED.value, 'resources': {}}
                # Cleanup is label-based and does not depend on the deployed Compose file/hash.
                working = {**details, 'project': expected_project, 'access': []}
                self.repo.update_session(session_id, S.DESTROYING, working)
                try:
                    backend.destroy_project(session)
                    observed = backend.inspect_project(session)
                    if observed['containers'] or observed['networks'] or observed['volumes']:
                        raise ValidationError('Session resources remain after destroy')
                    state, final_details = S.DESTROYED, {}
                    self.repo.update_session(session_id, state, final_details)
                except Exception as exc:
                    working['last_error'] = str(exc)
                    self.repo.update_session(session_id, S.ERROR, working)
                    raise
                return {'id': session_id, 'state': state.value, 'resources': final_details}

            if action == 'reprovision':
                # Validate and preflight all images BEFORE deleting the participant's old environment.
                if lab.version != session.lab_version:
                    raise ValidationError('Assigned lab version unavailable; explicit lab upgrade required')
                digest, services = backend.validate(session)
                backend.ensure_images_exist(session)
                pending = {**details, 'project': expected_project, 'access': [],
                           'pending_config_sha256': digest}
                self.repo.update_session(session_id, S.RESETTING, pending)
                try:
                    backend.destroy_project(session)
                    cleaned = backend.inspect_project(session)
                    if cleaned['containers'] or cleaned['networks'] or cleaned['volumes']:
                        raise ValidationError('Old session resources remain after cleanup')
                    backend.provision(session, lab)
                    observed = backend.inspect_project(session)
                    if not self.running(observed, services):
                        raise ValidationError('Some expected services are not running/healthy after reprovision')
                    final_details = {
                        'project': expected_project,
                        'config_sha256': digest,
                        'access': backend.access(session)['access'],
                        'observed': observed,
                        'last_reprovisioned_at': datetime.now(timezone.utc).isoformat(),
                    }
                    state = S.RUNNING
                    self.repo.update_session(session_id, state, final_details)
                except Exception as exc:
                    pending['last_error'] = str(exc)
                    try:
                        pending['observed'] = backend.inspect_project(session)
                    except Exception:
                        pass
                    self.repo.update_session(session_id, S.ERROR, pending)
                    raise
                return {'id': session_id, 'state': state.value, 'resources': final_details,
                        'reprovisioned': True}

            if lab.version != session.lab_version:
                raise ValidationError('Assigned lab version unavailable; restore it first')
            if session.state == S.DESTROYED and action not in ('inspect', 'access', 'provision'):
                raise ValidationError('Destroyed session: provision it again first')
            if not details.get('config_sha256') and action in ('start', 'stop', 'reset'):
                raise ValidationError('Provision the session first')

            digest, services = backend.validate(session)
            if details.get('config_sha256') not in (None, digest):
                raise ValidationError('Compose configuration changed; use reprovision to deploy the current configuration')

            transition = {'provision': S.PROVISIONING, 'start': S.PROVISIONING, 'stop': S.PROVISIONING,
                          'reset': S.RESETTING}[action]
            working = {'project': expected_project, 'config_sha256': digest, 'access': []}
            self.repo.update_session(session_id, transition, working)
            try:
                if action == 'provision':
                    if not self.running(backend.inspect_project(session), services):
                        backend.provision(session, lab)
                elif action == 'start':
                    backend.start(session)
                elif action == 'stop':
                    backend.stop(session)
                elif action == 'reset':
                    backend.reset(session, lab)
                observed = backend.inspect_project(session)
                if action == 'stop':
                    if ({c['service'] for c in observed['containers']} != services
                            or any(c['state'] not in ('exited', 'created') for c in observed['containers'])):
                        raise ValidationError('Some containers are not stopped')
                    state = S.STOPPED
                    working['observed'] = observed
                else:
                    if not self.running(observed, services):
                        raise ValidationError('Some expected services are not running/healthy')
                    working.update(backend.access(session))
                    working['observed'] = observed
                    state = S.RUNNING
                self.repo.update_session(session_id, state, working)
            except Exception as exc:
                working['last_error'] = str(exc)
                self.repo.update_session(session_id, S.ERROR, working)
                raise
            return {'id': session_id, 'state': state.value, 'resources': working}

    @staticmethod
    def running(observed, services):
        rows = observed['containers']
        return (len(rows) == len(services) and {c['service'] for c in rows} == services
                and all(c['state'] == 'running' and c['health'] in (None, 'healthy') for c in rows))
