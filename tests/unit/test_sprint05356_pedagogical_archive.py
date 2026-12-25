"""Offline archive: verified snapshots, scoped history, reports and unchanged backup."""
import io
import json
import csv
import unittest
from zipfile import ZipFile
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import unquote
from ghde_labs.models import SessionState
import test_sprint0522_learning_dashboard as fixture
import test_sprint0524_workspace_export as workspace
import test_sprint05355_multi_evaluation as multi
from ghde_labs.application.pedagogical_report import csv_text
from ghde_labs.application.pedagogical_archive import CONTENTS

LAB=fixture.LAB
REPORT=multi.REPORT
JUICE=multi.JUICE


class Links(HTMLParser):
    def __init__(self):super().__init__();self.paths=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a':self.paths.append(dict(attrs).get('href',''))


class PedagogicalArchiveTests(unittest.TestCase):
    setUp=fixture.LearningDashboardTests.setUp
    selection=fixture.LearningDashboardTests.selection
    finish=fixture.LearningDashboardTests.finish
    post=fixture.LearningDashboardTests.post
    setup_workspace=workspace.WorkspaceExportTests.setup_workspace
    collect=workspace.WorkspaceExportTests.collect
    engine=multi.MultiEvaluationTests.engine
    choose=multi.MultiEvaluationTests.choose
    grade=multi.MultiEvaluationTests.grade
    publish=multi.MultiEvaluationTests.publish
    configure=multi.MultiEvaluationTests.configure
    run_eval=multi.MultiEvaluationTests.run_eval
    scope=multi.MultiEvaluationTests.scope
    result=multi.MultiEvaluationTests.result
    capture=multi.MultiEvaluationTests.capture
    post_eval=multi.MultiEvaluationTests.post_eval
    transition=multi.MultiEvaluationTests.transition
    group_post=multi.MultiEvaluationTests.group_post
    set_profile=multi.MultiEvaluationTests.set_profile

    def export(self,people=('p1',),contents=CONTENTS,origin=fixture.ORIGIN):
        return self.post('/archive/pedagogical/export','learning-pedagogical-archive-export',
                         {**self.selection(*people),'contents':list(contents)},origin=origin)

    def test_complete_dossier_history_and_restore(self):
        self.setup_workspace();self.collect('p1','p2');self.collect('p1')
        self.configure('p1','first','second');self.run_eval('p1')
        auto=self.result('p1');self.publish('p1',auto)
        self.choose('p1',JUICE,REPORT)
        first=self.grade(points=[25,25,20,10]);self.publish('p1',first)
        # New version, different title, comments and attached evidence.
        rule=self.engine.session_rule(self.s['p1'],REPORT)
        self.engine.configure_session(self.s['p1'],{'expected_token':rule['token'],'settings':{
            'title':'<script>unsafe title</script>','criteria':rule['configuration']['criteria'],'passing_threshold':70}},REPORT)
        form=self.engine.manual_form(self.s['p1'],REPORT)
        aid=form['artifacts'][0]['id']
        scores=[{'id':c['id'],'points':c['max_points'],'comment':'=HYPERLINK("bad") <img src=x onerror=alert(1)>','artifact_ids':[aid]} for c in form['configuration']['criteria']]
        second=self.engine.save_manual(self.s['p1'],{'context_token':form['context_token'],'expected_result_id':form['expected_result_id'],'scores':scores},REPORT)
        self.choose('p1',JUICE) # historical manual drafts and publications remain
        self.learning.sessions.update_session(self.s['p1'],SessionState.DESTROYED,{})
        r=self.export(('p1','p2'));self.assertEqual(r.status_code,200,r.text[:300] if r.status_code!=200 else '')
        self.assertIn('GHDE-group1-'+LAB,r.headers['content-disposition'])
        with ZipFile(io.BytesIO(r.content)) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(z.read('participants/p1/workspace/projects/nested/main.txt'),b'p1-2')
            self.assertEqual(z.read('participants/p2/workspace/projects/nested/main.txt'),b'p2-1')
            self.assertEqual(z.read('ressources/guide.pdf'),b'%PDF reference')
            self.assertEqual(z.read('correction/solution.txt'),b'reference')
            self.assertEqual(z.read('participants/p1/workspace/exchange/received.txt'),b'feedback')
            p='participants/p1/evaluations/'
            history=json.loads(z.read(p+'history.json'))
            self.assertEqual({x['id'] for x in history['evaluations']},{auto['id'],first['id'],second['id']})
            self.assertEqual({x['state'] for x in history['evaluations']},{'published','draft'})
            self.assertEqual(json.loads(z.read('participants/p2/evaluations/history.json'))['evaluations'],[])
            html=z.read(p+'history.html').decode()
            self.assertIn('&lt;script&gt;unsafe title&lt;/script&gt;',html)
            self.assertNotIn('<script>',html);self.assertNotIn('<img src=x',html)
            self.assertIn('Manual evaluation',html);self.assertIn('80 %',html);self.assertIn('33.33 %',html)
            self.assertIn('Manual feedback',html);self.assertIn('OK',html);self.assertIn('progress',html)
            self.assertIn(aid,html)
            criteria=list(csv.reader(io.StringIO(z.read(p+'criteria.csv').decode('utf-8-sig')),delimiter=';'))
            self.assertTrue(any(cell.startswith("'=HYPERLINK") for row in criteria for cell in row))
            self.assertEqual(len(list(csv.reader(io.StringIO(z.read('group-results.csv').decode('utf-8-sig')),delimiter=';'))),4)
            manifest=json.loads(z.read('metadata/manifest.json'))
            self.assertFalse(manifest['restorable']);self.assertEqual(len(manifest['participants']),2)
            names=set(z.namelist())
            # Every offline document link references an actual archive entry or directory.
            import posixpath
            for name in names:
                if not name.endswith('.html') or '/artifacts/' in name or '/workspace/' in name:continue
                parser=Links();parser.feed(z.read(name).decode())
                for href in parser.paths:
                    dest=posixpath.normpath(posixpath.join(posixpath.dirname(name),unquote(href)))
                    self.assertTrue(dest in names or dest+'/' in names or any(x.startswith(dest+'/') for x in names),(name,href,dest))
            self.assertNotIn('participants/other/index.html',names)
        # Existing backup API continues to return restorable schema, report ZIP rejected.
        restore='/groups/group1/labs/'+LAB+'/archive/import'
        headers={'Origin':fixture.ORIGIN,'X-GHDE-Action':'learning-archive-import','Content-Type':'application/zip'}
        self.assertEqual(self.client.post(fixture.BASE+restore,content=r.content,headers=headers).status_code,422)
        backup=self.post('/archive/export','learning-archive-export',self.selection('p1'))
        self.assertEqual(backup.status_code,200)
        self.assertEqual(self.client.post(fixture.BASE+restore,content=backup.content,headers=headers).status_code,200)

    def test_selection_validation_and_missing_snapshot(self):
        self.assertEqual(self.export(contents=('workspace',)).status_code,422)
        self.assertEqual(self.export(contents=()).status_code,422)
        self.assertEqual(self.export(contents=('unknown',)).status_code,422)
        self.assertEqual(self.export(contents=('workspace','workspace')).status_code,422)
        self.assertEqual(self.export(('other',),('evaluations',)).status_code,422)
        self.assertEqual(self.export(contents=('evaluations',),origin='http://attacker.test').status_code,403)
        r=self.export(contents=('evaluations',))
        self.assertEqual(r.status_code,200)
        with ZipFile(io.BytesIO(r.content)) as z:
            self.assertEqual(json.loads(z.read('participants/p1/evaluations/history.json'))['evaluations'],[])
            self.assertFalse(any(n.startswith('correction/') or '/workspace/' in n for n in z.namelist()))

    def test_resources_different_and_corruption(self):
        self.setup_workspace();self.collect('p1')
        inner=self.runtime.capture
        def resource_change(session,spec,staging):
            capture=inner(session,spec,staging)
            if spec['path']=='/opt/ressources':(staging/'ressources'/'guide.pdf').write_bytes(b'different')
            return capture
        self.runtime.capture=resource_change;self.collect('p2')
        r=self.export(('p1','p2'),('resources',));self.assertEqual(r.status_code,200)
        with ZipFile(io.BytesIO(r.content)) as z:
            self.assertEqual(z.read('participants/p1/ressources/guide.pdf'),b'%PDF reference')
            self.assertEqual(z.read('participants/p2/ressources/guide.pdf'),b'different')
            m=json.loads(z.read('metadata/manifest.json'));aid=m['participants'][0]['snapshot']['roots'][0]['artifact_id']
        self.learning.artifacts._blob(aid).write_bytes(b'changed')
        self.assertEqual(self.export(('p1','p2'),('resources',)).status_code,422)
        self.assertEqual(self.export(('p1','p2'),('evaluations',)).status_code,200)

    def test_csv_formula_safety_and_ui(self):
        data=csv_text(['value'],[['=1+1'],['  @SUM(1)'],['\ttext'],[0],['normal']]).decode('utf-8-sig')
        self.assertIn("'=1+1",data); self.assertIn("'  @SUM(1)",data);self.assertIn("'\ttext",data)
        page=self.client.get('/learning').text
        self.assertIn('learning-pedagogical-archive-export',page)
        for option in CONTENTS:self.assertIn('learning-archive-content-'+option,page)
        self.assertIn('Sauvegarde / restauration technique',page)
