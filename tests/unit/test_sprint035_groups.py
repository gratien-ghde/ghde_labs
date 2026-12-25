"""Group API contract and actual SQLite integration (no Docker required)."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from ghde_labs.web.app import create_app
from ghde_labs.wiring import build_dashboard_queries, build_group_management
from ghde_labs.storage import SessionRepository

ROOT = Path(__file__).resolve().parents[2]
BASE = '/api/v1/groups'
LAB = 'GHDE-APPSEC-001'
OT = 'GHDE-OT-001'


class GroupsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for folder in ('schemas','labs'):
            shutil.copytree(ROOT / folder, self.root / folder)
        self.db = self.root / 'runtime/ghde-labs.sqlite3'
        self.repo = SessionRepository(self.db)
        app = create_app(build_dashboard_queries(self.root), groups=build_group_management(self.root))
        self.client = TestClient(app, base_url='http://127.0.0.1:8765')
        self.addCleanup(self.client.close)

    def write(self, method, url, action, data=None, **kw):
        headers = {'Origin': 'http://127.0.0.1:8765', 'X-GHDE-Action': action}
        headers.update(kw.pop('headers', {}))
        if data is not None:
            kw['json'] = data
        return self.client.request(method, url, headers=headers, **kw)

    def create(self, id='g1'):
        return self.write('POST', BASE, 'group-create', {'id': id, 'name': 'Training'})

    def add(self, labs=None, group='g1', name='Student'):
        return self.write('POST', BASE+'/'+group+'/participants', 'participant-add', {'id':'student01','display_name':name,'labs': [LAB] if labs is None else labs})

    def spec(self):
        return {'schema_version':1,'group':{'id':'g1','name':'Training'},'participants':[{'id':'student01','display_name':'Student','labs':[LAB,OT]}]}

    def test_page_and_static(self):
        self.assertIn('Prévisualiser l’import', self.client.get('/groups').text)
        self.assertIn('groups.js', self.client.get('/groups').text)
        self.assertEqual(self.client.get('/static/js/groups.js').status_code, 200)
        self.assertEqual(self.client.get(BASE).json()['groups'], [])

    def test_create_and_rename_empty_group(self):
        self.assertEqual(self.create().status_code,201)
        self.assertEqual(self.write('PATCH',BASE+'/g1','group-rename',{'name':'Renamed'}).json()['name'],'Renamed')
        self.assertEqual(self.client.get(BASE).json()['groups'][0]['participant_count'],0)
        self.assertEqual(self.write('DELETE',BASE+'/g1','group-delete').status_code,200)
        self.assertEqual(self.client.get(BASE+'/g1').status_code,404)

    def test_duplicate_group(self):
        self.create()
        self.assertEqual(self.create().status_code,409)

    def test_add_and_assign_without_docker(self):
        self.create()
        with patch('subprocess.run', side_effect=AssertionError('No Docker command allowed')):
            self.assertEqual(self.add([]).status_code,201)
            result=self.write('POST',BASE+'/g1/participants/student01/labs','participant-assign',{'labs':[LAB]})
        self.assertEqual(result.json(),{'created':1,'existing':0,'containers_created':0})
        p=self.client.get(BASE+'/g1').json()['participants'][0]
        self.assertEqual(p['sessions'][0]['state'],'NEW')
        self.assertEqual(p['sessions'][0]['lab_id'],LAB)

    def test_idempotent_assignment(self):
        self.create(); self.add()
        old=self.repo.list_sessions()[0].id
        self.assertEqual(self.add().json()['existing'],1)
        self.assertEqual(self.repo.list_sessions()[0].id,old)

    def test_preview_does_not_create_database(self):
        response=self.write('POST',BASE+'/import/preview','group-preview',self.spec())
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['created'],2)
        self.assertFalse(self.db.exists())

    def test_preview_existing_then_import(self):
        self.create(); self.add()
        old=self.repo.list_sessions()[0]
        response=self.write('POST',BASE+'/import/preview','group-preview',self.spec())
        self.assertEqual(response.json()['existing'],1)
        self.assertEqual(self.repo.list_sessions(),[old])
        response=self.write('POST',BASE+'/import','group-import',self.spec())
        self.assertEqual(response.json()['created'],1)
        self.assertEqual(len(self.repo.list_sessions()),2)
        self.assertEqual(self.write('POST',BASE+'/import','group-import',self.spec()).json()['created'],0)

    def test_import_atomic_conflict(self):
        self.create(); self.add()
        spec=self.spec(); spec['participants'].insert(0,{'id':'newperson','display_name':'New','labs':[LAB]}); spec['participants'][1]['display_name']='Conflict'
        self.assertEqual(self.write('POST',BASE+'/import','group-import',spec).status_code,422)
        self.assertEqual(self.repo.counts(),{'groups':1,'participants':1,'sessions':1})

    def test_invalid_lab_no_partial_write(self):
        self.create()
        self.assertEqual(self.add([LAB,'GHDE-UNKNOWN-001']).status_code,422)
        self.assertEqual(self.repo.counts()['participants'],0)

    def test_delete_blocked_for_provisioned_session(self):
        self.create(); self.add()
        from ghde_labs.models import SessionState
        self.repo.update_session(self.repo.list_sessions()[0].id,SessionState.RUNNING,{'project':'test'})
        self.assertEqual(self.write('DELETE',BASE+'/g1','group-delete').status_code,409)
        self.assertEqual(self.write('DELETE',BASE+'/g1/participants/student01','participant-remove').status_code,409)
        self.assertEqual(self.repo.counts()['sessions'],1)

    def test_shared_identity_rename_and_safe_remove(self):
        self.create(); self.create('g2'); self.add([]); self.add([],group='g2')
        self.assertEqual(self.write('PATCH',BASE+'/g1/participants/student01','participant-rename',{'display_name':'Updated'}).status_code,200)
        self.assertEqual(self.client.get(BASE+'/g2').json()['participants'][0]['display_name'],'Updated')
        self.assertEqual(self.write('DELETE',BASE+'/g1/participants/student01','participant-remove').status_code,200)
        self.assertEqual(self.repo.counts()['participants'],1)
        self.assertEqual(self.write('DELETE',BASE+'/g2/participants/student01','participant-remove').status_code,200)
        self.assertEqual(self.repo.counts()['participants'],0)

    def test_missing_group_not_created_by_add(self):
        self.assertEqual(self.add().status_code,404)
        self.assertEqual(self.repo.counts()['groups'],0)

    def test_mutation_guards(self):
        self.assertEqual(self.client.post(BASE,json={'id':'g1','name':'Training'}).status_code,403)
        self.assertEqual(self.write('POST',BASE,'group-create',{'id':'g1','name':'Training'},headers={'Origin':'https://other.example'}).status_code,403)
        self.assertEqual(self.write('POST',BASE,'group-create',content='{}').status_code,415)
        self.assertFalse(self.db.exists())

    def test_strict_json(self):
        h={'Content-Type':'application/json'}
        self.assertEqual(self.write('POST',BASE,'group-create',content='{"id":"g1","id":"g2","name":"Training"}',headers=h).status_code,422)
        self.assertEqual(self.write('POST',BASE,'group-create',content='[]',headers=h).status_code,422)
        self.assertEqual(self.write('POST',BASE,'group-create',content=b' '* (2*1024*1024+1),headers=h).status_code,413)

    def test_invalid_inputs(self):
        self.assertEqual(self.write('POST',BASE,'group-create',{'id':'../foo','name':'X'}).status_code,422)
        self.assertEqual(self.write('POST',BASE,'group-create',{'id':'g1','name':'   '}).status_code,422)
        self.create()
        self.assertEqual(self.add([LAB,LAB]).status_code,422)
        self.assertEqual(self.add([{}]).status_code,422)


if __name__ == '__main__':
    unittest.main()
