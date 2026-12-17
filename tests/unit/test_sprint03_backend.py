import json
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from ghde_labs.cli import main
from ghde_labs.docker_backend import DockerBackend, project_name, json_records
from ghde_labs.models import SessionState
from ghde_labs.session_manager import SessionManager
from ghde_labs.storage import SCHEMA, SessionRepository
from ghde_labs.validation import CatalogManager, ParticipantManager, ValidationError

ROOT = Path(__file__).resolve().parents[2]


class FakeDocker:
    """Command-level simulator; no Docker daemon or networking involved."""
    def __init__(self):
        self.projects = {}
        self.calls = []
        self.next_port = 49000
        self.fail_up = False
        self.bad_port = False
        self.changed = False
        self.shared = False
        self.image_missing = False
        self.build_calls = []
        self.images = {'ghde-terminal:0.2.0-dev', 'another-image'}
        self.wrong_container_owner = False

    def __call__(self, args, cwd):
        self.calls.append(args)
        if args[:3] == ['docker', 'ps', '-aq']:
            project = args[4].split('=', 2)[-1]
            data = self.projects.get(project)
            return project if data and data.get('containers', True) else ''
        if args[:3] == ['docker', 'container', 'inspect']:
            ids = [value for value in args[3:] if value != '--']
            rows = []
            for cid in ids:
                project = next((p for p, data in self.projects.items()
                                if data.get('container_id', p) == cid), None)
                if project is None:
                    continue
                data = self.projects[project]
                state = data['state']
                owner = 'some-other-project' if self.wrong_container_owner else project
                rows.append({'Id': cid, 'Name': '/'+project+'-workstation-1',
                             'Config': {'Labels': {'com.docker.compose.project': owner,
                                                   'com.docker.compose.service': 'workstation'}},
                             'State': {'Status': state, 'Running': state == 'running',
                                       'Health': {'Status': 'healthy'} if state == 'running' else None}})
            return json.dumps(rows)
        if args[:4] == ['docker', 'container', 'rm', '--force']:
            for cid in args[4:]:
                project = next((p for p, data in self.projects.items()
                                if data.get('container_id', p) == cid), None)
                if project:
                    self.projects[project]['containers'] = False
                    if (not self.projects[project].get('network', True)
                            and not self.projects[project].get('volumes', [])):
                        self.projects.pop(project, None)
            return ''
        if args[:3] == ['docker', 'network', 'ls']:
            project = args[4].split('=', 2)[-1]
            data = self.projects.get(project)
            return project if data and data.get('network', True) else ''
        if args[:3] == ['docker', 'network', 'inspect']:
            return json.dumps([{'Name': p+'_default', 'Id': p, 'Labels': {'com.docker.compose.project': p},
                                'IPAM': {'Config': [{'Subnet': self.projects[p]['subnet']}]}}
                               for p in args[3:] if p in self.projects and self.projects[p].get('network', True)])
        if args[:3] == ['docker', 'network', 'rm']:
            for project in args[3:]:
                if project in self.projects:
                    self.projects[project]['network'] = False
                    if (not self.projects[project].get('containers', True)
                            and not self.projects[project].get('volumes', [])):
                        self.projects.pop(project, None)
            return ''
        if args[:3] == ['docker', 'volume', 'ls']:
            project = args[4].split('=', 2)[-1]
            data = self.projects.get(project)
            return '\\n'.join(data.get('volumes', [])) if data else ''
        if args[:3] == ['docker', 'volume', 'inspect']:
            rows = []
            for name in args[3:]:
                project = next((p for p, data in self.projects.items() if name in data.get('volumes', [])), None)
                if project:
                    rows.append({'Name': name, 'Labels': {'com.docker.compose.project': project}})
            return json.dumps(rows)
        if args[:3] == ['docker', 'volume', 'rm']:
            for name in args[3:]:
                project = next((p for p, data in self.projects.items() if name in data.get('volumes', [])), None)
                if project:
                    self.projects[project]['volumes'].remove(name)
                    data = self.projects[project]
                    if not data.get('containers', True) and not data.get('network', True) and not data.get('volumes', []):
                        self.projects.pop(project, None)
            return ''
        if args[:3] == ['docker', 'image', 'inspect']:
            image = args[3]
            if self.image_missing or image not in self.images:
                raise ValidationError(f'No such image: {image}')
            return json.dumps([{'Id': 'sha256:fake-image-id'}])
        if args[:2] == ['docker', 'compose']:
            project = args[args.index('-p') + 1] if '-p' in args else 'ghde-build'
            compose_file_index = args.index('-f')
            cmd = args[compose_file_index + 2:]
            if cmd[0] == 'config':
                spec = {
                    'services': {'workstation': {
                        'image': 'ghde-terminal:0.2.0-dev',
                        'build': {'context': '../../images/terminal'},
                        'ports': [{'target': port,
                                   'host_ip': '0.0.0.0' if self.bad_port else '127.0.0.1',
                                   'protocol': 'tcp'} for port in (7681,7682)]}},
                    'networks': {'default': {'name': project+'_default', 'external': self.shared}}
                }
                if self.changed:
                    spec['services']['workstation']['image'] = 'another-image'
                return json.dumps(spec)
            if cmd[0] == 'build':
                self.build_calls.append(args)
                self.images.add('ghde-terminal:0.2.0-dev')
                return ''
            if cmd[0] == 'up':
                if self.fail_up:
                    raise ValidationError('simulated Docker failure')
                if project not in self.projects:
                    self.next_port += 1
                    self.projects[project] = {'port': self.next_port,
                                              'subnet': f'172.31.{self.next_port-49000}.0/24',
                                              'container_id': project, 'containers': True, 'network': True, 'volumes': []}
                self.projects[project].update(state='running', containers=True, network=True)
                return ''
            if cmd[0] == 'port':
                return '127.0.0.1:' + str(self.projects[project]['port']+(1000 if cmd[-1]=='7682' else 0))
            if cmd[0] == 'stop':
                if project in self.projects:
                    self.projects[project]['state'] = 'exited'
                return ''
            if cmd[0] == 'down':
                self.projects.pop(project, None)
                return ''
        raise AssertionError(args)


class BackendTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copytree(ROOT/'schemas', self.root/'schemas')
        shutil.copytree(ROOT/'labs', self.root/'labs')
        self.catalog = CatalogManager(self.root).list()
        self.repo = SessionRepository(self.root/'runtime/db.sqlite3')
        data = {'schema_version': 1, 'group': {'id': 'demo', 'name': 'Demo'}, 'participants': [
            {'id': 'student01', 'display_name': 'One', 'labs': ['GHDE-OT-001','GHDE-APPSEC-001']},
            {'id': 'student02', 'display_name': 'Two', 'labs': ['GHDE-OT-001']}]}
        p = self.root/'participants.json'
        p.write_text(json.dumps(data))
        self.repo.import_group(ParticipantManager(self.root).load(p, self.catalog), self.catalog)
        self.sessions = [s for s in self.repo.list_sessions() if s.lab_id == 'GHDE-OT-001']
        self.a, self.b = [s.id for s in self.sessions]
        self.appsec = next(s.id for s in self.repo.list_sessions() if s.lab_id == 'GHDE-APPSEC-001')
        self.docker = FakeDocker()
        self.manager = SessionManager(self.repo, self.catalog, lambda lab: DockerBackend(lab, self.docker))

    def run_action(self, action, sid=None):
        return self.manager.execute(action, sid or self.a)

    def test_two_independent_projects(self):
        a, b = self.run_action('provision'), self.run_action('provision', self.b)
        self.assertNotEqual(a['resources']['project'], b['resources']['project'])
        self.assertNotEqual(a['resources']['access'][0]['url'], b['resources']['access'][0]['url'])
        self.assertNotEqual(a['resources']['observed']['networks'][0]['subnets'], b['resources']['observed']['networks'][0]['subnets'])
        self.assertEqual(self.repo.counts()['sessions'], 3)

    def test_provision_uses_prebuilt_image_without_build(self):
        self.run_action('provision')
        self.run_action('provision', self.b)
        compose_calls = [c for c in self.docker.calls if c[:2] == ['docker', 'compose']]
        up_calls = [c for c in compose_calls if 'up' in c]
        self.assertEqual(self.docker.build_calls, [])
        self.assertEqual(len(up_calls), 2)
        self.assertTrue(all('--no-build' in c for c in up_calls))
        self.assertTrue(all('--build' not in c for c in up_calls))

    def test_provision_requires_prebuilt_image(self):
        self.docker.image_missing = True
        with self.assertRaisesRegex(ValidationError, 'lab build GHDE-OT-001'):
            self.run_action('provision')
        self.assertFalse(any('up' in c for c in self.docker.calls if c[:2] == ['docker', 'compose']))

    def test_explicit_lab_build_builds_reusable_image(self):
        backend = DockerBackend(self.catalog['GHDE-OT-001'], self.docker)
        result = backend.build()
        self.assertEqual(result['lab_id'], 'GHDE-OT-001')
        self.assertEqual(result['built_services'], ['workstation'])
        self.assertEqual(result['images'], ['ghde-terminal:0.2.0-dev'])
        self.assertEqual(len(self.docker.build_calls), 1)
        self.assertIn('workstation', self.docker.build_calls[0])

    def test_cli_lab_build_dispatches_to_backend(self):
        expected = {'lab_id': 'GHDE-OT-001', 'built_services': ['workstation'],
                    'images': ['ghde-terminal:0.2.0-dev']}
        with patch('ghde_labs.cli.DockerBackend') as backend_type:
            backend_type.return_value.build.return_value = expected
            code = main(['--root', str(self.root), 'lab', 'build', 'GHDE-OT-001'])
        self.assertEqual(code, 0)
        self.assertEqual(backend_type.call_args.args[0].id, 'GHDE-OT-001')
        backend_type.return_value.build.assert_called_once_with()

    def test_repeat_provision_no_second_up(self):
        one = self.run_action('provision')
        two = self.run_action('provision')
        self.assertEqual(one, two)
        self.assertEqual(sum(c[6:7] == ['up'] for c in self.docker.calls if c[:2] == ['docker','compose']), 1)

    def test_stop_resume_and_access(self):
        a = self.run_action('provision')
        self.run_action('provision', self.b)
        self.assertEqual(self.run_action('stop')['state'], 'STOPPED')
        self.assertEqual(self.run_action('access')['access'], [])
        self.assertEqual(self.repo.get_session(self.b).state, SessionState.RUNNING)
        self.assertEqual(self.run_action('start')['resources']['access'], a['resources']['access'])

    def test_read_only_inspection_does_not_take_lifecycle_lock(self):
        self.run_action('provision')
        with self.repo.operation_lock():
            result=self.run_action('inspect')
            self.assertTrue(result['access'])
            self.assertTrue(self.run_action('access')['access'])
        self.assertEqual(self.repo.get_session(self.a).state,SessionState.RUNNING)

    def test_inspection_denies_access_if_session_changes(self):
        self.run_action('provision')
        original=DockerBackend.access
        def changing(backend,session):
            result=original(backend,session)
            self.repo.update_session(session.id,SessionState.STOPPED,{})
            return result
        with patch.object(DockerBackend,'access',changing):
            result=self.run_action('inspect')
        self.assertEqual(result['access'],[])
        self.assertIsNone(result['observed'])
        self.assertIn('changed during inspection',result['configuration_error'])

    def test_reset_only_target(self):
        self.run_action('provision'); b = self.run_action('provision', self.b)
        self.assertEqual(self.run_action('reset')['state'], 'RUNNING')
        self.assertEqual(self.run_action('access', self.b)['access'], b['resources']['access'])
        self.assertTrue(any(c[6:7] == ['down'] and '--volumes' in c for c in self.docker.calls))

    def test_destroy_and_reprovision(self):
        self.run_action('provision'); self.run_action('provision', self.b)
        self.assertEqual(self.run_action('destroy')['state'], 'DESTROYED')
        self.assertEqual(self.run_action('destroy')['state'], 'DESTROYED')
        self.assertEqual(self.repo.resources(self.a), {})
        self.assertEqual(len(self.docker.projects), 1)
        self.assertEqual(self.run_action('provision')['state'], 'RUNNING')

    def test_inspect_is_available_after_compose_change(self):
        self.run_action('provision')
        self.docker.changed = True
        result = self.run_action('inspect')
        self.assertFalse(result['configuration_matches'])
        self.assertIn('Compose configuration changed', result['configuration_error'])
        self.assertEqual(len(result['observed']['containers']), 1)
        self.assertEqual(self.repo.get_session(self.a).state, SessionState.RUNNING)

    def test_reprovision_after_compose_change_preserves_assignment_and_isolation(self):
        first = self.run_action('provision')
        second = self.run_action('provision', self.b)
        self.docker.changed = True
        result = self.run_action('reprovision')
        self.assertEqual(result['state'], 'RUNNING')
        self.assertTrue(result['reprovisioned'])
        self.assertNotEqual(result['resources']['config_sha256'], first['resources']['config_sha256'])
        self.assertNotEqual(result['resources']['access'][0]['host_port'], first['resources']['access'][0]['host_port'])
        self.assertEqual(self.repo.get_session(self.a).participant_id, 'student01')
        self.assertEqual(self.repo.get_session(self.a).group_id, 'demo')
        self.assertEqual(self.repo.get_session(self.a).state, SessionState.RUNNING)
        self.assertEqual(self.repo.get_session(self.b).state, SessionState.RUNNING)
        second_live = self.run_action('access', self.b)
        self.assertFalse(second_live['configuration_matches'])
        self.assertEqual(len(second_live['observed']['containers']), 1)
        self.assertEqual(len(self.docker.projects), 2)
        self.assertFalse(any(c[:2] == ['docker', 'compose'] and 'down' in c for c in self.docker.calls))

    def test_reprovision_preflight_failure_keeps_old_environment(self):
        self.run_action('provision')
        self.docker.image_missing = True
        with self.assertRaisesRegex(ValidationError, 'not available locally'):
            self.run_action('reprovision')
        self.assertEqual(self.repo.get_session(self.a).state, SessionState.RUNNING)
        self.assertIn(project_name(self.repo.get_session(self.a)), self.docker.projects)
        self.assertFalse(any(c[:3] == ['docker', 'container', 'rm'] for c in self.docker.calls))

    def test_destroy_after_compose_change_uses_project_labels(self):
        self.run_action('provision')
        self.docker.changed = True
        result = self.run_action('destroy')
        self.assertEqual(result['state'], 'DESTROYED')
        self.assertEqual(self.docker.projects, {})
        self.assertFalse(any(c[:2] == ['docker', 'compose'] and 'down' in c for c in self.docker.calls))

    def test_project_cleanup_removes_only_labelled_volumes(self):
        self.run_action('provision')
        project = project_name(self.repo.get_session(self.a))
        self.docker.projects[project]['volumes'] = [project + '_data']
        result = self.run_action('destroy')
        self.assertEqual(result['state'], 'DESTROYED')
        self.assertEqual(self.docker.projects, {})
        self.assertTrue(any(c[:3] == ['docker', 'volume', 'rm'] for c in self.docker.calls))

    def test_project_cleanup_refuses_unexpected_container_owner(self):
        self.run_action('provision')
        self.docker.wrong_container_owner = True
        with self.assertRaisesRegex(ValidationError, 'Unexpected container owner'):
            self.run_action('destroy')
        self.assertEqual(self.repo.get_session(self.a).state, SessionState.ERROR)
        self.assertIn(project_name(self.repo.get_session(self.a)), self.docker.projects)
        self.assertFalse(any(c[:3] == ['docker', 'container', 'rm'] for c in self.docker.calls))

    def test_missing_compose_does_not_change_state(self):
        (self.root/'labs/GHDE-APPSEC-001/compose.yaml').unlink()
        with self.assertRaisesRegex(ValidationError, 'missing'):
            self.run_action('provision', self.appsec)
        self.assertEqual(self.repo.get_session(self.appsec).state, SessionState.NEW)
        self.assertEqual(self.docker.calls, [])

    def test_error_and_retry(self):
        self.docker.fail_up = True
        with self.assertRaises(ValidationError): self.run_action('provision')
        self.assertEqual(self.repo.get_session(self.a).state, SessionState.ERROR)
        self.assertIn('last_error', self.repo.resources(self.a))
        self.docker.fail_up = False
        self.assertEqual(self.run_action('provision')['state'], 'RUNNING')

    def test_reject_public_binding(self):
        self.docker.bad_port = True
        with self.assertRaisesRegex(ValidationError, '127.0.0.1'): self.run_action('provision')
        self.assertEqual(self.repo.get_session(self.a).state, SessionState.NEW)

    def test_reject_shared_network(self):
        self.docker.shared = True
        with self.assertRaisesRegex(ValidationError, 'owned'): self.run_action('provision')

    def test_config_change_rejected(self):
        self.run_action('provision'); self.docker.changed = True
        with self.assertRaisesRegex(ValidationError, 'changed'): self.run_action('reset')
        self.assertEqual(self.repo.get_session(self.a).state, SessionState.RUNNING)

    def test_persistence(self):
        expected = self.run_action('provision')['resources']
        self.assertEqual(SessionRepository(self.repo.path).resources(self.a), expected)

    def test_migrate_v1_without_losing_ids(self):
        path = self.root/'v1.sqlite3'
        sid = str(uuid4())
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript(SCHEMA + '\nPRAGMA user_version=1;')
            db.execute("INSERT INTO participants VALUES ('p','P')")
            db.execute("INSERT INTO groups VALUES ('g','G')")
            db.execute("INSERT INTO memberships VALUES ('g','p')")
            db.execute("INSERT INTO sessions VALUES (?, 'g','p','GHDE-OT-001','0.1.0-draft','docker','NEW','now')", (sid,))
        repo = SessionRepository(path)
        self.assertEqual(repo.get_session(sid).state, SessionState.NEW)
        self.assertEqual(repo.resources(sid), {})
        with closing(sqlite3.connect(path)) as db, db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 2)

    def test_json_array_and_ndjson(self):
        self.assertEqual(json_records('[{"a":1}]'), [{'a': 1}])
        self.assertEqual(json_records('{"a":1}\n{"a":2}'), [{'a': 1}, {'a': 2}])

    def test_cli_requires_confirmation(self):
        self.assertEqual(main(['--root', str(self.root), 'session', 'reset', self.a]), 1)
        self.assertEqual(main(['--root', str(self.root), 'session', 'reprovision', self.a]), 1)

    def test_new_session_inspect_without_docker(self):
        self.assertEqual(self.run_action('inspect')['access'], [])
        self.assertEqual(self.docker.calls, [])
