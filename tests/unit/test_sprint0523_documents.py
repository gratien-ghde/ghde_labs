"""Private trainer document delivery acceptance and Docker transport contracts."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from ghde_labs.application.learning_management import LearningManagement
from ghde_labs.learning.exchange import DocumentDeliveryEngine, TARGET_PATH, MEDIA_TYPE
from ghde_labs.infrastructure.adapters.learning_runtime import DockerCollectorRuntime, DOCUMENT_RECEIVER
from ghde_labs.models import SessionState
from ghde_labs.validation import ValidationError
from ghde_labs.docker_backend import project_name
from ghde_labs.web.participant_app import create_participant_app
from ghde_labs.wiring import build_participant_access
from ghde_labs.deployment import Deployment
from fastapi.testclient import TestClient
from test_sprint0522_learning_dashboard import BASE, LAB, ORIGIN
import test_sprint0522_learning_dashboard as fixture
from test_sprint0521_workspace_corrections import FakeCorrectionDocker


def wire(selection, docs, **extra):
    metadata = json.dumps({**selection,'confirmed':True,'files':[
        {'name':name,'size_bytes':len(content)} for name,content in docs],**extra},ensure_ascii=False).encode('utf-8')
    return len(metadata).to_bytes(4,'big')+metadata+b''.join(c for _,c in docs)


# Reuse fixture methods, without inheriting (and re-running) its existing tests.
class DocumentDashboardTests(unittest.TestCase):
    setUp = fixture.LearningDashboardTests.setUp
    selection = fixture.LearningDashboardTests.selection
    finish = fixture.LearningDashboardTests.finish

    def setup_delivery(self):
        self.delivered = []
        def deliver(session, files, batch):
            self.delivered.append((session.id,batch,[(f['name'],Path(f['path']).read_bytes(),f['sha256']) for f in files]))
        self.runtime.deliver_documents = deliver
        self.client.app.state.learning_management.delivery_factory = lambda: DocumentDeliveryEngine(
            self.learning.sessions,self.learning.repository,self.runtime)

    def send(self, data, origin=ORIGIN, action='learning-send-documents', content_type=MEDIA_TYPE):
        return self.client.post(BASE+'/documents/send',content=data,headers={
            'Origin':origin,'X-GHDE-Action':action,'Content-Type':content_type})

    def test_selected_individual_binary_and_unicode(self):
        self.setup_delivery()
        docs=[('Feedback évalué.pdf',b'%PDF\x00\xff'),('source.zip',bytes(range(256))),('empty.txt',b'')]
        r=self.send(wire(self.selection('p1'),docs))
        self.assertEqual(r.status_code,202,r.text)
        result=self.finish(r.json()['id'])
        self.assertEqual(result['status'],'delivered')
        self.assertEqual(len(self.delivered),1)
        self.assertEqual(self.delivered[0][0],self.s['p1'])
        self.assertEqual(self.delivered[0][2],[(n,c,hashlib.sha256(c).hexdigest()) for n,c in docs])
        history=self.client.get(BASE+'/sessions/'+self.s['p1']).json()['deliveries']
        self.assertEqual(history[0]['status'],'delivered')
        self.assertEqual(history[0]['target_path'],TARGET_PATH)
        self.assertEqual(history[0]['files'][0]['name'],docs[0][0])
        self.assertEqual(self.client.get(BASE+'/sessions/'+self.s['p2']).json()['deliveries'],[])
        self.learning.sessions.update_session(self.s['p1'],SessionState.DESTROYED,{})
        self.assertEqual(len(self.client.get(BASE+'/sessions/'+self.s['p1']).json()['deliveries']),1)

    def test_group_partial_and_repeat_does_not_replace(self):
        self.setup_delivery()
        self.learning.sessions.update_session(self.s['p3'],SessionState.STOPPED,{})
        request=wire(self.selection('p1','p2','p3'),[('report.txt',b'abc')])
        ids=[]
        for _ in range(2):
            r=self.send(request)
            self.assertEqual(r.status_code,202,r.text)
            result=self.finish(r.json()['id'])
            self.assertEqual(result['status'],'partial')
            self.assertEqual([x['status'] for x in result['targets']],['delivered','delivered','failed'])
            self.assertEqual(result['target_path'],TARGET_PATH)
            ids.append(result['batch_id'])
        self.assertNotEqual(*ids)
        self.assertEqual({d[0] for d in self.delivered},{self.s['p1'],self.s['p2']})
        self.assertEqual(len(self.client.get(BASE+'/sessions/'+self.s['p3']).json()['deliveries']),2)

    def test_bad_scope_and_origin_no_delivery(self):
        self.setup_delivery()
        good=wire(self.selection('p1'),[('file.txt',b'hi')])
        self.assertEqual(self.send(good,origin='http://attacker.test').status_code,403)
        self.assertEqual(self.send(good,action='wrong').status_code,403)
        self.assertEqual(self.send(good,content_type='application/json').status_code,415)
        self.assertEqual(self.send(wire(self.selection('p1','other'),[('file.txt',b'hi')])).status_code,422)
        self.assertEqual(self.send(wire(self.selection('p1','p1'),[('file.txt',b'hi')])).status_code,422)
        self.assertEqual(self.send(wire(self.selection('p1'),[('file.txt',b'hi')],confirmed=False)).status_code,422)
        self.assertEqual(self.delivered,[])

    def test_reject_unsafe_names_duplicates_and_bad_lengths(self):
        self.setup_delivery()
        for bad in ['../bad.txt','a/b.txt','a\\b.txt','CON','name.','name\x00']:
            with self.subTest(bad=bad):
                self.assertEqual(self.send(wire(self.selection('p1'),[(bad,b'a')])).status_code,422)
        self.assertEqual(self.send(wire(self.selection('p1'),[('É.txt',b'a'),('e\u0301.txt',b'b')])).status_code,422)
        good=wire(self.selection('p1'),[('file.txt',b'abc')])
        for bad in [good[:-1],good+b'extra',b'\x00',b'\xff'*4]:
            self.assertEqual(self.send(bad).status_code,422)
        with patch('ghde_labs.web.routes.learning.MAX_WIRE_BYTES',10):
            self.assertEqual(self.send(good).status_code,413)
        self.assertEqual(self.delivered,[])

    def test_failure_audited_and_continues(self):
        self.setup_delivery()
        saved=self.runtime.deliver_documents
        def fail_first(session,files,batch):
            if session.participant_id=='p1':
                raise ValidationError('fake delivery failure')
            return saved(session,files,batch)
        self.runtime.deliver_documents=fail_first
        r=self.send(wire(self.selection('p1','p2'),[('note.txt',b'feedback')]))
        result=self.finish(r.json()['id'])
        self.assertEqual(result['status'],'partial')
        self.assertEqual([r['status'] for r in result['targets']],['failed','delivered'])
        history=self.client.get(BASE+'/sessions/'+self.s['p1']).json()['deliveries']
        self.assertIn('fake delivery failure',history[0]['error'])
        self.assertEqual(self.delivered[0][0],self.s['p2'])

    def test_schema_v2_migrates_without_losing_learning(self):
        self.setup_delivery()
        old=self.learning.start_attempt(self.s['p1'],'APPSEC-WORKSPACE-DEMO')
        with self.learning.sessions.connect() as db:
            db.execute('DROP TABLE learning_document_deliveries')
            db.execute('UPDATE learning_schema SET version=2')
        self.assertEqual(self.learning.repository.list_document_deliveries(session_id=self.s['p1']),[])
        self.assertEqual(self.learning.detail(old['id'])['id'],old['id'])
        with self.learning.sessions.connect() as db:
            self.assertEqual(db.execute('SELECT version FROM learning_schema').fetchone()[0],3)

    def test_participant_has_no_send_endpoint(self):
        with TestClient(create_participant_app(build_participant_access(self.root,Deployment())),base_url='http://localhost:8766') as participant:
            self.assertEqual(participant.post(BASE+'/documents/send',content=b'bad').status_code,404)


class FakeDocumentDocker(FakeCorrectionDocker):
    def __init__(self):
        super().__init__()
        self.sent=[]
        self.bad_receipt=False
    def runner(self,args,cwd,**kwargs):
        if args[:2]==['docker','exec']:
            self.commands.append(args)
            assert args[:5]==['docker','exec','-i','--user','student']
            assert args[6:9]==['/usr/bin/python3','-I','-c']
            assert base64.b64decode(args[10]).decode()==DOCUMENT_RECEIVER
            manifest=json.loads(base64.b64decode(args[12]))
            with tarfile.open(fileobj=kwargs['stdin'],mode='r:') as tar:
                self.sent.append((args[5],args[11],manifest,[(m.name,tar.extractfile(m).read()) for m in tar]))
            return '' if self.bad_receipt else json.dumps({'batch':args[11],'target_path':TARGET_PATH,'files':manifest})
        return super().runner(args,cwd,**kwargs)


class DocumentTransportTests(unittest.TestCase):
    setUp=fixture.LearningDashboardTests.setUp

    def test_docker_exec_binary_transport_and_scope(self):
        s=self.learning.sessions.get_session(self.s['p1'])
        self.learning.sessions.update_session(s.id,SessionState.RUNNING,{'project':project_name(s),'config_sha256':'compose-hash'})
        fake=FakeDocumentDocker();cid=fake.register(s)
        from ghde_labs.validation import CatalogManager
        adapter=DockerCollectorRuntime(self.learning.sessions,CatalogManager(self.root).list(),fake.factory)
        data=b'\x00\xff\xfe'
        path=self.root/'safe-payload';path.write_bytes(data)
        files=[{'name':'Notes été.pdf','path':str(path),'sha256':hashlib.sha256(data).hexdigest(),'size_bytes':len(data)}]
        batch=str(uuid4())
        adapter.deliver_documents(s,files,batch)
        self.assertEqual(fake.sent[0][0],cid)
        self.assertEqual(fake.sent[0][1],batch)
        self.assertEqual(fake.sent[0][3],[('Notes été.pdf',data)])
        fake.mounts=[{'Destination':'/home/student/workspace'}]
        with self.assertRaisesRegex(ValidationError,'mount'):
            adapter.deliver_documents(s,files,str(uuid4()))
        fake.mounts=[];fake.wrong_owner=True
        with self.assertRaisesRegex(ValidationError,'ownership'):
            adapter.deliver_documents(s,files,str(uuid4()))
        fake.wrong_owner=False
        path.write_bytes(b'changed')
        with self.assertRaisesRegex(ValidationError,'changed'):
            adapter.deliver_documents(s,files,str(uuid4()))
        self.assertEqual(len(fake.sent),1)
        path.write_bytes(data)
        fake.bad_receipt=True
        with self.assertRaisesRegex(ValidationError,'receipt'):
            adapter.deliver_documents(s,files,str(uuid4()))

    @unittest.skipUnless(os.name=='posix' and hasattr(os,'geteuid') and os.geteuid()!=0,'Requires non-root POSIX process')
    def test_receiver_real_file_write_and_symlink_refusal(self):
        # Exercise the exact receiver in a private local Linux directory,
        # substituting only the fixed parent path for the test sandbox.
        root=self.root/'home'/'student'/'workspace'/'exchange';root.mkdir(parents=True)
        components=tuple(root.resolve().parts[1:])
        script=DOCUMENT_RECEIVER.replace("('home','student','workspace','exchange')",repr(components))
        data=b'actual bytes\x00\xff';manifest=[{'name':'note.pdf','size_bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}]
        archive=io.BytesIO()
        with tarfile.open(fileobj=archive,mode='w') as tar:
            e=tarfile.TarInfo('note.pdf');e.size=len(data);tar.addfile(e,io.BytesIO(data))
        args=[sys.executable,'-I','-c',script,str(uuid4()),base64.b64encode(json.dumps(manifest).encode()).decode()]
        result=subprocess.run(args,input=archive.getvalue(),capture_output=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual((root/'note.pdf').read_bytes(),data)
        self.assertEqual(json.loads(result.stdout),{'batch':args[-2],'target_path':TARGET_PATH,'files':manifest})
        self.assertNotEqual(subprocess.run(args,input=archive.getvalue(),capture_output=True,timeout=10).returncode,0)
        self.assertEqual(list(root.iterdir()),[root/'note.pdf'])
        self.assertEqual((root/'note.pdf').read_bytes(),data)
        # New batch with the same filename is refused; existing data remains.
        args[-2]=str(uuid4())
        duplicate=subprocess.run(args,input=archive.getvalue(),capture_output=True,timeout=10)
        self.assertNotEqual(duplicate.returncode,0)
        self.assertIn(b'already contains',duplicate.stderr)
        self.assertEqual((root/'note.pdf').read_bytes(),data)
        real=root.rename(root.with_name('real-exchange'));root.symlink_to(real,target_is_directory=True)
        args[-2]=str(uuid4())
        self.assertNotEqual(subprocess.run(args,input=archive.getvalue(),capture_output=True,timeout=10).returncode,0)
        self.assertEqual(list(real.iterdir()),[real/'note.pdf'])
        root.unlink()
        r=subprocess.run(args,input=archive.getvalue(),capture_output=True,timeout=10)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual((root/'note.pdf').read_bytes(),data)


if __name__=='__main__':
    unittest.main()
