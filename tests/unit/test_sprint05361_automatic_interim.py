"""Automatic evaluation calculation and trainer-defined finalization are distinct."""
import io
import json
import unittest
from zipfile import ZipFile

import test_sprint0536_composite_grade as previous
import test_sprint0522_learning_dashboard as fixture

BASE,LAB,JUICE,REPORT=previous.BASE,previous.LAB,previous.JUICE,previous.REPORT


class AutomaticInterimTests(unittest.TestCase):
    # Reuse the mock runtime and published-score fixture without inheriting tests.
    setUp=previous.CompositeGradeTests.setUp
    finish=previous.CompositeGradeTests.finish
    selection=previous.CompositeGradeTests.selection
    configure=previous.CompositeGradeTests.configure
    choose=previous.CompositeGradeTests.choose
    run_eval=previous.CompositeGradeTests.run_eval
    post_eval=previous.CompositeGradeTests.post_eval
    transition=previous.CompositeGradeTests.transition
    publish=previous.CompositeGradeTests.publish
    scope=previous.CompositeGradeTests.scope
    capture=previous.CompositeGradeTests.capture
    result=previous.CompositeGradeTests.result
    grade=previous.CompositeGradeTests.grade
    group_post=previous.CompositeGradeTests.group_post
    set_profile=previous.CompositeGradeTests.set_profile
    setup_portal=previous.CompositeGradeTests.setup_portal
    activate=previous.CompositeGradeTests.activate
    path=previous.CompositeGradeTests.path
    engine=previous.CompositeGradeTests.engine
    post=previous.CompositeGradeTests.post
    prepare=previous.CompositeGradeTests.prepare
    grading=previous.CompositeGradeTests.grading

    def publish_interim(self,participant,record,feedback='Interim'):
        r=self.transition(participant,record['id'],'publish-partial',confirmed=True,feedback=feedback)
        self.assertEqual(r.status_code,200,r.text)
        p=r.json()
        self.assertEqual(p['publication_kind'],'partial')
        self.assertIsNone(p['validated_at'])
        self.assertIsNone(p['result']['score_percent'])
        self.assertIsNone(p['result']['passed'])
        return p

    def test_intermediate_repeated_then_final_below_100(self):
        sid=self.prepare()
        self.setup_portal();self.activate('p1')
        self.publish('p1',self.grade(points=[20,20,20,10]))
        self.run_eval('p1');draft=self.result('p1')
        self.assertTrue(draft['ready_for_partial_publication'])
        self.assertTrue(draft['ready_for_transition'])
        self.assertEqual(draft['provisional']['score_percent'],33.33)
        latest=self.scope()['p1']['latest']
        self.assertTrue(latest['ready_for_partial_publication'])
        self.assertTrue(latest['ready_for_transition'])
        self.assertEqual(self.grading.view(sid)['global']['provisional_score_percent'],28)
        a=self.publish_interim('p1',draft,'First interim')
        self.assertEqual(a['provisional']['score_percent'],33.33)
        data=self.portal.get(self.path('p1','evaluation')).json()
        juice=next(p for p in data['published_evaluations'] if p['evaluation_id']==JUICE)
        self.assertEqual(juice['publication_kind'],'partial')
        self.assertEqual(juice['evaluator_kind'],'juice_shop')
        self.assertEqual(juice['feedback'],'First interim')
        self.assertIsNone(juice['score_percent']);self.assertIsNone(juice['passed'])
        self.assertEqual(data['composite_grade']['global']['provisional_score_percent'],48)
        self.assertEqual(data['composite_grade']['global']['final_count'],1)
        self.assertIsNone(data['composite_grade']['global']['score_percent'])
        self.assertEqual(self.transition('p1',a['id'],'validate',feedback='').status_code,422)
        self.assertEqual(self.transition('p1',a['id'],'publish',confirmed=True).status_code,422)
        self.run_eval('p1');draft=self.result('p1')
        self.assertEqual(self.grading.view(sid)['global']['status'],'partial')
        self.publish_interim('p1',draft,'Second interim')
        self.run_eval('p1');draft=self.result('p1')
        r=self.transition('p1',draft['id'],'validate',feedback='Closing')
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['provisional']['score_percent'],33.33)
        self.assertEqual(self.result('p1')['state'],'validated')
        self.assertFalse(self.result('p1')['ready_for_partial_publication'])
        self.assertEqual(self.grading.view(sid)['global']['status'],'partial')
        r=self.transition('p1',draft['id'],'publish',confirmed=True)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['publication_kind'],'final')
        self.assertEqual(r.json()['result']['score_percent'],33.33)
        data=self.portal.get(self.path('p1','evaluation')).json()
        self.assertEqual(data['composite_grade']['global']['score_percent'],48)
        history=[p for p in data['history'] if p['evaluation_id']==JUICE]
        self.assertEqual([p['publication_kind'] for p in history],['final','partial','partial'])
        self.assertEqual([p['feedback'] for p in history],['Closing','Second interim','First interim'])

    def test_zero_and_full_scores_can_both_be_intermediate(self):
        self.configure('p1','first')
        self.configure('p2','second')
        self.run_eval('p1','p2')
        for p,expected in [('p1',100),('p2',0)]:
            rec=self.result(p);self.assertEqual(rec['provisional']['score_percent'],expected)
            self.publish_interim(p,rec)
            current=self.grading.view(self.s[p])
            self.assertEqual(current['global']['status'],'partial')
            self.assertEqual(current['global']['provisional_score_percent'],expected)
            self.assertIsNone(current['global']['score_percent'])

    def test_incomplete_stale_unconfirmed_and_cross_session_refused(self):
        sid=self.prepare()
        self.run_eval('p1');record=self.result('p1')
        self.assertEqual(self.transition('p2',record['id'],'publish-partial',confirmed=True,feedback='').status_code,422)
        self.assertEqual(self.transition('p1',record['id'],'publish-partial',confirmed=False,feedback='').status_code,422)
        self.run_eval('p1')
        self.assertEqual(self.transition('p1',record['id'],'publish-partial',confirmed=True,feedback='').status_code,422)
        rec=self.result('p1')
        self.configure('p1','missing-objective')
        self.assertEqual(self.transition('p1',rec['id'],'publish-partial',confirmed=True,feedback='').status_code,422)
        self.run_eval('p1');rec=self.result('p1')
        self.assertFalse(rec['ready_for_partial_publication'])
        self.assertIsNone(rec['provisional'])
        self.assertEqual(self.transition('p1',rec['id'],'publish-partial',confirmed=True,feedback='').status_code,422)

    def test_archive_v3_roundtrip_and_report(self):
        sid=self.prepare()
        self.run_eval('p1');rec=self.result('p1');rid=rec['id']
        self.publish_interim('p1',rec,'Archive interim feedback')
        archive=self.post('/archive/export','learning-archive-export',self.selection('p1'))
        self.assertEqual(archive.status_code,200,archive.text[:300] if archive.status_code!=200 else '')
        with ZipFile(io.BytesIO(archive.content)) as z:
            m=json.loads(z.read('manifest.json'))
            self.assertEqual(m['schema_version'],3)
            self.assertEqual(m['tables']['evaluation_interim_publications_v1'],[{'result_id':rid}])
            self.assertEqual([t['state'] for t in m['tables']['evaluation_transitions_v1']],['published'])
            payloads={n:z.read(n) for n in z.namelist() if n!='manifest.json'}
        report=self.post('/archive/evaluations/export','learning-evaluation-history-export',self.selection('p1')).json()
        item=report['evaluations'][0]
        self.assertEqual(item['publication_kind'],'partial')
        self.assertEqual(item['provisional']['score_percent'],33.33)
        self.assertIsNone(item['result']['score_percent'])
        self.assertIsNone(item['result']['passed'])
        self.assertEqual(report['composite_grades'][0]['global']['status'],'partial')
        dossier=self.post('/archive/pedagogical/export','learning-pedagogical-archive-export',{**self.selection('p1'),'contents':['evaluations']})
        self.assertEqual(dossier.status_code,200)
        with ZipFile(io.BytesIO(dossier.content)) as z:
            html=z.read('participants/p1/evaluations/history.html').decode()
            self.assertIn('33.33 % (provisoire)',html)
            self.assertIn('Archive interim feedback',html)
            self.assertNotIn('Non réussi',html)
            csv=z.read('group-results.csv').decode('utf-8-sig')
            self.assertIn('partial;33.33;',csv)
        def restore(raw):
            return self.client.post(fixture.BASE+'/groups/group1/labs/'+LAB+'/archive/import',
                content=raw,headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-archive-import','Content-Type':'application/zip'})
        self.assertEqual(restore(archive.content).status_code,200)
        # Simulate loss of the publication metadata but keep the measurement and proof.
        with self.learning.repository.connect() as db,db:
            db.execute('DELETE FROM evaluation_interim_publications_v1 WHERE result_id=?',(rid,))
            db.execute('DELETE FROM evaluation_transitions_v1 WHERE result_id=?',(rid,))
        self.assertEqual(self.grading.view(sid)['global']['status'],'pending')
        # A published result without final validation must have the persisted interim marker.
        m['tables']['evaluation_interim_publications_v1']=[]
        bad=io.BytesIO()
        with ZipFile(bad,'w') as z:
            z.writestr('manifest.json',json.dumps(m))
            for n,data in payloads.items():z.writestr(n,data)
        self.assertEqual(restore(bad.getvalue()).status_code,422)
        self.assertEqual(self.grading.view(sid)['global']['status'],'pending')
        response=restore(archive.content)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['inserted']['evaluation_interim_publications_v1'],1)
        self.assertEqual(self.grading.view(sid)['global']['status'],'partial')
        restored=self.engine.participant({'session_id':sid})['published']
        self.assertEqual(restored['feedback'],'Archive interim feedback')
        self.assertEqual(restored['publication_kind'],'partial')
