"""Fully assessed manual rubrics remain revisable until final publication."""
import io
import json
import unittest
from zipfile import ZipFile

import test_sprint05361_automatic_interim as previous
import test_sprint0522_learning_dashboard as fixture

BASE,LAB,JUICE,REPORT=previous.BASE,previous.LAB,previous.JUICE,previous.REPORT


class ManualCompleteInterimTests(unittest.TestCase):
    # Reuse the mock runtime and setup, not the earlier test cases.
    setUp=previous.AutomaticInterimTests.setUp
    finish=previous.AutomaticInterimTests.finish
    selection=previous.AutomaticInterimTests.selection
    configure=previous.AutomaticInterimTests.configure
    choose=previous.AutomaticInterimTests.choose
    run_eval=previous.AutomaticInterimTests.run_eval
    post_eval=previous.AutomaticInterimTests.post_eval
    transition=previous.AutomaticInterimTests.transition
    publish=previous.AutomaticInterimTests.publish
    scope=previous.AutomaticInterimTests.scope
    capture=previous.AutomaticInterimTests.capture
    result=previous.AutomaticInterimTests.result
    grade=previous.AutomaticInterimTests.grade
    group_post=previous.AutomaticInterimTests.group_post
    set_profile=previous.AutomaticInterimTests.set_profile
    setup_portal=previous.AutomaticInterimTests.setup_portal
    activate=previous.AutomaticInterimTests.activate
    path=previous.AutomaticInterimTests.path
    engine=previous.AutomaticInterimTests.engine
    post=previous.AutomaticInterimTests.post
    prepare=previous.AutomaticInterimTests.prepare
    grading=previous.AutomaticInterimTests.grading
    publish_interim=previous.AutomaticInterimTests.publish_interim

    def test_complete_manual_interim_revision_and_final(self):
        sid=self.prepare()
        self.run_eval('p1');self.publish('p1',self.result('p1'))
        self.setup_portal();self.activate('p1')
        # All four criteria assessed (including a genuine zero).
        first=self.grade(points=[15,20,25,0]);rid=first['id']
        before=self.engine.detail(sid,rid)
        self.assertEqual(before['result']['status'],'complete')
        self.assertTrue(before['ready_for_partial_publication'])
        self.assertTrue(before['ready_for_transition'])
        self.assertEqual(before['provisional']['score_percent'],60)
        view=next(v for v in self.engine.scope('group1',LAB)['evaluations'] if v['evaluation_id']==REPORT)
        latest=next(p['latest'] for p in view['participants'] if p['session_id']==sid)
        self.assertTrue(latest['ready_for_partial_publication'])
        self.assertTrue(latest['ready_for_transition'])
        self.publish_interim('p1',first,'Improve the submission')
        data=self.portal.get(self.path('p1','evaluation')).json()
        item=next(p for p in data['published_evaluations'] if p['evaluation_id']==REPORT)
        self.assertEqual(item['publication_kind'],'partial')
        self.assertEqual(item['provisional']['score_percent'],60)
        self.assertEqual(item['feedback'],'Improve the submission')
        self.assertIsNone(item['score_percent']);self.assertIsNone(item['passed'])
        self.assertTrue(all(c['state']=='assessed' for c in item['criteria']))
        self.assertEqual(data['composite_grade']['global']['provisional_score_percent'],44)
        self.assertEqual(data['composite_grade']['global']['final_count'],1)
        self.assertIsNone(data['composite_grade']['global']['score_percent'])
        self.assertEqual(self.transition('p1',rid,'publish',confirmed=True).status_code,422)
        self.assertEqual(self.transition('p1',rid,'validate',feedback='').status_code,422)
        form=self.engine.manual_form(sid,REPORT)
        self.assertEqual(form['expected_result_id'],rid)
        self.assertEqual([x['earned_points'] for x in form['draft']],[15,20,25,0])
        self.assertTrue(all(x['comment']=='Manual feedback' for x in form['draft']))
        revised=self.grade(points=[20,25,25,10])
        self.assertEqual(revised['number'],first['number']+1)
        self.assertEqual(self.grading.view(sid)['global']['provisional_score_percent'],44)
        self.publish_interim('p1',revised,'Improved')
        self.assertEqual(self.grading.view(sid)['global']['provisional_score_percent'],52)
        # One more saved revision for explicit final validation/publication.
        last=self.grade(points=[25,25,25,10])
        self.assertEqual(self.grading.view(sid)['global']['status'],'partial')
        self.publish('p1',last)
        data=self.portal.get(self.path('p1','evaluation')).json()
        self.assertEqual(data['composite_grade']['global']['score_percent'],54)
        history=[p for p in data['history'] if p['evaluation_id']==REPORT]
        self.assertEqual([h['publication_kind'] for h in history],['final','partial','partial'])
        self.assertEqual([h['score_percent'] if h['publication_kind']=='final' else h['provisional']['score_percent'] for h in history],[85,80,60])
        self.assertEqual(history[-1]['feedback'],'Improve the submission')

    def test_zero_and_full_complete_manual_interim(self):
        sid=self.prepare()
        first=self.grade(points=[0,0,0,0])
        self.assertEqual(self.transition('p1',first['id'],'publish-partial',confirmed=False,feedback='').status_code,422)
        self.assertEqual(self.transition('p2',first['id'],'publish-partial',confirmed=True,feedback='').status_code,422)
        self.assertEqual(self.publish_interim('p1',first)['provisional']['score_percent'],0)
        second=self.grade()
        self.assertEqual(self.publish_interim('p1',second)['provisional']['score_percent'],100)
        self.assertEqual(self.grading.view(sid)['global']['status'],'partial')
        self.assertEqual(self.grading.view(sid)['global']['provisional_score_percent'],40)

    def test_complete_manual_archive_v3_and_resume(self):
        sid=self.prepare()
        first=self.grade(points=[15,20,25,0]);rid=first['id']
        self.publish_interim('p1',first,'Archive full rubric')
        r=self.post('/archive/export','learning-archive-export',self.selection('p1'))
        self.assertEqual(r.status_code,200)
        with ZipFile(io.BytesIO(r.content)) as z:
            m=json.loads(z.read('manifest.json'))
            self.assertEqual(m['schema_version'],3)
            self.assertEqual(m['tables']['evaluation_interim_publications_v1'],[{'result_id':rid}])
            self.assertEqual([t['state'] for t in m['tables']['evaluation_transitions_v1']],['published'])
        report=self.post('/archive/evaluations/export','learning-evaluation-history-export',self.selection('p1')).json()
        item=report['evaluations'][0]
        self.assertEqual(item['publication_kind'],'partial')
        self.assertEqual(item['provisional']['score_percent'],60)
        self.assertIsNone(item['result']['score_percent'])
        dossier=self.post('/archive/pedagogical/export','learning-pedagogical-archive-export',{**self.selection('p1'),'contents':['evaluations']})
        self.assertEqual(dossier.status_code,200)
        with ZipFile(io.BytesIO(dossier.content)) as z:
            html=z.read('participants/p1/evaluations/history.html').decode()
            self.assertIn('60 % (provisoire)',html)
            self.assertIn('Archive full rubric',html)
            self.assertIn('partial;60.0;',z.read('group-results.csv').decode('utf-8-sig'))
        with self.learning.repository.connect() as db,db:
            db.execute('DELETE FROM evaluation_interim_publications_v1 WHERE result_id=?',(rid,))
            db.execute('DELETE FROM evaluation_transitions_v1 WHERE result_id=?',(rid,))
        self.assertEqual(self.grading.view(sid)['global']['status'],'pending')
        response=self.client.post(fixture.BASE+'/groups/group1/labs/'+LAB+'/archive/import',
            content=r.content,headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-archive-import','Content-Type':'application/zip'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['inserted']['evaluation_interim_publications_v1'],1)
        self.assertEqual(self.grading.view(sid)['global']['status'],'partial')
        form=self.engine.manual_form(sid,REPORT)
        self.assertEqual([c['earned_points'] for c in form['draft']],[15,20,25,0])
