"""One assignment editor, current progress by provider and reference menu discovery."""
import json
import unittest
from unittest.mock import patch
import httpx
import test_sprint0522_learning_dashboard as fixture
import test_sprint0532_appsec_scope as appsec
from ghde_labs.learning.appsec import AppsecStore, default_profile, LAB
from ghde_labs.learning.webgoat import collect_webgoat, normalize_webgoat
from ghde_labs.learning.collectors import Capture
from ghde_labs.models import SessionState
from ghde_labs.validation import ValidationError

JUICE=appsec.JUICE
GOAT=appsec.GOAT
MENU=appsec.MENU
WG=appsec.WG
OVERVIEWS=appsec.OVERVIEWS
REF='/webgoat-catalogue/refresh'
SECRET='reference-account-secret'

class PedagogicalDashboardTests(unittest.TestCase):
    setUp=fixture.LearningDashboardTests.setUp
    finish=fixture.LearningDashboardTests.finish
    selection=fixture.LearningDashboardTests.selection
    post=fixture.LearningDashboardTests.post
    collect=appsec.AppsecScopeTests.collect
    capture=appsec.AppsecScopeTests.capture
    set_profile=appsec.AppsecScopeTests.set_profile
    group_post=appsec.AppsecScopeTests.group_post

    def summary(self):
        r=self.client.get(self.scope_path+'/pedagogical-progress')
        self.assertEqual(r.status_code,200,r.text)
        return r.json()['providers']

    def row(self,pid):
        r=self.client.get(self.scope_path)
        self.assertEqual(r.status_code,200,r.text)
        return next(r for r in r.json()['sessions'] if r['participant_id']==pid)

    def update(self,pid,value,rev=None,mode='instructor_led'):
        row=self.row(pid)
        return self.group_post('group1/learning-configurations','learning-configure',{
            'lab_id':LAB,'targets':[{'session_id':row['id'],'revision':row['learning']['revision'] if rev is None else rev}],
            'learning':{'mode':mode,'configuration':value,'account':{'webgoat_user':pid}}})

    def test_juice_only_and_active_aggregate(self):
        a=default_profile()
        a['juice-shop']=appsec.selected('first')
        a['webgoat']=appsec.selected('HttpBasics')
        self.set_profile('p1',a)
        b=default_profile()
        b['juice-shop']=appsec.selected('second')
        b['webgoat']={'mode':'none','keys':[]}
        self.set_profile('p2',b)
        self.collect(JUICE,'p1','p2')
        self.runtime.failure.add('p3')
        r=self.summary()
        self.assertEqual(set(r),{'juice-shop'})
        juice=r['juice-shop']['aggregate']
        self.assertEqual((juice['solved'],juice['available_count'],juice['observed_participants'],juice['assigned_participants']),(1,2,2,3))
        self.learning.sessions.update_session(self.s['p2'],SessionState.DESTROYED,{})
        uri=f'group1/assignments/{self.s["p2"]}/withdraw'
        self.assertEqual(self.group_post(uri,'lab-withdraw',{'confirm_session_id':self.s['p2']}).status_code,200)
        r=self.summary()['juice-shop']
        self.assertEqual(r['aggregate']['observed_participants'],1)
        self.assertEqual(r['aggregate']['available_count'],1)
        self.assertTrue(next(x for x in r['participants'] if x['participant_id']=='p2')['withdrawn'])
        self.assertFalse(self.row('p2')['learning']['editable'])

    def test_hot_edit_marks_old_observations_stale_and_preserves_history(self):
        a=default_profile();a['juice-shop']=appsec.selected('first');a['webgoat']=appsec.selected('HttpBasics')
        self.assertEqual(self.update('p1',a).status_code,200)
        self.collect(JUICE,'p1')
        old=next(x for x in self.summary()['juice-shop']['participants'] if x['participant_id']=='p1')
        cfg=self.row('p1')['learning'];self.assertTrue(cfg['editable'])
        a['juice-shop']=appsec.selected('second')
        self.assertEqual(self.update('p1',a,rev=cfg['revision']).status_code,200)
        self.assertEqual(self.update('p1',a,rev=cfg['revision']).status_code,409)
        self.assertEqual(self.row('p1')['state'],'RUNNING')
        view=self.summary()['juice-shop']
        current=next(x for x in view['participants'] if x['participant_id']=='p1')
        self.assertEqual(current['status'],'definition_changed')
        self.assertIsNone(current['summary']);self.assertEqual(view['aggregate']['observed_participants'],0)
        historical=self.client.get(f'{fixture.BASE}/sessions/{self.s["p1"]}/attempts/{old["attempt_id"]}/progress')
        self.assertEqual(historical.status_code,200)
        self.assertEqual(historical.json()['summary']['solved'],1)
        self.collect(JUICE,'p1')
        self.assertEqual(next(x for x in self.summary()['juice-shop']['participants'] if x['participant_id']=='p1')['summary']['solved'],0)

    def test_autonomous_lock_exposed_in_learning(self):
        a=default_profile();a['juice-shop']=appsec.selected('first');a['webgoat']=appsec.selected('HttpBasics')
        self.assertEqual(self.update('p3',a,mode='autonomous').status_code,200)
        self.assertTrue(self.row('p3')['learning']['editable'])
        self.learning.sessions.update_session(self.s['p3'],SessionState.RUNNING,{})
        self.assertTrue(self.row('p3')['learning']['locked'])
        self.assertFalse(self.row('p3')['learning']['editable'])
        self.assertEqual(self.update('p3',a).status_code,409)

    def test_obsolete_menu_and_credential_endpoints_removed(self):
        self.assertEqual(self.client.get(fixture.BASE+'/webgoat-catalogue/references').status_code,404)
        self.assertEqual(self.post(REF,'learning-webgoat-catalogue',{'session_id':self.s['p1'],'password':SECRET}).status_code,404)
        self.assertEqual(self.post('/collect','learning-collect',{**self.selection('p1'),'exercise_id':GOAT,
            'manifest_sha256':self.digest,'webgoat_passwords':{self.s['p1']:SECRET}}).status_code,422)
        self.assertEqual(self.learning.list_attempts(self.s['p1']),[])
        self.assertNotIn(SECRET,json.dumps(AppsecStore(self.learning.sessions).catalogue()))

    def test_shared_dialog_and_progress_view_rendered(self):
        for page in ('/groups','/learning'):
            html=self.client.get(page).text
            self.assertEqual(html.count('id="appsec-dialog"'),1)
            self.assertIn('assignment_dialog.js',html)
        # Sprint 05.4.2.10.2 removed the redundant technical panel but kept the collection actions.
        html=self.client.get('/learning').text
        self.assertNotIn('id="learning-pedagogical-panel"',html)
        self.assertIn('id="learning-group-collection"',html)
        self.assertIn('id="learning-pedagogical-actions"',html)
        js=self.client.get('/static/js/learning.js').text
        self.assertIn('GHDEAssignmentDialog.open',js)
        self.assertIn('/learning-configurations',js)
        self.assertIn('pedagogical-progress',js)
        self.assertIn('learning-artifacts-collapse',js)
        self.assertIn('syncCollectedArtifacts',js)
        self.assertIn('workspaceExpanded',js)
        self.assertIn('learning-workspace-collapse',js)
        self.assertIn('learning-operations-collapse',self.client.get('/learning').text)
        self.assertIn('learning-artifact-browser',self.client.get('/learning').text)
        self.assertIn('learning-attempts-collapse',js)
        self.assertIn('attemptExpanded',js)
        self.assertIn('learning-corrections-collapse',js)
        self.assertIn('correctionExpanded',js)
        self.assertIn('learning-deliveries-collapse',js)
        self.assertIn('deliveryExpanded',js)
        self.assertIn('Show challenges',js)
        self.assertIn('Hide challenges',js)
        self.assertIn('challengeToggle',js)
        self.assertIn('aria-expanded',js)
        self.assertIn('listing.open=false;',js)
        self.assertIn('learning.js?v=05429',self.client.get('/learning').text)
        self.assertIn('learning-evaluator-progress-panel',self.client.get('/learning').text)
        self.assertIn('learning-review-requests',self.client.get('/learning').text)
        self.assertIn('evaluation-requests-unread',self.client.get('/learning').text)
        # All existing controls are mounted exactly once, in the new views.
        import re
        from collections import Counter
        html=self.client.get('/learning').text
        ids=Counter(re.findall(r' id="([^"]+)"',html))
        self.assertFalse([key for key,count in ids.items() if count!=1])
        for page in ('requests','progress','evaluation','artifacts','archives'):
            self.assertIn('data-learning-nav="'+page+'"',html)
            self.assertIn('data-learning-view="'+page+'"',html)
        for key in ('learning-participant','learning-sessions','learning-workspace-collect','learning-collect',
                    'learning-release','learning-send-documents','learning-pedagogical-archive-export','learning-archive-import',
                    'learning-evaluation-history-export','learning-progress-export','learning-ops-refresh','learning-detail'):
            self.assertEqual(ids[key],1)
        for view in ('workspace','collected','exchange','operations'):
            self.assertIn('data-learning-artifact-view="'+view+'"',html)
        self.assertIn('learning-nav-request-count',html)
        self.assertNotIn('APPSEC-WEBGOAT-ASSIGNED',js)
        self.assertNotIn('<th>WebGoat lessons</th>',self.client.get('/learning').text)
        self.assertNotIn('webgoatCredentials',js)
        self.assertNotIn('id="webgoat-credentials"',self.client.get('/learning').text)
        self.assertNotIn('id="appsec-user"',self.client.get('/groups').text)

class WebGoatMenuOnlyTests(unittest.TestCase):
    def test_menu_only_does_not_read_assignment_progress(self):
        paths=[]
        def handle(req):
            paths.append(req.url.path)
            if req.url.path.endswith('/login') and req.method=='GET':
                return appsec.response(req,200,b'<form method="post"></form>','text/html')
            if req.url.path.endswith('/login'):return appsec.response(req,302,b'')
            if req.url.path.endswith('/lessonmenu.mvc'):return appsec.response(req,200,MENU)
            raise AssertionError('Discovery must not query overview: '+req.url.path)
        with httpx.Client(transport=httpx.MockTransport(handle),trust_env=False,follow_redirects=False) as client:
            catalogue=collect_webgoat(client,'http://127.0.0.1:12345',{**WG,'catalogue_only':True},SECRET)
        self.assertEqual(paths,['/WebGoat/login','/WebGoat/login','/WebGoat/service/lessonmenu.mvc'])
        self.assertEqual(catalogue['summary']['mode'],'catalogue')
        self.assertEqual(catalogue['summary']['available_count'],0)
        self.assertEqual(catalogue['summary']['unknown'],2)
        self.assertNotIn(SECRET,json.dumps(catalogue))
