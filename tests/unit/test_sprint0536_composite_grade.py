"""Weighted grades are derived from current published evidence, not progress/drafts."""
import io
import json
import unittest
from zipfile import ZipFile
from unittest.mock import patch

from ghde_labs.application.composite_grade import CompositeGradeEngine, aggregate
from ghde_labs.application.composite_progress import CompositeProgressEngine
from ghde_labs.models import SessionState
from ghde_labs.validation import ValidationError
import test_sprint05355_multi_evaluation as multi
import test_sprint0522_learning_dashboard as fixture

BASE,LAB,JUICE,REPORT=multi.BASE,multi.LAB,multi.JUICE,multi.REPORT


class GradeMathTests(unittest.TestCase):
    def item(self,weight,score=None,state='final',maximum=100):
        return {'weight':weight,'earned_points':score,'max_points':maximum if score is not None else None,'status':state}

    def test_final_partial_pending_and_zero(self):
        a,b=self.item(60,80),self.item(40,70)
        self.assertEqual(aggregate([a,b])['score_percent'],76)
        missing=self.item(40,None,'pending')
        r=aggregate([a,missing])
        self.assertEqual(r['provisional_score_percent'],48)
        self.assertIsNone(r['score_percent'])
        self.assertEqual(r['status'],'partial')
        self.assertEqual(aggregate([a,self.item(40,10,'partial')])['provisional_score_percent'],52)
        self.assertIsNone(aggregate([missing])['provisional_score_percent'])
        self.assertEqual(aggregate([self.item(1,0,'partial'),missing])['provisional_score_percent'],0)
        self.assertEqual(aggregate([self.item(1,0)])['score_percent'],0)
        self.assertEqual(aggregate([a,self.item(0,None,'pending')])['score_percent'],80)
        self.assertEqual(aggregate([])['status'],'not_assigned')
        self.assertEqual(aggregate([self.item(1,1,maximum=3),self.item(1,0)])['score_percent'],16.67)


class CompositeGradeTests(unittest.TestCase):
    setUp=multi.MultiEvaluationTests.setUp
    finish=multi.MultiEvaluationTests.finish
    selection=multi.MultiEvaluationTests.selection
    configure=multi.MultiEvaluationTests.configure
    choose=multi.MultiEvaluationTests.choose
    run_eval=multi.MultiEvaluationTests.run_eval
    post_eval=multi.MultiEvaluationTests.post_eval
    transition=multi.MultiEvaluationTests.transition
    publish=multi.MultiEvaluationTests.publish
    scope=multi.MultiEvaluationTests.scope
    capture=multi.MultiEvaluationTests.capture
    result=multi.MultiEvaluationTests.result
    grade=multi.MultiEvaluationTests.grade
    group_post=multi.MultiEvaluationTests.group_post
    set_profile=multi.MultiEvaluationTests.set_profile
    setup_portal=multi.MultiEvaluationTests.setup_portal
    activate=multi.MultiEvaluationTests.activate
    path=multi.MultiEvaluationTests.path
    engine=multi.MultiEvaluationTests.engine
    post=fixture.LearningDashboardTests.post

    @property
    def grading(self):return CompositeGradeEngine(self.learning)

    def prepare(self):
        self.configure('p1','first','second')
        self.choose('p1',JUICE,REPORT)
        sid=self.s['p1']
        cfg=self.grading.configuration(sid)
        self.grading.configure(sid,{'expected_token':cfg['token'],'weights':{JUICE:60,REPORT:40}})
        return sid

    def test_published_only_and_full_weights(self):
        sid=self.prepare()
        self.run_eval('p1')
        auto=self.result('p1')
        report=self.grade(points=[10,None,None,None])
        self.assertEqual(self.grading.view(sid)['global']['status'],'pending')
        self.assertIsNone(self.grading.view(sid)['global']['provisional_score_percent'])
        self.setup_portal()
        self.assertEqual(self.portal.get(self.path('p1','evaluation')).status_code,401)
        self.activate('p1')
        self.assertIsNone(self.portal.get(self.path('p1','evaluation')).json()['composite_grade']['global']['provisional_score_percent'])
        self.publish('p1',auto)
        self.assertEqual(self.grading.view(sid)['global']['provisional_score_percent'],20)
        r=self.transition('p1',report['id'],'publish-partial',confirmed=True,feedback='Interim')
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.grading.view(sid)['global']['provisional_score_percent'],24)
        p=self.portal.get(self.path('p1','evaluation')).json()['composite_grade']
        self.assertEqual(p['global']['provisional_score_percent'],24)
        self.assertIsNone(p['global']['score_percent'])
        self.assertEqual(p['global']['final_count'],1)
        self.assertNotIn('result_id',json.dumps(p))
        self.assertNotIn('configuration_token',json.dumps(p))
        self.assertNotIn('Manual feedback',json.dumps(p))
        self.assertEqual(self.portal.get(self.path('p2','evaluation')).status_code,401)
        final=self.grade(points=[20,20,20,10])
        self.assertEqual(self.grading.view(sid)['global']['provisional_score_percent'],24)
        self.publish('p1',final)
        self.assertEqual(self.grading.view(sid)['global']['score_percent'],48)
        self.assertIsNone(self.grading.view(sid)['global']['provisional_score_percent'])
        # A newer private draft cannot silently change the published grade.
        self.grade(points=[0,0,0,0])
        self.assertEqual(self.grading.view(sid)['global']['score_percent'],48)
        progress=CompositeProgressEngine(self.learning)
        cfg=progress.configuration(sid)
        progress.configure(sid,{'expected_token':cfg['token'],'weights':{JUICE:1,REPORT:9}})
        self.assertEqual(self.grading.view(sid)['global']['score_percent'],48)
        with patch.object(self.runtime,'capture',side_effect=AssertionError('Grade is not a collector')):
            r=self.client.get(BASE+'/groups/group1/labs/'+LAB+'/composite-grades')
        self.assertEqual(r.status_code,200,r.text)
        row=next(x for x in r.json()['participants'] if x['session_id']==sid)
        self.assertEqual(row['global']['score_percent'],48)
        self.assertEqual(self.grading.configuration(sid)['source'],'custom')

    def test_context_change_and_selection(self):
        sid=self.prepare()
        self.run_eval('p1');self.publish('p1',self.result('p1'))
        self.publish('p1',self.grade())
        self.assertEqual(self.grading.view(sid)['global']['score_percent'],60)
        rule=self.engine.session_rule(sid,REPORT)
        self.engine.configure_session(sid,{'expected_token':rule['token'],'settings':{
            'criteria':rule['configuration']['criteria'],'passing_threshold':80}},REPORT)
        data=self.grading.view(sid)
        self.assertEqual(data['global']['provisional_score_percent'],20)
        self.assertEqual(next(c for c in data['components'] if c['id']==REPORT)['status'],'definition_changed')
        self.assertEqual(self.grading.configuration(sid)['source'],'custom')
        self.choose('p1',JUICE)
        self.assertEqual(self.grading.configuration(sid)['source'],'selection_changed')
        self.assertEqual(self.grading.view(sid)['global']['score_percent'],33.33)
        self.choose('p1')
        self.assertEqual(self.grading.view(sid)['global']['status'],'not_assigned')

    def test_validation_scoping_and_lock(self):
        sid=self.prepare();path=BASE+'/sessions/'+sid+'/grade-weights'
        cfg=self.client.get(path).json()
        self.assertEqual(cfg['source'],'custom')
        for weights in ({JUICE:0,REPORT:0},{JUICE:1},{JUICE:True,REPORT:20},{JUICE:1001,REPORT:1},{JUICE:1,REPORT:1,'unknown':1}):
            with self.assertRaises(ValidationError):self.grading.configure(sid,{'expected_token':cfg['token'],'weights':weights})
        previous=self.grading.view(sid)['calculation_token']
        payload={'expected_token':cfg['token'],'weights':{JUICE:0,REPORT:1}}
        h={'Origin':'http://untrusted.test','X-GHDE-Action':'grade-weights-configure'}
        self.assertNotEqual(self.client.post(path,json=payload,headers=h).status_code,200)
        h['Origin']=fixture.ORIGIN
        self.assertEqual(self.client.post(path,json=payload,headers=h).status_code,200)
        self.assertNotEqual(self.grading.view(sid)['calculation_token'],previous)
        self.assertEqual(self.client.post(path,json=payload,headers=h).status_code,422)
        self.assertEqual(self.grading.configuration(self.s['p2'])['source'],'equal')
        # Autonomous assignments lock the weighting after first provisioning.
        p3=self.s['p3']
        from ghde_labs.learning.appsec import default_profile
        profile=default_profile()
        profile['juice-shop']={'mode':'selected','keys':['first','second']}
        group=self.client.get('/api/v1/groups/group1').json()
        target=next(p['sessions'][0] for p in group['participants'] if p['id']=='p3')
        r=self.group_post('group1/learning-configurations','learning-configure',
            {'lab_id':LAB,'targets':[{'session_id':p3,'revision':target['learning']['revision']}],
             'learning':{'mode':'autonomous','configuration':profile,'account':{'webgoat_user':'p3'}}})
        self.assertEqual(r.status_code,200,r.text)
        self.choose('p3',JUICE,REPORT)
        self.learning.sessions.update_session(p3,SessionState.RUNNING,{})
        cfg=self.grading.configuration(p3)
        self.assertFalse(cfg['editable'])
        with self.assertRaises(ValidationError):self.grading.configure(p3,{'expected_token':cfg['token'],'weights':None})

    def test_archive_snapshot_and_weight_roundtrip(self):
        sid=self.prepare()
        self.run_eval('p1');self.publish('p1',self.result('p1'))
        r=self.post('/archive/pedagogical/export','learning-pedagogical-archive-export',{**self.selection('p1'),'contents':['evaluations']})
        self.assertEqual(r.status_code,200,r.text[:300] if r.status_code!=200 else '')
        with ZipFile(io.BytesIO(r.content)) as z:
            p=json.loads(z.read('participants/p1/evaluations/composite-grade.json'))
            self.assertEqual(p['global']['provisional_score_percent'],20)
            self.assertIn('Note globale du lab',z.read('participants/p1/index.html').decode())
            self.assertIn('Note provisoire (%)',z.read('group-composite-grades.csv').decode('utf-8-sig'))
        report=self.post('/archive/evaluations/export','learning-evaluation-history-export',self.selection('p1'))
        self.assertEqual(report.status_code,200,report.text[:300])
        snapshots=report.json()['composite_grades']
        self.assertEqual(len(snapshots),1)
        self.assertEqual(snapshots[0]['session_id'],sid)
        self.assertEqual(snapshots[0]['global']['provisional_score_percent'],20)
        r=self.post('/archive/export','learning-archive-export',self.selection('p1'))
        self.assertEqual(r.status_code,200)
        with ZipFile(io.BytesIO(r.content)) as z:
            manifest=json.loads(z.read('manifest.json'))
            self.assertEqual(manifest['schema_version'],2)
            self.assertEqual(len(manifest['tables']['grade_weight_revisions_v1']),1)
        with self.learning.repository.connect() as db,db:
            db.execute('DELETE FROM grade_weight_revisions_v1 WHERE session_id=?',(sid,))
        self.assertEqual(self.grading.configuration(sid)['source'],'equal')
        response=self.client.post(fixture.BASE+'/groups/group1/labs/'+LAB+'/archive/import',
            content=r.content,headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-archive-import','Content-Type':'application/zip'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['inserted']['grade_weight_revisions_v1'],1)
        self.assertEqual(self.grading.view(sid)['global']['provisional_score_percent'],20)
