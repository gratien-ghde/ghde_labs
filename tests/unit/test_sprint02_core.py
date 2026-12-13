import json
import shutil
import tempfile
import unittest
from pathlib import Path

from ghde_labs.storage import SessionRepository
from ghde_labs.validation import CatalogManager, ParticipantManager, ValidationError
from ghde_labs.models import SessionState

ROOT = Path(__file__).resolve().parents[2]


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / 'schemas', self.root / 'schemas')
        for lab in ('GHDE-APPSEC-001', 'GHDE-OT-001'):
            folder = self.root / 'labs' / lab
            folder.mkdir(parents=True)
            shutil.copy(ROOT / 'labs' / lab / 'lab.yaml', folder)
        self.catalog = CatalogManager(self.root).list()
        self.data = json.loads((ROOT / 'config/participants.example.json').read_text())
        self.path = self.root / 'participants.json'
        self.repo = SessionRepository(self.root / 'runtime/core.sqlite3')

    def load(self):
        self.path.write_text(json.dumps(self.data), encoding='utf-8')
        return ParticipantManager(self.root).load(self.path, self.catalog)

    def test_catalog_accepts_legacy_ot(self):
        self.assertEqual(len(self.catalog), 2)
        self.assertEqual(self.catalog['GHDE-OT-001'].access[0].type, 'terminal')

    def test_import_persists_three_sessions_for_two_people(self):
        self.assertEqual(self.repo.import_group(self.load(), self.catalog), {'created': 3, 'existing': 0})
        reopened = SessionRepository(self.repo.path)
        self.assertEqual(reopened.counts(), {'participants': 2, 'groups': 1, 'sessions': 3})
        self.assertTrue(all(s.state == SessionState.NEW for s in reopened.list_sessions()))

    def test_repeat_preserves_ids(self):
        self.repo.import_group(self.load(), self.catalog)
        ids = [s.id for s in self.repo.list_sessions()]
        self.assertEqual(self.repo.import_group(self.load(), self.catalog), {'created': 0, 'existing': 3})
        self.assertEqual(ids, [s.id for s in self.repo.list_sessions()])

    def test_dry_run_no_db_creation(self):
        self.assertEqual(self.repo.import_group(self.load(), self.catalog, dry_run=True)['created'], 3)
        self.assertFalse(self.repo.path.exists())

    def test_dry_run_existing_db_unchanged(self):
        self.repo.import_group(self.load(), self.catalog)
        self.data['participants'].append({'id': 'student03', 'display_name': 'Demo 3', 'labs': ['GHDE-OT-001']})
        before = self.repo.path.read_bytes()
        self.assertEqual(self.repo.import_group(self.load(), self.catalog, dry_run=True), {'created': 1, 'existing': 3})
        self.assertEqual(self.repo.path.read_bytes(), before)

    def test_unknown_lab_rejected(self):
        self.data['participants'][0]['labs'] = ['GHDE-IT-999']
        with self.assertRaises(ValidationError): self.load()
        self.assertFalse(self.repo.path.exists())

    def test_duplicate_participant_rejected(self):
        self.data['participants'].append(self.data['participants'][0])
        with self.assertRaises(ValidationError): self.load()

    def test_duplicate_lab_rejected(self):
        self.data['participants'][0]['labs'] *= 2
        with self.assertRaises(ValidationError): self.load()

    def test_invalid_id_rejected(self):
        self.data['participants'][0]['id'] = '../escape'
        with self.assertRaises(ValidationError): self.load()

    def test_conflict_rolls_back_whole_group_import(self):
        self.repo.import_group(self.load(), self.catalog)
        self.data['group'] = {'id': 'other-group', 'name': 'Other'}
        self.data['participants'][1]['display_name'] = 'Different identity'
        with self.assertRaises(ValidationError): self.repo.import_group(self.load(), self.catalog)
        self.assertEqual(self.repo.counts(), {'participants': 2, 'groups': 1, 'sessions': 3})

    def test_new_lab_requires_no_core_change(self):
        path = self.root / 'labs/GHDE-IT-001'
        path.mkdir()
        (path / 'lab.yaml').write_text('''schema_version: 1
id: GHDE-IT-001
version: 0.1.0-draft
status: planned
title: Linux Security
runtime: docker-compose
compose_file: compose.yaml
access: [{service: workstation, port: 7681, type: terminal}]
''')
        self.catalog = CatalogManager(self.root).list()
        self.data['participants'][0]['labs'].append('GHDE-IT-001')
        self.assertEqual(self.repo.import_group(self.load(), self.catalog)['created'], 4)

    def test_import_is_additive(self):
        self.repo.import_group(self.load(), self.catalog)
        self.data['participants'].pop()
        self.repo.import_group(self.load(), self.catalog)
        self.assertEqual(self.repo.counts()['sessions'], 3)

    def test_path_escape_rejected(self):
        path = self.root / 'labs/GHDE-APPSEC-001/lab.yaml'
        path.write_text(path.read_text().replace('compose_file: compose.yaml', 'compose_file: ../../compose.yaml'))
        with self.assertRaises(ValidationError): CatalogManager(self.root).list()

    def test_version_conflict_does_not_upgrade(self):
        self.repo.import_group(self.load(), self.catalog)
        path = self.root / 'labs/GHDE-APPSEC-001/lab.yaml'
        path.write_text(path.read_text().replace('0.1.0-draft', '0.2.0-draft'))
        self.catalog = CatalogManager(self.root).list()
        with self.assertRaises(ValidationError): self.repo.import_group(self.load(), self.catalog)
        self.assertEqual(self.repo.counts()['sessions'], 3)

if __name__ == '__main__':
    unittest.main()
