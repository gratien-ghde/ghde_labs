"""Preparation contracts: actual lab configuration, simulated Docker engine."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch

import yaml
from fastapi.testclient import TestClient
from ghde_labs.application.catalog_management import CatalogManagement
from ghde_labs.application.operations import OperationService
from ghde_labs.infrastructure.adapters.catalog_management import LocalCatalogManagementAdapter
from ghde_labs.validation import ValidationError
from ghde_labs.web.app import create_app
from ghde_labs.wiring import build_dashboard_queries
from ghde_labs.cli import main

ROOT = Path(__file__).resolve().parents[2]
APP = '/api/v1/labs/GHDE-APPSEC-001'
LAB = 'GHDE-APPSEC-001'
JUICE = 'bkimminich/juice-shop:latest'
GOAT = 'webgoat/webgoat:latest'
TERM = 'ghde-terminal:0.2.2-dev'


def headers(action):
    return {'Origin': 'http://127.0.0.1', 'X-GHDE-Action': action}


class Engine:
    def __init__(self):
        self.local = {JUICE, TERM}
        self.writes = []
        self.offline = False
        self.fail_pull = False
        self.no_effect = False
        self.entered = Event()
        self.release = Event()
        self.release.set()

    def __call__(self, args, cwd, **kwargs):
        if args[:3] == ['docker', 'image', 'inspect']:
            if self.offline: raise ValidationError('Cannot connect to Docker daemon')
            if args[-1] not in self.local: raise ValidationError('No such image')
            return json.dumps([{'Id': 'sha256:'+'1'*64, 'Size': 12345}])
        if args[:3] == ['docker', 'image', 'pull']:
            assert args[3] == '--' and len(args) == 5
            assert kwargs['timeout'] == 1800
            self.writes.append(('pull', args[-1]))
            self.entered.set()
            if not self.release.wait(5): raise RuntimeError('Test timed out')
            kwargs['log']('Docker pull output')
            if self.fail_pull: raise ValidationError('Proxy refused connection')
            if not self.no_effect: self.local.add(args[-1])
            return ''
        if args[:2] == ['docker', 'compose']:
            cfg = yaml.safe_load(Path(args[3]).read_text(encoding='utf-8'))
            if args[4] == 'config': return json.dumps(cfg)
            if args[4] == 'build':
                assert args[5:]
                self.writes.append(('build', tuple(args[5:])))
                for name in args[5:]: self.local.add(cfg['services'][name]['image'])
                kwargs['log']('Docker build output')
                return ''
        raise AssertionError(args)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ('schemas', 'labs'):
            shutil.copytree(ROOT/name, self.root/name)
        self.engine = Engine()
        self.ops = OperationService()
        self.addCleanup(self.ops.close)
        self.addCleanup(self.engine.release.set)
        self.svc = CatalogManagement(LocalCatalogManagementAdapter(self.root, self.engine))
        self.client = TestClient(create_app(build_dashboard_queries(self.root), self.svc, self.ops), base_url='http://127.0.0.1')
        self.addCleanup(self.client.close)

    def post(self, path, action):
        response = self.client.post(APP+path, headers=headers(action))
        self.assertEqual(response.status_code, 202, response.text)
        return response.json()['id']

    def wait(self, oid, state='SUCCEEDED'):
        until = monotonic()+5
        while monotonic()<until:
            row = self.client.get('/api/v1/operations/'+oid).json()
            if row['state'] in ('SUCCEEDED', 'FAILED'):
                self.assertEqual(row['state'], state, row)
                return row
            sleep(.01)
        self.fail('Operation not finished')

    def test_exact_dashboard_case_prepare(self):
        before = self.client.get(APP+'/images').json()
        self.assertEqual(before['readiness'], 'NOT_READY')
        row = self.wait(self.post('/prepare','prepare'))
        self.assertEqual(self.engine.writes, [('pull',GOAT)])
        self.assertEqual(row['result']['pulled'], [GOAT])
        self.assertEqual(set(row['result']['skipped']), {JUICE,TERM})
        self.assertEqual(self.client.get(APP+'/images').json()['readiness'], 'READY')
        self.assertFalse((self.root/'runtime/ghde-labs.sqlite3').exists())

    def test_prepare_all_missing_pulls_then_builds(self):
        self.engine.local.clear()
        self.wait(self.post('/prepare','prepare'))
        self.assertEqual(self.engine.writes, [('pull',JUICE),('pull',GOAT),('build',('workstation',))])

    def test_prepare_ready_is_noop(self):
        self.engine.local.add(GOAT)
        row = self.wait(self.post('/prepare','prepare'))
        self.assertEqual(self.engine.writes, [])
        self.assertEqual(set(row['result']['skipped']), {JUICE,GOAT,TERM})

    def test_individual_pull_and_update(self):
        self.wait(self.post('/images/webgoat/pull','pull'))
        self.wait(self.post('/images/webgoat/pull','pull'))
        self.assertEqual(self.engine.writes, [('pull',GOAT),('pull',GOAT)])

    def test_pull_missing_never_builds(self):
        self.engine.local.remove(TERM)
        row = self.wait(self.post('/pull','pull_missing'))
        self.assertEqual(self.engine.writes, [('pull',GOAT)])
        self.assertEqual(row['result']['readiness'], 'NOT_READY')

    def test_individual_rebuild(self):
        self.wait(self.post('/images/workstation/rebuild','rebuild'))
        self.assertEqual(self.engine.writes, [('build',('workstation',))])

    def test_unknown_engine_is_not_missing(self):
        self.engine.offline = True
        self.assertEqual(self.client.get(APP+'/images').json()['readiness'], 'UNKNOWN')
        self.wait(self.post('/prepare','prepare'), 'FAILED')
        self.assertEqual(self.engine.writes, [])

    def test_command_success_without_image_is_failure(self):
        self.engine.no_effect = True
        row = self.wait(self.post('/images/webgoat/pull','pull'), 'FAILED')
        self.assertIn('Image not available', row['error'])

    def test_failed_pull_stops_before_build_and_keeps_logs(self):
        self.engine.local.remove(TERM)
        self.engine.fail_pull = True
        oid = self.post('/prepare','prepare')
        self.wait(oid,'FAILED')
        self.assertEqual(self.engine.writes, [('pull',GOAT)])
        logs = self.client.get('/api/v1/operations/'+oid+'/logs').json()['logs']
        self.assertIn('Docker pull output', logs)
        self.assertIn('Proxy refused connection', logs)

    def test_rejects_undeclared_or_wrong_service(self):
        for path, action in [('/images/workstation/pull','pull'),('/images/webgoat/rebuild','rebuild'),('/images/unknown/pull','pull')]:
            self.assertEqual(self.client.post(APP+path,headers=headers(action)).status_code,409)
        self.assertEqual(self.engine.writes, [])

    def test_same_origin_and_action_required(self):
        for path, action in [('/prepare','prepare'),('/pull','pull_missing'),('/images/webgoat/pull','pull'),('/images/workstation/rebuild','rebuild')]:
            for h in [{}, {'Origin':'http://evil.test','X-GHDE-Action':action},headers('wrong')]:
                self.assertEqual(self.client.post(APP+path,headers=h).status_code,403)
        self.assertEqual(self.engine.writes, [])

    def test_serialized_across_build_and_pull(self):
        self.engine.release.clear()
        oid = self.post('/images/webgoat/pull','pull')
        self.assertTrue(self.engine.entered.wait(2))
        self.assertEqual(self.client.post(APP+'/build',headers=headers('build')).status_code,409)
        self.assertEqual(self.client.post(APP+'/prepare',headers=headers('prepare')).status_code,409)
        self.engine.release.set()
        self.wait(oid)

    def test_missing_compose(self):
        (self.root/'labs'/LAB/'compose.yaml').unlink()
        self.assertEqual(self.client.post(APP+'/prepare',headers=headers('prepare')).status_code,409)
        self.assertEqual(self.engine.writes, [])

    def test_shared_external_reference_pulled_once(self):
        path = self.root/'labs'/LAB/'compose.yaml'
        cfg = yaml.safe_load(path.read_text(encoding='utf-8'))
        cfg['services']['second-goat'] = dict(cfg['services']['webgoat'])
        path.write_text(yaml.safe_dump(cfg),encoding='utf-8')
        self.wait(self.post('/prepare','prepare'))
        self.assertEqual(self.engine.writes,[('pull',GOAT)])

    def test_cli_reuses_preparation_service(self):
        with patch('ghde_labs.infrastructure.adapters.catalog_management.LocalCatalogManagementAdapter', return_value=LocalCatalogManagementAdapter(self.root,self.engine)):
            self.assertEqual(main(['--root',str(self.root),'lab','prepare',LAB]),0)
        self.assertEqual(self.engine.writes,[('pull',GOAT)])

    def test_html_shell_has_controls(self):
        page = self.client.get('/labs/'+LAB).text
        self.assertIn('Préparer le laboratoire',page)
        self.assertIn('Télécharger les images manquantes',page)
        js = self.client.get('/static/js/lab_detail.js').text
        self.assertIn('Pull / Update',js)
        self.assertNotIn('innerHTML',js)
        self.assertEqual(self.engine.writes,[])
