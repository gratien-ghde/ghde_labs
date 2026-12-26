"""Activity metadata is optional, scoped, revisioned and does not grade work."""
import copy
import io
import json
import unittest
from zipfile import ZipFile

import yaml
from ghde_labs.application.pedagogy import PedagogyService
from ghde_labs.learning.pedagogy import PedagogyCatalog
from ghde_labs.learning.evaluation.engine import EvaluationEngine
from ghde_labs.validation import ValidationError
import test_sprint0522_learning_dashboard as fixture
import test_sprint05345_participant_progress as portal_fixture

LAB = fixture.LAB


class ActivityTests(unittest.TestCase):
    setUp = fixture.LearningDashboardTests.setUp
    finish = fixture.LearningDashboardTests.finish
    selection = fixture.LearningDashboardTests.selection
    post = fixture.LearningDashboardTests.post
    setup_portal = portal_fixture.ParticipantProgressTests.setup_portal
    path = portal_fixture.ParticipantProgressTests.path
    activate = portal_fixture.ParticipantProgressTests.activate

    def endpoint(self, person):
        return '/sessions/'+self.s[person]+'/activities'

    def view(self, person):
        response=self.client.get(fixture.BASE+self.endpoint(person))
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def save(self, person, before, activities, **kw):
        return self.post(self.endpoint(person),'learning-activities-configure',
                         {'expected_token':before['expected_token'],'activities':activities},**kw)

    def test_catalogue_and_evaluation_independence(self):
        before=self.view('p1')
        self.assertTrue(before['supported'])
        self.assertEqual(len(before['activities']),3)
        engine=EvaluationEngine(self.learning)
        old=engine.session_selection(self.s['p1'])
        learning_hash=self.learning.definition(LAB)['manifest_sha256']
        rules=engine.session_rule(self.s['p1'],'appsec-evaluation')['token']
        activities=copy.deepcopy(before['activities'])
        activities[0]['instructions']=['A tailored instruction']
        activities[1]['enabled']=False
        activities[0]['evaluations']=[]
        response=self.save('p1',before,activities)
        self.assertEqual(response.status_code,200,response.text)
        after=response.json()
        self.assertEqual(after['revision'],1)
        self.assertEqual(after['activities'],activities)
        self.assertEqual(engine.session_selection(self.s['p1']),old)
        self.assertEqual(engine.session_rule(self.s['p1'],'appsec-evaluation')['token'],rules)
        self.assertEqual(self.learning.definition(LAB)['manifest_sha256'],learning_hash)
        self.assertEqual(self.view('p2')['activities'],before['activities'])
        self.assertEqual(self.save('p1',before,activities).status_code,409)
        reset=self.save('p1',after,None)
        self.assertEqual(reset.status_code,200,reset.text)
        self.assertEqual(reset.json()['activities'],before['activities'])
        history=self.client.get(fixture.BASE+self.endpoint('p1')+'/history').json()
        self.assertEqual([r['revision'] for r in history['revisions']],[2,1])

    def test_validation_and_csrf(self):
        v=self.view('p1')
        for change in ('evaluation','application','deliverable','resource','unknown','duplicate','remove'):
            a=copy.deepcopy(v['activities'])
            if change=='evaluation':a[0]['evaluations']=['NOT-DECLARED']
            elif change=='application':a[0]['applications']=['NOT-DECLARED']
            elif change=='deliverable':a[1]['deliverables'][0]['path']='livrable/../secret'
            elif change=='resource':a[0]['resources']=[{'title':'private','source':'correction','path':'secret.txt'}]
            elif change=='unknown':a[0]['command']='no'
            elif change=='duplicate':a[1]['id']=a[0]['id']
            else:a.pop()
            self.assertEqual(self.save('p1',v,a).status_code,422,change)
        self.assertEqual(self.save('p1',v,v['activities'],origin='http://example.invalid').status_code,403)
        self.assertEqual(self.view('p1')['revision'],0)

    def test_participant_visibility_and_isolation(self):
        self.setup_portal()
        cookie=self.activate('p1')
        v=self.view('p1');a=copy.deepcopy(v['activities'])
        a[1]['enabled']=False
        a[0]['instructions']=['Private instruction for p1']
        a[0]['evaluations']=['appsec-evaluation','appsec-report']
        self.assertEqual(self.save('p1',v,a).status_code,200)
        r=self.portal.get(self.path('p1','activities'))
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(len(r.json()['activities']),1)
        activity=r.json()['activities'][0]
        self.assertEqual(activity['instructions'],['Private instruction for p1'])
        self.assertEqual([e['id'] for e in activity['evaluations']],['appsec-evaluation'])
        self.assertNotIn('expected_token',r.json())
        self.assertNotIn('catalogue_activities',r.json())
        self.assertEqual(self.portal.get(self.path('p2','activities'),headers={'Cookie':'ghde_participant_v2='+cookie}).status_code,401)
        self.assertEqual(self.portal.post(self.path('p1','activities'),json={}).status_code,405)
        self.assertIn('participant-activities',(self.portal.get(f'/participant/s/{self.s["p1"]}/')).text)

    def test_catalogue_revision_change_never_silently_replaces_override(self):
        v=self.view('p1');a=copy.deepcopy(v['activities'])
        a[0]['title']='Custom A'
        self.assertEqual(self.save('p1',v,a).status_code,200)
        path=self.root/'labs'/LAB/'pedagogy.yaml'
        manifest=yaml.safe_load(path.read_text(encoding='utf-8'))
        manifest['pedagogy_version']='2.0'
        manifest['activities'][0]['title']='New default'
        path.write_text(yaml.safe_dump(manifest,allow_unicode=True),encoding='utf-8')
        changed=self.view('p1')
        self.assertEqual(changed['status'],'catalogue_changed')
        self.assertEqual(changed['activities'][0]['title'],'Custom A')
        self.assertEqual(self.view('p2')['activities'][0]['title'],'New default')
        manifest['activities'].pop()
        path.write_text(yaml.safe_dump(manifest,allow_unicode=True),encoding='utf-8')
        changed=self.view('p1')
        self.assertEqual(changed['status'],'reset_required')
        self.assertEqual(self.save('p1',changed,None).status_code,200)

    def test_coding_activity_additive_catalogue_and_assignment(self):
        sid=self.s['p1']
        path=self.root/'labs'/LAB/'pedagogy.yaml'
        new_manifest=path.read_text(encoding='utf-8')
        old=yaml.safe_load(new_manifest)
        old['activities']=[a for a in old['activities'] if a['id']!='APPSEC-TP03']
        old['pedagogy_version']='1.0.0'
        path.write_text(yaml.safe_dump(old,allow_unicode=True),encoding='utf-8')
        before=self.view('p1')
        custom=copy.deepcopy(before['activities'])
        custom[0]['instructions']=['Keep this existing custom instruction']
        custom[1]['enabled']=False
        self.assertEqual(self.save('p1',before,custom).status_code,200)
        engine=EvaluationEngine(self.learning)
        rule=engine.session_rule(sid,'appsec-evaluation')['context_token']
        path.write_text(new_manifest,encoding='utf-8')
        upgraded=self.view('p1')
        self.assertEqual(upgraded['status'],'catalogue_changed')
        self.assertEqual(upgraded['revision'],1)
        self.assertEqual(upgraded['activities'][:2],custom)
        self.assertEqual(upgraded['activities'][2]['id'],'APPSEC-TP03')
        service=PedagogyService(self.learning)
        self.assertEqual([a['id'] for a in service.view(sid,participant=True)['activities']],['APPSEC-TP01'])
        # Explicitly configured Coding content avoids runtime discovery in fixture.
        from ghde_labs.learning.evaluation.evaluators.juice_shop_coding import EVALUATION_ID
        coding=engine.session_rule(sid,EVALUATION_ID)
        cfg=coding['configuration']
        settings={k:cfg[k] for k in ('challenges','default_difficulties','scoring','passing_threshold')}
        settings['challenges']=[{'id':'test-objective'}]
        engine.configure_session(sid,{'expected_token':coding['token'],'settings':settings},EVALUATION_ID)
        select=engine.session_selection(sid)
        engine.configure_selection(sid,{'expected_token':select['token'],'evaluation_ids':['appsec-evaluation',EVALUATION_ID]})
        participant=service.view(sid,participant=True)
        self.assertEqual([a['id'] for a in participant['activities']],['APPSEC-TP01','APPSEC-TP03'])
        self.assertEqual(participant['activities'][1]['evaluations'][0]['id'],EVALUATION_ID)
        self.assertEqual(participant['activities'][1]['deliverables'],[])
        self.setup_portal();self.activate('p1')
        response=self.portal.get(self.path('p1','activities'))
        self.assertEqual(response.status_code,200)
        self.assertEqual([a['id'] for a in response.json()['activities']],['APPSEC-TP01','APPSEC-TP03'])
        self.assertNotIn('APPSEC-TP03',[a['id'] for a in service.view(self.s['p2'],participant=True)['activities']])
        self.assertEqual(engine.session_rule(sid,'appsec-evaluation')['context_token'],rule)
        # Dashboard edits apply independently of evaluator activation.
        updated=self.view('p1');activities=copy.deepcopy(updated['activities'])
        activities[2]['enabled']=False
        self.assertEqual(self.save('p1',updated,activities).status_code,200)
        self.assertNotIn('APPSEC-TP03',[a['id'] for a in service.view(sid,participant=True)['activities']])
        self.assertTrue(next(c for c in engine.session_selection(sid)['evaluators'] if c['id']==EVALUATION_ID)['enabled'])
        updated=self.view('p1');activities=copy.deepcopy(updated['activities'])
        activities[2]['enabled']=True
        self.assertEqual(self.save('p1',updated,activities).status_code,200)
        from ghde_labs.learning import assignments
        from ghde_labs.models import SessionState
        self.learning.sessions.update_session(sid,SessionState.NEW,{})
        with engine.store.transaction() as db:
            row=engine.store.session(db,sid);old=assignments.current(db,row)
            config=old['configuration'];config['juice-shop']={'mode':'selected','keys':['test-objective']}
            assignments.change(db,row,{'mode':'autonomous','configuration':config,'account':old['account']})
        self.assertNotIn('APPSEC-TP03',[a['id'] for a in service.view(sid,participant=True)['activities']])

    def test_archive_independent_content_and_safe_html(self):
        v=self.view('p1');a=copy.deepcopy(v['activities'])
        a[0]['instructions']=['<script>sample</script>']
        self.assertEqual(self.save('p1',v,a).status_code,200)
        r=self.post('/archive/pedagogical/export','learning-pedagogical-archive-export',
                    {**self.selection('p1'),'contents':['activities']})
        self.assertEqual(r.status_code,200,r.text if r.status_code!=200 else '')
        with ZipFile(io.BytesIO(r.content)) as z:
            p='participants/p1/'
            data=json.loads(z.read(p+'activities.json'))
            self.assertEqual(data['effective']['activities'][0]['instructions'],a[0]['instructions'])
            self.assertEqual(len(data['revisions']),1)
            html=z.read(p+'activities.html').decode()
            self.assertIn('&lt;script&gt;sample&lt;/script&gt;',html)
            self.assertNotIn('<script>sample</script>',html)
            self.assertIn('activities.html',z.read(p+'index.html').decode())

    def test_optional_manifest_and_invalid_version(self):
        path=self.root/'labs'/LAB/'pedagogy.yaml'
        manifest=yaml.safe_load(path.read_text(encoding='utf-8'))
        manifest['lab_version']='other'
        path.write_text(yaml.safe_dump(manifest,allow_unicode=True),encoding='utf-8')
        self.assertRaises(ValidationError,PedagogyCatalog(self.root).get,LAB)
        path.unlink()
        self.assertFalse(self.view('p1')['supported'])
