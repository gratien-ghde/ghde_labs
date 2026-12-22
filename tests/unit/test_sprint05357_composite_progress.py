"""Composite completion stays separate from grading and scoped to assignments."""
import io
import json
import unittest
from zipfile import ZipFile
from unittest.mock import patch

from ghde_labs.application.composite_progress import CompositeProgressEngine, aggregate, measured, juice_progress
from ghde_labs.validation import ValidationError
import test_sprint05355_multi_evaluation as multi
import test_sprint0522_learning_dashboard as fixture
import test_sprint05356_pedagogical_archive as archive
from test_sprint05345_participant_progress import PORTAL

JUICE, REPORT = multi.JUICE, multi.REPORT
BASE, LAB = multi.BASE, multi.LAB


class CompositeTests(unittest.TestCase):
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
    def composite(self):return CompositeProgressEngine(self.learning)

    def prepare(self):
        self.configure('p1','first','second')
        self.choose('p1',JUICE,REPORT)
        self.run_eval('p1')
        self.grade(points=[0,None,None,None])
        return self.s['p1']

    def test_individual_and_weighted_completion(self):
        sid=self.prepare()
        result=self.composite.view(sid)
        individual={c['id']:c for c in result['components']}
        self.assertEqual(individual[JUICE]['percent'],50)
        self.assertEqual(individual[REPORT]['percent'],25)
        self.assertEqual(result['global']['percent'],37.5)
        before=self.engine.session_rule(sid,JUICE)['context_token']
        cfg=self.composite.configuration(sid)
        self.composite.configure(sid,{'expected_token':cfg['token'],'weights':{JUICE:60,REPORT:40}})
        self.assertEqual(self.composite.view(sid)['global']['percent'],40)
        self.assertEqual(self.engine.session_rule(sid,JUICE)['context_token'],before)
        self.assertEqual(CompositeProgressEngine(self.learning).configuration(sid)['source'],'custom')
        with self.assertRaises(ValidationError):
            self.composite.configure(sid,{'expected_token':cfg['token'],'weights':None})
        self.choose('p1',REPORT)
        self.assertEqual(self.composite.configuration(sid)['source'],'selection_changed')
        self.assertEqual(self.composite.view(sid)['components'][0]['weight_percent'],100)

    def test_weights_validation_and_scope(self):
        sid=self.prepare()
        url=BASE+'/sessions/'+sid+'/progress-weights'
        cfg=self.client.get(url).json()
        for weights in ({JUICE:0,REPORT:0},{JUICE:-1,REPORT:2},{JUICE:2},{JUICE:2,REPORT:True}):
            with self.assertRaises(ValidationError):
                self.composite.configure(sid,{'expected_token':cfg['token'],'weights':weights})
        payload={'expected_token':cfg['token'],'weights':{JUICE:0,REPORT:1}}
        headers={'Origin':'http://untrusted.test','X-GHDE-Action':'progress-weights-configure'}
        self.assertNotEqual(self.client.post(url,json=payload,headers=headers).status_code,200)
        headers['Origin']=fixture.ORIGIN
        self.assertEqual(self.client.post(url,json=payload,headers=headers).status_code,200)
        self.assertEqual(self.composite.view(sid)['global']['percent'],25)
        results=self.client.get(BASE+'/groups/group1/labs/'+LAB+'/composite-progress')
        self.assertEqual(results.status_code,200,results.text)
        self.assertEqual(next(r for r in results.json()['participants'] if r['session_id']==sid)['global']['percent'],25)

    def test_missing_observation_and_zero_weight(self):
        sid=self.s['p1']
        self.configure('p1','first','second')
        self.choose('p1',JUICE,REPORT)
        r=self.composite.view(sid)
        self.assertIsNone(r['global']['percent'])
        self.assertEqual(r['global']['status'],'incomplete')
        data=self.composite.configuration(sid)
        self.composite.configure(sid,{'expected_token':data['token'],'weights':{JUICE:0,REPORT:1}})
        self.assertEqual(self.composite.view(sid)['global']['percent'],0)
        partial=juice_progress({'status':'collected','summary':{'available_count':2,'solved':2,'missing':1,'disabled':2}})
        self.assertEqual(partial['percent'],100)
        self.assertFalse(aggregate([{**partial,'weight':1}])['complete'])
        self.assertIsNone(aggregate([{**measured(0,0),'weight':1}])['percent'])

    def test_participant_authenticated_manual_only_and_no_draft_details(self):
        sid=self.prepare()
        self.choose('p1',REPORT)
        self.grade(points=[0,0,None,None])
        self.setup_portal()
        path=self.path('p1','composite-progress')
        self.assertEqual(self.portal.get(path).status_code,401)
        self.activate('p1')
        r=self.portal.get(path);self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['global']['percent'],50)
        self.assertNotIn('Manual feedback',r.text)
        self.assertNotIn('earned_points',r.text)
        self.assertNotIn('score_percent',r.text)
        self.assertEqual(self.portal.get(self.path('p2','composite-progress')).status_code,401)
        with patch.object(self.access,'progress_refresher',side_effect=AssertionError('manual only')):
            r=self.portal.post(path+'/refresh',json={},headers={'Origin':PORTAL,'X-GHDE-Action':'participant-composite-progress-refresh'})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['global']['percent'],50)

    def test_three_manual_criteria_partial_save_and_reopen(self):
        sid=self.s['p1']
        self.choose('p1',REPORT)
        rule=self.engine.session_rule(sid,REPORT)
        self.engine.configure_session(sid,{'expected_token':rule['token'],'settings':{
            'criteria':[{'id':c,'title':c,'max_points':10} for c in ('one','two','three')],
            'passing_threshold':None}},REPORT)
        record=self.grade(eid=REPORT,points=[0,None,None])
        self.assertIsNone(record['result']['score_percent'])
        self.assertFalse(self.engine.detail(sid,record['id'])['ready_for_transition'])
        result=self.composite.view(sid)
        self.assertEqual(result['global']['percent'],33.33)
        self.assertEqual(result['components'][0]['completed'],1)
        draft=self.engine.manual_form(sid,REPORT)['draft']
        self.assertEqual([c['earned_points'] for c in draft],[0,None,None])
        self.setup_portal();self.activate('p1')
        progress=self.portal.get(self.path('p1','composite-progress'))
        self.assertEqual(progress.status_code,200)
        self.assertEqual(progress.json()['global']['percent'],33.33)
        self.assertNotIn('earned_points',progress.text)
        self.grade(eid=REPORT,points=[None,None,None])
        self.assertEqual(self.composite.view(sid)['global']['percent'],0)
        record=self.grade(eid=REPORT,points=[0,5,10])
        self.assertEqual(self.composite.view(sid)['global']['percent'],100)
        self.assertEqual(record['result']['score_percent'],50)

    def test_live_automatic_measurement_and_manual_progress(self):
        sid=self.prepare()
        self.setup_portal();self.activate('p1')
        self.access.progress_refresher.runtime_factory=lambda:self.runtime
        path=self.path('p1','composite-progress')
        with patch.object(self.runtime,'capture',side_effect=self.capture) as capture:
            r=self.portal.post(path+'/refresh',json={},headers={'Origin':PORTAL,'X-GHDE-Action':'participant-composite-progress-refresh'})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['global']['percent'],37.5)
        self.assertEqual(r.json()['observation']['source'],'live')
        self.assertEqual(capture.call_count,1)
        self.assertNotIn('Manual feedback',r.text)
        self.assertNotIn('container_id',r.text)

    def _three_criteria(self):
        sid=self.s['p1'];self.choose('p1',REPORT)
        rule=self.engine.session_rule(sid,REPORT)
        self.engine.configure_session(sid,{'expected_token':rule['token'],'settings':{
            'criteria':[{'id':k,'title':k,'max_points':n} for k,n in [('one',30),('two',40),('bonus',30)]],
            'passing_threshold':70}},REPORT)
        return sid

    def test_publish_partial_continue_and_publish_final(self):
        sid=self._three_criteria()
        record=self.grade(eid=REPORT,points=[25,30,None]);rid=record['id']
        d=self.engine.detail(sid,rid)
        self.assertFalse(d['ready_for_transition'])
        self.assertTrue(d['ready_for_partial_publication'])
        self.assertEqual(d['provisional']['score_percent'],55)
        self.assertIsNone(d['result']['score_percent'])
        self.assertEqual(self.transition('p1',rid,'validate',feedback='').status_code,422)
        self.assertEqual(self.transition('p1',rid,'publish-partial',confirmed=False,feedback='').status_code,422)
        response=self.transition('p1',rid,'publish-partial',confirmed=True,feedback='Interim')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['state'],'published')
        self.assertEqual(self.transition('p1',rid,'publish-partial',confirmed=True,feedback='').status_code,422)
        self.setup_portal();self.activate('p1')
        p=self.portal.get(self.path('p1','evaluation')).json()['published']
        self.assertEqual(p['publication_kind'],'partial')
        self.assertEqual(p['provisional']['score_percent'],55)
        self.assertIsNone(p['score_percent']);self.assertIsNone(p['passed'])
        self.assertEqual(p['feedback'],'Interim')
        self.assertEqual(self.composite.view(sid)['global']['percent'],66.67)
        form=self.engine.manual_form(sid,REPORT)
        self.assertEqual([x['earned_points'] for x in form['draft']],[25,30,None])
        scores=[{'id':c['id'],'points':n,'comment':'','artifact_ids':[]} for c,n in zip(form['configuration']['criteria'],[25,30,0])]
        final=self.engine.save_manual(sid,{'context_token':form['context_token'],'expected_result_id':form['expected_result_id'],'scores':scores},REPORT)
        self.assertEqual(final['result']['score_percent'],55)
        self.assertEqual(final['result']['max_points'],100)
        self.assertEqual(final['result']['criteria'][2]['state'],'assessed')
        self.assertEqual(self.composite.view(sid)['global']['percent'],100)
        self.assertEqual(self.transition('p1',final['id'],'publish-partial',confirmed=True,feedback='').status_code,422)
        self.publish('p1',final)
        p=self.portal.get(self.path('p1','evaluation')).json()
        self.assertEqual(p['published']['publication_kind'],'final')
        self.assertEqual(p['published']['score_percent'],55)
        self.assertEqual(p['history'][1]['publication_kind'],'partial')
        self.assertIsNone(p['history'][1]['score_percent'])
        self.assertEqual(p['history'][1]['provisional'],{'score_percent':55,'earned_points':55,'max_points':100})
        # New version retains the existing backup schema; intermediate results
        # are validated on restore.
        backup=self.post('/archive/export','learning-archive-export',self.selection('p1'))
        self.assertEqual(backup.status_code,200)
        restore=self.client.post(fixture.BASE+'/groups/group1/labs/'+LAB+'/archive/import',
            content=backup.content,headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-archive-import','Content-Type':'application/zip'})
        self.assertEqual(restore.status_code,200,restore.text)
        report=archive.PedagogicalArchiveTests.export(self,contents=('evaluations',))
        self.assertEqual(report.status_code,200)
        with ZipFile(io.BytesIO(report.content)) as z:
            csv=z.read('group-results.csv').decode('utf-8-sig')
            self.assertIn('Score provisoire (%)',csv);self.assertIn('partial',csv)
            self.assertTrue(any('provisoire' in z.read(n).decode() for n in z.namelist() if n.endswith('/history.html')))

    def test_partial_score_uses_full_rubric_and_keeps_pending_visible(self):
        sid=self._three_criteria()
        record=self.grade(eid=REPORT,points=[10,None,None])
        d=self.engine.detail(sid,record['id'])
        self.assertEqual(d['provisional'],{'score_percent':10,'earned_points':10,'max_points':100})
        self.assertEqual(self.transition('p1',record['id'],'publish-partial',confirmed=True,feedback='').status_code,200)
        self.setup_portal();self.activate('p1')
        p=self.portal.get(self.path('p1','evaluation')).json()['published']
        self.assertEqual(p['provisional'],d['provisional'])
        self.assertEqual(p['publication_kind'],'partial')
        self.assertIsNone(p['score_percent']);self.assertIsNone(p['passed'])
        self.assertEqual([c['state'] for c in p['criteria']],['assessed','not_assessed','not_assessed'])
        self.assertEqual([c['earned_points'] for c in p['criteria']],[10,None,None])
        self.assertEqual([c['max_points'] for c in p['criteria']],[30,40,30])
        self.assertEqual(self.composite.view(sid)['global']['percent'],33.33)

    def test_partial_refuses_no_points_stale_and_extraneous_fields(self):
        sid=self._three_criteria()
        empty=self.grade(eid=REPORT,points=[None,None,None])
        self.assertFalse(self.engine.detail(sid,empty['id'])['ready_for_partial_publication'])
        self.assertEqual(self.transition('p1',empty['id'],'publish-partial',confirmed=True,feedback='').status_code,422)
        first=self.grade(eid=REPORT,points=[0,None,None])
        self.assertEqual(self.engine.detail(sid,first['id'])['provisional']['score_percent'],0)
        second=self.grade(eid=REPORT,points=[5,None,None])
        self.assertEqual(self.transition('p1',first['id'],'publish-partial',confirmed=True,feedback='').status_code,422)
        self.assertEqual(self.transition('p2',second['id'],'publish-partial',confirmed=True,feedback='').status_code,422)
        form=self.engine.manual_form(sid,REPORT)
        scores=[{'id':c['id'],'points':None,'comment':'','artifact_ids':[]} for c in form['configuration']['criteria']]
        params={'context_token':form['context_token'],'expected_result_id':form['expected_result_id'],'scores':scores}
        scores[0]['excluded']=True
        with self.assertRaises(ValidationError):self.engine.save_manual(sid,params,REPORT)

    def test_remove_criterion_only_in_assignment_rules(self):
        sid=self._three_criteria()
        first=self.grade(eid=REPORT,points=[25,30,None])
        self.assertEqual(self.transition('p1',first['id'],'publish-partial',confirmed=True,feedback='Interim').status_code,200)
        rule=self.engine.session_rule(sid,REPORT)
        self.engine.configure_session(sid,{'expected_token':rule['token'],'settings':{
            'criteria':rule['configuration']['criteria'][:2],'passing_threshold':70}},REPORT)
        form=self.engine.manual_form(sid,REPORT)
        self.assertEqual(len(form['configuration']['criteria']),2)
        self.assertIsNone(form['draft'])
        self.assertEqual(self.composite.view(sid)['global']['percent'],0)
        final=self.grade(eid=REPORT,points=[25,30])
        self.assertEqual(final['result']['score_percent'],78.57)
        self.assertEqual(final['result']['max_points'],70)
        self.assertEqual(self.composite.view(sid)['global']['percent'],100)
        self.publish('p1',final)
        history=self.engine.participant({'session_id':sid})['history']
        self.assertEqual(history[0]['publication_kind'],'final')
        self.assertEqual(history[1]['publication_kind'],'partial')
        self.assertEqual(len(history[1]['criteria']),3)
        self.assertEqual(history[1]['provisional'],{'score_percent':55,'earned_points':55,'max_points':100})

    def test_archive_includes_readable_progress(self):
        sid=self.prepare()
        r=archive.PedagogicalArchiveTests.export(self,contents=('evaluations',))
        self.assertEqual(r.status_code,200,r.text[:200] if r.status_code!=200 else '')
        with ZipFile(io.BytesIO(r.content)) as z:
            names=z.namelist()
            progress=json.loads(z.read(next(n for n in names if n.endswith('/progress.json'))))
            self.assertEqual(progress['global']['percent'],37.5)
            self.assertIn('Progression globale',z.read('index.html').decode())
            self.assertTrue(any('Progression du parcours' in z.read(n).decode() for n in names if n.startswith('participants/') and n.endswith('/index.html')))
