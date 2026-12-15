"""Access path contract and read-only diagnostics (simulated Docker)."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock
from uuid import uuid4
from fastapi.testclient import TestClient
from ghde_labs.application.session_management import SessionManagement
from ghde_labs.docker_backend import DockerBackend, project_name
from ghde_labs.validation import CatalogManager, ValidationError, validate
from ghde_labs.web.app import create_app

ROOT = Path(__file__).resolve().parents[2]


class AccessDiagnosticsTests(TestCase):
    def setUp(self):
        self.lab = CatalogManager(ROOT).list()['GHDE-APPSEC-001']
        self.session = SimpleNamespace(id=str(uuid4()))
        self.project = project_name(self.session)
        self.calls = []
        self.owner = self.project
        self.cid = 'a' * 64
        self.backend = DockerBackend(self.lab, self.runner)

    def runner(self, args, cwd, **kwargs):
        self.calls.append(args)
        if 'port' in args:
            return '127.0.0.1:' + str(40000 + int(args[-1]))
        if 'config' in args:
            return json.dumps({'services': {'webgoat': {}}})
        if args[:3] == ['docker', 'container', 'inspect']:
            return json.dumps([{'Id': self.cid, 'Config': {'Labels': {'com.docker.compose.project': self.owner, 'com.docker.compose.service': 'webgoat'}, 'Env': ['SECRET=hidden']}, 'State': {'Status': 'running', 'Running': True, 'ExitCode': 0, 'OOMKilled': False, 'Health': {'Status': 'unhealthy', 'Log': [{'ExitCode': 127, 'Output': 'curl: command not found'}]}}}])
        if args[:2] == ['docker', 'logs']:
            kwargs['log']('application output')
            kwargs['log']('stderr output')
            return 'application output'
        if args[:2] == ['docker', 'stats']:
            return json.dumps({'CPUPerc':'1.00%', 'MemUsage':'400MiB / 2GiB', 'MemPerc':'20%', 'PIDs':'22'})
        raise AssertionError(args)

    def observed(self):
        self.backend.inspect = Mock(return_value={'containers': [{'service': 'webgoat', 'name': self.project+'-webgoat-1'}]})

    def test_complete_access_paths_and_default(self):
        urls = {a['container_port']:a['url'] for a in self.backend.access(self.session)['access']}
        self.assertEqual(urls[8080], 'http://127.0.0.1:48080/WebGoat/login')
        self.assertEqual(urls[9090], 'http://127.0.0.1:49090/WebWolf/')
        self.assertTrue(urls[3000].endswith('/'))
        self.assertEqual(CatalogManager(ROOT).list()['GHDE-OT-001'].access[0].path, '/')

    def test_path_validation(self):
        import yaml
        data = yaml.safe_load((ROOT/'labs/GHDE-APPSEC-001/lab.yaml').read_text())
        for path in ('https://evil.invalid/', '//evil.invalid/', '/..', '/a/../b', '/a?x=1', '/a#x', '/a\\b', '/%2f', '/a\n'):
            data['access'][0]['path'] = path
            with self.subTest(path=path), self.assertRaises(ValidationError):
                validate(data, ROOT/'schemas/lab.schema.json')

    def test_diagnostics_owned_read_only(self):
        self.observed()
        d = self.backend.diagnostics(self.session,'webgoat')
        self.assertEqual(d['health'], 'unhealthy')
        self.assertEqual(d['healthchecks'][0]['ExitCode'],127)
        self.assertIn('stderr output',d['logs'])
        self.assertEqual(d['stats']['CPUPerc'],'1.00%')
        self.assertNotIn('SECRET',json.dumps(d))
        self.assertEqual(self.calls[-1][-1],self.cid)

    def test_reject_other_project_before_logs(self):
        self.observed(); self.owner='another-project'
        with self.assertRaisesRegex(ValidationError,'owner'):
            self.backend.diagnostics(self.session,'webgoat')
        self.assertFalse(any(c[:2]==['docker','logs'] for c in self.calls))

    def test_reject_unknown_service(self):
        with self.assertRaisesRegex(ValidationError,'Unknown service'):
            self.backend.diagnostics(self.session,'--all')
        self.assertEqual(len(self.calls),1)

    def test_local_sheet_and_diagnostics_api(self):
        adapter=Mock()
        adapter.list_sessions.return_value=[{'id':self.session.id,'participant_id':'p','group_id':'g','lab_id':self.lab.id,'state':'RUNNING'}]
        adapter.inspect.return_value={'access':self.backend.access(self.session)['access']}
        adapter.diagnostics.return_value={'source':'LIVE','logs':'test'}
        with TestClient(create_app(Mock(),sessions=SessionManagement(adapter)),base_url='http://127.0.0.1:8765') as client:
            base='/api/v1/sessions/'+self.session.id
            sheet=client.get(base+'/access-sheet')
            self.assertEqual(sheet.status_code,200)
            self.assertEqual(sheet.json()['scope'],'LOCAL_ONLY')
            self.assertEqual(sheet.json()['access'][2]['url'],'http://127.0.0.1:48080/WebGoat/login')
            self.assertEqual(client.get(base+'/diagnostics/webgoat').json()['logs'],'test')
            adapter.diagnostics.assert_called_once_with(self.session.id,'webgoat')
            adapter.inspect.return_value={'access':[]}
            self.assertEqual(client.get(base+'/access-sheet').status_code,409)
            self.assertEqual(client.get('/api/v1/sessions/absent/access-sheet').status_code,404)
