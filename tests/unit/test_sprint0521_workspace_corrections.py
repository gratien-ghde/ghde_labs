import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import unittest
from uuid import uuid4
import yaml

from ghde_labs.cli import main
from ghde_labs.docker_backend import DockerBackend, project_name, run_command
from ghde_labs.infrastructure.adapters.learning_runtime import DockerCollectorRuntime
from ghde_labs.learning.corrections import CorrectionReleaseEngine, TARGET_PATH
from ghde_labs.learning.repository import SQLiteLearningStore
from ghde_labs.models import SessionState
from ghde_labs.storage import SessionRepository
from ghde_labs.validation import CatalogManager, ParticipantManager, ValidationError
from ghde_labs.wiring import build_learning_engine

ROOT = Path(__file__).resolve().parents[2]


class FakeCorrectionDocker:
    def __init__(self):
        self.containers = {}
        self.published = {}
        self.published_modes = {}
        self.published_owners = {}
        self.commands = []
        self.wrong_owner = False
        self.bad_state = False
        self.fail_copy_names = set()
        self.mounts = [{'Destination': '/opt/ressources', 'Type': 'bind', 'RW': False}]

    def factory(self, lab):
        return self

    def validate(self, session):
        return 'compose-hash', {'workstation', 'juice-shop', 'webgoat'}

    def register(self, session, state='running'):
        cid = hashlib.sha256(session.id.encode()).hexdigest()
        self.containers[(project_name(session), 'workstation')] = {
            'id': cid, 'state': state, 'session_id': session.id,
        }
        return cid

    def runner(self, args, cwd, **kwargs):
        self.commands.append(args)
        if args[:3] == ['docker', 'ps', '-aq']:
            project = args[4].split('=', 2)[-1]
            service = args[6].split('=', 2)[-1]
            item = self.containers.get((project, service))
            return item['id'] if item else ''
        if args[:3] == ['docker', 'container', 'inspect']:
            cid = args[3]
            match = next(v for v in self.containers.values() if v['id'].startswith(cid))
            labels = {
                'com.docker.compose.project': 'wrong-project' if self.wrong_owner else next(
                    p for (p, svc), v in self.containers.items() if v is match),
                'com.docker.compose.service': 'workstation',
                'com.docker.compose.oneoff': 'False',
            }
            state = 'running' if self.bad_state else match['state']
            return json.dumps([{
                'Id': match['id'], 'Config': {'Labels': labels},
                'State': {'Status': state}, 'Mounts': self.mounts,
            }])
        if args[:2] == ['docker', 'cp']:
            assert args[2] == '-', 'Corrections must use a TAR stream'
            cid, destination = args[3].split(':', 1)
            with tarfile.open(fileobj=kwargs['stdin'], mode='r:') as tar:
                members = tar.getmembers()
                assert len(members) == 1 and members[0].isreg()
                entry = members[0]
                if entry.name in self.fail_copy_names:
                    raise ValidationError('simulated docker cp failure')
                self.published[(cid, destination.rstrip('/') + '/' + entry.name)] = tar.extractfile(entry).read()
                self.published_modes[entry.name] = entry.mode
                self.published_owners[entry.name] = (entry.uid, entry.gid)
            return ''
        raise AssertionError(args)


class CorrectionReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copytree(ROOT / 'schemas', self.root / 'schemas')
        shutil.copytree(ROOT / 'labs', self.root / 'labs')
        self.correction_dir = self.root / 'labs/GHDE-APPSEC-001/correction'
        (self.correction_dir / 'solution-01.pdf').write_bytes(b'%PDF-1.4 reference solution')
        (self.correction_dir / 'solution-02.zip').write_bytes(b'PK reference archive')

        self.sessions = SessionRepository(self.root / 'runtime/ghde-labs.sqlite3')
        self.catalog = CatalogManager(self.root).list()
        group = {'schema_version': 1, 'group': {'id': 'gpt1', 'name': 'Test group'}, 'participants': [
            {'id': pid, 'display_name': pid, 'labs': ['GHDE-APPSEC-001']} for pid in ('p1', 'p2')]}
        self.sessions.import_group(ParticipantManager(self.root).parse(group, self.catalog), self.catalog)
        self.p1, self.p2 = self.sessions.list_sessions()
        for session in (self.p1, self.p2):
            self.sessions.update_session(session.id, SessionState.RUNNING, {
                'project': project_name(session), 'config_sha256': 'compose-hash',
            })

        self.docker = FakeCorrectionDocker()
        self.cid1 = self.docker.register(self.p1)
        self.cid2 = self.docker.register(self.p2)
        self.repository = SQLiteLearningStore(self.sessions)
        self.runtime = DockerCollectorRuntime(self.sessions, self.catalog, self.docker.factory)
        self.engine = CorrectionReleaseEngine(
            self.root, self.sessions, self.catalog, self.repository, self.runtime)

    def test_list_corrections_returns_flat_files_and_hashes(self):
        result = self.engine.list_corrections('GHDE-APPSEC-001')
        self.assertEqual(result['file_count'], 2)
        self.assertEqual({x['name'] for x in result['files']}, {'solution-01.pdf', 'solution-02.zip'})
        expected = hashlib.sha256(b'%PDF-1.4 reference solution').hexdigest()
        self.assertEqual(next(x for x in result['files'] if x['name'] == 'solution-01.pdf')['sha256'], expected)
        self.assertEqual(result['target'], TARGET_PATH)

    def test_release_one_participant_copies_files_and_records_audit(self):
        result = self.engine.release(session_id=self.p1.id, released_by='trainer@example.test')
        self.assertEqual(result['status'], 'published')
        self.assertEqual(len(result['targets']), 1)
        self.assertEqual(result['targets'][0]['participant_id'], 'p1')
        self.assertEqual({name.rsplit('/', 1)[-1] for cid, name in self.docker.published},
                         {'solution-01.pdf', 'solution-02.zip'})
        self.assertEqual(self.docker.published[(self.cid1, '/opt/correction/solution-01.pdf')],
                         b'%PDF-1.4 reference solution')
        self.assertNotIn((self.cid2, '/opt/correction/solution-01.pdf'), self.docker.published)
        history = self.engine.history(session_id=self.p1.id)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]['released_by'], 'trainer@example.test')
        self.assertEqual(history[0]['status'], 'published')
        self.assertEqual(len(history[0]['files']), 2)

    def test_released_files_are_readable_but_not_executable(self):
        result = self.engine.release(session_id=self.p1.id, files=['solution-01.pdf'])
        self.assertEqual(result['status'], 'published')
        self.assertEqual(self.docker.published_modes['solution-01.pdf'], 0o644)
        self.assertEqual(self.docker.published_owners['solution-01.pdf'], (0, 0))

    def test_correction_destination_mount_is_refused(self):
        self.docker.mounts = [{'Destination': '/opt/correction', 'Type': 'bind', 'RW': False}]
        result = self.engine.release(session_id=self.p1.id, files=['solution-01.pdf'])
        self.assertEqual(result['status'], 'failed')
        self.assertIn('covered by a container mount', result['targets'][0]['error'])
        self.assertEqual(self.docker.published, {})

    def test_compose_mounts_resources_only_and_read_only(self):
        compose = yaml.safe_load((self.root / 'labs/GHDE-APPSEC-001/compose.yaml').read_text(encoding='utf-8'))
        mounts = compose['services']['workstation']['volumes']
        self.assertEqual(len(mounts), 1)
        self.assertEqual(mounts[0]['target'], '/opt/ressources')
        self.assertTrue(mounts[0]['read_only'])
        self.assertNotIn('/opt/correction', [x['target'] for x in mounts])

    def test_release_selected_file_only(self):
        result = self.engine.release(session_id=self.p1.id, files=['solution-02.zip'])
        self.assertEqual(result['status'], 'published')
        self.assertEqual(len(result['targets'][0]['files']), 1)
        self.assertEqual(list(self.docker.published.values()), [b'PK reference archive'])

    def test_group_release_targets_each_matching_participant(self):
        result = self.engine.release(group_id='gpt1', lab_id='GHDE-APPSEC-001')
        self.assertEqual(result['status'], 'published')
        self.assertEqual({x['participant_id'] for x in result['targets']}, {'p1', 'p2'})
        self.assertIn((self.cid1, '/opt/correction/solution-01.pdf'), self.docker.published)
        self.assertIn((self.cid2, '/opt/correction/solution-01.pdf'), self.docker.published)
        history = self.engine.history(group_id='gpt1', lab_id='GHDE-APPSEC-001')
        self.assertEqual(len(history), 2)
        self.assertEqual({x['batch_id'] for x in history}, {result['batch_id']})

    def test_stopped_container_can_receive_release(self):
        self.sessions.update_session(self.p1.id, SessionState.STOPPED, {
            'project': project_name(self.p1), 'config_sha256': 'compose-hash',
        })
        self.docker.containers[(project_name(self.p1), 'workstation')]['state'] = 'exited'
        result = self.engine.release(session_id=self.p1.id, files=['solution-01.pdf'])
        self.assertEqual(result['status'], 'published')

    def test_invalid_session_state_is_audited_as_failed(self):
        self.sessions.update_session(self.p1.id, SessionState.NEW, {})
        result = self.engine.release(session_id=self.p1.id)
        self.assertEqual(result['status'], 'failed')
        self.assertIn('RUNNING or STOPPED', result['targets'][0]['error'])
        self.assertEqual(len(self.engine.history(session_id=self.p1.id)), 1)
        self.assertEqual(self.docker.published, {})

    def test_owner_mismatch_and_config_drift_prevent_copy(self):
        self.docker.wrong_owner = True
        result = self.engine.release(session_id=self.p1.id)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(self.docker.published, {})
        self.docker.wrong_owner = False
        self.sessions.update_session(self.p1.id, SessionState.RUNNING, {
            'project': project_name(self.p1), 'config_sha256': 'old-hash',
        })
        result = self.engine.release(session_id=self.p1.id)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(self.docker.published, {})

    def test_partial_release_is_recorded(self):
        self.docker.fail_copy_names.add('solution-02.zip')
        result = self.engine.release(session_id=self.p1.id)
        self.assertEqual(result['status'], 'partial')
        self.assertEqual(result['targets'][0]['status'], 'partial')
        history = self.engine.history(session_id=self.p1.id)
        self.assertEqual(history[0]['status'], 'partial')
        self.assertEqual([x['status'] for x in history[0]['files']], ['published', 'failed'])

    def test_nested_correction_directory_is_rejected(self):
        (self.correction_dir / 'nested').mkdir()
        with self.assertRaisesRegex(ValidationError, 'flat'):
            self.engine.list_corrections('GHDE-APPSEC-001')

    def test_symlink_correction_is_rejected(self):
        outside = self.root / 'outside.txt'
        outside.write_text('secret')
        link = self.correction_dir / 'linked.txt'
        try:
            link.symlink_to(outside)
        except OSError:
            self.skipTest('Symlinks are unavailable on this platform')
        with self.assertRaisesRegex(ValidationError, 'symbolic links'):
            self.engine.list_corrections('GHDE-APPSEC-001')

    def test_unknown_file_and_ambiguous_target_rejected(self):
        with self.assertRaisesRegex(ValidationError, 'Unknown correction'):
            self.engine.release(session_id=self.p1.id, files=['../../outside'])
        with self.assertRaisesRegex(ValidationError, 'exactly one target'):
            self.engine.release()
        with self.assertRaisesRegex(ValidationError, 'requires --lab-id'):
            self.engine.release(group_id='gpt1')

    def test_no_corrections_is_an_error(self):
        for path in self.correction_dir.iterdir():
            if path.name != '.gitkeep':
                path.unlink()
        with self.assertRaisesRegex(ValidationError, 'No correction files'):
            self.engine.release(session_id=self.p1.id)

    def test_workspace_exercise_is_declared(self):
        definition = build_learning_engine(self.root).definition('GHDE-APPSEC-001')
        exercise = next(x for x in definition['exercises'] if x['id'] == 'APPSEC-WORKSPACE-DEMO')
        self.assertEqual(exercise['collectors'][0]['path'], '/home/student/workspace')
        self.assertEqual(exercise['collectors'][0]['type'], 'directory')

    def test_cli_correction_list_and_release_confirmation(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            status = main(['--root', str(self.root), 'learning', 'correction-list', 'GHDE-APPSEC-001'])
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(out.getvalue())['file_count'], 2)
        with contextlib.redirect_stderr(io.StringIO()):
            status = main(['--root', str(self.root), 'learning', 'correction-release', '--session-id', self.p1.id])
        self.assertEqual(status, 1)

    def test_learning_schema_v1_migrates_to_v3(self):
        db_path = self.root / 'runtime/ghde-labs.sqlite3'
        with self.sessions.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS learning_schema (singleton INTEGER PRIMARY KEY CHECK(singleton=1), version INTEGER NOT NULL)')
            db.execute('INSERT OR REPLACE INTO learning_schema VALUES (1,1)')
        self.repository.list_correction_releases()
        with self.sessions.connect() as db:
            self.assertEqual(db.execute('SELECT version FROM learning_schema WHERE singleton=1').fetchone()[0], 3)
            self.assertIsNotNone(db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='learning_correction_releases'").fetchone())


class CorrectionTransportTests(unittest.TestCase):
    def test_command_preserves_binary_stdin(self):
        data = bytes(range(256)) * 30
        with tempfile.TemporaryFile(mode='w+b') as stream:
            stream.write(data)
            stream.seek(0)
            result = run_command([sys.executable, '-c',
                                  'import hashlib, sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())'],
                                 ROOT, stdin=stream, timeout=10)
        self.assertEqual(result, hashlib.sha256(data).hexdigest())


class ResourceBindValidationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copytree(ROOT / 'schemas', self.root / 'schemas')
        shutil.copytree(ROOT / 'labs', self.root / 'labs')
        self.lab = CatalogManager(self.root).list()['GHDE-OT-001']
        self.repo = SessionRepository(self.root / 'runtime/db.sqlite3')
        catalog = CatalogManager(self.root).list()
        group = {'schema_version': 1, 'group': {'id': 'g', 'name': 'G'}, 'participants': [
            {'id': 'p', 'display_name': 'P', 'labs': ['GHDE-OT-001']}]}
        self.repo.import_group(ParticipantManager(self.root).parse(group, catalog), catalog)
        self.session = self.repo.list_sessions()[0]

    def _backend(self, volume):
        project = project_name(self.session)
        cfg = {'services': {'workstation': {
            'image': 'ghde-terminal:0.2.2-dev',
            'ports': [{'target': port, 'host_ip': '127.0.0.1', 'protocol': 'tcp'} for port in (7681,7682)],
            'volumes': [volume],
        }}, 'networks': {'default': {'name': project + '_default'}}}
        def runner(args, cwd, **kwargs):
            return json.dumps(cfg)
        return DockerBackend(self.lab, runner)

    def test_readonly_lab_resources_bind_is_allowed(self):
        volume = {'type': 'bind', 'source': str(self.lab.compose_file.parent / 'ressources'),
                  'target': '/opt/ressources', 'read_only': True}
        digest, services = self._backend(volume).validate(self.session)
        self.assertEqual(services, {'workstation'})
        self.assertEqual(len(digest), 64)

    def test_resources_directory_must_be_flat_and_link_free(self):
        resources = self.lab.compose_file.parent / 'ressources'
        (resources / 'nested').mkdir()
        volume = {'type': 'bind', 'source': str(resources), 'target': '/opt/ressources', 'read_only': True}
        with self.assertRaisesRegex(ValidationError, 'flat regular files'):
            self._backend(volume).validate(self.session)
        (resources / 'nested').rmdir()
        outside = self.root / 'outside-resource.txt'
        outside.write_text('not exposed')
        link = resources / 'linked.txt'
        try:
            link.symlink_to(outside)
        except OSError:
            self.skipTest('Symlinks are unavailable on this platform')
        with self.assertRaisesRegex(ValidationError, 'flat regular files'):
            self._backend(volume).validate(self.session)

    def test_writable_or_other_bind_is_rejected(self):
        cases = [
            {'type': 'bind', 'source': str(self.lab.compose_file.parent / 'ressources'),
             'target': '/opt/ressources', 'read_only': False},
            {'type': 'bind', 'source': str(self.lab.compose_file.parent / 'correction'),
             'target': '/opt/correction', 'read_only': True},
        ]
        for volume in cases:
            with self.subTest(volume=volume), self.assertRaises(ValidationError):
                self._backend(volume).validate(self.session)


if __name__ == '__main__':
    unittest.main()
