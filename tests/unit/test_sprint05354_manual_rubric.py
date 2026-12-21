"""Manual rubric: offline scoring, immutable drafts and scoped evidence."""
import json
import unittest
from unittest.mock import patch
from ghde_labs.models import SessionState
from ghde_labs.validation import CatalogManager, ParticipantManager, ValidationError
from ghde_labs.learning.evaluation.engine import EvaluationEngine
from ghde_labs.application.learning_archive import delete_artifact
import test_sprint0522_learning_dashboard as fixture

LAB='GHDE-OT-001'
BASE='/api/v1/evaluation'


class ManualRubricTests(unittest.TestCase):
    def setUp(self):
        fixture.LearningDashboardTests.setUp(self)
        catalog=CatalogManager(self.root).list()
        spec=ParticipantManager(self.root).parse({'schema_version':1,'group':{'id':'ot','name':'OT'},
            'participants':[{'id':p,'display_name':p,'labs':[LAB]} for p in ('ot1','ot2')]},catalog)
        self.learning.sessions.import_group(spec,catalog)
        self.s={s.participant_id:s.id for s in self.learning.sessions.list_sessions()}
        self.sid=self.s['ot1']
        self.engine=EvaluationEngine(self.learning)

    def form(self):
        return self.engine.manual_form(self.sid)

    def scores(self,form,points=None,refs=None):
        return [{'id':c['id'],'points':c['max_points'] if points is None else points[i],
                 'comment':'Feedback '+str(i),'artifact_ids':refs if refs and i==0 else []}
                for i,c in enumerate(form['configuration']['criteria'])]

    def save(self,form,points=None,refs=None):
        return self.engine.save_manual(self.sid,{'context_token':form['context_token'],
            'expected_result_id':form['expected_result_id'],'scores':self.scores(form,points,refs)})

    def test_partial_zero_and_offline_publication(self):
        self.learning.sessions.update_session(self.sid,SessionState.STOPPED,{})
        with patch.object(self.runtime,'capture',side_effect=AssertionError('No collector')):
            first=self.save(self.form(),[None,0,10,5])
            self.assertEqual(first['result']['status'],'incomplete')
            self.assertIsNone(first['result']['score_percent'])
            self.assertFalse(self.engine.detail(self.sid,first['id'])['ready_for_transition'])
            with self.assertRaises(ValidationError):self.engine.transition(self.sid,first['id'],'validated',{'feedback':''})
            self.assertEqual(self.form()['draft'][1]['earned_points'],0)
            form=self.form()
            second=self.save(form,[20,30,10.25,10])
            self.assertEqual(second['result']['score_percent'],70.25)
            self.assertTrue(second['result']['passed'])
            with self.assertRaises(ValidationError):self.save(form)
            self.learning.sessions.update_session(self.sid,SessionState.DESTROYED,{})
            self.engine.transition(self.sid,second['id'],'validated',{'feedback':'Overall'})
            self.assertIsNone(self.engine.participant({'session_id':self.sid})['published'])
            self.engine.transition(self.sid,second['id'],'published',{'confirmed':True})
            published=self.engine.participant({'session_id':self.sid})['published']
            self.assertEqual(published['criteria'][0]['comment'],'Feedback 0')
            self.assertNotIn('artifact_id',json.dumps(published))
            self.assertEqual(published['feedback'],'Overall')
            self.assertEqual(len(self.engine.history(self.sid)['results']),2)

    def test_override_and_api(self):
        self.assertEqual(self.engine.scope('ot',LAB)['evaluator'],'manual_rubric')
        group=self.client.get('/api/v1/groups/ot').json()
        self.assertTrue(group['participants'][0]['sessions'][0]['evaluation_supported'])
        self.assertEqual(self.engine.lab(fixture.LAB)['configuration']['evaluator'],'juice_shop')
        lab=self.engine.lab(LAB)
        settings={'criteria':[{'id':'report','title':'Report','max_points':3}],'passing_threshold':50}
        self.engine.configure_lab(LAB,{'expected_token':lab['token'],'settings':settings})
        old=self.form()
        self.assertEqual(len(old['configuration']['criteria']),1)
        rule=self.engine.session_rule(self.sid)
        self.engine.configure_session(self.sid,{'expected_token':rule['token'],'settings':{'criteria':[{'id':'other','title':'Other','max_points':3}],'passing_threshold':None}})
        with self.assertRaises(ValidationError):self.save(old)
        path=BASE+'/sessions/'+self.sid+'/manual-results'
        form=self.client.get(path).json()
        payload={'context_token':form['context_token'],'expected_result_id':None,'scores':self.scores(form,[1])}
        self.assertEqual(self.client.post(path,json=payload).status_code,403)
        response=self.client.post(path,json=payload,headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'evaluation-manual-save'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['result']['score_percent'],33.33)

    def test_strict_points_validation(self):
        form=self.form()
        for points in ([True,0,0,0],[-1,0,0,0],[31,0,0,0],[1.001,0,0,0],[float('nan'),0,0,0]):
            with self.assertRaises(ValidationError):self.save(form,points)
        rule=self.engine.lab(LAB)
        with self.assertRaises(ValidationError):
            self.engine.configure_lab(LAB,{'expected_token':rule['token'],'settings':{'criteria':[],'passing_threshold':50}})

    def test_evidence_scope_and_integrity(self):
        # Artifacts can be added to previously collected attempts; no Docker is needed.
        exercise=self.learning.definition(LAB)['exercises'][0]['id']
        for sid in (self.sid,self.s['ot2']):
            self.learning.sessions.update_session(sid,SessionState.RUNNING,{})
        a=self.learning.start_attempt(self.sid,exercise)
        other=self.learning.start_attempt(self.s['ot2'],exercise)
        f=self.root/'report.txt';f.write_text('report',encoding='utf-8')
        aid=self.learning.add_artifact(a['id'],f)['id']
        forbidden=self.learning.add_artifact(other['id'],f)['id']
        form=self.form()
        self.assertEqual([x['id'] for x in form['artifacts']],[aid])
        with self.assertRaises(ValidationError):self.save(form,refs=[forbidden])
        rec=self.save(form,refs=[aid])
        self.assertEqual(rec['evidence']['artifacts'][0]['artifact_id'],aid)
        with self.assertRaises(ValidationError):delete_artifact(self.learning,self.sid,aid)
        blob=self.learning.artifacts._blob(aid)
        blob.write_bytes(b'changed')
        with self.assertRaises(ValidationError):self.engine.transition(self.sid,rec['id'],'validated',{'feedback':''})
        blob.write_bytes(b'report')
        self.engine.transition(self.sid,rec['id'],'validated',{'feedback':''})
        self.engine.transition(self.sid,rec['id'],'published',{'confirmed':True})
        # Verify portable archive includes and restores rubric and pinned artifacts.
        base='/api/v1/learning'; selection={'group_id':'ot','lab_id':LAB,'session_ids':[self.sid]}
        response=self.client.post(base+'/archive/export',json=selection,headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-archive-export'})
        self.assertEqual(response.status_code,200,response.text[:300] if response.status_code!=200 else '')
        restored=self.client.post(base+'/groups/ot/labs/'+LAB+'/archive/import',content=response.content,
            headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-archive-import','Content-Type':'application/zip'})
        self.assertEqual(restored.status_code,200,restored.text)
        blob.unlink()
        failed=self.client.post(base+'/archive/export',json=selection,headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-archive-export'})
        self.assertEqual(failed.status_code,422,failed.text)
        self.assertIn(aid,failed.json()['detail'])
        history=self.client.post(base+'/archive/evaluations/export',json=selection,
            headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-evaluation-history-export'})
        self.assertEqual(history.status_code,200,history.text)
        exported=history.json()
        self.assertEqual(exported['kind'],'ghde-evaluation-history')
        self.assertEqual(len(exported['evaluations']),1)
        item=exported['evaluations'][0]
        self.assertEqual(item['id'],rec['id'])
        self.assertEqual(item['state'],'published')
        self.assertEqual(item['result']['score_percent'],100)
        self.assertEqual(item['evidence']['artifacts'][0]['artifact_id'],aid)
        self.assertEqual([t['state'] for t in item['transitions']],['validated','published'])
        self.assertEqual(self.client.post(base+'/archive/evaluations/export',json=selection).status_code,403)
        blob.write_bytes(b'report')
        with self.learning.repository.connect() as db,db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM evaluation_transitions_v1 WHERE result_id=?',(rec['id'],))
            db.execute('DELETE FROM evaluation_results_v1 WHERE id=?',(rec['id'],))
            db.execute('DELETE FROM learning_artifacts WHERE id=?',(aid,))
        self.learning.artifacts.discard(aid)
        restored=self.client.post(base+'/groups/ot/labs/'+LAB+'/archive/import',content=response.content,
            headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-archive-import','Content-Type':'application/zip'})
        self.assertEqual(restored.status_code,200,restored.text)
        self.assertEqual(self.engine.participant({'session_id':self.sid})['published']['score_percent'],100)
        self.assertEqual(self.learning.artifacts._blob(aid).read_bytes(),b'report')
