"""Exercise participant transport, real local editor HTTP and scoped transfer use case."""
import io
import json
from ghde_labs.learning.evaluation.engine import EvaluationEngine
from pathlib import Path
import threading
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import httpx

import test_sprint05345_participant_progress as previous
import test_sprint0522_learning_dashboard as fixture
import test_sprint05423_workspace_archive as archive
from ghde_labs.infrastructure.adapters.workspace_transfer_runtime import transfer
from ghde_labs.infrastructure.adapters.deliverables_runtime import capture_editor_deliverables
from ghde_labs.web.participant_app import COOKIE

PORTAL=previous.PORTAL


class LocalRuntime:
    def __init__(self,ports):self.ports=ports;self.calls=[]
    def workspace_transfer(self,session,operation,staging,source,confirmation,authorize):
        authorize();self.calls.append((session.id,operation))
        return transfer(httpx.Client,self.ports[session.id],operation,staging,source,confirmation)
    def capture(self,session,spec,staging):
        self.calls.append((session.id,'deliverables'))
        stage=staging/'capture';stage.mkdir()
        return capture_editor_deliverables(httpx.Client,self.ports[session.id],spec['targets'],stage)


@unittest.skipUnless(archive.POSIX,'Linux non-root workstation filesystem required')
class ParticipantTransferTests(unittest.TestCase):
    setUp=fixture.LearningDashboardTests.setUp
    setup_portal=previous.ParticipantProgressTests.setup_portal
    path=previous.ParticipantProgressTests.path
    activate=previous.ParticipantProgressTests.activate
    configure=previous.ParticipantProgressTests.configure
    set_profile=previous.ParticipantProgressTests.set_profile
    group_post=previous.ParticipantProgressTests.group_post
    live_runtime=previous.ParticipantProgressTests.live_runtime

    def prepare(self):
        self.setup_portal()
        ports={};self.roots={}
        for person in ('p1','p2'):
            root=self.root/person/'workspace';root.mkdir(parents=True)
            for name in archive.editor.STANDARD_DIRS:(root/name).mkdir()
            (root/'livrable'/'rapport.pdf').write_text(person)
            self.roots[person]=root
            server=archive.editor.EditorServer(('127.0.0.1',0),archive.editor.Workspace(root))
            threading.Thread(target=server.serve_forever,daemon=True).start()
            self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
            ports[self.s[person]]=server.server_port
        self.transfer_runtime=LocalRuntime(ports)
        self.access.workspace_transfer.runtime_factory=lambda:self.transfer_runtime

    def export(self,person,kind,**extra):
        return self.portal.post(self.path(person,'files/export/'+kind),json={},
            headers={'Origin':PORTAL,'X-GHDE-Action':'participant-files-export',**extra})

    def upload(self,person,action,data,**extra):
        return self.portal.post(self.path(person,'files/import/'+action),content=data,
            headers={'Origin':PORTAL,'X-GHDE-Action':'participant-files-'+action,'Content-Type':'application/zip',**extra})

    def test_scoped_exports_and_no_cross_session(self):
        self.prepare()
        self.assertEqual(self.export('p1','workspace').status_code,401)
        token=self.activate('p1')
        response=self.export('p1','workspace')
        self.assertEqual(response.status_code,200,response.text if response.status_code!=200 else '')
        with ZipFile(io.BytesIO(response.content)) as z:
            self.assertEqual(z.read('livrable/rapport.pdf'),b'p1')
            self.assertTrue(all(not n.startswith('workspace/') for n in z.namelist()))
        self.assertEqual(self.export('p2','workspace',Cookie=f'{COOKIE}={token}').status_code,401)
        self.assertEqual(self.export('p1','workspace',Origin='http://other.invalid').status_code,403)
        self.assertEqual(self.transfer_runtime.calls,[(self.s['p1'],'workspace')])
        resources=self.root/'authorized';resources.mkdir()
        (resources/'guide.txt').write_text('guide')
        with patch.object(archive.editor,'RESOURCE_ROOT',resources):
            response=self.export('p1','resources')
        self.assertEqual(response.status_code,200)
        with ZipFile(io.BytesIO(response.content)) as z:
            self.assertEqual(z.read('ressources/guide.txt'),b'guide')

    def test_preview_restore_and_no_grading(self):
        self.prepare();self.activate('p1')
        result=self.export('p1','workspace')
        self.assertEqual(result.status_code,200)
        data=result.content
        before=self.upload('p1','preview',data)
        self.assertEqual(before.status_code,200,before.text)
        p=before.json()
        headers={'X-GHDE-Archive-SHA256':p['archive_sha256'],
                 'X-GHDE-Workspace-Revision':p['workspace_revision']}
        self.assertEqual(self.upload('p1','restore',data).status_code,422)
        (self.roots['p1']/'projects'/'changed.txt').write_text('new')
        self.assertEqual(self.upload('p1','restore',data,**headers).status_code,422)
        p=self.upload('p1','preview',data).json()
        headers['X-GHDE-Workspace-Revision']=p['workspace_revision']
        restored=self.upload('p1','restore',data,**headers)
        self.assertEqual(restored.status_code,200,restored.text)
        self.assertFalse((self.roots['p1']/'projects'/'changed.txt').exists())
        self.assertEqual((self.roots['p2']/'livrable'/'rapport.pdf').read_text(),'p2')
        self.assertEqual(self.learning.list_attempts(self.s['p1']),[])

    def test_linked_deliverables_only(self):
        self.prepare();self.activate('p1')
        evaluation='appsec-report'
        engine=EvaluationEngine(self.learning)
        selection=engine.session_selection(self.s['p1'])
        engine.configure_selection(self.s['p1'],{'expected_token':selection['token'],
                                                 'evaluation_ids':['appsec-evaluation',evaluation]})
        eval_data=self.portal.get(self.path('p1','evaluation')).json()
        self.assertEqual(eval_data['deliverable_evaluations'],[evaluation])
        self.assertIn({'evaluation_id':evaluation,'format':'zip'},eval_data['evaluation_data_exports'])
        def download(eid):
            return self.portal.post(self.path('p1','evaluation/'+eid+'/data'),json={},
                headers={'Origin':PORTAL,'X-GHDE-Action':'participant-evaluation-data-export'})
        self.assertEqual(download('other').status_code,422)
        result=download(evaluation)
        self.assertEqual(result.status_code,200,result.text if result.status_code!=200 else '')
        with ZipFile(io.BytesIO(result.content)) as z:
            self.assertEqual(z.namelist(),['livrable/rapport.pdf'])
            self.assertEqual(z.read('livrable/rapport.pdf'),b'p1')
        (self.roots['p1']/'livrable'/'rapport.pdf').unlink()
        missing=download(evaluation)
        self.assertEqual(missing.status_code,422)
        self.assertIn('Aucun livrable disponible',missing.json()['detail'])
        self.assertEqual(self.learning.list_attempts(self.s['p1']),[])
        self.access.revoke(self.s['p1'])
        self.assertEqual(download(evaluation).status_code,401)


    def test_observation_download_only_assigned_and_no_grade(self):
        self.configure('p1','first')
        self.configure('p2','second')
        self.prepare();token=self.activate('p1');self.activate('p2')
        options=self.portal.get(self.path('p1','evaluation')).json()['evaluation_data_exports']
        self.assertEqual(options,[{'evaluation_id':'appsec-evaluation','format':'json'}])
        def download(person,eid='appsec-evaluation',**extra):
            return self.portal.post(self.path(person,'evaluation/'+eid+'/data'),json={},
                headers={'Origin':PORTAL,'X-GHDE-Action':'participant-evaluation-data-export',**extra})
        with self.live_runtime():
            one=download('p1')
            self.assertEqual(one.status_code,200,one.text)
            self.assertIn('.json',one.headers['content-disposition'])
            d=one.json();self.assertEqual(d['source'],'live')
            self.assertEqual([c['key'] for c in d['challenges']],['first'])
            self.assertNotIn('private',one.text)
            self.assertEqual(download('p1').status_code,422)
            self.assertEqual(download('p2',Cookie=f'{COOKIE}={token}').status_code,401)
            two=download('p2');self.assertEqual(two.status_code,200,two.text)
            self.assertEqual([c['key'] for c in two.json()['challenges']],['second'])
            self.assertEqual(download('p1','appsec-report').status_code,422)
        for person in ('p1','p2'):
            self.assertEqual(self.learning.list_attempts(self.s[person]),[])
            self.assertEqual(self.learning.repository.session_artifacts(self.s[person]),[])

    def test_preview_invalid_zip_reports_reason(self):
        self.prepare();self.activate('p1')
        r=self.upload('p1','preview',b'invalid')
        self.assertEqual(r.status_code,422,r.text)
        self.assertIn('ZIP non pris en charge',r.json()['detail'])
        self.assertEqual((self.roots['p1']/'livrable'/'rapport.pdf').read_text(),'p1')

    def test_preview_retries_only_lock_acquisition(self):
        from contextlib import contextmanager
        from ghde_labs.validation import ValidationError
        self.prepare();self.activate('p1')
        data=self.export('p1','workspace').content
        lock=self.access.workspace_transfer.sessions.operation_lock
        calls=[]
        @contextmanager
        def conflict_once():
            calls.append(1)
            if len(calls)==1:raise ValidationError('Another local lifecycle command is active; retry later')
            with lock():yield
        with patch.object(self.access.workspace_transfer.sessions,'operation_lock',conflict_once):
            r=self.upload('p1','preview',data)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(len(calls),2)
        self.assertEqual(self.transfer_runtime.calls.count((self.s['p1'],'preview')),1)


    def test_preview_unsafe_current_workspace_is_not_replaced(self):
        self.prepare();self.activate('p1')
        data=self.export('p1','workspace').content
        link=self.roots['p1']/'projects'/'linked'
        link.symlink_to(self.roots['p1']/'livrable'/'rapport.pdf')
        r=self.upload('p1','preview',data)
        self.assertEqual(r.status_code,422,r.text)
        self.assertIn('liens',r.json()['detail'])
        self.assertTrue(link.is_symlink())
        self.assertEqual((self.roots['p1']/'livrable'/'rapport.pdf').read_text(),'p1')


    def test_legacy_archive_and_capability_handshake(self):
        self.prepare();self.activate('p1')
        buffer=io.BytesIO()
        with ZipFile(buffer,'w') as z:
            z.writestr('workspace/',b'')
            z.writestr('workspace/livrable/legacy.txt',b'legacy')
        data=buffer.getvalue()
        r=self.upload('p1','preview',data)
        self.assertEqual(r.status_code,200,r.text)
        p=r.json()
        restored=self.upload('p1','restore',data,**{'X-GHDE-Archive-SHA256':p['archive_sha256'],
            'X-GHDE-Workspace-Revision':p['workspace_revision']})
        self.assertEqual(restored.status_code,200,restored.text)
        self.assertEqual((self.roots['p1']/'livrable/legacy.txt').read_bytes(),b'legacy')

    def test_legacy_workstation_rejected_before_zip_upload(self):
        from tempfile import TemporaryDirectory
        from ghde_labs.application.workspace_transfer import TransferRejected
        calls=[]
        def respond(request):
            calls.append((request.method,request.url.path))
            return httpx.Response(404,json={'error':'Page introuvable.'})
        def factory(**kw):
            return httpx.Client(transport=httpx.MockTransport(respond),**kw)
        with TemporaryDirectory() as temp:
            stage=Path(temp)
            source=stage/'test.zip'
            with ZipFile(source,'w') as z:z.writestr('projects/test.txt','test')
            with self.assertRaisesRegex(TransferRejected,'sans API de transfert v2'):
                transfer(factory,12345,'preview',stage,source)
        self.assertEqual(calls,[('GET','/api/archive/capabilities')])

    def test_export_falls_back_to_legacy_for_reserved_workspace_folder(self):
        self.prepare();self.activate('p1')
        (self.roots['p1']/'workspace').mkdir()
        (self.roots['p1']/'workspace'/'nested.txt').write_text('content')
        exported=self.export('p1','workspace')
        self.assertEqual(exported.status_code,200)
        with ZipFile(io.BytesIO(exported.content)) as z:
            self.assertEqual(z.read('workspace/workspace/nested.txt'),b'content')
        preview=self.upload('p1','preview',exported.content)
        self.assertEqual(preview.status_code,200,preview.text)
        self.assertEqual(preview.json()['changed'],0)
