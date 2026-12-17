"""Progress collection is a scoped, immutable, ungraded runtime observation."""
import json
import unittest
from unittest.mock import patch

from ghde_labs.learning.progress import normalize_juice_shop, transport_spec
from ghde_labs.learning.collectors import Capture
from ghde_labs.validation import ValidationError
from ghde_labs.models import SessionState
from ghde_labs.web.participant_app import create_participant_app
from ghde_labs.wiring import build_participant_access
from ghde_labs.deployment import Deployment
from fastapi.testclient import TestClient
import test_sprint0522_learning_dashboard as fixture

CATALOGUE = 'APPSEC-JUICE-CATALOGUE'
INTRO = 'APPSEC-JUICE-INTRO'
SPEC = {'id':'juice-progress','type':'progress','provider':'juice-shop','service':'juice-shop','port':3000}


def challenge(key, solved=False, **extra):
    return {'key':key,'name':key,'category':'Example','difficulty':2,
            'solved':solved,'description':'not exported','hint':'not exported',**extra}


def document(*rows):
    return {'status':'success','data':list(rows)}


class ProviderTests(unittest.TestCase):
    def test_normalize_selection_and_explicit_exceptions(self):
        rows = document(challenge('a',True),challenge('b'),challenge('c',True,disabledEnv='Docker'),
                        challenge('d',disabledEnv={'unknown':True}),challenge('extra'))
        d = normalize_juice_shop(rows,{**SPEC,'challenges':['a','b','c','d','missing']})
        self.assertEqual(d['summary'],{'mode':'selected','catalogue_count':5,'requested_count':5,
                         'available_count':2,'solved':1,'unsolved':1,'missing':1,'disabled':1,'unknown':1})
        self.assertEqual([r['state'] for r in d['challenges']],['solved','unsolved','disabled','unknown','missing'])
        self.assertEqual(set(d['challenges'][0]),{'key','name','category','difficulty','state'})
        self.assertEqual(d['trust'],'unverified_runtime')

    def test_invalid_responses_fail_closed(self):
        for d in ([],document(),document(challenge('a'),challenge('a')),document(challenge('a',1)),
                  document(challenge('a',difficulty=True)),document(challenge('a',difficulty=99)),
                  document(challenge('../evil')),document(challenge('a',name='\nx')),
                  {'status':'failure','data':[challenge('a')]}):
            with self.subTest(d=d), self.assertRaises(ValidationError):
                normalize_juice_shop(d,SPEC)

    def test_transport_is_fixed_and_selected_keys_validated(self):
        self.assertEqual(transport_spec(SPEC)['path'],'/api/Challenges')
        self.assertEqual(transport_spec(SPEC)['type'],'api')
        for change in ({'path':'http://example.test'},{'provider':'arbitrary'},{'challenges':[]},
                       {'challenges':['a','a']},{'challenges':['../invalid']}):
            with self.subTest(change=change), self.assertRaises(ValidationError):
                transport_spec({**SPEC,**change})


class DashboardProgressTests(unittest.TestCase):
    setUp = fixture.LearningDashboardTests.setUp
    post = fixture.LearningDashboardTests.post
    selection = fixture.LearningDashboardTests.selection
    finish = fixture.LearningDashboardTests.finish

    def capture(self,session,spec,staging):
        self.assertEqual(spec['type'],'api')
        self.assertEqual(spec['path'],'/api/Challenges')
        self.assertEqual(spec['service'],'juice-shop')
        self.assertEqual(spec['port'],3000)
        if session.state != SessionState.RUNNING or session.participant_id in self.runtime.failure:
            raise ValidationError('simulated unavailable API')
        out=staging/'response.json'
        out.write_text(json.dumps(document(challenge('privacyPolicyChallenge',session.participant_id=='p1'),
                                           challenge('secondChallenge',False))),encoding='utf-8')
        return Capture([out],{'container_id':session.id,'service':'juice-shop'})

    def collect(self,*names,exercise=CATALOGUE):
        with patch.object(self.runtime,'capture',side_effect=self.capture):
            resp=self.post('/collect','learning-collect',{**self.selection(*names),'exercise_id':exercise,
                                                          'manifest_sha256':self.digest})
            self.assertEqual(resp.status_code,202,resp.text)
            return self.finish(resp.json()['id'])

    def view(self,exercise=CATALOGUE):
        r=self.client.get(self.scope_path+'/progress/'+exercise)
        self.assertEqual(r.status_code,200,r.text)
        return {p['participant_id']:p for p in r.json()['participants']}

    def detail_path(self,row):
        return fixture.BASE+'/sessions/'+row['session_id']+'/attempts/'+row['attempt_id']+'/progress'

    def test_independent_participants_and_historical_observation(self):
        self.assertTrue(all(r['status']=='not_collected' for r in self.view().values()))
        self.assertEqual(self.collect('p1','p2','p3')['status'],'partial')
        rows=self.view()
        self.assertEqual(rows['p1']['summary']['solved'],1)
        self.assertEqual(rows['p2']['summary']['solved'],0)
        self.assertEqual(rows['p3']['status'],'failed')
        self.assertEqual(set(rows),{'p1','p2','p3'})
        row=rows['p1']
        self.learning.sessions.update_session(row['session_id'],SessionState.DESTROYED,{})
        r=self.client.get(self.detail_path(row))
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['challenges'][0]['key'],'privacyPolicyChallenge')
        self.assertNotIn('hint',r.text)
        self.assertEqual(self.learning.detail(row['attempt_id'])['assessments'],[])
        self.assertEqual(self.client.get(self.detail_path({**row,'session_id':self.s['p2']})).status_code,422)

    def test_subset_and_failure_never_reuse_previous_success(self):
        self.collect('p1',exercise=INTRO)
        old=self.view(INTRO)['p1']
        self.assertEqual(old['summary']['requested_count'],1)
        self.runtime.failure.add('p1')
        self.collect('p1',exercise=INTRO)
        row=self.view(INTRO)['p1']
        self.assertEqual(row['status'],'failed')
        self.assertIsNone(row['summary'])
        self.assertEqual(self.client.get(self.detail_path(old)).status_code,200)

    def test_nonrunning_collection_records_failure_not_old_success(self):
        self.collect('p1')
        old=self.view()['p1']
        self.learning.sessions.update_session(self.s['p1'],SessionState.STOPPED,{})
        self.assertEqual(self.collect('p1')['status'],'failed')
        row=self.view()['p1']
        self.assertEqual(row['status'],'failed')
        self.assertNotEqual(row['attempt_id'],old['attempt_id'])
        self.assertEqual(self.client.get(self.detail_path(old)).status_code,200)

    def test_export_is_scoped_integrity_checked_and_csrf_protected(self):
        self.collect('p1','p2')
        rows=self.view()
        data={**self.selection('p1','p3'),'exercise_id':CATALOGUE,'manifest_sha256':self.digest}
        r=self.post('/progress/export','learning-progress-export',data)
        self.assertEqual(r.status_code,200,r.text)
        report=r.json()
        self.assertEqual({p['participant_id'] for p in report['participants']},{'p1','p3'})
        self.assertEqual(report['trust'],'unverified_runtime')
        self.assertEqual(self.post('/progress/export','learning-progress-export',{**data,**self.selection('other')}).status_code,422)
        self.assertEqual(self.post('/progress/export','learning-progress-export',data,origin='http://attacker.test').status_code,403)
        self.assertEqual(self.post('/progress/export','learning-progress-export',{**data,'manifest_sha256':'invalid'}).status_code,422)
        self.learning.artifacts._blob(rows['p1']['artifact_id']).write_bytes(b'tampered')
        self.assertEqual(self.client.get(self.detail_path(rows['p1'])).status_code,422)
        self.assertEqual(self.post('/progress/export','learning-progress-export',data).status_code,422)

    def test_definition_change_and_participant_route_absence(self):
        self.collect('p1')
        p=self.root/'labs'/fixture.LAB/'learning.yaml'
        p.write_text(p.read_text(encoding='utf-8').replace('0.3.2-draft','0.3.3-draft'),encoding='utf-8')
        self.assertEqual(self.view()['p1']['status'],'definition_changed')
        svc=build_participant_access(self.root,Deployment())
        with TestClient(create_participant_app(svc),base_url='http://localhost:8766') as participant:
            self.assertEqual(participant.get(self.scope_path+'/progress/'+CATALOGUE).status_code,404)

    def test_manifest_rejects_unspecified_endpoint(self):
        p=self.root/'labs'/fixture.LAB/'learning.yaml'
        p.write_text(p.read_text(encoding='utf-8').replace('port: 3000','port: 9999'),encoding='utf-8')
        with self.assertRaises(ValidationError):
            self.learning.definition(fixture.LAB)
