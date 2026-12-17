"""Assignment configuration, execution policy, batch writes and safe lab withdrawal."""
import unittest
from ghde_labs.learning.appsec import LAB, default_profile, AppsecStore
from ghde_labs.models import SessionState
from ghde_labs.validation import ValidationError
from ghde_labs.session_manager import SessionManager
from ghde_labs.validation import CatalogManager
from ghde_labs.wiring import build_participant_access
from ghde_labs.application.participant_access import AccessDenied, AccessNotFound
import test_sprint0522_learning_dashboard as fixture

BASE='/api/v1/groups/group1'
CAT='/api/v1/labs/'+LAB+'/learning-options'
ASSIGNED='APPSEC-JUICE-ASSIGNED'


def config(key='privacyPolicyChallenge'):
    return {'juice-shop':{'mode':'selected','keys':[key]},'webgoat':{'mode':'none','keys':[]}}


def choice(mode='instructor_led', configuration=None):
    return {'mode':mode,'configuration':configuration if configuration is not None else config()}


class LearningAssignmentsTests(unittest.TestCase):
    setUp=fixture.LearningDashboardTests.setUp
    finish=fixture.LearningDashboardTests.finish
    selection=fixture.LearningDashboardTests.selection
    collect=fixture.LearningDashboardTests.collect
    post=fixture.LearningDashboardTests.post

    def write(self,path,action,data,origin=fixture.ORIGIN):
        return self.client.post(path,json=data,headers={'Origin':origin,'X-GHDE-Action':action})

    def people(self):
        return {p['id']:p for p in self.client.get(BASE).json()['participants']}

    def current(self,pid):
        return self.people()[pid]['sessions'][0]['learning']

    def modify(self,pids,value,versions=None):
        targets=[{'session_id':self.s[p],'revision':(versions[p] if versions else self.current(p)['revision'])} for p in pids]
        return self.write(BASE+'/learning-configurations','learning-configure',{'lab_id':LAB,'targets':targets,'learning':value})

    def history(self,pid):
        return self.client.get(BASE+'/assignments/'+self.s[pid]+'/history').json()['revisions']

    def test_read_only_default_options_no_profile_manager(self):
        r=self.client.get(CAT)
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['defaults'],default_profile())
        self.assertTrue(r.json()['supported'])
        self.assertFalse(self.client.get('/api/v1/labs/GHDE-OT-001/learning-options').json()['supported'])
        self.assertEqual(self.client.get('/api/v1/labs/'+LAB+'/learning-profiles').status_code,404)
        self.assertEqual(self.write(CAT,'learning-profile-create',{'name':'bad'}).status_code,405)

    def test_hot_update_pin_old_results_and_revision_conflict(self):
        self.assertEqual(self.modify(['p1'],choice()).status_code,200)
        current=self.current('p1')
        self.assertEqual(current['revision'],1)
        self.assertEqual(self.learning.sessions.get_session(self.s['p1']).state,SessionState.RUNNING)
        attempt=self.learning.start_attempt(self.s['p1'],ASSIGNED)
        self.assertEqual(attempt['exercise_definition']['assignment_context'],{'revision':1,'mode':'instructor_led'})
        self.assertEqual(attempt['exercise_definition']['assignment_selection'],config()['juice-shop'])
        self.assertEqual(self.modify(['p1'],choice(configuration=config('scoreBoardChallenge'))).status_code,200)
        self.assertEqual(self.current('p1')['revision'],2)
        self.assertEqual(self.history('p1')[-1]['reason'],'legacy_baseline')
        self.assertEqual(self.learning.detail(attempt['id'])['exercise_definition']['assignment_selection'],config()['juice-shop'])
        self.assertEqual(self.modify(['p1'],choice(),{'p1':1}).status_code,409)
        self.assertEqual(self.modify(['p1'],choice(configuration=config('scoreBoardChallenge'))).status_code,200)
        self.assertEqual(self.current('p1')['revision'],2) # idempotent

    def test_autonomous_editable_before_provision_then_locked(self):
        self.assertEqual(self.modify(['p1'],choice('autonomous')).status_code,409)
        self.assertEqual(self.modify(['p3'],choice('autonomous')).status_code,200)
        self.assertEqual(self.current('p3')['mode'],'autonomous')
        self.assertTrue(self.current('p3')['editable'])
        self.assertFalse(self.current('p3')['locked'])
        self.assertEqual(self.modify(['p3'],choice('autonomous',configuration=config('scoreBoardChallenge'))).status_code,200)
        self.learning.sessions.update_session(self.s['p3'],SessionState.PROVISIONING,{})
        self.assertTrue(self.current('p3')['locked'])
        self.assertFalse(self.current('p3')['editable'])
        self.assertEqual(self.modify(['p3'],choice()).status_code,409)
        self.assertEqual(self.write(BASE+'/participants/p3/appsec','appsec-session',{'profile':config('other'),'webgoat_user':'p3'}).status_code,409)
        self.learning.sessions.update_session(self.s['p3'],SessionState.ERROR,{})
        self.assertEqual(self.modify(['p3'],choice('autonomous')).status_code,409)
        self.assertEqual(self.current('p3')['configuration'],config('scoreBoardChallenge'))

    def test_autonomous_explicit_objectives_required(self):
        self.assertEqual(self.modify(['p3'],choice('autonomous',default_profile())).status_code,422)
        empty={'juice-shop':{'mode':'none','keys':[]},'webgoat':{'mode':'none','keys':[]}}
        self.assertEqual(self.modify(['p3'],choice('autonomous',empty)).status_code,422)
        self.assertEqual(self.current('p3')['revision'],0)

    def test_batch_is_atomic_when_one_target_is_locked(self):
        self.assertEqual(self.modify(['p3'],choice('autonomous')).status_code,200)
        self.learning.sessions.update_session(self.s['p3'],SessionState.RUNNING,{})
        self.assertEqual(self.modify(['p1','p3'],choice()).status_code,409)
        self.assertEqual(self.current('p1')['revision'],0)
        self.assertEqual(self.modify(['p1','p2'],choice()).status_code,200)
        self.assertEqual(self.current('p1')['revision'],1)
        self.assertEqual(self.current('p2')['revision'],1)
        result=self.write(BASE+'/learning-configurations','learning-configure',{'lab_id':LAB,'targets':[{'session_id':self.s['other'],'revision':0}],'learning':choice()})
        self.assertEqual(result.status_code,404)
        data={'lab_id':LAB,'targets':[{'session_id':self.s['p1'],'revision':1}],'learning':choice()}
        self.assertEqual(self.write(BASE+'/learning-configurations','learning-configure',data,origin='http://bad.test').status_code,403)

    def test_batch_assign_and_individual(self):
        for pid in ('p4','p5','p6'):
            self.assertEqual(self.write(BASE+'/participants','participant-add',{'id':pid,'display_name':pid,'labs':[]}).status_code,201)
        r=self.write(BASE+'/learning-assignments','learning-assign',{'lab_id':LAB,'participant_ids':['p4','p5'],'learning':choice('autonomous')})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.current('p4')['account']['webgoat_user'],'p4')
        self.assertEqual(self.current('p5')['mode'],'autonomous')
        r=self.write(BASE+'/participants/p6/labs','participant-assign',{'labs':[LAB,'GHDE-OT-001'],'learning':{LAB:{**choice(),'account':{'webgoat_user':'other-account'}}}})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.current('p6')['account']['webgoat_user'],'other-account')
        self.assertEqual(self.people()['p6']['sessions'][0]['state'],'NEW')
        self.assertEqual(len(self.people()['p6']['sessions']),2)
        r=self.write(BASE+'/learning-assignments','learning-assign',{'lab_id':LAB,'participant_ids':['p4','p6'],'learning':choice()})
        self.assertEqual(r.status_code,409)
        # Cannot smuggle configuration for an unrelated lab.
        r=self.write(BASE+'/participants/p6/labs','participant-assign',{'labs':['GHDE-OT-001'],'learning':{LAB:choice()}})
        self.assertEqual(r.status_code,422)

    def test_catalogue_defaults_not_old_group_preset_and_no_named_tables(self):
        self.assertEqual(self.write(BASE+'/appsec/preset','appsec-preset',{'profile':config()}).status_code,200)
        self.assertEqual(self.current('p1')['configuration'],default_profile())
        self.assertEqual(self.write(BASE+'/participants','participant-add',{'id':'p4','display_name':'P4','labs':[LAB]}).status_code,201)
        self.assertEqual(self.current('p4')['configuration'],default_profile())
        with self.learning.sessions.connect() as db:
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertNotIn('teaching_profiles',tables)
        self.assertNotIn('teaching_profile_versions',tables)
        self.assertIn('teaching_assignment_revisions',tables)

    def test_preserve_legacy_individual_settings_on_first_edit(self):
        sid=self.s['p1']
        with self.learning.sessions.connect() as db,db:
            db.execute('BEGIN IMMEDIATE')
            AppsecStore.save_session(db,sid,config('oldObjective'),'old-account')
        before=self.current('p1')
        self.assertEqual(before['configuration'],config('oldObjective'))
        self.assertEqual(before['account']['webgoat_user'],'old-account')
        self.assertEqual(before['revision'],0)
        self.assertEqual(self.modify(['p1'],choice()).status_code,200)
        self.assertEqual(self.current('p1')['account']['webgoat_user'],'old-account')
        self.assertEqual(self.history('p1')[-1]['configuration'],config('oldObjective'))

    def test_withdraw_provisioned_requires_destroy(self):
        sid=self.s['p1']
        self.assertEqual(self.write(BASE+'/assignments/'+sid+'/withdraw','lab-withdraw',{'confirm_session_id':sid}).status_code,409)
        self.assertEqual(len(self.people()['p1']['sessions']),1)

    def test_withdrawal_preserves_artifacts_invitation_revoked_and_no_lifecycle(self):
        self.collect('p1')
        sid=self.s['p1']; repo=self.learning.sessions
        repo.update_session(sid,SessionState.DESTROYED,{})
        access=build_participant_access(self.root)
        link=access.issue(sid,1)['invitation_url']
        token=link.split('#')[-1]
        browser,_,_=access.activate_scoped(token,sid)
        uri=BASE+'/assignments/'+sid
        self.assertEqual(self.write(uri+'/withdraw','lab-withdraw',{'confirm_session_id':sid}).status_code,200)
        self.assertEqual(self.people()['p1']['sessions'],[])
        self.assertEqual(self.people()['p1']['withdrawn_labs'][0]['id'],sid)
        artifacts=self.learning.repository.session_artifacts(sid)
        self.assertEqual(len(artifacts),1)
        self.assertEqual(self.client.get(f'/api/v1/learning/sessions/{sid}/artifacts/{artifacts[0]["id"]}/download').status_code,200)
        with self.assertRaises(AccessDenied):access.portal(browser,sid)
        with self.assertRaises(AccessNotFound):access.issue(sid,1)
        with self.assertRaisesRegex(ValidationError,'withdrawn'):
            SessionManager(repo,CatalogManager(self.root).list()).execute('provision',sid)
        with self.assertRaisesRegex(ValidationError,'withdrawn'):
            self.learning.start_attempt(sid,ASSIGNED)
        self.assertEqual(self.write(uri+'/restore','lab-restore',{'confirm_session_id':sid}).status_code,200)
        self.assertEqual(self.people()['p1']['sessions'][0]['id'],sid)
        self.assertEqual(self.people()['p1']['sessions'][0]['state'],'DESTROYED')
        self.assertTrue(self.current('p1')['editable'])
        with self.assertRaises(AccessDenied):access.portal(browser,sid)

    def test_new_withdraw_and_cross_group(self):
        sid=self.s['p3'];uri=BASE+'/assignments/'+sid
        self.assertEqual(self.write(uri+'/withdraw','lab-withdraw',{'confirm_session_id':self.s['p1']}).status_code,422)
        self.assertEqual(self.write('/api/v1/groups/group2/assignments/'+sid+'/withdraw','lab-withdraw',{'confirm_session_id':sid}).status_code,404)
        self.assertEqual(self.write(uri+'/withdraw','lab-withdraw',{'confirm_session_id':sid}).status_code,200)
        result=self.write(BASE+'/participants/p3/labs','participant-assign',{'labs':[LAB,'GHDE-OT-001']})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()['restored'],1)
        self.assertEqual(result.json()['created'],1)
        self.assertIn(sid,[s['id'] for s in self.people()['p3']['sessions']])
        self.assertEqual(self.modify(['p1'],choice()).status_code,200)

    def test_withdraw_an_ot_lab(self):
        r=self.write(BASE+'/participants/p3/labs','participant-assign',{'labs':['GHDE-OT-001']})
        self.assertEqual(r.status_code,200,r.text)
        sid=next(s['id'] for s in self.people()['p3']['sessions'] if s['lab_id']=='GHDE-OT-001')
        self.assertEqual(self.write(BASE+'/assignments/'+sid+'/withdraw','lab-withdraw',{'confirm_session_id':sid}).status_code,200)
        self.assertEqual(len(self.people()['p3']['sessions']),1)
        self.assertEqual(self.people()['p3']['withdrawn_labs'][0]['lab_id'],'GHDE-OT-001')

    def test_interface_assets(self):
        self.assertNotIn('learning-profiles',self.client.get('/labs').text)
        self.assertNotIn('profile-create',self.client.get('/labs/'+LAB).text)
        page=self.client.get('/groups').text
        self.assertIn('bulk-targets',page)
        self.assertIn('assignment-defaults',page)
        self.assertNotIn('Configure group defaults',page)
        self.assertNotIn('assignment-profile',page)
        for file in ('groups.js','appsec_objectives.js'):
            self.assertEqual(self.client.get('/static/js/'+file).status_code,200)
