import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from fastapi.testclient import TestClient
from ghde_labs.application.learning_management import LearningManagement
from ghde_labs.application.operations import OperationService
from ghde_labs.learning.collectors import Capture, CollectionEngine
from ghde_labs.learning.corrections import CorrectionReleaseEngine
from ghde_labs.models import SessionState
from ghde_labs.validation import CatalogManager, ParticipantManager, ValidationError
from ghde_labs.web.app import create_app
from ghde_labs.web.participant_app import create_participant_app
from ghde_labs.wiring import build_dashboard_queries, build_group_management, build_learning_engine, build_participant_access
from ghde_labs.lan import docker_output
from ghde_labs.deployment import Deployment

ROOT = Path(__file__).resolve().parents[2]
BASE = '/api/v1/learning'
LAB = 'GHDE-APPSEC-001'
ORIGIN = 'http://127.0.0.1:8765'


class FakeRuntime:
    def __init__(self):
        self.copies = []
        self.failure = set()

    def capture(self, session, spec, staging):
        if session.participant_id in self.failure:
            raise ValidationError('simulated capture failure')
        workspace = staging / 'workspace'
        (workspace / 'livrable').mkdir(parents=True)
        (workspace / 'livrable' / 'report.txt').write_text(session.participant_id, encoding='utf-8')
        return Capture([workspace], {})

    def publish_corrections(self, session, files, *, target_path):
        self.copies.append((session.id, [f['name'] for f in files], target_path))
        return {'status': 'published', 'files': [
            {k: f[k] for k in ('name', 'sha256', 'size_bytes')} | {'status': 'published'} for f in files
        ]}


class LearningDashboardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copytree(ROOT/'schemas', self.root/'schemas')
        shutil.copytree(ROOT/'labs', self.root/'labs')
        correction_dir = self.root/'labs'/LAB/'correction'
        for f in correction_dir.iterdir():
            if f.name != '.gitkeep' and f.is_file(): f.unlink()
        self.solution = correction_dir/'solution.txt'
        self.solution.write_text('reference', encoding='utf-8')
        self.learning = build_learning_engine(self.root)
        repo = self.learning.sessions
        catalog = CatalogManager(self.root).list()
        for g, people in [('group1', ('p1','p2','p3')), ('group2', ('other',))]:
            spec = ParticipantManager(self.root).parse({'schema_version':1,'group':{'id':g,'name':g},
                'participants':[{'id':p,'display_name':p.upper(),'labs':[LAB]} for p in people]},catalog)
            repo.import_group(spec,catalog)
        self.s = {s.participant_id:s.id for s in repo.list_sessions()}
        for p in ('p1','p2','other'):
            repo.update_session(self.s[p],SessionState.RUNNING,{})
        self.runtime = FakeRuntime()
        self.collection = CollectionEngine(self.learning,self.runtime)
        self.corrections = CorrectionReleaseEngine(self.root,repo,catalog,self.learning.repository,self.runtime)
        svc = LearningManagement(self.learning,lambda:self.collection,lambda:self.corrections)
        self.ops = OperationService()
        self.addCleanup(self.ops.close)
        self.client = TestClient(create_app(build_dashboard_queries(self.root),operations=self.ops,
            groups=build_group_management(self.root),learning=svc),base_url=ORIGIN)
        self.addCleanup(self.client.close)
        self.scope_path = BASE+'/groups/group1/labs/'+LAB
        self.digest = self.learning.definition(LAB)['manifest_sha256']

    def post(self,path,action,data,origin=ORIGIN):
        return self.client.post(BASE+path,json=data,headers={'Origin':origin,'X-GHDE-Action':action})

    def selection(self,*p):
        return {'group_id':'group1','lab_id':LAB,'session_ids':[self.s[x] for x in p]}

    def collect(self,*p):
        resp=self.post('/collect','learning-collect',{**self.selection(*p),'exercise_id':'APPSEC-WORKSPACE-DEMO','manifest_sha256':self.digest})
        self.assertEqual(resp.status_code,202,resp.text)
        return self.finish(resp.json()['id'])

    def finish(self,oid):
        for _ in range(300):
            r=self.client.get('/api/v1/operations/'+oid).json()
            if r['state'] not in ('PENDING','RUNNING'):
                self.assertEqual(r['state'],'SUCCEEDED',r)
                return r['result']
            time.sleep(.015)
        self.fail('Operation timed out')

    def test_dashboard_pages_and_summary_without_docker(self):
        self.assertIn('href="/learning"',self.client.get('/').text)
        self.assertIn('learning-collect',self.client.get('/learning').text)
        self.assertEqual(self.client.get('/static/js/learning.js').status_code,200)
        d=self.client.get(self.scope_path).json()
        self.assertEqual({s['participant_id'] for s in d['sessions']},{'p1','p2','p3'})
        self.assertEqual(d['sessions'][0]['display_name'],'P1')
        self.assertIn('APPSEC-WORKSPACE-DEMO',[e['id'] for e in d['exercises']])
        self.assertEqual(d['manifest_sha256'],self.digest)

    def test_selection_validation_and_cross_origin(self):
        data={**self.selection('p1','other'),'exercise_id':'APPSEC-WORKSPACE-DEMO','manifest_sha256':self.digest}
        self.assertEqual(self.post('/collect','learning-collect',data).status_code,422)
        data['session_ids']=[self.s['p1']]
        self.assertEqual(self.post('/collect','learning-collect',data,origin='http://attacker.test').status_code,403)
        self.assertEqual(self.client.post(BASE+'/collect',json=data).status_code,403)
        data['manifest_sha256']='stale'
        self.assertEqual(self.post('/collect','learning-collect',data).status_code,422)
        self.assertEqual(self.learning.list_attempts(self.s['p1']),[])

    def test_collect_group_partial_and_history(self):
        self.runtime.failure.add('p2')
        result=self.collect('p1','p2','p3')
        self.assertEqual(result['status'],'partial')
        self.assertEqual([x['status'] for x in result['targets']],['collected','failed','failed'])
        p1=self.client.get(BASE+'/sessions/'+self.s['p1']).json()
        self.assertEqual(len(p1['artifacts']),1)
        self.assertEqual(len(p1['attempts']),1)
        attempt=p1['attempts'][0]['id']
        r=self.client.get(BASE+'/sessions/'+self.s['p1']+'/attempts/'+attempt)
        self.assertEqual(r.json()['events'][0]['payload']['status'],'collected')
        self.assertEqual(self.client.get(BASE+'/sessions/'+self.s['p2']+'/attempts/'+attempt).status_code,422)

    def test_repeat_collection_preserves_old_artifacts_and_download_after_destroy(self):
        self.collect('p1')
        self.collect('p1')
        sid=self.s['p1']
        self.learning.sessions.update_session(sid,SessionState.DESTROYED,{})
        d=self.client.get(BASE+'/sessions/'+sid).json()
        self.assertEqual(len(d['attempts']),2)
        self.assertEqual(len(d['artifacts']),2)
        a=d['artifacts'][0]
        self.assertEqual(self.client.get(BASE+'/sessions/'+self.s['p2']+'/artifacts/'+a['id']+'/download').status_code,422)
        r=self.client.get(BASE+'/sessions/'+sid+'/artifacts/'+a['id']+'/download')
        self.assertEqual(r.status_code,200,r.text if r.status_code!=200 else '')
        self.assertIn('attachment',r.headers['content-disposition'])
        self.assertEqual(r.headers['content-type'],'application/octet-stream')
        with ZipFile(io.BytesIO(r.content)) as z:
            self.assertEqual(z.read('livrable/report.txt'),b'p1')

    def test_group_artifact_browser_filter_pagination_and_delete(self):
        self.collect('p1','p2')
        sample=self.root/'submission.txt';sample.write_text('training evidence',encoding='utf-8')
        # Many snapshots in one session, plus an artifact belonging to another group.
        one=self.learning.start_attempt(self.s['p1'],'APPSEC-WORKSPACE-DEMO')
        for _ in range(49):self.learning.add_artifact(one['id'],sample)
        other=self.learning.start_attempt(self.s['other'],'APPSEC-WORKSPACE-DEMO')
        self.learning.add_artifact(other['id'],sample)
        path=self.scope_path+'/artifacts'
        with patch.object(self.runtime,'capture',side_effect=AssertionError('list must not collect')):
            first=self.client.get(path);self.assertEqual(first.status_code,200,first.text)
            first=first.json();last=self.client.get(path,params={'page':2}).json()
            self.assertEqual((first['total'],first['page'],first['pages'],len(first['artifacts'])),(51,1,2,50))
            self.assertEqual((last['page'],len(last['artifacts'])),(2,1))
            records=first['artifacts']+last['artifacts']
            self.assertEqual(len({a['id'] for a in records}),51)
            self.assertEqual({a['participant_id'] for a in records},{'p1','p2'})
            self.assertEqual({a['display_name'] for a in records},{'P1','P2'})
            self.assertEqual(self.client.get(path,params={'page':999}).json()['page'],2)
            self.assertEqual(self.client.get(path,params={'page':0}).status_code,422)
            self.assertEqual(self.client.get(path,params={'session_id':self.s['other']}).status_code,422)
            empty=self.client.get(path,params={'session_id':self.s['p3']}).json()
            self.assertEqual((empty['total'],empty['artifacts']),(0,[]))
            scoped=self.client.get(path,params={'session_id':self.s['p2']}).json()
            self.assertEqual(scoped['total'],1)
            artifact=scoped['artifacts'][0];self.assertEqual(artifact['session_id'],self.s['p2'])
        aid=artifact['id'];sid=artifact['session_id']
        self.assertEqual(self.client.get(BASE+'/sessions/'+sid+'/artifacts/'+aid+'/download').status_code,200)
        self.assertEqual(self.post('/sessions/'+self.s['p1']+'/artifacts/'+aid+'/delete','learning-artifact-delete',{'confirmed':True}).status_code,422)
        self.assertEqual(self.post('/sessions/'+sid+'/artifacts/'+aid+'/delete','learning-artifact-delete',{'confirmed':True}).status_code,200)
        self.assertEqual(self.client.get(path).json()['total'],50)
        self.assertEqual(self.client.get(path,params={'session_id':sid}).json()['total'],0)
        self.assertEqual(len(self.learning.list_attempts(sid)),1)

    def test_selected_bundle_manifest_and_isolation(self):
        self.collect('p1','p2')
        r=self.post('/export','learning-export',self.selection('p1','p2'))
        self.assertEqual(r.status_code,200)
        with ZipFile(io.BytesIO(r.content)) as z:
            manifest=json.loads(z.read('manifest.json'))
            self.assertEqual(set(manifest['session_ids']),{self.s['p1'],self.s['p2']})
            self.assertEqual(len(manifest['artifacts']),2)
            for a in manifest['artifacts']:
                archived=z.read(a['archive_path'])
                self.assertEqual(hashlib.sha256(archived).hexdigest(),a['sha256'])
                with ZipFile(io.BytesIO(archived)) as inner:
                    self.assertEqual(inner.read('livrable/report.txt').decode(),a['participant_id'])
        r=self.post('/export','learning-export',self.selection('p1'))
        with ZipFile(io.BytesIO(r.content)) as z:
            self.assertEqual(len(json.loads(z.read('manifest.json'))['artifacts']),1)
        self.assertEqual(self.post('/export','learning-export',self.selection('other')).status_code,422)
        with patch('ghde_labs.application.learning_management.MAX_EXPORT_BYTES',1):
            self.assertEqual(self.post('/export','learning-export',self.selection('p1')).status_code,422)

    def test_corrupted_artifact_refuses_individual_and_bundle(self):
        self.collect('p1')
        sid=self.s['p1']
        a=self.learning.repository.session_artifacts(sid)[0]
        self.learning.artifacts._blob(a['id']).write_bytes(b'tampered')
        self.assertEqual(self.client.get(BASE+'/sessions/'+sid+'/artifacts/'+a['id']+'/download').status_code,422)
        self.assertEqual(self.post('/export','learning-export',self.selection('p1')).status_code,422)

    def test_release_selected_targets_with_preview_hash_and_confirmation(self):
        preview=self.client.get(self.scope_path+'/corrections').json()['files']
        request={**self.selection('p1'),'files':['solution.txt'],'hashes':{'solution.txt':preview[0]['sha256']},'confirmed':False}
        self.assertEqual(self.post('/corrections/release','learning-release',request).status_code,422)
        request['confirmed']=True
        self.solution.write_text('changed',encoding='utf-8')
        self.assertEqual(self.post('/corrections/release','learning-release',request).status_code,422)
        request['hashes']['solution.txt']=hashlib.sha256(b'changed').hexdigest()
        r=self.post('/corrections/release','learning-release',request)
        self.assertEqual(r.status_code,202,r.text)
        result=self.finish(r.json()['id'])
        self.assertEqual(result['status'],'published')
        self.assertEqual(self.runtime.copies,[(self.s['p1'],['solution.txt'],'/opt/correction')])
        self.assertEqual(self.client.get(BASE+'/sessions/'+self.s['p1']).json()['corrections'][0]['status'],'published')
        self.assertEqual(self.client.get(BASE+'/sessions/'+self.s['p2']).json()['corrections'],[])

    def test_release_group_selection_does_not_expand_to_unselected(self):
        hashes={'solution.txt':hashlib.sha256(b'reference').hexdigest()}
        r=self.post('/corrections/release','learning-release',{**self.selection('p1','p2'),'files':['solution.txt'],'hashes':hashes,'confirmed':True})
        self.assertEqual(r.status_code,202)
        self.assertEqual(self.finish(r.json()['id'])['status'],'published')
        self.assertEqual({x[0] for x in self.runtime.copies},{self.s['p1'],self.s['p2']})

    def test_participant_never_gets_learning_admin_endpoints(self):
        svc=build_participant_access(self.root,Deployment())
        with TestClient(create_participant_app(svc),base_url='http://localhost:8766') as participant:
            self.assertEqual(participant.get('/learning').status_code,404)
            self.assertEqual(participant.get(self.scope_path).status_code,404)
            self.assertEqual(participant.get(self.scope_path+'/artifacts').status_code,404)


class LanEncodingTests(unittest.TestCase):
    def test_docker_output_utf8_independent_of_windows_locale(self):
        from subprocess import CompletedProcess
        data='{"remark":"\u201d \u275d"}'.encode('utf-8')
        with patch('ghde_labs.lan.subprocess.run',return_value=CompletedProcess([],0,data,b'')) as mock:
            self.assertEqual(docker_output(['inspect']),data.decode('utf-8'))
            self.assertNotIn('text',mock.call_args.kwargs)


if __name__ == '__main__':
    unittest.main()
