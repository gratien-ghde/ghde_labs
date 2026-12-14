import json
import shutil
import sqlite3
import tempfile
import unittest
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

    def __call__(self, args, cwd):
        self.calls.append(args)
        if args[:3] == ['docker', 'network', 'ls']:
            project = args[4].split('=', 2)[-1]
            return project if project in self.projects else ''
        if args[:3] == ['docker', 'network', 'inspect']:
            return json.dumps([{'Name': p+'_default', 'Id': p, 'Labels': {'com.docker.compose.project': p},
                                'IPAM': {'Config': [{'Subnet': self.projects[p]['subnet']}]}} for p in args[3:]])
        if args[:3] == ['docker', 'volume', 'ls']:
            return ''
        project = args[3]
        cmd = args[6:]
        if cmd[0] == 'config':
            spec = {'services': {'workstation': {'image': 'ghde-terminal:0.1.0-dev', 'ports': [
                    {'target': 7681, 'host_ip': '0.0.0.0' if self.bad_port else '127.0.0.1', 'protocol': 'tcp'}]}},
                    'networks': {'default': {'name': project+'_default', 'external': self.shared}}}
            if self.changed:
                spec['services']['workstation']['image'] = 'another-image'
            return json.dumps(spec)
        if cmd[0] == 'up':
            if self.fail_up:
                raise ValidationError('simulated Docker failure')
            if project not in self.projects:
                self.next_port += 1
                self.projects[project] = {'port': self.next_port, 'subnet': f'172.31.{self.next_port-49000}.0/24'}
            self.projects[project]['state'] = 'running'
            return ''
        if cmd[0] == 'ps':
            data = self.projects.get(project)
            return json.dumps([{'Name': project+'-workstation-1', 'Service': 'workstation', 'State': data['state'],
                                'Health': 'healthy' if data['state']=='running' else ''}]) if data else '[]'
        if cmd[0] == 'port':
            return '127.0.0.1:' + str(self.projects[project]['port'])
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

    def test_missing_compose_does_not_change_state(self):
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

    def test_new_session_inspect_without_docker(self):
        self.assertEqual(self.run_action('inspect')['access'], [])
        self.assertEqual(self.docker.calls, [])
