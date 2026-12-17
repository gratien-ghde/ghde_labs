"""Workstation editor HTTP, filesystem isolation and gateway contracts."""
import importlib.util
import os
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.parse import urlsplit
import httpx
import yaml

from ghde_labs.application.gateway import endpoint_id, label_for
from ghde_labs.models import SessionState
from ghde_labs.validation import CatalogManager
from ghde_labs.web.gateway import COOKIE

ROOT = Path(__file__).resolve().parents[2]
EDITOR = ROOT/'images/terminal/editor/server.py'
HEADERS = {'X-GHDE-Editor':'workspace-v1'}
POSIX = os.name == 'posix' and hasattr(os,'O_NOFOLLOW') and hasattr(os,'geteuid') and os.geteuid()!=0

if POSIX:
    spec = importlib.util.spec_from_file_location('ghde_workstation_editor',EDITOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)


class EditorManifestTests(unittest.TestCase):
    def test_both_labs_publish_editor_privately_and_share_image(self):
        for lab in CatalogManager(ROOT).list().values():
            cfg = yaml.safe_load(lab.compose_file.read_text())
            work = cfg['services']['workstation']
            self.assertEqual(work['image'],'ghde-terminal:0.2.2-dev')
            self.assertEqual([(a.port,a.type) for a in lab.access if a.service=='workstation'],
                             [(7681,'terminal'),(7682,'editor')])
            self.assertEqual({(p['target'],p['host_ip']) for p in work['ports']},
                             {(7681,'127.0.0.1'),(7682,'127.0.0.1')})
            self.assertIn('7682/healthz',str(work['healthcheck']))
            self.assertIn('no-new-privileges:true',work['security_opt'])
        docker=(ROOT/'images/terminal/Dockerfile').read_text()
        self.assertIn('vim nano tree',docker)
        self.assertIn('USER student',docker)
        self.assertIn('COPY editor/',docker)
        self.assertIn('EXPOSE 7681 7682',docker)


@unittest.skipUnless(POSIX,'Linux non-root editor filesystem contract')
class EditorHTTPTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'workspace';self.root.mkdir()
        (self.root/'projects').mkdir()
        (self.root/'livrable').mkdir()
        self.outside=Path(tmp.name)/'secret.txt';self.outside.write_text('outside')
        self.server=module.EditorServer(('127.0.0.1',0),module.Workspace(self.root))
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.server.shutdown);self.addCleanup(self.server.server_close)
        self.client=httpx.Client(base_url='http://127.0.0.1:'+str(self.server.server_port),headers=HEADERS,trust_env=False)
        self.addCleanup(self.client.close)

    def get(self,method,path):
        return self.client.get('/api/'+method,params={'path':path})

    def test_create_edit_read_and_terminal_conflict(self):
        self.assertEqual(self.client.get('/healthz').json(),{'status':'ok'})
        self.assertEqual(self.client.get('/').status_code,200)
        created=self.client.post('/api/create',json={'path':'projects/TP01','kind':'directory'})
        self.assertEqual(created.status_code,201,created.text)
        self.assertEqual(self.client.post('/api/create',json={'path':'projects/TP01/épreuve.py','kind':'file'}).status_code,201)
        path='projects/TP01/épreuve.py'
        obj=self.get('read',path).json()
        result=self.client.post('/api/save',json={'path':path,'content':'print("bonjour")\n','revision':obj['revision']})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual((self.root/path).read_bytes(),b'print("bonjour")\n')
        # The existing artifact store captures the same workspace bytes.
        from ghde_labs.learning.artifacts import FilesystemArtifactStore
        from uuid import uuid4
        from zipfile import ZipFile
        store=FilesystemArtifactStore(self.root.parent/'artifacts')
        artifact=store.put_path(self.root,str(uuid4()))
        exported=self.root.parent/'workspace.zip'
        store.export(artifact,exported)
        with ZipFile(exported) as z:
            self.assertEqual(z.read(path),b'print("bonjour")\n')
        (self.root/path).write_text('terminal edit')
        conflict=self.client.post('/api/save',json={'path':path,'content':'browser edit','revision':result.json()['revision']})
        self.assertEqual(conflict.status_code,409)
        self.assertEqual((self.root/path).read_text(),'terminal edit')
        self.assertEqual(self.get('read',path).json()['content'],'terminal edit')
        self.assertEqual(self.client.post('/api/create',json={'path':'projects/TP01/ÉPREUVE.py','kind':'file'}).status_code,409)

    def test_traversal_symlinks_hardlinks_special_files_and_binary(self):
        (self.root/'link').symlink_to(self.outside)
        (self.root/'dirlink').symlink_to(self.outside.parent,target_is_directory=True)
        os.link(self.outside,self.root/'hard')
        os.mkfifo(self.root/'pipe')
        (self.root/'binary.bin').write_bytes(b'\x00\xff')
        for path in ('../secret.txt','/etc/passwd','projects/../../secret.txt','dirlink/secret.txt','link','hard','pipe'):
            with self.subTest(path=path):
                self.assertIn(self.get('read',path).status_code,(400,403))
        self.assertEqual(self.get('read','binary.bin').status_code,415)
        self.assertEqual(self.client.post('/api/create',json={'path':'dirlink/pwn','kind':'file'}).status_code,403)
        self.assertFalse((self.outside.parent/'pwn').exists())
        self.assertEqual(self.outside.read_text(),'outside')
        listing=self.get('list','').json()
        self.assertEqual(listing['skipped'],4)
        self.assertEqual(self.client.get('/server.py').status_code,404)

    def test_size_read_only_and_missing(self):
        (self.root/'large.txt').write_bytes(b'x'*(module.MAX_TEXT+1))
        self.assertEqual(self.get('read','large.txt').status_code,413)
        (self.root/'read-only.txt').write_text('reference')
        (self.root/'read-only.txt').chmod(0o444)
        data=self.get('read','read-only.txt').json()
        self.assertFalse(data['writable'])
        r=self.client.post('/api/save',json={'path':'read-only.txt','content':'new','revision':data['revision']})
        self.assertEqual(r.status_code,403)
        self.assertEqual(self.get('read','does-not-exist').status_code,404)
        self.assertEqual(self.client.post('/api/save',json={'path':'x','content':'x','revision':'bad'}).status_code,400)

    def test_web_guards_no_cors_and_static_security_headers(self):
        r=self.client.get('/',headers={'Sec-Fetch-Site':'cross-site'})
        self.assertIn("frame-ancestors 'none'",r.headers['Content-Security-Policy'])
        self.assertNotIn('Access-Control-Allow-Origin',r.headers)
        self.assertEqual(self.client.get('/api/list?path=',headers={'X-GHDE-Editor':'invalid'}).status_code,403)
        self.assertEqual(self.client.get('/api/list?path=',headers={'Sec-Fetch-Site':'cross-site'}).status_code,403)
        self.assertEqual(self.client.post('/api/create',json={'path':'forbidden','kind':'file'},
                        headers={'Sec-Fetch-Site':'same-site'}).status_code,403)
        self.assertFalse((self.root/'forbidden').exists())
        self.assertEqual(self.client.post('/api/create',content='path=forbidden',headers={'Content-Type':'text/plain'}).status_code,415)


@unittest.skipUnless(POSIX,'Linux non-root editor gateway contract')
class EditorGatewayTests(unittest.TestCase):
    def test_session_scoped_editor_via_gateway_and_revocation(self):
        from fastapi.testclient import TestClient
        from test_sprint041_gateway import GatewayTests, PORTAL
        GatewayTests.setUpClass()
        fixture=GatewayTests()
        try:
            fixture.setUp()
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                servers=[]
                try:
                    for sid in (fixture.a,fixture.b):
                        path=root/sid;path.mkdir();(path/'id.txt').write_text(sid)
                        server=module.EditorServer(('127.0.0.1',0),module.Workspace(path))
                        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                        servers.append((server,thread))
                        item={'service':'workstation','container_port':7682,'type':'editor',
                              'url':f'http://127.0.0.1:{server.server_port}/'}
                        fixture.repo.update_session(sid,SessionState.RUNNING,{'access':[item]})
                    endpoint=endpoint_id(item)
                    origin=fixture.d.app_origin(label_for(fixture.a,endpoint))
                    other_origin=fixture.d.app_origin(label_for(fixture.b,endpoint))
                    link=fixture.portal.post(fixture.p+'launch',json={'endpoint':endpoint},
                          headers={'Origin':PORTAL,'X-GHDE-Action':'gateway-launch'}).json()['url']
                    with TestClient(fixture.app,base_url=origin) as client, TestClient(fixture.app,base_url=other_origin) as other:
                        self.assertEqual(client.get('/api/list?path=',headers=HEADERS).status_code,401)
                        r=client.post('/_ghde/activate',json={'token':urlsplit(link).fragment},
                            headers={'Origin':origin,'X-GHDE-Action':'gateway-activate'})
                        self.assertEqual(r.status_code,200,r.text)
                        self.assertEqual(client.get('/api/read?path=id.txt',headers=HEADERS).json()['content'],fixture.a)
                        self.assertEqual(other.get('/api/read?path=id.txt',headers={**HEADERS,
                            'Cookie':COOKIE+'='+client.cookies.get(COOKIE)}).status_code,401)
                        r=client.post('/api/create',json={'path':'new.txt','kind':'file'},headers={**HEADERS,'Origin':origin})
                        self.assertEqual(r.status_code,201,r.text)
                        self.assertTrue((root/fixture.a/'new.txt').is_file())
                        self.assertFalse((root/fixture.b/'new.txt').exists())
                        self.assertEqual(client.post('/api/create',json={'path':'cross.txt','kind':'file'},
                            headers={**HEADERS,'Origin':other_origin}).status_code,403)
                        r=client.post('/api/upload?path=payload.bin',content=b'\x00\xff',headers={**HEADERS,'Origin':origin,'Content-Type':'application/octet-stream'})
                        self.assertEqual(r.status_code,201,r.text)
                        self.assertEqual((root/fixture.a/'payload.bin').read_bytes(),b'\x00\xff')
                        self.assertFalse((root/fixture.b/'payload.bin').exists())
                        ticket=client.post('/api/download-ticket',json={'path':'payload.bin','archive':False},headers={**HEADERS,'Origin':origin}).json()['url']
                        self.assertEqual(client.get(ticket).content,b'\x00\xff')
                        self.assertEqual(other.get(ticket,headers={'Cookie':COOKIE+'='+client.cookies.get(COOKIE)}).status_code,401)
                        self.assertEqual(other.post('/api/delete',json={'path':'payload.bin'},headers={**HEADERS,'Origin':other_origin,'Cookie':COOKIE+'='+client.cookies.get(COOKIE)}).status_code,401)
                        pb=f'/participant/s/{fixture.b}/api/'
                        token_b=fixture.svc.issue(fixture.b,1)['invitation_url'].split('#')[1]
                        self.assertEqual(fixture.portal.post(pb+'activate',json={'token':token_b},headers={'Origin':PORTAL,'X-GHDE-Action':'participant-activate'}).status_code,200)
                        link_b=fixture.portal.post(pb+'launch',json={'endpoint':endpoint},headers={'Origin':PORTAL,'X-GHDE-Action':'gateway-launch'}).json()['url']
                        self.assertEqual(other.post('/_ghde/activate',json={'token':urlsplit(link_b).fragment},headers={'Origin':other_origin,'X-GHDE-Action':'gateway-activate'}).status_code,200)
                        self.assertEqual(other.get(ticket).status_code,404)
                        self.assertEqual(other.get('/api/read?path=id.txt',headers=HEADERS).json()['content'],fixture.b)
                        self.assertEqual(other.post('/api/delete',json={'path':'payload.bin'},headers={**HEADERS,'Origin':other_origin}).status_code,404)
                        self.assertEqual(client.get(ticket).content,b'\x00\xff')
                        fixture.svc.revoke(fixture.a)
                        self.assertEqual(client.get('/api/list?path=',headers=HEADERS).status_code,401)
                        self.assertEqual(client.get(ticket).status_code,401)
                finally:
                    for server,thread in servers:
                        server.shutdown();thread.join(2);server.server_close()
        finally:
            fixture.doCleanups();GatewayTests.tearDownClass()
