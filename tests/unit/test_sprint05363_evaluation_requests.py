"""Review requests are session-scoped, immutable submissions and independent of grades."""
import io
import json
import unittest
from zipfile import ZipFile

import test_sprint05362_manual_interim as previous
import test_sprint0522_learning_dashboard as fixture
from test_sprint05345_participant_progress import PORTAL
from ghde_labs.models import SessionState
from ghde_labs.web.participant_app import COOKIE

REPORT=previous.REPORT
JUICE=previous.JUICE
LAB=previous.LAB
BASE='/api/v1/evaluation/requests'


class ReviewRequestTests(unittest.TestCase):
    setUp=previous.ManualCompleteInterimTests.setUp
    finish=previous.ManualCompleteInterimTests.finish
    selection=previous.ManualCompleteInterimTests.selection
    configure=previous.ManualCompleteInterimTests.configure
    choose=previous.ManualCompleteInterimTests.choose
    run_eval=previous.ManualCompleteInterimTests.run_eval
    post_eval=previous.ManualCompleteInterimTests.post_eval
    transition=previous.ManualCompleteInterimTests.transition
    publish=previous.ManualCompleteInterimTests.publish
    scope=previous.ManualCompleteInterimTests.scope
    capture=previous.ManualCompleteInterimTests.capture
    result=previous.ManualCompleteInterimTests.result
    grade=previous.ManualCompleteInterimTests.grade
    group_post=previous.ManualCompleteInterimTests.group_post
    set_profile=previous.ManualCompleteInterimTests.set_profile
    setup_portal=previous.ManualCompleteInterimTests.setup_portal
    activate=previous.ManualCompleteInterimTests.activate
    path=previous.ManualCompleteInterimTests.path
    engine=previous.ManualCompleteInterimTests.engine
    post=previous.ManualCompleteInterimTests.post
    prepare=previous.ManualCompleteInterimTests.prepare
    grading=previous.ManualCompleteInterimTests.grading
    publish_interim=previous.ManualCompleteInterimTests.publish_interim

    def start(self):
        sid=self.prepare()
        self.setup_portal()
        self.access.evaluation_requests.collection_factory=lambda:self.collection
        self.activate('p1')
        return sid

    def portal_view(self,p='p1'):
        r=self.portal.get(self.path(p,'evaluation-requests'))
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def payload(self, snapshot=False, *indices):
        cfg=self.portal_view()['evaluators'][0]
        return {'evaluation_id':cfg['id'],'context_token':cfg['context_token'],
                'criterion_ids':[cfg['criteria'][i]['id'] for i in indices or (0,)],
                'comment':'Please review <my report>','snapshot':snapshot}

    def send(self,data,p='p1',origin=PORTAL):
        return self.portal.post(self.path(p,'evaluation-requests'),json=data,
            headers={'Origin':origin,'X-GHDE-Action':'participant-evaluation-request'})

    def action(self,rid,action, data=None,p='p1'):
        return self.client.post(BASE+'/'+self.s[p]+'/'+rid+'/'+action,json=data or {},
            headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'evaluation-request-'+action})

    def test_request_review_publish_then_complete_and_re_evaluate(self):
        sid=self.start()
        self.assertEqual(self.portal_view()['evaluators'][0]['id'],REPORT)
        self.assertFalse(self.portal_view()['evaluators'][0]['criteria'][0]['assessed'])
        body=self.payload(False,0,1)
        res=self.send(body);self.assertEqual(res.status_code,201,res.text)
        req=res.json();rid=req['id']
        self.assertNotIn('baseline_number',req)
        self.assertEqual(req['status'],'pending')
        self.assertEqual(self.send(body).status_code,422)
        self.assertEqual(self.client.get(BASE+'/summary').json()['pending'],1)
        self.assertEqual(self.action(rid,'complete').status_code,422)
        self.assertEqual(self.action(rid,'review').json()['status'],'reviewing')
        first=self.grade(points=[15,None,None,None])
        self.assertEqual(self.action(rid,'complete').status_code,422)
        self.assertEqual(self.transition('p1',first['id'],'publish-partial',confirmed=True,feedback='Interim').status_code,200)
        self.assertEqual(self.action(rid,'complete').status_code,422)
        second=self.grade(points=[20,25,None,None])
        self.assertEqual(self.transition('p1',second['id'],'publish-partial',confirmed=True,feedback='Interim').status_code,200)
        self.assertTrue(self.client.get(BASE).json()['requests'][0]['can_complete'])
        detail=self.client.get('/api/v1/learning/sessions/'+sid)
        self.assertEqual(detail.status_code,200)
        attached=next(r for r in detail.json()['review_requests'] if r['id']==rid)
        self.assertEqual(attached['evaluation_id'],REPORT)
        self.assertTrue(attached['can_complete'])
        self.assertEqual(attached['published_version'],second['number'])
        done=self.action(rid,'complete');self.assertEqual(done.status_code,200,done.text)
        self.assertEqual(done.json()['result_id'],second['id'])
        attached=next(r for r in self.client.get('/api/v1/learning/sessions/'+sid).json()['review_requests'] if r['id']==rid)
        self.assertEqual(attached['status'],'completed')
        self.assertFalse(attached['can_complete'])
        self.assertEqual(self.client.get(BASE+'/summary').json()['pending'],0)
        self.assertEqual(self.portal_view()['requests'][0]['status'],'completed')
        self.assertTrue(self.portal_view()['evaluators'][0]['criteria'][0]['assessed'])
        self.assertTrue(self.portal_view()['evaluators'][0]['can_request'])
        self.assertEqual(self.send(self.payload()).status_code,201)
        final=self.grade(points=[25,25,25,10]);self.publish('p1',final)
        q=self.portal_view();self.assertEqual(q['evaluators'][0]['reason'],'final')
        self.assertEqual(q['requests'][0]['status'],'pending')
        self.assertEqual(self.action(q['requests'][0]['id'],'complete').status_code,200)
        self.assertEqual(self.send(self.payload()).status_code,422)

    def test_authorization_and_stale_context(self):
        sid=self.start()
        body=self.payload()
        self.assertEqual(self.send({**body,'evaluation_id':JUICE}).status_code,422)
        self.assertEqual(self.send({**body,'criterion_ids':['unknown']}).status_code,422)
        self.assertEqual(self.send({**body,'snapshot':True,'path':'/etc'}).status_code,422)
        self.assertEqual(self.send(body,origin='http://wrong.test').status_code,403)
        self.assertEqual(self.send(body,p='p2').status_code,401)
        self.choose('p2',REPORT);self.activate('p2')
        self.assertEqual(self.portal_view('p2')['requests'],[])
        # Even if the same rubric yields the same context token, the authenticated session owns any new request.
        other=self.send(body,p='p2');self.assertEqual(other.status_code,201,other.text)
        self.assertEqual(other.json()['session_id'],self.s['p2'])
        self.assertEqual(self.portal_view()['requests'],[])
        r=self.send(body);self.assertEqual(r.status_code,201,r.text)
        rid=r.json()['id']
        self.assertEqual(self.action(rid,'review',p='p2').status_code,422)
        cancel=self.path('p2','evaluation-requests')+'/'+rid+'/cancel'
        self.assertEqual(self.portal.post(cancel,json={'reason':'wrong session'},headers={
            'Origin':PORTAL,'X-GHDE-Action':'participant-evaluation-request-cancel'}).status_code,422)
        self.choose('p1',JUICE)
        self.assertFalse(next(r for r in self.client.get(BASE).json()['requests'] if r['id']==rid)['current'])
        self.assertEqual(self.action(rid,'review').status_code,422)
        self.assertEqual(self.action(rid,'cancel',{'reason':'Rubric changed'}).status_code,200)
        self.assertEqual(self.portal_view()['requests'][0]['resolution'],'Rubric changed')
        self.access.revoke(sid)
        self.assertEqual(self.portal.get(self.path('p1','evaluation-requests')).status_code,401)

    def test_snapshot_pinned_and_readable_history(self):
        sid=self.start()
        body=self.payload(True)
        r=self.send(body);self.assertEqual(r.status_code,201,r.text)
        item=r.json();self.assertTrue(item['has_snapshot'])
        self.assertNotIn('artifact_id',item)
        self.assertEqual(len(self.learning.list_attempts(sid)),1)
        row=self.client.get(BASE).json()['requests'][0]
        artifact=row['artifact_id']
        self.assertIsNotNone(artifact)
        form=self.engine.manual_form(sid,REPORT,item['id'])
        self.assertIn(artifact,{a['id'] for a in form['artifacts']})
        with self.assertRaisesRegex(ValueError,'review request|Review request|assigned|Not a manual rubric'):
            self.engine.manual_form(sid,JUICE,item['id'])
        r=self.client.get(fixture.BASE+'/sessions/'+sid+'/artifacts/'+artifact+'/download')
        self.assertEqual(r.status_code,200,r.text if r.status_code!=200 else '')
        self.assertIn(b'p1',ZipFile(io.BytesIO(r.content)).read('livrable/report.txt'))
        with self.assertRaisesRegex(ValueError,'pinned'):
            self.client.app.state.learning_management.delete_artifact(sid,artifact)
        r=self.post('/archive/pedagogical/export','learning-pedagogical-archive-export',{**self.selection('p1'),'contents':['evaluations','artifacts']})
        self.assertEqual(r.status_code,200,r.text if r.status_code!=200 else '')
        with ZipFile(io.BytesIO(r.content)) as z:
            data=json.loads(z.read('participants/p1/evaluations/history.json'))
            self.assertEqual(data['evaluation_requests'][0]['id'],item['id'])
            self.assertIn('Please review &lt;my report&gt;',z.read('participants/p1/evaluations/history.html').decode())
        self.assertEqual(self.portal_view()['requests'][0]['id'],item['id'])

    def test_snapshot_failure_and_cancel(self):
        sid=self.start()
        self.runtime.failure.add('p1')
        r=self.send(self.payload(True));self.assertEqual(r.status_code,422,r.text)
        self.assertEqual(self.portal_view()['requests'],[])
        req=self.send(self.payload()).json()
        cancel=self.path('p1','evaluation-requests')+'/'+req['id']+'/cancel'
        self.assertEqual(self.portal.post(cancel,json={'reason':'Need to revise'},headers={
            'Origin':PORTAL,'X-GHDE-Action':'participant-evaluation-request-cancel'}).json()['status'],'cancelled')
        self.assertEqual(self.client.get(BASE+'/summary').json()['pending'],0)
        self.learning.sessions.update_session(sid,SessionState.STOPPED,{})
        self.assertFalse(self.portal_view()['snapshot_available'])
        self.assertEqual(self.send(self.payload(True)).status_code,422)
        self.assertEqual(self.send(self.payload()).status_code,201)

    def test_participant_never_marks_requests_complete(self):
        self.start()
        req=self.send(self.payload()).json()
        result=self.portal.post(self.path('p1','evaluation-requests')+'/'+req['id']+'/complete',json={},
            headers={'Origin':PORTAL,'X-GHDE-Action':'evaluation-request-complete'})
        self.assertEqual(result.status_code,404)
        self.assertEqual(self.action(req['id'],'review').status_code,200)
        cancel=self.path('p1','evaluation-requests')+'/'+req['id']+'/cancel'
        self.assertEqual(self.portal.post(cancel,json={'reason':'changed'},headers={
            'Origin':PORTAL,'X-GHDE-Action':'participant-evaluation-request-cancel'}).status_code,422)
