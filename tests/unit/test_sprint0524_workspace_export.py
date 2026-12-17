import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import test_sprint0522_learning_dashboard as fixture
from ghde_labs.learning.collectors import Capture
from ghde_labs.learning.workspace import EXERCISE_ID
from ghde_labs.models import SessionState
from ghde_labs.validation import ValidationError


class WorkspaceExportTests(unittest.TestCase):
    setUp = fixture.LearningDashboardTests.setUp
    selection = fixture.LearningDashboardTests.selection
    finish = fixture.LearningDashboardTests.finish
    post = fixture.LearningDashboardTests.post

    def setup_workspace(self):
        self.counter = 0
        self.fail_resources = set()
        self.captures = []
        def capture(session,spec,staging):
            self.captures.append((session.participant_id,spec['path']))
            if spec['path']=='/opt/ressources':
                if session.participant_id in self.fail_resources:
                    raise ValidationError('fake missing resources')
                path=staging/'ressources';path.mkdir()
                (path/'guide.pdf').write_bytes(b'%PDF reference')
            elif spec['path']=='/home/student/workspace':
                path=staging/'workspace';path.mkdir()
                for folder in ('exercises','projects','exchange','livrable'):
                    (path/folder).mkdir()
                (path/'projects'/'nested').mkdir()
                (path/'projects'/'nested'/'main.txt').write_text(session.participant_id+'-'+str(self.counter))
                (path/'exchange'/'received.txt').write_bytes(b'feedback')
            else:
                raise AssertionError(spec)
            return Capture([path],{'path':spec['path']})
        self.runtime.capture=capture

    def collect(self,*people):
        self.counter+=1
        response=self.post('/workspaces/collect','learning-workspace-collect',self.selection(*people))
        self.assertEqual(response.status_code,202,response.text)
        return self.finish(response.json()['id'])

    def export(self,*people):
        return self.post('/workspaces/export','learning-workspace-export',self.selection(*people))

    def test_individual_flat_zip_and_resources(self):
        self.setup_workspace()
        self.assertEqual(self.export('p1').status_code,422)
        self.assertEqual(self.collect('p1')['status'],'collected')
        r=self.export('p1')
        self.assertEqual(r.status_code,200)
        with ZipFile(io.BytesIO(r.content)) as z:
            self.assertEqual(z.read('workspace/projects/nested/main.txt'),b'p1-1')
            self.assertEqual(z.read('workspace/exchange/received.txt'),b'feedback')
            self.assertIn('workspace/exercises/',z.namelist())
            self.assertEqual(z.read('ressources/guide.pdf'),b'%PDF reference')
            self.assertFalse(any('correction' in name or name.endswith('.zip') for name in z.namelist()))
            m=json.loads(z.read('manifest.json'))
            self.assertEqual(m['participants'][0]['participant_id'],'p1')
            self.assertEqual(len(m['participants'][0]['artifacts']),2)
        self.assertEqual(set(self.captures),{('p1','/home/student/workspace'),('p1','/opt/ressources')})
        self.assertIn('workspace-p1.zip',r.headers['content-disposition'])

    def test_group_latest_only_and_history_after_destroy(self):
        self.setup_workspace()
        self.collect('p1','p2')
        self.collect('p1')
        r=self.export('p1','p2')
        self.assertEqual(r.status_code,200)
        with ZipFile(io.BytesIO(r.content)) as z:
            self.assertEqual(z.read('participant-p1/workspace/projects/nested/main.txt'),b'p1-2')
            self.assertEqual(z.read('participant-p2/workspace/projects/nested/main.txt'),b'p2-1')
            self.assertEqual(z.read('participant-p2/ressources/guide.pdf'),b'%PDF reference')
            self.assertFalse(any('exercise-' in name for name in z.namelist()))
        p1=self.learning.list_attempts(self.s['p1'])
        self.assertEqual(len(p1),2)
        self.assertTrue(all(a['exercise_id']==EXERCISE_ID for a in p1))
        self.learning.sessions.update_session(self.s['p1'],SessionState.DESTROYED,{})
        self.assertEqual(self.export('p1').status_code,200)

    def test_partial_latest_does_not_mix_old_resources(self):
        self.setup_workspace()
        self.collect('p1','p2')
        self.fail_resources.add('p1')
        result=self.collect('p1','p2')
        self.assertEqual(result['status'],'partial')
        self.assertEqual(self.export('p1').status_code,422)
        self.assertIn('incomplete',self.export('p1').json()['detail'])
        self.assertEqual(self.export('p1','p2').status_code,422)
        self.assertEqual(self.export('p2').status_code,200)
        self.fail_resources.clear()
        self.collect('p1')
        self.assertEqual(self.export('p1','p2').status_code,200)

    def test_independent_of_learning_yaml_and_scope(self):
        self.setup_workspace()
        (self.root/'labs'/fixture.LAB/'learning.yaml').unlink()
        self.assertEqual(self.collect('p1')['status'],'collected')
        self.assertEqual(self.export('p1').status_code,200)
        self.assertEqual(self.export('other').status_code,422)
        self.assertEqual(self.post('/workspaces/collect','learning-workspace-collect',self.selection('other')).status_code,422)
        self.assertEqual(self.post('/workspaces/export','learning-workspace-export',self.selection('p1'),origin='http://attacker.test').status_code,403)

    def test_empty_resources_and_corrupt_blob(self):
        self.setup_workspace()
        inner=self.runtime.capture
        def empty(session,spec,staging):
            if spec['path']=='/opt/ressources':
                p=staging/'ressources';p.mkdir();return Capture([p],{})
            return inner(session,spec,staging)
        self.runtime.capture=empty
        self.collect('p1')
        r=self.export('p1')
        self.assertEqual(r.status_code,200)
        with ZipFile(io.BytesIO(r.content)) as z:
            self.assertIn('ressources/',z.namelist())
        a=self.learning.repository.session_artifacts(self.s['p1'])[0]
        self.learning.artifacts._blob(a['id']).write_bytes(b'corrupted')
        self.assertEqual(self.export('p1').status_code,422)

    def test_latest_workspace_preview_and_counts(self):
        self.setup_workspace()
        result=self.collect('p1')
        root=result['targets'][0]['results'][0]
        self.assertEqual(root['artifact_summaries'][0]['file_count'],2)
        self.collect('p1')
        detail=self.client.get(fixture.BASE+'/sessions/'+self.s['p1']).json()
        preview=detail['workspace']
        self.assertEqual(preview['status'],'ready')
        self.assertEqual(preview['snapshot_number'],2)
        self.assertEqual(preview['roots']['workspace']['file_count'],2)
        self.assertEqual(preview['roots']['workspace']['files'],['exchange/received.txt','projects/nested/main.txt'])
        with ZipFile(io.BytesIO(self.export('p1').content)) as z:
            self.assertEqual(z.read('workspace/projects/nested/main.txt'),b'p1-2')
            m=json.loads(z.read('manifest.json'))
            self.assertEqual(m['participants'][0]['artifacts'][0]['file_count'],2)

    def test_failed_attempt_does_not_export_stale_snapshot(self):
        self.setup_workspace()
        self.collect('p1')
        with self.learning.sessions.operation_lock():
            result=self.collect('p1')
        self.assertEqual(result['status'],'failed')
        self.assertIn('Another local lifecycle',result['targets'][0]['error'])
        detail=self.client.get(fixture.BASE+'/sessions/'+self.s['p1']).json()
        self.assertEqual(detail['workspace']['status'],'failed')
        self.assertIn('Another local lifecycle',detail['workspace']['error'])
        self.assertEqual(self.export('p1').status_code,422)

    def test_empty_workspace_is_explicit(self):
        self.setup_workspace()
        inner=self.runtime.capture
        def empty(session,spec,staging):
            if spec['path']=='/home/student/workspace':
                p=staging/'workspace';(p/'livrable').mkdir(parents=True)
                return Capture([p],{'container_id':'a'*64})
            return inner(session,spec,staging)
        self.runtime.capture=empty
        result=self.collect('p1')
        self.assertEqual(result['targets'][0]['results'][0]['artifact_summaries'][0]['file_count'],0)
        detail=self.client.get(fixture.BASE+'/sessions/'+self.s['p1']).json()
        self.assertEqual(detail['workspace']['status'],'empty')
        self.assertEqual(detail['workspace']['roots']['workspace']['file_count'],0)
        self.assertEqual(detail['workspace']['roots']['workspace']['container_id'],'a'*64)

    def test_export_limit(self):
        self.setup_workspace();self.collect('p1')
        with patch('ghde_labs.application.workspace_export.MAX_EXPORT_BYTES',1):
            self.assertEqual(self.export('p1').status_code,422)


if __name__=='__main__':
    unittest.main()
