"""Catalogue management: real manifests, fake Docker, API and job contracts."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch

from fastapi.testclient import TestClient
from ghde_labs.application.catalog_management import CatalogManagement
from ghde_labs.application.operations import OperationService, OperationBusy
from ghde_labs.infrastructure.adapters.catalog_management import LocalCatalogManagementAdapter
from ghde_labs.validation import ValidationError
from ghde_labs.web.app import create_app
from ghde_labs.wiring import build_dashboard_queries

ROOT = Path(__file__).resolve().parents[2]
OT = '/api/v1/labs/GHDE-OT-001'
APPSEC = '/api/v1/labs/GHDE-APPSEC-001'
HEADERS = {'Origin': 'http://127.0.0.1', 'X-GHDE-Action': 'build'}


class FakeRunner:
    def __init__(self):
        self.calls = []
        self.missing = False
        self.offline = False
        self.fail = False
        self.entered = Event()
        self.release = Event()
        self.release.set()

    def __call__(self, args, cwd, **kwargs):
        self.calls.append(args)
        if args[:3] == ['docker', 'image', 'inspect']:
            if self.offline: raise ValidationError('Cannot connect to Docker daemon')
            if self.missing: raise ValidationError('No such image')
            return json.dumps([{'Id': 'sha256:' + 'a'*64, 'Size': 12345}])
        if args[4:5] == ['config']:
            return json.dumps({'services': {'workstation': {'image': 'ghde-terminal:0.2.2-dev', 'build': {'context': '../../images/terminal'}}}})
        if args[4:5] == ['build']:
            self.entered.set()
            if not self.release.wait(5): raise RuntimeError('Test timed out')
            kwargs['log']('Docker build output')
            if self.fail: raise ValidationError('Build failed deliberately')
            return ''
        raise AssertionError(args)


class CatalogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copytree(ROOT/'schemas', self.root/'schemas')
        shutil.copytree(ROOT/'labs', self.root/'labs')
        self.runner = FakeRunner()
        self.ops = OperationService()
        self.addCleanup(self.ops.close)
        self.addCleanup(self.runner.release.set)
        svc = CatalogManagement(LocalCatalogManagementAdapter(self.root, self.runner))
        self.client = TestClient(create_app(build_dashboard_queries(self.root), svc, self.ops), base_url='http://127.0.0.1')
        self.addCleanup(self.client.close)

    def wait_done(self, oid):
        deadline = monotonic()+5
        while monotonic()<deadline:
            row = self.client.get('/api/v1/operations/'+oid).json()
            if row['state'] in ('SUCCEEDED','FAILED'): return row
            sleep(.01)
        self.fail('Operation not finished')

    def test_details_manifest_and_missing_lab(self):
        self.assertEqual(self.client.get(OT).json()['id'], 'GHDE-OT-001')
        data = self.client.get(OT+'/manifest').json()
        self.assertEqual(data['manifest'], (self.root/'labs/GHDE-OT-001/lab.yaml').read_text(encoding='utf-8'))
        self.assertEqual(self.client.get('/api/v1/labs/UNKNOWN').status_code, 404)
        self.assertEqual(self.runner.calls, [])

    def test_image_live_identity_and_size(self):
        data = self.client.get(OT+'/images').json()
        self.assertTrue(data['build_available'])
        self.assertEqual(data['images'][0]['image_id'], 'sha256:'+'a'*64)
        self.assertEqual(data['images'][0]['size_bytes'], 12345)
        self.assertEqual(data['images'][0]['source'], 'LIVE')

    def test_missing_image_is_not_daemon_failure(self):
        self.runner.missing = True
        self.assertEqual(self.client.get(OT+'/images').json()['images'][0]['status'], 'MISSING')
        self.runner.offline = True
        self.assertEqual(self.client.get(OT+'/images').json()['images'][0]['status'], 'UNKNOWN')

    def test_missing_compose_cannot_build(self):
        (self.root/'labs/GHDE-APPSEC-001/compose.yaml').unlink()
        self.assertEqual(self.client.get(APPSEC+'/images').json()['status'], 'COMPOSE_MISSING')
        self.assertEqual(self.client.post(APPSEC+'/build', headers=HEADERS).status_code, 409)
        self.assertEqual(self.runner.calls, [])

    def test_post_rejects_cross_origin_and_missing_header(self):
        for h in ({}, {'Origin':'http://evil.test','X-GHDE-Action':'build'}, {'Origin':'http://127.0.0.1'}):
            self.assertEqual(self.client.post(OT+'/build', headers=h).status_code, 403)
        self.assertEqual(self.runner.calls, [])

    def test_build_accepted_serialized_logs_and_no_session_commands(self):
        self.runner.release.clear()
        response = self.client.post(OT+'/build', headers=HEADERS)
        self.assertEqual(response.status_code, 202)
        oid = response.json()['id']
        self.assertTrue(self.runner.entered.wait(2))
        self.assertEqual(self.client.get('/api/v1/operations/'+oid).json()['state'], 'RUNNING')
        self.assertEqual(self.client.post(OT+'/build', headers=HEADERS).status_code, 409)
        self.runner.release.set()
        self.assertEqual(self.wait_done(oid)['state'], 'SUCCEEDED')
        self.assertIn('Docker build output', self.client.get('/api/v1/operations/'+oid+'/logs').json()['logs'])
        self.assertEqual(sum(a[4:5]==['build'] for a in self.runner.calls), 1)
        self.assertFalse(any('up' in a or 'down' in a for a in self.runner.calls))
        self.assertEqual(self.client.get('/api/v1/operations?target=GHDE-OT-001').json()['operations'][0]['id'], oid)
        self.assertFalse((self.root/'runtime/ghde-labs.sqlite3').exists())

    def test_failure_is_reported(self):
        self.runner.fail = True
        oid = self.client.post(OT+'/build', headers=HEADERS).json()['id']
        self.assertEqual(self.wait_done(oid)['state'], 'FAILED')
        self.assertIn('Build failed deliberately', self.client.get('/api/v1/operations/'+oid+'/logs').json()['logs'])

    def test_unknown_operation(self):
        self.assertEqual(self.client.get('/api/v1/operations/nope').status_code, 404)
        self.assertEqual(self.client.get('/api/v1/operations/nope/logs').status_code, 404)

    def test_detail_html_is_api_shell(self):
        result = self.client.get('/labs/GHDE-OT-001')
        self.assertEqual(result.status_code, 200)
        self.assertIn('lab_detail.js', result.text)
        self.assertIn('Construire les images', result.text)
        js = self.client.get('/static/js/lab_detail.js')
        self.assertEqual(js.status_code, 200)
        self.assertIn('/api/v1/labs/', js.text)
        self.assertNotIn('innerHTML', js.text)
        self.assertNotIn('lab-evaluation-configure', result.text)
        self.assertIn('available_evaluators_read_only_05428', js.text)
        self.assertNotIn('ev.configure(', js.text)
        self.assertEqual(self.runner.calls, [])

    def test_operation_history_is_bounded(self):
        ops = OperationService(max_history=1, max_log=30)
        try:
            first = ops.submit('TEST','a',lambda log: log('x'*200))
            deadline = monotonic()+3
            while ops.get(first['id'])['state'] not in ('SUCCEEDED','FAILED') and monotonic()<deadline: sleep(.01)
            self.assertLessEqual(len(ops.logs(first['id'])),30)
            second = ops.submit('TEST','b',lambda log: {})
            self.assertEqual([x['id'] for x in ops.list()], [second['id']])
        finally:
            ops.close()
