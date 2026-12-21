"""Percent evaluation, validated evidence, configuration and publication boundaries."""
import json
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

import test_sprint0522_learning_dashboard as fixture
import test_sprint0532_appsec_scope as appsec
import test_sprint05345_participant_progress as portal_fixture
from ghde_labs.learning.appsec import default_profile
from ghde_labs.learning.collectors import Capture
from ghde_labs.learning.evaluation.models import EvaluationResult
from ghde_labs.learning.evaluation.evaluators.juice_shop import JuiceShopEvaluator
from ghde_labs.models import SessionState
from ghde_labs.validation import ValidationError

BASE='/api/v1/evaluation'
LAB=fixture.LAB
SCOPE=BASE+'/groups/group1/labs/'+LAB


def settings(method='weighted_difficulty',threshold=70,weights=None):
    return {'scoring':{'method':method,'weights':weights or {str(n):1 if method=='equal' else n for n in range(1,7)}},
            'passing_threshold':threshold}


class EvaluationTests(unittest.TestCase):
    setUp=fixture.LearningDashboardTests.setUp
    finish=fixture.LearningDashboardTests.finish
    selection=fixture.LearningDashboardTests.selection
    group_post=appsec.AppsecScopeTests.group_post
    set_profile=appsec.AppsecScopeTests.set_profile
    configure=portal_fixture.ParticipantProgressTests.configure
    setup_portal=portal_fixture.ParticipantProgressTests.setup_portal
    path=portal_fixture.ParticipantProgressTests.path
    activate=portal_fixture.ParticipantProgressTests.activate

    def post_eval(self,route,action,data,origin=fixture.ORIGIN):
        return self.client.post(BASE+route,json=data,headers={'Origin':origin,'X-GHDE-Action':'evaluation-'+action})

    def scope(self):
        r=self.client.get(SCOPE);self.assertEqual(r.status_code,200,r.text)
        return {r['participant_id']:r for r in r.json()['participants']}

    def config(self,participant=None,value=None):
        path='/labs/'+LAB if participant is None else '/sessions/'+self.s[participant]+'/configuration'
        old=self.client.get(BASE+path).json()
        r=self.post_eval(path,'configure',{'expected_token':old['token'],'settings':value})
        self.assertEqual(r.status_code,200,r.text);return r.json()

    def run_eval(self,*participants):
        rows=self.scope()
        data={'group_id':'group1','lab_id':LAB,'targets':[{'session_id':self.s[p],'context_token':rows[p]['context_token']} for p in participants]}
        with patch.object(self.runtime,'capture',side_effect=self.capture):
            r=self.post_eval('/evaluate','run',data)
            self.assertEqual(r.status_code,202,r.text)
            return self.finish(r.json()['id'])

    def capture(self,session,spec,stage):
        if session.participant_id in self.runtime.failure:raise ValidationError('simulated unavailable')
        path=stage/'result.json'
        path.write_text(json.dumps({'status':'success','data':[
            {'key':'first','name':'First','category':'Example','difficulty':1,'solved':True},
            {'key':'second','name':'Second','category':'Example','difficulty':2,'solved':False},
            {'key':'disabled','name':'Disabled','category':'Example','difficulty':6,'solved':False,'disabledEnv':['docker']}
        ]}),encoding='utf-8')
        return Capture([path],{'container_id':session.id})

    def result(self,participant,rid=None):
        rid=rid or self.scope()[participant]['latest']['id']
        r=self.client.get(BASE+'/sessions/'+self.s[participant]+'/results/'+rid)
        self.assertEqual(r.status_code,200,r.text);return r.json()

    def transition(self,participant,rid,action,**data):
        return self.post_eval('/sessions/'+self.s[participant]+'/results/'+rid+'/'+action,action,data)

    def test_weighted_scoring_and_publication_scoped(self):
        self.configure('p1','first','second')
        self.configure('p2','second')
        self.setup_portal();a=self.activate('p1');self.activate('p2')
        result=self.run_eval('p1','p2')
        self.assertEqual(result['status'],'evaluated',result)
        record=self.result('p1');rid=record['id']
        self.assertEqual(record['result']['score_percent'],33.33)
        self.assertEqual(record['result']['earned_points'],1)
        self.assertEqual(record['result']['max_points'],3)
        self.assertFalse(record['result']['passed'])
        self.assertEqual(self.result('p2')['result']['score_percent'],0)
        self.assertIsNotNone(record['evidence']['sha256'])
        self.assertIsNone(self.portal.get(self.path('p1','evaluation')).json()['published'])
        self.assertEqual(self.transition('p1',rid,'publish',confirmed=True).status_code,422)
        self.assertEqual(self.transition('p2',rid,'validate',feedback='bad').status_code,422)
        self.assertEqual(self.transition('p1',rid,'validate',feedback='Good work').status_code,200)
        self.assertIsNone(self.portal.get(self.path('p1','evaluation')).json()['published'])
        self.assertEqual(self.transition('p1',rid,'publish',confirmed=True).status_code,200)
        data=self.portal.get(self.path('p1','evaluation')).json()['published']
        self.assertEqual(data['score_percent'],33.33)
        self.assertEqual(data['feedback'],'Good work')
        self.assertNotIn('attempt_id',json.dumps(data))
        self.assertNotIn('artifact_id',json.dumps(data))
        self.assertIsNone(self.portal.get(self.path('p2','evaluation')).json()['published'])
        self.assertEqual(self.portal.get(self.path('p2','evaluation'),headers={'Cookie':'ghde_participant_v2='+a}).status_code,401)
        self.assertEqual(self.portal.get(BASE+'/labs/'+LAB).status_code,404)
        self.assertEqual(self.transition('p1',rid,'publish',confirmed=True).status_code,422)

    def test_rules_and_history_immutable(self):
        self.configure('p1','first','second')
        self.config(value=settings('equal',40))
        self.run_eval('p1')
        old=self.result('p1');self.assertEqual(old['result']['score_percent'],50)
        self.assertEqual(self.transition('p1',old['id'],'validate',feedback='').status_code,200)
        self.assertEqual(self.transition('p1',old['id'],'publish',confirmed=True).status_code,200)
        value=self.config('p1',settings('custom',80,{'1':9,'2':1,'3':1,'4':1,'5':1,'6':1}))
        self.assertEqual(value['source'],'participant')
        self.config(value=settings('equal',100))
        self.run_eval('p1')
        new=self.result('p1');self.assertEqual(new['result']['score_percent'],90)
        self.assertTrue(new['result']['passed'])
        self.assertEqual(self.scope()['p1']['published']['score_percent'],50)
        historical=self.result('p1',old['id'])
        self.assertEqual(historical['result'],old['result'])
        self.assertFalse(historical['current'])
        self.config('p1',None);self.run_eval('p1')
        self.assertEqual(self.result('p1')['result']['score_percent'],50)
        self.assertFalse(self.result('p1')['result']['passed'])
        self.assertEqual(len(self.client.get(BASE+'/sessions/'+self.s['p1']+'/results').json()['results']),3)

    def test_unavailable_missing_disabled_and_all_policy(self):
        self.configure('p1','first','missing','disabled')
        self.configure('p2')
        result=self.run_eval('p1','p2','p3')
        self.assertEqual(result['status'],'unavailable')
        self.assertEqual(self.result('p1')['result']['status'],'incomplete')
        self.assertIsNone(self.result('p1')['result']['score_percent'])
        self.assertEqual(self.transition('p1',self.result('p1')['id'],'validate',feedback='').status_code,422)
        self.assertEqual(self.result('p2')['result']['status'],'not_assigned')
        self.assertEqual(self.result('p3')['result']['status'],'unavailable')
        self.assertEqual(self.learning.list_attempts(self.s['p2']),[])
        self.assertEqual(self.learning.list_attempts(self.s['p3']),[])
        self.set_profile('p1',default_profile())
        self.run_eval('p1');record=self.result('p1')
        self.assertEqual(record['result']['score_percent'],33.33)
        self.assertTrue(any(c['excluded'] for c in record['result']['criteria']))
        self.assertIn('explicitly excluded',record['result']['message'])
        self.runtime.failure.add('p1');self.run_eval('p1')
        self.assertIsNone(self.result('p1')['result']['score_percent'])

    def test_selected_disabled_excluded_and_all_disabled_ungraded(self):
        self.configure('p1','first','disabled')
        self.run_eval('p1')
        r=self.result('p1')['result']
        self.assertEqual((r['earned_points'],r['max_points'],r['score_percent']),(1,1,100))
        disabled=next(c for c in r['criteria'] if c['state']=='disabled')
        self.assertTrue(disabled['excluded'])
        self.assertIsNone(disabled['max_points'])
        self.configure('p1','disabled')
        self.run_eval('p1')
        r=self.result('p1')['result']
        self.assertEqual(r['status'],'incomplete')
        self.assertIsNone(r['score_percent'])
        self.assertIn('No eligible objective',r['message'])

    def test_unknown_objective_blocks_scoring(self):
        evaluator=JuiceShopEvaluator()
        config=settings()
        plan={'selection':{'mode':'selected','keys':['a','b']}}
        observation={'challenges':[{'key':'a','name':'A','difficulty':1,'state':'solved'},
                                   {'key':'b','name':'B','difficulty':2,'state':'unknown'}],
                     'summary':{'mode':'selected','catalogue_count':2,'requested_count':2,
                                'available_count':1,'solved':1,'unsolved':0,'missing':0,'disabled':0,'unknown':1}}
        r=evaluator.evaluate(config,plan,observation)
        self.assertEqual(r.status,'incomplete')
        self.assertIsNone(r.score_percent)
        self.assertIn('unknown',r.message)

    def test_participant_published_history_excludes_drafts(self):
        self.configure('p1','first','second')
        self.setup_portal();self.activate('p1')
        for feedback in ('First publication','Second publication'):
            self.run_eval('p1')
            rid=self.result('p1')['id']
            self.assertEqual(self.transition('p1',rid,'validate',feedback=feedback).status_code,200)
            self.assertEqual(self.transition('p1',rid,'publish',confirmed=True).status_code,200)
        self.run_eval('p1')
        data=self.portal.get(self.path('p1','evaluation')).json()
        self.assertEqual([r['version'] for r in data['history']],[2,1])
        self.assertEqual([r['feedback'] for r in data['history']],['Second publication','First publication'])
        self.assertEqual(data['published'],data['history'][0])
        self.assertNotIn('artifact_id',json.dumps(data))
        self.assertNotIn('attempt_id',json.dumps(data))
        self.assertEqual(self.portal.get(self.path('p1','evaluation')+'?offset=1').json()['history'][0]['version'],1)

    def test_archive_roundtrip_deletion_conflicts_and_integrity(self):
        from io import BytesIO
        from zipfile import ZipFile
        from pathlib import Path
        import hashlib
        self.configure('p1','first','disabled')
        self.run_eval('p1')
        record=self.result('p1');rid=record['id'];sid=self.s['p1']
        self.assertEqual(self.transition('p1',rid,'validate',feedback='Archived feedback').status_code,200)
        self.assertEqual(self.transition('p1',rid,'publish',confirmed=True).status_code,200)
        aid=record['evidence']['attempt_id'];pinned=record['evidence']['artifact_id']
        extra=Path(self.root)/'extra.txt';extra.write_text('work file',encoding='utf-8')
        artifact=self.learning.add_artifact(aid,extra)['id']
        base='/api/v1/learning'; selection=self.selection('p1')
        def post(path,action,data):
            return self.client.post(base+path,json=data,headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':action})
        def restore(data,group='group1',origin=fixture.ORIGIN):
            return self.client.post(base+'/groups/'+group+'/labs/'+LAB+'/archive/import',content=data,
                headers={'Origin':origin,'X-GHDE-Action':'learning-archive-import','Content-Type':'application/zip'})
        def delete(s,a):
            return post('/sessions/'+s+'/artifacts/'+a+'/delete','learning-artifact-delete',{'confirmed':True})
        archive=post('/archive/export','learning-archive-export',selection)
        self.assertEqual(archive.status_code,200,archive.text[:300] if archive.status_code!=200 else '')
        raw=archive.content
        with ZipFile(BytesIO(raw)) as z:
            manifest=json.loads(z.read('manifest.json'))
            self.assertEqual([s['id'] for s in manifest['sessions']],[sid])
            self.assertEqual(len(manifest['tables']['evaluation_results_v1']),1)
            self.assertEqual(len(manifest['tables']['evaluation_transitions_v1']),2)
            self.assertEqual(hashlib.sha256(z.read('blobs/'+artifact+'.blob')).hexdigest(),
                next(a['sha256'] for a in manifest['tables']['learning_artifacts'] if a['id']==artifact))
            corrupted=BytesIO()
            with ZipFile(corrupted,'w') as bad:
                for n in z.namelist():
                    bad.writestr(n,b'X'*len(z.read(n)) if n=='blobs/'+artifact+'.blob' else z.read(n))
        self.assertEqual(restore(raw,origin='http://attacker.test').status_code,403)
        self.assertEqual(restore(raw,group='group2').status_code,422)
        self.assertEqual(delete(self.s['p2'],artifact).status_code,422)
        self.assertEqual(delete(sid,pinned).status_code,422)
        self.assertEqual(delete(sid,artifact).status_code,200)
        self.assertFalse(self.learning.artifacts._blob(artifact).exists())
        self.assertTrue(any(e['event_type']=='artifact.deleted' for e in self.learning.detail(aid)['events']))
        self.assertEqual(restore(corrupted.getvalue()).status_code,422)
        self.assertFalse(self.learning.artifacts._blob(artifact).exists())
        first=restore(raw)
        self.assertEqual(first.status_code,200,first.text)
        self.assertEqual(first.json()['inserted']['learning_artifacts'],1)
        self.assertEqual(self.learning.artifacts._blob(artifact).read_bytes(),b'work file')
        second=restore(raw)
        self.assertEqual(second.status_code,200,second.text)
        self.assertTrue(all(n==0 for n in second.json()['inserted'].values()))
        # Simulate fresh learning tables while preserving the original session identities.
        with self.learning.repository.connect() as db,db:
            db.execute('BEGIN IMMEDIATE')
            for table in ('evaluation_archive_origin_v1','evaluation_transitions_v1','evaluation_results_v1','learning_assessments','learning_events','learning_artifacts','learning_attempts'):
                db.execute('DELETE FROM '+table)
        for a in (pinned,artifact):self.learning.artifacts.discard(a)
        restored=restore(raw)
        self.assertEqual(restored.status_code,200,restored.text)
        self.assertEqual(self.result('p1')['id'],rid)
        self.assertEqual(self.result('p1')['feedback'],'Archived feedback')
        self.assertEqual(self.result('p1')['state'],'published')
        self.assertEqual(self.result('p1')['result'],record['result'])
        self.assertEqual(self.learning.artifacts._blob(artifact).read_bytes(),b'work file')

    def test_reject_stale_rules_stale_evidence_and_tampering(self):
        self.configure('p1','first','second')
        self.run_eval('p1');one=self.result('p1')
        self.config('p1',settings('equal'))
        self.assertEqual(self.transition('p1',one['id'],'validate',feedback='').status_code,422)
        self.run_eval('p1');two=self.result('p1')
        self.learning.start_attempt(self.s['p1'],'APPSEC-JUICE-ASSIGNED')
        self.assertEqual(self.transition('p1',two['id'],'validate',feedback='').status_code,422)
        self.run_eval('p1');three=self.result('p1')
        self.learning.artifacts._blob(three['evidence']['artifact_id']).write_bytes(b'tampered')
        self.assertEqual(self.transition('p1',three['id'],'validate',feedback='').status_code,422)

    def test_legacy_observed_container_without_id_can_validate_and_publish(self):
        # Before 05.3.5.2.1 the real DockerBackend.inspect_project omitted Id.
        self.configure('p1','first','second')
        self.learning.sessions.update_session(self.s['p1'],SessionState.RUNNING,
            {'observed':{'containers':[{'name':'appsec-juice-shop-1',
                'service':'juice-shop','state':'running','health':None}]}})
        self.run_eval('p1');record=self.result('p1')
        self.assertTrue(record['evidence']['container_id'])
        self.assertTrue(record['ready_for_transition'],record)
        self.assertIsNone(record['transition_block_reason'])
        self.assertEqual(self.transition('p1',record['id'],'validate',feedback='OK').status_code,200)
        self.assertTrue(self.result('p1')['ready_for_transition'])
        self.assertEqual(self.transition('p1',record['id'],'publish',confirmed=True).status_code,200)
        self.assertEqual(self.result('p1')['state'],'published')

    def test_runtime_replacement_requires_reevaluation(self):
        self.configure('p1','first','second')
        self.run_eval('p1');record=self.result('p1')
        self.assertTrue(record['ready_for_transition'])
        self.learning.sessions.update_session(self.s['p1'],SessionState.RUNNING,
            {'observed':{'containers':[{'service':'juice-shop','id':record['evidence']['container_id']}]}})
        self.assertTrue(self.result('p1')['ready_for_transition'])
        self.learning.sessions.update_session(self.s['p1'],SessionState.RUNNING,
            {'observed':{'containers':[{'service':'juice-shop','id':'replacement'}]}})
        self.assertFalse(self.result('p1')['ready_for_transition'])
        self.assertIn('deployment changed',self.result('p1')['transition_block_reason'])
        self.assertEqual(self.transition('p1',record['id'],'validate',feedback='').status_code,422)

    def test_scope_and_strict_rule_validation(self):
        lab=self.client.get(BASE+'/labs/'+LAB).json()
        payload={'expected_token':lab['token'],'settings':settings('custom',101)}
        self.assertEqual(self.post_eval('/labs/'+LAB,'configure',payload).status_code,422)
        payload['settings']=settings('equal')
        self.assertEqual(self.post_eval('/labs/'+LAB,'configure',payload,origin='http://attacker.test').status_code,403)
        self.assertEqual(self.post_eval('/labs/'+LAB,'configure',payload).status_code,200)
        self.assertEqual(self.post_eval('/labs/'+LAB,'configure',payload).status_code,422)
        rows=self.scope()
        selection={'group_id':'group1','lab_id':LAB,'targets':[{'session_id':self.s['other'],'context_token':rows['p1']['context_token']}]}
        self.assertEqual(self.post_eval('/evaluate','run',selection).status_code,422)
        self.assertEqual(self.client.get(BASE+'/labs/GHDE-OT-001').json()['configuration']['evaluator'],'manual_rubric')
        (self.root/'labs/GHDE-OT-001/evaluation.yaml').unlink()
        self.assertEqual(self.client.get(BASE+'/labs/GHDE-OT-001').json(),{'supported':False})
        self.assertEqual(self.client.get('/learning').status_code,200)

    def test_autonomous_rules_must_be_explicit_and_locked(self):
        profile=default_profile()
        profile['juice-shop']={'mode':'selected','keys':['first','second']}
        group=self.client.get('/api/v1/groups/group1').json()
        target=next(p['sessions'][0] for p in group['participants'] if p['id']=='p3')
        response=self.group_post('group1/learning-configurations','learning-configure',
            {'lab_id':LAB,'targets':[{'session_id':self.s['p3'],'revision':target['learning']['revision']}],
             'learning':{'mode':'autonomous','configuration':profile,'account':{'webgoat_user':'p3'}}})
        self.assertEqual(response.status_code,200,response.text)
        self.assertIn('requires a participant rule',self.scope()['p3']['error'])
        self.config('p3',settings('equal',50))
        self.learning.sessions.update_session(self.s['p3'],SessionState.RUNNING,{})
        self.config(value=settings('weighted_difficulty',90))
        rule=self.client.get(BASE+'/sessions/'+self.s['p3']+'/configuration').json()
        self.assertFalse(rule['editable'])
        self.assertEqual(self.post_eval('/sessions/'+self.s['p3']+'/configuration','configure',
            {'expected_token':rule['token'],'settings':settings()}).status_code,422)
        self.run_eval('p3');self.assertEqual(self.result('p3')['result']['score_percent'],50)
        self.assertTrue(self.result('p3')['result']['passed'])

    def test_percentage_rounding_and_threshold(self):
        self.assertEqual(EvaluationResult.complete(2,3,66.67,[]).score_percent,66.67)
        self.assertTrue(EvaluationResult.complete(2,3,66.67,[]).passed)
        self.assertIsNone(EvaluationResult.complete(2,3,None,[]).passed)
