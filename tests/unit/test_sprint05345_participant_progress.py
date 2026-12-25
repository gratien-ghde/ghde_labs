"""Private, read-only participant dashboard over stored progress observations."""
import json
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

import test_sprint0522_learning_dashboard as fixture
import test_sprint0532_appsec_scope as appsec
from ghde_labs.deployment import Deployment
from ghde_labs.learning.appsec import default_profile
from ghde_labs.learning.collectors import Capture
from ghde_labs.validation import ValidationError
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
        self.assertIn('portal.js?v=054210',page.text)
        self.assertIn('review_requests.js?v=054210',page.text)
        self.assertNotIn('id="participant-review-requests"',page.text)
        self.assertIn('portal.css?v=054210',page.text)
        self.assertIn('progress-refresh',page.text)
        self.assertEqual(self.request('p1').headers['cache-control'],'no-store')

    def test_participant_layout(self):
        self.setup_portal();self.activate('p1')
        page=self.portal.get(f'/participant/s/{self.s["p1"]}/')
        html=page.text
        self.assertIn('id="participant-navigation" class="participant-sidebar" hidden',html)
        self.assertLess(html.index('id="participant-navigation"'),html.index('id="environment-heading"'))
        self.assertLess(html.index('id="environment-heading"'),html.index('id="view-pathway"'))
        for key, label, heading in (('pathway','Parcours','pathway-heading'),
                                    ('applications','Applications','applications-heading'),
                                    ('progress','Progression','progress-heading'),
                                    ('grades','Évaluation','evaluation-heading'),
                                    ('files','Mes fichiers','files-heading')):
            button=html.split(f'data-participant-view="{key}" aria-controls="view-{key}">',1)[1].split('</button>',1)[0]
            self.assertIn(f'<span>{label}</span>',button)
            self.assertIn('<svg class="nav-icon"',button)
            self.assertIn('aria-hidden="true" focusable="false"',button)
            self.assertIn(f'id="view-{key}" class="participant-view" aria-labelledby="{heading}" hidden',html)
        self.assertLess(html.index('id="view-grades"'),html.index('id="evaluation-results"'))
        self.assertNotIn('id="participant-review-requests"',html)
        self.assertIn('Mes applications',html)
        self.assertIn('transfers.js?v=05425',html)
        self.assertIn('id="workspace-restore"',html)
        self.assertIn('Mon évaluation',html)
        self.assertNotIn('Mes notes',html)
        self.assertLess(html.index('id="session-state"'),html.index('</header>'))
        self.assertEqual(html.count('id="session-state"'),1)
        self.assertIn('id="session-state" class="session-state" role="status" hidden',html)
        self.assertLess(html.index('id="pathway-heading"'),html.index('id="assigned-appsec"'))
        self.assertLess(html.index('id="progress-heading"'),html.index('id="participant-progress"'))
        self.assertLess(html.index('id="evaluation-heading"'),html.index('id="participant-evaluation"'))
        self.assertIn('id="apps-empty"',html)
        self.assertIn('id="session" hidden',html)
        self.assertIn('navigation.js?v=05425',html)
        self.assertEqual(self.portal.get('/participant/static/navigation.js').status_code,200)
        css=self.portal.get('/participant/static/portal.css?v=054210').text
        self.assertIn('position: sticky',css)
        self.assertIn('.nav-icon',css)
        self.assertIn('.portal-content.is-connected',css)
        self.assertIn('.participant-nav button[aria-current="page"]',css)
        self.assertIn('@media (max-width: 480px)',css)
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


    def refresh(self, participant, *, origin=PORTAL, data=None, headers=None):
        return self.portal.post(self.path(participant,'progress/refresh'),
             json={} if data is None else data,
             headers={'Origin': origin, 'X-GHDE-Action':'participant-progress-refresh', **(headers or {})})

    def live_runtime(self):
        self.refresh_clock = 100
        self.access.progress_refresher.clock = lambda: self.refresh_clock
        self.access.progress_refresher.runtime_factory = lambda: self.runtime
        self.live_calls = []
        self.solved = set()
        def capture(session, spec, staging):
            self.live_calls.append(session.id)
            self.assertEqual((spec['type'],spec['service'],spec['port'],spec['path']),
                             ('api','juice-shop',3000,'/api/Challenges'))
            self.assertLessEqual(spec['timeout_seconds'],5)
            path = staging/'response.json'
            path.write_text(json.dumps({'status':'success','data':[
                {'key':k,'name':k,'category':'Example','difficulty':1,'solved':(session.id,k) in self.solved,
                 'description':'private solution'} for k in ('first','second')]}),encoding='utf-8')
            return Capture([path], {'container_id':'private runtime ID'})
        return patch.object(self.runtime,'capture',side_effect=capture)

    def test_live_refresh_updates_without_trainer_collection(self):
        self.configure('p1','first')
        self.configure('p2','second')
        self.setup_portal()
        self.activate('p1')
        self.activate('p2')
        with self.live_runtime():
            initial=self.refresh('p1').json()
            self.assertEqual(initial['source'],'live')
            self.assertEqual(initial['status'],'collected')
            self.assertEqual(initial['summary']['solved'],0)
            self.solved.add((self.s['p1'],'first'))
            # A rapid repeat is bounded, not presented as a fresh observation.
            self.assertEqual(self.refresh('p1').json()['status'],'busy')
            self.refresh_clock+=4
            updated=self.refresh('p1').json()
            other=self.refresh('p2').json()
            self.assertEqual(updated['summary']['solved'],1)
            self.assertEqual([x['key'] for x in updated['challenges']],['first'])
            self.assertEqual(other['summary']['solved'],0)
            self.assertEqual([x['key'] for x in other['challenges']],['second'])
            self.assertNotIn('private',json.dumps(updated))
            self.assertEqual(self.live_calls,[self.s['p1'],self.s['p1'],self.s['p2']])
        for person in ('p1','p2'):
            self.assertEqual(self.learning.list_attempts(self.s[person]),[])
            self.assertEqual(self.learning.repository.session_artifacts(self.s[person]),[])
            self.assertEqual(self.request(person).json()['status'],'not_collected')

    def test_evaluation_download_uses_valid_stored_observation_when_stopped(self):
        self.configure('p1','first')
        self.collect(appsec.JUICE,'p1')
        self.setup_portal();self.activate('p1')
        self.learning.sessions.update_session(self.s['p1'],SessionState.STOPPED,{})
        with patch.object(self.access.progress_refresher,'runtime_factory',side_effect=AssertionError('No live runtime while stopped')):
            r=self.portal.post(self.path('p1','evaluation/appsec-evaluation/data'),json={},
                    headers={'Origin':PORTAL,'X-GHDE-Action':'participant-evaluation-data-export'})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['source'],'stored')
        self.assertEqual([c['key'] for c in r.json()['challenges']],['first'])
        self.assertEqual(len(self.learning.list_attempts(self.s['p1'])),1)

    def test_live_refresh_preserves_teacher_snapshot(self):
        self.configure('p1','first')
        self.collect(appsec.JUICE,'p1')
        self.setup_portal();self.activate('p1')
        saved=self.request('p1').json()
        with self.live_runtime():
            self.assertEqual(self.refresh('p1').json()['summary']['solved'],0)
            self.assertEqual(self.request('p1').json(),saved)
            self.learning.sessions.update_session(self.s['p1'],SessionState.STOPPED,{})
            stopped=self.refresh('p1').json()
            self.assertEqual(stopped,{**saved,'source':'stored'})
            self.assertEqual(self.live_calls,[self.s['p1']])
        self.assertEqual(len(self.learning.list_attempts(self.s['p1'])),1)

    def test_live_refresh_authorization_and_no_runtime_for_inactive(self):
        self.configure('p1','first')
        self.configure('p2')
        self.setup_portal()
        with self.live_runtime():
            self.assertEqual(self.refresh('p1').status_code,401)
            a=self.activate('p1')
            self.assertEqual(self.refresh('other',headers={'Cookie':f'{COOKIE}={a}'}).status_code,401)
            self.assertEqual(self.refresh('p1',origin='http://attacker.test').status_code,403)
            self.assertEqual(self.refresh('p1',data={'session_id':self.s['other']}).status_code,422)
            self.activate('p2')
            self.assertEqual(self.refresh('p2').json()['status'],'not_assigned')
            self.activate('p3')
            self.assertEqual(self.refresh('p3').json()['status'],'not_running')
            self.access.revoke(self.s['p1'])
            self.assertEqual(self.refresh('p1').status_code,401)
            self.assertEqual(self.live_calls,[])

    def test_live_refresh_rejects_stale_assignment_and_sanitizes_errors(self):
        self.configure('p1','first')
        self.setup_portal();self.activate('p1')
        with self.live_runtime():
            capture=self.runtime.capture.side_effect
            def change(*args):
                result=capture(*args)
                self.configure('p1','second')
                return result
            self.runtime.capture.side_effect=change
            result=self.refresh('p1').json()
            self.assertEqual(result['status'],'definition_changed')
            self.assertNotIn('summary',result)
            self.refresh_clock+=4
            self.runtime.capture.side_effect=ValidationError('private runtime path')
            result=self.refresh('p1').json()
            self.assertEqual(result['status'],'unavailable')
            self.assertNotIn('private',json.dumps(result))
            self.assertNotIn('summary',result)
            self.refresh_clock+=4
            self.runtime.capture.side_effect=capture
            with self.learning.sessions.operation_lock():
                self.assertEqual(self.refresh('p1').json()['status'],'busy')
            self.assertEqual(self.refresh('p1').json()['status'],'collected')

    def test_live_refresh_checks_access_after_runtime(self):
        self.configure('p1','first')
        self.setup_portal();self.activate('p1')
        with self.live_runtime():
            capture=self.runtime.capture.side_effect
            def revoke(*args):
                result=capture(*args)
                self.access.revoke(self.s['p1'])
                return result
            self.runtime.capture.side_effect=revoke
            self.assertEqual(self.refresh('p1').status_code,401)
