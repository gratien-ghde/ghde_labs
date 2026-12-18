"""Private, read-only participant dashboard over stored progress observations."""
import json
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

import test_sprint0522_learning_dashboard as fixture
import test_sprint0532_appsec_scope as appsec
from ghde_labs.deployment import Deployment
from ghde_labs.learning.appsec import default_profile
from ghde_labs.web.participant_app import create_participant_app, COOKIE
from ghde_labs.wiring import build_participant_access, build_group_management
from ghde_labs.models import SessionState

PORTAL = 'http://localhost:8766'


class ParticipantProgressTests(unittest.TestCase):
    setUp = fixture.LearningDashboardTests.setUp
    finish = fixture.LearningDashboardTests.finish
    selection = fixture.LearningDashboardTests.selection
    post = fixture.LearningDashboardTests.post
    collect = appsec.AppsecScopeTests.collect
    capture = appsec.AppsecScopeTests.capture
    set_profile = appsec.AppsecScopeTests.set_profile
    group_post = appsec.AppsecScopeTests.group_post

    def setup_portal(self):
        self.access = build_participant_access(self.root, Deployment(mode="local").validate())
        self.portal = TestClient(create_participant_app(self.access), base_url=PORTAL)
        self.addCleanup(self.portal.close)

    def path(self, participant, action='progress'):
        return f'/participant/s/{self.s[participant]}/api/{action}'

    def activate(self, participant):
        invitation = self.access.issue(self.s[participant], 1)
        res = self.portal.post(self.path(participant,'activate'), json={'token': invitation['invitation_url'].split('#')[1]},
            headers={'Origin':PORTAL,'X-GHDE-Action':'participant-activate'})
        self.assertEqual(res.status_code,200,res.text)
        return self.portal.cookies.get(COOKIE,path=f'/participant/s/{self.s[participant]}/')

    def request(self, participant, **kw):
        return self.portal.get(self.path(participant),**kw)

    def configure(self, participant, *keys):
        profile=default_profile()
        profile['juice-shop']={'mode':'selected','keys':list(keys)} if keys else {'mode':'none','keys':[]}
        self.set_profile(participant,profile)

    def test_scoped_progress_and_no_runtime_or_collection(self):
        self.configure('p1','first')
        self.configure('p2','second')
        self.setup_portal()
        self.assertEqual(self.request('p1').status_code,401)
        a=self.activate('p1')
        self.assertEqual(self.request('p1').json()['status'],'not_collected')
        self.assertNotIn('summary',self.request('p1').json())
        self.collect(appsec.JUICE,'p1','p2')
        self.activate('p2')
        self.activate('other')
        with patch.object(self.access.sessions,'inspect',side_effect=AssertionError('No Docker inspection on progress reads')) as inspect:
            d1=self.request('p1').json()
            d2=self.request('p2').json()
            self.assertEqual(self.request('other').json()['status'],'not_collected')
            inspect.assert_not_called()
        self.assertEqual(d1['summary']['solved'],1)
        self.assertEqual(d2['summary']['solved'],0)
        self.assertEqual([x['key'] for x in d1['challenges']],['first'])
        self.assertEqual([x['key'] for x in d2['challenges']],['second'])
        self.assertEqual(set(d1),{'session_id','supported','provider','status','observed_at','summary','challenges'})
        self.assertNotIn('container_id',json.dumps(d1))
        self.assertNotIn('artifact_id',json.dumps(d1))
        self.assertEqual(self.request('p2',headers={'Cookie':f'{COOKIE}={a}'}).status_code,401)
        self.assertEqual(self.request('other',headers={'Cookie':f'{COOKIE}={a}'}).status_code,401)
        self.assertEqual(self.portal.get('/participant/api/progress').status_code,404)
        self.assertEqual(len(self.learning.list_attempts(self.s['p1'])),1)
        self.assertEqual(len(self.learning.list_attempts(self.s['p2'])),1)

    def test_configuration_change_stale_and_not_assigned(self):
        self.configure('p1','first')
        self.collect(appsec.JUICE,'p1')
        self.setup_portal();self.activate('p1')
        self.assertEqual(self.request('p1').json()['status'],'collected')
        self.configure('p1','second')
        data=self.request('p1').json()
        self.assertEqual(data['status'],'definition_changed')
        self.assertNotIn('challenges',data)
        self.configure('p1')
        self.assertEqual(self.request('p1').json()['status'],'not_assigned')

    def test_missing_objective_and_stop_and_revocation(self):
        self.configure('p1','first','missing')
        self.collect(appsec.JUICE,'p1')
        self.setup_portal();self.activate('p1')
        self.learning.sessions.update_session(self.s['p1'],SessionState.STOPPED,{})
        data=self.request('p1').json()
        self.assertEqual(data['summary']['missing'],1)
        self.assertEqual(data['summary']['available_count'],1)
        self.assertEqual(data['summary']['requested_count'],2)
        self.access.revoke(self.s['p1'])
        self.assertEqual(self.request('p1').status_code,401)

    def test_corrupt_evidence_is_not_disclosed(self):
        self.configure('p1','first')
        self.collect(appsec.JUICE,'p1')
        attempt=self.learning.list_attempts(self.s['p1'])[0]
        artifact=self.learning.detail(attempt['id'])['artifacts'][0]
        self.learning.artifacts._blob(artifact['id']).write_bytes(b'tampered')
        self.setup_portal();self.activate('p1')
        data=self.request('p1').json()
        self.assertEqual(data['status'],'unavailable')
        self.assertNotIn('summary',data)
        self.assertNotIn('error',data)

    def test_page_and_no_store(self):
        self.setup_portal();self.activate('p1')
        page=self.portal.get(f'/participant/s/{self.s["p1"]}/')
        self.assertIn('Ma progression',page.text)
        self.assertIn('portal.js?v=05.3.4.7',page.text)
        self.assertIn('portal.css?v=05.3.4.7',page.text)
        self.assertIn('progress-refresh',page.text)
        self.assertEqual(self.request('p1').headers['cache-control'],'no-store')

    def test_participant_layout(self):
        self.setup_portal();self.activate('p1')
        page=self.portal.get(f'/participant/s/{self.s["p1"]}/')
        html=page.text
        self.assertLess(html.index('id="environment-heading"'),html.index('class="participant-layout"'))
        self.assertLess(html.index('class="learning-column"'),html.index('id="pathway-heading"'))
        self.assertLess(html.index('id="pathway-heading"'),html.index('id="progress-heading"'))
        self.assertLess(html.index('id="progress-heading"'),html.index('<aside class="applications-column"'))
        self.assertIn('Mes applications',html)
        self.assertIn('id="apps-empty"',html)
        self.assertIn('id="session" hidden',html)
        css=self.portal.get('/participant/static/portal.css?v=05.3.4.7').text
        self.assertIn('grid-template-columns: minmax(0, 1fr) minmax(260px, 32%)',css)
        self.assertIn('@media (max-width: 820px)',css)
        self.assertIn('grid-template-columns: minmax(0, 1fr);',css)
        self.assertEqual(self.request('p1').json()['status'],'not_collected')

    def test_latest_failure_does_not_expose_previous_result_or_error(self):
        self.configure('p1','first')
        self.collect(appsec.JUICE,'p1')
        a=self.learning.start_attempt(self.s['p1'],appsec.JUICE)
        self.learning.record_event(a['id'],'collection.result',
            {'status':'failed','type':'progress','error':'private runtime path','artifact_ids':[]},
            source='runtime_collector:juice-progress')
        self.setup_portal();self.activate('p1')
        data=self.request('p1').json()
        self.assertEqual(data['status'],'failed')
        self.assertNotIn('summary',data)
        self.assertNotIn('private runtime path',json.dumps(data))

    def test_other_lab_and_expired_access(self):
        build_group_management(self.root).add_participant('group1',
            {'id':'p4','display_name':'P4','labs':['GHDE-OT-001']})
        self.s['p4']=next(x.id for x in self.learning.sessions.list_sessions() if x.participant_id=='p4')
        self.setup_portal();self.activate('p4')
        self.assertEqual(self.request('p4').json(),{'session_id':self.s['p4'],'supported':False})
        now=self.access.clock()
        self.access.clock=lambda: now+7200
        self.assertEqual(self.request('p4').status_code,401)
