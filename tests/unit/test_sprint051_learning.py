import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4
import zipfile

from ghde_labs.cli import main
from ghde_labs.models import SessionState
from ghde_labs.storage import SessionRepository
from ghde_labs.validation import CatalogManager, ParticipantManager, ValidationError
from ghde_labs.learning.artifacts import FilesystemArtifactStore
from ghde_labs.wiring import build_learning_engine

ROOT = Path(__file__).resolve().parents[2]


class LearningTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ('schemas', 'labs'):
            shutil.copytree(ROOT / name, self.root / name)
        self.repo = SessionRepository(self.root / 'runtime/ghde-labs.sqlite3')
        catalog = CatalogManager(self.root).list()
        group = {'schema_version': 1, 'group': {'id': 'gp1', 'name': 'Test'}, 'participants': [
            {'id': p, 'display_name': p, 'labs': ['GHDE-APPSEC-001']} for p in ('p1', 'p2')]}
        self.repo.import_group(ParticipantManager(self.root).parse(group, catalog), catalog)
        self.a, self.b = self.repo.list_sessions()
        self.engine = build_learning_engine(self.root)
        self.manifest = self.root / 'labs/GHDE-APPSEC-001/learning.yaml'
        self.source = self.root / 'work'
        self.source.mkdir()
        (self.source / 'src').mkdir()
        (self.source / 'empty').mkdir()
        (self.source / 'src/main.cpp').write_bytes(b'int main() {}\n')
        (self.source / 'results.xml').write_bytes(b'<testsuite tests="1" failures="0"/>')
        (self.source / 'result.json').write_bytes(b'{"passed":1}')

    def attempt(self, session=None):
        return self.engine.start_attempt((session or self.a).id, 'APPSEC-EVIDENCE')

    def test_existing_database_migrates_additively(self):
        self.repo.update_session(self.a.id, SessionState.STOPPED, {'project': 'original'})
        a = self.attempt()
        self.assertEqual(a['participant_id'], 'p1')
        self.assertEqual(self.repo.resources(self.a.id), {'project': 'original'})
        with self.repo.connect() as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 2)
            self.assertEqual(db.execute('SELECT version FROM learning_schema').fetchone()[0], 1)
        self.assertEqual(len(self.repo.list_sessions()), 2)

    def test_attempts_independent_and_numbered(self):
        a, b, c = self.attempt(), self.attempt(), self.attempt(self.b)
        self.assertEqual((a['number'], b['number'], c['number']), (1, 2, 1))
        self.assertEqual(len({a['id'], b['id'], c['id']}), 3)
        self.assertEqual([x['id'] for x in self.engine.list_attempts(self.b.id)], [c['id']])

    def test_file_round_trip_and_integrity(self):
        a = self.attempt()
        source = self.source / 'result.json'
        artifact = self.engine.add_artifact(a['id'], source, 'JSON results')
        original = source.read_bytes()
        self.assertEqual(artifact['sha256'], hashlib.sha256(original).hexdigest())
        source.write_bytes(b'changed')
        destination = self.root / 'export.json'
        self.engine.export_artifact(artifact['id'], destination)
        self.assertEqual(destination.read_bytes(), original)
        self.assertEqual(self.engine.detail(a['id'])['artifacts'][0], artifact)

    def test_directory_round_trip_preserves_tree(self):
        a = self.attempt()
        artifact = self.engine.add_artifact(a['id'], self.source)
        self.assertEqual(artifact['kind'], 'directory')
        self.assertEqual(artifact['media_type'], 'application/zip')
        self.assertEqual(artifact['entry_count'], 5)
        destination = self.root / 'export.zip'
        self.engine.export_artifact(artifact['id'], destination)
        with zipfile.ZipFile(destination) as z:
            self.assertEqual(set(z.namelist()), {'src/', 'empty/', 'src/main.cpp', 'results.xml', 'result.json'})
            self.assertEqual(z.read('src/main.cpp'), b'int main() {}\n')
            self.assertEqual(z.read('results.xml'), b'<testsuite tests="1" failures="0"/>')

    def test_preserves_history_on_lifecycle_state_changes(self):
        a = self.attempt()
        artifact = self.engine.add_artifact(a['id'], self.source)
        self.engine.record_event(a['id'], 'observation', {'notes': ['evidence'], 'metrics': {'passed': 2}})
        for state in (SessionState.RUNNING, SessionState.STOPPED, SessionState.DESTROYING, SessionState.DESTROYED, SessionState.PROVISIONING, SessionState.RUNNING):
            self.repo.update_session(self.a.id, state, {})
        fresh = build_learning_engine(self.root)
        self.assertEqual(fresh.detail(a['id'])['artifacts'][0], artifact)
        self.assertEqual(fresh.detail(a['id'])['events'][0]['payload']['metrics']['passed'], 2)
        self.assertEqual(fresh.list_attempts(self.b.id), [])

    def test_real_session_manager_reprovision_with_fake_docker(self):
        from test_sprint03_backend import FakeDocker
        from ghde_labs.docker_backend import DockerBackend
        from ghde_labs.session_manager import SessionManager
        catalog = CatalogManager(self.root).list()
        group = {'schema_version': 1, 'group': {'id': 'ot', 'name': 'OT'}, 'participants': [
            {'id': p, 'display_name': p, 'labs': ['GHDE-OT-001']} for p in ('p1', 'p2')]}
        self.repo.import_group(ParticipantManager(self.root).parse(group, catalog), catalog)
        one, two = [s for s in self.repo.list_sessions() if s.group_id == 'ot']
        fake = FakeDocker()
        lifecycle = SessionManager(self.repo, catalog, lambda lab: DockerBackend(lab, fake))
        lifecycle.execute('provision', one.id)
        lifecycle.execute('provision', two.id)
        attempt = self.engine.start_attempt(one.id, 'OT-SEGMENTATION')
        artifact = self.engine.add_artifact(attempt['id'], self.source / 'result.json')
        other = self.engine.start_attempt(two.id, 'OT-SEGMENTATION')
        before = self.repo.resources(two.id)
        self.assertEqual(lifecycle.execute('reprovision', one.id)['state'], 'RUNNING')
        self.assertEqual(lifecycle.execute('destroy', one.id)['state'], 'DESTROYED')
        self.assertEqual(self.repo.resources(two.id), before)
        self.assertEqual(self.engine.detail(attempt['id'])['artifacts'][0], artifact)
        self.assertEqual(self.engine.detail(other['id'])['artifacts'], [])

    def test_manifest_snapshots_and_manual_score(self):
        self.manifest.write_text(self.manifest.read_text(encoding="utf-8").replace('    description: Collect', '    max_score: 20\n    description: Collect'), encoding='utf-8')
        a = self.attempt()
        self.manifest.write_text(self.manifest.read_text(encoding="utf-8").replace('max_score: 20', 'max_score: 100').replace('learning_version: 0.1.0-draft', 'learning_version: 0.2.0'), encoding='utf-8')
        b = self.attempt()
        self.assertNotEqual(a['manifest_sha256'], b['manifest_sha256'])
        record = self.engine.record_assessment(a['id'], 18, 'Reviewed')
        self.assertEqual(record['max_score'], 20)
        self.assertEqual(self.engine.detail(a['id'])['assessments'][0]['score'], 18)
        with self.assertRaises(ValidationError):
            self.engine.record_assessment(a['id'], 21)
        self.assertEqual(self.engine.record_assessment(b['id'], 80)['max_score'], 100)

    def test_ungraded_or_nonfinite_score_rejected(self):
        a = self.attempt()
        for score in (10, float('nan'), float('inf'), -1, True):
            with self.assertRaises(ValidationError):
                self.engine.record_assessment(a['id'], score)

    def test_bad_manifest_versions_and_duplicate_exercise(self):
        original = self.manifest.read_text(encoding="utf-8")
        self.manifest.write_text(original.replace('lab_version: 0.1.0-draft', 'lab_version: 99.0.0'), encoding="utf-8")
        with self.assertRaisesRegex(ValidationError, 'match'):
            self.attempt()
        self.manifest.write_text(original + '  - id: APPSEC-EVIDENCE\n    title: duplicate\n', encoding='utf-8')
        with self.assertRaisesRegex(ValidationError, 'Duplicate exercise'):
            self.attempt()
        self.manifest.write_text(original + 'lab_id: GHDE-APPSEC-001\n', encoding='utf-8')
        with self.assertRaisesRegex(ValidationError, 'unique'):
            self.attempt()

    def test_event_validation(self):
        a = self.attempt()
        for name, value in [('bad type', {}), ('test', []), ('test', {'bad': float('nan')}), ('test', {'huge': 'a' * 65536})]:
            with self.assertRaises(ValidationError):
                self.engine.record_event(a['id'], name, value)
        self.assertEqual(self.engine.detail(a['id'])['events'], [])

    def test_unknown_attempt_does_not_store_file(self):
        with self.assertRaisesRegex(ValidationError, 'Unknown learning attempt'):
            self.engine.add_artifact(str(uuid4()), self.source)
        self.assertFalse(self.engine.artifacts.root.exists())

    def test_limit_no_partial_blob(self):
        a = self.attempt()
        self.engine.artifacts = FilesystemArtifactStore(self.root / 'small-store', max_bytes=8, max_entries=1)
        for path in (self.source, self.source / 'results.xml'):
            with self.assertRaises(ValidationError):
                self.engine.add_artifact(a['id'], path)
        self.assertEqual(list(self.engine.artifacts.root.iterdir()), [])
        self.assertEqual(self.engine.detail(a['id'])['artifacts'], [])

    def test_symlink_rejected(self):
        link = self.source / 'external'
        try:
            link.symlink_to(self.manifest)
        except (OSError, NotImplementedError):
            self.skipTest('Creating symlinks requires privileges on this OS')
        a = self.attempt()
        with self.assertRaisesRegex(ValidationError, 'links'):
            self.engine.add_artifact(a['id'], self.source)
        self.assertEqual(list(self.engine.artifacts.root.iterdir()), [])

    def test_tampering_and_overwrite_rejected(self):
        a = self.attempt()
        artifact = self.engine.add_artifact(a['id'], self.source / 'result.json')
        blob = self.engine.artifacts._blob(artifact['id'])
        blob.write_bytes(b'corrupted')
        output = self.root / 'out'
        with self.assertRaisesRegex(ValidationError, 'integrity'):
            self.engine.export_artifact(artifact['id'], output)
        self.assertFalse(output.exists())
        output.write_bytes(b'do not replace')
        with self.assertRaisesRegex(ValidationError, 'already exists'):
            self.engine.export_artifact(artifact['id'], output)
        self.assertEqual(output.read_bytes(), b'do not replace')

    def test_metadata_failure_cleans_blob(self):
        a = self.attempt()
        with patch.object(self.engine.repository, 'record_artifact', side_effect=sqlite3.OperationalError('failure')):
            with self.assertRaises(sqlite3.OperationalError):
                self.engine.add_artifact(a['id'], self.source / 'result.json')
        self.assertEqual(list(self.engine.artifacts.root.iterdir()), [])

    def test_unknown_learning_schema_fails_closed(self):
        self.attempt()
        with self.repo.connect() as db, db:
            db.execute('UPDATE learning_schema SET version=99')
        with self.assertRaisesRegex(ValidationError, 'Unsupported learning DB schema'):
            self.engine.list_attempts(self.a.id)

    def test_cli_json_workflow(self):
        def cli(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(['--root', str(self.root), 'learning', *args])
            self.assertEqual(code, 0)
            return json.loads(out.getvalue())
        self.assertEqual(cli('definition', 'GHDE-APPSEC-001')['schema_version'], 1)
        a = cli('attempt-start', self.a.id, 'APPSEC-EVIDENCE')
        cli('event-add', a['id'], 'test_result', '--file', str(self.source / 'result.json'))
        artifact = cli('artifact-add', a['id'], '--path', str(self.source / 'results.xml'))
        cli('artifact-export', artifact['id'], '--output', str(self.root / 'download.xml'))
        self.assertEqual(cli('attempt-show', a['id'])['events'][0]['payload'], {'passed': 1})
        self.assertEqual((self.root / 'download.xml').read_bytes(), (self.source / 'results.xml').read_bytes())
