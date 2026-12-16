import json
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
from fastapi.testclient import TestClient
from ghde_labs.deployment import Deployment
from ghde_labs.lan import lan_plan, check_lan, check_docker
from ghde_labs.web.participant_app import create_participant_app


D = Deployment(mode='lan', public_base_url='http://portal.ghde.test:8766',
               bind_host='192.168.50.10', lan_cidr='192.168.50.0/24',
               app_domain='apps.ghde-labs.test', lan_isolation_verified=True)


class LanTests(unittest.TestCase):
    def test_draft_does_not_activate_or_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp)/'config'; config.mkdir()
            active = config/'deployment.yaml'; active.write_text('original')
            plan = lan_plan(tmp, D.bind_host, D.lan_cidr)
            self.assertEqual(active.read_text(), 'original')
            self.assertIn('address=/apps.ghde-labs.test/192.168.50.10', plan['dnsmasq'])
            draft = config/'deployment.lan.yaml'
            with self.assertRaises(ValueError): Deployment.load(tmp, draft)
            self.assertFalse(Deployment.load(tmp, draft, allow_unverified_lan=True).lan_isolation_verified)
            with self.assertRaises(FileExistsError): lan_plan(tmp, D.bind_host, D.lan_cidr)

    def test_private_cidr_validation(self):
        self.assertEqual(D.validate(), D)
        for config in [replace(D, lan_cidr='192.168.51.0/24'), replace(D, lan_cidr='0.0.0.0/0'),
                       replace(D, lan_cidr=''), replace(D, bind_host='192.168.50.0'),
                       replace(D, bind_host='192.0.2.10', lan_cidr='192.0.2.0/24')]:
            with self.assertRaises(ValueError): config.validate()
        self.assertTrue(D.permits_peer('192.168.50.21'))
        for addr in ('192.168.51.1','127.0.0.1','::1',None): self.assertFalse(D.permits_peer(addr))

    def test_lan_gate_checks_peer_not_forwarded_headers(self):
        svc = SimpleNamespace(deployment=D, adapter=Mock(), clock=lambda: 0)
        app = create_participant_app(svc)
        with TestClient(app, base_url=D.public_base_url, client=('192.168.50.25', 12345)) as c:
            self.assertEqual(c.get('/_ghde/health').json(), {'service':'ghde-participant','mode':'lan'})
        with TestClient(app, base_url=D.public_base_url, client=('192.168.51.25', 12345)) as c:
            self.assertEqual(c.get('/_ghde/health',headers={'X-Forwarded-For':'192.168.50.25'}).status_code,403)
            from starlette.websockets import WebSocketDisconnect
            with self.assertRaises(WebSocketDisconnect):
                with c.websocket_connect('/ws'): pass
        origin = D.app_origin('s'+'a'*32+'-'+'0'*12)
        with TestClient(app, base_url=origin, client=('192.168.51.25', 12345)) as c:
            self.assertEqual(c.get('/').status_code,403)
            with self.assertRaises(WebSocketDisconnect):
                with c.websocket_connect('/ws'): pass

    def test_check_read_only_and_dns_failure(self):
        report = check_lan(replace(D,lan_isolation_verified=False), resolver=lambda h:[D.bind_host],
                           bind=lambda ip:None, docker_check=lambda:('PASS','test'))
        self.assertTrue(report['passed'])
        self.assertEqual(report['checks'][-1]['status'],'WARN')
        report = check_lan(D, resolver=lambda h:['192.168.50.99'], bind=lambda ip:None,
                           docker_check=lambda:('PASS','test'))
        self.assertFalse(report['passed'])

    def test_live_probe(self):
        def handler(request):
            if request.url.host == D.hostname:
                return httpx.Response(200,json={'service':'ghde-participant','mode':'lan'})
            return httpx.Response(401,json={'detail':'Open this application from your participant portal'})
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            report = check_lan(D, live=True, resolver=lambda h:[D.bind_host], bind=lambda ip:None,
                               docker_check=lambda:('PASS','test'), http_client=client)
            self.assertTrue(report['passed'])
            self.assertTrue(all(x['status']=='PASS' for x in report['checks']))

    def test_docker_bindings(self):
        row = {'Name':'/lab','Config':{'Labels':{'com.docker.compose.project':'ghde-s-test'}},
               'HostConfig':{'PortBindings':{'7681/tcp':[{'HostIp':'127.0.0.1'}]}}}
        def run(args): return 'id' if args[0]=='ps' else json.dumps([row])
        self.assertEqual(check_docker(run)[0],'PASS')
        row['HostConfig']['PortBindings']['7681/tcp'][0]['HostIp']='0.0.0.0'
        self.assertEqual(check_docker(run)[0],'FAIL')
        self.assertEqual(check_docker(lambda args:'')[0],'WARN')
