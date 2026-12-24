"""Shared trainer workspace over two adapters, without creating grades."""
import io
import json
from zipfile import ZipFile
from ghde_labs.learning.collectors import Capture
from ghde_labs.validation import ValidationError
import unittest
from unittest.mock import patch

import test_sprint0522_learning_dashboard as fixture
import test_sprint05352_evaluation as automatic
import test_sprint05355_multi_evaluation as multi
from ghde_labs.learning.evaluation.engine import EvaluationEngine
from ghde_labs.models import SessionState
from ghde_labs.learning.appsec import AppsecStore, default_profile

BASE=automatic.BASE
JUICE=multi.JUICE
REPORT=multi.REPORT


class EvaluatorWorkspaceTests(unittest.TestCase):
    setUp=fixture.LearningDashboardTests.setUp
    configure=automatic.EvaluationTests.configure
    group_post=automatic.EvaluationTests.group_post
    set_profile=automatic.EvaluationTests.set_profile
    capture=automatic.EvaluationTests.capture
    choose=multi.MultiEvaluationTests.choose
    engine=multi.MultiEvaluationTests.engine
    grade=multi.MultiEvaluationTests.grade
    publish=multi.MultiEvaluationTests.publish
    transition=automatic.EvaluationTests.transition
    post_eval=automatic.EvaluationTests.post_eval
    run_eval=automatic.EvaluationTests.run_eval
    scope=automatic.EvaluationTests.scope
    finish=fixture.LearningDashboardTests.finish
    setup_portal=automatic.EvaluationTests.setup_portal
    path=automatic.EvaluationTests.path
    activate=automatic.EvaluationTests.activate

    def url(self,p,eid):
        return BASE+'/sessions/'+self.s[p]+'/workspace/'+eid

    def view(self,p,eid):
        r=self.client.get(self.url(p,eid))
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def collect(self,p,eid,token=None,origin=fixture.ORIGIN):
        return self.client.post(self.url(p,eid)+'/data',
            json={'collection_token':token or self.view(p,eid)['actions']['collection_token']},
            headers={'Origin':origin,'X-GHDE-Action':'evaluation-collect-data'})

    def observation(self,p,eid):
        response=self.client.get(self.url(p,eid)+'/observation')
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def test_latest_observation_no_result_and_read_only(self):
        self.choose('p1',JUICE,REPORT)
        with patch.object(self.runtime,'capture') as mock:
            for eid in (JUICE,REPORT):
                self.assertTrue(self.view('p1',eid)['actions']['can_observe'])
                value=self.observation('p1',eid)
                self.assertEqual(value['evaluation_id'],eid)
                self.assertEqual(value['observation']['status'],'not_collected')
                self.assertIsNone(value['assessment'])
            mock.assert_not_called()
        self.assertEqual(self.learning.list_attempts(self.s['p1']),[])
        self.assertEqual(self.engine.history(self.s['p1'])['results'],[])
        self.setup_portal();self.activate('p1')
        self.assertIn(self.portal.get(self.url('p1',REPORT)+'/observation').status_code,(404,405))

    def test_latest_juice_observation_preserves_historical_state(self):
        self.configure('p1','first','second')
        with patch.object(self.runtime,'capture',side_effect=self.capture) as mock:
            self.assertEqual(self.collect('p1',JUICE).status_code,200)
            first=self.observation('p1',JUICE)
            self.assertEqual(first['observation']['status'],'collected')
            self.assertTrue(first['observation']['current'])
            self.assertEqual({c['key'] for c in first['observation']['data']['challenges']},{'first','second'})
            self.assertIsNone(first['assessment'])
            self.assertEqual(self.observation('p2',JUICE)['observation']['status'],'not_collected')
            self.configure('p1','first')
            historic=self.observation('p1',JUICE)
            self.assertFalse(historic['observation']['current'])
            self.assertEqual(historic['observation']['attempt_id'],first['observation']['attempt_id'])
            self.assertEqual(mock.call_count,1)

    def test_latest_automatic_result_is_the_saved_grade(self):
        self.configure('p1','first','second')
        result=self.run_eval('p1')
        self.assertEqual(result['status'],'evaluated')
        with patch.object(self.runtime,'capture') as mock:
            view=self.observation('p1',JUICE)
            result=view['assessment']
            self.assertEqual(result['result']['score_percent'],33.33)
            self.assertEqual({c['id'] for c in result['result']['criteria']},{'first','second'})
            self.assertEqual(result['state'],'draft')
            self.assertTrue(result['current'])
            self.assertEqual(result['evidence']['attempt_id'],view['observation']['attempt_id'])
            mock.assert_not_called()
        self.assertEqual(len(self.engine.history(self.s['p1'])['results']),1)

    def test_last_reporting_result_and_collected_data_are_independent(self):
        self.choose('p1',JUICE,REPORT)
        grade=self.grade()
        before=self.observation('p1',REPORT)
        self.assertEqual(before['assessment']['id'],grade['id'])
        self.assertEqual(before['assessment']['result']['criteria'][0]['comment'],'Manual feedback')
        self.assertEqual(before['observation']['status'],'not_collected')
        with patch.object(self.runtime,'capture',side_effect=self.capture_report) as mock:
            r=self.collect('p1',REPORT)
            self.assertEqual(r.status_code,200)
            actual=self.observation('p1',REPORT)
            self.assertEqual(actual['assessment'],before['assessment'])
            observed=actual['observation']
            self.assertEqual(observed['status'],'collected')
            self.assertTrue(observed['current'])
            item=observed['data']['deliverables'][0]
            self.assertEqual(item['path'],'livrable/rapport.pdf')
            self.assertEqual(item['artifact']['name'],'rapport.pdf')
            self.assertEqual(self.observation('p2',REPORT)['observation']['status'],'not_collected')
            self.assertEqual(self.observation('p1',JUICE)['observation']['status'],'not_collected')
            self.assertEqual(mock.call_count,1)
        with self.engine.store.transaction() as db:
            row=self.engine.store.session(db,self.s['p1'])
            manifest=self.engine._manifest(row['lab_id'],REPORT)
            ctx,_,_=self.engine._context(db,row,manifest)
            plan,_=self.engine._collection_projection(db,row,manifest,ctx)
        # A later generated attempt for another evaluator must not shadow this one.
        self.learning.start_evaluation_deliverables(self.s['p1'],'other-report',plan)
        self.assertEqual(self.observation('p1',REPORT)['observation']['attempt_id'],observed['attempt_id'])
        a=self.activity_view('p1');a['activities'][1]['deliverables'][0]['path']='livrable/missing.txt'
        self.assertEqual(self.activity_save('p1',a,a['activities']).status_code,200)
        self.assertFalse(self.observation('p1',REPORT)['observation']['current'])
        with patch.object(self.runtime,'capture',side_effect=self.capture_report):
            self.assertEqual(self.collect('p1',REPORT).status_code,422)
        failed=self.observation('p1',REPORT)
        self.assertEqual(failed['observation']['status'],'failed')
        self.assertIn('Required deliverable missing',failed['observation']['error'])
        self.assertEqual(failed['observation']['data']['deliverables'][0]['status'],'not_verified')
        self.assertEqual(failed['assessment']['id'],grade['id'])
        self.assertEqual(len(self.engine.history(self.s['p1'])['results']),1)

    def test_consult_before_any_observation(self):
        self.configure('p1','first','second')
        self.configure('p2','second')
        self.choose('p1',JUICE,REPORT)
        first=self.view('p1',JUICE)
        self.assertEqual(first['actions']['scoring_mode'],'automatic')
        self.assertEqual(first['content']['mode'],'selected')
        self.assertEqual([c['id'] for c in first['content']['items']],['first','second'])
        self.assertEqual([c['id'] for c in self.view('p2',JUICE)['content']['items']],['second'])
        report=self.view('p1',REPORT)
        self.assertEqual(report['actions']['scoring_mode'],'manual')
        self.assertEqual(report['content']['items'],self.engine.session_rule(self.s['p1'],REPORT)['configuration']['criteria'])
        self.assertEqual(self.learning.list_attempts(self.s['p1']),[])
        self.assertEqual(self.engine.history(self.s['p1'])['results'],[])
        self.assertFalse(self.view('p2',REPORT)['actions']['can_collect'])
        self.assertEqual(self.collect('p2',REPORT).status_code,422)

    def test_all_catalogue_not_invented(self):
        v=self.view('p1',JUICE)
        self.assertEqual(v['content']['mode'],'all')
        self.assertFalse(v['content']['complete'])
        self.assertEqual(v['content']['items'],[])
        AppsecStore(self.learning.sessions).remember_catalogue({'provider':'juice-shop',
            'summary':{'mode':'catalogue'},'challenges':[{'key':'first','name':'First','category':'Test','difficulty':2}]})
        view=self.view('p1',JUICE)
        self.assertTrue(view['content']['complete'])
        self.assertEqual(view['content']['items'][0]['max_points'],2)

    def test_collect_juice_exact_scope_without_grade(self):
        self.configure('p1','first','second')
        self.configure('p2','second')
        with patch.object(self.runtime,'capture',side_effect=self.capture) as mock:
            r=self.collect('p1',JUICE)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(mock.call_count,1)
        self.assertIn('attachment',r.headers['content-disposition'])
        self.assertEqual(r.headers['cache-control'],'no-store')
        result=r.json()
        self.assertEqual(result['session_id'],self.s['p1'])
        self.assertEqual({c['key'] for c in result['data']['challenges']},{'first','second'})
        self.assertNotIn('score_percent',json.dumps(result))
        self.assertEqual(len(self.learning.list_attempts(self.s['p1'])),1)
        self.assertEqual(self.learning.list_attempts(self.s['p2']),[])
        self.assertEqual(self.engine.history(self.s['p1'])['results'],[])

    def capture_report(self,session,spec,stage):
        self.assertEqual(spec['type'],'deliverables')
        self.assertEqual(spec['service'],'workstation')
        files=[];entries=[]
        for index,target in enumerate(spec['targets']):
            path=target['path']
            if path.endswith('missing.txt'):
                if target['required']:raise ValidationError('Required deliverable missing: '+path)
                entries.append({**target,'status':'missing_optional'});continue
            dest=stage/str(index)/path.split('/')[-1]
            dest.parent.mkdir()
            if path.endswith('annexes'):
                dest.mkdir();(dest/'appendix.txt').write_text(session.participant_id)
            else:
                dest.write_text('report for '+session.participant_id)
            files.append(dest);entries.append({**target,'status':'collected'})
        return Capture(files,{'deliverables':entries})

    def activity_view(self,p):
        response=self.client.get(fixture.BASE+'/sessions/'+self.s[p]+'/activities')
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def activity_save(self,p,old,activities):
        return self.client.post(fixture.BASE+'/sessions/'+self.s[p]+'/activities',
            json={'expected_token':old['expected_token'],'activities':activities},
            headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-activities-configure'})

    def test_manual_collects_participant_files_from_effective_activity_no_grade(self):
        self.choose('p1',JUICE,REPORT)
        self.choose('p2',JUICE,REPORT)
        sid=self.s['p1'];old=self.engine.session_rule(sid,REPORT)
        settings={'title':'Custom report','criteria':[{'id':'custom','title':'Custom',
                   'description':'Participant scope','max_points':7}],'passing_threshold':50}
        self.engine.configure_session(sid,{'expected_token':old['token'],'settings':settings},REPORT)
        before=self.view('p1',REPORT)
        self.assertEqual(before['actions']['collection_targets'],[{'path':'livrable/rapport.pdf','required':True}])
        a=self.activity_view('p1');activities=a['activities']
        report=activities[1]
        report['deliverables']=[
            {'id':'report','title':'Report','path':'livrable/custom.pdf','required':True},
            {'id':'annex','title':'Annexes','path':'livrable/annexes','required':True},
            {'id':'optional','title':'Optional','path':'livrable/missing.txt','required':False}]
        # Other activity has no link to REPORT: never collect its file.
        activities[0]['deliverables']=[{'id':'unrelated','title':'Other','path':'livrable/unrelated.txt','required':True}]
        self.assertEqual(self.activity_save('p1',a,activities).status_code,200)
        with patch.object(self.runtime,'capture',side_effect=self.capture_report) as mock:
            self.assertEqual(self.collect('p1',REPORT,before['actions']['collection_token']).status_code,422)
            r=self.collect('p1',REPORT)
            self.assertEqual(r.status_code,200,r.text if r.status_code!=200 else '')
            self.assertEqual(mock.call_count,1)
            self.assertEqual(mock.call_args.args[0].id,sid)
        self.assertIn('.zip',r.headers['content-disposition'])
        with ZipFile(io.BytesIO(r.content)) as z:
            self.assertEqual(set(z.namelist()),{'manifest.json','livrable/custom.pdf','livrable/annexes/','livrable/annexes/appendix.txt'})
            self.assertEqual(z.read('livrable/custom.pdf'),b'report for p1')
            self.assertEqual(z.read('livrable/annexes/appendix.txt'),b'p1')
            manifest=json.loads(z.read('manifest.json'))
            self.assertEqual(manifest['participant_id'],'p1')
            self.assertEqual(manifest['data']['activity_revision'],1)
            self.assertEqual(manifest['data']['deliverables'][-1]['status'],'missing_optional')
            self.assertNotIn('score_percent',json.dumps(manifest))
        self.assertEqual(self.view('p1',REPORT)['content']['items'],settings['criteria'])
        self.assertEqual(self.view('p2',REPORT)['actions']['collection_targets'],before['actions']['collection_targets'])
        self.assertEqual(len(self.learning.list_attempts(sid)),1)
        self.assertEqual(self.learning.list_attempts(self.s['p2']),[])
        self.assertEqual(self.engine.history(sid)['results'],[])
        self.assertEqual(len(self.engine.manual_form(sid,REPORT)['artifacts']),2)

    def test_disabled_or_unlinked_activity_blocks_data_not_manual_grading(self):
        self.choose('p1',JUICE,REPORT)
        before=self.view('p1',REPORT)
        a=self.activity_view('p1');a['activities'][1]['enabled']=False
        self.assertEqual(self.activity_save('p1',a,a['activities']).status_code,200)
        view=self.view('p1',REPORT)
        self.assertTrue(view['actions']['can_evaluate'])
        self.assertFalse(view['actions']['can_collect'])
        self.assertEqual(view['actions']['collection_targets'],[])
        with patch.object(self.runtime,'capture') as mock:
            self.assertEqual(self.collect('p1',REPORT,before['actions']['collection_token']).status_code,422)
            self.assertEqual(self.collect('p1',REPORT).status_code,422)
            mock.assert_not_called()
        self.assertEqual(self.learning.list_attempts(self.s['p1']),[])

    def test_required_missing_fails_no_grade(self):
        self.choose('p1',JUICE,REPORT)
        a=self.activity_view('p1');a['activities'][1]['deliverables'][0]['path']='livrable/missing.txt'
        self.assertEqual(self.activity_save('p1',a,a['activities']).status_code,200)
        with patch.object(self.runtime,'capture',side_effect=self.capture_report):
            r=self.collect('p1',REPORT)
        self.assertEqual(r.status_code,422)
        self.assertIn('Required deliverable missing',r.text)
        self.assertEqual(self.engine.history(self.s['p1'])['results'],[])

    def test_activity_revision_changed_during_collection_rejects_download(self):
        self.choose('p1',JUICE,REPORT)
        a=self.activity_view('p1')
        def changed(session,spec,stage):
            result=self.capture_report(session,spec,stage)
            a['activities'][1]['deliverables'][0]['path']='livrable/changed.pdf'
            self.assertEqual(self.activity_save('p1',a,a['activities']).status_code,200)
            return result
        with patch.object(self.runtime,'capture',side_effect=changed):
            r=self.collect('p1',REPORT)
        self.assertEqual(r.status_code,422)
        self.assertIn('changed during collection',r.text)
        self.assertEqual(self.engine.history(self.s['p1'])['results'],[])

    def test_stale_cross_session_origin_and_unavailable_collection(self):
        with patch.object(self.runtime,'capture') as mock:
            token=self.view('p1',JUICE)['actions']['collection_token']
            self.assertEqual(self.collect('p2',JUICE,token).status_code,422)
            self.assertEqual(self.collect('p1',JUICE,token,origin='https://example.invalid').status_code,403)
            self.configure('p1','first')
            self.assertEqual(self.collect('p1',JUICE,token).status_code,422)
            self.assertEqual(self.collect('p3',JUICE).status_code,422)
            self.configure('p1')
            self.assertEqual(self.collect('p1',JUICE).status_code,422)
            mock.assert_not_called()
        self.assertEqual(self.client.get(self.url('p1','unknown')).status_code,422)

    def test_collection_does_not_change_published_manual_result_or_policy(self):
        self.choose('p1',JUICE,REPORT)
        rec=self.grade();self.publish('p1',rec)
        sid=self.s['p1'];old=self.engine.detail(sid,rec['id'])
        policy=BASE+'/sessions/'+sid+'/policies/'+REPORT
        policy_before=self.client.get(policy).json()
        with patch.object(self.runtime,'capture',side_effect=self.capture_report):
            r=self.collect('p1',REPORT)
        self.assertEqual(r.status_code,200,r.text if r.status_code!=200 else '')
        self.assertEqual(self.engine.detail(sid,rec['id']),old)
        self.assertEqual(self.client.get(policy).json(),policy_before)
        self.setup_portal();self.activate('p1')
        self.assertIn(self.portal.get(self.url('p1',REPORT)).status_code,(404,405))

    def test_commercial_lock_preserved(self):
        self.choose('p3',JUICE,REPORT)
        sid=self.s['p3'];profile=default_profile();profile['juice-shop']={'mode':'selected','keys':['first']}
        group=self.client.get('/api/v1/groups/group1').json()
        target=next(p['sessions'][0] for p in group['participants'] if p['id']=='p3')
        r=self.client.post('/api/v1/groups/group1/learning-configurations',
            json={'lab_id':fixture.LAB,'targets':[{'session_id':sid,'revision':target['learning']['revision']}],
                  'learning':{'mode':'autonomous','configuration':profile}},
            headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-configure'})
        self.assertEqual(r.status_code,200,r.text)
        self.learning.sessions.update_session(sid,SessionState.RUNNING,{})
        for eid in (JUICE,REPORT):
            v=self.view('p3',eid)
            self.assertTrue(v['actions']['can_consult'])
            self.assertFalse(v['actions']['can_configure'])
            self.assertFalse(v['actions']['can_collect']) # no explicit pre-provision rule
            self.assertEqual(self.collect('p3',eid).status_code,422)
