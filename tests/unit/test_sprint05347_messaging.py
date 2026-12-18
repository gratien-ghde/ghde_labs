"""Trainer/participant messaging: real SQLite, two independent HTTP apps."""
from pathlib import Path
import tempfile
import shutil
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

from ghde_labs.deployment import Deployment
from ghde_labs.models import SessionState
from ghde_labs.storage import SessionRepository
from ghde_labs.web.app import create_app
from ghde_labs.web.participant_app import create_participant_app, COOKIE
from ghde_labs.wiring import build_dashboard_queries, build_group_management, build_participant_access, build_messaging

ROOT=Path(__file__).resolve().parents[2]
ADMIN='http://127.0.0.1:8765'
PORTAL='http://localhost:8766'
BASE='/api/v1/messages'
LAB='GHDE-APPSEC-001'

class MessagingTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        for folder in ('schemas','labs','config'):
            shutil.copytree(ROOT/folder,self.root/folder)
        self.groups=build_group_management(self.root)
        for g, people in [('group1',('p1','p2','p3')),('group2',('p1','other'))]:
            self.groups.create({'id':g,'name':g})
            for pid in people:self.groups.add_participant(g,{'id':pid,'display_name':pid.upper(),'labs':[LAB]})
        self.groups.assign('group1','p1',{'labs':['GHDE-OT-001']})
        self.repo=SessionRepository(self.root/'runtime/ghde-labs.sqlite3')
        self.s={(s.group_id,s.participant_id,s.lab_id):s.id for s in self.repo.list_sessions()}
        self.now=1800000000
        self.access=build_participant_access(self.root,Deployment(mode='local').validate())
        self.access.clock=lambda:self.now
        self.access.messaging.clock=lambda:self.now
        # Separate adapters mirror the independently launched dashboard and portal processes.
        self.messaging=build_messaging(self.root);self.messaging.clock=lambda:self.now
        self.admin=TestClient(create_app(build_dashboard_queries(self.root),groups=self.groups,messaging=self.messaging),base_url=ADMIN)
        self.portal=TestClient(create_participant_app(self.access),base_url=PORTAL)
        self.addCleanup(self.admin.close);self.addCleanup(self.portal.close)

    def sid(self,pid,gid='group1',lab=LAB):return self.s[gid,pid,lab]

    def activate(self,pid='p1',gid='group1',lab=LAB,replace=False):
        sid=self.sid(pid,gid,lab)
        invite=self.access.issue(sid,2,replace)
        r=self.portal.post(f'/participant/s/{sid}/api/activate',json={'token':invite['invitation_url'].split('#')[1]},
            headers={'Origin':PORTAL,'X-GHDE-Action':'participant-activate'})
        self.assertEqual(r.status_code,200,r.text)
        return self.portal.cookies.get(COOKIE,path=f'/participant/s/{sid}/')

    def participant(self,pid='p1',op='',channel='private',data=None,gid='group1',lab=LAB,**kwargs):
        path=f'/participant/s/{self.sid(pid,gid,lab)}/api/chat'+('/'+op if op else '')
        params={'channel':channel} if op else {}
        params.update(kwargs.pop('params',{}))
        if data is None:return self.portal.get(path,params=params,**kwargs)
        return self.portal.post(path,params=params,json=data,headers={'Origin':PORTAL,'X-GHDE-Action':'chat-'+op},**kwargs)

    def trainer(self,op='',channel='private',pid='p1',data=None,gid='group1',**kwargs):
        path=BASE+'/groups/'+gid+('/'+op if op else '')
        params={'channel':channel} if op in ('history','read','send') else {}
        if channel=='private' and op in ('history','read','send'):params['participant_id']=pid
        params.update(kwargs.pop('params',{}))
        if data is None:return self.admin.get(path,params=params,**kwargs)
        return self.admin.post(path,params=params,json=data,headers={'Origin':ADMIN,'X-GHDE-Action':'chat-'+op},**kwargs)

    def ok(self,r,status=200):
        self.assertEqual(r.status_code,status,r.text)
        return r.json()

    def texts(self,r):
        return [m['text'] for m in self.ok(r)['messages']]

    def test_isolation_and_cross_scope(self):
        self.assertEqual(self.participant().status_code,401)
        token=self.activate();self.activate('p2');self.activate('p1','group2');self.activate('other','group2')
        self.ok(self.trainer('send',data={'text':'private p1'}),201)
        self.ok(self.trainer('send',pid='p2',data={'text':'private p2'}),201)
        self.ok(self.trainer('send',channel='group',data={'text':'group one'}),201)
        self.ok(self.trainer('send',gid='group2',data={'text':'other membership p1'}),201)
        self.ok(self.trainer('send',gid='group2',channel='group',data={'text':'group two'}),201)
        self.assertEqual(self.texts(self.participant(op='history')),['private p1'])
        self.assertEqual(self.texts(self.participant('p2','history')),['private p2'])
        self.assertEqual(self.texts(self.participant(op='history',gid='group2')),['other membership p1'])
        self.assertEqual(self.texts(self.participant('other','history',gid='group2')),[])
        self.assertEqual(self.texts(self.participant('p2','history','group')),['group one'])
        self.assertEqual(self.texts(self.participant(op='history',channel='group',gid='group2')),['group two'])
        self.assertEqual(self.participant('p2','history',headers={'Cookie':COOKIE+'='+token}).status_code,401)
        # Query parameters cannot retarget the participant's authorisation.
        self.assertEqual(self.texts(self.participant(op='history',params={'participant_id':'p2','group_id':'group2'})),['private p1'])
        self.assertEqual(self.participant(op='send',data={'text':'spoof','participant_id':'p2'}).status_code,422)
        self.assertEqual(self.portal.get(BASE+'/summary').status_code,404)
        self.assertEqual(self.portal.get('/participant/api/chat').status_code,404)
        self.assertNotIn('private p2',self.participant().text)
        self.assertNotIn('participant_id',self.participant().text)

    def test_both_directions_unread_and_read_cursor(self):
        self.activate();self.activate('p2')
        msg=self.ok(self.participant(op='send',data={'text':'help'}),201)
        self.assertTrue(msg['mine'])
        self.assertEqual(self.ok(self.admin.get(BASE+'/summary'))['unread'],1)
        self.assertEqual(self.ok(self.participant())['unread'],0)
        self.assertEqual(self.ok(self.trainer('history'))['messages'][0]['mine'],False)
        self.assertEqual(self.ok(self.admin.get(BASE+'/summary'))['unread'],1) # GET is read only
        self.ok(self.trainer('read',data={'through':msg['id']}))
        self.assertEqual(self.ok(self.admin.get(BASE+'/summary'))['unread'],0)
        a=self.ok(self.trainer('send',data={'text':'reply'}),201)
        g=self.ok(self.participant('p2','send','group',{'text':'hello all'}),201)
        self.assertEqual(self.ok(self.participant())['unread'],2)
        self.assertEqual(self.ok(self.participant('p2'))['unread'],0)
        self.assertEqual(self.participant(op='read',data={'through':g['id']}).status_code,404)
        self.ok(self.participant(op='read',data={'through':a['id']}))
        self.assertEqual(self.ok(self.participant())['unread'],1)
        self.ok(self.participant(op='read',channel='group',data={'through':g['id']}))
        self.assertEqual(self.ok(self.participant())['unread'],0)
        # Trainer reads do not mark the same group message read for other members.
        self.ok(self.trainer('read',channel='group',data={'through':g['id']}))
        self.assertEqual(self.ok(self.admin.get(BASE+'/summary'))['unread'],0)

    def test_group_settings_and_validation(self):
        self.activate()
        self.assertEqual(self.ok(self.trainer('settings')),{'enabled':True,'private':True,'group':True})
        cfg={'enabled':True,'private':True,'group':False}
        self.ok(self.trainer('settings',data=cfg))
        self.assertEqual([x['channel'] for x in self.ok(self.participant())['conversations']],['private'])
        self.assertEqual(self.participant(op='send',channel='group',data={'text':'blocked'}).status_code,403)
        self.assertEqual(self.trainer('history',channel='group').status_code,403)
        self.ok(self.participant(op='send',data={'text':'hello'}),201)
        self.ok(self.trainer('settings',data=cfg|{'enabled':False}))
        self.assertEqual(self.ok(self.participant())['conversations'],[])
        self.assertEqual(self.ok(self.admin.get(BASE+'/summary'))['unread'],0)
        self.assertEqual(self.participant(op='history').status_code,403)
        self.ok(self.trainer('settings',data=cfg))
        self.assertEqual(self.texts(self.participant(op='history')),['hello'])
        self.assertEqual(self.trainer('settings',data=cfg|{'enabled':1}).status_code,422)
        self.assertEqual(self.trainer('history',pid='other').status_code,404)

    def test_reprovision_other_lab_revocation_and_expiry(self):
        self.activate();self.activate(lab='GHDE-OT-001')
        self.ok(self.participant(op='send',data={'text':'keep me'}),201)
        self.repo.update_session(self.sid('p1'),SessionState.DESTROYED,{})
        with patch.object(self.access.sessions,'inspect',side_effect=AssertionError('No Docker in messaging')):
            self.assertEqual(self.texts(self.participant(op='history')),['keep me'])
            self.assertEqual(self.texts(self.participant(op='history',lab='GHDE-OT-001')),['keep me'])
        self.access.revoke(self.sid('p1'))
        self.assertEqual(self.participant(op='history').status_code,401)
        self.assertEqual(self.texts(self.participant(op='history',lab='GHDE-OT-001')),['keep me'])
        self.activate(replace=True)
        self.assertEqual(self.texts(self.participant(op='history')),['keep me'])
        self.now+=7201
        self.assertEqual(self.participant(op='send',data={'text':'expired'}).status_code,401)

    def test_no_docker_no_cross_origin_and_text_limits(self):
        self.activate()
        sid=self.sid('p1');path=f'/participant/s/{sid}/api/chat/send?channel=private'
        self.assertEqual(self.portal.post(path,json={'text':'bad'},headers={'Origin':ADMIN,'X-GHDE-Action':'chat-send'}).status_code,403)
        self.assertEqual(self.admin.post(BASE+'/groups/group1/send?channel=group',json={'text':'bad'}).status_code,403)
        for text in ('',' '*10,'x'*2001,'a\u0000b'):
            self.assertEqual(self.participant(op='send',data={'text':text}).status_code,422)
        html='<script>alert(1)</script>\ntexte'
        self.ok(self.participant(op='send',data={'text':html}),201)
        self.assertEqual(self.texts(self.trainer('history')),[html])
        self.assertEqual(self.participant(op='history',params={'before':0}).status_code,422)
        self.assertEqual(self.participant(op='history').headers['cache-control'],'no-store')

    def test_pagination_rate_limit_and_monotonic_read(self):
        self.activate()
        for i in range(30):self.ok(self.trainer('send',data={'text':str(i)}),201)
        self.assertEqual(self.trainer('send',data={'text':'extra'}).status_code,429)
        for block in range(3):
            self.now+=61
            for i in range(30):self.ok(self.trainer('send',data={'text':f'{block}:{i}'}),201)
        data=self.ok(self.participant(op='history'))
        self.assertEqual(len(data['messages']),100);self.assertTrue(data['has_older'])
        older=self.ok(self.participant(op='history',params={'before':data['messages'][0]['id']}))
        self.assertEqual(len(older['messages']),20);self.assertFalse(older['has_older'])
        self.ok(self.participant(op='read',data={'through':data['messages'][-1]['id']}))
        self.ok(self.participant(op='read',data={'through':older['messages'][0]['id']}))
        self.assertEqual(self.ok(self.participant())['unread'],0)

    def test_archived_identity_not_reusable(self):
        self.activate('p3')
        self.ok(self.participant('p3','send',data={'text':'history'}),201)
        self.groups.remove_participant('group1','p3')
        self.assertEqual(self.participant('p3','history').status_code,401)
        self.assertEqual(self.trainer('history',pid='p3').status_code,404)
        self.groups.create({'id':'empty','name':'Empty'})
        self.groups.add_participant('empty',{'id':'p5','display_name':'P5','labs':[]})
        self.ok(self.trainer('send',gid='empty',pid='p5',data={'text':'history before lab'}),201)
        self.groups.remove_participant('empty','p5')
        self.groups.delete('empty')
        with self.repo.connect() as db:
            self.assertTrue(db.execute("SELECT 1 FROM archived_memberships WHERE group_id='empty' AND participant_id='p5'").fetchone())
            self.assertTrue(db.execute("SELECT 1 FROM archived_groups WHERE group_id='empty'").fetchone())
            self.assertTrue(db.execute("SELECT 1 FROM chat_v1_messages WHERE group_id='empty'").fetchone())

    def test_pages_and_assets(self):
        self.assertIn('href="/messages"',self.admin.get('/').text)
        self.assertIn('messages-unread',self.admin.get('/').text)
        self.assertIn('trainer-chat',self.admin.get('/messages').text)
        self.assertIn('chat-settings-form',self.admin.get('/groups').text)
        self.assertIn('participant-chat-window',self.portal.get('/participant/').text)
        self.assertEqual(self.portal.get('/participant/static/chat.js').status_code,200)
        self.assertEqual(self.admin.get('/static/participant/chat.js').status_code,200)
