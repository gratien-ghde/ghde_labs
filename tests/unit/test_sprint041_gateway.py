"""Real loopback HTTP/WS fixture, simulated lab discovery, actual SQLite auth."""
import tempfile
import shutil
import socket
import threading
import time
import unittest
from pathlib import Path
import uvicorn
from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from ghde_labs.deployment import Deployment
from ghde_labs.application.participant_access import ParticipantAccess
from ghde_labs.application.gateway import endpoint_id, label_for
from ghde_labs.infrastructure.adapters.participant_access import SQLiteParticipantAccessAdapter
from ghde_labs.storage import SessionRepository
from ghde_labs.models import SessionState
from ghde_labs.web.participant_app import create_participant_app
from ghde_labs.web.gateway import COOKIE
from ghde_labs.wiring import build_group_management

ROOT=Path(__file__).resolve().parents[2]
PORTAL='http://localhost:8766'

class FakeSessions:
    def __init__(self,repo): self.repo=repo
    def inspect(self,sid): return self.repo.resources(sid)

class GatewayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app=FastAPI()
        @app.get('/echo')
        def echo(req: Request):
            r=JSONResponse({'query':req.url.query,'cookies':dict(req.cookies)})
            r.set_cookie('app_cookie','ok',domain='localhost')
            r.set_cookie(COOKIE,'forged')
            return r
        @app.get('/echo-p2')
        def echo_p2(): return JSONResponse({'participant':'p2'})
        @app.get('/redirect')
        def redirect(): return RedirectResponse(f'http://127.0.0.1:{cls.port}/echo?x=1')
        @app.websocket('/ws')
        async def websocket(ws: WebSocket):
            await ws.accept(subprotocol='tty' if 'tty' in ws.scope.get('subprotocols',[]) else None)
            try:
                while True: await ws.send_text(await ws.receive_text())
            except WebSocketDisconnect: pass
        sock=socket.socket();sock.bind(('127.0.0.1',0));cls.port=sock.getsockname()[1]
        cls.server=uvicorn.Server(uvicorn.Config(app,log_level='error',access_log=False))
        cls.thread=threading.Thread(target=cls.server.run,kwargs={'sockets':[sock]},daemon=True);cls.thread.start()
        for _ in range(100):
            if cls.server.started: break
            time.sleep(.02)
        if not cls.server.started: raise RuntimeError('fixture failed to start')
    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit=True;cls.thread.join(timeout=5)
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name)
        for name in ('schemas','labs','config'): shutil.copytree(ROOT/name,root/name)
        g=build_group_management(root);g.create({'id':'demo','name':'Demo'})
        for p in ('p1','p2'):g.add_participant('demo',{'id':p,'display_name':p,'labs':['GHDE-APPSEC-001']})
        self.repo=SessionRepository(root/'runtime/ghde-labs.sqlite3');self.a,self.b=[s.id for s in self.repo.list_sessions()]
        self.item={'service':'workstation','container_port':7681,'type':'terminal','url':f'http://127.0.0.1:{self.port}/echo'}
        for sid in (self.a,self.b):self.repo.update_session(sid,SessionState.RUNNING,{'access':[self.item]})
        self.endpoint=endpoint_id(self.item);self.d=Deployment(mode='local')
        self.svc=ParticipantAccess(SQLiteParticipantAccessAdapter(self.repo.path),FakeSessions(self.repo),deployment=self.d)
        self.app=create_participant_app(self.svc);self.portal=TestClient(self.app,base_url=PORTAL);self.addCleanup(self.portal.close)
        self.origin=self.d.app_origin(label_for(self.a,self.endpoint));self.client=TestClient(self.app,base_url=self.origin);self.addCleanup(self.client.close)
        self.p=f'/participant/s/{self.a}/api/'
        token=self.svc.issue(self.a,1)['invitation_url'].split('#')[1]
        self.assertEqual(self.portal.post(self.p+'activate',json={'token':token},headers={'Origin':PORTAL,'X-GHDE-Action':'participant-activate'}).status_code,200)
    def launch(self):
        r=self.portal.post(self.p+'launch',json={'endpoint':self.endpoint},headers={'Origin':PORTAL,'X-GHDE-Action':'gateway-launch'})
        self.assertEqual(r.status_code,200,r.text);return r.json()['url']
    def activate(self,url=None,client=None,origin=None):
        return (client or self.client).post('/_ghde/activate',json={'token':(url or self.launch()).split('#')[1]},headers={'Origin':origin or self.origin,'X-GHDE-Action':'gateway-activate'})
    def test_gateway_links_and_http(self):
        data=self.portal.get(self.p+'session').json();self.assertNotIn('127.0.0.1',str(data));self.assertEqual(data['access'][0]['endpoint'],self.endpoint)
        self.assertEqual(self.client.get('/echo').status_code,401)
        self.assertEqual(self.activate().status_code,200)
        r=self.client.get('/echo?q=a%20b');self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['query'],'q=a%20b');self.assertNotIn(COOKIE,r.json()['cookies'])
        self.assertEqual(len(r.headers.get_list('set-cookie')),1);self.assertNotIn('Domain=',r.headers['set-cookie'])
        self.assertEqual(self.client.get('/redirect',follow_redirects=False).headers['location'],self.origin+'/echo?x=1')
    def test_hot_path_shares_live_probe_between_endpoints_and_revokes_immediately(self):
        from unittest.mock import Mock
        second={**self.item,'container_port':7682,'type':'editor'}
        self.repo.update_session(self.a,SessionState.RUNNING,{'access':[self.item,second]})
        self.assertEqual(self.activate().status_code,200)
        ep2=endpoint_id(second)
        url2=self.portal.post(self.p+'launch',json={'endpoint':ep2},headers={'Origin':PORTAL,'X-GHDE-Action':'gateway-launch'}).json()['url']
        origin2=self.d.app_origin(label_for(self.a,ep2))
        sessions=self.svc.sessions
        sessions.gateway_access=Mock(return_value=[self.item,second])
        with TestClient(self.app,base_url=origin2) as editor:
            self.assertEqual(self.activate(url2,editor,origin2).status_code,200)
            self.assertEqual(self.client.get('/echo').status_code,200)
            self.assertEqual(editor.get('/echo').status_code,200)
            self.assertEqual(sessions.gateway_access.call_count,1)
            self.svc.revoke(self.a)
            self.assertEqual(editor.get('/echo').status_code,401)
            self.assertEqual(self.client.get('/echo').status_code,401)

    def test_ticket_one_use_bound_to_session(self):
        url=self.launch();other_origin=self.d.app_origin(label_for(self.b,self.endpoint))
        with TestClient(self.app,base_url=other_origin) as other:
            self.assertEqual(self.activate(url,other,other_origin).status_code,401)
        self.assertEqual(self.activate(url).status_code,200);self.assertEqual(self.activate(url).status_code,401)
    def test_revocation_and_stopped(self):
        self.activate();self.repo.update_session(self.a,SessionState.STOPPED,{})
        self.assertEqual(self.client.get('/echo').status_code,401)
        self.repo.update_session(self.a,SessionState.RUNNING,{'access':[self.item]})
        self.assertEqual(self.client.get('/echo').status_code,200)
        self.svc.revoke(self.a);self.assertEqual(self.client.get('/echo').status_code,401)
    def test_other_origin_and_cross_origin(self):
        self.activate();other_origin=self.d.app_origin(label_for(self.b,self.endpoint))
        with TestClient(self.app,base_url=other_origin) as other:
            self.assertEqual(other.get('/echo',headers={'Cookie':f'{COOKIE}={self.client.cookies.get(COOKIE)}'}).status_code,401)
        self.assertEqual(self.client.get('/echo',headers={'Origin':PORTAL}).status_code,403)
        self.assertEqual(self.client.get('/echo',headers={'Sec-Fetch-Dest':'serviceworker'}).status_code,403)
        self.assertEqual(self.client.get('/echo',headers={'Host':'evil.test'}).status_code,400)
    def test_websocket_echo_and_revocation(self):
        self.assertEqual(self.activate().status_code,200)
        with self.client.websocket_connect(self.origin.replace('http://','ws://')+'/ws',headers={'Origin':self.origin},subprotocols=['tty']) as ws:
            self.assertEqual(ws.accepted_subprotocol,'tty');ws.send_text('hello');self.assertEqual(ws.receive_text(),'hello')
            self.svc.revoke(self.a)
            with self.assertRaises(WebSocketDisconnect): ws.receive_text()
    def test_stable_origin_after_port_change(self):
        first=self.launch().split('#')[0];self.item['url']='http://127.0.0.1:54321/echo'
        self.repo.update_session(self.a,SessionState.RUNNING,{'access':[self.item]})
        self.assertEqual(self.launch().split('#')[0],first)

    def test_two_participants_in_same_browser_launch_own_origin(self):
        item_b={**self.item,'url':f'http://127.0.0.1:{self.port}/echo-p2'}
        self.repo.update_session(self.b,SessionState.RUNNING,{'access':[item_b]})
        pb=f'/participant/s/{self.b}/api/'
        token=self.svc.issue(self.b,1)['invitation_url'].split('#')[1]
        self.assertEqual(self.portal.post(pb+'activate',json={'token':token},headers={'Origin':PORTAL,'X-GHDE-Action':'participant-activate'}).status_code,200)
        self.assertEqual(self.portal.get(self.p+'session').json()['participant_id'],'p1')
        self.assertEqual(self.portal.get(pb+'session').json()['participant_id'],'p2')
        url_a=self.launch()
        url_b=self.portal.post(pb+'launch',json={'endpoint':self.endpoint},headers={'Origin':PORTAL,'X-GHDE-Action':'gateway-launch'}).json()['url']
        origin_b=self.d.app_origin(label_for(self.b,self.endpoint))
        self.assertTrue(url_a.startswith(self.origin+'/_ghde/activate#'))
        self.assertTrue(url_b.startswith(origin_b+'/_ghde/activate#'))
        # A stale tab, or a request carrying another participant's cookie, must fail closed.
        from ghde_labs.web.participant_app import COOKIE as PORTAL_COOKIE
        cookie_b=self.portal.cookies.get(PORTAL_COOKIE,path=f'/participant/s/{self.b}/')
        headers={'Origin':PORTAL,'X-GHDE-Action':'gateway-launch','Cookie':f'{PORTAL_COOKIE}={cookie_b}'}
        self.assertEqual(self.portal.post(self.p+'launch',json={'endpoint':self.endpoint},headers=headers).status_code,403)
        self.assertEqual(self.portal.post('/participant/api/launch',json={'endpoint':self.endpoint},headers=headers).status_code,410)
        self.assertEqual(self.activate(url_a).status_code,200)
        with TestClient(self.app,base_url=origin_b) as b:
            self.assertEqual(self.activate(url_b,b,origin_b).status_code,200)
            self.assertEqual(b.get('/echo-p2').json(),{'participant':'p2'})
        self.assertEqual(self.client.get('/echo').status_code,200)

class DeploymentTests(unittest.TestCase):
    def test_profiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'profile.yaml';self.assertEqual(Deployment.load(tmp).mode,'local-demo')
            p.write_text((ROOT/'config/deployment.local.example.yaml').read_text());self.assertTrue(Deployment.load(tmp,p).gateway)
            text=(ROOT/'config/deployment.lan.example.yaml').read_text();p.write_text(text)
            with self.assertRaises(ValueError):Deployment.load(tmp,p)
            p.write_text(text.replace('verified: false','verified: true'));self.assertEqual(Deployment.load(tmp,p).mode,'lan')
            p.write_text('mode: online\npublic_base_url: https://labs.example.org\n')
            with self.assertRaisesRegex(ValueError,'reserved'):Deployment.load(tmp,p)
