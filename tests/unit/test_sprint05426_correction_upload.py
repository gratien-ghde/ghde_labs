"""On-demand correction publication uses the document upload protocol."""
import hashlib
from pathlib import Path
import shutil
import tempfile
import unittest
from ghde_labs.learning.exchange import MEDIA_TYPE
from test_sprint0523_documents import wire
from test_sprint0522_learning_dashboard import BASE, LAB, ORIGIN, LearningDashboardTests
from test_sprint0521_workspace_corrections import CorrectionReleaseTests
from ghde_labs.models import SessionState


class CorrectionUploadDashboardTests(unittest.TestCase):
    setUp = LearningDashboardTests.setUp
    selection = LearningDashboardTests.selection
    finish = LearningDashboardTests.finish

    def send(self, payload, origin=ORIGIN, action='learning-upload-corrections', media=MEDIA_TYPE):
        return self.client.post(BASE+'/corrections/upload', content=payload, headers={
            'Origin': origin, 'X-GHDE-Action': action, 'Content-Type': media})

    def test_no_repository_directory_and_selected_recipients(self):
        shutil.rmtree(self.solution.parent)
        sent = []
        def publish(session, files, *, target_path, upload_root):
            self.assertEqual(target_path, '/opt/correction')
            sent.append((session.id, upload_root, [(f['name'], Path(f['path']).read_bytes()) for f in files]))
            return {'status':'published','files':[
                {k:f[k] for k in ('name','size_bytes','sha256')} | {'status':'published'} for f in files]}
        self.runtime.publish_corrections = publish
        docs = [('Corrigé.pdf', b'%PDF\x00\xff'), ('projet.zip', b'PK')]
        self.learning.sessions.update_session(self.s['p2'], SessionState.STOPPED,{})
        r = self.send(wire(self.selection('p1','p2','p3'), docs))
        self.assertEqual(r.status_code, 202, r.text)
        result = self.finish(r.json()['id'])
        self.assertEqual(result['status'], 'partial')
        self.assertEqual([x['status'] for x in result['targets']], ['published','published','failed'])
        self.assertEqual([x[0] for x in sent], [self.s['p1'],self.s['p2']])
        for _, stage, contents in sent:
            self.assertEqual(contents, docs)
            self.assertFalse(stage.exists())
        history = self.corrections.history(session_id=self.s['p1'])
        self.assertEqual(history[0]['files'][0]['sha256'], hashlib.sha256(docs[0][1]).hexdigest())
        self.assertEqual(self.corrections.history(session_id=self.s['other']), [])
        self.assertFalse(self.solution.parent.exists())
        self.assertEqual(self.corrections.list_corrections(LAB)['files'], [])

    def test_guardrails(self):
        good = wire(self.selection('p1'), [('note.pdf',b'abc')])
        self.assertEqual(self.send(good, origin='http://example.test').status_code,403)
        self.assertEqual(self.send(good, action='learning-send-documents').status_code,403)
        self.assertEqual(self.send(good, media='application/json').status_code,415)
        for data in (
            wire(self.selection('p1','other'),[('a.txt',b'a')]),
            wire(self.selection('p1'),[('a.txt',b'a')],confirmed=False),
            wire(self.selection('p1'),[('../bad.txt',b'a')]),
            wire(self.selection('p1'),[('É.txt',b'a'),('e\u0301.txt',b'b')]),
            good[:-1],
        ):
            self.assertEqual(self.send(data).status_code,422)
        self.assertEqual(self.corrections.history(session_id=self.s['p1']),[])

    def test_page_has_upload_for_both_kinds(self):
        html=self.client.get('/learning').text
        for name in ('learning-correction-upload','learning-correction-drop','learning-release',
                     'learning-documents','learning-document-drop','learning-send-documents'):
            self.assertIn('id="'+name+'"',html)


class CorrectionUploadRuntimeTests(unittest.TestCase):
    setUp = CorrectionReleaseTests.setUp

    def test_uploaded_bytes_use_existing_docker_transport(self):
        shutil.rmtree(self.correction_dir)
        with tempfile.TemporaryDirectory() as temp:
            stage=Path(temp)
            payload=stage/'payload-00'
            payload.write_bytes(b'PDF correction content')
            item={'name':'Corrigé.pdf','path':str(payload),'size_bytes':payload.stat().st_size,
                  'sha256':hashlib.sha256(payload.read_bytes()).hexdigest()}
            data={'group_id':self.p1.group_id,'lab_id':LAB,'session_ids':[self.p1.id],'confirmed':True}
            result=self.engine.release_uploaded(data,[item],stage)
            self.assertEqual(result['status'],'published',result)
            self.assertEqual(self.docker.published[(self.cid1,'/opt/correction/Corrigé.pdf')],payload.read_bytes())
            self.assertNotIn((self.cid2,'/opt/correction/Corrigé.pdf'),self.docker.published)
            self.assertEqual(self.docker.published_modes['Corrigé.pdf'],0o644)


if __name__=='__main__':
    unittest.main()
