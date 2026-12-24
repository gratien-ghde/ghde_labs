import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import httpx

from ghde_labs.cli import main
from ghde_labs.docker_backend import project_name
from ghde_labs.infrastructure.adapters.learning_runtime import DockerCollectorRuntime, bounded_command, unpack_evidence
from ghde_labs.learning.collectors import CollectionEngine
from ghde_labs.models import SessionState
from ghde_labs.storage import SessionRepository
from ghde_labs.validation import CatalogManager, ParticipantManager, ValidationError
from ghde_labs.wiring import build_learning_engine

ROOT = Path(__file__).resolve().parents[2]


def tar_entry(tar, name, content=None, kind=None):
    info = tarfile.TarInfo(name)
    if kind is not None:
        info.type = kind
    elif content is None:
        info.type = tarfile.DIRTYPE
    else:
        info.size = len(content)
    if kind in (tarfile.SYMTYPE, tarfile.LNKTYPE):
        info.linkname = '../outside'
    tar.addfile(info, io.BytesIO(content) if content is not None else None)


class FakeDocker:
    def __init__(self):
        self.calls = []
        self.commands = []
        self.wrong_owner = False
        self.missing = False
        self.remote = False
        self.state = 'running'
        self.fail_copy = False
        self.exit_code = 0
        self.bind = '127.0.0.1'
        self.sessions = {}
        self.inspect_calls = 0

    def factory(self, lab):
        return self

    def validate(self, session):
        return 'hash', {'workstation','juice-shop','webgoat'}

    def register(self, session):
        for service, suffix in [('workstation','a'),('juice-shop','b')]:
            cid = session.id.replace('-', '') + suffix*32
            self.sessions[(project_name(session),service)] = cid

    def runner(self, args, cwd, **kwargs):
        self.calls.append(args)
        if args[:3] == ['docker','ps','-aq']:
            p, s = [value.split('=',2)[-1] for value in (args[4],args[6])]
            return '' if self.missing else self.sessions[(p,s)]
        if args[:3] == ['docker','container','inspect']:
            self.inspect_calls += 1
            cid = args[3]
            (project, service), actual = next((k,v) for k,v in self.sessions.items() if v.startswith(cid))
            return json.dumps([{'Id':actual, 'Config':{'Labels':{
                'com.docker.compose.project': 'wrong' if self.wrong_owner else project,
                'com.docker.compose.service': service}}, 'State':{'Status':self.state},
                'NetworkSettings':{'Ports':{'3000/tcp':[{'HostIp':self.bind,'HostPort':'45678'}], '7682/tcp':[{'HostIp':self.bind,'HostPort':'12345'}]}}}])
        if args[:3] == ['docker','context','inspect']:
            return json.dumps('ssh://other' if self.remote else 'npipe:////./pipe/docker_engine')
        raise AssertionError(args)

    def command(self, args, cwd, stdout, stderr, **kwargs):
        self.commands.append(args)
        stderr.write_bytes(b'')
        if args[1] == 'cp':
            if self.fail_copy:
                return 1
            cid, path = args[2].split(':',1)
            name = Path(path).name
            with tarfile.open(stdout,'w') as tar:
                if name == 'project':
                    tar_entry(tar,'project')
                    tar_entry(tar,'project/src')
                    tar_entry(tar,'project/src/main.cpp', cid.encode())
                    tar_entry(tar,'project/empty')
                else:
                    tar_entry(tar,name,json.dumps({'container':cid}).encode())
            return 0
        if args[1] == 'exec':
            stdout.write_bytes(b'uid=1001(student)\n')
            return self.exit_code
        raise AssertionError(args)


class CollectorTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        for name in ('schemas','labs'):
            shutil.copytree(ROOT/name, self.root/name)
        self.repo = SessionRepository(self.root/'runtime/ghde-labs.sqlite3')
        self.catalog = CatalogManager(self.root).list()
        group = {'schema_version':1,'group':{'id':'g','name':'Test'},'participants':[
            {'id':p,'display_name':p,'labs':['GHDE-APPSEC-001']} for p in ('p1','p2')]}
        self.repo.import_group(ParticipantManager(self.root).parse(group,self.catalog),self.catalog)
        self.a,self.b = self.repo.list_sessions()
        self.docker = FakeDocker()
        for s in (self.a,self.b):
            self.repo.update_session(s.id,SessionState.RUNNING,{'project':project_name(s),'config_sha256':'hash'})
            self.docker.register(s)
        self.engine = build_learning_engine(self.root)
        self.attempt = self.engine.start_attempt(self.a.id,'APPSEC-COLLECT-DEMO')['id']
        self.http_calls = []
        self.response_status = 200
        self.response_bytes = b'<html>test</html>'
        def handler(req):
            self.http_calls.append(req)
            # stream= avoids pre-consumed MockTransport response
            return httpx.Response(self.response_status, stream=httpx.ByteStream(self.response_bytes), headers={'Location':'http://external.invalid/'})
        def client(**kwargs):
            self.assertFalse(kwargs['trust_env']); self.assertFalse(kwargs['follow_redirects'])
            return httpx.Client(transport=httpx.MockTransport(handler), **kwargs)
        self.runtime = DockerCollectorRuntime(self.repo,self.catalog,self.docker.factory,self.docker.command,client)
        self.collector = CollectionEngine(self.engine,self.runtime)
        env = patch.dict(os.environ, {'DOCKER_HOST':'','DOCKER_CONTEXT':''})
        env.start(); self.addCleanup(env.stop)

    def test_deliverables_use_only_owned_private_editor(self):
        capture_calls=[]
        def client(**kwargs):
            def handler(req):
                capture_calls.append(req)
                self.assertEqual(req.url.host,'127.0.0.1')
                self.assertEqual(req.url.port,12345)
                if req.method=='POST':
                    self.assertEqual(json.loads(req.content)['path'],'livrable/report.pdf')
                    body=json.dumps({'url':'/api/download?ticket='+'a'*64}).encode()
                else:
                    buffer=io.BytesIO()
                    with zipfile.ZipFile(buffer,'w') as z:
                        z.writestr('report.pdf',b'participant report')
                    body=buffer.getvalue()
                return httpx.Response(200,stream=httpx.ByteStream(body))
            return httpx.Client(transport=httpx.MockTransport(handler),**kwargs)
        runtime=DockerCollectorRuntime(self.repo,self.catalog,self.docker.factory,self.docker.command,client)
        session=self.repo.get_session(self.a.id)
        spec={'type':'deliverables','service':'workstation','format':'zip',
              'targets':[{'path':'livrable/report.pdf','required':True}]}
        for failure in ('wrong_owner','public','remote'):
            self.docker.wrong_owner=failure=='wrong_owner'
            self.docker.bind='0.0.0.0' if failure=='public' else '127.0.0.1'
            self.docker.remote=failure=='remote'
            with self.subTest(failure=failure), self.assertRaises(ValidationError):
                runtime.capture(session,spec,Path(tempfile.mkdtemp(dir=self.root)))
        self.assertEqual(capture_calls,[])
        self.docker.remote=False
        result=runtime.capture(session,spec,Path(tempfile.mkdtemp(dir=self.root)))
        self.assertEqual(result.files[0].read_bytes(),b'participant report')
        self.assertEqual(result.metadata['container_id'],self.docker.sessions[(project_name(session),'workstation')])
        self.assertEqual(len(capture_calls),2)
        self.assertEqual(self.docker.commands,[])

    def test_all_collectors_and_provenance(self):
        result = self.collector.collect(self.attempt)
        self.assertEqual(result['status'],'collected')
        self.assertEqual(len(result['results']),4)
        detail = self.engine.detail(self.attempt)
        self.assertEqual(len(detail['artifacts']),5)
        self.assertEqual(len(detail['events']),4)
        self.assertEqual(detail['assessments'],[])
        self.assertTrue(all(x['source'].startswith('runtime_collector:') for x in detail['artifacts']))
        self.assertTrue(all(x['payload']['trust']=='unverified_runtime' for x in detail['events']))
        self.assertEqual(str(self.http_calls[0].url),'http://127.0.0.1:45678/')
        directory = next(x for x in detail['artifacts'] if x['kind']=='directory')
        dest = self.root/'out.zip'
        self.engine.export_artifact(directory['id'],dest)
        with zipfile.ZipFile(dest) as z:
            self.assertEqual(set(z.namelist()),{'src/','src/main.cpp','empty/'})
            self.assertEqual(z.read('src/main.cpp').decode(),self.docker.sessions[(project_name(self.a),'workstation')])

    def test_two_participants_and_repeat_collection(self):
        b = self.engine.start_attempt(self.b.id,'APPSEC-COLLECT-DEMO')['id']
        one = self.collector.collect(self.attempt,'result-file')
        two = self.collector.collect(b,'result-file')
        three = self.collector.collect(self.attempt,'result-file')
        self.assertNotEqual(one['collection_id'],three['collection_id'])
        self.assertNotEqual(one['results'][0]['metadata']['container_id'],two['results'][0]['metadata']['container_id'])
        self.assertEqual(len(self.engine.detail(self.attempt)['artifacts']),2)
        self.assertEqual(len(self.engine.detail(b)['artifacts']),1)

    def test_workspace_zip_from_docker_tar_preserves_target_files(self):
        from ghde_labs.application.workspace_export import export_workspaces, workspace_preview
        def copy(args,cwd,stdout,stderr,**kwargs):
            self.assertEqual(args[:2],['docker','cp'])
            cid,path=args[2].split(':',1)
            stderr.write_bytes(b'')
            root=Path(path).name
            with tarfile.open(stdout,'w') as tar:
                tar_entry(tar,root)
                if root=='workspace':
                    for child in ('livrable','projects','exchange','exercises'):
                        tar_entry(tar,root+'/'+child)
                    tar_entry(tar,root+'/livrable/rapport.txt',cid.encode())
                    tar_entry(tar,root+'/projects/source.c',b'int main(void) { return 0; }')
                    tar_entry(tar,root+'/exchange/notes.txt',b'trainer feedback')
                else:
                    self.assertEqual(root,'ressources')
                    tar_entry(tar,root+'/guide.txt',b'guide')
            return 0
        self.runtime.command=copy
        for session in (self.a,self.b):
            attempt=self.engine.start_workspace_snapshot(session.id)
            result=self.collector.collect(attempt['id'])
            self.assertEqual(result['status'],'collected')
            preview=workspace_preview(self.engine,session.id)
            self.assertEqual(preview['roots']['workspace']['file_count'],3)
            self.assertEqual(preview['roots']['workspace']['container_id'],
                             self.docker.sessions[(project_name(session),'workstation')])
        targets=[{'id':s.id,'participant_id':s.participant_id} for s in (self.a,self.b)]
        tmp,path,_=export_workspaces(self.engine,targets,'g',self.a.lab_id)
        try:
            with zipfile.ZipFile(path) as z:
                for s in (self.a,self.b):
                    self.assertEqual(z.read('participant-'+s.participant_id+'/workspace/livrable/rapport.txt'),
                                     self.docker.sessions[(project_name(s),'workstation')].encode())
        finally:
            tmp.cleanup()

    def test_owner_mismatch_no_copy(self):
        self.docker.wrong_owner = True
        result = self.collector.collect(self.attempt,'result-file')
        self.assertEqual(result['status'],'failed')
        self.assertEqual(self.docker.commands,[])
        self.assertEqual(self.engine.detail(self.attempt)['artifacts'],[])

    def test_config_drift_no_copy(self):
        self.repo.update_session(self.a.id,SessionState.RUNNING,{'project':project_name(self.a),'config_sha256':'other'})
        self.assertEqual(self.collector.collect(self.attempt,'result-file')['status'],'failed')
        self.assertEqual(self.docker.commands,[])

    def test_missing_container_and_partial(self):
        self.docker.fail_copy = True
        result = self.collector.collect(self.attempt)
        self.assertEqual(result['status'],'partial')
        self.assertEqual([x['status'] for x in result['results']],['failed','failed','collected','collected'])
        self.docker.missing = True
        self.assertEqual(self.collector.collect(self.attempt,'result-file')['status'],'failed')

    def test_stopped_files_only(self):
        self.repo.update_session(self.a.id,SessionState.STOPPED,{'project':project_name(self.a),'config_sha256':'hash'})
        self.docker.state='exited'
        result=self.collector.collect(self.attempt)
        self.assertEqual([x['status'] for x in result['results']],['collected','collected','failed','failed'])
        self.assertFalse(self.http_calls)

    def test_command_exit_is_evidence_not_score(self):
        self.docker.exit_code=7
        result=self.collector.collect(self.attempt,'command-output')
        self.assertEqual(result['results'][0]['metadata']['exit_code'],7)
        self.assertEqual(self.docker.commands[-1][:4],['docker','exec','--user','1001'])
        self.assertEqual(self.engine.detail(self.attempt)['assessments'],[])

    def test_http_refuses_redirect_remote_daemon_public_binding(self):
        self.response_status=302
        self.assertEqual(self.collector.collect(self.attempt,'juice-health')['status'],'failed')
        self.assertEqual(len(self.http_calls),1)
        self.docker.remote=True
        self.assertEqual(self.collector.collect(self.attempt,'juice-health')['status'],'failed')
        self.docker.remote=False; self.docker.bind='0.0.0.0'
        self.assertEqual(self.collector.collect(self.attempt,'juice-health')['status'],'failed')
        self.assertEqual(len(self.http_calls),1)

    def test_api_json_and_size_limit(self):
        path=self.root/'labs/GHDE-APPSEC-001/learning.yaml'
        path.write_text(path.read_text().replace('format: html','format: json'),encoding='utf-8')
        a=self.engine.start_attempt(self.a.id,'APPSEC-COLLECT-DEMO')['id']
        self.response_bytes=b'{"progress":3}'
        self.assertEqual(self.collector.collect(a,'juice-health')['status'],'collected')
        self.response_bytes=b'{"progress":1,"progress":2}'
        self.assertEqual(self.collector.collect(a,'juice-health')['status'],'failed')
        self.response_bytes=b'x'*(1024*1024+1)
        self.assertEqual(self.collector.collect(a,'juice-health')['status'],'failed')
        self.assertEqual(len(self.engine.detail(a)['artifacts']),1)

    def test_lifecycle_lock_is_shared(self):
        with self.repo.operation_lock():
            with self.assertRaisesRegex(ValidationError,'Another local lifecycle'):
                self.collector.collect(self.attempt,'result-file')
        self.assertEqual(self.docker.commands,[])

    def test_manual_unknown_and_destroyed(self):
        manual=self.engine.start_attempt(self.a.id,'APPSEC-EVIDENCE')['id']
        with self.assertRaisesRegex(ValidationError,'No automatic'):
            self.collector.collect(manual)
        with self.assertRaisesRegex(ValidationError,'Unknown collector'):
            self.collector.collect(self.attempt,'p2')
        self.repo.update_session(self.a.id,SessionState.DESTROYED,{})
        with self.assertRaisesRegex(ValidationError,'RUNNING or STOPPED'):
            self.collector.collect(self.attempt)

    def test_pinned_manifest_and_history(self):
        self.collector.collect(self.attempt,'result-file')
        p=self.root/'labs/GHDE-APPSEC-001/learning.yaml'
        p.write_text(p.read_text().replace('/home/student/ghde-work/results.json','/home/student/other.json'),encoding='utf-8')
        self.collector.collect(self.attempt,'result-file')
        self.assertTrue(self.docker.commands[-1][2].endswith('/ghde-work/results.json'))
        self.repo.update_session(self.a.id,SessionState.DESTROYED,{})
        self.assertEqual(len(self.engine.detail(self.attempt)['artifacts']),2)

    def test_cli_partial_returns_nonzero_and_json(self):
        self.docker.fail_copy=True
        with patch('ghde_labs.wiring.build_collection_engine',return_value=self.collector), contextlib.redirect_stdout(io.StringIO()) as out:
            status=main(['--root',str(self.root),'learning','collect',self.attempt])
        self.assertEqual(status,1)
        self.assertEqual(json.loads(out.getvalue())['status'],'partial')

    def test_manifest_validation(self):
        path=self.root/'labs/GHDE-APPSEC-001/learning.yaml'
        orig=path.read_text()
        for bad in (orig.replace("user: '1001'","user: '0'"),orig.replace('port: 3000','port: 22'),orig.replace('path: /\n','path: //evil\n')):
            path.write_text(bad,encoding='utf-8')
            with self.assertRaises(ValidationError):
                self.engine.definition('GHDE-APPSEC-001')


class StagingTests(unittest.TestCase):
    def test_reject_unsafe_tar_entries(self):
        for name,kind,content in [('project/../escape',None,b'x'),('project/link',tarfile.SYMTYPE,None),
                                  ('project/hard',tarfile.LNKTYPE,None),('project/CON',None,b'x'),
                                  ('/project/absolute',None,b'x'),('project/fifo',tarfile.FIFOTYPE,None)]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as t:
                base=Path(t); tarpath=base/'input.tar'; stage=base/'stage'; stage.mkdir()
                with tarfile.open(tarpath,'w') as tar:
                    tar_entry(tar,'project'); tar_entry(tar,name,content,kind)
                with self.assertRaises(ValidationError):
                    unpack_evidence(tarpath,stage,'project','directory')
                self.assertFalse((base/'escape').exists())

    def test_tar_byte_and_case_limits(self):
        for items, max_bytes in [([('project/a',b'123')],2),([('project/a',b'1'),('project/A',b'2')],100)]:
            with tempfile.TemporaryDirectory() as t:
                base=Path(t); stage=base/'stage'; stage.mkdir(); tarpath=base/'input.tar'
                with tarfile.open(tarpath,'w') as tar:
                    tar_entry(tar,'project')
                    for n,b in items: tar_entry(tar,n,b)
                with self.assertRaises(ValidationError):
                    unpack_evidence(tarpath,stage,'project','directory',max_bytes=max_bytes)

    def test_bounded_subprocess_output_exit_and_limit(self):
        with tempfile.TemporaryDirectory() as t:
            base=Path(t)
            code=bounded_command([sys.executable,'-c','import sys; sys.stdout.buffer.write(b"ok"); sys.exit(3)'],base,base/'out',base/'err',limit=10,timeout=5)
            self.assertEqual(code,3); self.assertEqual((base/'out').read_bytes(),b'ok')
            with self.assertRaisesRegex(ValidationError,'output limit'):
                bounded_command([sys.executable,'-c','print("x"*10000)'],base,base/'out2',base/'err2',limit=10,timeout=5)

    def test_bounded_timeout(self):
        with tempfile.TemporaryDirectory() as t:
            base=Path(t)
            with self.assertRaisesRegex(ValidationError,'timed out'):
                bounded_command([sys.executable,'-c','import time; time.sleep(3)'],base,base/'out',base/'err',limit=10,timeout=0.1)
