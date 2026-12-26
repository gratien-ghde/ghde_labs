"""Independent evaluator instances, assignment changes, grading and publication."""
import json
import unittest
from unittest.mock import patch
from ghde_labs.learning.evaluation.engine import EvaluationEngine
from ghde_labs.models import SessionState
from ghde_labs.validation import ValidationError
import test_sprint05352_evaluation as automatic
BASE=automatic.BASE
LAB=automatic.LAB
import test_sprint0522_learning_dashboard as fixture

JUICE='appsec-evaluation'
REPORT='appsec-report'


class MultiEvaluationTests(unittest.TestCase):
    setUp=fixture.LearningDashboardTests.setUp
    finish=fixture.LearningDashboardTests.finish
    selection=fixture.LearningDashboardTests.selection
    configure=automatic.EvaluationTests.configure
    setup_portal=automatic.EvaluationTests.setup_portal
    activate=automatic.EvaluationTests.activate
    path=automatic.EvaluationTests.path
    post_eval=automatic.EvaluationTests.post_eval
    scope=automatic.EvaluationTests.scope
    run_eval=automatic.EvaluationTests.run_eval
    capture=automatic.EvaluationTests.capture
    result=automatic.EvaluationTests.result
    transition=automatic.EvaluationTests.transition
    group_post=automatic.EvaluationTests.group_post
    set_profile=automatic.EvaluationTests.set_profile

    @property
    def engine(self):return EvaluationEngine(self.learning,lambda:self.collection)

    def choose(self,p,*ids):
        sid=self.s[p];before=self.engine.session_selection(sid)
        return self.engine.configure_selection(sid,{'expected_token':before['token'],'evaluation_ids':list(ids)})

    def grade(self,p='p1',eid=REPORT,points=None):
        sid=self.s[p];form=self.engine.manual_form(sid,eid)
        scores=[{'id':c['id'],'points':c['max_points'] if points is None else points[i],
                 'comment':'Manual feedback','artifact_ids':[]} for i,c in enumerate(form['configuration']['criteria'])]
        return self.engine.save_manual(sid,{'context_token':form['context_token'],'expected_result_id':form['expected_result_id'],'scores':scores},eid)

    def publish(self,p,rec):
        for action,data in [('validate',{'feedback':'OK'}),('publish',{'confirmed':True})]:
            r=self.transition(p,rec['id'],action,**data);self.assertEqual(r.status_code,200,r.text)

    def test_v1_to_v2_keeps_existing_result_valid(self):
        import yaml
        path=self.root/'labs'/LAB/'evaluation.yaml'
        v2=path.read_text(encoding='utf-8')
        document=yaml.safe_load(v2)
        old={'schema_version':1,'lab_id':document['lab_id'],'lab_version':document['lab_version'],
             'evaluation':document['evaluations'][0]}
        path.write_text(yaml.safe_dump(old),encoding='utf-8')
        self.configure('p1','first','second')
        self.run_eval('p1');record=self.result('p1')
        path.write_text(v2,encoding='utf-8')
        self.assertTrue(self.engine.detail(self.s['p1'],record['id'])['ready_for_transition'])
        self.publish('p1',record)

    def test_multiple_independent_scores_preserve_old_context(self):
        self.configure('p1','first','second')
        self.run_eval('p1');old=self.result('p1')
        before=self.engine.session_rule(self.s['p1'],JUICE)['context_token']
        self.choose('p1',JUICE,REPORT)
        self.assertEqual(self.engine.session_rule(self.s['p1'],JUICE)['context_token'],before)
        self.assertTrue(self.engine.detail(self.s['p1'],old['id'])['ready_for_transition'])
        manual=self.grade(points=[25,25,20,10])
        self.assertEqual(manual['result']['score_percent'],80)
        self.assertEqual((manual['evaluation_id'],manual['number']),(REPORT,1))
        self.assertTrue(self.engine.detail(self.s['p1'],old['id'])['ready_for_transition'])
        self.publish('p1',old);self.publish('p1',manual)
        self.setup_portal();self.activate('p1');self.activate('p2')
        p=self.portal.get(self.path('p1','evaluation')).json()
        self.assertEqual({r['evaluation_id']:r['score_percent'] for r in p['published_evaluations']},{JUICE:33.33,REPORT:80})
        self.assertEqual(len(p['history']),2)
        self.assertNotIn('artifact_ids',json.dumps(p))
        self.assertEqual(self.portal.get(self.path('p2','evaluation')).json()['published_evaluations'],[])
        views=self.engine.scope('group1',LAB)['evaluations']
        self.assertEqual({v['evaluation_id']:v['participants'][0]['published']['score_percent'] for v in views if v['evaluation_id'] in (JUICE,REPORT)},{JUICE:33.33,REPORT:80})
        preview=next(v for v in views if v['evaluation_id']=='appsec-coding')
        self.assertFalse(preview['participants'][0]['enabled'])
        self.assertIsNone(preview['participants'][0]['published'])

    def test_disable_and_reenable_block_stale_drafts(self):
        sid=self.s['p1']
        with self.assertRaises(ValidationError):self.grade()
        self.choose('p1',JUICE,REPORT)
        first=self.grade();self.publish('p1',first)
        second=self.grade()
        form=self.engine.manual_form(sid,REPORT)
        self.choose('p1',JUICE)
        self.assertFalse(self.engine.detail(sid,second['id'])['ready_for_transition'])
        with self.assertRaises(ValidationError):self.engine.transition(sid,second['id'],'validated',{'feedback':''})
        with self.assertRaises(ValidationError):self.grade()
        self.assertFalse(self.engine.participant({'session_id':sid})['published_evaluations'][0]['assigned'])
        self.choose('p1',JUICE,REPORT)
        with self.assertRaises(ValidationError):self.engine.save_manual(sid,{'context_token':form['context_token'],'expected_result_id':form['expected_result_id'],'scores':[]},REPORT)
        self.assertFalse(self.engine.detail(sid,second['id'])['ready_for_transition'])
        self.assertTrue(self.engine.participant({'session_id':sid})['published_evaluations'][0]['assigned'])
        self.assertEqual(self.grade()['number'],3)

    def test_selection_api_validation_and_isolation(self):
        sid=self.s['p1'];path='/sessions/'+sid+'/selection'
        current=self.client.get(BASE+path).json()
        self.assertEqual([x['id'] for x in current['evaluators'] if x['enabled']],[JUICE])
        def save(ids,token=current['token'],origin=fixture.ORIGIN):
            return self.post_eval(path,'selection',{'expected_token':token,'evaluation_ids':ids},origin=origin)
        self.assertEqual(save([REPORT],origin='http://attacker.test').status_code,403)
        self.assertEqual(save(['OT-MANUAL-RUBRIC']).status_code,422)
        self.assertEqual(save([REPORT,REPORT]).status_code,422)
        self.assertEqual(save([]).status_code,200)
        self.assertEqual(save([JUICE]).status_code,422)
        self.assertEqual(self.engine.session_selection(self.s['p2'])['evaluators'][0]['enabled'],True)
        rows=self.engine.scope('group1',LAB)['participants'];p1=next(r for r in rows if r['session_id']==sid)
        self.assertEqual(self.post_eval('/evaluate','run',{'group_id':'group1','lab_id':LAB,'evaluation_id':JUICE,
            'targets':[{'session_id':sid,'context_token':p1['context_token']}]}).status_code,422)
        self.assertEqual(self.client.get(BASE+'/labs/'+LAB+'/instances').status_code,200)

    def test_multiple_manual_instances_and_independent_overrides(self):
        path=self.root/'labs'/LAB/'evaluation.yaml'
        import yaml
        doc=yaml.safe_load(path.read_text(encoding='utf-8'))
        extra=dict(doc['evaluations'][1]);extra.update(id='another-report',title='Another report')
        doc['evaluations'].append(extra);path.write_text(yaml.safe_dump(doc),encoding='utf-8')
        self.choose('p1',REPORT,'another-report')
        sid=self.s['p1']
        rules=self.engine.session_rule(sid,REPORT)
        self.engine.configure_session(sid,{'expected_token':rules['token'],'settings':{
            'criteria':[{'id':'one','title':'One','max_points':10}],'passing_threshold':None}},REPORT)
        self.assertEqual(len(self.engine.manual_form(sid,REPORT)['configuration']['criteria']),1)
        self.assertEqual(len(self.engine.manual_form(sid,'another-report')['configuration']['criteria']),4)
        one=self.grade(eid=REPORT,points=[5]);two=self.grade(eid='another-report')
        self.assertEqual((one['number'],one['result']['score_percent']), (1,50))
        self.assertEqual((two['number'],two['result']['score_percent']), (1,100))
        self.publish('p1',one);self.publish('p1',two)
        self.assertEqual(len(self.engine.participant({'session_id':sid})['published_evaluations']),2)
        # Archive contains both independent results and is reimportable.
        request={'group_id':'group1','lab_id':LAB,'session_ids':[sid]};base='/api/v1/learning'
        archive=self.client.post(base+'/archive/export',json=request,headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-archive-export'})
        self.assertEqual(archive.status_code,200,archive.text[:200] if archive.status_code!=200 else '')
        restored=self.client.post(base+'/groups/group1/labs/'+LAB+'/archive/import',content=archive.content,
          headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-archive-import','Content-Type':'application/zip'})
        self.assertEqual(restored.status_code,200,restored.text)

    def test_manual_title_is_customizable_and_history_keeps_original(self):
        sid=self.s['p1'];self.choose('p1',JUICE,REPORT)
        baseline=self.engine.lab(LAB,REPORT)
        self.assertEqual(baseline['configuration']['title'],'Manual evaluation')
        old=self.grade();self.publish('p1',old)
        automatic_before=self.engine.session_rule(sid,JUICE)['context_token']
        def settings(rule,title):
            return {'title':title,'criteria':rule['configuration']['criteria'],
                    'passing_threshold':rule['configuration']['passing_threshold']}
        # A legacy, explicit participant rule lacking a title stays independent
        # of lab overrides, including for autonomous assignments.
        legacy_sid=self.s['p3'];legacy=self.engine.session_rule(legacy_sid,REPORT)
        self.engine.configure_session(legacy_sid,{'expected_token':legacy['token'],
            'settings':{'criteria':legacy['configuration']['criteria'],'passing_threshold':70}},REPORT)
        legacy_before=self.engine.session_rule(legacy_sid,REPORT)['context_token']
        new_lab=self.engine.configure_lab(LAB,{'expected_token':baseline['token'],
            'settings':settings(baseline,'Exercise assessment')},REPORT)
        self.assertEqual(new_lab['configuration']['title'],'Exercise assessment')
        self.assertEqual(self.engine.session_rule(legacy_sid,REPORT)['context_token'],legacy_before)
        rule=self.engine.session_rule(sid,REPORT)
        selection=self.engine.session_selection(sid)
        self.engine.configure_session(sid,{'expected_token':rule['token'],
            'settings':settings(rule,'  Oral discussion  ')},REPORT)
        self.assertEqual(self.engine.manual_form(sid,REPORT)['configuration']['title'],'Oral discussion')
        self.assertEqual(self.engine.session_rule(self.s['p2'],REPORT)['configuration']['title'],'Exercise assessment')
        fresh=self.engine.session_selection(sid)
        self.assertEqual(fresh['token'],selection['token'])
        self.assertEqual(next(c for c in fresh['evaluators'] if c['id']==REPORT)['title'],'Oral discussion')
        self.assertEqual(self.engine.session_rule(sid,JUICE)['context_token'],automatic_before)
        rec=self.grade();self.publish('p1',rec)
        published=self.engine.participant({'session_id':sid})['history']
        self.assertEqual({r['title'] for r in published},{'Manual evaluation','Oral discussion'})
        current=self.engine.session_rule(sid,REPORT)
        with self.assertRaises(ValidationError):
            self.engine.configure_session(sid,{'expected_token':current['token'],
                'settings':settings(current,'   ')},REPORT)

    def test_autonomous_selection_is_locked(self):
        # Use the existing assignment service to enter autonomous mode in NEW state.
        sid=self.s['p3']
        from ghde_labs.learning.appsec import default_profile
        profile=default_profile()
        profile['juice-shop']={'mode':'selected','keys':['first','second']}
        group=self.client.get('/api/v1/groups/group1').json()
        target=next(p['sessions'][0] for p in group['participants'] if p['id']=='p3')
        response=self.group_post('group1/learning-configurations','learning-configure',
            {'lab_id':LAB,'targets':[{'session_id':sid,'revision':target['learning']['revision']}],
             'learning':{'mode':'autonomous','configuration':profile,'account':{'webgoat_user':'p3'}}})
        self.assertEqual(response.status_code,200,response.text)
        self.choose('p3',JUICE,REPORT)
        self.learning.sessions.update_session(sid,SessionState.RUNNING,{})
        self.assertFalse(self.engine.session_selection(sid)['editable'])
        with self.assertRaises(ValidationError):self.choose('p3',REPORT)

    def test_explicit_selection_does_not_inherit_new_defaults(self):
        sid=self.s['p1'];self.choose('p1',JUICE)
        path=self.root/'labs'/LAB/'evaluation.yaml'
        import yaml
        doc=yaml.safe_load(path.read_text(encoding='utf-8'))
        extra=dict(doc['evaluations'][1]);extra.update(id='new-rubric',title='New rubric')
        doc['evaluations'].append(extra)
        doc['default_evaluation_ids'].append('new-rubric')
        path.write_text(yaml.safe_dump(doc),encoding='utf-8')
        self.assertFalse(next(x for x in self.engine.session_selection(sid)['evaluators'] if x['id']=='new-rubric')['enabled'])
        self.assertTrue(next(x for x in self.engine.session_selection(self.s['p2'])['evaluators'] if x['id']=='new-rubric')['enabled'])
