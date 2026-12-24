"""Session API + real SQLite + existing Docker command simulator."""
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch
from fastapi.testclient import TestClient
from ghde_labs.application.operations import OperationService
from ghde_labs.docker_backend import DockerBackend
from ghde_labs.models import SessionState
from ghde_labs.storage import SessionRepository
from ghde_labs.validation import ValidationError
from ghde_labs.web.app import create_app
from ghde_labs.wiring import build_dashboard_queries, build_group_management, build_session_management
from test_sprint03_backend import FakeDocker

ROOT = Path(__file__).resolve().parents[2]
BASE = '/api/v1/sessions'
ORIGIN = 'http://127.0.0.1:8765'


class SessionsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for folder in ('schemas', 'labs'):
            shutil.copytree(ROOT / folder, self.root / folder)
        groups = build_group_management(self.root)
        groups.create({'id':'demo','name':'Demo'})
        for sid in ('student01','student02'):
            groups.add_participant('demo',{'id':sid,'display_name':sid,'labs':['GHDE-OT-001']})
        self.repo = SessionRepository(self.root / 'runtime/ghde-labs.sqlite3')
        self.ids = [s.id for s in self.repo.list_sessions()]
        self.a, self.b = self.ids
        self.fake = FakeDocker()
        original = DockerBackend.__init__
        fake = self.fake
        p = patch.object(DockerBackend, '__init__', lambda instance, lab: original(instance, lab, fake))
        p.start(); self.addCleanup(p.stop)
        self.ops = OperationService(); self.addCleanup(self.ops.close)
        self.service = build_session_management(self.root)
        self.client = TestClient(create_app(build_dashboard_queries(self.root), operations=self.ops,
                                            groups=groups, sessions=self.service), base_url=ORIGIN)
        self.addCleanup(self.client.close)

    def post(self, url, action, data=None, origin=ORIGIN):
        return self.client.post(url, json=data or {}, headers={'Origin':origin,'X-GHDE-Action':action})

    def action(self, sid, action, data=None):
        return self.post(f'{BASE}/{sid}/actions/{action}', 'session-'+action, data)

    def wait(self, response):
        self.assertEqual(response.status_code,202,response.text)
        oid = response.json()['id']
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            row=self.client.get('/api/v1/operations/'+oid).json()
            if row['state'] in ('SUCCEEDED','FAILED'):
                return row
            time.sleep(.02)
        self.fail('Operation not completed')

    def test_page_and_list_without_docker(self):
        self.assertIn('sessions.js', self.client.get('/sessions').text)
        self.assertEqual(self.client.get('/static/js/sessions.js').status_code,200)
        rows=self.client.get(BASE).json()['sessions']
        self.assertEqual([r['id'] for r in rows], self.ids)
        self.assertIn('provision', rows[0]['allowed_actions'])
        self.assertEqual(self.fake.calls,[])

    def test_inspect_unprovisioned_without_docker(self):
        response=self.client.get(f'{BASE}/{self.a}/inspect').json()
        self.assertIsNone(response['observed']); self.assertEqual(response['access'],[])
        self.assertEqual(self.fake.calls,[])

    def test_lifecycle_and_live_access(self):
        self.assertEqual(self.wait(self.action(self.a,'provision'))['state'],'SUCCEEDED')
        obs=self.client.get(f'{BASE}/{self.a}/inspect').json()
        self.assertEqual(obs['session']['state'],'RUNNING')
        self.assertEqual(obs['observed']['containers'][0]['health'],'healthy')
        self.assertTrue(obs['observed']['containers'][0]['id'])
        self.assertEqual(self.repo.resources(self.a)['observed']['containers'][0]['id'],
                         obs['observed']['containers'][0]['id'])
        self.assertTrue(obs['access'][0]['url'].startswith('http://127.0.0.1:'))
        self.assertEqual(self.wait(self.action(self.a,'stop'))['state'],'SUCCEEDED')
        self.assertEqual(self.client.get(f'{BASE}/{self.a}/inspect').json()['access'],[])
        self.assertEqual(self.wait(self.action(self.a,'start'))['state'],'SUCCEEDED')
        self.assertEqual(self.wait(self.action(self.a,'reset',{'confirm_session_id':self.a}))['state'],'SUCCEEDED')
        self.assertEqual(self.wait(self.action(self.a,'destroy',{'confirm_session_id':self.a}))['state'],'SUCCEEDED')
        self.assertEqual(self.repo.get_session(self.a).state,SessionState.DESTROYED)
        self.assertEqual(self.repo.get_session(self.b).state,SessionState.NEW)
        self.assertEqual(self.fake.projects,{})
        self.assertEqual(self.fake.build_calls,[])

    def test_reprovision_requires_explicit_session_confirmation(self):
        for data in ({}, {'confirm_session_id': self.b}):
            response = self.action(self.a, 'reprovision', data)
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.repo.get_session(self.a).state, SessionState.NEW)
        self.assertEqual(self.ops.list(), [])

    def test_reprovision_api_after_compose_change(self):
        self.assertEqual(self.wait(self.action(self.a, 'provision'))['state'], 'SUCCEEDED')
        self.assertEqual(self.wait(self.action(self.b, 'provision'))['state'], 'SUCCEEDED')
        self.fake.changed = True
        inspection = self.client.get(f'{BASE}/{self.a}/inspect').json()
        self.assertFalse(inspection['configuration_matches'])
        self.assertEqual(len(inspection['observed']['containers']), 1)
        result = self.wait(self.action(self.a, 'reprovision', {'confirm_session_id': self.a}))
        self.assertEqual(result['state'], 'SUCCEEDED')
        self.assertTrue(result['result']['reprovisioned'])
        self.assertEqual(self.repo.get_session(self.a).state, SessionState.RUNNING)
        self.assertEqual(self.repo.get_session(self.b).state, SessionState.RUNNING)
        self.assertEqual(len(self.fake.projects), 2)
        self.assertFalse(any(c[:2] == ['docker', 'compose'] and 'down' in c for c in self.fake.calls))

    def test_missing_runtime_with_compose_drift_can_be_recreated_from_dashboard(self):
        # Reproduce p1: SQLite still STOPPED, no Docker resources on current daemon.
        self.assertEqual(self.wait(self.action(self.a, 'provision'))['state'], 'SUCCEEDED')
        self.assertEqual(self.wait(self.action(self.b, 'provision'))['state'], 'SUCCEEDED')
        self.assertEqual(self.wait(self.action(self.a, 'stop'))['state'], 'SUCCEEDED')
        original = self.repo.get_session(self.a)
        project = self.repo.resources(self.a)['project']
        other_project = self.repo.resources(self.b)['project']
        other = self.fake.projects[other_project].copy()
        self.fake.projects.pop(project)
        self.fake.changed = True
        inspection = self.client.get(f'{BASE}/{self.a}/inspect').json()
        self.assertEqual(inspection['session']['state'], 'STOPPED')
        self.assertFalse(inspection['configuration_matches'])
        self.assertEqual(inspection['observed']['containers'], [])
        self.assertEqual(inspection['access'], [])
        row = self.client.get(f'{BASE}/{self.a}').json()
        self.assertIn('reprovision', row['allowed_actions'])
        page = self.client.get('/sessions').text
        self.assertIn('sessions.js?v=0357-reprovision', page)
        js = self.client.get('/static/js/sessions.js').text
        self.assertIn('Recreate environment', js)
        result = self.wait(self.action(self.a, 'reprovision', {'confirm_session_id':self.a}))
        self.assertEqual(result['state'], 'SUCCEEDED')
        recreated = self.repo.get_session(self.a)
        self.assertEqual(recreated.state, SessionState.RUNNING)
        for field in ('id', 'group_id', 'participant_id', 'lab_id', 'lab_version', 'created_at'):
            self.assertEqual(getattr(recreated, field), getattr(original, field))
        self.assertEqual(self.fake.projects[other_project], other)
        self.assertEqual(self.repo.get_session(self.b).state, SessionState.RUNNING)
        self.assertTrue(self.client.get(f'{BASE}/{self.a}/inspect').json()['configuration_matches'])

    def test_destructive_confirmation(self):
        for data in ({},{'confirm_session_id':self.b}):
            self.assertEqual(self.action(self.a,'destroy',data).status_code,422)
        self.assertEqual(self.repo.get_session(self.a).state,SessionState.NEW)
        self.assertEqual(self.ops.list(),[])

    def test_invalid_actions_and_unknown_session(self):
        self.assertEqual(self.action(self.a,'stop').status_code,409)
        self.assertEqual(self.action(self.a,'arbitrary').status_code,409)
        self.assertEqual(self.action('absent','provision').status_code,404)
        self.assertEqual(self.client.get(BASE+'/absent').status_code,404)
        self.assertEqual(self.fake.calls,[])

    def test_cross_origin_denied(self):
        r=self.post(f'{BASE}/{self.a}/actions/provision','session-provision',origin='http://attacker.invalid')
        self.assertEqual(r.status_code,403)
        self.assertEqual(self.ops.list(),[])

    def test_shared_worker_busy(self):
        gate=Event()
        self.ops.submit('LAB_BUILD','lab',lambda log:gate.wait(3))
        try:
            self.assertEqual(self.action(self.a,'provision').status_code,409)
            self.assertEqual(self.repo.get_session(self.a).state,SessionState.NEW)
        finally:
            gate.set()

    def test_group_only_new_sessions(self):
        self.assertEqual(self.wait(self.action(self.a,'provision'))['state'],'SUCCEEDED')
        result=self.wait(self.post('/api/v1/groups/demo/provision','group-provision',{'confirm_group_id':'demo','session_ids':[self.b]}))
        self.assertEqual(result['state'],'SUCCEEDED')
        self.assertEqual(result['result']['succeeded'],[self.b])
        self.assertEqual(len(self.fake.projects),2)
        self.assertEqual(len([c for c in self.fake.calls if 'up' in c]),2)

    def test_group_stale_plan_and_confirmation(self):
        endpoint='/api/v1/groups/demo/provision'
        self.assertEqual(self.post(endpoint,'group-provision',{'session_ids':self.ids}).status_code,422)
        self.assertEqual(self.post(endpoint,'group-provision',{'confirm_group_id':'demo','session_ids':[self.a]}).status_code,409)
        self.assertEqual(self.ops.list(),[])

    def test_group_failure_stops_batch(self):
        self.fake.fail_up=True
        result=self.wait(self.post('/api/v1/groups/demo/provision','group-provision',{'confirm_group_id':'demo','session_ids':self.ids}))
        self.assertEqual(result['state'],'FAILED')
        self.assertEqual(self.repo.get_session(self.a).state,SessionState.ERROR)
        self.assertEqual(self.repo.get_session(self.b).state,SessionState.NEW)
        logs=self.client.get('/api/v1/operations/'+result['id']+'/logs').json()['logs']
        self.assertIn('1 not attempted',logs)
        self.assertIn('simulated Docker failure',logs)

    def test_recheck_state_under_lifecycle_lock(self):
        self.repo.update_session(self.a,SessionState.DESTROYED,{})
        with self.assertRaisesRegex(ValidationError,'state changed'):
            self.service.adapter.execute('provision',self.a,('NEW',))
        self.assertEqual(self.fake.calls,[])

    def test_inspect_does_not_reconcile_missing_runtime(self):
        self.wait(self.action(self.a,'provision'))
        self.fake.projects.clear()
        before=self.repo.get_session(self.a)
        data=self.client.get(f'{BASE}/{self.a}/inspect').json()
        self.assertEqual(data['observed']['containers'],[])
        self.assertEqual(data['access'],[])
        self.assertEqual(self.repo.get_session(self.a),before)
