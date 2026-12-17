"""Local portal access boundary, actual SQLite, simulated session runtime."""
import shutil
import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from ghde_labs.application.participant_access import ParticipantAccess, AccessDenied
from ghde_labs.infrastructure.adapters.participant_access import SQLiteParticipantAccessAdapter
from ghde_labs.models import SessionState
from ghde_labs.storage import SessionRepository
from ghde_labs.web.app import create_app
from ghde_labs.web.participant_app import create_participant_app, COOKIE
from ghde_labs.wiring import build_dashboard_queries, build_group_management

ROOT = Path(__file__).resolve().parents[2]
ADMIN = 'http://127.0.0.1:8765'
PORTAL = 'http://localhost:8766'
BASE = '/api/v1/participant-access'
P = '/participant/api/'

def scoped(sid): return f'/participant/s/{sid}/api/'


class FakeSessions:
    def __init__(self): self.calls = []
    def inspect(self, sid):
        self.calls.append(sid)
        return {'access':[{'service':'webgoat','container_port':8080,'type':'web','url':'http://127.0.0.1:50001/WebGoat/login'},
                          {'service':'bad','container_port':80,'type':'web','url':'http://example.org/' }]}


class ParticipantPortalTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); root=Path(tmp.name)
        for folder in ('schemas','labs','config'): shutil.copytree(ROOT/folder,root/folder)
        groups=build_group_management(root);groups.create({'id':'demo','name':'Demo'})
        for user in ('p1','p2'): groups.add_participant('demo',{'id':user,'display_name':user,'labs':['GHDE-APPSEC-001']})
        self.repo=SessionRepository(root/'runtime/ghde-labs.sqlite3')
        self.a,self.b=[s.id for s in self.repo.list_sessions()]
        self.p=scoped(self.a)
        self.adapter=SQLiteParticipantAccessAdapter(self.repo.path);self.fake=FakeSessions();self.now=1700000000
        self.svc=ParticipantAccess(self.adapter,self.fake,lambda:self.now)
        self.admin=TestClient(create_app(build_dashboard_queries(root),participant_access=self.svc),base_url=ADMIN)
        self.portal=TestClient(create_participant_app(self.svc),base_url=PORTAL)
        self.addCleanup(self.admin.close);self.addCleanup(self.portal.close)
    def issue(self,sid=None,replace=False,hours=168):
        return self.admin.post(f'{BASE}/{sid or self.a}/issue',json={'hours':hours,'replace':replace},headers={'Origin':ADMIN,'X-GHDE-Action':'access-issue'})
    def activate(self,token):
        return self.portal.post(self.p+'activate',json={'token':token},headers={'Origin':PORTAL,'X-GHDE-Action':'participant-activate'})
    def token(self,r):
        self.assertEqual(r.status_code,201,r.text);return r.json()['invitation_url'].split('#')[1]
    def test_separate_apps_and_private_admin(self):
        self.assertEqual(self.admin.get('/participant-access').status_code,200)
        self.assertEqual(self.portal.get('/participant/').status_code,200)
        self.assertEqual(self.portal.get('/participant/static/portal.css').status_code,200)
        self.assertEqual(self.portal.get(BASE).status_code,404)
        self.assertEqual(self.portal.get('/api/v1/sessions').status_code,404)
        self.assertEqual(self.portal.get(self.p+'session').status_code,401)
        self.assertEqual(self.portal.get(P+'session').status_code,401)
        self.assertEqual(self.portal.get('/participant/',headers={'Host':'evil.test'}).status_code,400)
    def test_single_use_and_cookie(self):
        t=self.token(self.issue()); response=self.activate(t)
        self.assertEqual(response.status_code,200); cookie=response.headers['set-cookie']
        for part in ('HttpOnly','SameSite=strict',f'Path=/participant/s/{self.a}/'): self.assertIn(part,cookie)
        self.assertEqual(self.activate(t).status_code,401)
        self.assertEqual(self.portal.get(self.p+'session').json()['display_name'],'p1')
    def test_invite_hash_only_and_listing(self):
        t=self.token(self.issue()); self.assertNotIn(t,self.admin.get(BASE).text)
        self.assertEqual(self.activate(t).status_code,200)
        auth=self.portal.cookies.get(COOKIE)
        with self.repo.connect() as db:
            row=dict(db.execute('SELECT * FROM participant_access_v1').fetchone())
        self.assertNotIn(t,str(row));self.assertNotIn(auth,str(row));self.assertEqual(len(row['invite_hash']),64)
    def test_authorised_session_live_links_only(self):
        self.repo.update_session(self.a,SessionState.RUNNING,{})
        self.repo.update_session(self.b,SessionState.RUNNING,{})
        self.activate(self.token(self.issue())); data=self.portal.get(self.p+'session').json()
        self.assertEqual(data['session_id'],self.a);self.assertEqual(self.fake.calls,[self.a]);self.assertEqual(len(data['access']),1)
        self.assertIn('/WebGoat/login',data['access'][0]['url']); self.assertNotIn('last_error',data)
        self.repo.update_session(self.a,SessionState.STOPPED,{})
        self.assertEqual(self.portal.get(self.p+'session').json()['access'],[])
    def test_expiry(self):
        t=self.token(self.issue(hours=1));self.now+=3600;self.assertEqual(self.activate(t).status_code,401)
        t=self.token(self.issue(hours=2));self.activate(t);self.now+=7200;self.assertEqual(self.portal.get(self.p+'session').status_code,401)
    def test_invitation_expiry_before_grant(self):
        t=self.token(self.issue());self.now+=86400;self.assertEqual(self.activate(t).status_code,401)
    def test_revoke_and_renew(self):
        self.activate(self.token(self.issue()));self.assertEqual(self.issue().status_code,409)
        t=self.token(self.issue(replace=True));self.assertEqual(self.portal.get(self.p+'session').status_code,401)
        self.assertEqual(self.activate(t).status_code,200)
        r=self.admin.post(f'{BASE}/{self.a}/revoke',json={'confirm_session_id':self.a},headers={'Origin':ADMIN,'X-GHDE-Action':'access-revoke'})
        self.assertEqual(r.status_code,200);self.assertEqual(self.portal.get(self.p+'session').status_code,401)
        self.assertEqual(self.repo.get_session(self.a).state,SessionState.NEW)
    def test_logout_invalidates_cookie_server_side(self):
        self.activate(self.token(self.issue())); cookie=self.portal.cookies.get(COOKIE)
        self.assertEqual(self.portal.post(self.p+'logout',json={},headers={'Origin':PORTAL,'X-GHDE-Action':'participant-logout'}).status_code,200)
        self.assertEqual(self.portal.get(self.p+'session',headers={'Cookie':f'{COOKIE}={cookie}'}).status_code,401)
    def test_write_guard_validation(self):
        self.assertEqual(self.admin.post(f'{BASE}/{self.a}/issue',json={'hours':1}).status_code,403)
        self.assertEqual(self.issue(hours=0).status_code,422);self.assertEqual(self.issue(hours=True).status_code,422)
        self.assertEqual(self.issue(sid='bad').status_code,404)
        t=self.token(self.issue());self.assertEqual(self.portal.post(self.p+'activate',json={'token':t},headers={'Origin':ADMIN,'X-GHDE-Action':'participant-activate'}).status_code,403)
        self.assertEqual(self.activate(t).status_code,200)
    def test_concurrent_activation_only_one_wins(self):
        t=self.token(self.issue())
        def attempt(_):
            try:self.svc.activate(t);return True
            except AccessDenied:return False
        with ThreadPoolExecutor(max_workers=2) as pool: self.assertEqual(sum(pool.map(attempt,range(2))),1)
    def test_persistence(self):
        t=self.token(self.issue());self.activate(t);cookie=self.portal.cookies.get(COOKIE)
        other=ParticipantAccess(SQLiteParticipantAccessAdapter(self.repo.path),self.fake,lambda:self.now)
        self.assertEqual(other.portal(cookie)['session_id'],self.a)


    def test_two_sessions_same_browser_are_path_scoped(self):
        for sid in (self.a,self.b): self.repo.update_session(sid,SessionState.RUNNING,{})
        invite=self.issue()
        self.assertIn(f'/participant/s/{self.a}/#',invite.json()['invitation_url'])
        self.assertEqual(self.activate(self.token(invite)).status_code,200)
        cookie_a=self.portal.cookies.get(COOKIE,path=f'/participant/s/{self.a}/')
        token_b=self.token(self.issue(sid=self.b))
        # A P2 invitation pasted into P1's path is refused without consuming it.
        self.assertEqual(self.activate(token_b).status_code,401)
        self.assertEqual(self.portal.post(scoped(self.b)+'activate',json={'token':token_b},headers={'Origin':PORTAL,'X-GHDE-Action':'participant-activate'}).status_code,200)
        self.assertEqual(self.portal.get(self.p+'session').json()['participant_id'],'p1')
        self.assertEqual(self.portal.get(scoped(self.b)+'session').json()['participant_id'],'p2')
        self.assertEqual(self.portal.get(scoped(self.b)+'session',headers={'Cookie':f'{COOKIE}={cookie_a}'}).status_code,401)
        self.assertEqual(self.portal.get(P+'session').status_code,401)
        self.assertEqual(self.portal.post(self.p+'logout',json={},headers={'Origin':PORTAL,'X-GHDE-Action':'participant-logout'}).status_code,200)
        self.assertEqual(self.portal.get(self.p+'session').status_code,401)
        self.assertEqual(self.portal.get(scoped(self.b)+'session').json()['participant_id'],'p2')

    def test_legacy_unused_invitation_migrates_to_scoped_path(self):
        t=self.token(self.issue())
        r=self.portal.post(P+'activate',json={'token':t},headers={'Origin':PORTAL,'X-GHDE-Action':'participant-activate'})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['path'],f'/participant/s/{self.a}/')
        self.assertEqual(self.portal.get(self.p+'session').json()['session_id'],self.a)
        self.assertEqual(self.portal.post(P+'launch',json={'endpoint':'000000000000'},headers={'Origin':PORTAL,'X-GHDE-Action':'gateway-launch'}).status_code,410)
