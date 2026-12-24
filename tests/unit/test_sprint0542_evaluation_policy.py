"""Workflow policy is versioned configuration, not authorization or a scoring change."""
import copy
import io
import json
import unittest
from zipfile import ZipFile

import yaml

from ghde_labs.learning.evaluation.policy import DEFAULT, PolicyCatalog, check_policy
from ghde_labs.learning.evaluation.engine import EvaluationEngine
from ghde_labs.application.evaluation_policy import EvaluationPolicyService
from ghde_labs.validation import ValidationError
import test_sprint0522_learning_dashboard as fixture
import test_sprint05345_participant_progress as portal_fixture

LAB=fixture.LAB
EID='appsec-evaluation'
REPORT='appsec-report'
BASE='/api/v1/evaluation'
AUTO={'mode':'automatic','partial_publication':'automatic','final_validation':'automatic',
      'final_publication':'participant_confirmation'}

class EvaluationPolicyTests(unittest.TestCase):
    setUp=fixture.LearningDashboardTests.setUp
    selection=fixture.LearningDashboardTests.selection
    post=fixture.LearningDashboardTests.post
    setup_portal=portal_fixture.ParticipantProgressTests.setup_portal
    activate=portal_fixture.ParticipantProgressTests.activate
    path=portal_fixture.ParticipantProgressTests.path

    def url(self,person='p1',eid=EID):
        return BASE+'/sessions/'+self.s[person]+'/policies/'+eid
    def view(self,person='p1',eid=EID):
        r=self.client.get(self.url(person,eid));self.assertEqual(r.status_code,200,r.text);return r.json()
    def save(self,previous,policy,person='p1',eid=EID,origin=fixture.ORIGIN):
        return self.client.post(self.url(person,eid),json={'expected_token':previous['expected_token'],'policy':policy},
               headers={'Origin':origin,'X-GHDE-Action':'evaluation-policy-configure'})
    def test_default_and_independent_revision(self):
        r=self.view()
        self.assertEqual(r['configured_policy'],DEFAULT)
        self.assertEqual(r['active_workflow'],DEFAULT)
        self.assertTrue(r['supports_automatic'])
        self.assertFalse(r['self_service_enabled'])
        engine=EvaluationEngine(self.learning);sid=self.s['p1']
        before=(engine.session_rule(sid,EID),engine.session_selection(sid),engine.history(sid))
        out=self.save(r,AUTO);self.assertEqual(out.status_code,200,out.text)
        saved=out.json();self.assertEqual(saved['revision'],1)
        self.assertEqual(saved['configured_policy'],AUTO)
        self.assertEqual(saved['active_workflow'],DEFAULT)
        self.assertFalse(saved['self_service_enabled'])
        self.assertEqual(before,(engine.session_rule(sid,EID),engine.session_selection(sid),engine.history(sid)))
        self.assertEqual(self.view('p2')['configured_policy'],DEFAULT)
        self.assertEqual(self.view('other')['configured_policy'],DEFAULT)
        self.assertEqual(self.save(r,DEFAULT).status_code,409)
        reset=self.save(saved,None);self.assertEqual(reset.status_code,200,reset.text)
        self.assertEqual(reset.json()['configured_policy'],DEFAULT)
        self.assertEqual(reset.json()['revision'],2)
        history=self.client.get(self.url()+'/history').json()
        self.assertEqual([x['revision'] for x in history['revisions']],[2,1])
        self.assertEqual(history['revisions'][1]['policy'],AUTO)

    def test_manual_rubric_and_invalid_combinations(self):
        engine=EvaluationEngine(self.learning);sid=self.s['p1']
        s=engine.session_selection(sid)
        engine.configure_selection(sid,{'expected_token':s['token'],'evaluation_ids':[EID,REPORT]})
        report=self.view('p1',REPORT)
        self.assertTrue(report['editable'])
        self.assertFalse(report['supports_automatic'])
        self.assertEqual(self.save(report,AUTO,eid=REPORT).status_code,422)
        self.assertEqual(self.save(report,DEFAULT,eid=REPORT).status_code,200)
        current=self.view()
        invalid=[{**AUTO,'final_validation':'trainer'},{**AUTO,'mode':'manual'},
                 {**DEFAULT,'final_publication':'automatic'},{**DEFAULT,'command':'no'},
                 {**DEFAULT,'mode':['automatic']},{}]
        for p in invalid:
            self.assertEqual(self.save(current,p).status_code,422,p)
        self.assertEqual(self.view()['revision'],0)

    def test_scope_csrf_and_unassigned(self):
        p=self.view()
        self.assertEqual(self.save(p,AUTO,origin='http://example.invalid').status_code,403)
        report=self.view('p1',REPORT)
        self.assertFalse(report['assigned']);self.assertFalse(report['editable'])
        self.assertEqual(self.save(report,DEFAULT,eid=REPORT).status_code,422)
        self.assertEqual(self.client.get(self.url('p1','unknown')).status_code,422)
        self.assertEqual(self.save(p,AUTO,person='p2').status_code,409)
        self.setup_portal();self.activate('p1')
        r=self.portal.post(self.path('p1','evaluation/policies/'+EID),json={'policy':AUTO})
        self.assertIn(r.status_code,(404,405))
        self.assertEqual(self.view()['revision'],0)

    def test_catalogue_change_and_absence(self):
        r=self.view()
        self.assertEqual(self.save(r,AUTO).status_code,200)
        path=self.root/'labs'/LAB/'evaluation-policy.yaml'
        data=yaml.safe_load(path.read_text(encoding='utf-8'))
        data['policy_version']='2.0'
        data['policies'][EID]={**AUTO,'final_publication':'trainer'}
        path.write_text(yaml.safe_dump(data),encoding='utf-8')
        changed=self.view()
        self.assertEqual(changed['status'],'catalogue_changed')
        self.assertEqual(changed['configured_policy'],AUTO)
        self.assertEqual(self.view('p2')['configured_policy'],data['policies'][EID])
        self.assertEqual(self.save(changed,None).json()['configured_policy'],data['policies'][EID])
        path.unlink()
        self.assertEqual(self.view('p2')['source'],'builtin')
        self.assertEqual(self.view('p2')['configured_policy'],DEFAULT)

    def test_manifest_validation(self):
        path=self.root/'labs'/LAB/'evaluation-policy.yaml'
        original=path.read_text(encoding='utf-8')
        for change in ('unknown','version','manual','alias'):
            data=yaml.safe_load(original)
            if change=='unknown':data['policies']['unregistered']=DEFAULT
            elif change=='version':data['lab_version']='wrong'
            elif change=='manual':data['policies'][REPORT]=AUTO
            if change=='alias':path.write_text(original+'\nextra: &alias [*alias]\n',encoding='utf-8')
            else:path.write_text(yaml.safe_dump(data),encoding='utf-8')
            self.assertEqual(self.client.get(self.url()).status_code,422,change)
        path.write_text(original,encoding='utf-8')
        self.assertEqual(self.view()['configured_policy'],DEFAULT)

    def test_archive_policy_is_separate_from_grades_and_malformed_safe(self):
        before=self.view()
        self.assertEqual(self.save(before,AUTO).status_code,200)
        def export():
            r=self.post('/archive/pedagogical/export','learning-pedagogical-archive-export',
                        {**self.selection('p1'),'contents':['evaluations']})
            self.assertEqual(r.status_code,200,r.text)
            return ZipFile(io.BytesIO(r.content))
        with export() as z:
            p='participants/p1/evaluations/'
            doc=json.loads(z.read(p+'workflow-policies.json'))
            self.assertEqual(doc['revisions'][0]['policy'],AUTO)
            self.assertEqual(doc['policies'][0]['active_workflow'],DEFAULT)
            self.assertEqual(json.loads(z.read(p+'history.json'))['evaluations'],[])
            self.assertIn('workflow-policies.json',z.read(p+'history.html').decode())
        (self.root/'labs'/LAB/'evaluation-policy.yaml').write_text('invalid: true',encoding='utf-8')
        with export() as z:
            doc=json.loads(z.read('participants/p1/evaluations/workflow-policies.json'))
            self.assertTrue(all(x['status']=='unavailable' for x in doc['policies']))
            self.assertEqual(doc['revisions'][0]['policy'],AUTO)

    def test_active_publication_and_context_unchanged(self):
        engine=EvaluationEngine(self.learning)
        sid=self.s['p1'];old=engine.session_selection(sid)
        engine.configure_selection(sid,{'expected_token':old['token'],'evaluation_ids':[EID,REPORT]})
        form=engine.manual_form(sid,REPORT)
        scores=[{'id':c['id'],'points':c['max_points'],'comment':'Reviewed','artifact_ids':[]}
                for c in form['configuration']['criteria']]
        record=engine.save_manual(sid,{'context_token':form['context_token'],'expected_result_id':form['expected_result_id'],'scores':scores},REPORT)
        engine.transition(sid,record['id'],'validated',{'feedback':'Approved'})
        engine.transition(sid,record['id'],'published',{'confirmed':True})
        before=engine.detail(sid,record['id'])
        self.assertEqual(before['result']['score_percent'],100)
        self.assertEqual(self.save(self.view(),AUTO).status_code,200)
        self.assertEqual(engine.detail(sid,record['id']),before)
        self.assertEqual(engine.participant({'session_id':sid})['published_evaluations'][0]['score_percent'],100)

    def test_autonomous_session_policy_lock_and_withdrawal(self):
        from ghde_labs.learning.appsec import default_profile
        from ghde_labs.models import SessionState
        sid=self.s['p3']
        profile=default_profile();profile['juice-shop']={'mode':'selected','keys':['first','second']}
        g=self.client.get('/api/v1/groups/group1').json()
        target=next(p['sessions'][0] for p in g['participants'] if p['id']=='p3')
        r=self.client.post('/api/v1/groups/group1/learning-configurations',
                           json={'lab_id':LAB,'targets':[{'session_id':sid,'revision':target['learning']['revision']}],
                           'learning':{'mode':'autonomous','configuration':profile,'account':{'webgoat_user':'p3'}}},
                           headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-configure'})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.save(self.view('p3'),AUTO,person='p3').status_code,200)
        self.learning.sessions.update_session(sid,SessionState.RUNNING,{})
        locked=self.view('p3');self.assertFalse(locked['editable'])
        self.assertEqual(self.save(locked,None,person='p3').status_code,422)
        # Withdrawal is tested through the existing service; no policy write bypass.
        self.learning.sessions.update_session(sid,SessionState.DESTROYED,{})
        r=self.client.post('/api/v1/groups/group1/assignments/'+sid+'/withdraw',
                           json={'confirm_session_id':sid},headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'lab-withdraw'})
        self.assertEqual(r.status_code,200,r.text)
        self.assertFalse(self.view('p3')['editable'])
